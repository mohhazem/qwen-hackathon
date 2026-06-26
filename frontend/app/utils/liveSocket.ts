import type { GameEvent } from '~/types/events'
import { backoffDelay, type ConnectionStatus } from '~/utils/connection'

/**
 * The minimal WebSocket surface this core uses. Event params are `any` so the
 * real browser `WebSocket` (handlers take MessageEvent/CloseEvent) and the test
 * `FakeSocket` both satisfy it without casts; the handlers below annotate the
 * exact shape they read for in-core type safety.
 */
export interface SocketLike {
  onopen: ((ev?: any) => void) | null
  onmessage: ((ev: any) => void) | null
  onclose: ((ev: any) => void) | null
  onerror: ((ev?: any) => void) | null
  close: () => void
}

export type SocketFactory = (url: string) => SocketLike

export interface LiveSocketOptions {
  /** Build the connect URL for a given resume cursor (after_seq). */
  urlFor: (afterSeq: number) => string
  socketFactory: SocketFactory
  onEvent: (event: GameEvent) => void
  onStatus: (status: ConnectionStatus) => void
  /** Consecutive failed connects before giving up. Default 6. */
  maxRetries?: number
  /** Backoff schedule; default exponential 500ms→10s. */
  delayFor?: (attempt: number) => number
}

/** A resilient one-way event stream: backfill→live, dedupe, auto-reconnect+resume. */
export function createLiveSocket(opts: LiveSocketOptions) {
  const maxRetries = opts.maxRetries ?? 6
  const delayFor = opts.delayFor ?? backoffDelay

  let socket: SocketLike | null = null
  let cursor = 0          // last dispatched seq; the resume point
  let attempts = 0        // consecutive failed connects
  let stopped = false     // terminal (ended/error) or manually disconnected
  let timer: ReturnType<typeof setTimeout> | undefined

  function finish(status: ConnectionStatus) {
    stopped = true
    if (timer) clearTimeout(timer)
    try { socket?.close() } catch { /* already gone */ }
    opts.onStatus(status)
  }

  function open() {
    opts.onStatus(attempts === 0 ? 'connecting' : 'reconnecting')
    const ws = opts.socketFactory(opts.urlFor(cursor))
    socket = ws

    ws.onopen = () => { attempts = 0; opts.onStatus('live') }

    ws.onmessage = (ev: { data: string }) => {
      let event: GameEvent
      try { event = JSON.parse(ev.data) } catch { return }
      if (event.seq <= cursor) return // dedupe overlapping backfill on resume
      cursor = event.seq
      opts.onEvent(event)
      if (event.type === 'game.ended') finish('ended')
    }

    ws.onclose = (ev: { code: number }) => {
      if (stopped) return
      if (ev.code === 4404) { finish('error'); return } // game not found
      attempts += 1
      if (attempts > maxRetries) { finish('error'); return }
      opts.onStatus('reconnecting')
      timer = setTimeout(open, delayFor(attempts))
    }

    ws.onerror = () => { /* onclose follows; handled there */ }
  }

  function connect() {
    stopped = false
    attempts = 0
    cursor = 0
    open()
  }

  function disconnect() {
    stopped = true
    if (timer) clearTimeout(timer)
    try { socket?.close() } catch { /* already gone */ }
    opts.onStatus('idle')
  }

  return { connect, disconnect }
}
