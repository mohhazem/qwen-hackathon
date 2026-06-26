import { describe, expect, it, vi } from 'vitest'
import { createGamesClient, fabricateMockSummary } from '~/utils/gamesClient'

function fakeFetch(responses: Record<string, { status: number, body: unknown }>) {
  return vi.fn(async (url: string) => {
    const r = responses[url]
    if (!r) throw new Error(`unexpected url ${url}`)
    return { status: r.status, json: async () => r.body }
  })
}

describe('createGamesClient.createGame', () => {
  it('POSTs to /api/games and returns the summary', async () => {
    const summary = { game_id: 'abc123', game_type: 'werewolf', status: 'created', created_at: 't' }
    const fetchFn = fakeFetch({ 'http://h/api/games': { status: 200, body: summary } })
    const client = createGamesClient({ apiBase: 'http://h', fetchFn })
    const out = await client.createGame('werewolf')
    expect(out).toEqual(summary)
    expect(fetchFn).toHaveBeenCalledWith('http://h/api/games', expect.objectContaining({
      method: 'POST', body: JSON.stringify({ game_type: 'werewolf' }),
    }))
  })
})

describe('createGamesClient.fetchGame', () => {
  it('GETs /api/games/{id} and returns the summary', async () => {
    const summary = { game_id: 'abc123', game_type: 'werewolf', status: 'running', created_at: 't' }
    const fetchFn = fakeFetch({ 'http://h/api/games/abc123': { status: 200, body: summary } })
    const client = createGamesClient({ apiBase: 'http://h', fetchFn })
    expect(await client.fetchGame('abc123')).toEqual(summary)
  })
  it('returns null on 404', async () => {
    const fetchFn = fakeFetch({ 'http://h/api/games/nope': { status: 404, body: {} } })
    const client = createGamesClient({ apiBase: 'http://h', fetchFn })
    expect(await client.fetchGame('nope')).toBeNull()
  })
})

describe('fabricateMockSummary', () => {
  it('builds a prefixed client-side id for offline mock games', () => {
    const ww = fabricateMockSummary('werewolf')
    expect(ww.game_id.startsWith('ww-')).toBe(true)
    expect(ww.game_type).toBe('werewolf')
    expect(ww.status).toBe('created')
    expect(fabricateMockSummary('investigation').game_id.startsWith('inv-')).toBe(true)
  })
})
