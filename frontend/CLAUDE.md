# Frontend — Nuxt game viewer

Nuxt 4 app that watches games running on the Python backend: a polished **2D** viewer with
agent dialogue panels and a belief inspector, driven entirely by the real-time event stream.
See the root `CLAUDE.md` for the cross-cutting event contract.

> Status: a real, multi-component 2D viewer wired to the backend. `useGameSocket` opens a real one-way WebSocket (backfill + auto-reconnect/resume); a selectable **Mock** mode replays scripted timelines offline. Live vs Mock is chosen in the lobby and encoded in the game-id shape.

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

## Live verification (opt-in, manual)

Proves the real client end-to-end (the offline suite never hits the network):

1. Backend: `cd backend && uvicorn app.main:app --reload` (set `QWEN_API_KEY` in `backend/.env` for real agents; without it the backend falls back to ScriptedPlayer).
2. Frontend: `npm run dev`, open http://localhost:3000.
3. Launch werewolf in **Live** mode → the viewer streams `game.created → … → game.ended`; the status reads `live` then `concluded`.
4. Mid-game, stop the backend → status flips to `reconnecting`; restart it → the stream resumes at the last seen `seq` with no gaps or duplicates.
5. **Mock** mode runs the paced scripted demo with the backend stopped.
6. **Play** mode (werewolf → Play, pick or randomize a role): you are dealt a hidden role; on your
   turn the input panel appears (legal targets / abstain / message, with a countdown); submitting
   advances the game. Confirm via the browser network inspector that the scoped stream carries no
   other-seat private channels and no `agent.belief_updated`. Reconnect mid-turn → the prompt resumes.

## Layout (`app/`)

```
pages/index.vue                  # lobby: create / pick a game
pages/games/[id].vue             # live game viewer (header + PhaseBanner + 3-column grid + VerdictBanner)
composables/useGameSocket.ts     # event source: real WS (backfill + reconnect/resume) | mock replay, by id shape
composables/useGamesApi.ts       # REST: createGame (live POST | mock) + fetchGame (GET) + resolveGame (mock prefix)
stores/game.ts                   # Pinia: state folded from events (single reducer) + belief view-model
types/events.ts                  # ⭐ TS mirror of the backend event contract
utils/phases.ts                  # phase metadata + roman numerals
utils/beliefs.ts                 # pure belief projection: sanitizeForSeat, rankSuspicion, suspicionColor
utils/connection.ts              # pure: isMockId, toWsUrl, backoffDelay, statusLabel
utils/liveSocket.ts              # injectable WS state machine: backfill, dedupe, reconnect+resume
utils/gamesClient.ts             # injectable REST core (createGame/fetchGame) + mock-summary fabrication
components/game/                  # AgentCard, DialogueFeed, EventLog, PhaseBanner, VerdictBanner,
                                  #   BeliefInspector, RightColumn (Ledger⇄Beliefs tab), ViewModeToggle
components/game/TurnInput.vue    # play mode: the turn panel (targets/abstain/message), emits submit
utils/playSession.ts             # secret per-seat token in sessionStorage (never the URL)
mocks/scripts.ts                 # scripted timelines powering Mock mode + Vitest fixtures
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
- Play mode: when a `player_token` for the game is in sessionStorage, the viewer connects the
  WS scoped (`?token=`) and shows `TurnInput`; the answer goes over `POST /decision`. No token =
  spectator (god-view). The token never goes in the URL — the `/games/{id}` link is a spectator link.

## Gotchas

- This is Nuxt 4: app code lives under `app/`, not at the package root.
- Nuxt is SSR by default — only open the WebSocket client-side (`import.meta.client`
  guard or `onMounted`). Build the WS URL from `apiBase` (swap `http` → `ws`).
- Windows dev machine: keep `127.0.0.1` (not `localhost`) for the backend URL.
