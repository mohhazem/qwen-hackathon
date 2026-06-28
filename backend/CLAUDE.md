# Backend — Agent Society engine

FastAPI service that runs games and streams their events. REST creates/controls games;
a one-way WebSocket streams events to watchers. See root `CLAUDE.md` for the event contract.

## Run
    cd backend
    pip install -r requirements.txt
    uvicorn app.main:app --reload          # http://127.0.0.1:8000
    python -m pytest                       # tests
    ruff check .                           # lint (config: ruff.toml; `--fix` to autofix)

## Real agents (Qwen)

Set `QWEN_API_KEY` in `backend/.env` and `POST /api/games {"game_type":"werewolf"}` runs a
real Qwen-powered game. With no key, the engine falls back to `ScriptedPlayer` (a legal but
non-reasoning game) and logs a warning. The opt-in live test is the manual demo check:

    QWEN_LIVE_TEST=1 QWEN_API_KEY=sk-... python -m pytest tests/test_qwen_live.py -v

**Tests never hit the live API.** `conftest.py` blanks `settings.qwen_api_key` for the whole
test session, so games created through the REST route + runner (e.g. `test_ws`,
`test_werewolf_integration`, `test_human_*`) take the deterministic `ScriptedPlayer` fallback
instead of spinning up real Qwen agents. Setting `QWEN_LIVE_TEST=1` opts the session back in
(only `test_qwen_live.py` then exercises the network). Without this guard a real key in
`backend/.env` would silently burn quota and slow the suite to minutes.

## Layout (`app/`)
- `events/schemas.py`  — Pydantic mirror of `frontend/app/types/events.ts` (do not drift)
- `store/memory_store.py` — in-memory EventStore/GameRepo/Truth/Decision (Redis is a later drop-in)
- `engine/` — `GameContext`, `GameDefinition`, `runner`, `registry`
- `players/` — `Player` protocol, `MockPlayer`/`ScriptedPlayer` (tests), and `QwenPlayer` (real agents): one structured LLM call per decision over `QwenClient` → DashScope, with a persistent `BeliefState`. Per-action model routing: discussion turns (`speak`/`wolf_chat`) → `qwen3-235b-a22b`; votes/night/checks → `qwen-flash`; both non-thinking (`enable_thinking: false`). Models/knobs are configurable via `settings` (`qwen_discussion_model`, `qwen_action_model`, `qwen_retry_max_attempts`, `qwen_breaker_threshold`, `qwen_breaker_cooldown`). `QwenClient` is a single-layer resilient client: full-jitter backoff + DashScope error-code classification + per-model circuit breaker (latches open on terminal failure); the OpenAI SDK's own retries are disabled (`max_retries=0`). A terminal provider failure (quota/auth / open circuit) raises `QwenTerminalError` → engine emits a public `game.error` event and stops the game. New modules: `players/qwen_errors.py` (error classifier + `QwenTerminalError`), `players/circuit_breaker.py`
- `players/human.py` — `HumanPlayer` (blocking `decide` with a deadline → safe fallback) + `HumanSpec`
- `store/human_sessions.py` — token → seat sessions + the per-turn pending decision
- `events/audience.py` — per-event audience descriptors + the `is_visible` WS predicate
- `games/werewolf/beliefs.py` + `prompts.py` — the belief layer and prompt assembly for QwenPlayer
- `games/` — game definitions: `werewolf/` is the real engine (rules, roles, night/day loop, observation seam); `demo/` is the retired M1 pipeline placeholder (constructed only by tests)
- `api/routes/games.py` — REST; `api/ws/games.py` — WS watch

## Rules
- The event stream is the source of truth. The WS is one-way (server → client); player
  **input** comes back over REST (`POST /api/games/{id}/decision`). The WS is **scoped by
  `?token=`**: a valid seat token filters the stream to that seat's audience (wolf chat / seer
  visions per role; `agent.belief_updated` is spectator-only; role reveal + turn prompt are
  owner-only); **no token = the unchanged god-view spectator**.
- A human seat is requested at create time (`POST /api/games {play, role?}` → `your_seat` +
  a secret `player_token` that never appears on any stream).
- Ground truth + decision telemetry live in private stores, never on the public stream.
- A game runs as an asyncio task started at `POST /api/games` (no watcher required).
- Each milestone keeps every iteration independently testable (TDD).
