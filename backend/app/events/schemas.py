"""Pydantic mirror of frontend/app/types/events.ts and game.ts.

If you change this file, change the TS mirror in the same commit (root CLAUDE.md).
"""
from typing import Annotated, Literal, Union

from pydantic import BaseModel, Field

GameType = Literal["werewolf", "investigation"]
GameStatus = Literal["created", "running", "ended"]
WerewolfPhase = Literal["night", "day_discussion", "day_vote"]
InvestigationPhase = Literal["briefing", "interrogation", "deliberation", "accusation"]
GamePhase = Union[WerewolfPhase, InvestigationPhase]


class AgentInfo(BaseModel):
    id: str
    name: str
    persona: str


class GameCreatedPayload(BaseModel):
    game_type: GameType
    agents: list[AgentInfo]


class GamePhaseChangedPayload(BaseModel):
    phase: GamePhase
    round: int


class AgentMessagePayload(BaseModel):
    agent_id: str
    text: str
    channel: Literal["public", "private"]


class AgentVotePayload(BaseModel):
    voter_id: str
    target_id: str


class AgentEliminatedPayload(BaseModel):
    agent_id: str
    reason: Literal["voted_out", "killed"]


class RoleReveal(BaseModel):
    agent_id: str
    role: str


class GameEndedPayload(BaseModel):
    winner: str
    summary: str
    reveals: list[RoleReveal]


class _Envelope(BaseModel):
    seq: int
    game_id: str
    ts: str


class GameCreatedEvent(_Envelope):
    type: Literal["game.created"] = "game.created"
    payload: GameCreatedPayload


class GamePhaseChangedEvent(_Envelope):
    type: Literal["game.phase_changed"] = "game.phase_changed"
    payload: GamePhaseChangedPayload


class AgentMessageEvent(_Envelope):
    type: Literal["agent.message"] = "agent.message"
    payload: AgentMessagePayload


class AgentVoteEvent(_Envelope):
    type: Literal["agent.vote"] = "agent.vote"
    payload: AgentVotePayload


class AgentEliminatedEvent(_Envelope):
    type: Literal["agent.eliminated"] = "agent.eliminated"
    payload: AgentEliminatedPayload


class GameEndedEvent(_Envelope):
    type: Literal["game.ended"] = "game.ended"
    payload: GameEndedPayload


class GameErrorPayload(BaseModel):
    reason: str
    code: str | None = None
    phase: str
    round: int


class GameErrorEvent(_Envelope):
    type: Literal["game.error"] = "game.error"
    payload: GameErrorPayload


class BeliefUpdate(BaseModel):
    suspicion: dict[str, float] = Field(default_factory=dict)
    known_facts: list[str] = Field(default_factory=list)
    notes: str = ""
    strategy: str = ""


class AgentBeliefUpdatedPayload(BaseModel):
    agent_id: str
    round: int
    beliefs: BeliefUpdate


class AgentBeliefUpdatedEvent(_Envelope):
    type: Literal["agent.belief_updated"] = "agent.belief_updated"
    payload: AgentBeliefUpdatedPayload


class RoleAssignedPayload(BaseModel):
    seat: str
    role: str
    allies: list[str] = Field(default_factory=list)  # fellow wolves if the seat is a wolf, else []


class AgentRoleAssignedEvent(_Envelope):
    type: Literal["agent.role_assigned"] = "agent.role_assigned"
    payload: RoleAssignedPayload


class InputRequestedPayload(BaseModel):
    seat: str
    round: int
    action: Literal["speak", "wolf_chat", "night_kill_vote", "seer_check", "day_vote"]
    targets: list[str]
    allow_abstain: bool
    deadline_ts: str


class GameInputRequestedEvent(_Envelope):
    type: Literal["game.input_requested"] = "game.input_requested"
    payload: InputRequestedPayload


GameEvent = Annotated[
    Union[
        GameCreatedEvent, GamePhaseChangedEvent, AgentMessageEvent,
        AgentVoteEvent, AgentEliminatedEvent, GameEndedEvent,
        GameErrorEvent, AgentBeliefUpdatedEvent, AgentRoleAssignedEvent,
        GameInputRequestedEvent,
    ],
    Field(discriminator="type"),
]


class GameSummary(BaseModel):
    game_id: str
    game_type: GameType
    status: GameStatus
    created_at: str
