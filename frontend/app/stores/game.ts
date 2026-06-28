import { defineStore } from 'pinia'
import type { AgentBeliefs, AgentInfo, GameEndedEvent, GameEvent, GamePhase, GameType, InputRequestedPayload, RoleAssignedPayload } from '~/types/events'
import type { ConnectionStatus } from '~/utils/connection'
import { sanitizeForSeat, type ViewMode } from '~/utils/beliefs'

export interface AgentState extends AgentInfo {
  alive: boolean
  eliminated: 'voted_out' | 'killed' | null
  /** Hidden until game.ended reveals it. */
  role: string | null
}

export interface ChatMessage {
  seq: number
  agent_id: string
  text: string
  channel: 'public' | 'private'
}

/**
 * All game state is a fold of events: `applyEvent` is the single reducer,
 * fed only by `useGameSocket`. Components read; nothing else writes.
 */
export const useGameStore = defineStore('game', {
  state: () => ({
    gameId: null as string | null,
    gameType: null as GameType | null,
    connectionStatus: 'idle' as ConnectionStatus,
    events: [] as GameEvent[],
    agents: [] as AgentState[],
    phase: null as GamePhase | null,
    round: 0,
    messages: [] as ChatMessage[],
    /** Current phase's votes, voter_id -> target_id. */
    votes: {} as Record<string, string>,
    ended: null as GameEndedEvent['payload'] | null,
    /** Latest beliefs per agent (god-view). Folded but not yet rendered (M3). */
    beliefs: {} as Record<string, AgentBeliefs>,
    /** View-model (M4). Read-time projection only; never affects the fold. */
    viewMode: 'god' as ViewMode,
    /** god: whose beliefs the inspector shows. seat: which seat we play as. */
    focusedSeatId: null as string | null,
    /** This connection's own seat + role (private; only set when playing). */
    myRole: null as RoleAssignedPayload | null,
    /** The open turn prompt for our seat, or null. */
    pendingTurn: null as InputRequestedPayload | null,
  }),

  getters: {
    /** Convenience: true only while the live stream is open. */
    connected: state => state.connectionStatus === 'live',
    lastSeq: state => state.events.length > 0 ? state.events[state.events.length - 1]!.seq : 0,
    agentById: (state) => {
      const byId = new Map(state.agents.map(a => [a.id, a]))
      return (id: string) => byId.get(id)
    },
    aliveCount: state => state.agents.filter(a => a.alive).length,
    lastSpeakerId: state => state.messages.length > 0 ? state.messages[state.messages.length - 1]!.agent_id : null,
    /** target_id -> number of votes against them, this phase. */
    voteTally: (state) => {
      const tally: Record<string, number> = {}
      for (const target of Object.values(state.votes)) tally[target] = (tally[target] ?? 0) + 1
      return tally
    },
    /** The AgentBeliefs for the focused seat, or null. Drives the inspector. */
    inspectedBeliefs: (state): AgentBeliefs | null => {
      if (!state.focusedSeatId) return null
      const { beliefs } = sanitizeForSeat(
        { beliefs: state.beliefs, messages: state.messages },
        state.viewMode,
        state.focusedSeatId,
      )
      return beliefs[state.focusedSeatId] ?? null
    },
    /** god: all messages. seat: public-channel messages only. */
    visibleMessages: state => sanitizeForSeat(
      { beliefs: state.beliefs, messages: state.messages },
      state.viewMode,
      state.focusedSeatId,
    ).messages,
    /** god: any agent. seat: only the focused seat (so the inspector can't open another seat). */
    beliefsAvailable: state => (agentId: string): boolean =>
      state.viewMode === 'god' || agentId === state.focusedSeatId,
    mySeatId: state => state.myRole?.seat ?? null,
    isMyTurn: state => state.pendingTurn !== null,
  },

  actions: {
    reset(gameId: string) {
      this.$reset()
      this.gameId = gameId
    },

    setConnectionStatus(status: ConnectionStatus) {
      this.connectionStatus = status
    },

    /** god: select which agent to inspect. seat: pick the seat to play as. */
    focusSeat(seatId: string) {
      this.focusedSeatId = seatId
    },

    setViewMode(mode: ViewMode) {
      this.viewMode = mode
    },

    applyEvent(event: GameEvent) {
      this.events.push(event)

      switch (event.type) {
        case 'game.created':
          this.gameType = event.payload.game_type
          this.agents = event.payload.agents.map(a => ({ ...a, alive: true, eliminated: null, role: null }))
          break

        case 'game.phase_changed':
          this.phase = event.payload.phase
          this.round = event.payload.round
          this.votes = {}
          this.pendingTurn = null
          break

        case 'agent.message':
          this.messages.push({ seq: event.seq, ...event.payload })
          if (this.pendingTurn && event.payload.agent_id === this.pendingTurn.seat) this.pendingTurn = null
          break

        case 'agent.vote':
          this.votes[event.payload.voter_id] = event.payload.target_id
          if (this.pendingTurn && event.payload.voter_id === this.pendingTurn.seat) this.pendingTurn = null
          break

        case 'agent.belief_updated':
          this.beliefs[event.payload.agent_id] = event.payload.beliefs
          break

        case 'agent.eliminated': {
          const agent = this.agents.find(a => a.id === event.payload.agent_id)
          if (agent) {
            agent.alive = false
            agent.eliminated = event.payload.reason
          }
          break
        }

        case 'agent.role_assigned':
          this.myRole = event.payload
          break

        case 'game.input_requested':
          this.pendingTurn = event.payload
          break

        case 'game.ended': {
          this.pendingTurn = null
          this.ended = event.payload
          for (const reveal of event.payload.reveals) {
            const agent = this.agents.find(a => a.id === reveal.agent_id)
            if (agent) agent.role = reveal.role
          }
          break
        }
      }
    },
  },
})
