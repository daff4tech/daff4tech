import asyncio
import json
from collections import defaultdict
from typing import Any, Dict, List, Set

from fastapi import WebSocket


class EventBus:
    def __init__(self) -> None:
        self._ws_clients: Dict[str, Set[WebSocket]] = defaultdict(set)
        self._sse_queues: Dict[str, Set[asyncio.Queue]] = defaultdict(set)

    def subscribe_sse(self, project_id: str) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue(maxsize=200)
        self._sse_queues[project_id].add(q)
        return q

    def unsubscribe_sse(self, project_id: str, q: asyncio.Queue) -> None:
        self._sse_queues[project_id].discard(q)

    async def connect_ws(self, project_id: str, ws: WebSocket) -> None:
        await ws.accept()
        self._ws_clients[project_id].add(ws)

    def disconnect_ws(self, project_id: str, ws: WebSocket) -> None:
        self._ws_clients[project_id].discard(ws)

    async def publish(self, project_id: str, event_type: str, payload: Dict[str, Any]) -> None:
        message = {"type": event_type, "project_id": project_id, "data": payload}
        text = json.dumps(message, ensure_ascii=False)

        dead_ws: List[WebSocket] = []
        for ws in list(self._ws_clients[project_id]):
            try:
                await ws.send_text(text)
            except Exception:
                dead_ws.append(ws)
        for ws in dead_ws:
            self.disconnect_ws(project_id, ws)

        for q in list(self._sse_queues[project_id]):
            try:
                q.put_nowait(message)
            except asyncio.QueueFull:
                pass


event_bus = EventBus()
