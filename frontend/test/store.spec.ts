import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it } from 'vitest'
import { beliefsA, seedStore } from './fixtures'
import { useGameStore } from '~/stores/game'

beforeEach(() => setActivePinia(createPinia()))

describe('store view-model getters', () => {
  it('god-view: all messages, any agent inspectable', () => {
    const store = seedStore()
    expect(store.viewMode).toBe('god')
    expect(store.visibleMessages).toHaveLength(2)
    expect(store.beliefsAvailable('a')).toBe(true)
    expect(store.beliefsAvailable('b')).toBe(true)
    store.focusSeat('a')
    expect(store.inspectedBeliefs).toEqual(beliefsA)
  })

  it('inspectedBeliefs is null with no focus', () => {
    const store = seedStore()
    expect(store.inspectedBeliefs).toBeNull()
  })

  it("per-seat: only public messages, only the seat's beliefs", () => {
    const store = seedStore()
    store.focusSeat('a')
    store.setViewMode('seat')
    expect(store.visibleMessages.map(m => m.channel)).toEqual(['public'])
    expect(store.beliefsAvailable('a')).toBe(true)
    expect(store.beliefsAvailable('b')).toBe(false)
    expect(store.inspectedBeliefs).toEqual(beliefsA)
  })

  it('toggling mode never mutates the raw event fold', () => {
    const store = seedStore()
    const before = store.events.map(e => e.seq)
    store.setViewMode('seat')
    store.focusSeat('b')
    store.setViewMode('god')
    expect(store.events.map(e => e.seq)).toEqual(before)
    expect(store.events).toHaveLength(5)
    // raw beliefs fold stays god-view-complete regardless of mode
    expect(Object.keys(store.beliefs).sort()).toEqual(['a', 'b'])
  })
})

describe('connection status', () => {
  it('defaults to idle; connected getter tracks live', () => {
    const store = useGameStore()
    expect(store.connectionStatus).toBe('idle')
    expect(store.connected).toBe(false)
    store.setConnectionStatus('live')
    expect(store.connected).toBe(true)
    store.setConnectionStatus('reconnecting')
    expect(store.connected).toBe(false)
  })

  it('reset() returns the status to idle', () => {
    const store = useGameStore()
    store.setConnectionStatus('live')
    store.reset('g1')
    expect(store.connectionStatus).toBe('idle')
  })
})
