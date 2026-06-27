/**
 * The secret per-seat token lives in sessionStorage, never the URL — so the
 * /games/{id} link is a spectator link and sharing it never hands over your seat.
 * Storage is injectable for tests; defaults to the browser sessionStorage.
 */
const key = (gameId: string) => `play-token:${gameId}`

function store(): Storage | null {
  return typeof sessionStorage !== 'undefined' ? sessionStorage : null
}

export function storePlayToken(gameId: string, token: string, storage: Storage | null = store()): void {
  storage?.setItem(key(gameId), token)
}

export function readPlayToken(gameId: string, storage: Storage | null = store()): string | null {
  return storage?.getItem(key(gameId)) ?? null
}

export function clearPlayToken(gameId: string, storage: Storage | null = store()): void {
  storage?.removeItem(key(gameId))
}
