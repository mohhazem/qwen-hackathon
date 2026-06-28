from pydantic import TypeAdapter

from app.events.schemas import GameEvent

_adapter = TypeAdapter(GameEvent)


def test_game_error_validates_through_the_union():
    ev = _adapter.validate_python({
        "seq": 9, "game_id": "g", "ts": "2026-06-27T00:00:00+00:00",
        "type": "game.error",
        "payload": {"reason": "Qwen quota exhausted — game aborted",
                    "code": "AllocationQuota", "phase": "day_vote", "round": 3},
    })
    assert ev.type == "game.error"
    assert ev.payload.code == "AllocationQuota"


def test_game_error_code_optional():
    ev = _adapter.validate_python({
        "seq": 1, "game_id": "g", "ts": "t", "type": "game.error",
        "payload": {"reason": "circuit open", "code": None, "phase": "night", "round": 1},
    })
    assert ev.payload.code is None
