/** Lifecycle of the live WebSocket connection, surfaced to the viewer. */
export type ConnectionStatus =
  | 'idle' | 'connecting' | 'live' | 'reconnecting' | 'ended' | 'error'

const MOCK_PREFIXES = ['ww-', 'inv-']

/** Mock games carry a client-fabricated prefixed id; live games are opaque uuids. */
export function isMockId(gameId: string): boolean {
  return MOCK_PREFIXES.some(prefix => gameId.startsWith(prefix))
}

/** ws(s)://{host}/ws/games/{id}?after_seq=N[&token=…] — token scopes a player connection. */
export function toWsUrl(apiBase: string, gameId: string, afterSeq: number, token?: string): string {
  const wsBase = apiBase.replace(/^http/, 'ws') // http→ws, https→wss
  const qs = token
    ? `after_seq=${afterSeq}&token=${encodeURIComponent(token)}`
    : `after_seq=${afterSeq}`
  return `${wsBase}/ws/games/${gameId}?${qs}`
}

const BASE_DELAY_MS = 500
const MAX_DELAY_MS = 10_000

/** Bounded exponential backoff: 500, 1000, 2000, 4000, 8000, …capped at 10s. */
export function backoffDelay(attempt: number): number {
  return Math.min(BASE_DELAY_MS * 2 ** (attempt - 1), MAX_DELAY_MS)
}

const STATUS_LABELS: Record<ConnectionStatus, string> = {
  idle: 'idle',
  connecting: 'connecting',
  live: 'live',
  reconnecting: 'reconnecting',
  ended: 'concluded',
  error: 'offline',
}

export function statusLabel(status: ConnectionStatus): string {
  return STATUS_LABELS[status]
}
