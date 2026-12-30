from __future__ import annotations

from collections import defaultdict
import asyncio
import datetime
from typing import Any, Dict, List, Optional, Set

from fastapi import WebSocket


class ConnectionManager:
    """Thread-safe / async-safe WebSocket connection hub supporting multiple concurrent clients."""

    def __init__(self) -> None:
        self._connections: Set[WebSocket] = set()
        self._complaint_connections: Dict[str, Set[WebSocket]] = defaultdict(set)
        self._lock = asyncio.Lock()
        self._loop: Optional[asyncio.AbstractEventLoop] = None

    def set_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop

    @property
    def active_count(self) -> int:
        return len(self._connections)

    async def connect(self, websocket: WebSocket) -> None:
        await websocket.accept()
        async with self._lock:
            self._connections.add(websocket)

    async def disconnect(self, websocket: WebSocket) -> None:
        async with self._lock:
            self._connections.discard(websocket)

    async def connect_complaint(self, websocket: WebSocket, complaint_ref: str) -> None:
        key = complaint_ref.strip().upper()
        await websocket.accept()
        async with self._lock:
            self._complaint_connections[key].add(websocket)

    async def disconnect_complaint(self, websocket: WebSocket, complaint_ref: str) -> None:
        key = complaint_ref.strip().upper()
        async with self._lock:
            conns = self._complaint_connections.get(key)
            if conns is not None:
                conns.discard(websocket)
                if not conns:
                    self._complaint_connections.pop(key, None)

    async def send_personal(self, websocket: WebSocket, event_type: str, data: Any, is_simulated: bool = False) -> None:
        payload = {
            "type": event_type,
            "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "is_simulated": is_simulated,
            "data": data,
        }
        await websocket.send_json(payload)

    async def broadcast(self, event_type: str, data: Any, is_simulated: bool = False) -> int:
        async with self._lock:
            targets: List[WebSocket] = list(self._connections)

        if not targets:
            return 0

        payload = {
            "type": event_type,
            "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "is_simulated": is_simulated,
            "data": data,
        }

        delivered = 0
        stale: List[WebSocket] = []
        for ws in targets:
            try:
                await ws.send_json(payload)
                delivered += 1
            except Exception:
                stale.append(ws)

        if stale:
            async with self._lock:
                for ws in stale:
                    self._connections.discard(ws)

        return delivered

    def broadcast_from_sync(self, event_type: str, data: Any, is_simulated: bool = False) -> None:
        """
        Safely schedule a WebSocket broadcast from synchronous FastAPI route handlers
        running in AnyIO worker threads. No-op when no event loop or clients are active.
        """
        if not self._connections or self._loop is None or self._loop.is_closed():
            return
        try:
            running = asyncio.get_running_loop()
            if running is self._loop:
                self._loop.create_task(self.broadcast(event_type, data, is_simulated=is_simulated))
                return
        except RuntimeError:
            pass

        try:
            asyncio.run_coroutine_threadsafe(
                self.broadcast(event_type, data, is_simulated=is_simulated),
                self._loop,
            )
        except Exception:
            pass

    async def broadcast_complaint(
        self, complaint_ref: str, event_type: str, data: Any, is_simulated: bool = False
    ) -> int:
        key = complaint_ref.strip().upper()
        async with self._lock:
            targets: List[WebSocket] = list(self._complaint_connections.get(key) or ())

        if not targets:
            return 0

        payload = {
            "type": event_type,
            "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "is_simulated": is_simulated,
            "data": data,
        }

        delivered = 0
        stale: List[WebSocket] = []
        for ws in targets:
            try:
                await ws.send_json(payload)
                delivered += 1
            except Exception:
                stale.append(ws)

        if stale:
            async with self._lock:
                conns = self._complaint_connections.get(key)
                if conns is not None:
                    for ws in stale:
                        conns.discard(ws)
                    if not conns:
                        self._complaint_connections.pop(key, None)

        return delivered

    def broadcast_complaint_from_sync(
        self, complaint_ref: str, event_type: str, data: Any, is_simulated: bool = False
    ) -> None:
        key = complaint_ref.strip().upper()
        if not self._complaint_connections.get(key) or self._loop is None or self._loop.is_closed():
            return
        try:
            running = asyncio.get_running_loop()
            if running is self._loop:
                self._loop.create_task(
                    self.broadcast_complaint(key, event_type, data, is_simulated=is_simulated)
                )
                return
        except RuntimeError:
            pass

        try:
            asyncio.run_coroutine_threadsafe(
                self.broadcast_complaint(key, event_type, data, is_simulated=is_simulated),
                self._loop,
            )
        except Exception:
            pass


ws_manager = ConnectionManager()
