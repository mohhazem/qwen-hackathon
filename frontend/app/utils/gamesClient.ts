import type { GameType } from '~/types/events'
import type { CreatedGame, GameSummary } from '~/types/game'

/** A subset of WHATWG fetch — enough for the games REST calls; injectable for tests. */
export type FetchLike = (
  url: string,
  init?: { method?: string, headers?: Record<string, string>, body?: string },
) => Promise<{ status: number, json: () => Promise<any> }>

const MOCK_ID_PREFIX: Record<GameType, string> = { werewolf: 'ww', investigation: 'inv' }

/** Real REST client for game commands. */
export function createGamesClient(opts2: { apiBase: string, fetchFn: FetchLike }) {
  async function createGame(gameType: GameType, opts: { play?: boolean, role?: string } = {}): Promise<CreatedGame> {
    const body: Record<string, unknown> = { game_type: gameType }
    if (opts.play) {
      body.play = true
      if (opts.role) body.role = opts.role
    }
    const res = await opts2.fetchFn(`${opts2.apiBase}/api/games`, {
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify(body),
    })
    return res.json()
  }

  /** Resolve a live game's summary (game_type, status); null when the backend has no record. */
  async function fetchGame(gameId: string): Promise<GameSummary | null> {
    const res = await opts2.fetchFn(`${opts2.apiBase}/api/games/${gameId}`)
    if (res.status === 404) return null
    return res.json()
  }

  async function submitDecision(
    gameId: string,
    body: { token: string, action?: { type: string, target: string | null }, message?: string | null },
  ): Promise<{ ok: boolean, status: number }> {
    const res = await opts2.fetchFn(`${opts2.apiBase}/api/games/${gameId}/decision`, {
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify(body),
    })
    return { ok: res.status === 200, status: res.status }
  }

  return { createGame, fetchGame, submitDecision }
}

/** A backend-free mock game: a prefixed client-side id the viewer detects via isMockId. */
export function fabricateMockSummary(gameType: GameType): GameSummary {
  const id = `${MOCK_ID_PREFIX[gameType]}-${Math.random().toString(36).slice(2, 8)}`
  return { game_id: id, game_type: gameType, status: 'created', created_at: new Date().toISOString() }
}
