import type { GameType } from './events'

export type GameStatus = 'created' | 'running' | 'ended'

/** Shape of REST responses from POST /api/games and GET /api/games/{id}. */
export interface GameSummary {
  game_id: string
  game_type: GameType
  status: GameStatus
  created_at: string
}

/** POST /api/games response: a GameSummary, plus the human's seat + token when play=true. */
export interface CreatedGame extends GameSummary {
  your_seat?: string | null
  player_token?: string | null
}
