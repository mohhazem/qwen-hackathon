# Werewolf Backend — Overview Design & Decomposition

**Date:** 2026-06-22
**Status:** approved design; spec/plan per milestone to follow
**Scope:** First playable game (Werewolf) for the Agent Society backend, with real Qwen
agents, streaming the existing 6-event contract to the finished Nuxt frontend.

This is the **overview** doc. It records the global design, the key decisions and their
rationale, and the milestone decomposition. Each milestone gets its own spec file and one
or more plan files, written when we start that milestone.

---

## 1. Goal

Watch a **real Qwen-powered werewolf game** play out in the existing frontend **as soon as
possible**, while keeping the backend structurally close to the eventual architecture
(`docs/backend-architecture.md`) so the later upgrade to Redis + Arq workers is a drop-in,
not a rewrite.

Two non-negotiable constraints from the project owner:

1. **Migration-friendly.** Build the lean version behind the *same interfaces* the full
   architecture names, and document how each lean piece maps to its eventual replacement.
2. **Every implementation iteration is independently testable.** No iteration may depend on
   a later one to be verifiable. This is what drives the decomposition below
   (`MockPlayer` before Qwen).

## 2. What already exists (and constrains us)

- **Backend:** hello-world only (`backend/app/main.py`, `requirements.txt`, `.env.example`).
  `.env.example` already stubs `QWEN_API_KEY`, `QWEN_MODEL=qwen-plus`,
  `QWEN_BASE_URL=https://dashscope-intl.aliyuncs.com/compatible-mode/v1`.
- **Frontend:** effectively finished, and it **defines the contract**:
  - `frontend/app/types/events.ts` — 6 event types (see §4).
  - `frontend/app/types/game.ts` — `GameSummary { game_id, game_type, status, created_at }`.
  - `frontend/app/mocks/scripts.ts` — reference werewolf timeline (8 agents; reveals use
    only `villager / werewolf / seer`). The mock is deleted once the backend lands.
- **`docs/backend-architecture.md`** — the heavyweight target (Redis AOF + Arq workers +
  multi-process + analytics + layered `GameDefinition` framework + two games). We treat it
  as the **destination**, not the day-one build.

## 3. Key decisions (with rationale)

| Decision | Choice | Why |
|---|---|---|
| Infrastructure now | **Single FastAPI process**; in-memory event store; game loop as an `asyncio` task; in-memory pub/sub to WS clients | Fastest path to a watchable game. Redis/Arq stay as documented seams. |
| Interfaces | Same seams the full doc names: `EventStore`, `GameRepo`, `Player`, `GameDefinition`, `GameContext` | Swap in-memory → Redis / asyncio-task → Arq with no game-logic change. |
| Event contract | **Match `events.ts` exactly** — 6 types, **no `manifest` field** | The doc proposes `manifest`, but the frontend doesn't have it; adding it would force a FE change. Keep the contract as-is for game 1. `manifest` is a documented future addition. |
| Vote/action parsing | **Structured output** (JSON / tool-call), engine validates + clamps | The 2023 repo's regex parsing is its biggest source of broken games (per the walkthrough). Modern models + structured output remove it. |
| Win conditions | **Standard parity** — village wins when all wolves dead; wolves win at parity (wolves ≥ non-wolves) | The 2023 repo's "both plain villagers dead → wolves win" is a documented quirk, not real Werewolf. We use standard rules. |
| Roles | **Data + per-role night-action hooks**, not hardwired offsets | The 2023 repo crashes on extra roles because night order is hardcoded. Roles-as-data lets Witch/Guard drop in later by registering a night action. |
| Role set (game 1) | **villager / werewolf / seer**, config-driven counts (default 8 = 2 wolf, 1 seer, 5 villager) | Matches exactly what the finished frontend renders. Witch/Guard are documented additions. |
| Agent reasoning | **One structured call per turn** (reflect-then-act folded into a single round-trip) | The 2023 paper's 10–13-call chain was scaffolding for a weak model (gpt-3.5) + tiny context. Strong Qwen + structured output replaces it; the *memory layer* carries the sophistication, not call-count. |
| Memory | **Working memory** (visibility-scoped transcript) **+ persistent belief state** (per-agent suspicion / facts / notes / strategy) | The belief state is the theory-of-mind core, the analytics signal, and the "agent society" showcase. Rolling-summary for long games is a documented seam. |
| Roster | Reuse the frontend's named personas (Aldric, Bram, …), **roles shuffled fresh each game** | Cohesive demo without scripting the outcome. |

## 4. The event contract (fixed) and how Werewolf maps onto it

Envelope: `{ seq, game_id, type, ts, payload }`. `seq` is a monotonic per-game counter.
A client connecting at any time gets a backfill from `seq 1`, then live events.

`backend/app/events/schemas.py` is a **Pydantic discriminated union mirroring**
`frontend/app/types/events.ts`. Per the root `CLAUDE.md`, the two change together in the
same commit.

| Contract event | Payload | Werewolf meaning |
|---|---|---|
| `game.created` | `{ game_type, agents: [{id, name, persona}] }` | roster of 8 — **roles hidden** |
| `game.phase_changed` | `{ phase, round }` | `night` / `day_discussion` / `day_vote` |
| `agent.message` | `{ agent_id, text, channel }` | `public`: day talk · `private`: night wolf-chat + seer results (spectator god-view) |
| `agent.vote` | `{ voter_id, target_id }` | day votes; wolves' night-kill votes |
| `agent.eliminated` | `{ agent_id, reason }` | `voted_out` (day) / `killed` (night) |
| `game.ended` | `{ winner, summary, reveals: [{agent_id, role}] }` | roles revealed **only here** |

Hidden-role safety: ground truth (roles, night kills) and decision telemetry live in
**private stores**, never on the public event stream. Roles are revealed only in
`game.ended`. Private-channel messages are emitted for the spectator god-view, flagged
`channel: "private"`.

## 5. Architecture & component layout (`backend/app/`)

Mirrors `docs/backend-architecture.md`, with lean implementations behind the real seams:

```
events/schemas.py      # Pydantic discriminated union — mirror of events.ts
events/emitter.py      # builds the envelope, assigns seq, persists to the EventStore
store/base.py          # EventStore / GameRepo / TruthStore / DecisionStore interfaces (seams)
store/memory_store.py  # in-memory impls now; redis_store.py is the future drop-in
engine/base.py         # GameDefinition ABC + Manifest/Outcome models
engine/context.py      # GameContext: emit() / ask(player) / truth / record_decision / set_phase
engine/runner.py       # runs GameDefinition.play(ctx) as an asyncio task; pub/sub fan-out to WS
engine/registry.py     # game_type -> GameDefinition (whitelist)
players/base.py        # Player protocol + AgentDecision / telemetry models
players/mock.py        # MockPlayer (deterministic, scripted) — the test workhorse
players/qwen_player.py # LLMPlayer over the OpenAI SDK -> DashScope
games/werewolf/        # werewolf rules, role definitions, agent prompts, memory/belief layer
api/routes/games.py    # POST /api/games, GET /api/games, GET /api/games/{id}
api/ws/games.py        # /ws/games/{id}: backfill (XRANGE-equivalent) then live tail
config.py              # pydantic-settings: QWEN_*, CORS, model name
main.py                # app factory + lifespan; existing CORS kept
```

The game loop runs as an `asyncio` task inside the API process; an in-memory pub/sub fans
events to WS subscribers. Backfill + live-tail behavior matches what the full doc describes
for Redis Streams, implemented in memory.

## 6. The werewolf engine

Deterministic moderator — **agents propose, the engine disposes.** The engine owns all
state, counting, transitions, and outcome. Agents return a structured `AgentDecision`; the
engine validates the target is a living legal player and clamps anything illegal/missing to
a safe default (abstain / pass / random legal target).

Per-round flow until a win condition trips:

1. **Night** (`phase_changed: night`): wolves exchange a short private message each, then
   each casts a private night-kill `agent.vote`; engine tallies → unique target dies (tie →
   no kill). Seer privately checks one player → engine emits a `private` `agent.message`
   with the result and records it into the Seer's memory. Victim → `agent.eliminated:
   killed`.
2. **Win check.**
3. **Day discussion** (`phase_changed: day_discussion`): each living agent speaks once in
   order → public `agent.message`.
4. **Day vote** (`phase_changed: day_vote`): each living agent votes → public `agent.vote`;
   unique max → `agent.eliminated: voted_out`; tie → no elimination (documented).
5. **Win check.** When tripped → `game.ended` with winner, summary, reveals.

Night is modeled as an **ordered list of role actions** (a hook per role), so Witch/Guard
later means registering a night action — never editing hardcoded offsets.

## 7. The Qwen agent + memory layer (the centerpiece)

**One structured call per turn**, folding reflect-then-act into a single round-trip:

- Prompt = system (role, rules, support/attack strategy guidance) + the agent's
  **visible transcript** + the agent's **current belief state** + the moderator's task.
- Model returns JSON: `{ updated_beliefs, private_reasoning, action: {type, target}, message }`.
- Engine then: persists `updated_beliefs` to the agent's memory; logs `private_reasoning` +
  beliefs to the `DecisionStore` (telemetry / god-view); validates + clamps `action`; emits
  `message` (public by day, private at night).
- Temperature: low for votes/choices (determinism), higher for talk. Structured output via
  JSON mode (the prompt must contain the word "json", per the DashScope caveat) or
  tool-calling.

**Memory layer** — where the intelligence lives, not call-count:

- **Working memory:** the visibility-scoped slice of the event log the agent is entitled to
  (public + its own private channel), rebuilt each turn. Fits in context for a short game;
  rolling-summary for long games is a documented seam.
- **Belief state (persistent across the agent's turns):** a compact private notebook —
  per-player `suspicion` (0–1 wolf-likelihood), `known_facts` (seer results, claimed roles),
  free-text `notes`, and current `strategy`. Fed into every prompt and updated by every
  call. This is the theory-of-mind core, the analytics gold (suspicion vectors → influence
  & manipulation metrics), and the demo showcase.

**Robustness:** per-call timeout + bounded retries + safe fallback so one flaky call can't
crash a game; `asyncio.gather` for independent decisions (e.g. day votes).

**Research basis (modern, not the 2023 paper):** Werewolf Arena (Google), ReCon, MultiMind,
Strategy-Adaptation, and recent agent-memory surveys converge on: a single reasoning pass
built from rules+strategy / history+reflection / theory-of-mind / chain-of-thought, with a
structured memory layer doing the heavy lifting. See §11 for links. The full rationale lives
in the M3 spec and a `docs/` writeup.

## 8. Qwen integration

`AsyncOpenAI(base_url=QWEN_BASE_URL, api_key=QWEN_API_KEY)`, model `qwen-plus` (configurable
via `QWEN_MODEL`). OpenAI-compatible mode supports chat completions, tool-calling, and JSON
output. A DashScope API key must be present in `backend/.env` (already stubbed in
`.env.example`).

## 9. Milestone decomposition (each independently testable)

| Milestone | Spec covers | Independently testable by | Likely plans |
|---|---|---|---|
| **M1 — Foundations & watch path** | event schemas (mirror), emitter, store interfaces + in-memory impl, `GameContext`, runner, registry, REST + WS backfill/tail, `MockPlayer`, a trivial demo game proving the pipeline | unit tests on schemas/store/emitter; an integration test that runs the demo game and asserts the WS backfill + live event sequence; FE can drop its mocks against it | 1–2 |
| **M2 — Werewolf engine** | rules, phases, night/day flow, voting, kill resolution, parity win conditions, role census/config, role-action hooks — on `MockPlayer` | **fully deterministic** tests: scripted `MockPlayer` decisions → assert the exact `game.created → … → game.ended` event timeline, incl. both win paths and tie handling. **Zero LLM calls.** | 1–2 |
| **M3 — Qwen agents & memory** | `QwenPlayer`, memory/belief layer, the single structured reasoning call, prompts, robustness, registry wiring + graceful fallback, **emit** `agent.belief_updated`, and the **minimal** frontend contract mirror (event added to `events.ts` + folded into the store, **no UI/toggle**) | unit tests against a **fake** OpenAI client (assert prompt assembly, belief-state update/persistence, action forcing + clamping, fallback on timeout/malformed); a manual **live run** for the real demo | several (LLM client, beliefs + prompts, player, event + integration, docs) |
| **M4 — Belief visualization & viewer toggle** ✓ landed | suspicion-vector viz, reasoning/notes panel, god-view ↔ per-seat **sanitized** toggle (client-side); renders the `agent.belief_updated` data M3 already streams | frontend component/store tests over recorded belief events; the per-seat view withholds other agents' beliefs | 1–2 |
| **M5 — Live watch** | the frontend's first real REST + WebSocket client: backfill, live tail, auto-reconnect + **resume-at-`seq`**, and dual **Live/Mock** mode (Live = real agents; Mock = offline scripted demo). Pure god-view watcher — no human seat | offline unit tests over an injectable fake WebSocket + fake `fetch` (backfill order, dedupe, reconnect-resume, 4404/exhaustion terminal); opt-in manual live check against the real backend | 2–3 |
| **M6 — Human-play** ✓ landed | a human takes a seat: input path into the engine, the game loop **blocking** on human input (timeout), **server-side per-watcher event scoping** so the human never receives hidden roles, and the seat-claim + input UI on M5's client | integration tests: a `HumanPlayer` over the existing async `Player.decide` seam; scoped streams assert no hidden-role leakage to a player connection | 2–3 |

**Note (2026-06-25):** the original "M3 — Qwen agents & memory" bundled the belief
visualization with the agent work; that was too large for one milestone, so it was split into
**M3** (agents/memory + belief event + minimal contract mirror), **M4** (belief viz + viewer
toggle), and **M5** (human-play). **M5** (this was originally human-play) is resplit again: **M5 — Live watch** (the frontend's first real WebSocket client) and **M6 — Human-play** (built on M5's client). See `2026-06-26-m5-live-watch-spec.md` §2.

**Update (2026-06-27):** M6 — Human-play landed. The contract gained two additive **scoped**
events (`agent.role_assigned`, `game.input_requested`); the WS gained per-seat scoping via
`?token=` (no token = god-view, unchanged); human input arrives over `POST /api/games/{id}/decision`;
a human seat is requested at create time and identified by a secret `player_token`.

Docs fold into each milestone's final step: the "quick version → full architecture" mapping
(§10), the agent/memory rationale, and a new `backend/CLAUDE.md`.

## 10. Migration map (lean now → full architecture later)

| Lean (now) | Full architecture (later) | Swap cost |
|---|---|---|
| `memory_store.py` (in-process dict + asyncio pub/sub) | `redis_store.py` (Redis Streams `game:{id}:events`, `INCR` seq, AOF) | implement the same `EventStore`/`GameRepo` interface |
| game loop as an `asyncio` task in the API process | Arq `run_game(game_id)` worker process | move `runner` invocation behind an enqueue; loop body unchanged |
| in-memory `TruthStore` / `DecisionStore` | Redis keys `game:{id}:truth` / `:decisions` | same interface |
| no `manifest` on `game.created` | additive `manifest` field (FE mirrors in same commit) | additive, backward-compatible |
| analytics not built | `analytics/` Tier A/B over the three stores | telemetry already recorded via `DecisionStore`; analytics reads it |

## 11. References (research basis for the agent design)

- Exploring LLMs for Communication Games (Werewolf), Xu et al. 2023 — arXiv 2309.04658 (the
  reference repo; what we are deliberately *modernizing away from*).
- Werewolf Arena: LLM Evaluation via Social Deduction (Google, 2024) — verify exact arXiv
  id before citing in a published doc.
- ReCon: Enhance Reasoning for LLMs in Werewolf — arXiv 2402.02330.
- MultiMind: Werewolf Agents with Theory of Mind — arXiv 2504.18039.
- Strategy Adaptation in LLM Werewolf Agents — arXiv 2507.12732.
- Memory for Autonomous LLM Agents (survey) — agent-memory paper list.
- Qwen / DashScope OpenAI-compatible mode — Alibaba Cloud Model Studio docs.
```
