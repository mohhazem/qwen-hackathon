# M1 — Foundations & Watch Path (Spec)

**Date:** 2026-06-22
**Parent:** [werewolf-backend overview design](./2026-06-22-werewolf-backend-design.md)
**Milestone:** M1 of 3
**Status:** spec — to be turned into plan(s) next

## 1. Purpose

Stand up the **watch path**: the event pipeline, store, game-runner, REST, and WebSocket —
enough that a client can create a game, and watch it stream live or replay it in full. No
werewolf rules and no LLM yet; a trivial **demo game** driven by `MockPlayer` proves the
whole pipeline end-to-end. When M1 is done, the frontend can delete its mock scripts and run
against the real backend.

## 2. In scope

- `events/schemas.py` — Pydantic discriminated union mirroring
  `frontend/app/types/events.ts` (6 event types) + `GameSummary` mirroring
  `frontend/app/types/game.ts`.
- `events/emitter.py` — wraps a payload in the `{ seq, game_id, type, ts, payload }`
  envelope, assigns a monotonic per-game `seq`, persists to the `EventStore`, and publishes
  to live subscribers.
- `store/base.py` — `EventStore`, `GameRepo`, `TruthStore`, `DecisionStore` interfaces.
- `store/memory_store.py` — in-memory implementations of all four (dict-backed; an
  `asyncio`-based pub/sub for live tailing).
- `engine/base.py` — `GameDefinition` ABC (`game_type`, `async play(ctx)`, optional
  `goals()`) + `Outcome` model.
- `engine/context.py` — `GameContext`: `emit(type, payload)`, `ask(player, observation,
  action_space)`, `truth` (get/set), `record_decision(...)`, `set_phase(phase, round)`.
- `engine/runner.py` — starts `GameDefinition.play(ctx)` as an `asyncio` task immediately on
  game creation (does **not** wait for a watcher); updates `GameRepo` status
  `created → running → ended`; isolates a crashing game (logs, marks ended) without taking
  down the process.
- `engine/registry.py` — `game_type -> GameDefinition` factory; whitelists types.
- `players/base.py` — `Player` protocol (`async decide(observation, action_space) ->
  AgentDecision`) + `AgentDecision` and `DecisionTelemetry` models.
- `players/mock.py` — `MockPlayer`: returns scripted decisions in order; deterministic.
- `games/demo/` — `DemoGame(GameDefinition)`: a tiny scripted game exercising every event
  type via `ctx` and `MockPlayer` (see §5).
- `api/routes/games.py` — `POST /api/games`, `GET /api/games` (paginated, newest-first,
  optional `status` filter), `GET /api/games/{id}`.
- `api/ws/games.py` — `GET /ws/games/{id}`: backfill all events from `seq 1`, then live
  tail; accepts an optional resume `seq` (int) to resume after; one-way server → client.
- `config.py` — `pydantic-settings` (CORS origins, model name placeholders); keep existing
  CORS in `main.py`.
- `main.py` — app factory + lifespan (store init, registry init); mount routers.
- Update `backend/requirements.txt` (add `pydantic`, `pydantic-settings`,
  `websockets`/`wsproto` as needed; `httpx`/`pytest`/`pytest-asyncio` for tests).

## 3. Out of scope (later milestones / seams)

- Werewolf rules, roles, phases beyond what the demo game emits (M2).
- Any LLM / Qwen call (M3).
- Redis, Arq workers, analytics computation, the `manifest` field on `game.created`,
  rolling-summary memory — all documented seams, not built here.

## 4. Interfaces (the seams that must stay stable)

```python
# store/base.py  (abridged intent — not final code)
class EventStore(Protocol):
    async def append(self, game_id: str, envelope: dict) -> int: ...   # returns assigned seq
    async def range(self, game_id: str, after_seq: int = 0) -> list[dict]: ...
    async def subscribe(self, game_id: str) -> AsyncIterator[dict]: ...  # live tail
    async def next_seq(self, game_id: str) -> int: ...

class GameRepo(Protocol):
    async def create(self, summary: GameSummary) -> None: ...
    async def get(self, game_id: str) -> GameSummary | None: ...
    async def list(self, *, status: str | None, limit: int, offset: int) -> list[GameSummary]: ...
    async def set_status(self, game_id: str, status: str) -> None: ...

class TruthStore(Protocol):    # private ground truth, never on the public stream
    async def set(self, game_id: str, key: str, value) -> None: ...
    async def get(self, game_id: str, key: str): ...

class DecisionStore(Protocol): # private per-decision telemetry (analytics seam)
    async def record(self, game_id: str, decision: dict) -> None: ...
    async def all(self, game_id: str) -> list[dict]: ...
```

These mirror the Redis-backed versions in `docs/backend-architecture.md`; M-later swaps the
implementation, not the interface.

## 5. The demo game (pipeline proof)

`DemoGame.play(ctx)` runs a fixed, fast sequence with no real logic:

1. `ctx.emit("game.created", { game_type: "demo", agents: [2 mock agents] })`
2. `ctx.set_phase("day_discussion", 1)` → emits `game.phase_changed`
3. For each mock agent: `decision = await ctx.ask(player, observation, action_space)` →
   `ctx.emit("agent.message", { agent_id, text, channel: "public" })`
4. `ctx.emit("agent.vote", {...})` and `ctx.emit("agent.eliminated", {...})` (exercise the
   remaining types)
5. `ctx.emit("game.ended", { winner, summary, reveals: [...] })`

It exists only to prove the watch path and exercise every event type; M2 replaces it with
real werewolf logic. (Phase strings reuse the werewolf vocabulary so the FE renders it.)

## 6. Acceptance criteria

- **AC1 — contract mirror.** Every event type and the `GameSummary` shape in
  `schemas.py` match `events.ts` / `game.ts` field-for-field; a round-trip
  (build → JSON → parse) test passes for each type, and `seq/game_id/type/ts/payload`
  envelope is enforced.
- **AC2 — create & autostart.** `POST /api/games {game_type:"demo"}` returns a
  `GameSummary` (`status:"created"`/`"running"`) and the game loop starts immediately
  without any watcher connected.
- **AC3 — listing.** `GET /api/games` returns games newest-first with paging and an optional
  `status` filter; `GET /api/games/{id}` returns the summary or 404.
- **AC4 — live watch.** A client connecting to `/ws/games/{id}` while the game runs receives
  a backfill of all past events (ascending `seq`, no gaps) followed by live events through
  `game.ended`.
- **AC5 — replay / late join.** A client connecting **after** `game.ended` receives the
  entire event log from `seq 1` (the log *is* the replay).
- **AC6 — resume by seq.** A client passing its last-seen `seq` receives only events with a
  greater `seq`. Only an integer `seq` is accepted as client input; the socket is otherwise
  one-way.
- **AC7 — isolation.** A `play()` that raises marks the game `ended` and logs the error
  without crashing the API process or other games.
- **AC8 — telemetry seam.** `ctx.record_decision(...)` writes to the `DecisionStore` and
  never appears on the public event stream.

## 7. Test plan (each iteration independently testable — the project constraint)

TDD throughout; tests use the in-memory stores and an ASGI/WS test client. No network, no
LLM.

| Iteration | What it delivers | Its own test (passes before moving on) |
|---|---|---|
| 1 | `schemas.py` + `GameSummary` | round-trip + envelope validation per event type (AC1) |
| 2 | `memory_store` (EventStore/GameRepo/Truth/Decision) | append assigns monotonic seq; `range(after_seq)`; `subscribe` yields live; repo list/paging/filter |
| 3 | `emitter` + `GameContext` | emit builds correct envelope, persists, publishes; `record_decision` stays private (AC8) |
| 4 | `Player`/`AgentDecision` + `MockPlayer` | scripted decisions returned in order; exhaustion fallback |
| 5 | `GameDefinition` + `runner` + `registry` + `DemoGame` | running the demo game produces the expected ordered event list in the store; crash isolation (AC7) |
| 6 | REST routes | create/autostart (AC2), list/get (AC3) via ASGI test client |
| 7 | WS route | live watch (AC4), replay (AC5), resume-by-seq (AC6) via WS test client |

A final M1 integration test ties it together: `POST /api/games` (demo) → open WS → assert
the full ordered sequence `game.created … game.ended` arrives, then open a second WS and
assert identical full replay.

## 8. Done = handoff

- All ACs met; all iteration tests + the integration test green.
- Backend runs with `uvicorn app.main:app --reload`; the demo game is watchable from the
  existing frontend.
- `backend/CLAUDE.md` stub started (full version grows across milestones).
- Commit on `feat/werewolf-backend`.
