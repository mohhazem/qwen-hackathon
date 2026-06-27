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


from app.events import audience as aud


async def test_emit_records_audience():
    events = MemoryEventStore()
    ctx = GameContext("g", events, MemoryTruthStore(), MemoryDecisionStore())
    await ctx.emit("agent.message", {"agent_id": "a", "text": "hi", "channel": "private"},
                   audience=aud.shared("a"))
    assert events.audience_for("g", 1) == aud.shared("a")
