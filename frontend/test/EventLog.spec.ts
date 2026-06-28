import { mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it } from 'vitest'
import EventLog from '~/components/game/EventLog.vue'
import { seedStore } from './fixtures'

let pinia: ReturnType<typeof createPinia>
beforeEach(() => {
  pinia = createPinia()
  setActivePinia(pinia)
})

describe('EventLog (Ledger) sanitization', () => {
  it('god-view shows private message text in the ledger', () => {
    seedStore(pinia)
    const w = mount(EventLog, { global: { plugins: [pinia] } })
    expect(w.text()).toContain('kill aldric tonight') // private message (seeded by fixtures)
  })

  it('per-seat withholds private message text from the ledger', () => {
    const store = seedStore(pinia)
    store.focusSeat('a')
    store.setViewMode('seat')
    const w = mount(EventLog, { global: { plugins: [pinia] } })
    expect(w.text()).not.toContain('kill aldric tonight') // private withheld
    expect(w.text()).toContain('Good evening') // public message brief still present
  })
})
