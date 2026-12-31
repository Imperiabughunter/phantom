"""Application event publishing — sends real-time updates to connected WebSocket clients."""
from __future__ import annotations

import asyncio
import json
import logging
from typing import Any

from app.core.redis import get_redis
from app.core.websocket_manager import ws_manager

logger = logging.getLogger("phantom.events")
CHANNEL = "phantom:events"


async def publish(org_id: str, event_type: str, data: dict[str, Any]) -> None:
    """Publish an event to all WebSocket clients for an organisation.

    Goes through Redis, because the worker is another process than the one the clients are connected to.
    Failures are silently ignored so they never abort the main operation.
    """
    try:
        message = json.dumps([org_id, event_type, data], default=str)
        await asyncio.wait_for(get_redis().publish(CHANNEL, message), 0.5)
    except Exception:
        try:
            await ws_manager.send_to_org(org_id, event_type, data)
        except Exception:
            pass


async def forward_events() -> None:
    """Runs in the API process: hands what was published to the WebSocket clients."""
    while True:
        try:
            async with get_redis().pubsub() as pubsub:
                await pubsub.subscribe(CHANNEL)
                async for message in pubsub.listen():
                    if message["type"] == "message":
                        await ws_manager.send_to_org(*json.loads(message["data"]))
        except Exception as exc:
            logger.warning("Live updates interrupted, trying again: %s", exc)
        await asyncio.sleep(2)


def publish_nowait(org_id: str, event_type: str, data: dict[str, Any]) -> None:
    """Fire-and-forget wrapper for use from synchronous contexts."""
    try:
        loop = asyncio.get_event_loop()
        if loop.is_running():
            asyncio.ensure_future(publish(org_id, event_type, data))
    except Exception:
        pass
