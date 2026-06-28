import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it } from 'vitest'
import type { GameEvent } from '~/types/events'
import { useGameStore } from '~/stores/game'

beforeEach(() => setActivePinia(createPinia()))

let seq = 0
const ev = <T extends GameEvent['type']>(type: T, payload: Extract<GameEvent, { type: T }>['payload']): GameEvent =>
  ({ seq: ++seq, game_id: 'g', type, ts: '', payload } as GameEvent)

function seatStore() {
  seq = 0
  const store = useGameStore()
  store.applyEvent(ev('game.created', {
    game_type: 'werewolf',
    agents: [{ id: 'aldric', name: 'Aldric', persona: 'p' }, { id: 'bram', name: 'Bram', persona: 'p' }],
  }))
  store.applyEvent(ev('agent.role_assigned', { seat: 'aldric', role: 'seer', allies: [] }))
  return store
}

describe('store: human play folds', () => {
  it('folds role_assigned into myRole + mySeatId', () => {
    const store = seatStore()
    expect(store.myRole).toEqual({ seat: 'aldric', role: 'seer', allies: [] })
    expect(store.mySeatId).toBe('aldric')
  })

  it('folds input_requested into pendingTurn and isMyTurn', () => {
    const store = seatStore()
    expect(store.isMyTurn).toBe(false)
    store.applyEvent(ev('game.input_requested', {
      seat: 'aldric', round: 1, action: 'day_vote', targets: ['bram'],
      allow_abstain: true, deadline_ts: '2026-06-27T18:00:00Z',
    }))
    expect(store.isMyTurn).toBe(true)
    expect(store.pendingTurn?.action).toBe('day_vote')
  })

  it("clears pendingTurn when my seat's response arrives", () => {
    const store = seatStore()
    store.applyEvent(ev('game.input_requested', {
      seat: 'aldric', round: 1, action: 'day_vote', targets: ['bram'],
      allow_abstain: true, deadline_ts: 't',
    }))
    store.applyEvent(ev('agent.vote', { voter_id: 'aldric', target_id: 'bram' }))
    expect(store.isMyTurn).toBe(false)
  })

  it('clears pendingTurn on a phase change', () => {
    const store = seatStore()
    store.applyEvent(ev('game.input_requested', {
      seat: 'aldric', round: 1, action: 'speak', targets: [], allow_abstain: false, deadline_ts: 't',
    }))
    store.applyEvent(ev('game.phase_changed', { phase: 'day_vote', round: 1 }))
    expect(store.isMyTurn).toBe(false)
  })

  it('reset() clears myRole and pendingTurn', () => {
    const store = seatStore()
    store.applyEvent(ev('game.input_requested', {
      seat: 'aldric', round: 1, action: 'speak', targets: [], allow_abstain: false, deadline_ts: 't',
    }))
    store.reset('g2')
    expect(store.myRole).toBeNull()
    expect(store.pendingTurn).toBeNull()
  })
})
