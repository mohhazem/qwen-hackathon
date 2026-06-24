from app.engine.context import GameContext
from app.games.werewolf.engine import WerewolfGame
from app.games.werewolf.config import WerewolfConfig
from app.players.mock import ScriptedPlayer
from app.store.memory_store import MemoryEventStore, MemoryTruthStore, MemoryDecisionStore
from app.events.schemas import AgentInfo

ROSTER = [AgentInfo(id=i, name=i.upper(), persona="p") for i in ("a", "b", "c", "d")]
ROLES = {"a": "werewolf", "b": "villager", "c": "seer", "d": "villager"}


def _ctx_events():
    events = MemoryEventStore()
    return GameContext("g", events, MemoryTruthStore(), MemoryDecisionStore()), events


async def test_discussion_each_living_agent_speaks_once_in_order():
    ctx, events = _ctx_events()
    players = {i: ScriptedPlayer(i, {"speak": {"message": f"I am {i}"}}) for i in ("a", "b", "c", "d")}
    game = WerewolfGame(WerewolfConfig(roster=ROSTER, roles=ROLES), players=players)
    game.state.round = 1
    await game._run_day_discussion(ctx)
    msgs = [e for e in await events.range("g") if e["type"] == "agent.message"]
    assert [m["payload"]["agent_id"] for m in msgs] == ["a", "b", "c", "d"]
    assert all(m["payload"]["channel"] == "public" for m in msgs)


async def test_day_vote_unique_max_is_voted_out():
    ctx, events = _ctx_events()
    players = {
        "a": ScriptedPlayer("a", {"day_vote": {"target": "b"}}),
        "b": ScriptedPlayer("b", {"day_vote": {"target": "a"}}),
        "c": ScriptedPlayer("c", {"day_vote": {"target": "a"}}),
        "d": ScriptedPlayer("d", {"day_vote": {"target": "a"}}),
    }
    game = WerewolfGame(WerewolfConfig(roster=ROSTER, roles=ROLES), players=players)
    game.state.round = 1
    await game._run_day_vote(ctx)
    elim = [e for e in await events.range("g") if e["type"] == "agent.eliminated"]
    assert len(elim) == 1 and elim[0]["payload"] == {"agent_id": "a", "reason": "voted_out"}
    assert not game.state.is_alive("a")


async def test_day_vote_tie_eliminates_nobody():
    ctx, events = _ctx_events()
    players = {
        "a": ScriptedPlayer("a", {"day_vote": {"target": "b"}}),
        "b": ScriptedPlayer("b", {"day_vote": {"target": "a"}}),
        "c": ScriptedPlayer("c", {"day_vote": {"target": "d"}}),
        "d": ScriptedPlayer("d", {"day_vote": {"target": "c"}}),
    }
    game = WerewolfGame(WerewolfConfig(roster=ROSTER, roles=ROLES), players=players)
    game.state.round = 1
    await game._run_day_vote(ctx)
    assert not any(e["type"] == "agent.eliminated" for e in await events.range("g"))
    assert game.state.living() == ["a", "b", "c", "d"]
