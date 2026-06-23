from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect

router = APIRouter()


@router.websocket("/ws/games/{game_id}")
async def watch_game(websocket: WebSocket, game_id: str, after_seq: int = Query(0, ge=0)) -> None:
    repo = websocket.app.state.repo
    events = websocket.app.state.events

    await websocket.accept()
    if await repo.get(game_id) is None:
        await websocket.close(code=4404)
        return

    last = after_seq
    async with events.subscribe(game_id) as live:
        for envelope in await events.range(game_id, after_seq):
            await websocket.send_json(envelope)
            last = envelope["seq"]
        try:
            async for envelope in live:
                if envelope["seq"] > last:
                    await websocket.send_json(envelope)
                    last = envelope["seq"]
        except WebSocketDisconnect:
            pass
