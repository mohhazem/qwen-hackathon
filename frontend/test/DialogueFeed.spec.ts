import { mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it } from 'vitest'
import DialogueFeed from '~/components/game/DialogueFeed.vue'
import { seedStore } from './fixtures'

let pinia: ReturnType<typeof createPinia>
beforeEach(() => {
  pinia = createPinia()
  setActivePinia(pinia)
})

describe('DialogueFeed sanitization', () => {
  it('god-view shows public AND private messages', () => {
    seedStore(pinia) // includes 1 public + 1 private message
    const w = mount(DialogueFeed, { global: { plugins: [pinia] } })
    expect(w.text()).toContain('Good evening, all.') // public
    expect(w.text()).toContain('kill aldric tonight') // private
  })

  it('per-seat withholds private-channel messages from the feed', () => {
    const store = seedStore(pinia)
    store.focusSeat('a')
    store.setViewMode('seat')
    const w = mount(DialogueFeed, { global: { plugins: [pinia] } })
    expect(w.text()).toContain('Good evening, all.') // public stays
    expect(w.text()).not.toContain('kill aldric tonight') // private withheld
  })
})
