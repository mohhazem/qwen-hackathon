import { describe, expect, it } from 'vitest'
import { backoffDelay, isMockId, statusLabel, toWsUrl } from '~/utils/connection'

describe('isMockId', () => {
  it('flags client-fabricated mock ids by prefix', () => {
    expect(isMockId('ww-abc123')).toBe(true)
    expect(isMockId('inv-abc123')).toBe(true)
  })
  it('treats opaque backend uuids as live', () => {
    expect(isMockId('9507a3b4cd1e4f00a1b2c3d4e5f60718')).toBe(false)
    expect(isMockId('')).toBe(false)
  })
})

describe('toWsUrl', () => {
  it('swaps http→ws and appends the resume cursor', () => {
    expect(toWsUrl('http://127.0.0.1:8000', 'g1', 0))
      .toBe('ws://127.0.0.1:8000/ws/games/g1?after_seq=0')
  })
  it('swaps https→wss', () => {
    expect(toWsUrl('https://host', 'g1', 42))
      .toBe('wss://host/ws/games/g1?after_seq=42')
  })
})

describe('backoffDelay', () => {
  it('grows exponentially from 500ms and caps at 10s', () => {
    expect(backoffDelay(1)).toBe(500)
    expect(backoffDelay(2)).toBe(1000)
    expect(backoffDelay(3)).toBe(2000)
    expect(backoffDelay(10)).toBe(10_000) // capped
  })
})

describe('statusLabel', () => {
  it('maps every status to a human label', () => {
    expect(statusLabel('live')).toBe('live')
    expect(statusLabel('reconnecting')).toBe('reconnecting')
    expect(statusLabel('ended')).toBe('concluded')
    expect(statusLabel('error')).toBe('offline')
    expect(statusLabel('connecting')).toBe('connecting')
    expect(statusLabel('idle')).toBe('idle')
  })
})

describe('toWsUrl with a play token', () => {
  it('appends the token query param', () => {
    expect(toWsUrl('http://h', 'g1', 5, 'tok')).toBe('ws://h/ws/games/g1?after_seq=5&token=tok')
  })
  it('omits the token when none is given', () => {
    expect(toWsUrl('http://h', 'g1', 5)).toBe('ws://h/ws/games/g1?after_seq=5')
  })
})
