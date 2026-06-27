from app.engine.context import GameContext
from app.games.werewolf.config import WerewolfConfig
from app.games.werewolf.engine import WerewolfGame
from app.players.qwen_errors import QwenTerminalError
from app.store.memory_store import MemoryDecisionStore, MemoryEventStore, MemoryTruthStore


class TerminalPlayer:
    """A player that fails terminally on its first decision."""
    def __init__(self, id): self.id = id
    async def decide(self, observation=None, action_space=None):
        raise QwenTerminalError("quota gone", code="AllocationQuota")


async def test_play_emits_game_error_and_stops_on_terminal():
    cfg = WerewolfConfig(seed=7)
    players = {a.id: TerminalPlayer(a.id) for a in cfg.roster}
    events = MemoryEventStore()
    ctx = GameContext("g", events, MemoryTruthStore(), MemoryDecisionStore())
    outcome = await WerewolfGame(cfg, players=players).play(ctx)

    log = await events.range("g")
    types = [e["type"] for e in log]
    assert "game.error" in types
    assert "game.ended" not in types          # aborted, not ended
    err = next(e for e in log if e["type"] == "game.error")
    assert err["payload"]["code"] == "AllocationQuota"
    assert outcome.winner == "aborted"
