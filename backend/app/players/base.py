"""Player seam. MockPlayer (here, via mock.py) for tests; QwenPlayer lands in M3."""
from typing import Protocol, runtime_checkable

from pydantic import BaseModel, Field


class AgentDecision(BaseModel):
    message: str | None = None
    action: dict | None = None  # {"type": str, "target": str | None}
    telemetry: dict = Field(default_factory=dict)


@runtime_checkable
class Player(Protocol):
    id: str

    async def decide(self, observation, action_space) -> AgentDecision: ...
