import { mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { nextTick } from 'vue'
import { beforeEach, describe, expect, it } from 'vitest'
import RightColumn from '~/components/game/RightColumn.vue'
import { seedStore } from './fixtures'

let pinia: ReturnType<typeof createPinia>
beforeEach(() => {
  pinia = createPinia()
  setActivePinia(pinia)
})

const opts = () => ({
  global: { plugins: [pinia], stubs: { EventLog: true, BeliefInspector: true } },
})

describe('RightColumn', () => {
  it('starts on the Ledger tab', () => {
    seedStore(pinia)
    const w = mount(RightColumn, opts())
    const ledgerTab = w.findAll('.rc__tab')[0]!
    expect(ledgerTab.classes()).toContain('rc__tab--on')
  })

  it('flips to Beliefs when a seat is focused, and Ledger stays reachable', async () => {
    const store = seedStore(pinia)
    const w = mount(RightColumn, opts())
    const [ledgerTab, beliefsTab] = w.findAll('.rc__tab')

    store.focusSeat('a')
    await nextTick()
    expect(beliefsTab!.classes()).toContain('rc__tab--on')

    await ledgerTab!.trigger('click')
    expect(ledgerTab!.classes()).toContain('rc__tab--on')
    expect(beliefsTab!.classes()).not.toContain('rc__tab--on')
  })
})
