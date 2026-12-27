"""WebSocket endpoint — authenticated real-time updates per organisation."""
from __future__ import annotations

import asyncio

from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect

from app.core.websocket_manager import ws_manager
from app.core.security import decode_token
from app.core.config import settings

router = APIRouter(tags=["websocket"])

PING_INTERVAL = 25  # seconds


async def _authenticate_ws(token: str | None, api_key: str | None) -> str | None:
    """Return org_id if authentication succeeds, else None."""
    if token:
        try:
            from jose import JWTError
            payload = decode_token(token)
            if payload.get("type") != "access":
                return None
            user_id = payload.get("sub")
            if not user_id:
                return None

            # Lazy DB lookup
            from app.database.base import AsyncSessionLocal
            from app.models.core import OrganisationMembership
            from sqlalchemy import select

            async with AsyncSessionLocal() as db:
                result = await db.execute(
                    select(OrganisationMembership)
                    .where(OrganisationMembership.user_id == user_id)
                    .limit(1)
                )
                membership = result.scalar_one_or_none()
                return membership.organisation_id if membership else None
        except Exception:
            return None

    if api_key:
        try:
            import hashlib
            key_hash = hashlib.sha256(api_key.encode()).hexdigest()

            from app.database.base import AsyncSessionLocal
            from app.models.core import APIKey
            from sqlalchemy import select

            async with AsyncSessionLocal() as db:
                result = await db.execute(
                    select(APIKey).where(
                        APIKey.key_hash == key_hash,
                        APIKey.is_active == True,
                    )
                )
                key = result.scalar_one_or_none()
                return key.organisation_id if key else None
        except Exception:
            return None

    return None


@router.websocket("/ws/updates")
async def websocket_updates(
    websocket: WebSocket,
    token: str | None = Query(default=None),
    api_key: str | None = Query(default=None, alias="api_key"),
    org_id: str | None = Query(default=None),
):
    """
    Authenticated WebSocket endpoint for real-time PHANTOM updates.

    Connect with:
      ws://host/ws/updates?token=<bearer_token>
      ws://host/ws/updates?api_key=<api_key>

    Messages are JSON objects:
      { "type": "<event_type>", "data": {...}, "timestamp": "<iso>" }

    Event types:
      - incident.created
      - incident.updated
      - event.ingested
      - environment.status_changed
      - analysis_job.completed
      - investigation.updated
      - response.action_updated
      - system.health_changed
      - ping
    """
    resolved_org = await _authenticate_ws(token, api_key)
    if not resolved_org:
        await websocket.close(code=4001, reason="Unauthenticated")
        return

    await ws_manager.connect(websocket, resolved_org)
    try:
        # Send initial connection confirmation
        await websocket.send_json({
            "type": "connected",
            "data": {"org_id": resolved_org, "message": "PHANTOM real-time updates connected."},
        })

        # Keep-alive ping loop
        async def ping_loop():
            while True:
                await asyncio.sleep(PING_INTERVAL)
                try:
                    await websocket.send_json({"type": "ping", "data": {}})
                except Exception:
                    break

        ping_task = asyncio.create_task(ping_loop())

        try:
            while True:
                # Listen for client messages (pong responses, etc.)
                data = await websocket.receive_text()
                # Clients may send {"type": "pong"} — no action needed
        except WebSocketDisconnect:
            pass
        finally:
            ping_task.cancel()
    finally:
        ws_manager.disconnect(websocket, resolved_org)
