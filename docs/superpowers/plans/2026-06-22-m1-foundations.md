# M1 — Foundations & Watch Path Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Stand up the backend watch path — event pipeline, in-memory store, game runner, REST + WebSocket — so a client can create a game and watch it stream live or replay it in full, proven end-to-end by a `MockPlayer`-driven demo game (no werewolf rules, no LLM).

**Architecture:** A single FastAPI process. Games run as `asyncio` tasks; events are written to an in-memory `EventStore` (monotonic per-game `seq`) and fanned out to WebSocket subscribers via in-process pub/sub. All storage sits behind interfaces (`EventStore`, `GameRepo`, `TruthStore`, `DecisionStore`) so a Redis impl is a later drop-in. The demo game registers under `game_type: "werewolf"` and is replaced by the real engine in M2.

**Tech Stack:** Python 3.11+, FastAPI, Pydantic v2, pydantic-settings, pytest + pytest-asyncio, Starlette `TestClient` (HTTP + WS), `uvicorn[standard]`.

## Global Constraints

- **Contract mirror (root `CLAUDE.md`):** `backend/app/events/schemas.py` mirrors `frontend/app/types/events.ts` (6 event types) and `GameSummary` mirrors `frontend/app/types/game.ts`. Do **not** add new event types or a `manifest` field in M1.
- **Event envelope:** every event is `{ seq, game_id, type, ts, payload }`; `seq` is a monotonic per-game integer starting at 1.
- **WS is one-way** (server → client). The only accepted client input is an integer `after_seq` query param.
- **Hidden-role safety:** ground truth and decision telemetry live in private stores and must never appear on the public event stream.
- **Every task ends green:** each task finishes with its own passing test before the next begins (project constraint: every iteration independently testable).
- **Branch:** all commits land on `feat/werewolf-backend`. Commit message trailer: `Co-Authored-By: Claude Code <claude-code@novomind.com>`.
- **Run tests from** `backend/`: `cd backend && python -m pytest`.

---

### Task 1: Event schemas + GameSummary (+ test scaffolding)

**Files:**
- Create: `backend/app/events/__init__.py`
- Create: `backend/app/events/schemas.py`
- Create: `backend/tests/__init__.py`
- Create: `backend/conftest.py`
- Create: `backend/pytest.ini`
- Create: `backend/tests/test_schemas.py`
- Modify: `backend/requirements.txt`

**Interfaces:**
- Produces:
  - `GameType = Literal["werewolf","investigation"]`, `GameStatus = Literal["created","running","ended"]`
  - Payload models: `AgentInfo`, `GameCreatedPayload`, `GamePhaseChangedPayload`, `AgentMessagePayload`, `AgentVotePayload`, `AgentEliminatedPayload`, `RoleReveal`, `GameEndedPayload`
  - Event models with a discriminator on `type`: `GameCreatedEvent`, `GamePhaseChangedEvent`, `AgentMessageEvent`, `AgentVoteEvent`, `AgentEliminatedEvent`, `GameEndedEvent`
  - `GameEvent` (annotated discriminated union), `GameSummary`

- [ ] **Step 1: Add dependencies and pytest config**

Append to `backend/requirements.txt`:
```
pydantic-settings>=2.0
pytest>=8.0
pytest-asyncio>=0.23
httpx>=0.27
```
Create `backend/pytest.ini`:
```ini
[pytest]
asyncio_mode = auto
testpaths = tests
```
Create empty `backend/conftest.py` (makes `backend/` the import root so `import app` works):
```python
# Ensures the backend root is on sys.path for `import app.*` during tests.
```
Create empty `backend/tests/__init__.py` and `backend/app/events/__init__.py`.

Install: `cd backend && pip install -r requirements.txt`

- [ ] **Step 2: Write the failing test**

Create `backend/tests/test_schemas.py`:
```python
import pytest
from pydantic import TypeAdapter, ValidationError

from app.events.schemas import GameEvent, GameSummary

adapter = TypeAdapter(GameEvent)


def test_game_created_roundtrips():
    raw = {
        "seq": 1, "game_id": "g1", "type": "game.created",
        "ts": "2026-06-22T00:00:00+00:00",
        "payload": {"game_type": "werewolf",
                    "agents": [{"id": "ada", "name": "Ada", "persona": "calm"}]},
    }
    ev = adapter.validate_python(raw)
    assert ev.type == "game.created"
    assert ev.payload.agents[0].id == "ada"
    assert adapter.dump_python(ev, mode="json") == raw


def test_each_event_type_parses():
    samples = [
        ("game.phase_changed", {"phase": "night", "round": 1}),
        ("agent.message", {"agent_id": "a", "text": "hi", "channel": "public"}),
        ("agent.vote", {"voter_id": "a", "target_id": "b"}),
        ("agent.eliminated", {"agent_id": "a", "reason": "killed"}),
        ("game.ended", {"winner": "village", "summary": "done", "reveals": []}),
    ]
    for i, (etype, payload) in enumerate(samples, start=2):
        ev = adapter.validate_python(
            {"seq": i, "game_id": "g1", "type": etype, "ts": "t", "payload": payload})
        assert ev.type == etype


def test_invalid_channel_rejected():
    with pytest.raises(ValidationError):
        adapter.validate_python({"seq": 1, "game_id": "g", "type": "agent.message",
                                 "ts": "t", "payload": {"agent_id": "a", "text": "x", "channel": "shout"}})


def test_game_summary_shape():
    s = GameSummary(game_id="g1", game_type="werewolf", status="created", created_at="t")
    assert s.status == "created" and s.game_type == "werewolf"
```

- [ ] **Step 3: Run test to verify it fails**

Run: `cd backend && python -m pytest tests/test_schemas.py -q`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.events.schemas'`

- [ ] **Step 4: Write the schemas**

Create `backend/app/events/schemas.py`:
```python
"""Pydantic mirror of frontend/app/types/events.ts and game.ts.

If you change this file, change the TS mirror in the same commit (root CLAUDE.md).
"""
from typing import Annotated, Literal, Union

from pydantic import BaseModel, Field

GameType = Literal["werewolf", "investigation"]
GameStatus = Literal["created", "running", "ended"]
WerewolfPhase = Literal["night", "day_discussion", "day_vote"]
InvestigationPhase = Literal["briefing", "interrogation", "deliberation", "accusation"]
GamePhase = Union[WerewolfPhase, InvestigationPhase]


class AgentInfo(BaseModel):
    id: str
    name: str
    persona: str


class GameCreatedPayload(BaseModel):
    game_type: GameType
    agents: list[AgentInfo]


class GamePhaseChangedPayload(BaseModel):
    phase: GamePhase
    round: int


class AgentMessagePayload(BaseModel):
    agent_id: str
    text: str
    channel: Literal["public", "private"]


class AgentVotePayload(BaseModel):
    voter_id: str
    target_id: str


class AgentEliminatedPayload(BaseModel):
    agent_id: str
    reason: Literal["voted_out", "killed"]


class RoleReveal(BaseModel):
    agent_id: str
    role: str


class GameEndedPayload(BaseModel):
    winner: str
    summary: str
    reveals: list[RoleReveal]


class _Envelope(BaseModel):
    seq: int
    game_id: str
    ts: str


class GameCreatedEvent(_Envelope):
    type: Literal["game.created"] = "game.created"
    payload: GameCreatedPayload


class GamePhaseChangedEvent(_Envelope):
    type: Literal["game.phase_changed"] = "game.phase_changed"
    payload: GamePhaseChangedPayload


class AgentMessageEvent(_Envelope):
    type: Literal["agent.message"] = "agent.message"
    payload: AgentMessagePayload


class AgentVoteEvent(_Envelope):
    type: Literal["agent.vote"] = "agent.vote"
    payload: AgentVotePayload


class AgentEliminatedEvent(_Envelope):
    type: Literal["agent.eliminated"] = "agent.eliminated"
    payload: AgentEliminatedPayload


class GameEndedEvent(_Envelope):
    type: Literal["game.ended"] = "game.ended"
    payload: GameEndedPayload


GameEvent = Annotated[
    Union[
        GameCreatedEvent, GamePhaseChangedEvent, AgentMessageEvent,
        AgentVoteEvent, AgentEliminatedEvent, GameEndedEvent,
    ],
    Field(discriminator="type"),
]


class GameSummary(BaseModel):
    game_id: str
    game_type: GameType
    status: GameStatus
    created_at: str
```

- [ ] **Step 5: Run test to verify it passes**

Run: `cd backend && python -m pytest tests/test_schemas.py -q`
Expected: PASS (4 tests)

- [ ] **Step 6: Commit**

```bash
git add backend/requirements.txt backend/pytest.ini backend/conftest.py \
        backend/app/events/ backend/tests/
git commit -m "feat(backend): event schema mirror + GameSummary, test scaffolding

Co-Authored-By: Claude Code <claude-code@novomind.com>"
```

---

### Task 2: In-memory stores

**Files:**
- Create: `backend/app/store/__init__.py`
- Create: `backend/app/store/memory_store.py`
- Create: `backend/tests/test_memory_store.py`

**Interfaces:**
- Consumes: `GameSummary` (Task 1)
- Produces:
  - `MemoryEventStore`: `async next_seq(game_id) -> int`, `async append(game_id, envelope: dict) -> int`, `async range(game_id, after_seq=0) -> list[dict]`, `async close(game_id) -> None`, and `subscribe(game_id)` — an **async context manager** yielding an async iterator of envelope dicts that ends when the game stream is closed.
  - `MemoryGameRepo`: `async create(summary)`, `async get(game_id) -> GameSummary|None`, `async set_status(game_id, status)`, `async list(status=None, limit=50, offset=0) -> list[GameSummary]`
  - `MemoryTruthStore`: `async set(game_id, key, value)`, `async get(game_id, key)`
  - `MemoryDecisionStore`: `async record(game_id, decision: dict)`, `async all(game_id) -> list[dict]`

- [ ] **Step 1: Write the failing test**

Create `backend/tests/test_memory_store.py`:
```python
from app.events.schemas import GameSummary
from app.store.memory_store import (
    MemoryEventStore, MemoryGameRepo, MemoryTruthStore, MemoryDecisionStore,
)


async def test_next_seq_is_monotonic_per_game():
    s = MemoryEventStore()
    assert [await s.next_seq("g") for _ in range(3)] == [1, 2, 3]
    assert await s.next_seq("h") == 1


async def test_append_and_range_after_seq():
    s = MemoryEventStore()
    await s.append("g", {"seq": 1})
    await s.append("g", {"seq": 2})
    assert [e["seq"] for e in await s.range("g")] == [1, 2]
    assert [e["seq"] for e in await s.range("g", 1)] == [2]


async def test_subscribe_yields_live_then_stops_on_close():
    s = MemoryEventStore()
    got = []
    async with s.subscribe("g") as live:
        await s.append("g", {"seq": 1})
        await s.close("g")
        async for ev in live:
            got.append(ev)
    assert got == [{"seq": 1}]


async def test_subscribe_after_close_ends_immediately():
    s = MemoryEventStore()
    await s.close("g")
    async with s.subscribe("g") as live:
        got = [ev async for ev in live]
    assert got == []


async def test_repo_list_newest_first_and_status_filter():
    r = MemoryGameRepo()
    await r.create(GameSummary(game_id="a", game_type="werewolf", status="ended", created_at="2026-01-01"))
    await r.create(GameSummary(game_id="b", game_type="werewolf", status="running", created_at="2026-01-02"))
    assert [g.game_id for g in await r.list()] == ["b", "a"]
    assert [g.game_id for g in await r.list(status="ended")] == ["a"]
    await r.set_status("b", "ended")
    assert (await r.get("b")).status == "ended"


async def test_truth_and_decision_stores():
    t = MemoryTruthStore()
    await t.set("g", "role:a", "werewolf")
    assert await t.get("g", "role:a") == "werewolf"
    d = MemoryDecisionStore()
    await d.record("g", {"agent_id": "a"})
    assert await d.all("g") == [{"agent_id": "a"}]
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd backend && python -m pytest tests/test_memory_store.py -q`
Expected: FAIL — `No module named 'app.store.memory_store'`

- [ ] **Step 3: Write the stores**

Create empty `backend/app/store/__init__.py`. Create `backend/app/store/memory_store.py`:
```python
"""In-memory implementations of the store seams. Redis drop-ins land later."""
import asyncio
from collections import defaultdict
from contextlib import asynccontextmanager
from typing import AsyncIterator

from app.events.schemas import GameSummary

_SENTINEL = object()


class MemoryEventStore:
    def __init__(self) -> None:
        self._events: dict[str, list[dict]] = defaultdict(list)
        self._seq: dict[str, int] = defaultdict(int)
        self._subs: dict[str, set[asyncio.Queue]] = defaultdict(set)
        self._closed: dict[str, bool] = defaultdict(bool)

    async def next_seq(self, game_id: str) -> int:
        self._seq[game_id] += 1
        return self._seq[game_id]

    async def append(self, game_id: str, envelope: dict) -> int:
        self._events[game_id].append(envelope)
        for q in list(self._subs[game_id]):
            q.put_nowait(envelope)
        return envelope["seq"]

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
```

- [ ] **Step 4: Run test to verify it passes**

Run: `cd backend && python -m pytest tests/test_memory_store.py -q`
Expected: PASS (6 tests)

- [ ] **Step 5: Commit**

```bash
git add backend/app/store/ backend/tests/test_memory_store.py
git commit -m "feat(backend): in-memory event/game/truth/decision stores

Co-Authored-By: Claude Code <claude-code@novomind.com>"
```

---

### Task 3: Emitter + GameContext

**Files:**
- Create: `backend/app/engine/__init__.py`
- Create: `backend/app/engine/context.py`
- Create: `backend/tests/test_context.py`

**Interfaces:**
- Consumes: `MemoryEventStore`, `MemoryTruthStore`, `MemoryDecisionStore` (Task 2); `GameEvent` adapter (Task 1)
- Produces:
  - `GameContext(game_id, events, truth, decisions)` with:
    - `async emit(type: str, payload: BaseModel | dict) -> dict` — assigns `seq`, builds + **validates** the envelope against `GameEvent`, persists, returns the envelope.
    - `async set_phase(phase: str, round: int) -> dict`
    - `async ask(player, observation=None, action_space=None) -> AgentDecision` (player provided by later tasks; `decide` is awaited)
    - `async record_decision(decision: dict) -> None`
    - `truth` property → object with `async set(key, value)` / `async get(key)`

- [ ] **Step 1: Write the failing test**

Create `backend/tests/test_context.py`:
```python
import pytest
from pydantic import ValidationError

from app.engine.context import GameContext
from app.store.memory_store import MemoryEventStore, MemoryTruthStore, MemoryDecisionStore


def _ctx():
    return GameContext("g", MemoryEventStore(), MemoryTruthStore(), MemoryDecisionStore())


async def test_emit_builds_persists_and_returns_envelope():
    events = MemoryEventStore()
    ctx = GameContext("g", events, MemoryTruthStore(), MemoryDecisionStore())
    env = await ctx.emit("agent.message", {"agent_id": "a", "text": "hi", "channel": "public"})
    assert env["seq"] == 1 and env["game_id"] == "g" and env["type"] == "agent.message"
    assert isinstance(env["ts"], str) and env["ts"]
    assert await events.range("g") == [env]


async def test_emit_rejects_invalid_payload():
    ctx = _ctx()
    with pytest.raises(ValidationError):
        await ctx.emit("agent.message", {"agent_id": "a"})  # missing text/channel


async def test_set_phase_emits_phase_changed():
    ctx = _ctx()
    env = await ctx.set_phase("night", 1)
    assert env["type"] == "game.phase_changed" and env["payload"]["round"] == 1


async def test_record_decision_is_private():
    events = MemoryEventStore()
    decisions = MemoryDecisionStore()
    ctx = GameContext("g", events, MemoryTruthStore(), decisions)
    await ctx.record_decision({"agent_id": "a", "intent": "bluff"})
    assert await decisions.all("g") == [{"agent_id": "a", "intent": "bluff"}]
    assert await events.range("g") == []  # never on the public stream


async def test_truth_view_roundtrip():
    ctx = _ctx()
    await ctx.truth.set("role:a", "werewolf")
    assert await ctx.truth.get("role:a") == "werewolf"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd backend && python -m pytest tests/test_context.py -q`
Expected: FAIL — `No module named 'app.engine.context'`

- [ ] **Step 3: Write the context**

Create empty `backend/app/engine/__init__.py`. Create `backend/app/engine/context.py`:
```python
"""GameContext — the surface a GameDefinition.play() drives the game through."""
from datetime import datetime, timezone

from pydantic import BaseModel, TypeAdapter

from app.events.schemas import GameEvent

_event_adapter = TypeAdapter(GameEvent)


class _TruthView:
    def __init__(self, store, game_id: str) -> None:
        self._store = store
        self._game_id = game_id

    async def set(self, key: str, value) -> None:
        await self._store.set(self._game_id, key, value)

    async def get(self, key: str):
        return await self._store.get(self._game_id, key)


class GameContext:
    def __init__(self, game_id: str, events, truth, decisions) -> None:
        self.game_id = game_id
        self._events = events
        self._truth = truth
        self._decisions = decisions

    @staticmethod
    def _now() -> str:
        return datetime.now(timezone.utc).isoformat()

    async def emit(self, type: str, payload) -> dict:
        data = payload.model_dump() if isinstance(payload, BaseModel) else dict(payload)
        seq = await self._events.next_seq(self.game_id)
        envelope = {"seq": seq, "game_id": self.game_id, "type": type,
                    "ts": self._now(), "payload": data}
        _event_adapter.validate_python(envelope)  # enforce the contract at the source
        await self._events.append(self.game_id, envelope)
        return envelope

    async def set_phase(self, phase: str, round: int) -> dict:
        return await self.emit("game.phase_changed", {"phase": phase, "round": round})

    async def ask(self, player, observation=None, action_space=None):
        return await player.decide(observation, action_space)

    async def record_decision(self, decision: dict) -> None:
        await self._decisions.record(self.game_id, decision)

    @property
    def truth(self) -> _TruthView:
        return _TruthView(self._truth, self.game_id)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `cd backend && python -m pytest tests/test_context.py -q`
Expected: PASS (5 tests)

- [ ] **Step 5: Commit**

```bash
git add backend/app/engine/__init__.py backend/app/engine/context.py backend/tests/test_context.py
git commit -m "feat(backend): GameContext with contract-validated emit + private telemetry

Co-Authored-By: Claude Code <claude-code@novomind.com>"
```

---

### Task 4: Player protocol + MockPlayer

**Files:**
- Create: `backend/app/players/__init__.py`
- Create: `backend/app/players/base.py`
- Create: `backend/app/players/mock.py`
- Create: `backend/tests/test_mock_player.py`

**Interfaces:**
- Produces:
  - `AgentDecision(BaseModel)`: `message: str | None = None`, `action: dict | None = None`, `telemetry: dict = {}`
  - `Player` Protocol: attribute `id: str`; `async decide(observation, action_space) -> AgentDecision`
  - `MockPlayer(id: str, decisions: list[AgentDecision])` — returns scripted decisions in order; after exhaustion returns a safe fallback `AgentDecision`.

- [ ] **Step 1: Write the failing test**

Create `backend/tests/test_mock_player.py`:
```python
from app.players.base import AgentDecision
from app.players.mock import MockPlayer


async def test_returns_scripted_decisions_in_order():
    p = MockPlayer("a", [AgentDecision(message="one"), AgentDecision(message="two")])
    assert (await p.decide(None, None)).message == "one"
    assert (await p.decide(None, None)).message == "two"


async def test_fallback_after_exhaustion():
    p = MockPlayer("a", [])
    d = await p.decide(None, None)
    assert isinstance(d, AgentDecision)


def test_player_exposes_id():
    assert MockPlayer("ada", []).id == "ada"


def test_decision_action_optional():
    d = AgentDecision(message="x", action={"type": "vote", "target": "b"})
    assert d.action["target"] == "b"
    assert AgentDecision().message is None
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd backend && python -m pytest tests/test_mock_player.py -q`
Expected: FAIL — `No module named 'app.players.base'`

- [ ] **Step 3: Write base + mock**

Create empty `backend/app/players/__init__.py`. Create `backend/app/players/base.py`:
```python
"""Player seam. MockPlayer (here, via mock.py) for tests; QwenPlayer lands in M3."""
from typing import Protocol, runtime_checkable

from pydantic import BaseModel, Field


class AgentDecision(BaseModel):
    message: str | None = None
    action: dict | None = None  # {"type": str, "target": str | None}
    telemetry: dict = Field(default_factory=dict)


@runtime_checkable
class Player(Protocol):
    id: str

    async def decide(self, observation, action_space) -> AgentDecision: ...
```

Create `backend/app/players/mock.py`:
```python
from app.players.base import AgentDecision


class MockPlayer:
    """Deterministic player: replays a scripted list of decisions, then a safe fallback."""

    def __init__(self, id: str, decisions: list[AgentDecision]) -> None:
        self.id = id
        self._decisions = list(decisions)
        self._i = 0

    async def decide(self, observation=None, action_space=None) -> AgentDecision:
        if self._i < len(self._decisions):
            d = self._decisions[self._i]
            self._i += 1
            return d
        return AgentDecision(message="(no scripted decision)")
```

- [ ] **Step 4: Run test to verify it passes**

Run: `cd backend && python -m pytest tests/test_mock_player.py -q`
Expected: PASS (4 tests)

- [ ] **Step 5: Commit**

```bash
git add backend/app/players/ backend/tests/test_mock_player.py
git commit -m "feat(backend): Player protocol, AgentDecision, MockPlayer

Co-Authored-By: Claude Code <claude-code@novomind.com>"
```

---

### Task 5: GameDefinition + runner + registry + DemoGame

**Files:**
- Create: `backend/app/engine/base.py`
- Create: `backend/app/engine/runner.py`
- Create: `backend/app/engine/registry.py`
- Create: `backend/app/games/__init__.py`
- Create: `backend/app/games/demo/__init__.py`
- Create: `backend/app/games/demo/game.py`
- Create: `backend/tests/test_runner_demo.py`

**Interfaces:**
- Consumes: `GameContext` (Task 3), `MockPlayer`/`AgentDecision` (Task 4), stores (Task 2), `GameSummary` (Task 1)
- Produces:
  - `Outcome(BaseModel)`: `winner: str`, `summary: str`, `reveals: list[dict]`
  - `GameDefinition(ABC)`: class attr `game_type: str`; `async play(ctx) -> Outcome`; `goals() -> dict` (default `{}`)
  - `registry`: `register(game_type, factory)`, `is_registered(game_type) -> bool`, `create_game(game_type) -> GameDefinition` (raises `KeyError` if unknown). `"werewolf"` is registered → `DemoGame`.
  - `GameRunner(repo, events, truth, decisions)`: `async start(game_id, game_def) -> None` (spawns the loop as an `asyncio` task, stored in `runner._tasks[game_id]`); on completion or crash it sets status `ended` and closes the event stream.
  - `DemoGame()` — `game_type="werewolf"`, builds its own `MockPlayer`s, emits the full event taxonomy.

- [ ] **Step 1: Write the failing test**

Create `backend/tests/test_runner_demo.py`:
```python
from app.engine import registry
from app.engine.runner import GameRunner
from app.events.schemas import GameSummary
from app.store.memory_store import (
    MemoryEventStore, MemoryGameRepo, MemoryTruthStore, MemoryDecisionStore,
)


def _stores():
    return MemoryEventStore(), MemoryGameRepo(), MemoryTruthStore(), MemoryDecisionStore()


async def test_demo_game_emits_full_event_sequence():
    events, repo, truth, decisions = _stores()
    await repo.create(GameSummary(game_id="g", game_type="werewolf", status="created", created_at="t"))
    runner = GameRunner(repo, events, truth, decisions)
    await runner.start("g", registry.create_game("werewolf"))
    await runner._tasks["g"]  # await loop completion
    types = [e["type"] for e in await events.range("g")]
    assert types == [
        "game.created", "game.phase_changed", "agent.message", "agent.message",
        "game.phase_changed", "agent.vote", "agent.eliminated", "game.ended",
    ]
    assert [e["seq"] for e in await events.range("g")] == list(range(1, 9))
    assert (await repo.get("g")).status == "ended"
    assert events._closed["g"] is True


async def test_crashing_game_is_isolated():
    class Boom:
        game_type = "werewolf"
        async def play(self, ctx):
            await ctx.emit("game.created", {"game_type": "werewolf", "agents": []})
            raise RuntimeError("boom")

    events, repo, truth, decisions = _stores()
    await repo.create(GameSummary(game_id="g", game_type="werewolf", status="created", created_at="t"))
    runner = GameRunner(repo, events, truth, decisions)
    await runner.start("g", Boom())
    await runner._tasks["g"]  # must not raise
    assert (await repo.get("g")).status == "ended"
    assert events._closed["g"] is True


def test_registry_unknown_type():
    import pytest
    assert registry.is_registered("werewolf") is True
    assert registry.is_registered("chess") is False
    with pytest.raises(KeyError):
        registry.create_game("chess")
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd backend && python -m pytest tests/test_runner_demo.py -q`
Expected: FAIL — `No module named 'app.engine.base'`

- [ ] **Step 3: Write base, registry, runner, DemoGame**

Create `backend/app/engine/base.py`:
```python
from abc import ABC, abstractmethod

from pydantic import BaseModel

from app.engine.context import GameContext


class Outcome(BaseModel):
    winner: str
    summary: str
    reveals: list[dict]


class GameDefinition(ABC):
    game_type: str = ""

    @abstractmethod
    async def play(self, ctx: GameContext) -> Outcome: ...

    def goals(self) -> dict:
        return {}
```

Create `backend/app/games/__init__.py` (empty), `backend/app/games/demo/__init__.py` (empty), and `backend/app/games/demo/game.py`:
```python
"""M1 placeholder game: exercises every event type to prove the watch path.
Registered under game_type "werewolf"; M2 replaces this binding with the real engine."""
from app.engine.base import GameDefinition, Outcome
from app.players.base import AgentDecision
from app.players.mock import MockPlayer

_AGENTS = [
    {"id": "ada", "name": "Ada", "persona": "calm analyst"},
    {"id": "ben", "name": "Ben", "persona": "quick accuser"},
]


class DemoGame(GameDefinition):
    game_type = "werewolf"

    def __init__(self) -> None:
        self.players = [
            MockPlayer("ada", [AgentDecision(message="It was quiet tonight.")]),
            MockPlayer("ben", [AgentDecision(message="Too quiet. I suspect Ada.")]),
        ]

    async def play(self, ctx) -> Outcome:
        await ctx.emit("game.created", {"game_type": "werewolf", "agents": _AGENTS})
        await ctx.set_phase("day_discussion", 1)
        for p in self.players:
            d = await ctx.ask(p)
            await ctx.emit("agent.message",
                           {"agent_id": p.id, "text": d.message or "", "channel": "public"})
        await ctx.set_phase("day_vote", 1)
        await ctx.emit("agent.vote", {"voter_id": "ben", "target_id": "ada"})
        await ctx.emit("agent.eliminated", {"agent_id": "ada", "reason": "voted_out"})
        outcome = Outcome(
            winner="ben",
            summary="A short demonstration game.",
            reveals=[{"agent_id": "ada", "role": "villager"},
                     {"agent_id": "ben", "role": "villager"}],
        )
        await ctx.emit("game.ended", outcome.model_dump())
        return outcome
```

Create `backend/app/engine/registry.py`:
```python
from typing import Callable

from app.engine.base import GameDefinition
from app.games.demo.game import DemoGame

_REGISTRY: dict[str, Callable[[], GameDefinition]] = {}


def register(game_type: str, factory: Callable[[], GameDefinition]) -> None:
    _REGISTRY[game_type] = factory


def is_registered(game_type: str) -> bool:
    return game_type in _REGISTRY


def create_game(game_type: str) -> GameDefinition:
    if game_type not in _REGISTRY:
        raise KeyError(game_type)
    return _REGISTRY[game_type]()


register("werewolf", DemoGame)  # M1 placeholder; replaced by the real engine in M2
```

Create `backend/app/engine/runner.py`:
```python
import asyncio
import logging

from app.engine.context import GameContext

logger = logging.getLogger(__name__)


class GameRunner:
    def __init__(self, repo, events, truth, decisions) -> None:
        self._repo = repo
        self._events = events
        self._truth = truth
        self._decisions = decisions
        self._tasks: dict[str, asyncio.Task] = {}

    async def start(self, game_id: str, game_def) -> None:
        self._tasks[game_id] = asyncio.create_task(self._run(game_id, game_def))

    async def _run(self, game_id: str, game_def) -> None:
        await self._repo.set_status(game_id, "running")
        ctx = GameContext(game_id, self._events, self._truth, self._decisions)
        try:
            await game_def.play(ctx)
        except Exception:
            logger.exception("game %s crashed", game_id)
        finally:
            await self._repo.set_status(game_id, "ended")
            await self._events.close(game_id)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `cd backend && python -m pytest tests/test_runner_demo.py -q`
Expected: PASS (3 tests)

- [ ] **Step 5: Commit**

```bash
git add backend/app/engine/base.py backend/app/engine/runner.py \
        backend/app/engine/registry.py backend/app/games/ backend/tests/test_runner_demo.py
git commit -m "feat(backend): GameDefinition, runner, registry, demo game

Co-Authored-By: Claude Code <claude-code@novomind.com>"
```

---

### Task 6: REST routes + app wiring

**Files:**
- Create: `backend/app/config.py`
- Create: `backend/app/api/__init__.py`
- Create: `backend/app/api/deps.py`
- Create: `backend/app/api/routes/__init__.py`
- Create: `backend/app/api/routes/games.py`
- Modify: `backend/app/main.py` (replace hello-world app with the app factory + lifespan)
- Create: `backend/tests/test_rest.py`

**Interfaces:**
- Consumes: `registry` (Task 5), `GameRunner` (Task 5), stores (Task 2), `GameSummary` (Task 1)
- Produces:
  - `app.config.Settings` (pydantic-settings): `cors_origins: list[str]`, `qwen_api_key: str = ""`, `qwen_model: str = "qwen-plus"`, `qwen_base_url: str` (defaults match `.env.example`).
  - `app.api.deps`: `get_repo`, `get_runner`, `get_events` (read from `request.app.state`).
  - `app.main.create_app() -> FastAPI` and module-level `app`. `app.state` holds `events/repo/truth/decisions/runner`.
  - Routes: `POST /api/games` (body `{game_type}`) → `GameSummary` (400 on unknown type); `GET /api/games?status=&limit=&offset=` → `list[GameSummary]`; `GET /api/games/{game_id}` → `GameSummary` (404 if missing).

- [ ] **Step 1: Write the failing test**

Create `backend/tests/test_rest.py`:
```python
from fastapi.testclient import TestClient

from app.main import app


def test_create_get_list_game():
    with TestClient(app) as client:
        r = client.post("/api/games", json={"game_type": "werewolf"})
        assert r.status_code == 200
        body = r.json()
        gid = body["game_id"]
        assert body["game_type"] == "werewolf"
        assert body["status"] in ("created", "running", "ended")

        g = client.get(f"/api/games/{gid}")
        assert g.status_code == 200 and g.json()["game_id"] == gid

        lst = client.get("/api/games")
        assert lst.status_code == 200
        assert any(x["game_id"] == gid for x in lst.json())

        assert client.get("/api/games/does-not-exist").status_code == 404


def test_unknown_game_type_is_rejected():
    with TestClient(app) as client:
        assert client.post("/api/games", json={"game_type": "chess"}).status_code == 400
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd backend && python -m pytest tests/test_rest.py -q`
Expected: FAIL — import error / no `/api/games` route.

- [ ] **Step 3: Write config, deps, routes, app factory**

Create `backend/app/config.py`:
```python
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    cors_origins: list[str] = ["http://localhost:3000", "http://127.0.0.1:3000"]
    qwen_api_key: str = ""
    qwen_model: str = "qwen-plus"
    qwen_base_url: str = "https://dashscope-intl.aliyuncs.com/compatible-mode/v1"


settings = Settings()
```

Create empty `backend/app/api/__init__.py` and `backend/app/api/routes/__init__.py`. Create `backend/app/api/deps.py`:
```python
from fastapi import Request


def get_repo(request: Request):
    return request.app.state.repo


def get_runner(request: Request):
    return request.app.state.runner


def get_events(request: Request):
    return request.app.state.events
```

Create `backend/app/api/routes/games.py`:
```python
from datetime import datetime, timezone
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

from app.api.deps import get_repo, get_runner
from app.engine import registry
from app.events.schemas import GameSummary

router = APIRouter(prefix="/api/games", tags=["games"])


class CreateGameBody(BaseModel):
    game_type: str


@router.post("", response_model=GameSummary)
async def create_game(body: CreateGameBody, repo=Depends(get_repo), runner=Depends(get_runner)) -> GameSummary:
    if not registry.is_registered(body.game_type):
        raise HTTPException(status_code=400, detail=f"unknown game_type: {body.game_type}")
    game_id = uuid4().hex
    summary = GameSummary(
        game_id=game_id, game_type=body.game_type, status="created",
        created_at=datetime.now(timezone.utc).isoformat(),
    )
    await repo.create(summary)
    await runner.start(game_id, registry.create_game(body.game_type))
    return summary


@router.get("", response_model=list[GameSummary])
async def list_games(
    status: str | None = Query(None),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    repo=Depends(get_repo),
) -> list[GameSummary]:
    return await repo.list(status=status, limit=limit, offset=offset)


@router.get("/{game_id}", response_model=GameSummary)
async def get_game(game_id: str, repo=Depends(get_repo)) -> GameSummary:
    summary = await repo.get(game_id)
    if summary is None:
        raise HTTPException(status_code=404, detail="game not found")
    return summary
```

Replace `backend/app/main.py` entirely:
```python
"""Agent Society backend — app factory + lifespan wiring."""
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.engine.runner import GameRunner
from app.store.memory_store import (
    MemoryEventStore, MemoryGameRepo, MemoryTruthStore, MemoryDecisionStore,
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.events = MemoryEventStore()
    app.state.repo = MemoryGameRepo()
    app.state.truth = MemoryTruthStore()
    app.state.decisions = MemoryDecisionStore()
    app.state.runner = GameRunner(
        app.state.repo, app.state.events, app.state.truth, app.state.decisions,
    )
    yield


def create_app() -> FastAPI:
    app = FastAPI(title="Agent Society API", version="0.2.0", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    from app.api.routes import games as games_routes
    app.include_router(games_routes.router)

    @app.get("/api/health")
    def health() -> dict:
        return {"status": "ok"}

    return app


app = create_app()
```

- [ ] **Step 4: Run test to verify it passes**

Run: `cd backend && python -m pytest tests/test_rest.py -q`
Expected: PASS (2 tests)

- [ ] **Step 5: Commit**

```bash
git add backend/app/config.py backend/app/api/ backend/app/main.py backend/tests/test_rest.py
git commit -m "feat(backend): REST games routes + app factory wiring

Co-Authored-By: Claude Code <claude-code@novomind.com>"
```

---

### Task 7: WebSocket watch route (backfill + live + replay + resume)

**Files:**
- Create: `backend/app/api/ws/__init__.py`
- Create: `backend/app/api/ws/games.py`
- Modify: `backend/app/main.py` (include the WS router)
- Create: `backend/tests/test_ws.py`

**Interfaces:**
- Consumes: `MemoryEventStore.subscribe/range`, `MemoryGameRepo.get` (Task 2), app wiring (Task 6)
- Produces: WebSocket route `GET /ws/games/{game_id}` with optional `?after_seq=<int>` (default 0, `ge=0`). Behavior: accept → if game unknown, close (code 4404) → register subscriber → send backfill `range(after_seq)` → tail live events with `seq > last_sent` until the stream closes.

- [ ] **Step 1: Write the failing test**

Create `backend/tests/test_ws.py`:
```python
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect
import pytest

from app.main import app


def _drain_to_end(ws):
    events = []
    while True:
        ev = ws.receive_json()
        events.append(ev)
        if ev["type"] == "game.ended":
            return events


def _create(client):
    return client.post("/api/games", json={"game_type": "werewolf"}).json()["game_id"]


def test_watch_streams_full_ordered_sequence():
    with TestClient(app) as client:
        gid = _create(client)
        with client.websocket_connect(f"/ws/games/{gid}") as ws:
            events = _drain_to_end(ws)
        seqs = [e["seq"] for e in events]
        assert seqs == sorted(seqs)
        assert seqs[0] == 1
        assert events[0]["type"] == "game.created"
        assert events[-1]["type"] == "game.ended"


def test_replay_after_game_ended():
    with TestClient(app) as client:
        gid = _create(client)
        with client.websocket_connect(f"/ws/games/{gid}") as ws:
            _drain_to_end(ws)  # finish the game
        with client.websocket_connect(f"/ws/games/{gid}") as ws2:
            replay = _drain_to_end(ws2)
        assert replay[0]["seq"] == 1 and replay[-1]["type"] == "game.ended"


def test_resume_after_seq_skips_earlier_events():
    with TestClient(app) as client:
        gid = _create(client)
        with client.websocket_connect(f"/ws/games/{gid}") as ws:
            _drain_to_end(ws)
        with client.websocket_connect(f"/ws/games/{gid}?after_seq=3") as ws2:
            resumed = _drain_to_end(ws2)
        assert all(e["seq"] > 3 for e in resumed)


def test_unknown_game_is_closed():
    with TestClient(app) as client:
        with pytest.raises(WebSocketDisconnect):
            with client.websocket_connect("/ws/games/nope") as ws:
                ws.receive_json()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd backend && python -m pytest tests/test_ws.py -q`
Expected: FAIL — no `/ws/games/{id}` route.

- [ ] **Step 3: Write the WS route and wire it**

Create empty `backend/app/api/ws/__init__.py`. Create `backend/app/api/ws/games.py`:
```python
from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect

router = APIRouter()


@router.websocket("/ws/games/{game_id}")
async def watch_game(websocket: WebSocket, game_id: str, after_seq: int = Query(0, ge=0)) -> None:
    repo = websocket.app.state.repo
    events = websocket.app.state.events

    await websocket.accept()
    if await repo.get(game_id) is None:
        await websocket.close(code=4404)
        return

    last = after_seq
    async with events.subscribe(game_id) as live:
        for envelope in await events.range(game_id, after_seq):
            await websocket.send_json(envelope)
            last = envelope["seq"]
        try:
            async for envelope in live:
                if envelope["seq"] > last:
                    await websocket.send_json(envelope)
                    last = envelope["seq"]
        except WebSocketDisconnect:
            pass
```

In `backend/app/main.py`, inside `create_app()` after including the games router, add:
```python
    from app.api.ws import games as games_ws
    app.include_router(games_ws.router)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `cd backend && python -m pytest tests/test_ws.py -q`
Expected: PASS (4 tests)

- [ ] **Step 5: Commit**

```bash
git add backend/app/api/ws/ backend/app/main.py backend/tests/test_ws.py
git commit -m "feat(backend): WS watch route — backfill, live tail, replay, resume

Co-Authored-By: Claude Code <claude-code@novomind.com>"
```

---

### Task 8: Full-suite verification, docs, manual smoke

**Files:**
- Create: `backend/CLAUDE.md`
- Modify: `README.md` (update the backend run section — the demo game is now watchable)

**Interfaces:**
- Consumes: everything above. No new code interfaces.

- [ ] **Step 1: Run the whole suite**

Run: `cd backend && python -m pytest -q`
Expected: PASS — all tests from Tasks 1–7 green (24 tests).

- [ ] **Step 2: Manual smoke test**

Run (terminal A): `cd backend && uvicorn app.main:app --reload`
Run (terminal B):
```bash
curl -s http://127.0.0.1:8000/api/health
curl -s -X POST http://127.0.0.1:8000/api/games -H 'content-type: application/json' -d '{"game_type":"werewolf"}'
curl -s http://127.0.0.1:8000/api/games
```
Expected: health `{"status":"ok"}`; POST returns a `GameSummary` with a `game_id`; list includes it with `status` `ended` (the demo game finishes near-instantly). Optionally connect the frontend (`npm run dev`) and confirm the demo game renders.

- [ ] **Step 3: Write `backend/CLAUDE.md` (stub, grows in M2/M3)**

Create `backend/CLAUDE.md`:
```markdown
# Backend — Agent Society engine

FastAPI service that runs games and streams their events. REST creates/controls games;
a one-way WebSocket streams events to watchers. See root `CLAUDE.md` for the event contract.

## Run
    cd backend
    pip install -r requirements.txt
    uvicorn app.main:app --reload          # http://127.0.0.1:8000
    python -m pytest                       # tests

## Layout (`app/`)
- `events/schemas.py`  — Pydantic mirror of `frontend/app/types/events.ts` (do not drift)
- `store/memory_store.py` — in-memory EventStore/GameRepo/Truth/Decision (Redis is a later drop-in)
- `engine/` — `GameContext`, `GameDefinition`, `runner`, `registry`
- `players/` — `Player` protocol, `MockPlayer` (QwenPlayer lands in M3)
- `games/` — game definitions (M1: `demo` registered as `werewolf`; M2 swaps in the real engine)
- `api/routes/games.py` — REST; `api/ws/games.py` — WS watch

## Rules
- The event stream is the source of truth; the WS is one-way (server → client).
- Ground truth + decision telemetry live in private stores, never on the public stream.
- A game runs as an asyncio task started at `POST /api/games` (no watcher required).
- Each milestone keeps every iteration independently testable (TDD).
```

- [ ] **Step 4: Update `README.md` backend section**

Replace the line `> **Status:** hello-world boilerplate...` context and the "try /api/hello" note with a short note that `POST /api/games {"game_type":"werewolf"}` starts a demo game watchable over `ws://127.0.0.1:8000/ws/games/{id}`. Keep the venv/install/run commands.

- [ ] **Step 5: Commit**

```bash
git add backend/CLAUDE.md README.md
git commit -m "docs(backend): backend CLAUDE.md + README watch-path update (M1 complete)

Co-Authored-By: Claude Code <claude-code@novomind.com>"
```

---

## Self-Review

**Spec coverage:**
- AC1 contract mirror → Task 1 (round-trip + invalid rejection). ✓
- AC2 create & autostart → Task 6 (`POST` starts the runner) + Task 5 (runner spawns task). ✓
- AC3 listing → Task 6 (`GET /api/games`, `/{id}`, 404). ✓
- AC4 live watch → Task 7 (`test_watch_streams_full_ordered_sequence`). ✓
- AC5 replay / late join → Task 7 (`test_replay_after_game_ended`). ✓
- AC6 resume by seq → Task 7 (`test_resume_after_seq_skips_earlier_events`, int-only query param). ✓
- AC7 isolation → Task 5 (`test_crashing_game_is_isolated`). ✓
- AC8 telemetry seam → Task 3 (`test_record_decision_is_private`). ✓
- Stores/interfaces (§4) → Task 2. ✓  Demo game (§5) → Task 5. ✓  Docs (§8) → Task 8. ✓

**Placeholder scan:** No TBD/TODO; every code step shows complete code; every test step shows the assertions. ✓

**Type consistency:** `GameContext(game_id, events, truth, decisions)` constructed identically in Task 5 runner and Task 3 tests. `events.subscribe/range/close/next_seq/append` names match across Tasks 2/3/5/7. `AgentDecision(message, action, telemetry)` consistent Tasks 4/5. `registry.is_registered/create_game/register` consistent Tasks 5/6. `repo.create/get/list/set_status` consistent Tasks 2/5/6. ✓

**Note on M1 demo game type:** The demo game intentionally registers under and emits `game_type: "werewolf"` (a valid contract value) rather than introducing `"demo"`, so `events.ts` is untouched. M2 replaces the `"werewolf"` registry binding with the real `WerewolfGame`.
