import { mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { nextTick } from 'vue'
import { beforeEach, describe, expect, it } from 'vitest'
import ViewModeToggle from '~/components/game/ViewModeToggle.vue'
import { seedStore } from './fixtures'

let pinia: ReturnType<typeof createPinia>
beforeEach(() => {
  pinia = createPinia()
  setActivePinia(pinia)
})

describe('ViewModeToggle', () => {
  it('defaults to god-view with no banner', () => {
    seedStore(pinia)
    const w = mount(ViewModeToggle, { global: { plugins: [pinia] } })
    expect(w.findAll('.vmt__opt')[0]!.classes()).toContain('vmt__opt--on')
    expect(w.find('.vmt__as').exists()).toBe(false)
  })

  it('per-seat with a focused seat shows the "Viewing as" banner', async () => {
    const store = seedStore(pinia)
    store.focusSeat('a')
    const w = mount(ViewModeToggle, { global: { plugins: [pinia] } })

    await w.findAll('.vmt__opt')[1]!.trigger('click') // Per-seat
    expect(store.viewMode).toBe('seat')
    await nextTick()
    expect(w.find('.vmt__as').text()).toContain('Aldric')
  })

  it("per-seat with no focus prompts to pick a seat; switching back clears the banner", async () => {
    const store = seedStore(pinia)
    const w = mount(ViewModeToggle, { global: { plugins: [pinia] } })

    await w.findAll('.vmt__opt')[1]!.trigger('click') // Per-seat, no focus
    expect(w.find('.vmt__as--pick').exists()).toBe(true)

    await w.findAll('.vmt__opt')[0]!.trigger('click') // back to God-view
    expect(store.viewMode).toBe('god')
    expect(w.find('.vmt__as').exists()).toBe(false)
  })
})
