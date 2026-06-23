from datetime import datetime, timezone
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

from app.api.deps import get_repo, get_runner
from app.engine import registry
from app.events.schemas import GameSummary

router = APIRouter(prefix="/api/games", tags=["games"])


class CreateGameBody(BaseModel):
    game_type: str


@router.post("", response_model=GameSummary)
async def create_game(body: CreateGameBody, repo=Depends(get_repo), runner=Depends(get_runner)) -> GameSummary:
    if not registry.is_registered(body.game_type):
        raise HTTPException(status_code=400, detail=f"unknown game_type: {body.game_type}")
    game_id = uuid4().hex
    summary = GameSummary(
        game_id=game_id, game_type=body.game_type, status="created",
        created_at=datetime.now(timezone.utc).isoformat(),
    )
    await repo.create(summary)
    await runner.start(game_id, registry.create_game(body.game_type))
    return summary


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
