import asyncio
import logging

from app.engine.context import GameContext

logger = logging.getLogger(__name__)


class GameRunner:
    def __init__(self, repo, events, truth, decisions) -> None:
        self._repo = repo
        self._events = events
        self._truth = truth
        self._decisions = decisions
        self._tasks: dict[str, asyncio.Task] = {}

    async def start(self, game_id: str, game_def) -> None:
        self._tasks[game_id] = asyncio.create_task(self._run(game_id, game_def))

    async def _run(self, game_id: str, game_def) -> None:
        await self._repo.set_status(game_id, "running")
        ctx = GameContext(game_id, self._events, self._truth, self._decisions)
        try:
            await game_def.play(ctx)
        except Exception:
            logger.exception("game %s crashed", game_id)
        finally:
            await self._repo.set_status(game_id, "ended")
            await self._events.close(game_id)
