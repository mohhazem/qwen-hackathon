import type { ChatMessage } from '~/stores/game'
import type { AgentBeliefs } from '~/types/events'

export type ViewMode = 'god' | 'seat'

/** The god-view slice the projection reads from. */
export interface BeliefView {
  beliefs: Record<string, AgentBeliefs>
  messages: ChatMessage[]
}

/** One suspicion entry, ready to render as a bar. */
export interface RankedSuspicion {
  agentId: string
  value: number
}

/**
 * Read-time projection of god-view state for a viewer.
 * - god:  pass everything through unchanged.
 * - seat: expose ONLY `seatId`'s beliefs and ONLY public-channel messages.
 *
 * The client can't route private messages per-recipient (`agent.message`
 * carries no recipient), so per-seat withholds ALL private content — the
 * safe, honest approximation. Faithful per-recipient scoping is M5's
 * server-side job (spec §7).
 */
export function sanitizeForSeat(
  view: BeliefView,
  mode: ViewMode,
  seatId: string | null,
): BeliefView {
  if (mode === 'god')
    return { beliefs: view.beliefs, messages: view.messages }

  const beliefs: Record<string, AgentBeliefs> = {}
  if (seatId && view.beliefs[seatId])
    beliefs[seatId] = view.beliefs[seatId]
  return { beliefs, messages: view.messages.filter(m => m.channel === 'public') }
}

/** Suspicion map -> entries sorted descending by value; stable on ties. */
export function rankSuspicion(suspicion: Record<string, number>): RankedSuspicion[] {
  return Object.entries(suspicion)
    .map(([agentId, value]) => ({ agentId, value }))
    .sort((a, b) => b.value - a.value)
}

// calm (low suspicion) -> crimson (high), as [h, s, l].
const CALM: [number, number, number] = [210, 45, 55]
const CRIMSON: [number, number, number] = [351, 62, 39]

/** Map a 0–1 suspicion value to a calm->crimson HSL fill. Clamps out of range. */
export function suspicionColor(value: number): string {
  const t = Math.min(1, Math.max(0, value))
  const h = Math.round(CALM[0] + (CRIMSON[0] - CALM[0]) * t)
  const s = Math.round(CALM[1] + (CRIMSON[1] - CALM[1]) * t)
  const l = Math.round(CALM[2] + (CRIMSON[2] - CALM[2]) * t)
  return `hsl(${h}, ${s}%, ${l}%)`
}
