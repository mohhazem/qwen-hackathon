from fastapi.testclient import TestClient

from app.main import app


def test_create_get_list_game():
    with TestClient(app) as client:
        r = client.post("/api/games", json={"game_type": "werewolf"})
        assert r.status_code == 200
        body = r.json()
        gid = body["game_id"]
        assert body["game_type"] == "werewolf"
        assert body["status"] in ("created", "running", "ended")

        g = client.get(f"/api/games/{gid}")
        assert g.status_code == 200 and g.json()["game_id"] == gid

        lst = client.get("/api/games")
        assert lst.status_code == 200
        assert any(x["game_id"] == gid for x in lst.json())

        assert client.get("/api/games/does-not-exist").status_code == 404


def test_unknown_game_type_is_rejected():
    with TestClient(app) as client:
        assert client.post("/api/games", json={"game_type": "chess"}).status_code == 400
