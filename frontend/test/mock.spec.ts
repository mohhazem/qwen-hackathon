import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it } from 'vitest'
import { investigationScript, werewolfScript } from '~/mocks/scripts'
import { useGameStore } from '~/stores/game'

beforeEach(() => setActivePinia(createPinia()))

describe('mock belief enrichment', () => {
  it("the werewolf script emits belief events; investigation emits none", () => {
    const wolfBeliefs = werewolfScript.filter(s => s.type === 'agent.belief_updated')
    expect(wolfBeliefs.length).toBeGreaterThanOrEqual(3)
    expect(investigationScript.filter(s => s.type === 'agent.belief_updated')).toHaveLength(0)
  })

  it('each belief step carries the §9 payload shape', () => {
    for (const s of werewolfScript.filter(s => s.type === 'agent.belief_updated')) {
      const p = s.payload as { agent_id: string, round: number, beliefs: { suspicion: Record<string, number>, known_facts: string[], notes: string, strategy: string } }
      expect(typeof p.agent_id).toBe('string')
      expect(typeof p.round).toBe('number')
      expect(typeof p.beliefs.suspicion).toBe('object')
      expect(Array.isArray(p.beliefs.known_facts)).toBe(true)
      expect(typeof p.beliefs.notes).toBe('string')
      expect(typeof p.beliefs.strategy).toBe('string')
    }
  })

  it("folding the script populates the store's beliefs (inspector data) offline", () => {
    const store = useGameStore()
    let seq = 0
    for (const step of werewolfScript) {
      store.applyEvent({ seq: ++seq, game_id: 'g', type: step.type, ts: '2026-06-25T00:00:00Z', payload: step.payload } as any)
    }
    const beliefSteps = werewolfScript.filter(s => s.type === 'agent.belief_updated')
    const someAgent = (beliefSteps[0]!.payload as { agent_id: string }).agent_id
    expect(store.beliefs[someAgent]).toBeTruthy()
    expect(store.beliefs[someAgent]!.suspicion).toBeTypeOf('object')
  })
})
