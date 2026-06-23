import pytest
from pydantic import TypeAdapter, ValidationError

from app.events.schemas import GameEvent, GameSummary

adapter = TypeAdapter(GameEvent)


def test_game_created_roundtrips():
    raw = {
        "seq": 1, "game_id": "g1", "type": "game.created",
        "ts": "2026-06-22T00:00:00+00:00",
        "payload": {"game_type": "werewolf",
                    "agents": [{"id": "ada", "name": "Ada", "persona": "calm"}]},
    }
    ev = adapter.validate_python(raw)
    assert ev.type == "game.created"
    assert ev.payload.agents[0].id == "ada"
    assert adapter.dump_python(ev, mode="json") == raw


def test_each_event_type_parses():
    samples = [
        ("game.phase_changed", {"phase": "night", "round": 1}),
        ("agent.message", {"agent_id": "a", "text": "hi", "channel": "public"}),
        ("agent.vote", {"voter_id": "a", "target_id": "b"}),
        ("agent.eliminated", {"agent_id": "a", "reason": "killed"}),
        ("game.ended", {"winner": "village", "summary": "done", "reveals": []}),
    ]
    for i, (etype, payload) in enumerate(samples, start=2):
        ev = adapter.validate_python(
            {"seq": i, "game_id": "g1", "type": etype, "ts": "t", "payload": payload})
        assert ev.type == etype


def test_invalid_channel_rejected():
    with pytest.raises(ValidationError):
        adapter.validate_python({"seq": 1, "game_id": "g", "type": "agent.message",
                                 "ts": "t", "payload": {"agent_id": "a", "text": "x", "channel": "shout"}})


def test_game_summary_shape():
    s = GameSummary(game_id="g1", game_type="werewolf", status="created", created_at="t")
    assert s.status == "created" and s.game_type == "werewolf"
