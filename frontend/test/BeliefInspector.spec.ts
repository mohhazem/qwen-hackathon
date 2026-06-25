import { mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it } from 'vitest'
import BeliefInspector from '~/components/game/BeliefInspector.vue'
import { seedStore } from './fixtures'

let pinia: ReturnType<typeof createPinia>
beforeEach(() => {
  pinia = createPinia()
  setActivePinia(pinia)
})

describe('BeliefInspector', () => {
  it("renders ranked, colored bars + facts/notes/strategy for the focused seat", () => {
    const store = seedStore(pinia)
    store.focusSeat('a')
    const w = mount(BeliefInspector, { global: { plugins: [pinia] } })

    const bars = w.findAll('.bar')
    expect(bars).toHaveLength(3)
    // beliefsA.suspicion { b:0.2, c:0.7, d:0.5 } -> Casimir, Delphine, Bram
    expect(bars.map(b => b.find('.bar__name').text())).toEqual(['Casimir', 'Delphine', 'Bram'])
    expect(bars[0]!.find('.bar__val').text()).toBe('70%')
    expect(bars[0]!.find('.bar__fill').attributes('style')).toContain('background')
    expect(w.text()).toContain('c is deflecting with charm') // notes
    expect(w.text()).toContain('press c, watch d') // strategy
    expect(w.text()).toContain('c laughed twice') // known fact
  })

  it('shows the empty state when no beliefs are available', () => {
    const store = seedStore(pinia)
    store.focusSeat('c') // c has no belief snapshot
    const w = mount(BeliefInspector, { global: { plugins: [pinia] } })
    expect(w.find('.beliefs__empty').exists()).toBe(true)
    expect(w.findAll('.bar')).toHaveLength(0)
  })
})
