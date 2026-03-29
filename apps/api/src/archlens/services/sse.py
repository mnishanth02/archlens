"""SSE in-process event bus and message formatting for scan progress streaming."""
from __future__ import annotations

import asyncio
import json
from typing import Any


class ScanEventBus:
    """
    In-process fan-out: each scan_id maps to a list of asyncio.Queue subscribers.
    The SSE route subscribes a queue; a background DB polling task publishes changes.
    """

    def __init__(self) -> None:
        self._subscribers: dict[str, list[asyncio.Queue[dict[str, Any]]]] = {}

    def subscribe(self, scan_id: str) -> asyncio.Queue[dict[str, Any]]:
        """Create and register a new subscriber queue. maxsize=200 protects memory."""
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=200)
        self._subscribers.setdefault(scan_id, []).append(queue)
        return queue

    def unsubscribe(self, scan_id: str, queue: asyncio.Queue[dict[str, Any]]) -> None:
        buckets = self._subscribers.get(scan_id, [])
        try:
            buckets.remove(queue)
        except ValueError:
            pass
        if not buckets:
            self._subscribers.pop(scan_id, None)

    def publish(self, scan_id: str, event_type: str, data: dict[str, Any]) -> None:
        """Fire-and-forget fan-out. Drops messages to slow/full queues silently."""
        for queue in list(self._subscribers.get(scan_id, [])):
            msg: dict[str, Any] = {"event": event_type, "data": data}
            try:
                queue.put_nowait(msg)
            except asyncio.QueueFull:
                pass  # slow consumer — message dropped; client will catch up on next poll

    def has_subscribers(self, scan_id: str) -> bool:
        return bool(self._subscribers.get(scan_id))


# Module-level singleton used by the API process (routes + DB poll task)
scan_event_bus = ScanEventBus()


def format_sse_message(event_type: str, data: dict[str, Any]) -> str:
    """Format a single SSE message frame."""
    payload = json.dumps(data)
    return f"event: {event_type}\ndata: {payload}\n\n"


def format_sse_heartbeat() -> str:
    return ": heartbeat\n\n"


def format_sse_error(message: str) -> str:
    return f"event: error\ndata: {json.dumps({'message': message})}\n\n"
