"""The contract every ctx.ask(...) passes to a player. M2's ScriptedPlayer may ignore
it; M3's QwenPlayer consumes it. The engine always populates it accurately so M3 is a
pure drop-in."""
from typing import Literal

from pydantic import BaseModel

from app.games.werewolf.state import GameState

ActionType = Literal["speak", "wolf_chat", "night_kill_vote", "seer_check", "day_vote"]


class RosterEntry(BaseModel):
    id: str
    name: str
    alive: bool  # role is intentionally absent — hidden information


class Observation(BaseModel):
    self_id: str
    self_role: str
    phase: str
    round: int
    roster: list[RosterEntry]
    allies: list[str]      # fellow living wolves (excl. self) if self is a wolf, else []
    transcript: list[dict]  # visibility-scoped event slice


class ActionSpace(BaseModel):
    action_type: ActionType
    targets: list[str]
    allow_abstain: bool


def legal_targets(state: GameState, action_type: str, agent_id: str) -> list[str]:
    living = state.living()
    if action_type == "night_kill_vote":
        return [i for i in living if state.faction_of(i) != "werewolves"]
    if action_type in ("seer_check", "day_vote"):
        return [i for i in living if i != agent_id]
    return []  # speak / wolf_chat take no target


def build_observation(state: GameState, agent_id: str, transcript: list[dict]) -> Observation:
    allies: list[str] = []
    if state.faction_of(agent_id) == "werewolves":
        allies = [i for i in state.wolves_alive() if i != agent_id]
    return Observation(
        self_id=agent_id,
        self_role=state.role_of(agent_id),
        phase=state.phase,
        round=state.round,
        roster=[RosterEntry(id=a.id, name=a.name, alive=state.is_alive(a.id)) for a in state.roster],
        allies=allies,
        transcript=transcript,
    )
