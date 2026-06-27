# backend/tests/test_ws_scoping.py
import asyncio

import pytest
from starlette.websockets import WebSocketDisconnect
from fastapi.testclient import TestClient

from app.events import audience as aud
from app.events.schemas import GameSummary
from app.main import app


def _env(seq, type, payload):
    return {"seq": seq, "game_id": "scoped", "type": type, "ts": "t", "payload": payload}


# A fixed scoped log: wolf 'wolf', villager human 'val', seer 'seer'.
def _seed(client):
    repo, events, sessions = (client.app.state.repo, client.app.state.events,
                              client.app.state.human_sessions)
    asyncio.run(repo.create(GameSummary(game_id="scoped", game_type="werewolf",
                                         status="ended", created_at="t")))
    log = [
        (_env(1, "game.created", {"game_type": "werewolf", "agents": []}), aud.PUBLIC),
        (_env(2, "agent.message", {"agent_id": "wolf", "text": "kill val", "channel": "private"}),
         aud.shared("wolf")),
        (_env(3, "agent.message", {"agent_id": "seer", "text": "vision: wolf is a werewolf",
         "channel": "private"}), aud.shared("seer")),
        (_env(4, "agent.belief_updated", {"agent_id": "wolf", "round": 1, "beliefs": {
            "suspicion": {}, "known_facts": [], "notes": "", "strategy": ""}}),
         aud.spectator_only()),
        (_env(5, "agent.role_assigned", {"seat": "val", "role": "villager", "allies": []}),
         aud.private_to("val")),
        (_env(6, "game.ended", {"winner": "village", "summary": "", "reveals": []}), aud.PUBLIC),
    ]
    for env, a in log:
        asyncio.run(events.append("scoped", env, a))
    return sessions


def _drain(ws):
    out = []
    while True:
        e = ws.receive_json()
        out.append(e)
        if e["type"] == "game.ended":
            return out


def test_godview_sees_public_wolf_seer_beliefs_but_not_seat_private():
    with TestClient(app) as client:
        _seed(client)
        with client.websocket_connect("/ws/games/scoped") as ws:
            types = [e["type"] for e in _drain(ws)]
        assert "agent.belief_updated" in types          # spectator sees beliefs
        assert types.count("agent.message") == 2         # wolf chat + seer vision
        assert "agent.role_assigned" not in types        # seat-private hidden from god-view


def test_villager_human_sees_only_public_events():
    with TestClient(app) as client:
        sessions = _seed(client)
        token = sessions.create("scoped", "val").token
        with client.websocket_connect(f"/ws/games/scoped?token={token}") as ws:
            got = _drain(ws)
        types = [e["type"] for e in got]
        assert "agent.belief_updated" not in types        # beliefs withheld from players
        assert "agent.message" not in types               # not a wolf, not the seer
        assert any(e["type"] == "agent.role_assigned" and e["payload"]["seat"] == "val" for e in got)
        assert {"game.created", "game.ended"} <= set(types)


def test_wolf_human_sees_wolf_chat():
    with TestClient(app) as client:
        sessions = _seed(client)
        token = sessions.create("scoped", "wolf").token
        with client.websocket_connect(f"/ws/games/scoped?token={token}") as ws:
            msgs = [e for e in _drain(ws) if e["type"] == "agent.message"]
        assert [m["payload"]["agent_id"] for m in msgs] == ["wolf"]  # wolf chat only, not seer vision


def test_resume_with_token_skips_already_seen_and_keeps_gaps():
    with TestClient(app) as client:
        sessions = _seed(client)
        token = sessions.create("scoped", "wolf").token
        with client.websocket_connect(f"/ws/games/scoped?after_seq=2&token={token}") as ws:
            got = _drain(ws)
        assert all(e["seq"] > 2 for e in got)
        assert [e["type"] for e in got][-1] == "game.ended"


def test_bad_token_closes_4401():
    with TestClient(app) as client:
        _seed(client)
        with pytest.raises(WebSocketDisconnect) as ei:
            with client.websocket_connect("/ws/games/scoped?token=nope") as ws:
                ws.receive_json()
        assert ei.value.code == 4401
