# Backend Architecture — Agent Society

## Scope (your role)

In: the game engine, event system, store, REST + WebSocket, the abstract game framework, the analytics layer, and the **interfaces** that agents and (future) humans plug into.

Out (someone else's role, for now): the actual LLM agent reasoning and Qwen communication, and all frontend implementation. This plan defines the **seams** for both but does not build them. A `MockPlayer` stands in for real agents so the whole backend runs and can be tested end-to-end.

## Context (what already exists)

- Backend is hello-world only: [backend/app/main.py](../backend/app/main.py), [backend/requirements.txt](../backend/requirements.txt), [backend/.env.example](../backend/.env.example).
- The frontend is effectively done and **defines the contract** the backend must satisfy:
  - Event union: [frontend/app/types/events.ts](../frontend/app/types/events.ts) — `game.created`, `game.phase_changed`, `agent.message`, `agent.vote`, `agent.eliminated`, `game.ended`.
  - REST shape: [frontend/app/types/game.ts](../frontend/app/types/game.ts) — `GameSummary { game_id, game_type, status, created_at }`.
  - Touchpoints the agent/FE folks will wire to: `POST /api/games`, `GET /api/games/{id}`, `ws://…/ws/games/{id}`.
  - Reference timelines the engine must reproduce: [frontend/app/mocks/scripts.ts](../frontend/app/mocks/scripts.ts).

## Decisions

- Scaling: **multi-process**. Redis is the backbone (event log + job queue + metadata + history); FastAPI API/WS processes are stateless and horizontally scalable; game loops run in separate **Arq** worker processes.
- Persistence: **Redis only** (with AOF persistence so games + history survive restarts) — no Postgres for the hackathon. A relational store isn't needed to run, watch, replay, or list games, or to aggregate a few dozen runs. It stays a documented seam: the `EventStore` / `GameRepo` interfaces make a Postgres adapter a later drop-in with zero game-logic changes.
- Players: every participant sits behind a `Player` interface. Build only `MockPlayer` now; `LLMPlayer` (agent person) and `HumanPlayer` (later) implement the same interface with zero engine changes.

## Target architecture

```mermaid
flowchart LR
  client["Nuxt client"]
  api["FastAPI api process (stateless, N replicas)"]
  redis["Redis (AOF): events + truth + decisions + games index + Arq queue"]
  worker["Arq worker(s): run game loops"]

  client -->|"POST /api/games, GET /api/games, GET /api/games/{id}, GET .../analytics"| api
  client -->|"WS /ws/games/{id} (one-way)"| api
  api -->|"enqueue run_game"| redis
  api -->|"list games, backfill XRANGE + live XREAD BLOCK"| redis
  worker -->|"dequeue job"| redis
  worker -->|"emit public events + record private truth/telemetry"| redis
```

- **REST = commands, WS = watching** (one-way server to client), per root `CLAUDE.md`.
- Public events live in a Redis Stream `game:{id}:events`. `seq` is an atomic per-game counter (`INCR game:{id}:seq`). Backfill = `XRANGE`; live = `XREAD BLOCK`; reconnect resolves the client's last `seq` to a stream position once, then tails. Late watchers still see the whole game.
- **Private data never touches the public stream**: ground-truth (`game:{id}:truth`) and decision telemetry (`game:{id}:decisions`) are separate keys, used only by analytics.
- Game loop starts as soon as `POST /api/games` enqueues it — it does not wait for a watcher.

## The game framework (layered, so structurally different games fit)

The engine never hard-codes a game. The abstraction is **layered** so the universal core assumes almost nothing about structure, and the Werewolf/Investigation machinery (phases, voting, elimination) is an **opt-in template**, not the base. This is what lets a "describe-or-lie" game or a task-splitting game live alongside social-deduction games without fighting the framework.

```mermaid
flowchart TD
  gd["Layer 0 GameDefinition (ABC): manifest() + async play(ctx) + goals()"]
  ctx["GameContext: emit / ask(player) / truth / record_decision / set_phase"]
  tmpl["Layer 1 SocialDeductionGame template: setup to phase-loop to outcome"]
  svc["Layer 2 services (standalone): discussion / voting / scoring / rounds"]
  ww["Werewolf"]
  inv["Investigation"]
  lying["AmILying (writes its own play)"]
  split["Split (writes its own play)"]

  gd --> tmpl
  tmpl --> ww
  tmpl --> inv
  gd --> lying
  gd --> split
  tmpl -. uses .-> svc
  lying -. uses .-> svc
  gd --- ctx
```

**Layer 0 — `GameDefinition` (every game satisfies only this).** Structure-free:
- `game_type: str`
- `manifest() -> Manifest` — drives generic FE rendering.
- `async play(ctx) -> Outcome` — the WHOLE loop, game-defined. The escape hatch: no assumptions about phases, votes, or elimination.
- `goals() -> dict[str, GoalPredicate]` — optional, for analytics.

`play(ctx)` drives itself via the context: `await ctx.emit(type, payload)` (fixed event vocabulary), `await ctx.ask(player, observation, action_space)` (records telemetry + clamps to legal actions), `ctx.truth.set(...)` (private ground truth), `await ctx.set_phase(phase, round)` (emits `game.phase_changed`). A game like "Am I Lying" is a short hand-written `play()` — no phases/elimination needed.

**Layer 1 — `SocialDeductionGame` (opt-in template).** A `GameDefinition` subclass that implements `play()` as the setup -> phase-loop-until-outcome machinery, with hooks `assign_roles / phases / observation_for / resolve_phase / outcome`. Werewolf and Investigation inherit it because they genuinely share that shape; other games simply don't.

**Layer 2 — services (standalone functions, coupled to nothing).** `discussion.run_round`, `voting.collect`, `scoring.tally`, etc. Any `play()` — template-based or bespoke — composes them à la carte.

Mapping odd interactions onto the fixed 6-type vocabulary: a description is `agent.message`; a "he's lying" judgment is an `agent.vote` (target = suspected liar); point games put scores in the `game.ended` payload. If a future game truly can't map, add **one generic `agent.action { action_type, data }` escape-hatch event** the FE renders from the manifest — never per-game event types (additive contract decision with the FE owner).

Critical rule: **agents propose, the engine disposes.** Player output is parsed/validated and clamped to legal actions; the engine owns state, counting, transitions, and outcome. A player can never corrupt state or leak hidden info.

## Frontend scalability (no per-game headache)

Two levers keep new games cheap for the FE:
- The event vocabulary stays **fixed** at the existing 6 types; every game maps its concepts onto `phase_changed / message / vote / eliminated / ended`.
- `game.created` carries a `manifest` (phases + display hints, role names, team labels) so the generic FE panels (phase banner, roster, dialogue, vote tally, log) render **data-driven** from it. A new game then needs no new event types and no new generic components — only an optional bespoke 3D scene.

This `manifest` is an **additive, optional** field on `game.created` — backward compatible; whoever owns the FE mirrors it in `events.ts` in the same commit (root `CLAUDE.md` rule).

## Analytics layer

Goal: per-agent behavioral metrics (lying, influence, manipulation susceptibility, chances given, goal achievement) plus per-game stats — the Track-3 "measurable" story.

Inputs:
- Public events (`game:{id}:events`).
- Ground truth (`game:{id}:truth`): role assignments, teams, culprit, night kills, resolved outcome.
- Decision telemetry (`game:{id}:decisions`): per `Player.decide()` an optional annotations bag the agent layer may populate — `intent` (truthful/bluff/deceptive), `claimed_role`, `suspects` (agent -> score), `confidence`, `reasoning_summary`.

Two metric tiers:
- **Tier A — derivable now (no agent cooperation needed):** votes cast/received, vote accuracy (voted against an actual wolf/culprit), rounds survived, goal achieved (evaluated per-game via the `goals()` predicates over final state + ground truth, so it works for non-role games too), times accused, talk volume, stance shifts across vote rounds. Build these fully now.
- **Tier B — annotation-dependent (seam now, fills as agents report):** lies told + deception success rate, influence (others' suspect-vectors moving toward this agent's claims), manipulation susceptibility (this agent's stance moving after being pressured), chances given (suspected someone but withheld a vote / defended them).

The `AgentDecision` schema (action + optional `telemetry`) is the contract the agent person fills. The engine records it regardless; Tier B simply stays empty until telemetry arrives.

Serving + safety: analytics expose hidden info, so `GET /api/games/{id}/analytics` returns full results **only after `game.ended`** (a debug flag can relax this in dev). Computed by an `analytics` module reading the three stores; persisted to `game:{id}:analytics`.

## Game history & persistence

History is three capabilities, all served from Redis (no Postgres):

- **Listing games** (lobby history / rejoin): `GameRepo` maintains a `games:index` sorted set scored by `created_at`; `GET /api/games` returns a paginated list of `GameSummary` (newest first, optional `status` filter). This unblocks the lobby's history view, which the frontend currently stubs out for lack of a backend.
- **Replaying a finished game:** comes for free — connecting to `/ws/games/{id}` backfills the whole event stream from `seq 1`, so a finished game rebuilds to its final state (verdict + reveals). The event log *is* the replay. (A paced replay, rather than an instant backfill dump, is a small later add.)
- **Durability:** Redis runs with **AOF persistence**, so games, history, and analytics survive restarts for the hackathon's lifetime. Long-lived, cross-game-queryable history is the one thing that would justify Postgres later — kept as a drop-in seam, not built now.

Retention: games persist indefinitely within the event window; if memory ever becomes a concern, evict oldest finished games by `games:index` score (TTL/trim). Not expected to matter at hackathon scale.

## Proposed directory structure (`backend/app/`)

- `main.py` — app factory + lifespan (Redis pool, registry init); keep existing CORS.
- `config.py` — `pydantic-settings`: `REDIS_URL`, CORS origins (Qwen keys consumed later by the agent layer).
- `api/routes/games.py` — `POST /api/games`, `GET /api/games` (paginated history list), `GET /api/games/{id}`, `GET /api/games/{id}/analytics` (gated).
- `api/ws/games.py` — `/ws/games/{id}`: backfill then live tail; read-only; only trusts an integer resume `seq`.
- `events/schemas.py` — Pydantic discriminated union (mirror of `events.ts`) + manifest model.
- `events/emitter.py` — builds envelopes, assigns `seq`, persists public events.
- `store/base.py` + `store/redis_store.py` + `store/memory_store.py` — `EventStore`, `GameRepo` (metadata + `games:index` for history), `TruthStore`, `DecisionStore` interfaces with Redis (prod) + in-memory (tests) impls.
- `engine/base.py` (`GameDefinition` ABC + `Manifest`/`Outcome` models), `engine/context.py` (`GameContext`), `engine/runner.py`, `engine/registry.py`, `engine/state.py` — the framework core.
- `engine/templates/social_deduction.py` — the opt-in phase/vote/elimination template (Layer 1).
- `engine/services/{discussion,voting,scoring,roles,elimination}.py` — standalone reusable helpers (Layer 2).
- `players/base.py` (`Player` protocol + `AgentDecision`/telemetry models), `players/mock.py` (`MockPlayer`). `llm_player.py` / `human_player.py` are seams, built by others.
- `analytics/metrics.py` (Tier A + Tier B), `analytics/service.py` (compute + persist).
- `games/werewolf/` and `games/investigation/` — `SocialDeductionGame` subclasses (rules only).
- `worker/arq_worker.py` — Arq `WorkerSettings` + `run_game(game_id)` task.
- `tests/` and a new `backend/CLAUDE.md`.

## The contract mirror (must stay in lockstep)

`backend/app/events/schemas.py` mirrors `frontend/app/types/events.ts`; `GameSummary` mirrors `frontend/app/types/game.ts`. Any change (including the new `manifest` field) changes both sides in the same commit.

## Security and efficiency baked in

- WS is strictly server to client; the only accepted client input is the resume `seq` (validated int).
- `game_type` whitelisted via the registry; basic rate limiting on game creation.
- Hidden-role safety: ground-truth + telemetry live in private stores; roles revealed only in `game.ended`; analytics gated until game end. Private-channel messages are emitted for the spectator god-view but flagged `channel: "private"`.
- Efficiency: parallelize independent player decisions (votes, simultaneous reasoning) with `asyncio.gather`; reuse one Redis pool; WS tail uses blocking `XREAD` (no busy loop); per-decision timeouts + bounded retries + a safe fallback action (abstain) so one flaky player can't crash a game.

## Build order

Scaffold and contract first, then the watch path (REST commands incl. `GET /api/games` history list + WS over the store) so the FE can drop its mocks early. Then the framework (`GameDefinition` core + `SocialDeductionGame` template + services + Player seam + `MockPlayer`), then analytics, then the worker, then the two games on top, then hardening.
