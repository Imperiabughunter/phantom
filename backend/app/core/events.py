"""Application event publishing — sends real-time updates to connected WebSocket clients."""
from __future__ import annotations

import asyncio
from typing import Any

from app.core.websocket_manager import ws_manager


async def publish(org_id: str, event_type: str, data: dict[str, Any]) -> None:
    """Publish an event to all WebSocket clients for an organisation.

    Non-blocking: failures are silently ignored so they never abort the main operation.
    """
    try:
        await ws_manager.send_to_org(org_id, event_type, data)
    except Exception:
        pass


def publish_nowait(org_id: str, event_type: str, data: dict[str, Any]) -> None:
    """Fire-and-forget wrapper for use from synchronous contexts."""
    try:
        loop = asyncio.get_event_loop()
        if loop.is_running():
            asyncio.ensure_future(publish(org_id, event_type, data))
    except Exception:
        pass
