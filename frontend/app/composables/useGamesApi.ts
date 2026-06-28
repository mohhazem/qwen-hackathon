import type { GameType } from '~/types/events'
import type { CreatedGame, GameSummary } from '~/types/game'
import { createGamesClient, fabricateMockSummary } from '~/utils/gamesClient'

/**
 * Game commands. Live: real REST (`POST /api/games`, `GET /api/games/{id}`).
 * Mock: a backend-free fabricated game whose prefixed id the viewer detects
 * via isMockId; resolveGame reads the game type from that prefix.
 */
export function useGamesApi() {
  const config = useRuntimeConfig()
  const client = createGamesClient({
    apiBase: config.public.apiBase as string,
    fetchFn: (url, init) => globalThis.fetch(url, init),
  })

  async function createGame(
    gameType: GameType,
    opts: { live?: boolean, play?: boolean, role?: string } = { live: true },
  ): Promise<CreatedGame> {
    if (opts.live) return client.createGame(gameType, { play: opts.play, role: opts.role })
    await new Promise(resolve => setTimeout(resolve, 1100)) // "convening agents..."
    return fabricateMockSummary(gameType)
  }

  /** Live games: resolve game_type/status from the backend (null -> unknown game). */
  async function fetchGame(gameId: string): Promise<GameSummary | null> {
    return client.fetchGame(gameId)
  }

  /** Mock games only: derive the game type synchronously from the id prefix. */
  function resolveGame(gameId: string): GameSummary | null {
    const prefixes: [GameType, string][] = [['werewolf', 'ww-'], ['investigation', 'inv-']]
    const entry = prefixes.find(([, prefix]) => gameId.startsWith(prefix))
    if (!entry) return null
    return { game_id: gameId, game_type: entry[0], status: 'running', created_at: '' }
  }

  function submitDecision(gameId: string, body: { token: string, action?: { type: string, target: string | null }, message?: string | null }) {
    return client.submitDecision(gameId, body)
  }

  return { createGame, fetchGame, resolveGame, submitDecision }
}
