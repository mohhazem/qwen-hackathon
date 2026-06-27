from datetime import datetime, timezone
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel

from app.api.deps import get_human_sessions, get_repo, get_runner
from app.engine import registry
from app.events.schemas import GameSummary
from app.players.base import AgentDecision

router = APIRouter(prefix="/api/games", tags=["games"])

_VALID_ROLES = ("villager", "werewolf", "seer")


class CreateGameBody(BaseModel):
    game_type: str
    play: bool = False
    role: str | None = None


class CreatedGame(GameSummary):
    your_seat: str | None = None
    player_token: str | None = None


class DecisionBody(BaseModel):
    token: str
    action: dict | None = None     # {"type": str, "target": str | None}
    message: str | None = None


@router.post("", response_model=CreatedGame)
async def create_game(body: CreateGameBody, request: Request,
                      repo=Depends(get_repo), runner=Depends(get_runner)) -> CreatedGame:
    if not registry.is_registered(body.game_type):
        raise HTTPException(status_code=400, detail=f"unknown game_type: {body.game_type}")
    if body.play and body.role is not None and body.role not in _VALID_ROLES:
        raise HTTPException(status_code=400, detail=f"unknown role: {body.role}")

    game_id = uuid4().hex
    summary = GameSummary(
        game_id=game_id, game_type=body.game_type, status="created",
        created_at=datetime.now(timezone.utc).isoformat(),
    )
    await repo.create(summary)

    opts: dict = {}
    if body.play:
        from app.players.human import HumanSpec
        opts["human"] = HumanSpec(
            game_id=game_id, sessions=request.app.state.human_sessions, role=body.role)
    game_def = registry.create_game(body.game_type, **opts)
    await runner.start(game_id, game_def)

    return CreatedGame(
        **summary.model_dump(),
        your_seat=getattr(game_def, "human_seat", None),
        player_token=getattr(game_def, "human_token", None),
    )


@router.get("", response_model=list[GameSummary])
async def list_games(
    status: str | None = Query(None),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    repo=Depends(get_repo),
) -> list[GameSummary]:
    return await repo.list(status=status, limit=limit, offset=offset)


@router.get("/{game_id}", response_model=GameSummary)
async def get_game(game_id: str, repo=Depends(get_repo)) -> GameSummary:
    summary = await repo.get(game_id)
    if summary is None:
        raise HTTPException(status_code=404, detail="game not found")
    return summary


@router.post("/{game_id}/decision")
async def submit_decision(game_id: str, body: DecisionBody,
                          sessions=Depends(get_human_sessions)) -> dict:
    session = sessions.get(body.token)
    if session is None or session.game_id != game_id:
        raise HTTPException(status_code=401, detail="invalid token")
    pending = session.pending
    if pending is None or pending.future.done():
        raise HTTPException(status_code=409, detail="no pending decision")

    space = pending.action_space
    if space.action_type in ("speak", "wolf_chat"):
        decision = AgentDecision(message=body.message or "")
    else:
        target = (body.action or {}).get("target")
        if target is None and not space.allow_abstain:
            raise HTTPException(status_code=422, detail="a target is required")
        if target is not None and target not in space.targets:
            raise HTTPException(status_code=422, detail="illegal target")
        decision = AgentDecision(action={"type": space.action_type, "target": target},
                                 message=body.message)
    pending.future.set_result(decision)
    return {"status": "accepted"}
