# M4 — Belief Visualization & Viewer Toggle (Spec)

**Date:** 2026-06-25
**Parent:** [werewolf-backend overview design](./2026-06-22-werewolf-backend-design.md) §9
**Builds on:** [M1 — Foundations & Watch Path](./2026-06-22-m1-foundations-spec.md) (complete),
[M2 — Werewolf Engine](./2026-06-23-m2-werewolf-engine-spec.md) (complete),
[M3 — Qwen Agents & Memory](./2026-06-25-m3-qwen-agents-spec.md) (complete)
**Milestone:** M4 of 5
**Status:** spec — to be turned into plan(s) next

## 1. Purpose

Render the belief data that M3 already streams. M3 added the `agent.belief_updated`
event, mirrored it into `frontend/app/types/events.ts`, and folded it into the Pinia store
as **latest beliefs per agent** — deliberately with **no UI**. M4 builds that UI: a
**Belief Inspector** (suspicion vectors + the agent's notes / strategy / known-facts) and a
**god-view ↔ per-seat toggle** that sanitizes the view to a single player's perspective.

When M4 is done, a watcher can click any seat to see that agent's evolving beliefs, and can
flip the whole viewer into a per-seat "sanitized" mode that withholds the god-view content a
human player must never see. That per-seat sanitization is the client-side embryo of the
server-side per-watcher scoping M5 needs for human-play.

**This is a frontend-only milestone.** No backend change, no event-contract change. The
belief data is already on the wire and already in the store; M4 adds a read-time projection
over it plus the components that render it.

## 2. Milestone context

The overview's original "M3" bundled agent work with belief visualization; that bundle was
split (see M3 spec §2) into **M3** (agents/memory + belief event + minimal contract mirror),
**M4** (this spec — belief viz + viewer toggle), and **M5** (human-play). M4 picks up exactly
where M3's deliberate "no UI" stopped.

What M3 already delivered that M4 consumes (no change needed):

- `events.ts` — `AgentBeliefs { suspicion: Record<string, number>, known_facts: string[],
  notes: string, strategy: string }` and `AgentBeliefUpdatedEvent`.
- `stores/game.ts` — `beliefs: Record<agentId, AgentBeliefs>`, folded by the existing
  `applyEvent` `agent.belief_updated` branch (latest per agent). The store comment already
  flags it as "folded but not yet rendered (M3)."

## 3. The current frontend (what M4 works inside)

- A polished **2D** viewer (not 3D — see §10). `pages/games/[id].vue` lays out a header bar,
  `PhaseBanner`, a three-column grid — left rail (`AgentCard` list, "The Table") ·
  `DialogueFeed` ("Proceedings") · `EventLog` ("Ledger") — and a `VerdictBanner`.
- `composables/useGameSocket.ts` is **still a mock**: it replays `mocks/scripts.ts` through
  the same envelope and the same single `store.applyEvent` dispatch the real socket will use.
  The frontend has never opened a real WebSocket. The mock script contains **no**
  `agent.belief_updated` events.
- Components never touch the socket; they read reactive store state (root + `frontend/CLAUDE.md`
  rule). M4 keeps this invariant.

## 4. In scope (`frontend/app/`)

- **`stores/game.ts`** — add view state and derived getters (§5). `applyEvent` (the event
  fold) is **unchanged**.
- **`utils/beliefs.ts`** (new) — the pure, tested core: `sanitizeForSeat`, `rankSuspicion`,
  `suspicionColor` (§5, §7, §8).
- **`components/game/BeliefInspector.vue`** (new) — the focused agent's beliefs (§6, §8).
- **`components/game/ViewModeToggle.vue`** (new) — god-view ↔ per-seat + "Viewing as" banner (§6).
- **`components/game/AgentCard.vue`** (extend) — focus selection, focused highlight, a
  "beliefs just updated" pulse (§6).
- **`pages/games/[id].vue`** (extend) — host the right column as a **Ledger ⇄ Beliefs** tab;
  mount the toggle in the header bar (§6).
- **`mocks/scripts.ts`** (extend) — add `agent.belief_updated` events to the **werewolf**
  timeline so the inspector renders deterministically offline and tests have fixtures (§9).
- **Test harness** — add `vitest`, `@vue/test-utils`, `happy-dom`, and a `test` script;
  the frontend's first automated tests (§11).
- **Docs** — correct `frontend/CLAUDE.md`; update overview §9 M4 row (§15).

## 5. Architecture — sanitization as a read-time projection

The god-view ↔ per-seat distinction is a **pure projection over the unchanged event fold**,
expressed as Pinia getters. The store keeps folding **all** events into full god-view truth
exactly as in M3; the toggle only changes how that truth is *read*.

Add to store state:

```ts
viewMode: 'god' as 'god' | 'seat',   // default god-view
focusedSeatId: null as string | null, // god: whose beliefs the inspector shows
                                       // seat: which seat we are "playing as"
```

Add getters (the projection):

- `inspectedBeliefs` → the `AgentBeliefs` for `focusedSeatId`, or `null` (drives the inspector).
- `visibleMessages` → in god-view, all `messages`; in per-seat, **public-channel messages
  only** (§7).
- `beliefsAvailable(agentId)` → in god-view, true for any agent; in per-seat, true only for
  `focusedSeatId` (so the inspector can never open another seat's beliefs).

These getters delegate to the pure helpers in `utils/beliefs.ts` (§4), so the projection logic
is unit-testable independent of the store.

`focusedSeatId` does double duty: in god-view it selects which agent to inspect; in per-seat
it is the seat whose perspective the whole viewer adopts. Entering per-seat adopts the
currently-focused agent if any, else prompts the user to pick a seat.

**Why this approach** (alternatives considered):

- **Separate composable** — same logic in a `useBeliefView()` rather than getters. Redundant:
  Pinia getters already give reactive derivation; a composable just splits state across two
  places.
- **Sanitize before the fold** (drop events at dispatch in per-seat mode) — rejected: it
  breaks the single-fold / backfill / replay / resume invariant, and toggling would force a
  re-fold. Withholding-before-send is precisely M5's **server-side** job, not a client toggle.

The chosen projection means toggling mode triggers **zero re-folding**, keeps the raw fold as
the single source of truth, and makes sanitization a pure function the tests can pin down.

## 6. Components (all in the existing 2D viewer)

- **`BeliefInspector.vue`** (right column) — for `inspectedBeliefs`: header (the agent's
  name), **ranked suspicion bars** (§8), **Known facts** (list), **Notes** (free text),
  **Strategy** (free text). Renders an empty/"no beliefs yet" state when `inspectedBeliefs` is
  null (before the focused agent's first belief event). Reads getters only. (The store folds
  only the latest `AgentBeliefs` per agent, not the snapshot's round; round/phase context
  stays in the existing `PhaseBanner`, so `applyEvent` needs no change — §10.)
- **`ViewModeToggle.vue`** (header bar) — flips `viewMode`. In per-seat it shows a
  `Viewing as: <name>` banner and the seat being played; switching back to god-view restores
  full visibility. Writes only `viewMode` / `focusedSeatId` via store actions.
- **Right-column host** (`pages/games/[id].vue`) — a small **Ledger ⇄ Beliefs** tab so the
  existing `EventLog` stays reachable; clicking a seat sets `focusedSeatId` and flips to the
  Beliefs tab.
- **`AgentCard.vue`** (extend) — clicking sets `focusedSeatId` (focus); a focused-highlight
  style; a subtle "beliefs just updated" pulse keyed off the latest belief event for that
  agent. Existing speaking/votes/eliminated styling is untouched.

Selection and mode are the **only** new writes to the store, and they go through actions —
the "components read, nothing else writes the fold" rule holds.

## 7. Per-seat sanitization (the rule) + hidden-role safety

- **god-view** (default): every agent's beliefs are inspectable; all messages — public and
  `private` (wolf-chat, seer results) — are shown.
- **per-seat `X`:** the inspector exposes **only X's beliefs** (others withheld via
  `beliefsAvailable`); **all `private`-channel messages are withheld** from the feed. The
  client cannot route private messages per-recipient because `agent.message` carries only
  `{ agent_id, text, channel }` — no recipient field — so it cannot tell X's own wolf-chat
  from another seat's seer result. Withholding all private content is the safe, honest
  approximation. A `Viewing as X` banner makes the mode explicit.

**Hidden-role safety.** Roles are already `null` in the store until `game.ended.reveals` for
every viewer (M2/M3 guarantee), so per-seat introduces no new role exposure. The belief event
is god-view content (numeric suspicion + free-text facts; no typed `{agent_id, role}`), so
god-view remains consistent with the existing contract.

**Documented limit → M5.** Faithful per-recipient routing — a wolf seat seeing its *own*
wolf-chat while a villager seat sees neither wolf-chat nor seer results — requires
**server-side per-watcher event scoping**, which is M5. M4's per-seat view is the client-side
approximation: correct about *withholding* god-view content, not yet about *selectively
restoring* the seat's own private channel. The §5 projection is the exact seam M5 moves to the
server (filter per connection before send).

## 8. Suspicion visualization

`rankSuspicion(suspicion)` returns the suspicion map as entries **sorted descending by value**
(stable on ties). `BeliefInspector` renders one **horizontal bar per agent**: name · a track
whose fill width is the value · the numeric value as a percentage. `suspicionColor(v)` scales
the fill from calm (low) to crimson (high). Eight seats render comfortably. Ranked bars are
chosen over heat-chips / qualitative buckets because they preserve the numeric 0–1 signal —
the theory-of-mind core and the analytics gold — while staying legible.

## 9. Mock enrichment

Add `agent.belief_updated` steps to the **werewolf** timeline in `mocks/scripts.ts`, payloads
shaped exactly per the §9 of the M3 spec (`{ agent_id, round, beliefs }`), dispatched through
the same envelope as every other mock step. This lets the inspector render deterministically
offline, drives the demo without a backend, and gives the tests recorded fixtures. The
**investigation** script is left unchanged — the belief layer is werewolf-specific and
investigation has no agent belief model yet.

## 10. Contract & backend — no change

`backend/app/events/schemas.py` and `frontend/app/types/events.ts` are **unchanged**;
`store.applyEvent` is **unchanged** from M3. `private_reasoning` stays **telemetry-only** (in
the `DecisionStore`, off the wire) — the inspector's "reasoning" surface is the agent's
`notes` + `strategy` + `known_facts`, which *are* on the wire. Putting raw chain-of-thought on
screen would be a future **additive** contract change mirrored in both files (root rule); it
is out of scope here.

## 11. Testing (Vitest + @vue/test-utils)

- **Setup** — add `vitest`, `@vue/test-utils`, `happy-dom`, and a `test` script. Runs fully
  offline (no network, no backend) — consistent with the project's zero-network default suite.
- **Pure logic** (`utils/beliefs.ts`) — `sanitizeForSeat` / the projection: per-seat drops
  every other agent's beliefs **and** all private-channel messages; god-view passes everything
  through. `rankSuspicion`: descending sort, stable ties. `suspicionColor`: band boundaries.
- **Components** — `BeliefInspector` renders ranked bars from a beliefs fixture and shows the
  empty state when none; `ViewModeToggle` flips mode and surfaces the banner; `AgentCard`
  pulses/focuses on selection and on a belief update.
- **Store** — getters return the correct projection per mode over a recorded
  `agent.belief_updated` sequence; the raw `events` fold is unchanged by toggling (backfill /
  replay / resume stay god-view-complete).

## 12. Acceptance criteria

- **AC1 — render target.** The belief viz lives in the existing 2D viewer; no 3D dependency
  is added; 3D is recorded as a deferred seam (§10, §14, §15).
- **AC2 — inspector.** Clicking a seat focuses `BeliefInspector`, showing that agent's
  suspicion (ranked bars), `known_facts`, `notes`, and `strategy`; an empty state shows before
  the focused agent's first belief event; the right column toggles Ledger ⇄ Beliefs.
- **AC3 — suspicion viz.** Horizontal bars, sorted descending by value, fill color scaled
  calm→crimson, with the numeric value shown.
- **AC4 — view-mode toggle.** A header toggle flips god-view ↔ per-seat; per-seat shows a
  `Viewing as <name>` banner.
- **AC5 — sanitization.** In per-seat `X`, only `X`'s beliefs are exposed and **all**
  private-channel messages are withheld; god-view exposes all beliefs and messages. Covered by
  tests in both modes.
- **AC6 — projection architecture.** Sanitization is a read-time projection (store getters)
  over the unchanged event fold; toggling triggers no re-fold; backfill/replay/resume carry
  full god-view history.
- **AC7 — no contract/backend change.** `schemas.py` and `events.ts` are unchanged;
  `applyEvent` is unchanged from M3; `private_reasoning` stays off the wire.
- **AC8 — mock.** The werewolf mock script includes `agent.belief_updated` events and the
  inspector renders from them offline; the investigation script is unchanged.
- **AC9 — tests.** Vitest + @vue/test-utils added; pure-logic, component, and store tests are
  green; sanitization is covered in both modes; the suite runs offline.
- **AC10 — hidden-role safety.** Per-seat reveals no roles before `game.ended` (roles already
  null until then); the client-side per-seat view is documented as approximate, with faithful
  server-side scoping deferred to M5.
- **AC11 — docs.** `frontend/CLAUDE.md` is corrected (real 2D viewer + belief viz; 3D as a
  seam); the overview §9 M4 row is updated; this spec is committed.

## 13. Test / iteration plan (TDD; each iteration independently testable)

Offline throughout (no network, no backend); recorded belief events as fixtures.

| Iteration | Delivers | Its own test (green before moving on) |
|---|---|---|
| 1 | Vitest harness + `utils/beliefs.ts` (`sanitizeForSeat`, `rankSuspicion`, `suspicionColor`) | pure-logic units: per-seat drops other beliefs + all private msgs; god-view passes through; sort desc + stable ties; color bands (AC5 core, AC3) |
| 2 | store view-model: `viewMode` / `focusedSeatId` state + getters (`inspectedBeliefs`, `visibleMessages`, `beliefsAvailable`) | getters project correctly per mode over a recorded belief sequence; raw `events` fold unchanged by toggling (AC5, AC6) |
| 3 | `BeliefInspector.vue` (ranked bars + facts/notes/strategy + empty state) | component test: renders bars sorted/colored from a fixture; empty state when none (AC2, AC3) |
| 4 | right-column Ledger ⇄ Beliefs tab + `AgentCard` focus/pulse + selection wiring | clicking a seat sets focus and flips to Beliefs; pulse on belief update; Ledger still reachable (AC2) |
| 5 | `ViewModeToggle.vue` + per-seat banner + end-to-end sanitization | toggling god↔seat shows/hides the banner and applies the §7 rule across inspector + feed (AC4, AC5, AC10) |
| 6 | mock enrichment + docs | werewolf script emits belief events, inspector renders offline; `frontend/CLAUDE.md` corrected; overview §9 M4 row updated (AC8, AC1, AC11) |

## 14. Migration map (lean now → full architecture later)

| Lean (M4) | Full architecture (later) | Swap cost |
|---|---|---|
| client-side per-seat sanitization (getters withhold god-view content) | M5 server-side per-watcher event scoping | the same projection, moved before send; the §5 getter logic informs the per-connection server filter |
| mock socket replays the enriched script | real WebSocket client (backfill + reconnect-with-last-seq) | swap `useGameSocket` internals only; the store and components are source-agnostic (they read the fold) |
| 2D `BeliefInspector` | 3D viewer (`@tresjs`) renders beliefs spatially | components read the same getters; the rendering layer is swapped, the projection is reused |
| beliefs as latest-per-agent | belief history / timeline scrubber | the store already keeps full `events[]`; derive the timeline from the recorded belief events |

## 15. Docs to update within M4

- **`frontend/CLAUDE.md`** — currently says "Status: boilerplate (`app/app.vue` only)" and
  describes a "3D viewer." Both are stale: the viewer is a real, multi-component **2D** app.
  Correct the status and layout to reality, add the belief-viz components, and record the 3D
  viewer as a **deferred seam** (a separate future milestone), not an imminent feature.
- **Overview `2026-06-22-werewolf-backend-design.md` §9** — mark the M4 row landed when complete.
- **This spec** — committed on `feat/werewolf-backend`.

## 16. Done = handoff

- All ACs met; every iteration test green; the frontend suite runs **offline**.
- A watcher can click any seat to inspect its evolving beliefs (ranked suspicion bars + facts /
  notes / strategy), and can flip the viewer god-view ↔ per-seat with the §7 sanitization applied.
- No backend or event-contract change; `applyEvent` unchanged from M3.
- The werewolf mock emits belief events so the viz renders without a backend.
- `frontend/CLAUDE.md` corrected; overview §9 M4 row updated.
- Commit on `feat/werewolf-backend`.
