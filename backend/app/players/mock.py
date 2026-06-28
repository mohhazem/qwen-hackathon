import random
from collections.abc import Callable

from app.games.werewolf.observation import ActionSpace, Observation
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


# A policy is either a callable (observation, action_space) -> AgentDecision,
# or a mapping action_type -> {"target": str | None, "message": str | None}.
Policy = Callable[[Observation, ActionSpace], AgentDecision] | dict


class ScriptedPlayer:
    """Action-aware deterministic player. Decisions key off action_space.action_type,
    so tests express intent ('this wolf always kills the seer') without tracking the
    engine's internal ask order. Target clamping is the engine's job, not the player's."""

    def __init__(self, id: str, policy: Policy) -> None:
        self.id = id
        self._policy = policy

    async def decide(self, observation=None, action_space=None) -> AgentDecision:
        if callable(self._policy):
            return self._policy(observation, action_space)
        action_type = getattr(action_space, "action_type", None)
        spec = (self._policy or {}).get(action_type, {})
        action = None
        if action_type not in (None, "speak", "wolf_chat"):
            action = {"type": action_type, "target": spec.get("target")}
        return AgentDecision(message=spec.get("message"), action=action)


def random_legal_policy(seed: int | None) -> Callable[[Observation, ActionSpace], AgentDecision]:
    """Default policy for the registry/autostart path: a uniformly random legal target
    and a templated placeholder message. Real dialogue/strategy is M3."""
    rng = random.Random(seed)

    def policy(observation: Observation, action_space: ActionSpace) -> AgentDecision:
        if action_space.action_type in ("speak", "wolf_chat"):
            return AgentDecision(message=f"({observation.self_id} weighs the table in silence.)")
        target = rng.choice(action_space.targets) if action_space.targets else None
        return AgentDecision(action={"type": action_space.action_type, "target": target})

    return policy
