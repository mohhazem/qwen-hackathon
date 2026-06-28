# Token & Reliability Optimization (Spec)

**Date:** 2026-06-27
**Parent:** [werewolf-backend overview design](./2026-06-22-werewolf-backend-design.md)
**Builds on:** [M3 — Qwen Agents & Memory](./2026-06-25-m3-qwen-agents-spec.md) (the QwenPlayer / QwenClient / belief layer this spec optimizes)
**Status:** implemented (Tier A + Tier C + Tier B Phase 1 complete; Tier B Phase 2 — structured memory behind the `render_history`/`BeliefState` seams — deferred, seams only). **2026-06-28 correctness fix landed part of Phase 2 early — see §Addendum.**
**Scope:** backend only, plus one mirrored event-contract change (`game.error`)

## Addendum — 2026-06-28 agent-context correctness fix

Live play surfaced two agent-behavior bugs that trace back to *what the Phase-1 compact
projection left out*, not to the token work itself:

1. **Agents addressed dead/exiled players as if still in play.** The engine emitted
   `agent.eliminated` and `game.phase_changed` to the public stream but never added them to the
   agent transcript (`Transcript`), so an agent's working memory had **no record of any death or
   phase boundary** — violating this spec's own "keep game-mechanical facts lossless" principle
   (§1). The only death signal was the volatile `Living players` line. Compounding it,
   `BeliefState.suspicion` retained dead players and was re-injected every turn.
2. **Incoherent, non-human discussion.** The compact projection (`{"t": type, **payload}`,
   minified) gave the model a flat JSON soup with no night/day/round structure and no vote
   *outcomes* — only votes. A non-thinking model can't reconstruct the game state from that.

**Fixes (TDD, all offline tests green):**
- Engine now records `game.phase_changed` and `agent.eliminated` into the transcript
  (`add_public`) — deaths, exiles, and phase/round boundaries are in agent memory.
- `render_history` swapped from minified-JSON → a **structured prose log** (phase/round headers,
  speakers, votes, and elimination *outcomes*). This is the Phase-2 "structured lossless log"
  brought forward for correctness. Trade-off: a few more tokens per event than the minified form,
  but still far below the original `indent=2`, and it carries the game-mechanical facts the model
  needs. It remains append-only / cache-friendly.
- `BeliefState.living_view(living)` prunes dead suspects from the suspicion blob at prompt time;
  the prompt also lists eliminated players explicitly with a "do not address them" instruction.

**Still deferred** from Phase 2: recent-verbatim windowing, chatter reflection/compression, and
belief provenance. `known_facts` is still free-text (dead-player facts not pruned, but the
structured history + explicit dead-roster line make death status unambiguous).

## 1. Purpose

A single all-LLM Werewolf run exhausted the **1,000,000-token free tier** of `qwen-plus`. The
Qwen Cloud analytics showed **~1.03M tokens** (895,697 input + 139,299 output) and, damningly,
**~4,900 requests at a 6.5% success rate**. This spec fixes the root causes so a game costs a
fraction of the tokens, never melts down into a request storm, and runs on capable models across
**fresh per-model free buckets** — **without reducing agent decision quality**.

The guiding constraint, set during brainstorming: **no naive context truncation.** Werewolf is
won by remembering who said / voted / claimed / contradicted what across the *entire* timeline; a
sliding window is a guaranteed quality loss, not a risk. Every token reduction here is either
fully lossless (caching, compact serialization) or confined to a later, optional phase that
compresses only free-form chatter while keeping game-mechanical facts lossless.

## 2. Root cause (evidence)

Two independent problems, both confirmed in source:

**Problem 1 — Quadratic context replay (the ~895K input tokens).**
`prompts.py:67` re-sends the **entire** visible transcript, pretty-printed (`json.dumps(...,
indent=2)`), on **every** turn, followed by the full belief JSON (`:68`). No truncation, no
caching, no compaction. Input grows O(N²) over a game; late-game turns send 15–25K tokens each.
Two free multipliers make it worse: `indent=2` whitespace, and full event envelopes (`seq`,
`game_id`, `ts`, `type`) the model never reasons over.

**Problem 2 — Nested retry storm masked by graceful fallback (the 4,900 req / 6.5% success).**
- `qwen_client.py:21` — a hand-rolled loop of 3 attempts that **catches every exception**
  (`:24`), with **no backoff**, re-sending the full prompt each time.
- `qwen_client.py:33` — `AsyncOpenAI(...)` is built with **no `max_retries`**, so the SDK
  defaults to 2 → its own 3 attempts, nested *inside* the above. **Up to 9 HTTP requests per
  logical decision (3 × 3).**
- DashScope **overloads HTTP 429**: `Throttling.*` is retryable, but `AllocationQuota` / "Free
  allocated quota exceeded" is **terminal**. The "retry everything" rule hammered a dead quota.
- `QwenPlayer.decide` swallows the final exception and returns a **safe fallback**, so the game
  **kept running to the end** firing 9 doomed requests per decision. The graceful fallback is
  what converted one dead quota into thousands of failed requests at a 6.5% success rate.

**Conclusion:** This is our code, not a Qwen billing fault. The 6.5% success rate is the
signature of our own retry storm against an exhausted quota.

## 3. What this works inside (current seams)

Backend (`backend/app/`):
- `players/qwen_client.py` — `QwenClient.complete` (retry/timeout) + `build_openai_transport`
  (binds **one** model via `AsyncOpenAI` → DashScope).
- `players/qwen_player.py` — `QwenPlayer.decide` (one structured call per decision; `_parse_json`;
  `_fallback`; applies `updated_beliefs` to `BeliefState`).
- `games/werewolf/prompts.py` — `build_messages` / `system_prompt` / `user_prompt` (prompt
  assembly; this is where the transcript + beliefs are serialized).
- `games/werewolf/beliefs.py` — `BeliefState` (`suspicion`, `known_facts` (unbounded), `notes`,
  `strategy`).
- `games/werewolf/engine.py` — sequential game loop; `_ask` calls `ctx.ask(player, …)`;
  `build_default_players` constructs the client + one `QwenPlayer` per seat.
- `config.py` — `qwen_api_key`, `qwen_base_url`, `qwen_model` (one model id today).
- `events/schemas.py` ⇄ `frontend/app/types/events.ts` — the mirrored event contract.

Key existing fact that simplifies Tier A: **the game loop is sequential** (`await self._ask`
per agent, no `asyncio.gather`). At ~549 ms/call that's < 2 RPS — far under the 600 RPM cap — so
no client-side rate-limiter/semaphore is needed. The fix is correctness (retry classification +
breaker), not throttling.

## 4. In scope

### Tier A — Reliability (stop the storm)
- Disable the SDK retry loop (`AsyncOpenAI(max_retries=0)`); own retries in **exactly one** layer
  (`QwenClient`).
- **Error classification by DashScope body code**, not HTTP status:
  - *Retryable:* connection/timeout, 408, 409, 5xx, **429 only when code is `Throttling.*`**.
  - *Terminal (never retry):* 400 (`InvalidParameter`, `Arrearage`), 401/403 (`InvalidApiKey`,
    `AllocationQuota.FreeTierOnly`, access-denied), 404, **429 `AllocationQuota` / "Free allocated
    quota exceeded"**.
- **Backoff:** full jitter — `sleep = random(0, min(cap, base · 2^attempt))`; base 0.5 s, cap
  30 s, max ~4 attempts; honor `Retry-After` if present (cap honored value ~60 s).
- **Circuit breaker** (per model, process-shared): 5 consecutive failures → OPEN for 30–60 s →
  single half-open probe. **Any terminal quota/auth error trips it OPEN immediately and latches**
  until config changes — do not auto-probe a dead quota.
- **Loud failure:** when the breaker is open / a terminal error occurs, the engine emits a new
  **`game.error`** event and **aborts the game** instead of finishing on fallback moves. The
  per-turn safe `_fallback` is kept only for genuinely transient single-call misses, not as a mask
  for total API failure.

### Tier B — Phase 1: lossless context (cheap wins + Phase-2 seams)
- **Cache-friendly message order** (stable prefix first, volatile suffix last):
  1. system: rules + role + persona + JSON contract (stable per role+persona);
  2. append-only transcript (stable, growing prefix);
  3. volatile suffix: phase/round, living roster, allies, **current beliefs**, task line.
  Today phase/round/roster sit at the *front* of the user message and beliefs sit *between*
  transcript and task — both poison the cacheable prefix. Move all per-turn-volatile content to
  the end.
- **Compact serialization:** drop `indent=2`; use `separators=(",", ":")`; project each event to
  the minimal agent-facing view (round, actor, action/type, text/target) — drop `game_id`, `ts`,
  raw `seq`. Lossless; ~37–62% fewer tokens. **This is the lever that stretches the free buckets**
  (caching does not — see §6).
- **Implicit caching + instrumentation:** rely on automatic implicit caching (no `cache_control`
  yet); read and log `usage.prompt_tokens_details.cached_tokens` so hit rate is measurable for
  paid mode.
- **Cap `known_facts`** to a bounded most-recent/most-relevant N so the volatile suffix can't grow
  unbounded.
- **Phase-2 seams (the "leave hooks" decision):**
  - Route all history rendering through a single replaceable function (e.g.
    `render_history(transcript) -> str`) so Phase 2 can swap pretty-JSON → structured lossless
    log (tabular) + recent-verbatim window + reflection-of-chatter without touching engine/player.
  - Keep `BeliefState` as the belief seam; Phase 2 adds provenance (source turn, prior value,
    superseded flag), non-monotonic revision, and re-grounding against the lossless log.

### Tier C — Model tiering across fresh free buckets
- **Per-action model routing** (`QwenClient.complete` / transport accept a `model` arg; today they
  bind one model):
  - *Discussion* (`speak`, `wolf_chat`) → **`qwen3-235b-a22b`**, non-thinking, JSON mode.
  - *Actions/votes* (`night_kill_vote`, `seer_check`, `day_vote`) → **`qwen-flash`**, non-thinking,
    JSON mode.
  - Budget fallback for discussion: **`qwen3-30b-a3b`** (cheaper, own bucket).
- **Single call per turn, non-thinking everywhere** (no two-step). Pass **`enable_thinking:
  false`** explicitly on the open-source models — `qwen3-235b-a22b`/`qwen3-30b-a3b` default
  thinking *on*, which breaks JSON mode and triples output cost.
- **Pin dated model snapshots** where available to avoid alias drift.
- Config gains `discussion_model` + `action_model` (with the action→model map living near the
  engine's action types).

### Out of scope (deferred)
- Tier B Phase 2 (structured lossless log + reflection + belief provenance) — seams only, no impl.
  *(Update 2026-06-28: the structured-log half was implemented early as a correctness fix — see §Addendum. Reflection, recent-verbatim windowing, and belief provenance remain deferred.)*
- Explicit `cache_control` caching — revisit once paid and after measuring implicit hit rate.
- Client-side rate-limiter/semaphore — unnecessary while the loop is sequential.
- Thinking-mode / two-step discussion — explicitly not chosen.
- Frontend changes beyond the `game.error` type mirror + minimal handling.

## 5. Contract change — one additive event

Per root `CLAUDE.md`, `backend/app/events/schemas.py` and `frontend/app/types/events.ts` change in
the **same commit**.

- **`game.error`** — emitted when the game aborts due to a terminal provider failure / open
  breaker. Payload (draft): `{ "reason": string, "code": string | null, "phase": string, "round":
  int }`. `reason` is human-readable ("Qwen quota exhausted — game aborted"); `code` carries the
  DashScope error code when known (e.g. `AllocationQuota`). Audience: PUBLIC (spectator + any
  player) — a fatal stop is not secret. Folds through the store reducer like any other event; the
  frontend shows a terminal banner and stops expecting further events.

## 6. Free-tier mechanics (verified — shapes the strategy)

From Alibaba Cloud Model Studio docs:
- **Free quota is PER MODEL**, 1,000,000 tokens each, International/**Singapore only**, shared
  across RAM users. Exhausting `qwen-plus` does **not** touch `qwen3-235b-a22b`, `qwen-flash`,
  `qwen3-30b-a3b`, etc. → the tiering doubles as a free-runway reset (~2–3 untouched buckets).
- **The 90-day validity clock is account-wide**, not per bucket — spreading load buys *more
  tokens*, not *more time*.
- **Free quota is real-time-inference only and explicitly EXCLUDES context caching** (and batch,
  fine-tune). So caching's 80–90% discount is a **paid-mode** win; during free-tier dev/demo the
  token-stretchers are **compact serialization + the reliability fixes**. Caching is still wired
  now (zero-cost, instrumented) so it pays off the instant the project goes paid.
- **Caveat to verify in console:** whether `qwen-plus` vs `qwen-plus-latest` vs `qwen3.x-plus` are
  separate buckets is undocumented; do **not** assume a second Plus bucket. Distinct model IDs
  (`qwen-flash`, `qwen3-30b-a3b`, `qwen3-235b-a22b`, `qwen-max`) are well-supported as separate
  buckets. Confirm exact remaining balances before relying on any single bucket.

### Reference figures (for the plan; verify before relying)
- Caching: implicit hit = 20% of input price (80% off); explicit hit = 10% (90% off), 5-min TTL,
  +25% write, ≥1024-token prefix. Ordering "most-stable-first, most-volatile-last" is officially
  endorsed.
- Prices ($/1M, intl, ≤256K tier): qwen-flash 0.05/0.40; qwen3-30b-a3b 0.20/0.80 (non-thinking);
  qwen-plus 0.40/1.20; qwen3-235b-a22b 0.70/2.80 (non-thinking); qwen-max 1.60/6.40.
- Capability (Arena-Hard): qwen3-235b-a22b 95.6 > qwen3-32b 93.8 > qwen3-30b-a3b 91.0.
- Limits (intl qwen-plus): 600 RPM / 1.5M TPM. SDK default `max_retries=2`; honors `Retry-After`.
- DashScope JSON mode requires the literal word "json" in messages and is **non-thinking only**;
  do not set `max_tokens` with JSON mode.

## 7. Testing (offline, TDD; matches project convention)

All tests offline — no network, no real LLM (the `QwenClient` transport is an injected fake, as
today). Backend: `cd backend && python -m pytest`.

- **Tier A — retry/classification:** fake transport raising (a) a retryable error → retried with
  backoff up to max attempts then surfaced; (b) a terminal `AllocationQuota` 429 → **not retried**,
  surfaced immediately; (c) success on attempt 2 → returns, no further calls. Assert exact transport
  call counts (proves no nesting / no over-retry).
- **Tier A — circuit breaker:** N consecutive failures → OPEN (subsequent calls fail fast without
  hitting transport); terminal error trips OPEN on the first occurrence; half-open probe behavior.
- **Tier A — abort:** engine receives a terminal failure → emits `game.error` and stops the loop
  (assert the event + that no further `_ask` happens).
- **Tier B — prompt order & serialization:** `build_messages` puts the stable prefix first and
  volatile content last; transcript/beliefs serialized compact (no indent, stripped envelope
  fields); `known_facts` capped at N. Snapshot/sanity assertions on the assembled strings.
- **Tier B — caching instrumentation:** `cached_tokens` is read from a fake usage object and
  logged without error (no behavior change when absent).
- **Tier C — routing:** `speak`/`wolf_chat` resolve to the discussion model; vote/kill/seer resolve
  to the action model; `enable_thinking: false` is sent for the open-source models. Assert the
  model + params passed to the transport per action type.
- **Contract:** `game.error` round-trips through the schema; the TS mirror is updated in the same
  commit (lightweight FE handling test if a store reducer test exists).
- Full pytest suite only at final review (suite is slow; use targeted regressions per task).

## 8. Acceptance criteria

- A simulated full game on fake transports issues **exactly one HTTP request per successful
  decision** (no nesting), and a terminal-quota condition produces **one** failed attempt then a
  `game.error` abort — not a storm.
- No code path retries a terminal `AllocationQuota`/auth/400 error.
- `build_messages` output: stable prefix first, volatile suffix last, compact serialization, capped
  `known_facts` — verified lossless (same information, fewer tokens) and structurally byte-stable
  across turns for the prefix.
- Discussion turns route to `qwen3-235b-a22b` (or configured discussion model) and action turns to
  `qwen-flash`, both non-thinking JSON; `enable_thinking:false` sent where required.
- `game.error` exists in both contract mirrors and the frontend handles it without crashing.
- History rendering and the belief layer are isolated behind seams such that Tier B Phase 2 is an
  additive change (documented in the plan's migration map).

## 9. Suggested sequencing (for the plan)

1. **Tier A + Tier C** first — unblocks running safely on a fresh free bucket *and* protects it
   from a repeat storm. (Tier C is urgent: `qwen-plus` is already dead.)
2. **Tier B Phase 1** — efficiency + free-bucket stretching (compact serialization, cache-friendly
   order, cap, instrumentation, seams).
3. **Tier B Phase 2** — future milestone; only seams land now.

## 10. Things to verify in the Qwen console before/while implementing

- Exact remaining free-token balances per model (esp. that `qwen3-235b-a22b`, `qwen-flash`,
  `qwen3-30b-a3b` buckets are untouched).
- That `qwen3-235b-a22b` and `qwen-flash` are callable from the intl OpenAI-compatible endpoint
  with the exact model IDs used.
- Whether implicit cache hits register in `usage.prompt_tokens_details` on this account/endpoint.

## 11. Docs to update alongside implementation

- `backend/CLAUDE.md` — note per-action model routing, the resilient client (single retry layer +
  breaker), and the `game.error` abort behavior.
- Root `CLAUDE.md` event-contract list — add `game.error`.
- This spec's status → implemented (done; Tier B Phase 2 remains a deferred seam).
