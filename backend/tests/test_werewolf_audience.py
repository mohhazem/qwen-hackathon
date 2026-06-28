# backend/tests/test_werewolf_audience.py
from app.engine.context import GameContext
from app.events import audience as aud
from app.events.schemas import AgentInfo
from app.games.werewolf.config import WerewolfConfig
from app.games.werewolf.engine import WerewolfGame
from app.players.mock import ScriptedPlayer
from app.store.memory_store import MemoryDecisionStore, MemoryEventStore, MemoryTruthStore

ROSTER = [AgentInfo(id=i, name=i.upper(), persona="p") for i in ("a", "b", "c", "d")]
ROLES = {"a": "werewolf", "b": "villager", "c": "seer", "d": "villager"}


def _ctx():
    events = MemoryEventStore()
    return GameContext("g", events, MemoryTruthStore(), MemoryDecisionStore()), events


def _players():
    return {
        "a": ScriptedPlayer("a", {"wolf_chat": {"message": "b first"},
                                  "night_kill_vote": {"target": "b"}}),
        "b": ScriptedPlayer("b", {}),
        "c": ScriptedPlayer("c", {"seer_check": {"target": "a"}}),
        "d": ScriptedPlayer("d", {}),
    }


async def test_night_events_are_scoped_to_wolves_and_seer():
    ctx, events = _ctx()
    game = WerewolfGame(WerewolfConfig(roster=ROSTER, roles=ROLES), players=_players())
    game.state.round = 1
    await game._run_night(ctx)
    log = await events.range("g")
    by_type = {}
    for e in log:
        by_type.setdefault(e["type"], []).append(e)

    wolf_chat = next(e for e in by_type["agent.message"] if e["payload"]["agent_id"] == "a")
    assert events.audience_for("g", wolf_chat["seq"]) == aud.shared("a")        # only wolf 'a'

    kill_vote = by_type["agent.vote"][0]
    assert events.audience_for("g", kill_vote["seq"]) == aud.shared("a")        # night vote -> wolves

    vision = next(e for e in by_type["agent.message"] if e["payload"]["agent_id"] == "c")
    assert events.audience_for("g", vision["seq"]) == aud.shared("c")           # seer 'c' only

    elim = by_type["agent.eliminated"][0]
    assert events.audience_for("g", elim["seq"]) == aud.PUBLIC                  # death is public


async def test_day_vote_and_phase_are_public_beliefs_spectator_only():
    ctx, events = _ctx()
    import json

    from app.players.qwen_player import QwenPlayer
    from tests.fakes import FakeClient
    reply = json.dumps({"updated_beliefs": {"suspicion": {"b": 0.6}}, "message": "morning"})
    players = {a.id: QwenPlayer(a.id, FakeClient(reply)) for a in ROSTER}
    game = WerewolfGame(WerewolfConfig(roster=ROSTER, roles=ROLES), players=players)
    game.state.round = 1
    await game._run_day_discussion(ctx)
    log = await events.range("g")
    speak = next(e for e in log if e["type"] == "agent.message")
    assert events.audience_for("g", speak["seq"]) == aud.PUBLIC
    belief = next(e for e in log if e["type"] == "agent.belief_updated")
    assert events.audience_for("g", belief["seq"]) == aud.spectator_only()
