"""Agent Society backend — app factory + lifespan wiring."""
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.engine.runner import GameRunner
from app.store.memory_store import (
    MemoryDecisionStore,
    MemoryEventStore,
    MemoryGameRepo,
    MemoryTruthStore,
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.events = MemoryEventStore()
    app.state.repo = MemoryGameRepo()
    app.state.truth = MemoryTruthStore()
    app.state.decisions = MemoryDecisionStore()
    app.state.runner = GameRunner(
        app.state.repo, app.state.events, app.state.truth, app.state.decisions,
    )
    from app.store.human_sessions import HumanSessions
    app.state.human_sessions = HumanSessions()
    yield


def create_app() -> FastAPI:
    app = FastAPI(title="Agent Society API", version="0.2.0", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    from app.api.routes import games as games_routes
    app.include_router(games_routes.router)

    from app.api.ws import games as games_ws
    app.include_router(games_ws.router)

    @app.get("/api/health")
    def health() -> dict:
        return {"status": "ok"}

    return app


app = create_app()
