"""GameContext — the surface a GameDefinition.play() drives the game through."""
from datetime import datetime, timezone

from pydantic import BaseModel, TypeAdapter

from app.events.audience import private_to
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

    async def emit(self, type: str, payload, audience: dict | None = None) -> dict:
        data = payload.model_dump() if isinstance(payload, BaseModel) else dict(payload)
        seq = await self._events.next_seq(self.game_id)
        envelope = {"seq": seq, "game_id": self.game_id, "type": type,
                    "ts": self._now(), "payload": data}
        _event_adapter.validate_python(envelope)  # enforce the contract at the source
        await self._events.append(self.game_id, envelope, audience)
        return envelope

    async def set_phase(self, phase: str, round: int) -> dict:
        return await self.emit("game.phase_changed", {"phase": phase, "round": round})

    async def ask(self, player, observation=None, action_space=None):
        if getattr(player, "is_human", False):
            player.arm(action_space)  # register the pending turn before announcing
            await self.emit("game.input_requested", player.prompt_payload(observation, action_space),
                            audience=private_to(player.id))
        return await player.decide(observation, action_space)

    async def record_decision(self, decision: dict) -> None:
        await self._decisions.record(self.game_id, decision)

    @property
    def truth(self) -> _TruthView:
        return _TruthView(self._truth, self.game_id)
