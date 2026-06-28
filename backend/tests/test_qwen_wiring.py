import json
import os

import pytest

from app.games.werewolf.config import WerewolfConfig
from app.games.werewolf.engine import WerewolfGame, build_default_players
from app.players.mock import ScriptedPlayer
from app.players.qwen_player import QwenPlayer


def test_build_default_players_uses_qwen_with_key():
    players = build_default_players(WerewolfConfig(seed=1), api_key="sk-test")
    assert all(isinstance(p, QwenPlayer) for p in players.values())
    assert len(players) == 8


def test_build_default_players_falls_back_to_scripted_without_key(caplog):
    import logging
    with caplog.at_level(logging.WARNING):
        players = build_default_players(WerewolfConfig(seed=1), api_key="")
    assert all(isinstance(p, ScriptedPlayer) for p in players.values())
    assert any("QWEN_API_KEY" in r.message for r in caplog.records)


def test_game_constructs_default_players_without_explicit_injection(monkeypatch):
    monkeypatch.setattr("app.games.werewolf.engine.settings", type("S", (), {"qwen_api_key": ""})())
    game = WerewolfGame(WerewolfConfig(seed=1))
    assert all(isinstance(p, ScriptedPlayer) for p in game._players.values())


@pytest.mark.skipif(
    bool(os.getenv("QWEN_LIVE_TEST")),
    reason="QWEN_LIVE_TEST opts the session back into the real key (see conftest)",
)
def test_ambient_default_game_never_wires_real_qwen_during_tests():
    """Regression guard against the suite hitting the real Qwen API. The REST integration
    tests (test_ws, test_human_rest) create games through the live route + runner with NO
    injected players, falling through to build_default_players(settings.qwen_api_key). If a
    developer's backend/.env holds a real key, those games would spin up real Qwen agents and
    run full games against the live DashScope API — burning quota and slowing the suite. The
    conftest guard blanks the key for the whole session so this path is always the
    deterministic ScriptedPlayer fallback. Unlike the sibling test above, this does NOT
    monkeypatch settings — it proves the session-wide guard is in force."""
    game = WerewolfGame(WerewolfConfig(seed=1))
    assert all(isinstance(p, ScriptedPlayer) for p in game._players.values())


async def test_full_qwen_on_fake_game_runs_to_end():
    # A FakeClient injected per player -> a full game with zero network.
    from app.engine.context import GameContext
    from app.players.qwen_player import QwenPlayer
    from app.store.memory_store import MemoryDecisionStore, MemoryEventStore, MemoryTruthStore
    from tests.fakes import FakeClient

    reply = json.dumps({"updated_beliefs": {"suspicion": {"aldric": 0.5}},
                        "action": {"target": "aldric"}, "message": "I have my eye on Aldric."})
    cfg = WerewolfConfig(seed=7)
    players = {a.id: QwenPlayer(a.id, FakeClient(reply), persona=a.persona) for a in cfg.roster}
    events = MemoryEventStore()
    ctx = GameContext("g", events, MemoryTruthStore(), MemoryDecisionStore())
    outcome = await WerewolfGame(cfg, players=players).play(ctx)
    assert outcome.winner in ("village", "werewolves", "stalemate")
    log = await events.range("g")
    assert log[0]["type"] == "game.created" and log[-1]["type"] == "game.ended"
    assert any(e["type"] == "agent.belief_updated" for e in log)
    # hidden-role safety holds over the whole log
    assert all("role" not in a for a in log[0]["payload"]["agents"])
    assert sum(1 for e in log if "reveals" in e.get("payload", {})) == 1
