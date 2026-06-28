from app.engine.context import GameContext
from app.events.schemas import AgentInfo
from app.games.werewolf.config import WerewolfConfig
from app.games.werewolf.engine import WerewolfGame
from app.players.mock import ScriptedPlayer
from app.store.memory_store import MemoryDecisionStore, MemoryEventStore, MemoryTruthStore

ROSTER = [AgentInfo(id=i, name=i.upper(), persona="p") for i in ("a", "b", "c", "d")]


def _game(players):
    cfg = WerewolfConfig(roster=ROSTER, roles={"a": "werewolf", "b": "villager", "c": "seer", "d": "villager"})
    return WerewolfGame(cfg, players=players)


async def test_night_kill_and_seer_check_emit_expected_events():
    events = MemoryEventStore()
    ctx = GameContext("g", events, MemoryTruthStore(), MemoryDecisionStore())
    players = {
        "a": ScriptedPlayer("a", {"wolf_chat": {"message": "take b"}, "night_kill_vote": {"target": "b"}}),
        "b": ScriptedPlayer("b", {}),
        "c": ScriptedPlayer("c", {"seer_check": {"target": "a"}}),
        "d": ScriptedPlayer("d", {}),
    }
    game = _game(players)
    game.state.round = 1
    await game._run_night(ctx)
    log = await events.range("g")
    types = [e["type"] for e in log]
    assert types == ["game.phase_changed", "agent.message", "agent.vote", "agent.message", "agent.eliminated"]
    assert log[0]["payload"] == {"phase": "night", "round": 1}
    assert log[1]["payload"] == {"agent_id": "a", "text": "take b", "channel": "private"}  # wolf chat
    assert log[2]["payload"] == {"voter_id": "a", "target_id": "b"}                          # kill vote
    assert log[3]["payload"]["channel"] == "private" and "werewolf" in log[3]["payload"]["text"]  # seer result
    assert log[4]["payload"] == {"agent_id": "b", "reason": "killed"}
    assert not game.state.is_alive("b")


async def test_night_kill_tie_produces_no_kill():
    # two wolves split their vote -> tie -> nobody dies
    events = MemoryEventStore()
    ctx = GameContext("g", events, MemoryTruthStore(), MemoryDecisionStore())
    cfg = WerewolfConfig(roster=ROSTER, roles={"a": "werewolf", "b": "werewolf", "c": "seer", "d": "villager"})
    players = {
        "a": ScriptedPlayer("a", {"night_kill_vote": {"target": "c"}}),
        "b": ScriptedPlayer("b", {"night_kill_vote": {"target": "d"}}),
        "c": ScriptedPlayer("c", {"seer_check": {"target": "a"}}),
        "d": ScriptedPlayer("d", {}),
    }
    game = WerewolfGame(cfg, players=players)
    game.state.round = 1
    await game._run_night(ctx)
    types = [e["type"] for e in await events.range("g")]
    assert "agent.eliminated" not in types
    assert game.state.living() == ["a", "b", "c", "d"]


async def test_night_kill_and_phase_reach_the_agent_transcript():
    # The agent's WORKING MEMORY (visible transcript) — not just the god-view stream —
    # must record who died and that night happened, or agents reason about dead players.
    events = MemoryEventStore()
    ctx = GameContext("g", events, MemoryTruthStore(), MemoryDecisionStore())
    players = {
        "a": ScriptedPlayer("a", {"wolf_chat": {"message": "take b"}, "night_kill_vote": {"target": "b"}}),
        "b": ScriptedPlayer("b", {}),
        "c": ScriptedPlayer("c", {"seer_check": {"target": "a"}}),
        "d": ScriptedPlayer("d", {}),
    }
    game = _game(players)
    game.state.round = 1
    await game._run_night(ctx)
    seen = game._tx.visible_to(game.state, "d")  # a living villager
    types = [e["type"] for e in seen]
    assert "agent.eliminated" in types
    assert "game.phase_changed" in types
    elim = next(e for e in seen if e["type"] == "agent.eliminated")
    assert elim["payload"] == {"agent_id": "b", "reason": "killed"}


async def test_illegal_kill_target_is_clamped_or_abstained():
    # wolf names a dead/illegal target -> engine must not kill an illegal target
    events = MemoryEventStore()
    ctx = GameContext("g", events, MemoryTruthStore(), MemoryDecisionStore())
    players = {
        "a": ScriptedPlayer("a", {"night_kill_vote": {"target": "a"}}),  # a wolf can't kill a wolf
        "b": ScriptedPlayer("b", {}),
        "c": ScriptedPlayer("c", {"seer_check": {"target": "b"}}),
        "d": ScriptedPlayer("d", {}),
    }
    game = _game(players)
    game.state.round = 1
    await game._run_night(ctx)
    # 'a' is not a legal kill target; allow_abstain is True -> no kill, nobody illegal dies
    assert game.state.is_alive("a")
    elim = [e for e in await events.range("g") if e["type"] == "agent.eliminated"]
    assert all(e["payload"]["agent_id"] != "a" for e in elim)
