from fastapi.testclient import TestClient

from app.main import app


def _answer(client, game_id, token, prompt):
    """Respond to one game.input_requested with the first legal move."""
    if prompt["action"] in ("speak", "wolf_chat"):
        body = {"token": token, "message": "I am weighing the table."}
    else:
        target = prompt["targets"][0] if prompt["targets"] else None
        body = {"token": token, "action": {"type": prompt["action"], "target": target}}
    assert client.post(f"/api/games/{game_id}/decision", json=body).status_code == 200


def test_human_plays_a_full_round_without_seeing_hidden_info():
    with TestClient(app) as client:
        created = client.post("/api/games",
                              json={"game_type": "werewolf", "play": True, "role": "seer"}).json()
        gid, token = created["game_id"], created["player_token"]
        seat = created["your_seat"]

        received = []
        with client.websocket_connect(f"/ws/games/{gid}?token={token}") as ws:
            while True:
                ev = ws.receive_json()
                received.append(ev)
                if ev["type"] == "game.ended":
                    break
                if ev["type"] == "game.input_requested":
                    _answer(client, gid, token, ev["payload"])

        types = [e["type"] for e in received]
        assert types[0] == "game.created" and types[-1] == "game.ended"
        # the human is the seer: never sees AI beliefs, never sees wolf chat
        assert "agent.belief_updated" not in types
        # the seer learns its own role privately, and only its own
        roles = [e for e in received if e["type"] == "agent.role_assigned"]
        assert len(roles) == 1 and roles[0]["payload"]["seat"] == seat
        assert roles[0]["payload"]["role"] == "seer"
        # every private agent.message the human received is on a channel it owns (seer vision = itself)
        private = [e for e in received if e["type"] == "agent.message" and e["payload"]["channel"] == "private"]
        assert all(m["payload"]["agent_id"] == seat for m in private)
