from app.players.base import AgentDecision


class MockPlayer:
    """Deterministic player: replays a scripted list of decisions, then a safe fallback."""

    def __init__(self, id: str, decisions: list[AgentDecision]) -> None:
        self.id = id
        self._decisions = list(decisions)
        self._i = 0

    async def decide(self, observation=None, action_space=None) -> AgentDecision:
        if self._i < len(self._decisions):
            d = self._decisions[self._i]
            self._i += 1
            return d
        return AgentDecision(message="(no scripted decision)")
