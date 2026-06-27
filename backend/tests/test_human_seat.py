from app.engine.context import GameContext
from app.events import audience as aud
from app.games.werewolf.config import WerewolfConfig, assign_roles_with_human
from app.games.werewolf.engine import WerewolfGame
from app.players.human import HumanPlayer, HumanSpec
from app.store.human_sessions import HumanSessions
from app.store.memory_store import MemoryDecisionStore, MemoryEventStore, MemoryTruthStore


def test_assign_roles_with_human_pins_seat_and_covers_roster():
    cfg = WerewolfConfig()  # default 8-seat roster + counts
    seat = cfg.roster[0].id
    roles = assign_roles_with_human(cfg, seat, "werewolf")
    assert roles[seat] == "werewolf"
    assert set(roles) == {a.id for a in cfg.roster}
    counts = {r: list(roles.values()).count(r) for r in ("werewolf", "seer", "villager")}
    assert counts == cfg.counts  # census preserved


def test_constructing_with_human_seats_a_humanplayer_and_pins_role():
    sessions = HumanSessions()
    spec = HumanSpec(game_id="g", sessions=sessions, role="seer", timeout=5)
    game = WerewolfGame(human=spec)
    seat = game.human_seat
    assert seat == game.config.roster[0].id
    assert isinstance(game._players[seat], HumanPlayer)
    assert game.roles[seat] == "seer"
    assert game.human_token and sessions.get(game.human_token).seat == seat


async def test_play_emits_private_role_reveal_at_start():
    sessions = HumanSessions()
    spec = HumanSpec(game_id="g", sessions=sessions, role="werewolf", timeout=5)
    game = WerewolfGame(human=spec)
    # short-circuit: only check the opening emits, not a full game
    events = MemoryEventStore()
    ctx = GameContext("g", events, MemoryTruthStore(), MemoryDecisionStore())
    await game._emit_opening(ctx)  # helper extracted in step 3
    log = await events.range("g")
    reveal = next(e for e in log if e["type"] == "agent.role_assigned")
    assert reveal["payload"]["seat"] == game.human_seat
    assert reveal["payload"]["role"] == "werewolf"
    assert sorted(reveal["payload"]["allies"]) == sorted(
        w for w in game._wolf_seats if w != game.human_seat)
    assert events.audience_for("g", reveal["seq"]) == aud.private_to(game.human_seat)


def test_registry_forwards_options():
    from app.engine import registry
    sessions = HumanSessions()
    game = registry.create_game("werewolf", human=HumanSpec(game_id="g", sessions=sessions))
    assert isinstance(game, WerewolfGame) and game.human_seat == game.config.roster[0].id
    assert registry.create_game("werewolf").human_seat is None  # watch-only unchanged
