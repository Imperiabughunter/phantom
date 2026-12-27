"""WebSocket connection manager — tenant-isolated real-time updates."""
from __future__ import annotations

import asyncio
import json
from datetime import datetime, timezone
from typing import Any

from fastapi import WebSocket


class ConnectionManager:
    """Manages WebSocket connections, grouped by organisation_id."""

    def __init__(self):
        # org_id -> list of active WebSocket connections
        self._connections: dict[str, list[WebSocket]] = {}

    async def connect(self, websocket: WebSocket, org_id: str) -> None:
        await websocket.accept()
        if org_id not in self._connections:
            self._connections[org_id] = []
        self._connections[org_id].append(websocket)

    def disconnect(self, websocket: WebSocket, org_id: str) -> None:
        conns = self._connections.get(org_id, [])
        if websocket in conns:
            conns.remove(websocket)
        if not conns:
            self._connections.pop(org_id, None)

    async def send_to_org(self, org_id: str, event_type: str, data: Any) -> None:
        """Broadcast a message to all connections for an organisation."""
        message = json.dumps({
            "type": event_type,
            "data": data,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        })
        dead: list[WebSocket] = []
        for ws in self._connections.get(org_id, []):
            try:
                await ws.send_text(message)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.disconnect(ws, org_id)

    async def broadcast(self, event_type: str, data: Any) -> None:
        """Broadcast to all connected clients (all organisations)."""
        for org_id in list(self._connections.keys()):
            await self.send_to_org(org_id, event_type, data)

    def connection_count(self, org_id: str | None = None) -> int:
        if org_id:
            return len(self._connections.get(org_id, []))
        return sum(len(v) for v in self._connections.values())


# Singleton instance used across the application
ws_manager = ConnectionManager()
