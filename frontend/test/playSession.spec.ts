import { describe, expect, it } from 'vitest'
import { clearPlayToken, readPlayToken, storePlayToken } from '~/utils/playSession'

function fakeStorage(): Storage {
  const m = new Map<string, string>()
  return {
    getItem: k => m.get(k) ?? null,
    setItem: (k, v) => void m.set(k, v),
    removeItem: k => void m.delete(k),
    clear: () => m.clear(),
    key: () => null,
    get length() { return m.size },
  } as Storage
}

describe('playSession', () => {
  it('stores and reads a token per game id', () => {
    const s = fakeStorage()
    storePlayToken('g1', 'secret', s)
    expect(readPlayToken('g1', s)).toBe('secret')
    expect(readPlayToken('g2', s)).toBeNull()
  })
  it('clears a token', () => {
    const s = fakeStorage()
    storePlayToken('g1', 'secret', s)
    clearPlayToken('g1', s)
    expect(readPlayToken('g1', s)).toBeNull()
  })
})
