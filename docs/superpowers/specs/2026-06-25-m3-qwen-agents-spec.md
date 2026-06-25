# M3 — Qwen Agents & Memory (Spec)

**Date:** 2026-06-25
**Parent:** [werewolf-backend overview design](./2026-06-22-werewolf-backend-design.md)
**Builds on:** [M1 — Foundations & Watch Path](./2026-06-22-m1-foundations-spec.md) (complete),
[M2 — Werewolf Engine](./2026-06-23-m2-werewolf-engine-spec.md) (complete)
**Milestone:** M3 of 5 (the overview's original 3-milestone plan was split — see below)
**Status:** spec — to be turned into plan(s) next

## 1. Purpose

Replace the deterministic `ScriptedPlayer` with a real **`QwenPlayer`**: on each `ctx.ask(...)`,
it makes **one structured LLM call** that folds reflect-then-act into a single round-trip,
backed by a persistent **memory/belief layer** (the theory-of-mind core). It adds prompts,
robustness (timeout/retry/safe fallback), registry wiring with graceful fallback, and a 7th
event — `agent.belief_updated` — that streams each agent's evolving beliefs to watchers as
god-view content.

When M3 is done, `POST /api/games {game_type:"werewolf"}` runs a **real Qwen-powered game**
live from the existing frontend (with a DashScope key set), with beliefs on the wire and in
the `DecisionStore`; and still runs a legal game with **no** key (ScriptedPlayer fallback).

This spec is **M3 — backend-centric, plus the minimal frontend contract mirror only.** The
belief **visualization** and the god-view/per-seat **toggle** are M4; actual **human-play**
is M5 (see §2).

## 2. Milestone decomposition (the overview's M3 was split)

The overview (`2026-06-22-werewolf-backend-design.md` §9) originally planned 3 milestones
ending at "M3 — Qwen agents & memory," which bundled agent work with a belief visualization.
That bundle is too large for one milestone, so it is split:

| Milestone | Scope | Status |
|---|---|---|
| **M3 — Qwen agents & memory** (this spec) | `QwenPlayer`, memory/belief layer, single structured call, prompts, robustness, registry wiring + fallback, **emit** `agent.belief_updated`, and the **minimal** frontend contract mirror (add the event to `events.ts`, fold it into the store as latest-beliefs-per-agent, **no UI/toggle**) | now |
| **M4 — Belief visualization & viewer toggle** | suspicion-vector viz, reasoning/notes panel, god-view ↔ per-seat **sanitized** toggle (client-side). The per-seat view is the sanitization a human player will need | next |
| **M5 — Human-play** | a human takes a seat: input path into the engine, the game loop **blocking** on human input (with timeout), and **server-side per-watcher event scoping** so the human never receives hidden roles | after M4 |

**Why M3 includes a frontend change at all.** The event contract is two mirrored files that
must change together in the same commit (root `CLAUDE.md`). Emitting `agent.belief_updated`
from the backend therefore requires adding it to `frontend/app/types/events.ts` and folding
it into the Pinia store in the **same commit**. The store's `applyEvent` is a `switch` with no
`default`, so an unrendered branch is non-breaking — the minimal mirror is safe. The
**visualization** (which renders that stored data) is the part deferred to M4.

The overview's §9 milestone table is updated to reflect this split in the same commit as this spec.

## 3. In scope

**Backend (`backend/app/`):**

- `players/qwen_client.py` — `QwenClient`: wraps `AsyncOpenAI(base_url=settings.qwen_base_url,
  api_key=settings.qwen_api_key)`. One method `async complete(messages, *, response_format,
  temperature, timeout) -> str`, owning a per-call **timeout** and **bounded retries**.
  Injectable — tests pass a `FakeClient` with the same surface.
- `players/qwen_player.py` — `QwenPlayer(id, client, beliefs)`: implements
  `Player.decide(observation, action_space) -> AgentDecision`. The **game-agnostic** loop:
  build messages → call → parse → update its `BeliefState` → pack telemetry → return decision;
  safe fallback on any failure. Holds its `BeliefState` across calls.
- `games/werewolf/beliefs.py` — `BeliefState` model + update logic (werewolf-specific schema).
- `games/werewolf/prompts.py` — system + user prompt assembly per `action_type`; temperature policy.
- `games/werewolf/engine.py` — two changes only: (a) when `players is None`, build defaults via a
  new `build_default_players(config, api_key=...)` helper (Qwen vs Scripted, see §8); (b) inside
  `_ask`, after `record_decision`, **emit `agent.belief_updated`** when the decision's telemetry
  carries `beliefs`.
- `events/schemas.py` — add the `agent.belief_updated` variant to the discriminated union.
- `requirements.txt` — add `openai` (the async OpenAI SDK; DashScope OpenAI-compatible mode).

**Frontend (`frontend/app/`) — minimal mirror only:**

- `types/events.ts` — add `AgentBeliefUpdatedEvent` and include it in the `GameEvent` union
  (same commit as `schemas.py`).
- `stores/game.ts` — fold `agent.belief_updated` into state as **latest beliefs per agent**
  (`beliefs: Record<agentId, Beliefs>`). No new component, no toggle. The existing `switch`
  stays non-breaking for any event it doesn't yet render.

## 4. Out of scope (later milestones / documented seams)

- The belief **visualization**, the reasoning/notes panel, and the god-view ↔ per-seat
  **toggle** — **M4**.
- **Human-play**: input path into the engine, blocking turns, server-side per-watcher event
  scoping — **M5**. (The `Player.decide` seam is already the right shape: a future
  `HumanPlayer` implements the same async `decide` and awaits human input; the engine loop is
  unchanged.)
- A fully **game-agnostic `LLMPlayer`** (mechanics extracted from werewolf prompt/belief
  knowledge) — a seam for **game 2 (investigation)**.
- Request-driven game config, analytics, the `manifest` field, rolling-summary memory,
  Redis/Arq — unchanged documented seams from earlier milestones.

## 5. The agent's reasoning core — one structured call per `ctx.ask`

The model returns **one JSON object**, fields ordered **reasoning-first** so generation
conditions the action (reflect-then-act within a single round-trip — no second call):

```jsonc
{
  "private_reasoning": "...",          // chain-of-thought; telemetry only
  "updated_beliefs": { ... },          // the agent's new BeliefState (see §6)
  "action": { "type": "...", "target": "..." },
  "message": "..."                     // the utterance (public by day, private at night)
}
```

`QwenPlayer.decide` then:

1. **Forces** `action.type = action_space.action_type` (the model can't pick a wrong action
   type); takes only `target`, `message`, `updated_beliefs`, `private_reasoning` from the model.
2. Persists `updated_beliefs` into its own `BeliefState`.
3. Packs `private_reasoning` + the new beliefs into `AgentDecision.telemetry`.
4. Returns `AgentDecision{message, action, telemetry}`. `AgentDecision` is **unchanged** —
   `telemetry` is already a free dict.

The engine's existing clamp still validates `action.target ∈ legal targets` and clamps an
illegal/missing target to a safe default — **the LLM never bypasses the moderator.**

**Decision: single call, not multi-call.** The per-turn cognitive load is small (an 8-player
short game's visibility-scoped transcript is tens of short messages; the `BeliefState` is
compact; the task is scoped to one `action_type` with an explicit legal-target list). A strong
model handles that in one pass, and the reasoning-first field ordering buys reflect-then-act for
free. The belief layer carries continuity **between** calls, so each call stays cheap.

**Documented escape hatch:** if live output quality demands it, split reflection into its own
call (call 1 → persist `updated_beliefs`; call 2 → act given them). The belief layer is exactly
the seam that makes that split clean. **Build single-call first; escalate only on evidence.**

## 6. The memory / belief layer

`BeliefState` (`games/werewolf/beliefs.py`) is held **inside each `QwenPlayer` instance**,
persistent across that agent's turns:

```jsonc
{
  "suspicion":   { "<agent_id>": 0.0–1.0 },   // numeric wolf-likelihood, per living/known player
  "known_facts": ["free-text observation", ...],  // god-view text (e.g. seer results, role claims)
  "notes":       "free-text running read of the table",
  "strategy":    "free-text current plan"
}
```

- **Seeded** at game start: blank suspicion/facts, a default strategy. (Fellow-wolf identity is
  not seeded into beliefs — it arrives every turn in `Observation.allies`, which is authoritative.)
- **Working memory** stays the `Observation.transcript` — rebuilt per turn, already
  visibility-scoped (public + the agent's own private channel). No change.
- **Fed into every prompt**; **replaced/merged** by each call's `updated_beliefs`.
- Reaches the **`DecisionStore`** via the telemetry that `ctx.record_decision` already writes,
  and reaches the **live stream** via `agent.belief_updated` (§7). **No new store.**

**Deliberate: `known_facts` is `list[str]` (free text), not a typed `{id: role}` map.** This is
the cleaner reading of "full god-view" — the seer's certain knowledge appears for the spectator
as text (like the existing private seer-result message), but **no typed role field** is
introduced before `game.ended`. M2's structural guarantee stays literally intact (see §9).

## 7. Prompts, structured output, robustness

**Structured output: JSON mode, not tool-calling.** `response_format={"type":"json_object"}`,
with the output schema described in the prompt and the literal word **"json"** present (the
DashScope caveat). The parser is **defensive**: `json.loads`, then a first-`{...}`-object
extraction, then the §7 fallback on total failure. One fixed output shape doesn't justify
tool-call ceremony.

**Prompt assembly** (`games/werewolf/prompts.py`), two messages:

- **system:** role + rules of Werewolf + the agent's **persona** (from the roster, for voice) +
  faction strategy guidance (wolves coordinate/deflect; village/seer find wolves) + the JSON
  output contract.
- **user:** the visibility-scoped `transcript` (working memory) + the agent's **current
  `BeliefState`** + the moderator task for *this* `action_type`, including the explicit legal
  **`targets`** list.

**Temperature policy:** low (~0.2) for choices — `night_kill_vote`, `seer_check`, `day_vote`;
higher (~0.8) for talk — `speak`, `wolf_chat`. Configurable.

**Robustness — one flaky call never crashes a game.** `QwenClient` enforces a per-call
**timeout** (default ~20s) and **bounded retries** (default 2) on timeout/transient errors. If
all retries fail *or* JSON won't parse, `QwenPlayer` returns a **safe fallback** `AgentDecision`:
no `action` (engine clamps to abstain-where-allowed, else a deterministic legal target) and a
neutral/empty `message`, with `telemetry.fallback = true`. **Beliefs are left at their last good
value** on fallback.

## 8. Registry wiring + graceful fallback

`register("werewolf", WerewolfGame)` stays; the factory is still `WerewolfGame()`. When
`players is None`, `__init__` delegates to `build_default_players(config,
api_key=settings.qwen_api_key)`:

- **key present →** one `QwenPlayer` per agent, sharing one `QwenClient` built from settings,
  each seeded with a blank `BeliefState`.
- **key blank →** `ScriptedPlayer`s (M2 behavior) + a **logged warning**.

Tests still pass `players=...` explicitly, so the M2 suite stays **zero-network**. The keyless
fallback means a fresh clone runs a legal game with no DashScope account.

## 9. The `agent.belief_updated` event + hidden-role-safety

Mirrored in **both** `events/schemas.py` and `types/events.ts` in one commit (root rule).

```jsonc
// agent.belief_updated  (god-view content)
{
  "agent_id": "casimir",
  "round": 2,
  "beliefs": {
    "suspicion":   { "aldric": 0.7, "bram": 0.2, "delphine": 0.4 },
    "known_facts": ["checked edda → villager", "felix claimed seer (doubt it)"],
    "notes":       "bram is steering votes — classic wolf tell",
    "strategy":    "stay quiet, back delphine's read"
  }
}
```

**When emitted:** the engine emits it inside `_ask`, right after `record_decision`, whenever the
decision's `telemetry` carries `beliefs` — i.e., **only on real Qwen turns**. The ScriptedPlayer
fallback produces no beliefs, so a keyless/fallback game emits none (non-breaking). A wolf
reasons twice at night (`wolf_chat`, then `night_kill_vote`) → two snapshots; that
belief-evolution timeline is the showcase and benefits replay.

**Frontend fold:** `stores/game.ts` records `beliefs[agent_id] = payload.beliefs` (latest per
agent). No rendering in M3.

**Hidden-role-safety amendment (vs M2 AC2).** `agent.belief_updated` is **god-view content** —
same category as the already-broadcast `private`-channel wolf-chat and seer-result messages.
Because `known_facts` is free text and `suspicion` is numeric, **no typed `{agent_id, role}`
field appears before `game.ended.reveals`** — M2's structural guarantee is preserved literally.
`game.created.agents` still carries no role. `game.ended.reveals` remains the canonical full role
disclosure. M4's per-seat "sanitized" view withholds other agents' belief events client-side;
M5's human-play enforces it server-side.

## 10. Acceptance criteria

- **AC1 — drop-in.** `QwenPlayer` implements `Player.decide`; engine call sites are unchanged;
  `ScriptedPlayer` still works (M2 suite green).
- **AC2 — single structured call.** One round-trip per `ctx.ask` returns `{private_reasoning,
  updated_beliefs, action, message}`; `action.type` is forced to the asked type; the engine
  clamp remains authoritative over `target`.
- **AC3 — belief layer.** `BeliefState` is seeded at start, fed into every prompt, persists
  across an agent's turns, and is updated by each call; it is recorded to the `DecisionStore`
  via telemetry.
- **AC4 — prompts.** The system message carries role/rules/persona/strategy/JSON-contract; the
  user message carries the visibility-scoped transcript + current beliefs + legal targets +
  task. Temperature is low for choices, higher for talk.
- **AC5 — structured output + parsing.** JSON mode with "json" present in the prompt; defensive
  parse (json → first-object extraction → fallback).
- **AC6 — robustness.** Per-call timeout + bounded retries; any failure (timeout/transient/parse)
  → safe fallback decision; the game never crashes; beliefs unchanged on fallback.
- **AC7 — belief event.** `agent.belief_updated` is emitted on real Qwen turns only, with the §9
  payload; it is mirrored in `schemas.py` ↔ `events.ts` in the same commit; the store folds it
  (latest beliefs per agent) and the store `switch` stays non-breaking.
- **AC8 — hidden-role safety.** No typed `{agent_id, role}` data appears before
  `game.ended.reveals`; `game.created.agents` carries no role; belief events are god-view
  (numeric suspicion + free-text facts).
- **AC9 — registry/fallback.** `POST /api/games {werewolf}` builds `QwenPlayer`s when
  `qwen_api_key` is set, else `ScriptedPlayer`s + a logged warning; the M1 watch path (backfill,
  live tail, replay, resume) carries the new event unchanged.
- **AC10 — test isolation.** The full M3 default suite runs with **zero network** (FakeClient);
  the live test is opt-in/marked and excluded from the default run.
- **AC11 — seams documented.** Generic `LLMPlayer` extraction (game 2), the M4 belief viz, and
  M5 server-side scoping are documented as seams; this milestone does not build them.

## 11. Test plan (TDD; each iteration independently testable)

In-memory stores, ASGI/WS test client where needed, a `FakeClient` for the LLM, **no network**.

| Iteration | Delivers | Its own test (green before moving on) |
|---|---|---|
| 1 | `QwenClient` + `FakeClient` | timeout raises after the bound; retries up to the cap then surface; `FakeClient` returns canned content (AC6 primitives) |
| 2 | `BeliefState` + `prompts.py` | belief seed/update/merge; prompt assembly contains role/rules/persona/strategy/contract (system) and transcript/beliefs/targets/task (user) (AC3, AC4) |
| 3 | `QwenPlayer.decide` on `FakeClient` | single call → parse → **force `action.type`** → belief persistence across two calls → telemetry packing; **fallback** on timeout and on malformed JSON, beliefs unchanged (AC2, AC3, AC5, AC6) |
| 4 | belief event + schema mirror + store fold | engine emits `agent.belief_updated` from telemetry with the §9 payload; `schemas.py` validates it; `events.ts` mirrors it; store folds latest-per-agent; hidden-role safety holds over the full log (AC7, AC8) |
| 5 | registry wiring + integration | `build_default_players` picks Qwen with a key / Scripted + warning without; a **full Qwen-on-FakeClient game** runs through the M1 watch path (backfill/live/replay/resume); a ScriptedPlayer game emits **no** belief events (AC1, AC9) |
| 6 | docs | `backend/CLAUDE.md` (QwenPlayer landed), overview §9 milestone table (M3/M4/M5 split — done in the spec commit), agent-design rationale writeup, opt-in **live-test** instructions (AC11) |

## 12. Migration map (lean now → full architecture later)

| Lean (M3) | Full architecture (later) | Swap cost |
|---|---|---|
| `QwenPlayer` imports werewolf prompts/beliefs | generic `LLMPlayer` + per-game prompt/belief modules (game 2) | extract the call/parse/robustness loop; werewolf knowledge becomes injected collaborators |
| beliefs broadcast full god-view; sanitized view is client-side (M4) | server-side per-watcher event scoping (M5) | the same event, filtered per connection before send |
| `QwenClient` over `AsyncOpenAI` → DashScope | unchanged; or pooled/queued under Arq workers | the client surface is already isolated and injectable |
| belief telemetry recorded, unused | analytics reads `DecisionStore` (suspicion/influence metrics) | telemetry already wired |

## 13. Done = handoff

- All ACs met; every iteration test green; the default suite is **zero-network**.
- `POST /api/games {game_type:"werewolf"}` runs a **real Qwen game** live from the existing
  frontend with a DashScope key set (manual live test), and a legal **fallback** game with no key.
- `agent.belief_updated` is on the wire and mirrored in both schema files; the store folds it.
- `backend/CLAUDE.md` updated (QwenPlayer landed); the overview §9 milestone table reflects the
  M3/M4/M5 split.
- Commit on `feat/werewolf-backend`.
