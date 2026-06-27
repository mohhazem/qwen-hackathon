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


from app.games.werewolf.observation import ActionSpace, Observation
from app.players.human import HumanPlayer
from app.store.human_sessions import HumanSessions
from app.events import audience as aud


def _obs():
    return Observation(self_id="aldric", self_role="villager", phase="day_vote", round=2,
                       roster=[], allies=[], transcript=[])


async def test_ask_emits_input_requested_for_human_then_returns_decision():
    events = MemoryEventStore()
    ctx = GameContext("g", events, MemoryTruthStore(), MemoryDecisionStore())
    sessions = HumanSessions()
    sess = sessions.create("g", "aldric")
    player = HumanPlayer("aldric", sess.token, sessions, timeout=5)
    space = ActionSpace(action_type="day_vote", targets=["bram"], allow_abstain=True)

    import asyncio
    from app.players.base import AgentDecision

    async def answer():
        await asyncio.sleep(0)
        sess.pending.future.set_result(AgentDecision(action={"type": "day_vote", "target": "bram"}))

    decision, _ = await asyncio.gather(ctx.ask(player, _obs(), space), answer())
    log = await events.range("g")
    assert [e["type"] for e in log] == ["game.input_requested"]
    assert log[0]["payload"] == {"seat": "aldric", "round": 2, "action": "day_vote",
                                 "targets": ["bram"], "allow_abstain": True,
                                 "deadline_ts": log[0]["payload"]["deadline_ts"]}
    assert events.audience_for("g", 1) == aud.private_to("aldric")
    assert decision.action == {"type": "day_vote", "target": "bram"}


async def test_ask_does_not_emit_for_non_human():
    events = MemoryEventStore()
    ctx = GameContext("g", events, MemoryTruthStore(), MemoryDecisionStore())
    from app.players.mock import ScriptedPlayer
    space = ActionSpace(action_type="day_vote", targets=["b"], allow_abstain=True)
    await ctx.ask(ScriptedPlayer("a", {"day_vote": {"target": "b"}}), _obs(), space)
    assert await events.range("g") == []  # no input_requested for scripted/LLM players
