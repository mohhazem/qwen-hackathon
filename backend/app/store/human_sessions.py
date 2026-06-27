"""In-process human-seat sessions: token → seat + the current pending turn.
Redis-backed drop-in is a later seam; the interface (create/get + session.pending) stays."""
import asyncio
import secrets
from dataclasses import dataclass


@dataclass
class PendingTurn:
    action_space: object          # app.games.werewolf.observation.ActionSpace
    future: asyncio.Future


@dataclass
class HumanSession:
    game_id: str
    seat: str
    token: str
    pending: PendingTurn | None = None


class HumanSessions:
    def __init__(self) -> None:
        self._by_token: dict[str, HumanSession] = {}

    def create(self, game_id: str, seat: str) -> HumanSession:
        token = secrets.token_urlsafe(32)
        session = HumanSession(game_id=game_id, seat=seat, token=token)
        self._by_token[token] = session
        return session

    def get(self, token: str) -> HumanSession | None:
        return self._by_token.get(token)
