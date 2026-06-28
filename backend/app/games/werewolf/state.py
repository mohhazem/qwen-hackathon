"""Internal, mutable game state. NEVER serialized to the event stream;
ground-truth roles live in the TruthStore."""
from dataclasses import dataclass

from app.events.schemas import AgentInfo
from app.games.werewolf.roles import ROLES


@dataclass
class GameState:
    roster: list[AgentInfo]
    roles: dict[str, str]
    alive: set[str]
    round: int = 0
    phase: str = ""

    @classmethod
    def new(cls, roster: list[AgentInfo], roles: dict[str, str]) -> "GameState":
        return cls(roster=roster, roles=roles, alive={a.id for a in roster})

    def is_alive(self, agent_id: str) -> bool:
        return agent_id in self.alive

    def living(self) -> list[str]:
        return [a.id for a in self.roster if a.id in self.alive]

    def role_of(self, agent_id: str) -> str:
        return self.roles[agent_id]

    def faction_of(self, agent_id: str) -> str:
        return ROLES[self.roles[agent_id]].faction

    def wolves_alive(self) -> list[str]:
        return [i for i in self.living() if self.faction_of(i) == "werewolves"]

    def non_wolves_alive(self) -> list[str]:
        return [i for i in self.living() if self.faction_of(i) != "werewolves"]

    def kill(self, agent_id: str) -> None:
        self.alive.discard(agent_id)


def check_winner(state: GameState) -> str | None:
    wolves = len(state.wolves_alive())
    non_wolves = len(state.non_wolves_alive())
    if wolves == 0:
        return "village"
    if wolves >= non_wolves:
        return "werewolves"
    return None
