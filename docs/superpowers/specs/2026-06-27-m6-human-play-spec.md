# M6 — Human-Play (Spec)

**Date:** 2026-06-27
**Parent:** [werewolf-backend overview design](./2026-06-22-werewolf-backend-design.md) §9
**Builds on:** [M1 — Foundations & Watch Path](./2026-06-22-m1-foundations-spec.md) (complete),
[M2 — Werewolf Engine](./2026-06-23-m2-werewolf-engine-spec.md) (complete),
[M3 — Qwen Agents & Memory](./2026-06-25-m3-qwen-agents-spec.md) (complete),
[M4 — Belief Visualization & Viewer Toggle](./2026-06-25-m4-belief-viz-spec.md) (complete),
[M5 — Live Watch](./2026-06-26-m5-live-watch-spec.md) (complete)
**Milestone:** M6 of 6 (the final milestone)
**Status:** spec — to be turned into plan(s) next

## 1. Purpose

Let a **human take a seat** in an otherwise all-LLM Werewolf game and play a full round from
the M5 viewer. The human is dealt a hidden role like everyone else, watches the game stream
live, and — when it's their turn — sees an input panel (legal targets, abstain, a message box, a
countdown) and submits a decision.

The defining constraint, fixed here: **the server never sends a playing connection anything its
seat isn't entitled to.** A human cannot cheat by inspecting the network — hidden roles, other
agents' private channels, and the AI's internal beliefs are filtered out **server-side**, not
merely hidden in the UI. This is what makes human-play a real game rather than a trust exercise.

When M6 is done, choosing **Play** for a Live werewolf game creates a real game over REST with a
human seat, hands back a secret per-seat token, and the viewer streams a **scoped** event feed
(only what that seat may see) while the input panel drives the human's turns. The pure **Watch**
(god-view spectator) path from M5 is unchanged.

## 2. Milestone context

The overview's §9 had M6 = human-play from the start; M5 (live watch) was split out first
because human-play needs the frontend's real WebSocket client underneath it (see
[M5 §2](./2026-06-26-m5-live-watch-spec.md#2-milestone-context-reframe)). M6 now builds directly
on that client.

M6 is the **one milestone that touches the backend WS and the event contract** — every prior
milestone left both untouched. M5 §12 explicitly deferred "server-side per-watcher scoping" to
M6, and the overview's migration map (§16 of M5, §10 of the overview) names it as the next seam.
This spec delivers exactly that, plus the human input path and the seat-claim + input UI.

This is a **backend + frontend** milestone. It adds backend code (a `HumanPlayer`, a decision
endpoint, per-connection WS scoping) and frontend code (player mode, the input panel) and makes
the **first additive change to the event contract since M3**.

## 3. What M6 works inside (current seams)

### Backend (`backend/app/`)

- **`players/base.py`** — `Player` protocol: `async def decide(self, observation, action_space)
  -> AgentDecision`. Implementations: `MockPlayer`/`ScriptedPlayer` (`players/mock.py`),
  `QwenPlayer` (`players/qwen_player.py`). `AgentDecision` = `{ message?, action?, telemetry }`,
  where `action = { "type": str, "target": str | None }`.
- **`engine/context.py`** — `GameContext.ask(player, obs, space)` calls `player.decide(...)`;
  `ctx.emit(type, payload)` validates against the schema and appends to the `EventStore`.
- **`games/werewolf/engine.py`** — `WerewolfGame._ask(ctx, agent_id, action_type)` builds the
  `ActionSpace` (via `legal_targets(state, action_type, agent_id)` and the `_ABSTAINABLE` set =
  `{night_kill_vote, day_vote, seer_check}`) and the scoped `Observation` (via
  `build_observation` over `Transcript.visible_to(state, agent_id)`), then `await ctx.ask(...)`.
  Decisions are awaited **sequentially within a phase** — so a blocking human decide naturally
  pauses the loop. `build_default_players(config, qwen_api_key)` constructs the per-seat players;
  `WerewolfGame(config, players=…)` also accepts an explicit players dict.
- **`engine/runner.py`** — each game runs as one `asyncio.create_task` calling `game_def.play(ctx)`.
- **`store/memory_store.py`** — `EventStore.append` broadcasts **every** event to **every**
  subscriber identically; `range(game_id, after_seq)` is the backfill; `subscribe` yields live
  events. `TruthStore` holds roles, `DecisionStore` holds telemetry — neither is on the stream.
- **`api/ws/games.py`** — `WS /ws/games/{id}?after_seq=` accepts, 4404 if the game is unknown,
  sends backfill then tails live. **No per-connection filtering exists today.**
- **`api/routes/games.py`** — `POST /api/games { game_type }` (creates + starts), `GET /api/games`,
  `GET /api/games/{id}` → `GameSummary`. No seat/token/session concept today.
- **`events/schemas.py`** — discriminated union on `type`: `game.created`, `game.phase_changed`,
  `agent.message` (`channel: "public" | "private"`), `agent.vote`, `agent.eliminated`,
  `game.ended` (carries `reveals`), `agent.belief_updated`.
- **`games/werewolf/transcript.py`** — visibility channels `public` / `wolves` / `seer:{id}`,
  already used to scope each agent's observation. **M6 lifts this same predicate to the WS layer.**

### Frontend (`frontend/app/`) — the M5 real client

- **`composables/useGameSocket.ts`** — real WS client (backfill + reconnect/resume), the sole
  writer to `store.applyEvent`; selectable mock branch by id shape.
- **`composables/useGamesApi.ts`** — `createGame` (live POST | mock), `fetchGame` (GET),
  `resolveGame` (mock prefix).
- **`stores/game.ts`** — `applyEvent` is the single reducer; `connectionStatus`/`connected`;
  `lastSeq` getter is the resume cursor.
- **`pages/index.vue`** — lobby with werewolf **Live | Mock** (investigation mock-only).
- **`pages/games/[id].vue`** — async game resolution, themed shell, status indicator.
- **`types/events.ts`** — TS mirror of `schemas.py`.

## 4. In scope

### Backend

- **`players/human.py`** (new) — `HumanPlayer` implementing `Player.decide` over a
  **pending-decision registry** with a deadline + safe fallback (§9).
- **Pending-decision registry** (new, in-process, on `app.state` like the other stores) —
  maps a waiting turn to an `asyncio.Future` the decision endpoint resolves (§9).
- **`api/routes/games.py`** — extend `POST /api/games` with an optional human seat (+ optional
  role); add `POST /api/games/{id}/decision` (§8, §10).
- **`api/ws/games.py`** + **`store`** — optional `?token=` → **per-connection scoping** via the
  existing visibility predicate; no token → god-view, unchanged (§7).
- **`events/schemas.py`** — two additive **scoped** events: `agent.role_assigned` and
  `game.input_requested` (§6). Mirrored in `events.ts` the same commit.
- **Seat/token wiring** — create-with-seat mints the token; the WS and decision endpoint check it
  (§8).

### Frontend

- **`pages/index.vue`** — werewolf Live gains **Watch | Play** (+ optional role); Play stashes the
  token in `sessionStorage` and navigates (§11).
- **`pages/games/[id].vue`** — token present → **player** (scoped WS + input panel); absent →
  **spectator** (M5 behavior) (§11).
- **`components/game/TurnInput.vue`** (new) — renders the pending turn; submits over REST (§11).
- **`composables/useGameSocket.ts`** — connect with `?token=` when playing; gaps in the scoped
  `seq` stream are expected and harmless (§7).
- **`composables/useGamesApi.ts`** — `createGame` returns `{ your_seat, player_token }` for a Play
  create; new `submitDecision(gameId, token, decision)`.
- **`stores/game.ts`** — `applyEvent` gains cases for the two new events → `pendingTurn` /
  `myRole` folded state (§11). Still a pure fold.
- **`types/events.ts`** — mirror the two new events.
- **Tests** — offline backend + frontend suites (§13); opt-in manual live check (§13).
- **Docs** — `backend/CLAUDE.md`, `frontend/CLAUDE.md`, overview §9 (§17).

## 5. Architecture — one anti-cheat invariant, one scoping mechanism

Three principles drive every M6 decision:

1. **The wire is the security boundary.** A playing connection receives only events visible to
   its seat. Hidden information is filtered **server-side**; the UI is never trusted. (The M4
   *client-side* per-seat toggle remains — but that is for **spectators** role-playing a viewpoint,
   not for players.)
2. **Everything the player sees is still an event.** The root contract rule ("every fact the
   frontend displays is an event") is preserved. The turn prompt and the role reveal are **scoped
   events** folded through the unchanged single reducer — not a second kind of WS message and not
   state set outside `applyEvent`. The frontend gains no new transport machinery; the socket stays
   a pure event pipe.
3. **The answer goes over REST.** "WS is one-way server→client; input is REST" holds. Only the
   *prompt direction* is new (a scoped server→client event); the human's *answer* is a REST POST.

These collapse into **one mechanism**: a per-seat **event-visibility predicate** (already used to
build agent observations) applied at the WS layer. The watch stream, the private channels, the
turn prompt, and the role reveal are all just events with a visibility set; a connection receives
an event iff its seat is in that set. God-view (no token) is the predicate's "sees all" case —
identical to M5.

### Why prompt-as-event (alternatives considered)

- **An ephemeral WS control frame for the prompt** — rejected: it introduces a second WS message
  kind and store state set outside `applyEvent`, violating the frontend's "single reducer / fold
  of events / pure socket" invariants. Prompt-as-event preserves them and makes reconnect "just
  work": backfill re-delivers an unanswered prompt, and the human's answer (itself an
  `agent.vote` / `agent.message` event) folds `pendingTurn` closed — no stale-prompt special case.
- **A REST long-poll play channel** (`GET /turn` blocks until your turn) — rejected: it adds a
  second connection lifecycle (timeouts, re-issue) the browser must manage alongside the WS, for
  no gain over a scoped event the existing socket already carries.
- **Carrying role + allies inside every `input_requested`** instead of a one-time
  `agent.role_assigned` — rejected: the human would not learn their role until their first turn
  (a villager could sit through a whole night not knowing they're a villager). A one-time private
  role reveal at game start is the clean analog of how an LLM "knows" its role via its observation.

## 6. Contract change — two additive scoped events

Added to the `events/schemas.py` discriminated union and mirrored in `events.ts` **in the same
commit** (root rule). Both are **scoped**: delivered only to the owning player seat, never to the
god-view spectator stream, so the "no roles on the public stream" rule (backend CLAUDE.md) holds —
the human privately learns **only their own** role.

- **`agent.role_assigned`** — emitted once, right after `game.created`, to the human's seat:
  ```json
  { "seat": "alice", "role": "werewolf", "allies": ["bob"] }
  ```
  `allies` is the fellow-wolf list iff the seat is a wolf, else `[]` (mirrors `Observation.allies`).
  The seer needs no special intro field — seer check *results* arrive as scoped `agent.message`
  events on `seer:{id}` as they happen.

- **`game.input_requested`** — emitted by the engine immediately before it awaits a human seat's
  decision, scoped to that seat:
  ```json
  { "seat": "alice", "round": 2, "action": "day_vote",
    "targets": ["bob", "carol"], "allow_abstain": true, "deadline_ts": "2026-06-27T18:04:30Z" }
  ```
  `action` is the `ActionType` (`speak` / `wolf_chat` / `night_kill_vote` / `seer_check` /
  `day_vote`); `targets` and `allow_abstain` are the `ActionSpace` the engine already computes.

**Additive and backward-compatible.** Existing events are unchanged; `applyEvent`'s existing cases
are untouched (two new cases are added). LLM seats emit neither event — this asymmetry is correct
(only a human turn involves a request to a remote client; an LLM `decide` is an in-process call).
`agent.belief_updated` remains exactly as M3/M4 defined it.

## 7. Server-side per-connection scoping (`api/ws/games.py` + store)

`WS /ws/games/{id}` gains an optional `?token=`:

- **No token → god-view spectator.** Identical to M5: every event the spectator stream carried in
  M5 it still carries, in order, with backfill + live tail. (The two **new** events are scoped out
  of god-view — they never existed in M5, so this is no regression; spectators must not see a
  player's private role or prompt.)
- **Valid token → scoped to its seat.** Both backfill (`range`) and the live tail are filtered
  through the **existing visibility predicate** (`Transcript.visible_to` + channels
  `public` / `wolves` / `seer:{id}`), extended with rules for the new events. A connection's seat
  receives event `E` iff its seat is in `E`'s visibility set:
  - `game.created`, `game.phase_changed`, `agent.eliminated`, `game.ended` (incl. end-game
    `reveals`) → **public** (everyone, players included — the reveal is the whole point of the end).
  - `agent.message`/`agent.vote` with public channel → public; `wolves`-channel (wolf chat, night
    kill votes) → wolves only; `seer:{id}` (vision results) → that seer only.
  - `agent.belief_updated` → **god-view only**; **never** sent to any player seat (seeing the AI's
    private suspicion/strategy would be the largest possible cheat).
  - `agent.role_assigned`, `game.input_requested` → **owning seat only**.
- **Invalid/unknown token → close `4401`** (distinct from `4404` game-not-found). The frontend
  treats it as terminal (no retry), like 4404.

**Scoped streams have `seq` gaps** (e.g. a villager-human skips a `wolves`-channel event's seq).
This is fine: M5's resume keys off `max(seq) seen` and the `seq > lastSeq` guard, never assuming
contiguity. Reconnect with `?after_seq={lastSeq}&token=…` resumes the scoped feed correctly.

The scoping is a **pure function of (event, seat)** layered over the M5 send loop — the store and
broadcast mechanics are otherwise unchanged.

## 8. Seat & identity — create-with-seat + token (race-free)

A human joins **at game creation**, so the `HumanPlayer` is wired in before the loop starts —
there is no claim-versus-running-loop race.

- **`POST /api/games`** gains optional fields:
  ```json
  { "game_type": "werewolf", "play": true, "role": "werewolf" }
  ```
  `play: true` seats one human; `role` is **optional** — omit for an authentic random deal, or
  pin it (`villager` / `werewolf` / `seer`) so a booth demo can guarantee showing wolf chat or
  seer checks (the engine already supports a fixed-role-plus-shuffle assignment). The response
  adds the seat and a secret token:
  ```json
  { "game_id": "…", "game_type": "werewolf", "status": "running",
    "your_seat": "alice", "player_token": "<unguessable>" }
  ```
- The token is stored server-side mapping `{ game_id → (seat, token) }` and checked by the WS
  (`?token=`) and the decision endpoint. It is **never** included in any event payload, so it
  cannot leak onto any stream.
- **Watch-only create** (`play` omitted/false) is today's behavior exactly — all-LLM, no token.

**Token security boundary (the anti-cheat crux):**

- The `player_token` lives in **`sessionStorage`, never the URL**. The `/games/{id}` URL stays a
  shareable **spectator** link; sharing it never hands over your seat or your scoped feed.
- Reload reads the token back from `sessionStorage`. Open the URL elsewhere (no token) → you are a
  spectator (god-view), as expected.

**Deferred seam (not built):** `POST /api/games/{id}/seats/{seat}/claim` is the clean extension
point for multi-human / spectator-takes-a-seat-later. M6 is single-human; we do not pay for the
claim path now.

## 9. The blocking turn loop — `HumanPlayer` + pending-decision registry

The werewolf loop awaits decisions sequentially within a phase, so a blocking human `decide`
pauses the game naturally. No change to the loop structure.

1. `HumanPlayer.decide(observation, action_space)` registers an `asyncio.Future` in the
   **pending-decision registry** (keyed by `game_id` + `seat`), then the engine emits
   `game.input_requested` (with `deadline_ts`) and the player awaits
   `asyncio.wait_for(future, timeout)`.
2. **Answer** (`POST /decision`, §10) resolves the `Future` with a validated `AgentDecision`;
   `decide` returns it; the engine emits the resulting `agent.message` / `agent.vote` exactly as
   for an LLM seat — which folds the human's `pendingTurn` closed on every connection.
3. **Timeout** → `decide` returns a **safe fallback** (abstain if `allow_abstain`, else a
   random-legal target — mirroring the `QwenPlayer` / `ScriptedPlayer` fallback), the turn
   resolves, and the panel shows "time's up." A late answer after resolution → `409`.

The registry is in-process and injected via `app.state`, consistent with `repo`/`events`/`truth`/
`decisions`. `HumanPlayer` holds no `BeliefState` and emits no `agent.belief_updated` (like
`ScriptedPlayer`).

## 10. REST — the decision endpoint

`POST /api/games/{game_id}/decision`:

```json
{ "token": "<player_token>", "action": { "type": "day_vote", "target": "bob" }, "message": null }
```

- **`401`** — missing/bad token (or token not for this game).
- **`409`** — no pending turn for this seat, or it was already resolved (e.g. after timeout).
- **`422`** — the action is **illegal**: wrong `action_type` for the open turn, or `target` not in
  the turn's `ActionSpace.targets` (validated with `legal_targets`; `allow_abstain` governs a null
  target). The turn stays open — the human can resubmit until the deadline.
- **`200`** — accepted; the `Future` resolves and the engine proceeds.

Legality is enforced **server-side** — the client is never trusted to send a legal move.

## 11. Frontend — player vs. spectator (built on M5's client)

- **Lobby (`pages/index.vue`):** werewolf Live offers **Watch | Play** (+ an optional role
  selector). **Play** → `createGame(type, { live: true, play: true, role })` → store
  `player_token` in `sessionStorage` keyed by `game_id` → navigate to `/games/{id}`. **Watch** is
  the M5 live path. (Investigation stays mock-only.)
- **Viewer (`pages/games/[id].vue`):** on mount, look up `sessionStorage[game_id]`. Token present
  → connect the **scoped** WS (`?token=`) and render **player mode**; absent → **spectator mode**
  (M5 behavior). A `4401` close is terminal (bad/stale token) with a "rejoin as spectator"
  affordance.
- **`TurnInput.vue` (new):** renders the pending turn from `pendingTurn` — the action label,
  selectable **legal targets**, an abstain control when allowed, a message box for
  `speak`/`wolf_chat`, and a **countdown to `deadline_ts`**. Submit → `submitDecision` (REST). On
  `200` the panel disables; it clears when the matching response event folds in. On `422` it shows
  the validation reason and stays open; on timeout it shows "time's up" and the fallback move
  streams in.
- **Role banner:** `myRole` (from `agent.role_assigned`) renders "You are the Werewolf — allies:
  Bob," "You are the Seer," etc., in player mode.
- **Store (`stores/game.ts`):** `applyEvent` gains two cases — `agent.role_assigned` → `myRole`;
  `game.input_requested` → `pendingTurn` (set only for my seat; cleared by the matching response
  event for my seat or a `game.phase_changed` past it). Still a pure fold; the socket remains the
  only writer. `connectionStatus` reused from M5.
- **`useGameSocket` / `useGamesApi`:** connect with `?token=` when a token exists; `createGame`
  returns `{ your_seat, player_token }` for a Play create; `submitDecision(gameId, token,
  decision)` POSTs to `/decision`. Scoped-stream `seq` gaps are handled by the existing
  `seq > lastSeq` guard.

## 12. Contract & backend changes — summary

| Area | M5 | M6 |
|---|---|---|
| Event contract | unchanged since M3 | **+`agent.role_assigned`, +`game.input_requested`** (additive, scoped; `schemas.py` + `events.ts` same commit) |
| WS endpoint | `?after_seq=` only, no filtering | **+`?token=`** → per-seat scoping; no token = god-view (unchanged) |
| REST | `POST /api/games`, `GET …` | **`POST /api/games` gains `play`/`role` + token response; +`POST /api/games/{id}/decision`** |
| Players | LLM / scripted | **+`HumanPlayer`** over the existing `Player.decide` seam |
| Stores | repo/events/truth/decisions | **+pending-decision registry** on `app.state` |
| `applyEvent` | unchanged from M4 | **+2 cases** (existing folds untouched) |

## 13. Testing (offline, TDD; matches project convention)

The suites stay **fully offline** — no network, no backend, no LLM — consistent with every prior
milestone.

**Backend (pytest, in-memory stores, scripted players):**

- **`HumanPlayer`** — `decide` resolves from the registry and returns the submitted decision;
  **times out → safe fallback** (abstain / random-legal); emits no belief event.
- **Decision endpoint** — `200` legal; `401` bad token; `409` no-pending / already-resolved
  (incl. the post-timeout race); `422` illegal (`legal_targets`), turn stays open for resubmit.
- **WS scoping** — a **wolf** seat receives wolf chat + night kill votes; a **villager** does not;
  a **seer** receives its vision results, others do not; **`agent.belief_updated` is withheld from
  every player seat**; `game.ended` reveals reach players; the **god-view stream carries every
  pre-existing event type exactly as M5** (all public, in order — only the two new scoped events
  are filtered out, leaving harmless `seq` gaps in a human game); invalid token → `4401`; scoped
  backfill + resume across a `?after_seq` reconnect with gaps.
- **Create-with-seat** — `play:true` seats a `HumanPlayer`, returns `your_seat` + a token absent
  from every event; `role` pins the human's role and shuffles the rest.

**Frontend (Vitest + @vue/test-utils, fake `$fetch` / fake WS):**

- `applyEvent` folds `agent.role_assigned` → `myRole` and `game.input_requested` → `pendingTurn`,
  and clears `pendingTurn` on the matching response / phase change; existing folds unchanged.
- `TurnInput` renders legal targets + abstain + countdown, submits via `submitDecision`, surfaces
  `422`, disables on `200`.
- Token in `sessionStorage` drives player-vs-spectator branch; scoped connect passes `?token=`;
  a `4401` close is terminal with the rejoin affordance.

**Opt-in manual live check** (documented, like `QWEN_LIVE_TEST`): start the backend, create a Live
**Play** werewolf game, play a full round to `game.ended`; via browser network inspection confirm
the scoped stream carries **no** hidden roles / other-seat private channels / belief events;
reconnect mid-turn and confirm the prompt resumes. **Not** an automated network test.

## 14. Acceptance criteria

- **AC1 — no cheating at the wire.** A playing connection (`?token=`) receives only events visible
  to its seat: wolf chat / night votes only if a wolf; seer results only if the seer;
  `agent.belief_updated` **never**; own role only (via `agent.role_assigned`). Asserted in tests
  over the in-memory stores.
- **AC2 — god-view unchanged.** A no-token connection receives every pre-existing event type
  exactly as M5 (all public, in order); the two new scoped events are filtered out (harmless `seq`
  gaps in a human game), and the spectator path is byte-identical for an all-LLM game.
- **AC3 — prompt-as-event.** `game.input_requested` and `agent.role_assigned` are additive scoped
  events in `schemas.py` **and** `events.ts` (same commit); the human input panel and role banner
  are folded state via the unchanged single reducer (no non-event WS frame).
- **AC4 — human turn loop.** `HumanPlayer.decide` blocks the loop awaiting a decision with a
  deadline; `POST /decision` resolves it; timeout yields a safe fallback; the resulting
  `agent.message`/`agent.vote` is emitted like an LLM's.
- **AC5 — decision endpoint.** `200` legal / `401` bad token / `409` no-pending-or-resolved /
  `422` illegal (turn stays open); legality enforced server-side via `legal_targets`.
- **AC6 — create-with-seat + token.** `POST /api/games { play, role? }` seats one human, returns
  `your_seat` + a secret `player_token`; the token never appears in any event; `role` pins the
  human's role.
- **AC7 — token security boundary.** The token lives in `sessionStorage`, never the URL; the
  `/games/{id}` URL is a spectator link; reload restores play, opening elsewhere is spectator;
  invalid token → `4401` terminal.
- **AC8 — resume with gaps.** A scoped stream with `seq` gaps reconnects via `?after_seq&token`
  with no missed or duplicated events (the `seq > lastSeq` guard).
- **AC9 — player UI.** Player mode shows the role banner and, on the human's turn, `TurnInput`
  (legal targets, abstain, message, countdown); spectator mode is the M5 viewer.
- **AC10 — tests offline.** Backend scoping/endpoint/`HumanPlayer` tests and frontend
  fold/panel/branch tests run with no network/LLM; prior suites stay green.
- **AC11 — live verification.** The opt-in manual Play check passes (full round; no hidden info on
  the wire; mid-turn reconnect).
- **AC12 — docs.** `backend/CLAUDE.md` (scoping, decision endpoint, `HumanPlayer`, WS now
  scoped-by-token), `frontend/CLAUDE.md` (player mode, `TurnInput`, token in `sessionStorage`),
  overview §9 (M6 row → landed) updated; this spec committed.

## 15. Test / iteration plan (TDD; each iteration independently testable)

Offline throughout (in-memory stores; fake `$fetch` / fake WS).

| Iteration | Delivers | Its own test (green before moving on) |
|---|---|---|
| 1 | contract: `agent.role_assigned` + `game.input_requested` in `schemas.py` **and** `events.ts`; engine emits `role_assigned` at start (human seat) | schema round-trips both events; mirror parity; emit asserted (AC3 partial) |
| 2 | `HumanPlayer` + pending-decision registry: `decide` blocks on a `Future`, deadline → fallback; engine emits `input_requested` before awaiting a human turn | resolve returns the decision; timeout → abstain/random-legal; `input_requested` payload correct (AC4) |
| 3 | `POST /api/games/{id}/decision`: token check, `legal_targets` validation, race handling | `200`/`401`/`409`/`422`; illegal leaves the turn open; resolves the `Future` (AC5) |
| 4 | create-with-seat: `POST /api/games { play, role? }` seats the human, mints + stores the token, returns `your_seat`; role pinning | human seated; token in response, absent from events; role pinned + rest shuffled (AC6) |
| 5 | WS per-connection scoping (`?token=`): visibility predicate over backfill + live; `belief_updated` withheld from players; `4401`; god-view unchanged; resume with gaps | wolf/villager/seer visibility; beliefs withheld; reveals reach players; god-view = M5; `4401`; `?after_seq&token` resume (AC1, AC2, AC8) |
| 6 | frontend store folds (`myRole`, `pendingTurn`) + `submitDecision` + token-driven player/spectator branch | folds set/clear correctly; existing folds unchanged; scoped connect passes token; branch by `sessionStorage` (AC3, AC7 partial) |
| 7 | `TurnInput.vue` + role banner + lobby Watch\|Play + role selector; token → `sessionStorage` | panel renders/validates/submits/counts down; `422` surfaced; lobby Play stashes token + navigates (AC9, AC7) |
| 8 | docs + opt-in live verification writeup | `backend`/`frontend` CLAUDE.md + overview §9 updated; manual Play check documented and run (AC11, AC12) |

## 16. Migration map (lean now → full architecture later)

| Lean (M6) | Full architecture (later) | Swap cost |
|---|---|---|
| pending-decision registry = in-process dict of `asyncio.Future` on `app.state` | Redis / worker-aware decision channel | same "register → await → resolve" interface; swap the backing store |
| token map `{game_id → (seat, token)}` in memory | persisted session table | same lookup; move behind a repo method |
| single human seat, create-with-seat | multi-human via `POST /seats/{seat}/claim` | additive endpoint; the scoping + decision paths already key on seat |
| per-connection scoping computed per send | precomputed per-seat projections / Redis consumer groups | the visibility predicate is the reusable unit |
| 2D player viewer | 3D viewer (`@tresjs`) over the same store getters | source-agnostic store; only the render layer changes |
| opt-in **manual** Play check | automated e2e (Playwright, scoped streams asserted) | the manual steps become the e2e script |

## 17. Docs to update within M6

- **`backend/CLAUDE.md`** — WS is now **scoped by `?token=`** (no token = god-view, unchanged);
  the visibility predicate is reused from the transcript layer; `agent.belief_updated` is
  god-view-only; new `HumanPlayer` (blocking `decide` + deadline + fallback), pending-decision
  registry, and `POST /decision`; create-with-seat mints a per-seat token.
- **`frontend/CLAUDE.md`** — player vs spectator mode; the token lives in `sessionStorage` (never
  the URL); `TurnInput` + role banner; the two new scoped events fold through `applyEvent`.
- **Overview `2026-06-22-werewolf-backend-design.md` §9** — mark **M6 — Human-play** landed; note
  the contract gained `agent.role_assigned` + `game.input_requested` and the WS gained per-seat
  scoping.
- **This spec** — committed on `feat/werewolf-backend`.

## 18. Done = handoff

- All ACs met; every iteration test green; both suites run **offline**.
- Choosing **Play** for a Live werewolf game creates a real game with a human seat, returns a
  secret token, and the viewer streams a **scoped** feed (only what the seat may see) while
  `TurnInput` drives the human's turns; **Watch** is the unchanged M5 spectator path.
- A human **cannot** see hidden roles, other seats' private channels, or AI beliefs on the wire —
  enforced server-side and asserted in tests.
- The contract gained two additive scoped events (`schemas.py` + `events.ts` together); the WS
  gained `?token=` scoping; `applyEvent`'s prior folds are unchanged.
- The opt-in manual Play check passes (full round; no hidden info on the wire; mid-turn reconnect).
- `backend/CLAUDE.md`, `frontend/CLAUDE.md`, and overview §9 updated.
- Commit on `feat/werewolf-backend`.
