# backend/tests/test_werewolf_engine.py
from app.engine.context import GameContext
from app.engine.runner import GameRunner
from app.events.schemas import AgentInfo, GameSummary
from app.games.werewolf.config import WerewolfConfig
from app.games.werewolf.engine import WerewolfGame
from app.players.mock import ScriptedPlayer
from app.store.memory_store import (
    MemoryDecisionStore,
    MemoryEventStore,
    MemoryGameRepo,
    MemoryTruthStore,
)

ROSTER = [AgentInfo(id=i, name=i.upper(), persona="p") for i in ("a", "b", "c", "d")]
ROLES = {"a": "werewolf", "b": "villager", "c": "seer", "d": "villager"}


def _ctx_events():
    events = MemoryEventStore()
    return GameContext("g", events, MemoryTruthStore(), MemoryDecisionStore()), events


def _village_win_players():
    # wolf 'a' kills 'b' at night; town lynches the wolf 'a' by day -> village wins
    return {
        "a": ScriptedPlayer("a", {"wolf_chat": {"message": "b sleeps first"},
                                  "night_kill_vote": {"target": "b"},
                                  "speak": {"message": "trust me"}, "day_vote": {"target": "c"}}),
        "b": ScriptedPlayer("b", {}),
        "c": ScriptedPlayer("c", {"seer_check": {"target": "a"},
                                  "speak": {"message": "a is the wolf"}, "day_vote": {"target": "a"}}),
        "d": ScriptedPlayer("d", {"speak": {"message": "I follow the seer"}, "day_vote": {"target": "a"}}),
    }


async def test_full_game_village_win_exact_timeline():
    ctx, events = _ctx_events()
    game = WerewolfGame(WerewolfConfig(roster=ROSTER, roles=ROLES), players=_village_win_players())
    outcome = await game.play(ctx)
    assert outcome.winner == "village"
    types = [e["type"] for e in await events.range("g")]
    assert types == [
        "game.created",
        "game.phase_changed", "agent.message", "agent.vote", "agent.message", "agent.eliminated",  # night
        "game.phase_changed", "agent.message", "agent.message", "agent.message",                    # discussion (a,c,d)
        "game.phase_changed", "agent.vote", "agent.vote", "agent.vote", "agent.eliminated",          # vote -> a out
        "game.ended",
    ]
    log = await events.range("g")
    assert log[-1]["payload"]["winner"] == "village"
    assert {r["agent_id"] for r in log[-1]["payload"]["reveals"]} == {"a", "b", "c", "d"}


async def test_full_game_werewolf_win():
    ctx, events = _ctx_events()
    players = {
        "a": ScriptedPlayer("a", {"night_kill_vote": {"target": "b"},
                                  "speak": {"message": "it's d"}, "day_vote": {"target": "d"}}),
        "b": ScriptedPlayer("b", {}),
        "c": ScriptedPlayer("c", {"seer_check": {"target": "a"},
                                  "speak": {"message": "hmm"}, "day_vote": {"target": "d"}}),
        "d": ScriptedPlayer("d", {"speak": {"message": "not me"}, "day_vote": {"target": "c"}}),
    }
    game = WerewolfGame(WerewolfConfig(roster=ROSTER, roles=ROLES), players=players)
    outcome = await game.play(ctx)
    # night: b killed; day: d voted out (a,c vote d; d votes c) -> alive a(wolf),c -> parity
    assert outcome.winner == "werewolves"


async def test_hidden_role_safety_structural():
    ctx, events = _ctx_events()
    game = WerewolfGame(WerewolfConfig(roster=ROSTER, roles=ROLES), players=_village_win_players())
    await game.play(ctx)
    log = await events.range("g")
    created = next(e for e in log if e["type"] == "game.created")
    assert all("role" not in a for a in created["payload"]["agents"])
    role_carrying = [e for e in log if "reveals" in e.get("payload", {})]
    assert [e["type"] for e in role_carrying] == ["game.ended"]


async def test_max_rounds_cap_yields_stalemate():
    # everyone abstains every vote forever -> no progress -> capped
    abstain = {i: ScriptedPlayer(i, {}) for i in ("a", "b", "c", "d")}
    cfg = WerewolfConfig(roster=ROSTER, roles=ROLES, max_rounds=2)
    game = WerewolfGame(cfg, players=abstain)
    ctx, events = _ctx_events()
    outcome = await game.play(ctx)
    assert outcome.winner == "stalemate"
    assert game.state.round == 2


async def test_determinism_same_scenario_same_timeline():
    seqs = []
    for _ in range(2):
        ctx, events = _ctx_events()
        game = WerewolfGame(WerewolfConfig(roster=ROSTER, roles=ROLES), players=_village_win_players())
        await game.play(ctx)
        seqs.append([(e["type"], e["payload"]) for e in await events.range("g")])
    assert seqs[0] == seqs[1]


async def test_registry_runs_werewolf_engine_through_watch_path():
    events, repo, truth, decisions = (
        MemoryEventStore(), MemoryGameRepo(), MemoryTruthStore(), MemoryDecisionStore())
    from app.engine import registry
    await repo.create(GameSummary(game_id="g", game_type="werewolf", status="created", created_at="t"))
    runner = GameRunner(repo, events, truth, decisions)
    game = registry.create_game("werewolf")
    assert isinstance(game, WerewolfGame)
    await runner.start("g", game)
    await runner._tasks["g"]
    log = await events.range("g")
    assert log[0]["type"] == "game.created" and log[-1]["type"] == "game.ended"
    assert log[-1]["payload"]["winner"] in ("village", "werewolves", "stalemate")
    assert (await repo.get("g")).status == "ended"
