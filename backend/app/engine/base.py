from abc import ABC, abstractmethod

from pydantic import BaseModel

from app.engine.context import GameContext


class Outcome(BaseModel):
    winner: str
    summary: str
    reveals: list[dict]


class GameDefinition(ABC):
    game_type: str = ""

    @abstractmethod
    async def play(self, ctx: GameContext) -> Outcome: ...

    def goals(self) -> dict:
        return {}
