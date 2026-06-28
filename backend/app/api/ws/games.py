from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect

from app.events.audience import is_visible

router = APIRouter()


@router.websocket("/ws/games/{game_id}")
async def watch_game(websocket: WebSocket, game_id: str,
                     after_seq: int = Query(0, ge=0),
                     token: str | None = Query(None)) -> None:
    repo = websocket.app.state.repo
    events = websocket.app.state.events
    sessions = websocket.app.state.human_sessions

    await websocket.accept()
    if await repo.get(game_id) is None:
        await websocket.close(code=4404)
        return

    viewer_seat: str | None = None
    if token is not None:
        session = sessions.get(token)
        if session is None or session.game_id != game_id:
            await websocket.close(code=4401)
            return
        viewer_seat = session.seat

    last = after_seq
    async with events.subscribe(game_id) as live:
        for envelope in await events.range(game_id, after_seq):
            if is_visible(events.audience_for(game_id, envelope["seq"]), viewer_seat):
                await websocket.send_json(envelope)
            last = envelope["seq"]
        try:
            async for envelope in live:
                if envelope["seq"] > last:
                    last = envelope["seq"]
                    if is_visible(events.audience_for(game_id, envelope["seq"]), viewer_seat):
                        await websocket.send_json(envelope)
        except WebSocketDisconnect:
            pass
