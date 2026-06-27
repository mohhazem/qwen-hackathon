import type { GameSummary } from '~/types/game'
import { investigationScript, werewolfScript } from '~/mocks/scripts'
import { isMockId, toWsUrl } from '~/utils/connection'
import { createLiveSocket } from '~/utils/liveSocket'
import { useGameStore } from '~/stores/game'

/**
 * The ONLY source of game events. Live: a real one-way WebSocket
 * (`ws://{apiBase}/ws/games/{id}`) with backfill + auto-reconnect/resume.
 * Mock: replays a scripted timeline offline (no backend) — selected by the
 * game-id shape (isMockId). Components never touch this; they read the store.
 */
export function useGameSocket() {
  const store = useGameStore()
  const config = useRuntimeConfig()
  let mockTimer: ReturnType<typeof setTimeout> | undefined
  let live: ReturnType<typeof createLiveSocket> | null = null

  function connect(game: GameSummary, token?: string) {
    disconnect()
    store.reset(game.game_id)

    if (isMockId(game.game_id)) {
      connectMock(game)
      return
    }
    // Live: the browser WebSocket only exists client-side (Nuxt SSR).
    if (!import.meta.client) return
    live = createLiveSocket({
      urlFor: afterSeq => toWsUrl(config.public.apiBase as string, game.game_id, afterSeq, token),
      socketFactory: url => new WebSocket(url),
      onEvent: event => store.applyEvent(event),
      onStatus: status => store.setConnectionStatus(status),
    })
    live.connect()
  }

  function connectMock(game: GameSummary) {
    store.setConnectionStatus('live')
    const script = game.game_type === 'werewolf' ? werewolfScript : investigationScript
    let index = 0
    let seq = 0
    const next = () => {
      const step = script[index++]
      if (!step) {
        store.setConnectionStatus(store.ended ? 'ended' : 'idle')
        return
      }
      mockTimer = setTimeout(() => {
        store.applyEvent({
          seq: ++seq, game_id: game.game_id, type: step.type,
          ts: new Date().toISOString(), payload: step.payload,
        } as any)
        next()
      }, step.wait)
    }
    next()
  }

  function disconnect() {
    if (mockTimer) clearTimeout(mockTimer)
    mockTimer = undefined
    if (live) { live.disconnect(); live = null }
  }

  return { connect, disconnect }
}
