/**
 * ⭐ TS mirror of the backend event contract.
 *
 * Backend counterpart: `backend/app/events/schemas.py`. These two files mirror
 * each other and MUST change together in the same commit (root CLAUDE.md rule).
 */

export type GameType = 'werewolf' | 'investigation'

export interface AgentInfo {
  id: string
  name: string
  persona: string
}

export type WerewolfPhase = 'night' | 'day_discussion' | 'day_vote'
export type InvestigationPhase = 'briefing' | 'interrogation' | 'deliberation' | 'accusation'
export type GamePhase = WerewolfPhase | InvestigationPhase

/** Every fact the frontend displays arrives wrapped in this envelope. */
interface EventEnvelope<T extends string, P> {
  /** Monotonically increasing per game; backfill + reconnect cursor. */
  seq: number
  game_id: string
  type: T
  ts: string
  payload: P
}

export type GameCreatedEvent = EventEnvelope<'game.created', {
  game_type: GameType
  agents: AgentInfo[]
}>

export type GamePhaseChangedEvent = EventEnvelope<'game.phase_changed', {
  phase: GamePhase
  round: number
}>

export type AgentMessageEvent = EventEnvelope<'agent.message', {
  agent_id: string
  text: string
  channel: 'public' | 'private'
}>

export type AgentVoteEvent = EventEnvelope<'agent.vote', {
  voter_id: string
  target_id: string
}>

export type AgentEliminatedEvent = EventEnvelope<'agent.eliminated', {
  agent_id: string
  reason: 'voted_out' | 'killed'
}>

/** Roles stay hidden until the end — the stream is public information. */
export type GameEndedEvent = EventEnvelope<'game.ended', {
  winner: string
  summary: string
  reveals: { agent_id: string, role: string }[]
}>

/** Fatal stop: the game aborted (e.g. Qwen quota exhausted / circuit open). Public. */
export type GameErrorEvent = EventEnvelope<'game.error', {
  reason: string
  code: string | null
  phase: string
  round: number
}>

export interface AgentBeliefs {
  /** agent_id -> wolf-likelihood estimate, 0–1. */
  suspicion: Record<string, number>
  known_facts: string[]
  notes: string
  strategy: string
}

/** God-view: an agent's evolving private beliefs. Spectator-only in M3 (no UI yet). */
export type AgentBeliefUpdatedEvent = EventEnvelope<'agent.belief_updated', {
  agent_id: string
  round: number
  beliefs: AgentBeliefs
}>

/** Private to the human seat: their hidden role (and fellow wolves, if a wolf). */
export interface RoleAssignedPayload {
  seat: string
  role: string
  allies: string[]
}
export type AgentRoleAssignedEvent = EventEnvelope<'agent.role_assigned', RoleAssignedPayload>

/** Private to the human seat: it's your turn — here are your legal options + deadline. */
export interface InputRequestedPayload {
  seat: string
  round: number
  action: 'speak' | 'wolf_chat' | 'night_kill_vote' | 'seer_check' | 'day_vote'
  targets: string[]
  allow_abstain: boolean
  deadline_ts: string
}
export type GameInputRequestedEvent = EventEnvelope<'game.input_requested', InputRequestedPayload>

export type GameEvent =
  | GameCreatedEvent
  | GamePhaseChangedEvent
  | AgentMessageEvent
  | AgentVoteEvent
  | AgentEliminatedEvent
  | GameEndedEvent
  | GameErrorEvent
  | AgentBeliefUpdatedEvent
  | AgentRoleAssignedEvent
  | GameInputRequestedEvent
