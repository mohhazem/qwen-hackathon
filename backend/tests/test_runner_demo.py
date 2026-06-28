from app.engine import registry
from app.engine.runner import GameRunner
from app.events.schemas import GameSummary
from app.games.demo.game import DemoGame
from app.store.memory_store import (
    MemoryDecisionStore,
    MemoryEventStore,
    MemoryGameRepo,
    MemoryTruthStore,
)


def _stores():
    return MemoryEventStore(), MemoryGameRepo(), MemoryTruthStore(), MemoryDecisionStore()


async def test_demo_game_emits_full_event_sequence():
    events, repo, truth, decisions = _stores()
    await repo.create(GameSummary(game_id="g", game_type="werewolf", status="created", created_at="t"))
    runner = GameRunner(repo, events, truth, decisions)
    await runner.start("g", DemoGame())
    await runner._tasks["g"]  # await loop completion
    types = [e["type"] for e in await events.range("g")]
    assert types == [
        "game.created", "game.phase_changed", "agent.message", "agent.message",
        "game.phase_changed", "agent.vote", "agent.eliminated", "game.ended",
    ]
    assert [e["seq"] for e in await events.range("g")] == list(range(1, 9))
    assert (await repo.get("g")).status == "ended"
    assert events._closed["g"] is True


async def test_crashing_game_is_isolated():
    class Boom:
        game_type = "werewolf"
        async def play(self, ctx):
            await ctx.emit("game.created", {"game_type": "werewolf", "agents": []})
            raise RuntimeError("boom")

    events, repo, truth, decisions = _stores()
    await repo.create(GameSummary(game_id="g", game_type="werewolf", status="created", created_at="t"))
    runner = GameRunner(repo, events, truth, decisions)
    await runner.start("g", Boom())
    await runner._tasks["g"]  # must not raise
    assert (await repo.get("g")).status == "ended"
    assert events._closed["g"] is True


def test_registry_unknown_type():
    import pytest
    assert registry.is_registered("werewolf") is True
    assert registry.is_registered("chess") is False
    with pytest.raises(KeyError):
        registry.create_game("chess")
