"""In-memory implementations of the store seams. Redis drop-ins land later."""
import asyncio
from collections import defaultdict
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from app.events.audience import PUBLIC
from app.events.schemas import GameSummary

_SENTINEL = object()


class MemoryEventStore:
    def __init__(self) -> None:
        self._events: dict[str, list[dict]] = defaultdict(list)
        self._seq: dict[str, int] = defaultdict(int)
        self._subs: dict[str, set[asyncio.Queue]] = defaultdict(set)
        self._closed: dict[str, bool] = defaultdict(bool)
        self._audience: dict[str, dict[int, dict]] = defaultdict(dict)

    async def next_seq(self, game_id: str) -> int:
        self._seq[game_id] += 1
        return self._seq[game_id]

    async def append(self, game_id: str, envelope: dict, audience: dict | None = None) -> int:
        self._events[game_id].append(envelope)
        self._audience[game_id][envelope["seq"]] = audience if audience is not None else PUBLIC
        for q in list(self._subs[game_id]):
            q.put_nowait(envelope)
        return envelope["seq"]

    def audience_for(self, game_id: str, seq: int) -> dict:
        return self._audience[game_id].get(seq, PUBLIC)

    async def range(self, game_id: str, after_seq: int = 0) -> list[dict]:
        return [e for e in self._events[game_id] if e["seq"] > after_seq]

    async def close(self, game_id: str) -> None:
        self._closed[game_id] = True
        for q in list(self._subs[game_id]):
            q.put_nowait(_SENTINEL)

    @asynccontextmanager
    async def subscribe(self, game_id: str) -> AsyncIterator[AsyncIterator[dict]]:
        q: asyncio.Queue = asyncio.Queue()
        self._subs[game_id].add(q)
        if self._closed[game_id]:
            q.put_nowait(_SENTINEL)

        async def _gen() -> AsyncIterator[dict]:
            while True:
                item = await q.get()
                if item is _SENTINEL:
                    return
                yield item

        try:
            yield _gen()
        finally:
            self._subs[game_id].discard(q)


class MemoryGameRepo:
    def __init__(self) -> None:
        self._games: dict[str, GameSummary] = {}

    async def create(self, summary: GameSummary) -> None:
        self._games[summary.game_id] = summary

    async def get(self, game_id: str) -> GameSummary | None:
        return self._games.get(game_id)

    async def set_status(self, game_id: str, status: str) -> None:
        g = self._games.get(game_id)
        if g is not None:
            self._games[game_id] = g.model_copy(update={"status": status})

    async def list(self, status: str | None = None, limit: int = 50, offset: int = 0) -> list[GameSummary]:
        items = [g for g in self._games.values() if status is None or g.status == status]
        items.sort(key=lambda g: g.created_at, reverse=True)
        return items[offset:offset + limit]


class MemoryTruthStore:
    def __init__(self) -> None:
        self._d: dict[str, dict] = defaultdict(dict)

    async def set(self, game_id: str, key: str, value) -> None:
        self._d[game_id][key] = value

    async def get(self, game_id: str, key: str):
        return self._d[game_id].get(key)


class MemoryDecisionStore:
    def __init__(self) -> None:
        self._d: dict[str, list[dict]] = defaultdict(list)

    async def record(self, game_id: str, decision: dict) -> None:
        self._d[game_id].append(decision)

    async def all(self, game_id: str) -> list[dict]:
        return list(self._d[game_id])
