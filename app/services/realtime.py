import asyncio
import json
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any, Optional


class RealtimeEventBus:
    """In-memory pub/sub event bus powering Server-Sent Events (SSE) in real time."""

    def __init__(self) -> None:
        self._student_queues: dict[int, set[asyncio.Queue]] = defaultdict(set)
        self._admin_queues: set[asyncio.Queue] = set()
        self._public_queues: set[asyncio.Queue] = set()
        self._loop: Optional[asyncio.AbstractEventLoop] = None

    def bind_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop

    def subscribe(self, role: Optional[str], user_id: Optional[int]) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue(maxsize=100)
        if role == "student" and user_id is not None:
            self._student_queues[user_id].add(q)
        elif role == "admin":
            self._admin_queues.add(q)
        self._public_queues.add(q)
        return q

    def unsubscribe(self, role: Optional[str], user_id: Optional[int], q: asyncio.Queue) -> None:
        if role == "student" and user_id is not None:
            self._student_queues[user_id].discard(q)
        elif role == "admin":
            self._admin_queues.discard(q)
        self._public_queues.discard(q)

    def _enqueue_nowait(self, q: asyncio.Queue, payload: str) -> None:
        if q.full():
            try:
                q.get_nowait()
            except asyncio.QueueEmpty:
                pass
        try:
            q.put_nowait(payload)
        except asyncio.QueueFull:
            pass

    def publish(
        self,
        event_type: str,
        data: dict[str, Any],
        target_role: str = "all",
        student_id: Optional[int] = None,
    ) -> None:
        message = json.dumps(
            {
                "type": event_type,
                "data": data,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
        )

        def _dispatch() -> None:
            if target_role == "all":
                for q in list(self._public_queues):
                    self._enqueue_nowait(q, message)
            elif target_role == "admin":
                for q in list(self._admin_queues):
                    self._enqueue_nowait(q, message)
            elif target_role == "student" and student_id is not None:
                for q in list(self._student_queues.get(student_id, set())):
                    self._enqueue_nowait(q, message)

        try:
            running_loop = asyncio.get_running_loop()
            running_loop.call_soon(_dispatch)
        except RuntimeError:
            if self._loop and not self._loop.is_closed():
                self._loop.call_soon_threadsafe(_dispatch)


event_bus = RealtimeEventBus()
