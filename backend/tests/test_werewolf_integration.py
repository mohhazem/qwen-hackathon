# backend/tests/test_werewolf_integration.py
from fastapi.testclient import TestClient

from app.main import app


def _drain_to_end(ws):
    events = []
    while True:
        ev = ws.receive_json()
        events.append(ev)
        if ev["type"] == "game.ended":
            return events


def test_rest_created_werewolf_game_streams_a_complete_game():
    with TestClient(app) as client:
        gid = client.post("/api/games", json={"game_type": "werewolf"}).json()["game_id"]
        with client.websocket_connect(f"/ws/games/{gid}") as ws:
            events = _drain_to_end(ws)

    seqs = [e["seq"] for e in events]
    assert seqs == list(range(1, len(events) + 1))          # contiguous from 1, no gaps/dups
    assert events[0]["type"] == "game.created"
    assert events[-1]["type"] == "game.ended"
    assert events[-1]["payload"]["winner"] in ("village", "werewolves", "stalemate")

    # hidden-role safety: no role on game.created; reveals only on game.ended
    created = events[0]
    assert all("role" not in a for a in created["payload"]["agents"])
    assert sum(1 for e in events if "reveals" in e.get("payload", {})) == 1

    # phases stay within the werewolf vocabulary
    phases = {e["payload"]["phase"] for e in events if e["type"] == "game.phase_changed"}
    assert phases <= {"night", "day_discussion", "day_vote"}


def test_replay_after_end_is_identical():
    with TestClient(app) as client:
        gid = client.post("/api/games", json={"game_type": "werewolf"}).json()["game_id"]
        with client.websocket_connect(f"/ws/games/{gid}") as ws:
            first = _drain_to_end(ws)
        with client.websocket_connect(f"/ws/games/{gid}") as ws2:
            replay = _drain_to_end(ws2)
    assert first == replay  # the event log IS the replay
