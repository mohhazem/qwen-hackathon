"""A human at a seat. decide() blocks the (sequential) game loop on a Future the
decision endpoint resolves, with a deadline → safe fallback (mirrors QwenPlayer)."""
import asyncio
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from app.players.base import AgentDecision
from app.store.human_sessions import PendingTurn


@dataclass
class HumanSpec:
    """How a human joins a game: which sessions registry to mint into, the game id,
    an optional pinned role, and the per-turn timeout."""
    game_id: str
    sessions: object              # HumanSessions
    role: str | None = None
    timeout: float = 120.0


class HumanPlayer:
    is_human = True

    def __init__(self, id: str, token: str, sessions, timeout: float = 120.0) -> None:
        self.id = id
        self._token = token
        self._sessions = sessions
        self.timeout = timeout

    def arm(self, action_space) -> None:
        """Register the pending turn BEFORE the prompt is announced, so a fast answer
        never races an empty registry."""
        session = self._sessions.get(self._token)
        future = asyncio.get_running_loop().create_future()
        session.pending = PendingTurn(action_space=action_space, future=future)

    def prompt_payload(self, observation, action_space) -> dict:
        deadline = datetime.now(timezone.utc) + timedelta(seconds=self.timeout)
        return {
            "seat": self.id,
            "round": observation.round if observation is not None else 0,
            "action": action_space.action_type,
            "targets": list(action_space.targets),
            "allow_abstain": action_space.allow_abstain,
            "deadline_ts": deadline.isoformat(),
        }

    async def decide(self, observation=None, action_space=None) -> AgentDecision:
        session = self._sessions.get(self._token)
        if session.pending is None:           # defensive: decide without a prior arm
            self.arm(action_space)
        future = session.pending.future
        try:
            return await asyncio.wait_for(future, timeout=self.timeout)
        except asyncio.TimeoutError:
            return self._fallback(action_space)
        finally:
            session.pending = None

    @staticmethod
    def _fallback(action_space) -> AgentDecision:
        if action_space is None or action_space.action_type in ("speak", "wolf_chat"):
            return AgentDecision(message="(the seat falls silent)")
        if action_space.allow_abstain:
            return AgentDecision(action={"type": action_space.action_type, "target": None})
        target = action_space.targets[0] if action_space.targets else None
        return AgentDecision(action={"type": action_space.action_type, "target": target})
