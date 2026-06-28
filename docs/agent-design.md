# Agent design — Qwen Werewolf agents (M3)

See `docs/superpowers/specs/2026-06-25-m3-qwen-agents-spec.md` for the full spec.

## One structured call per decision
Each `ctx.ask` (which dispatches to `player.decide`) is a single JSON-mode round-trip whose fields are ordered reasoning-first
(`private_reasoning`, `updated_beliefs`, then `action`, `message`), so the model's own
generated reasoning conditions the action — reflect-then-act in one call. The per-turn load
is small (a short game's visibility-scoped transcript + a compact belief state + one scoped
action with explicit legal targets), so a strong model handles it in one pass. Escape hatch:
if quality demands it, split reflection into its own call — the belief layer is the seam.

## The belief layer
A persistent per-agent `BeliefState` (suspicion 0–1, free-text known_facts, notes, strategy)
lives inside each `QwenPlayer`, is fed into every prompt, and is updated by each call. It is
the theory-of-mind core and the analytics signal; it reaches watchers as the god-view
`agent.belief_updated` event and the `DecisionStore` (telemetry), never as typed roles. In
M3 this belief data is on the event stream and folded into the store as god-view state but
has no dedicated UI (only a raw entry in the event ledger); the belief visualization is a
later milestone.

## Robustness
`QwenClient` adds a per-call timeout + bounded retries; `QwenPlayer` parses defensively and
falls back to a safe decision (engine clamps the target) on any failure, so one bad
round-trip never crashes a live game.
