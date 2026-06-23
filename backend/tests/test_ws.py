from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect
import pytest

from app.main import app


def _drain_to_end(ws):
    events = []
    while True:
        ev = ws.receive_json()
        events.append(ev)
        if ev["type"] == "game.ended":
            return events


def _create(client):
    return client.post("/api/games", json={"game_type": "werewolf"}).json()["game_id"]


def test_watch_streams_full_ordered_sequence():
    with TestClient(app) as client:
        gid = _create(client)
        with client.websocket_connect(f"/ws/games/{gid}") as ws:
            events = _drain_to_end(ws)
        seqs = [e["seq"] for e in events]
        assert seqs == sorted(seqs)
        assert seqs[0] == 1
        assert events[0]["type"] == "game.created"
        assert events[-1]["type"] == "game.ended"


def test_replay_after_game_ended():
    with TestClient(app) as client:
        gid = _create(client)
        with client.websocket_connect(f"/ws/games/{gid}") as ws:
            _drain_to_end(ws)  # finish the game
        with client.websocket_connect(f"/ws/games/{gid}") as ws2:
            replay = _drain_to_end(ws2)
        assert replay[0]["seq"] == 1 and replay[-1]["type"] == "game.ended"


def test_resume_after_seq_skips_earlier_events():
    with TestClient(app) as client:
        gid = _create(client)
        with client.websocket_connect(f"/ws/games/{gid}") as ws:
            _drain_to_end(ws)
        with client.websocket_connect(f"/ws/games/{gid}?after_seq=3") as ws2:
            resumed = _drain_to_end(ws2)
        assert all(e["seq"] > 3 for e in resumed)


def test_unknown_game_is_closed():
    with TestClient(app) as client:
        with pytest.raises(WebSocketDisconnect):
            with client.websocket_connect("/ws/games/nope") as ws:
                ws.receive_json()
