import asyncio
import json
from typing import Optional
from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse

from app.security import get_optional_auth
from app.services.realtime import event_bus

router = APIRouter(prefix="/api/events", tags=["Real-Time SSE"])


@router.get("/stream")
async def stream_events(
    request: Request,
    auth: Optional[dict] = Depends(get_optional_auth),
):
    """Server-Sent Events endpoint pushing live updates to connected portals."""
    event_bus.bind_loop(asyncio.get_running_loop())
    role = auth["role"] if auth else "public"
    user_id = auth["user"].id if auth else None
    queue = event_bus.subscribe(role, user_id)

    async def event_generator():
        try:
            hello = json.dumps({"type": "connected", "data": {"role": role}})
            yield f"data: {hello}\n\n"
            while True:
                if await request.is_disconnected():
                    break
                try:
                    payload = await asyncio.wait_for(queue.get(), timeout=20.0)
                    yield f"data: {payload}\n\n"
                except asyncio.TimeoutError:
                    yield ": keep-alive\n\n"
        finally:
            event_bus.unsubscribe(role, user_id, queue)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
