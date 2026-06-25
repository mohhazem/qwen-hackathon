# Frontend — Nuxt game viewer

Nuxt 4 app that watches games running on the Python backend: a polished **2D** viewer with
agent dialogue panels and a belief inspector, driven entirely by the real-time event stream.
See the root `CLAUDE.md` for the cross-cutting event contract.

> Status: a real, multi-component 2D viewer. The mock socket (`composables/useGameSocket.ts`)
> replays scripted timelines through the same single `store.applyEvent` dispatch the real
> WebSocket will use, so the store and components are source-agnostic.

## Commands

```bash
npm install
npm run dev        # http://localhost:3000
```

Tests (Vitest + @vue/test-utils + happy-dom, fully offline):

```bash
npm test            # run once
npm run test:watch  # watch mode
```

The backend must be running at `http://127.0.0.1:8000` (configured via
`runtimeConfig.public.apiBase` in `nuxt.config.ts`).

## Layout (`app/`)

```
pages/index.vue                  # lobby: create / pick a game
pages/games/[id].vue             # live game viewer (header + PhaseBanner + 3-column grid + VerdictBanner)
composables/useGameSocket.ts     # event source (MOCK: replays mocks/scripts.ts; real WS later)
composables/useGamesApi.ts       # REST: create / resolve games
stores/game.ts                   # Pinia: state folded from events (single reducer) + belief view-model
types/events.ts                  # ⭐ TS mirror of the backend event contract
utils/phases.ts                  # phase metadata + roman numerals
utils/beliefs.ts                 # pure belief projection: sanitizeForSeat, rankSuspicion, suspicionColor
components/game/                  # AgentCard, DialogueFeed, EventLog, PhaseBanner, VerdictBanner,
                                  #   BeliefInspector, RightColumn (Ledger⇄Beliefs tab), ViewModeToggle
mocks/scripts.ts                 # scripted werewolf/investigation timelines (delete when backend lands)
```

The viewer is **2D**. A 3D scene (`@tresjs`) that renders the same store getters spatially is a
**deferred seam** for a later milestone, not an imminent feature — the projection and components
are reused as-is when it lands.

## Rules

- **Components never handle raw WS messages.** `useGameSocket` is the only place that
  touches the WebSocket; it feeds events into the game store's single event handler.
  Components only read reactive store state.
- Frontend state is a fold of events. Don't fetch "current state" separately; a client
  joining mid-game gets an event backfill over the WS and rebuilds from it.
- `types/events.ts` mirrors `backend/app/events/schemas.py`. **If you change one,
  change the other in the same commit.**
- Game control (create game, etc.) goes over REST to the backend; the WS is one-way
  server → client. Don't send input over the socket.

## Gotchas

- This is Nuxt 4: app code lives under `app/`, not at the package root.
- Nuxt is SSR by default — only open the WebSocket client-side (`import.meta.client`
  guard or `onMounted`). Build the WS URL from `apiBase` (swap `http` → `ws`).
- Windows dev machine: keep `127.0.0.1` (not `localhost`) for the backend URL.
