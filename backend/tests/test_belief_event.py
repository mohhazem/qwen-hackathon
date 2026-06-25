import json

from pydantic import TypeAdapter

from app.engine.context import GameContext
from app.events.schemas import GameEvent
from app.games.werewolf.config import WerewolfConfig
from app.games.werewolf.engine import WerewolfGame
from app.players.mock import ScriptedPlayer, random_legal_policy
from app.players.qwen_player import QwenPlayer
from app.store.memory_store import MemoryDecisionStore, MemoryEventStore, MemoryTruthStore
from app.events.schemas import AgentInfo
from tests.fakes import FakeClient

ROSTER = [AgentInfo(id=i, name=i.upper(), persona="p") for i in ("a", "b", "c", "d")]


def test_schema_validates_belief_event():
    env = {
        "seq": 1, "game_id": "g", "type": "agent.belief_updated", "ts": "t",
        "payload": {"agent_id": "a", "round": 2, "beliefs": {
            "suspicion": {"b": 0.7}, "known_facts": ["b is loud"], "notes": "n", "strategy": "s"}},
    }
    event = TypeAdapter(GameEvent).validate_python(env)
    assert event.type == "agent.belief_updated"
    assert event.payload.beliefs.suspicion == {"b": 0.7}


async def test_engine_emits_belief_event_on_qwen_turn():
    events = MemoryEventStore()
    ctx = GameContext("g", events, MemoryTruthStore(), MemoryDecisionStore())
    cfg = WerewolfConfig(roster=ROSTER, roles={"a": "werewolf", "b": "villager", "c": "seer", "d": "villager"})
    reply = json.dumps({"updated_beliefs": {"suspicion": {"b": 0.6}}, "message": "morning"})
    players = {a.id: QwenPlayer(a.id, FakeClient(reply)) for a in ROSTER}
    game = WerewolfGame(cfg, players=players)
    game.state.round = 1
    await game._run_day_discussion(ctx)
    log = await events.range("g")
    beliefs = [e for e in log if e["type"] == "agent.belief_updated"]
    assert len(beliefs) == 4  # one per living speaker
    assert beliefs[0]["payload"]["agent_id"] == "a"
    assert beliefs[0]["payload"]["beliefs"]["suspicion"] == {"b": 0.6}
    # Lock the full BE/FE mirror shape against drift.
    assert set(beliefs[0]["payload"]["beliefs"]) == {"suspicion", "known_facts", "notes", "strategy"}
    assert beliefs[0]["payload"]["beliefs"]["known_facts"] == []  # FakeClient reply has none; defaults to []


async def test_scripted_players_emit_no_belief_events():
    events = MemoryEventStore()
    ctx = GameContext("g", events, MemoryTruthStore(), MemoryDecisionStore())
    cfg = WerewolfConfig(roster=ROSTER, roles={"a": "werewolf", "b": "villager", "c": "seer", "d": "villager"})
    players = {a.id: ScriptedPlayer(a.id, {}) for a in ROSTER}
    game = WerewolfGame(cfg, players=players)
    game.state.round = 1
    await game._run_day_discussion(ctx)
    log = await events.range("g")
    assert not any(e["type"] == "agent.belief_updated" for e in log)


async def test_callable_policy_scripted_players_emit_no_belief_events():
    events = MemoryEventStore()
    ctx = GameContext("g", events, MemoryTruthStore(), MemoryDecisionStore())
    cfg = WerewolfConfig(roster=ROSTER, roles={"a": "werewolf", "b": "villager", "c": "seer", "d": "villager"})
    players = {a.id: ScriptedPlayer(a.id, random_legal_policy(1)) for a in ROSTER}
    game = WerewolfGame(cfg, players=players)
    game.state.round = 1
    await game._run_day_discussion(ctx)
    log = await events.range("g")
    assert not any(e["type"] == "agent.belief_updated" for e in log)


async def test_fallback_turn_emits_no_belief_event():
    events = MemoryEventStore()
    ctx = GameContext("g", events, MemoryTruthStore(), MemoryDecisionStore())
    cfg = WerewolfConfig(roster=ROSTER, roles={"a": "werewolf", "b": "villager", "c": "seer", "d": "villager"})
    players = {a.id: QwenPlayer(a.id, FakeClient(TimeoutError("slow"))) for a in ROSTER}
    game = WerewolfGame(cfg, players=players)
    game.state.round = 1
    await game._run_day_discussion(ctx)
    log = await events.range("g")
    assert not any(e["type"] == "agent.belief_updated" for e in log)
