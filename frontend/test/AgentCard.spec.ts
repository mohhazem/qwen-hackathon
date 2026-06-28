import { mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { nextTick } from 'vue'
import { beforeEach, describe, expect, it } from 'vitest'
import AgentCard from '~/components/game/AgentCard.vue'
import { beliefsB, seedStore } from './fixtures'

let pinia: ReturnType<typeof createPinia>
beforeEach(() => {
  pinia = createPinia()
  setActivePinia(pinia)
})

describe('AgentCard', () => {
  it('clicking the card focuses that seat and highlights it', async () => {
    const store = seedStore(pinia)
    const agent = store.agents.find(a => a.id === 'c')!
    const w = mount(AgentCard, { props: { agent }, global: { plugins: [pinia] } })

    await w.find('.agent').trigger('click')
    expect(store.focusedSeatId).toBe('c')
    await nextTick()
    expect(w.find('.agent').classes()).toContain('agent--focused')
  })

  it("pulses when this agent's beliefs update", async () => {
    const store = seedStore(pinia)
    const agent = store.agents.find(a => a.id === 'c')!
    const w = mount(AgentCard, { props: { agent }, global: { plugins: [pinia] } })
    expect(w.find('.agent').classes()).not.toContain('agent--pulse')

    store.applyEvent({
      seq: 99, game_id: 'g1', type: 'agent.belief_updated', ts: '2026-06-25T00:00:00Z',
      payload: { agent_id: 'c', round: 2, beliefs: beliefsB },
    })
    await nextTick()
    expect(w.find('.agent').classes()).toContain('agent--pulse')
  })
})
