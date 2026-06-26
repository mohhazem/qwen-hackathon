import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { SocketLike } from '~/utils/liveSocket'
import { createLiveSocket } from '~/utils/liveSocket'

class FakeSocket implements SocketLike {
  static instances: FakeSocket[] = []
  onopen: (() => void) | null = null
  onmessage: ((ev: { data: string }) => void) | null = null
  onclose: ((ev: { code: number }) => void) | null = null
  onerror: (() => void) | null = null
  closed = false
  constructor(public url: string) { FakeSocket.instances.push(this) }
  close() { this.closed = true }
  // test drivers
  accept() { this.onopen?.() }
  send(env: unknown) { this.onmessage?.({ data: JSON.stringify(env) }) }
  drop(code = 1006) { this.onclose?.({ code }) }
}

const factory = (url: string) => new FakeSocket(url)
const ended = (seq: number) => ({ seq, game_id: 'g', type: 'game.ended', ts: '', payload: { winner: 'village', summary: '', reveals: [] } })
const msg = (seq: number) => ({ seq, game_id: 'g', type: 'agent.message', ts: '', payload: { agent_id: 'a', text: 'x', channel: 'public' } })

beforeEach(() => { FakeSocket.instances = []; vi.useFakeTimers() })
afterEach(() => vi.useRealTimers())

describe('createLiveSocket', () => {
  it('emits connecting→live and dispatches events in order, deduping resumes', () => {
    const events: number[] = []
    const statuses: string[] = []
    const conn = createLiveSocket({
      urlFor: s => `ws://h/g?after_seq=${s}`, socketFactory: factory,
      onEvent: e => events.push(e.seq), onStatus: s => statuses.push(s),
    })
    conn.connect()
    expect(statuses).toEqual(['connecting'])
    const sock = FakeSocket.instances[0]!
    sock.accept()
    sock.send(msg(1)); sock.send(msg(1)); sock.send(msg(2)) // duplicate seq 1 dropped
    expect(events).toEqual([1, 2])
    expect(statuses).toEqual(['connecting', 'live'])
  })

  it('reconnects after a drop and resumes at the last seen seq', async () => {
    const statuses: string[] = []
    const conn = createLiveSocket({
      urlFor: s => `ws://h/g?after_seq=${s}`, socketFactory: factory,
      onEvent: () => {}, onStatus: s => statuses.push(s),
    })
    conn.connect()
    const first = FakeSocket.instances[0]!
    first.accept()
    first.send(msg(1)); first.send(msg(2))
    first.drop(1006)
    expect(statuses).toContain('reconnecting')
    await vi.advanceTimersByTimeAsync(500) // backoffDelay(1)
    expect(FakeSocket.instances).toHaveLength(2)
    expect(FakeSocket.instances[1]!.url).toBe('ws://h/g?after_seq=2')
  })

  it('treats game.ended as terminal — no reconnect', async () => {
    const statuses: string[] = []
    const conn = createLiveSocket({
      urlFor: s => `ws://h/g?after_seq=${s}`, socketFactory: factory,
      onEvent: () => {}, onStatus: s => statuses.push(s),
    })
    conn.connect()
    const sock = FakeSocket.instances[0]!
    sock.accept()
    sock.send(ended(1))
    expect(statuses.at(-1)).toBe('ended')
    expect(sock.closed).toBe(true)
    sock.drop(1006) // ignored after terminal
    await vi.advanceTimersByTimeAsync(10_000)
    expect(FakeSocket.instances).toHaveLength(1)
  })

  it('treats close code 4404 as terminal error — no reconnect', async () => {
    const statuses: string[] = []
    const conn = createLiveSocket({
      urlFor: s => `ws://h/g?after_seq=${s}`, socketFactory: factory,
      onEvent: () => {}, onStatus: s => statuses.push(s),
    })
    conn.connect()
    FakeSocket.instances[0]!.drop(4404)
    expect(statuses.at(-1)).toBe('error')
    await vi.advanceTimersByTimeAsync(10_000)
    expect(FakeSocket.instances).toHaveLength(1)
  })

  it('gives up with error after exhausting retries', async () => {
    const statuses: string[] = []
    const conn = createLiveSocket({
      urlFor: s => `ws://h/g?after_seq=${s}`, socketFactory: factory,
      onEvent: () => {}, onStatus: s => statuses.push(s), maxRetries: 2,
    })
    conn.connect()
    FakeSocket.instances[0]!.drop(1006)     // attempt 1
    await vi.advanceTimersByTimeAsync(500)
    FakeSocket.instances[1]!.drop(1006)     // attempt 2
    await vi.advanceTimersByTimeAsync(1000)
    FakeSocket.instances[2]!.drop(1006)     // attempt 3 > maxRetries → error
    expect(statuses.at(-1)).toBe('error')
    expect(FakeSocket.instances).toHaveLength(3)
  })

  it('disconnect() is a clean close: idle, no reconnect', async () => {
    const statuses: string[] = []
    const conn = createLiveSocket({
      urlFor: s => `ws://h/g?after_seq=${s}`, socketFactory: factory,
      onEvent: () => {}, onStatus: s => statuses.push(s),
    })
    conn.connect()
    const sock = FakeSocket.instances[0]!
    sock.accept()
    conn.disconnect()
    expect(statuses.at(-1)).toBe('idle')
    expect(sock.closed).toBe(true)
    sock.drop(1006) // a close arriving after manual disconnect is ignored
    await vi.advanceTimersByTimeAsync(10_000)
    expect(FakeSocket.instances).toHaveLength(1)
  })
})
