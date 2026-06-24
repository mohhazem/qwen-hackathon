# Backend — Agent Society engine

FastAPI service that runs games and streams their events. REST creates/controls games;
a one-way WebSocket streams events to watchers. See root `CLAUDE.md` for the event contract.

## Run
    cd backend
    pip install -r requirements.txt
    uvicorn app.main:app --reload          # http://127.0.0.1:8000
    python -m pytest                       # tests

## Layout (`app/`)
- `events/schemas.py`  — Pydantic mirror of `frontend/app/types/events.ts` (do not drift)
- `store/memory_store.py` — in-memory EventStore/GameRepo/Truth/Decision (Redis is a later drop-in)
- `engine/` — `GameContext`, `GameDefinition`, `runner`, `registry`
- `players/` — `Player` protocol, `MockPlayer` (QwenPlayer lands in M3)
- `games/` — game definitions: `werewolf/` is the real engine (rules, roles, night/day loop, observation seam); `demo/` is the retired M1 pipeline placeholder (constructed only by tests)
- `api/routes/games.py` — REST; `api/ws/games.py` — WS watch

## Rules
- The event stream is the source of truth; the WS is one-way (server → client).
- Ground truth + decision telemetry live in private stores, never on the public stream.
- A game runs as an asyncio task started at `POST /api/games` (no watcher required).
- Each milestone keeps every iteration independently testable (TDD).
