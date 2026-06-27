import asyncio

from fastapi.testclient import TestClient

from app.games.werewolf.observation import ActionSpace
from app.main import app
from app.players.base import AgentDecision
from app.store.human_sessions import PendingTurn


def test_create_with_play_returns_seat_and_token():
    with TestClient(app) as client:
        r = client.post("/api/games", json={"game_type": "werewolf", "play": True, "role": "seer"})
        assert r.status_code == 200
        body = r.json()
        assert body["your_seat"] and body["player_token"]
        # token must not be discoverable on the public stream — it is only in this response
        assert body["game_type"] == "werewolf"


def test_create_play_random_role_returns_seat_and_token():
    with TestClient(app) as client:
        r = client.post("/api/games", json={"game_type": "werewolf", "play": True})
        assert r.status_code == 200  # role omitted is legal (random seat) — must NOT 400
        body = r.json()
        assert body["your_seat"] and body["player_token"]


def test_create_watch_only_has_no_token():
    with TestClient(app) as client:
        body = client.post("/api/games", json={"game_type": "werewolf"}).json()
        assert body.get("your_seat") is None and body.get("player_token") is None


def test_unknown_role_is_rejected():
    with TestClient(app) as client:
        r = client.post("/api/games", json={"game_type": "werewolf", "play": True, "role": "wizard"})
        assert r.status_code == 400


def _seed_pending(client, game_id, seat, space):
    sessions = client.app.state.human_sessions
    sess = sessions.create(game_id, seat)
    fut = asyncio.new_event_loop().create_future()  # only done()/set_result() are exercised here
    sess.pending = PendingTurn(action_space=space, future=fut)
    return sess, fut


def test_decision_accepts_a_legal_vote():
    with TestClient(app) as client:
        space = ActionSpace(action_type="day_vote", targets=["bram"], allow_abstain=True)
        sess, fut = _seed_pending(client, "g1", "aldric", space)
        r = client.post("/api/games/g1/decision",
                        json={"token": sess.token, "action": {"type": "day_vote", "target": "bram"}})
        assert r.status_code == 200
        assert fut.done() and fut.result().action == {"type": "day_vote", "target": "bram"}


def test_decision_rejects_bad_token():
    with TestClient(app) as client:
        r = client.post("/api/games/g1/decision", json={"token": "nope", "action": None})
        assert r.status_code == 401


def test_decision_rejects_token_for_wrong_game():
    with TestClient(app) as client:
        space = ActionSpace(action_type="day_vote", targets=["bram"], allow_abstain=True)
        sess, fut = _seed_pending(client, "g1", "aldric", space)  # token minted for g1
        r = client.post("/api/games/g2/decision",
                        json={"token": sess.token, "action": {"type": "day_vote", "target": "bram"}})
        assert r.status_code == 401  # session.game_id != game_id
        assert not fut.done()  # the g1 turn is untouched


def test_decision_409_when_no_pending_turn():
    with TestClient(app) as client:
        sess = client.app.state.human_sessions.create("g1", "aldric")  # pending is None
        r = client.post("/api/games/g1/decision", json={"token": sess.token, "action": None})
        assert r.status_code == 409


def test_decision_422_on_illegal_target():
    with TestClient(app) as client:
        space = ActionSpace(action_type="day_vote", targets=["bram"], allow_abstain=False)
        sess, fut = _seed_pending(client, "g1", "aldric", space)
        r = client.post("/api/games/g1/decision",
                        json={"token": sess.token, "action": {"type": "day_vote", "target": "ghost"}})
        assert r.status_code == 422
        assert not fut.done()  # turn stays open for a resubmit
