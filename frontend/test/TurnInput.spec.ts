// frontend/test/TurnInput.spec.ts
import { mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it } from 'vitest'
import type { GameEvent } from '~/types/events'
import TurnInput from '~/components/game/TurnInput.vue'
import { useGameStore } from '~/stores/game'

let pinia: ReturnType<typeof createPinia>
beforeEach(() => { pinia = createPinia(); setActivePinia(pinia) })

let seq = 0
const ev = <T extends GameEvent['type']>(type: T, payload: Extract<GameEvent, { type: T }>['payload']): GameEvent =>
  ({ seq: ++seq, game_id: 'g', type, ts: '', payload } as GameEvent)

function seatStore(action: 'day_vote' | 'speak', targets: string[], allow_abstain: boolean) {
  seq = 0
  const store = useGameStore(pinia)
  store.applyEvent(ev('game.created', {
    game_type: 'werewolf',
    agents: [{ id: 'aldric', name: 'Aldric', persona: 'p' }, { id: 'bram', name: 'Bram', persona: 'p' }],
  }))
  store.applyEvent(ev('agent.role_assigned', { seat: 'aldric', role: 'seer', allies: [] }))
  store.applyEvent(ev('game.input_requested', {
    seat: 'aldric', round: 1, action, targets, allow_abstain, deadline_ts: '2099-01-01T00:00:00Z',
  }))
  return store
}

describe('TurnInput', () => {
  it('renders a target choice per legal target and emits the chosen vote', async () => {
    seatStore('day_vote', ['bram'], true)
    const w = mount(TurnInput, { global: { plugins: [pinia] } })
    await w.get('[data-target="bram"]').trigger('click')
    await w.get('[data-test="turn-submit"]').trigger('click')
    expect(w.emitted('submit')![0][0]).toEqual({ action: { type: 'day_vote', target: 'bram' } })
  })

  it('emits an abstain (null target) when allowed', async () => {
    seatStore('day_vote', ['bram'], true)
    const w = mount(TurnInput, { global: { plugins: [pinia] } })
    await w.get('[data-test="turn-abstain"]').trigger('click')
    await w.get('[data-test="turn-submit"]').trigger('click')
    expect(w.emitted('submit')![0][0]).toEqual({ action: { type: 'day_vote', target: null } })
  })

  it('emits a message for a speak turn', async () => {
    seatStore('speak', [], false)
    const w = mount(TurnInput, { global: { plugins: [pinia] } })
    await w.get('[data-test="turn-message"]').setValue('I suspect Bram.')
    await w.get('[data-test="turn-submit"]').trigger('click')
    expect(w.emitted('submit')![0][0]).toEqual({ message: 'I suspect Bram.' })
  })

  it('renders nothing when it is not the human turn', () => {
    seq = 0
    const store = useGameStore(pinia)
    store.applyEvent(ev('game.created', { game_type: 'werewolf', agents: [] }))
    const w = mount(TurnInput, { global: { plugins: [pinia] } })
    expect(w.find('[data-test="turn-submit"]').exists()).toBe(false)
  })
})
