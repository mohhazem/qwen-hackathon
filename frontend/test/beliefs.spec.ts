import { describe, expect, it } from 'vitest'
import type { AgentBeliefs } from '~/types/events'
import { rankSuspicion, sanitizeForSeat, suspicionColor } from '~/utils/beliefs'

const beliefsA: AgentBeliefs = {
  suspicion: { b: 0.2, c: 0.7, d: 0.5 },
  known_facts: ['c laughed twice'],
  notes: 'c is deflecting',
  strategy: 'press c',
}
const beliefsB: AgentBeliefs = {
  suspicion: { a: 0.3 }, known_facts: [], notes: '', strategy: '',
}

const view = () => ({
  beliefs: { a: beliefsA, b: beliefsB },
  messages: [
    { seq: 1, agent_id: 'a', text: 'hello all', channel: 'public' as const },
    { seq: 2, agent_id: 'b', text: 'wolf chat', channel: 'private' as const },
  ],
})

describe('sanitizeForSeat', () => {
  it('god-view passes everything through', () => {
    const out = sanitizeForSeat(view(), 'god', 'a')
    expect(Object.keys(out.beliefs)).toEqual(['a', 'b'])
    expect(out.messages).toHaveLength(2)
  })

  it("per-seat keeps only the seat's beliefs and only public messages", () => {
    const out = sanitizeForSeat(view(), 'seat', 'a')
    expect(Object.keys(out.beliefs)).toEqual(['a'])
    expect(out.messages.map(m => m.channel)).toEqual(['public'])
  })

  it('per-seat with an unknown / null seat exposes no beliefs but still drops private messages', () => {
    expect(sanitizeForSeat(view(), 'seat', null).beliefs).toEqual({})
    expect(sanitizeForSeat(view(), 'seat', 'zzz').beliefs).toEqual({})
    expect(sanitizeForSeat(view(), 'seat', null).messages).toHaveLength(1)
  })
})

describe('rankSuspicion', () => {
  it('sorts descending by value', () => {
    expect(rankSuspicion(beliefsA.suspicion)).toEqual([
      { agentId: 'c', value: 0.7 },
      { agentId: 'd', value: 0.5 },
      { agentId: 'b', value: 0.2 },
    ])
  })

  it('is stable on ties (preserves insertion order)', () => {
    const ranked = rankSuspicion({ x: 0.5, y: 0.5, z: 0.5 })
    expect(ranked.map(r => r.agentId)).toEqual(['x', 'y', 'z'])
  })
})

describe('suspicionColor', () => {
  it('returns the calm end at 0 and the crimson end at 1', () => {
    expect(suspicionColor(0)).toBe('hsl(210, 45%, 55%)')
    expect(suspicionColor(1)).toBe('hsl(351, 62%, 39%)')
  })

  it('clamps out-of-range values to the band boundaries', () => {
    expect(suspicionColor(-1)).toBe(suspicionColor(0))
    expect(suspicionColor(2)).toBe(suspicionColor(1))
  })

  it('moves hue toward crimson as suspicion rises', () => {
    const hue = (s: string) => Number(s.slice(4, s.indexOf(',')))
    expect(hue(suspicionColor(0))).toBeLessThan(hue(suspicionColor(0.5)))
    expect(hue(suspicionColor(0.5))).toBeLessThan(hue(suspicionColor(1)))
  })
})
