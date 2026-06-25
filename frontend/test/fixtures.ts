import type { Pinia } from 'pinia'
import type { AgentBeliefs, GameEvent } from '~/types/events'
import { useGameStore } from '~/stores/game'

export const beliefsA: AgentBeliefs = {
  suspicion: { b: 0.2, c: 0.7, d: 0.5 },
  known_facts: ['c laughed twice', 'd stayed quiet'],
  notes: 'c is deflecting with charm',
  strategy: 'press c, watch d',
}
export const beliefsB: AgentBeliefs = {
  suspicion: { a: 0.3, c: 0.4 }, known_facts: [], notes: '', strategy: '',
}

let seq = 0
const ev = <T extends GameEvent['type']>(type: T, payload: Extract<GameEvent, { type: T }>['payload']): GameEvent =>
  ({ seq: ++seq, game_id: 'g1', type, ts: '2026-06-25T00:00:00Z', payload } as GameEvent)

/**
 * Seed a store with a created game (agents a–d), one public + one private
 * message, and a belief snapshot for a and b. Returns the live store.
 */
export function seedStore(pinia?: Pinia) {
  seq = 0
  const store = useGameStore(pinia)
  store.applyEvent(ev('game.created', {
    game_type: 'werewolf',
    agents: [
      { id: 'a', name: 'Aldric', persona: 'logician' },
      { id: 'b', name: 'Bram', persona: 'storyteller' },
      { id: 'c', name: 'Casimir', persona: 'counter' },
      { id: 'd', name: 'Delphine', persona: 'dreamer' },
    ],
  }))
  store.applyEvent(ev('agent.message', { agent_id: 'a', text: 'Good evening, all.', channel: 'public' }))
  store.applyEvent(ev('agent.message', { agent_id: 'b', text: 'kill aldric tonight', channel: 'private' }))
  store.applyEvent(ev('agent.belief_updated', { agent_id: 'a', round: 1, beliefs: beliefsA }))
  store.applyEvent(ev('agent.belief_updated', { agent_id: 'b', round: 1, beliefs: beliefsB }))
  return store
}
