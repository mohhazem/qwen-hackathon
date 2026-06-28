# M2 — Werewolf Engine (Spec)

**Date:** 2026-06-23
**Parent:** [werewolf-backend overview design](./2026-06-22-werewolf-backend-design.md)
**Builds on:** [M1 — Foundations & Watch Path](./2026-06-22-m1-foundations-spec.md) (complete)
**Milestone:** M2 of 3
**Status:** spec — to be turned into plan(s) next

## 1. Purpose

Replace the M1 `DemoGame` placeholder with the **real Werewolf engine**: a deterministic
moderator that runs the night/day loop, resolves votes and kills, and ends on standard
parity win conditions — emitting the existing 6-event contract so the finished frontend
renders a real game. The engine runs on a deterministic, action-aware **mock player**;
there are **zero LLM calls** in M2. The Qwen agent and memory layer are M3.

When M2 is done, `POST /api/games {game_type:"werewolf"}` produces a complete, legal
werewolf timeline (`game.created … game.ended`) watchable live and replayable, with roles
hidden until the final reveal.

## 2. In scope (`backend/app/games/werewolf/`)

- `roster.py` — the backend's own copy of the 8 fixed personas (`aldric, bram, casimir,
  delphine, edda, felix, greta, hollis`), mirroring the names/personas the frontend renders
  (`frontend/app/mocks/scripts.ts`). Roles are **not** fixed here — they are assigned per game.
- `roles.py` — `Role` data (name, faction) + a small registry for `villager / werewolf /
  seer`, and **per-role night-action hooks** (an ordered list of actions a role performs at
  night), so adding Witch/Guard later means registering a hook, never editing offsets.
- `config.py` — `WerewolfConfig`: `roster`, `counts` (default `{werewolf:2, seer:1,
  villager:5}` = 8), `seed`, explicit `roles` override, `max_rounds` (default 20). Census
  validation: counts must sum to the roster size.
- `state.py` — internal mutable game state (per-agent role, alive/dead, current
  phase/round, tallies). **Never serialized to the event stream**; roles live in the
  `TruthStore`.
- `observation.py` — `Observation` + `ActionSpace` Pydantic models — the contract every
  `ctx.ask(...)` passes to a player. Defined now so M3's `QwenPlayer` is a drop-in (see §5).
- `engine.py` — `WerewolfGame(GameDefinition)`: `game_type = "werewolf"`, `play(ctx)` runs
  the moderator loop (see §6) and returns an `Outcome`. Accepts optional injected `players`
  (tests pin behavior) and otherwise builds default `ScriptedPlayer`s (see §7).
- `players/mock.py` — add an **action-aware** `ScriptedPlayer` (see §7) alongside the
  existing flat-list `MockPlayer` (kept for the M1 demo pipeline test).
- `engine/registry.py` — re-point `register("werewolf", ...)` from `DemoGame` to
  `WerewolfGame`. `DemoGame` remains in the tree, constructed directly by the existing M1
  pipeline test; it is no longer the `"werewolf"` binding.

**`GameContext` is unchanged.** The engine drives the whole game through the existing
surface — `emit`, `set_phase`, `ask`, `truth`, `record_decision`. That the seam did not have
to move is the migration-friendliness check for this milestone.

## 3. Out of scope (later milestones / documented seams)

- Any Qwen / LLM call, the memory / belief layer, the single structured reasoning call,
  prompts, robustness/retries — **all M3**.
- Request-driven game config (counts/seed in the `POST /api/games` body): config is supplied
  via the `WerewolfGame` constructor in M2; the request-body path is a documented seam.
- The investigation game, analytics, the `manifest` field on `game.created`,
  rolling-summary memory, Redis/Arq — all documented seams, not built here.

## 4. The event contract (unchanged) and how M2 maps onto it

No schema change — M2 emits the same 6 events M1 defined (`backend/app/events/schemas.py`
↔ `frontend/app/types/events.ts`). Werewolf mapping:

| Event | M2 usage |
|---|---|
| `game.created` | `{ game_type:"werewolf", agents:[8 personas] }` — **roles hidden** |
| `game.phase_changed` | `{ phase, round }` with `phase ∈ {night, day_discussion, day_vote}` |
| `agent.message` | `public`: day speech · `private`: night wolf-chat + the seer's check result (spectator god-view) |
| `agent.vote` | `public`: day votes · `private`: wolves' night-kill votes |
| `agent.eliminated` | `{ agent_id, reason }` — `killed` (night) / `voted_out` (day) |
| `game.ended` | `{ winner, summary, reveals:[{agent_id, role}] }` — **roles revealed only here** |

Hidden-role safety: roles and night kills live in the `TruthStore`; private reasoning /
telemetry in the `DecisionStore`. Neither appears on the public stream. `private`-channel
messages are emitted (flagged `channel:"private"`) for the spectator god-view.

## 5. The observation / action_space contract (the M3 seam)

Every decision goes through `ctx.ask(player, observation, action_space)`. M2's
`ScriptedPlayer` may ignore the arguments; M3's `QwenPlayer` consumes them. The engine
**always** populates them correctly so M3 is a pure drop-in.

```python
# observation.py  (abridged intent — not final code)
class RosterEntry(BaseModel):
    id: str
    name: str
    alive: bool                       # role is NOT included — hidden information

class Observation(BaseModel):
    self_id: str
    self_role: str                    # the asked agent knows its own role
    phase: str                        # night | day_discussion | day_vote
    round: int
    roster: list[RosterEntry]
    allies: list[str]                 # fellow-wolf ids if self is a wolf, else []
    transcript: list[dict]            # visibility-scoped event slice: public always +
                                      # the agent's own private channel (wolf-chat / seer results)

ActionType = Literal["speak", "wolf_chat", "night_kill_vote", "seer_check", "day_vote"]

class ActionSpace(BaseModel):
    action_type: ActionType
    targets: list[str]                # legal living target ids for this decision
    allow_abstain: bool
```

- **Legal `targets`:** `night_kill_vote` → living non-wolves; `seer_check` → living players
  other than self; `day_vote` → living players other than self; `speak` / `wolf_chat` →
  no targets.
- Players return `AgentDecision{ message, action:{type, target} }`. The **engine validates**
  `target ∈ targets` and **clamps** an illegal/missing target to a safe default (abstain
  where allowed, else a deterministic legal target). `message` is emitted `public` by day,
  `private` at night.

## 6. The engine loop (deterministic moderator)

Agents propose; the engine disposes. The engine owns all state, counting, transitions, and
the outcome. **Fixed agent order = roster order** (`aldric…hollis`, living only) for both
speaking and day voting → reproducible event sequences.

Per round, until a win condition trips or `max_rounds` is reached:

1. **Night** (`phase_changed: night`). Modeled as an **ordered list of role-action hooks**
   over agents **living at night start**:
   - **Wolves act first:** each living wolf emits one short `private` `agent.message`
     (`channel:"private"`, the wolf-chat), then each casts a `private` `agent.vote` for a
     kill target. Engine tallies → **unique** max target dies; **tie → no kill**.
   - **Seer acts:** the living seer privately checks one player; engine emits a `private`
     `agent.message` with the result into the seer's channel and records it to the seer's
     visible history. A seer who is the night's victim **still completes the check** (they
     were alive when night actions were gathered).
   - **Resolve:** the kill victim (if any) → `agent.eliminated: killed`.
2. **Win check** (see below).
3. **Day discussion** (`phase_changed: day_discussion`): each living agent, in roster order,
   speaks once → `public` `agent.message`.
4. **Day vote** (`phase_changed: day_vote`): each living agent, in roster order, votes →
   `public` `agent.vote`; **unique** max → `agent.eliminated: voted_out`; **tie → no
   elimination** (documented).
5. **Win check.** When tripped → `game.ended` with `winner`, `summary`, `reveals` (the full
   role map). Roles are revealed **only** here.

**Win conditions (standard parity):** `village` wins when **no wolves are alive**;
`werewolves` win at **parity** — wolves ≥ non-wolves. `winner ∈ {"village", "werewolves"}`.

**Safety cap:** if `max_rounds` is reached without a win (e.g. endless ties), the game ends
with `winner:"stalemate"` and a reveal. Defensive only; deterministic tests never trip it.

## 7. Action-aware mock player

`ScriptedPlayer(id, policy)` makes deterministic tests express **intent**, not call-order:

- `policy` is either a callable `(observation, action_space) -> AgentDecision`, or a mapping
  `action_type -> {target?, message?}`.
- A safe fallback (abstain where allowed, else first legal target / empty message) covers any
  action the policy doesn't specify.
- Because decisions key off `action_space.action_type`, a test can say "this wolf always
  kills the seer and votes `aldric` by day" without reasoning about the engine's internal
  ask sequence.

**Default players (registry / autostart path).** When no players are injected — the path
`POST /api/games` → registry → `WerewolfGame()` takes — the engine builds one `ScriptedPlayer`
per agent with a **seeded-random-legal** policy and templated placeholder messages, so a
REST-created game plays to a legal completion deterministically (fixed `seed`) or with fresh
variation (`seed=None`). Real dialogue and strategy are M3; M2's default policy only has to
produce a valid, watchable game.

The M1 `MockPlayer` (flat scripted list) is retained unchanged for the `DemoGame` pipeline test.

## 8. Acceptance criteria

- **AC1 — role census & assignment.** `WerewolfConfig` validates that `counts` sum to the
  roster size. A fixed `seed` yields a reproducible shuffle; an explicit `roles` map pins
  assignment exactly. Default config = 8 agents, 2 werewolf / 1 seer / 5 villager.
- **AC2 — hidden-role safety (structural).** Roles never appear as structured data before
  `game.ended`: `game.created.agents` carries no role field, and `game.ended.reveals` is the
  **only** structured role disclosure; ground-truth roles live in the `TruthStore`. Spectator
  god-view *content* is intended and exempt: wolf-chat and the seer's check result
  (`private`-channel `agent.message`), and wolves' night kill-votes (`agent.vote` emitted
  during the `night` phase). (Asserted by scanning the full log: no `game.created` agent
  carries a role; the only structured role data is in `game.ended.reveals`.)
- **AC3 — night resolution.** Wolves emit private chat + private kill-votes; unique max dies
  (`killed`); a tie produces **no** kill. The seer's check emits a `private` `agent.message`
  result; a seer who is the night's victim still completes the check.
- **AC4 — day resolution.** Each living agent speaks once (public) and votes once (public) in
  roster order; unique max is `voted_out`; a tie produces **no** elimination.
- **AC5 — win conditions.** Village wins iff no wolves remain; werewolves win at parity
  (wolves ≥ non-wolves), checked after both night and day resolution. `winner` is
  `"village"` or `"werewolves"`; `game.ended.reveals` lists every agent's true role.
- **AC6 — action validation/clamping.** An illegal or missing `action.target` is clamped to a
  safe legal default (abstain where allowed, else a deterministic legal target); the game
  never crashes and never acts on an illegal target.
- **AC7 — observation/action_space correctness.** Each `ctx.ask` receives an `Observation`
  whose `transcript` contains only events the agent may see (public + own private channel),
  whose `roster` omits roles, and an `ActionSpace` whose `targets` are exactly the legal
  living targets for that action.
- **AC8 — registry & autostart.** `POST /api/games {game_type:"werewolf"}` runs
  `WerewolfGame` (not `DemoGame`); the existing M1 watch path (backfill, live tail, replay,
  resume) carries the werewolf events unchanged.
- **AC9 — telemetry seam.** Per-decision telemetry is written via `ctx.record_decision(...)`
  to the `DecisionStore` and never appears on the public stream.
- **AC10 — zero LLM.** The full M2 suite runs with no network and no LLM client; all players
  are deterministic.
- **AC11 — termination.** Every game ends: a win trips, or `max_rounds` caps it with
  `winner:"stalemate"`.

## 9. Test plan (TDD; each iteration independently testable)

In-memory stores, ASGI/WS test client where needed, no network, no LLM.

| Iteration | Delivers | Its own test (green before moving on) |
|---|---|---|
| 1 | `roster` + `roles` + `config` + assignment | census validation; seed → reproducible shuffle; explicit `roles` override (AC1) |
| 2 | `observation` / `action_space` builder | visibility scoping of `transcript`; roster omits roles; legal `targets` per action (AC7) |
| 3 | `ScriptedPlayer` | policy callable & mapping forms; fallback for unspecified actions |
| 4 | night resolution | kill tally + unique/tie; seer check private result; seer-as-victim still checks (AC3); clamping (AC6) |
| 5 | day discussion + vote | speak-once + vote-once in order; unique/tie elimination (AC4) |
| 6 | win conditions | village win, werewolf parity win, parity threshold edge, `max_rounds` stalemate (AC5, AC11) |
| 7 | full-game integration | scripted players + explicit roles → assert the **exact** ordered timeline for **(a)** a village win and **(b)** a werewolves win; hidden-role safety over the whole log (AC2); identical replay on a second watcher; created via `POST /api/games` through the M1 watch path (AC8) |

## 10. Migration map (lean now → full architecture later)

| Lean (M2) | Full architecture (later) | Swap cost |
|---|---|---|
| `ScriptedPlayer` drives decisions | `QwenPlayer` (M3) over the same `Observation`/`ActionSpace` | implement the `Player` protocol; engine call sites unchanged |
| roles assigned via constructor `seed`/`roles` | request-body config on `POST /api/games` | additive request field; no contract/engine change |
| `villager / werewolf / seer` night hooks | Witch / Guard register additional night-action hooks | append to the ordered hook list; no offset edits |
| per-decision telemetry recorded, unused | analytics reads `DecisionStore` (suspicion/influence metrics) | telemetry already wired in M2 |

## 11. Done = handoff

- All ACs met; every iteration test + the full-game integration test green; **zero LLM calls**.
- `POST /api/games {game_type:"werewolf"}` runs a complete, legal werewolf game watchable
  from the existing frontend (live and replay), roles hidden until `game.ended`.
- `backend/CLAUDE.md` updated to point `games/werewolf/` at the real engine (the M1 line
  noting "demo registered as werewolf" is corrected).
- Commit on `feat/werewolf-backend`.
