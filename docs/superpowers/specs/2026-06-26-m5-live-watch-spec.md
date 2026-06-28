# M5 — Live Watch (Spec)

**Date:** 2026-06-26
**Parent:** [werewolf-backend overview design](./2026-06-22-werewolf-backend-design.md) §9
**Builds on:** [M1 — Foundations & Watch Path](./2026-06-22-m1-foundations-spec.md) (complete),
[M2 — Werewolf Engine](./2026-06-23-m2-werewolf-engine-spec.md) (complete),
[M3 — Qwen Agents & Memory](./2026-06-25-m3-qwen-agents-spec.md) (complete),
[M4 — Belief Visualization & Viewer Toggle](./2026-06-25-m4-belief-viz-spec.md) (complete)
**Milestone:** M5 of 6 (the overview's M5 = human-play is resplit — see §2)
**Status:** spec — to be turned into plan(s) next

## 1. Purpose

Make the viewer watch a **real** game. Today the frontend has never opened a socket: both
`useGameSocket` (the event source) and `useGamesApi` (game commands) are mocks — the viewer
replays a scripted timeline and never touches the backend. M5 swaps those two mocks for a real
**REST + WebSocket** client so a watcher can launch a real Qwen-powered Werewolf game and watch
its events stream live, with **auto-reconnect + resume** across drops.

When M5 is done, choosing **Live** in the lobby creates a real game over REST and the viewer
streams its events over `ws://{apiBase}/ws/games/{id}` — backfilling recorded history, then
tailing live, and resuming at the last seen `seq` if the connection drops. A **Mock** choice
keeps today's offline scripted replay for a backend-free demo.

**This is a frontend-only milestone.** No backend change, no event-contract change. Every
endpoint M5 needs already exists (`POST /api/games`, `GET /api/games/{id}`,
`WS /ws/games/{id}?after_seq=`) and CORS already allows the dev origins (§12). M5 swaps the
**internals** of the two mock composables; the store and components are untouched.

## 2. Milestone context (reframe)

The overview's §9 had **M5 = human-play** (a human takes a seat: input path, blocking loop,
server-side per-watcher scoping). Realizing human-play in the browser first requires the
frontend's **first real WebSocket connection** — itself a substantial, independent, high-value
chunk that everything else sits on top of. So M5 is resplit:

| Milestone | Covers |
|---|---|
| **M5 — Live watch** (this spec) | the frontend's first real REST + WebSocket client: backfill, live tail, auto-reconnect + resume-at-`seq`, dual Live/Mock mode. Pure **god-view** watcher — no human seat yet. |
| **M6 — Human-play** (next spec) | backend `HumanPlayer` over the `Player.decide` seam, an input endpoint, **server-side per-watcher event scoping**, and the seat-claim + input UI built on M5's real client. |

The overview's §9 milestone table is updated to reflect this split (M5 row reworded, M6 row
added) in the same commit as this spec (§17). This keeps the milestone docs truthful.

## 3. The current frontend (what M5 works inside)

- **`composables/useGameSocket.ts`** — the **only** event source, and a mock: it replays
  `mocks/scripts.ts` through synthetic envelopes and the single `store.applyEvent` dispatch the
  real socket will use. The frontend has never opened a real WebSocket.
- **`composables/useGamesApi.ts`** — also a mock: `createGame` fabricates a fake `ww-`/`inv-`
  prefixed id, and `resolveGame` reverse-engineers the game type from that prefix. A real
  backend returns **opaque** uuids and the type comes from `GET /api/games/{id}` or the
  `game.created` event.
- **`stores/game.ts`** — `applyEvent` is the single reducer; `connected` is a bare boolean;
  `lastSeq` getter already returns the last folded event's `seq`. Components only read store
  state (root + `frontend/CLAUDE.md` rule).
- **`pages/index.vue`** — lobby with two posters (werewolf, investigation); clicking calls
  `createGame(type)` then navigates to `/games/{id}`.
- **`pages/games/[id].vue`** — resolves the game synchronously via the id prefix, renders a
  themed shell (`viewer--{game_type}`), and connects on mount.
- **Backend reality:** only **werewolf** is registered as a real engine; **investigation** is a
  frontend-only mock concept (no backend game). Backend WS already serves backfill via
  `?after_seq=N` then live, and `GET /api/games/{id}` returns the `GameSummary` with `game_type`.

## 4. In scope (`frontend/app/`)

- **`composables/useGameSocket.ts`** — replace the mock replay with a **resilient real WS
  client** (§6); keep a **mock-replay branch** selectable by mode (§8). Inject the WebSocket
  factory so tests run offline (§6, §13).
- **`composables/useGamesApi.ts`** — real `createGame` (live) over `POST /api/games`; a new
  async `fetchGame` over `GET /api/games/{id}`; the mock prefix path preserved (§7).
- **`stores/game.ts`** — add `connectionStatus` (§9). `applyEvent` (the fold) is **unchanged**.
- **`pages/index.vue`** — dual-mode launch UX: werewolf offers **Live | Mock**, investigation is
  **mock-only** (§8).
- **`pages/games/[id].vue`** — async game resolution (live vs mock), status-driven header
  indicator, replay semantics (§10).
- **`utils/`** — a small pure helper for WS URL building and id-shape detection (`isMockId`),
  unit-tested (§13).
- **Tests** — offline unit tests over an injectable fake WS (§13); `mock.spec.ts` retained.
- **Docs** — `frontend/CLAUDE.md`, lobby tagline, overview §9 (§17).

## 5. Architecture — swap the mocks; the store stays the single source of truth

The viewer is already a fold of events: `useGameSocket` is the sole writer (via
`store.applyEvent`), components only read. M5 keeps that invariant and changes only **where the
events come from** — a real socket instead of a scripted timer.

**Resume/sequencing lives in `useGameSocket`, not in `applyEvent`.** The socket tracks the last
dispatched `seq` and dispatches only `seq > lastSeq`, so reconnect-resume is idempotent even if
the backfill range overlaps. This preserves the M4 invariant that `applyEvent` is an unchanged
pure reducer (the M4 tests fold arbitrary sequences through it).

**Why this approach** (alternatives considered):

- **Seq-guard inside `applyEvent`** — rejected: it would mutate the pure reducer M4 tests rely
  on, and couples idempotency to the store rather than to the transport that owns sequencing.
- **A separate `useConnectionStatus` composable** — redundant: status is socket lifecycle state;
  it belongs in the one place that owns the socket. The store holds the *value*
  (`connectionStatus`) so components read it reactively, exactly like every other piece of state.
- **Carrying Live/Mock mode in route query or a store flag** — rejected in favor of **id-shape
  detection** (§8): mock ids keep their `ww-`/`inv-` prefix; live ids are opaque uuids. The mode
  is recoverable from the URL alone, so reload and link-sharing are mode-stable with zero extra
  plumbing.

## 6. The real WebSocket client (`useGameSocket`)

The live branch of `connect(game)`:

1. **Open** `ws(s)://{apiBase}/ws/games/{id}?after_seq=0`, **client-side only** (SSR guard —
   Nuxt is SSR by default). Build the URL from `runtimeConfig.public.apiBase`, swapping
   `http→ws` / `https→wss`; keep `127.0.0.1` on Windows dev.
2. **Backfill → live:** the backend sends recorded history then tails live over the **same**
   stream. The client parses each envelope and dispatches it to `store.applyEvent`, dropping any
   `seq ≤ lastSeq`.
3. **Reconnect + resume:** on an unexpected close, auto-reconnect with **bounded exponential
   backoff**, reopening at `?after_seq={store.lastSeq}` so no events are missed across the drop.
4. **Terminal cases:** WS close code **4404** (game not found) → terminal `error` (no retry);
   **backoff exhaustion** (a bounded number of consecutive failures) → terminal `error`;
   observing **`game.ended`** → `ended` (close and stop retrying).
5. **Injectable WS factory:** `useGameSocket` accepts an optional socket factory (default = the
   global `WebSocket`). Tests pass a fake implementing the minimal surface the client uses
   (`onopen`/`onmessage`/`onclose`/`close`/`readyState`) and drive it deterministically offline.

The **mock branch** (§8) is today's paced `setTimeout` replay of `scripts.ts`, unchanged in
behavior, selected by mode.

`disconnect()` cancels any pending reconnect timer, closes the socket cleanly (a clean close is
**not** treated as a drop — no reconnect), and sets status `idle`.

## 7. REST (`useGamesApi`)

- **`createGame(gameType, { live })`:**
  - **live:** `POST {apiBase}/api/games { game_type }` → opaque-uuid `GameSummary` (`$fetch`).
  - **mock:** fabricate the `ww-`/`inv-` prefixed `GameSummary` (today's behavior), no network.
- **`fetchGame(gameId)`** (new, async): `GET {apiBase}/api/games/{id}` → `GameSummary`
  (`game_type`, `status`); 404 → `null` (drives "No Such Session").
- **`resolveGame(gameId)`** (kept): synchronous prefix parse — used only for **mock** ids.

The viewer chooses: `isMockId(id)` → `resolveGame` (sync); else → `await fetchGame(id)`.

## 8. Dual-mode (Live vs. Mock)

The lobby lets the user launch a game as **Live (real agents)** or **Mock (scripted demo)**.

- **Werewolf** offers both (a per-poster **Live | Mock** control). **Investigation** is
  **mock-only** — there is no backend investigation engine; a Live attempt would 400.
- **Live:** `createGame(type, { live: true })` → navigate to `/games/{opaqueUuid}`. **Mock:**
  `createGame(type, { live: false })` → navigate to `/games/{ww|inv-...}`.
- The viewer detects mode from the **id shape** (`isMockId`): mock ids → scripted replay (no
  backend); opaque ids → real REST + WS. Reload and shared links stay mode-stable.
- **Why keep mock:** a backend-free, **paced** demo (no wifi / no API key) — valuable at a
  hackathon booth. Live streams at real agent latency; mock replays at scripted pace.
- **Live create failure** (backend down / 400) surfaces an inline error in the lobby and does
  **not** navigate.

## 9. Store changes

Add to state:

```ts
connectionStatus: 'idle' as 'idle' | 'connecting' | 'live' | 'reconnecting' | 'ended' | 'error',
```

- `connectionStatus` is the source of truth; `connected` becomes a **derived getter**
  (`connectionStatus === 'live'`) so existing reads (e.g. the header) keep working while the
  indicator reads the richer enum (§10). `applyEvent` is **unchanged** — the socket sets
  `connectionStatus` through an action, never inside the fold.
- The existing `lastSeq` getter is the resume cursor the socket reads (§6).

## 10. Viewer page & replay semantics

- **Async resolution:** on mount, resolve `game_type` (mock: `resolveGame`; live: `fetchGame`).
  Render a "resolving" state until known, then the themed shell; a missing live game (404) shows
  the existing "No Such Session" screen.
- **Status indicator:** the header's live dot reads `connectionStatus` —
  `connecting` / `live` / `reconnecting` / `ended` / `error`, with a retry affordance on `error`.
- **Replay:** the `VerdictBanner` "replay" action — **live** games reset the store and reconnect
  at `after_seq=0`, re-streaming recorded history (instant, since it is backfill, not paced);
  **mock** games re-run the paced script. The instant-vs-paced difference for live replay is a
  documented, accepted limitation (a paced server-side replay is a later seam).

## 11. Error handling & reconnect policy

- **Backoff:** exponential with a small base and a hard cap, bounded total attempts; on
  exhaustion → terminal `error` (no infinite loop). Exact constants are a plan-level tuning
  detail; the policy (bounded, capped, terminal) is fixed here.
- **4404** (game not found on connect) → terminal `error`, no retry.
- **Clean close** (component unmount / `disconnect`) → `idle`, no reconnect.
- **`game.ended`** observed → `ended`, socket closed, retries stopped.
- The store's `seq > lastSeq` guard makes an overlapping backfill on resume harmless.

## 12. Contract & backend — no change

`backend/app/events/schemas.py` and `frontend/app/types/events.ts` are **unchanged**;
`store.applyEvent` is **unchanged** from M4. No new endpoint: `POST /api/games`,
`GET /api/games/{id}`, and `WS /ws/games/{id}?after_seq=` already exist, and
`settings.cors_origins` already lists `http://localhost:3000` and `http://127.0.0.1:3000`. M5
adds **no** backend code. (Human-play's server-side per-watcher scoping — the only thing that
*would* touch the backend WS — is **M6**.)

## 13. Testing (Vitest + @vue/test-utils, offline)

The suite stays **fully offline** (no network, no backend), consistent with the project default.

- **Injectable fake WS** (`useGameSocket` core): backfill dispatches in `seq` order then live
  appends; **duplicate `seq` dropped**; **reconnect resumes at `after_seq=lastSeq`**; status
  transitions `idle→connecting→live→reconnecting→live→ended`; **4404** and **backoff exhaustion**
  reach terminal `error`; clean `disconnect` → `idle` with no reconnect.
- **REST** (`useGamesApi`, fake `$fetch`): live `createGame` POSTs and returns the summary;
  `fetchGame` resolves type / returns `null` on 404; the mock prefix path is unchanged.
- **Pure helpers:** WS URL building (`http→ws`, `https→wss`) and `isMockId` boundaries.
- **Store/page:** `connectionStatus` drives the header indicator; live vs mock resolution;
  `applyEvent` and `lastSeq` unchanged. `mock.spec.ts` retained (scripts.ts still a fixture).
- **Opt-in live verification** (manual, documented — like the backend's `QWEN_LIVE_TEST`): start
  the backend, `npm run dev`, launch a **Live** werewolf game, confirm events stream and the game
  concludes; kill the backend mid-game and confirm `reconnecting` then resume. **Not** an
  automated network test.

## 14. Acceptance criteria

- **AC1 — frontend-only.** No backend or event-contract change; `schemas.py`, `events.ts`, and
  `applyEvent` are unchanged; no new endpoint added.
- **AC2 — real WS.** The viewer opens a real client-side `ws(s)://{apiBase}/ws/games/{id}`,
  dispatching backfill then live events through the single `store.applyEvent`.
- **AC3 — resume.** Reconnect resumes at `after_seq={store.lastSeq}`; no events missed and no
  duplicates applied (the `seq > lastSeq` guard).
- **AC4 — resilience.** Auto-reconnect uses bounded exponential backoff; `connectionStatus`
  exposes `idle/connecting/live/reconnecting/ended/error`; **4404** and backoff exhaustion are
  terminal (no infinite loop); `game.ended` → `ended`.
- **AC5 — real REST.** Live `createGame` hits `POST /api/games`; a live game resolves its type
  via `GET /api/games/{id}` (404 → "No Such Session"); the mock prefix path is preserved.
- **AC6 — dual-mode.** The lobby offers werewolf **Live | Mock**; investigation is mock-only;
  the mode is encoded in the id shape and is reload/link-stable.
- **AC7 — mock preserved.** Mock mode replays `scripts.ts` paced with no backend; `scripts.ts`
  remains a fixture for `mock.spec.ts`.
- **AC8 — status UI.** The header indicator reflects `connectionStatus`; replay reconnects (live)
  or re-runs the script (mock).
- **AC9 — tests offline.** Injectable-fake-WS unit tests cover backfill/live/resume/dup-guard/
  status/4404/exhaustion; REST tests cover live/mock; the suite runs offline; `mock.spec.ts` green.
- **AC10 — live verification.** The opt-in manual live check is documented and passes against a
  running backend (stream + conclude + a mid-game reconnect).
- **AC11 — docs.** `frontend/CLAUDE.md` updated (real WS + dual-mode; real REST; resolve change);
  the lobby's "local mock engine" tagline corrected; overview §9 reframed (M5 = live watch, M6 =
  human-play row added); this spec committed.

## 15. Test / iteration plan (TDD; each iteration independently testable)

Offline throughout (injectable fake WS; fake `$fetch`).

| Iteration | Delivers | Its own test (green before moving on) |
|---|---|---|
| 1 | injectable real `useGameSocket` core: connect/backfill/live dispatch + `seq>lastSeq` guard + status `idle→connecting→live→ended` | ordered backfill then live append; duplicate `seq` dropped; `ended` terminal (AC2, AC3 partial, AC4 partial) |
| 2 | reconnect + resume: bounded backoff, resume at `after_seq=lastSeq`, `reconnecting` status, 4404 + exhaustion → `error`, clean `disconnect`→`idle` | drop → reconnect with correct `after_seq`; status transitions; 4404 + exhaustion terminal; clean close no reconnect (AC3, AC4) |
| 3 | real REST: live `createGame` (POST) + `fetchGame` (GET) + `isMockId` + WS-URL helper; mock path preserved | live `createGame` POSTs; `fetchGame` resolves/404; helpers' boundaries; mock prefix unchanged (AC5) |
| 4 | store `connectionStatus` + viewer page async resolve + status indicator + replay semantics | status drives header; live vs mock resolve; replay reconnects/replays; `applyEvent`/`lastSeq` unchanged (AC8) |
| 5 | lobby dual-mode UX (werewolf Live\|Mock, investigation mock-only; live-create error inline) | launching live → opaque id + POST; launching mock → prefixed id; investigation has no live option; create failure shows error, no navigate (AC6, AC7) |
| 6 | docs + opt-in live verification writeup | `frontend/CLAUDE.md` + lobby tagline corrected; overview §9 reframed + M6 row; manual live check documented and run (AC10, AC11) |

## 16. Migration map (lean now → full architecture later)

| Lean (M5) | Full architecture (later) | Swap cost |
|---|---|---|
| client tracks `lastSeq` and resumes via `?after_seq` | M6 **server-side per-watcher scoping** filters per connection before send | the resume cursor is unchanged; M6 adds a per-connection filter, not a new client |
| dual Live/Mock via id-shape detection | explicit mode (manifest / route) if ids ever collide | swap `isMockId` for an explicit flag; call sites unchanged |
| live replay = instant backfill re-stream | paced server-side replay endpoint | additive backend endpoint; the client reconnect path is reused |
| 2D viewer streams the real socket | 3D viewer (`@tresjs`) renders the same store getters | the socket + store are source-agnostic; only the render layer changes |
| opt-in **manual** live check | automated e2e (Playwright against a live backend) | the manual steps become the e2e script |

## 17. Docs to update within M5

- **`frontend/CLAUDE.md`** — `useGameSocket` is a real WS client (backfill + reconnect-with-seq)
  with a selectable mock branch; `useGamesApi` is real (`createGame` live + `fetchGame`); the
  viewer resolves live games via `GET /api/games/{id}`. Remove "real WS later" framing.
- **`pages/index.vue`** — the masthead tagline "local mock engine" is corrected (live by
  default; mock is an explicit demo mode).
- **Overview `2026-06-22-werewolf-backend-design.md` §9** — reword the M5 row to **Live watch**,
  add an **M6 — Human-play** row, and update the note describing the split.
- **This spec** — committed on `feat/werewolf-backend`.

## 18. Done = handoff

- All ACs met; every iteration test green; the frontend suite runs **offline**.
- Choosing **Live** werewolf in the lobby creates a real game over REST and the viewer streams
  its events live, backfilling history and resuming at the last `seq` across a reconnect.
- Choosing **Mock** keeps the paced, backend-free scripted demo; investigation is mock-only.
- No backend or event-contract change; `applyEvent` unchanged from M4.
- The opt-in manual live check passes (stream + conclude + mid-game reconnect).
- `frontend/CLAUDE.md`, the lobby tagline, and overview §9 (M5/M6 reframe) updated.
- Commit on `feat/werewolf-backend`.
