"""Beacon API routes.

Two route groups:

1. /api/v1/detective/investigations/{id}/beacons — authenticated management
   (create clients, upload payloads, list hits)

2. /b/{token} — unauthenticated public beacon URL
   Serves the beacon response (pixel, JS, custom file) and records the hit.
   These URLs are what gets embedded in decoy content.
"""
from __future__ import annotations

import base64
import os
from typing import Any

from fastapi import APIRouter, Depends, File, Form, Request, Response, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import AuthContext, get_auth_context
from app.database.base import get_db
from app.services import beacon as beacon_service

# Management router (authenticated)
mgmt_router = APIRouter(prefix="/api/v1/detective", tags=["beacon-management"])

# Public beacon router (unauthenticated — token is the credential)
public_router = APIRouter(tags=["beacon"])


# ── Beacon pixel GIF (1×1 transparent) ────────────────────────────────────────

_PIXEL_GIF = base64.b64decode(
    "R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7"
)


# ── Management endpoints ───────────────────────────────────────────────────────

@mgmt_router.post("/investigations/{investigation_id}/beacons", status_code=201)
async def create_beacon_client(
    investigation_id: str,
    request: Request,
    name: str = Form(...),
    beacon_type: str = Form(default="pixel"),
    allowed_fields: str = Form(default="source_ip,user_agent"),
    consent_confirmed: bool = Form(default=False),
    consent_notes: str = Form(default=""),
    test_environment_id: str = Form(default=""),
    description: str = Form(default=""),
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    """Create a beacon client for an investigation.

    Returns the beacon token (shown once) and the beacon URL to embed.
    """
    fields = [f.strip() for f in allowed_fields.split(",") if f.strip()]
    client, token = await beacon_service.create_beacon_client(
        db,
        org_id=ctx.organisation.id,
        investigation_id=investigation_id,
        name=name,
        beacon_type=beacon_type,
        allowed_fields=fields,
        consent_confirmed=consent_confirmed,
        consent_notes=consent_notes or None,
        test_environment_id=test_environment_id or None,
        description=description or None,
        actor_id=ctx.actor_id,
        ip=request.client.host if request.client else None,
    )

    # Build the public beacon URL
    base = str(request.base_url).rstrip("/")
    beacon_url = f"{base}/b/{token}"

    return {
        "id": client.id,
        "name": client.name,
        "beacon_type": client.beacon_type,
        "beacon_token": token,
        "beacon_url": beacon_url,
        "embed_snippet": _build_snippet(beacon_url, beacon_type),
        "allowed_fields": client.allowed_fields,
        "investigation_id": client.investigation_id,
        "consent_confirmed": client.consent_confirmed,
        "created_at": client.created_at.isoformat(),
    }


@mgmt_router.post("/beacons/{client_id}/payload", status_code=200)
async def upload_custom_payload(
    client_id: str,
    file: UploadFile = File(...),
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    """Upload a custom payload file for a beacon_type=custom beacon.

    The file is served verbatim when the beacon URL is fetched.
    The developer is solely responsible for the payload content.
    """
    content = await file.read()
    mime = file.content_type or "application/octet-stream"
    client = await beacon_service.attach_custom_payload(
        db,
        org_id=ctx.organisation.id,
        client_id=client_id,
        filename=file.filename or "payload",
        content=content,
        mime_type=mime,
        actor_id=ctx.actor_id,
    )
    return {
        "id": client.id,
        "custom_payload_filename": client.custom_payload_filename,
        "custom_payload_mime": client.custom_payload_mime,
        "size_bytes": len(content),
        "message": "Payload stored. The beacon URL will now serve this file.",
    }


@mgmt_router.get("/investigations/{investigation_id}/beacons")
async def list_beacon_clients(
    investigation_id: str,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    clients = await beacon_service.list_beacon_clients(
        db, ctx.organisation.id, investigation_id
    )
    return [
        {
            "id": c.id,
            "name": c.name,
            "beacon_type": c.beacon_type,
            "is_active": c.is_active,
            "hit_count": c.hit_count,
            "last_hit_at": c.last_hit_at.isoformat() if c.last_hit_at else None,
            "allowed_fields": c.allowed_fields,
            "has_custom_payload": bool(c.custom_payload_path),
            "custom_payload_filename": c.custom_payload_filename,
            "created_at": c.created_at.isoformat(),
        }
        for c in clients
    ]


@mgmt_router.get("/investigations/{investigation_id}/beacon-hits")
async def list_beacon_hits(
    investigation_id: str,
    client_id: str | None = None,
    page: int = 1,
    page_size: int = 50,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    offset = (page - 1) * page_size
    hits, total = await beacon_service.list_beacon_hits(
        db, ctx.organisation.id, investigation_id,
        client_id=client_id,
        offset=offset, limit=page_size,
    )
    return {
        "items": [
            {
                "id": h.id,
                "beacon_client_id": h.beacon_client_id,
                "observed_source_ip": h.observed_source_ip,
                "user_agent": h.user_agent,
                "referer": h.referer,
                "accept_language": h.accept_language,
                "browser_fingerprint": h.browser_fingerprint,
                "timing": h.timing,
                "request_headers": h.request_headers,
                "received_at": h.received_at.isoformat(),
            }
            for h in hits
        ],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


# ── Public beacon serving endpoint ────────────────────────────────────────────

@public_router.get("/b/{token}")
@public_router.post("/b/{token}")
async def serve_beacon(
    token: str,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    """Public beacon URL — no auth required (token IS the credential).

    GET  — serves the beacon response (pixel, JS snippet, or custom file)
    POST — receives JS beacon fingerprint payload and records it, returns 204
    """
    from sqlalchemy import select
    from app.models.detective import BeaconClient

    result = await db.execute(
        select(BeaconClient).where(
            BeaconClient.beacon_token == token,
            BeaconClient.is_active == True,
        )
    )
    client = result.scalar_one_or_none()
    if not client:
        # Return a valid pixel regardless so the caller cannot probe for token validity
        return Response(content=_PIXEL_GIF, media_type="image/gif")

    # Extract request metadata
    source_ip = request.client.host if request.client else None
    source_port = request.client.port if request.client else None
    headers = dict(request.headers)
    user_agent = headers.get("user-agent")
    referer = headers.get("referer")
    accept_language = headers.get("accept-language")
    accept_encoding = headers.get("accept-encoding")
    dnt = headers.get("dnt")

    browser_fingerprint: dict[str, Any] = {}
    timing: dict[str, Any] = {}

    # For POST requests from the JS beacon, parse the fingerprint payload
    if request.method == "POST":
        try:
            body = await request.json()
            if "browser_fingerprint" in body:
                browser_fingerprint = body["browser_fingerprint"]
            if "timing" in body:
                timing = body["timing"]
        except Exception:
            pass

        await beacon_service.receive_beacon_hit(
            db,
            beacon_token=token,
            source_ip=source_ip,
            source_port=source_port,
            user_agent=user_agent,
            referer=referer,
            accept_language=accept_language,
            accept_encoding=accept_encoding,
            dnt=dnt,
            all_headers=headers,
            browser_fingerprint=browser_fingerprint,
            timing=timing,
        )
        return Response(status_code=204)

    # GET — record the hit and serve the appropriate response
    await beacon_service.receive_beacon_hit(
        db,
        beacon_token=token,
        source_ip=source_ip,
        source_port=source_port,
        user_agent=user_agent,
        referer=referer,
        accept_language=accept_language,
        accept_encoding=accept_encoding,
        dnt=dnt,
        all_headers=headers,
        browser_fingerprint={},
        timing={},
    )

    if client.beacon_type == "pixel":
        return Response(
            content=_PIXEL_GIF,
            media_type="image/gif",
            headers={
                "Cache-Control": "no-store, no-cache, must-revalidate",
                "Pragma": "no-cache",
            },
        )

    elif client.beacon_type == "js":
        # Serve a JS snippet that collects browser fingerprint data via standard
        # Web APIs and POSTs it back. All APIs used are standard and public.
        # This is equivalent to any analytics or error-tracking script.
        js = _build_js_beacon(token, str(request.base_url).rstrip("/"))
        return Response(
            content=js,
            media_type="application/javascript",
            headers={"Cache-Control": "no-store"},
        )

    elif client.beacon_type == "doc":
        # Serve an HTML page that immediately redirects to the pixel beacon
        # and also contains an open graph image (another beacon).
        # Used for document-based tracking — when a Word/PDF/etc. calls home,
        # it usually just fetches a URL (like a remote image in HTML email).
        html = f"""<!DOCTYPE html>
<html><head>
<meta charset="utf-8">
<meta http-equiv="refresh" content="0; url=about:blank">
<img src="{str(request.base_url).rstrip('/')}/b/{token}" width="1" height="1" style="display:none">
</head><body></body></html>"""
        return HTMLResponse(content=html)

    elif client.beacon_type == "custom":
        if client.custom_payload_path and os.path.exists(client.custom_payload_path):
            return FileResponse(
                path=client.custom_payload_path,
                media_type=client.custom_payload_mime or "application/octet-stream",
                filename=client.custom_payload_filename or "payload",
            )
        # Fallback if no payload uploaded yet
        return Response(content=_PIXEL_GIF, media_type="image/gif")

    return Response(content=_PIXEL_GIF, media_type="image/gif")


# ── Helpers ────────────────────────────────────────────────────────────────────

def _build_snippet(beacon_url: str, beacon_type: str) -> str:
    """Generate the HTML/JS snippet to embed in decoy content."""
    if beacon_type == "pixel":
        return f'<img src="{beacon_url}" width="1" height="1" style="display:none" alt="">'
    elif beacon_type == "js":
        return f'<script src="{beacon_url}" async></script>'
    elif beacon_type == "doc":
        return f'<!-- Embed as remote image in HTML email or document: {beacon_url} -->'
    elif beacon_type == "custom":
        return f'<a href="{beacon_url}">Link</a>  <!-- or use as download URL -->'
    return beacon_url


def _build_js_beacon(token: str, base_url: str) -> str:
    """Build the JavaScript beacon snippet.

    Uses only standard browser Web APIs. Collects data the browser itself
    exposes publicly. No exploits, no browser vulnerabilities, no native code.

    Collected via standard APIs:
      - Screen dimensions: screen.width/height (CSS pixels)
      - Colour depth: screen.colorDepth
      - Timezone: Intl.DateTimeFormat().resolvedOptions().timeZone
      - Language: navigator.language
      - Platform: navigator.platform (deprecated but still widely reported)
      - Hardware concurrency: navigator.hardwareConcurrency (CPU core count hint)
      - Device memory: navigator.deviceMemory (rough bucket, not exact)
      - Touch support: navigator.maxTouchPoints
      - Canvas fingerprint: draws text/shapes to a canvas and hashes the pixels
        (browser rendering differences produce distinct hashes — no exploits)
      - WebGL renderer: reads RENDERER/VENDOR strings from WebGL context
        (voluntarily exposed by the GPU driver via the browser)
      - Installed fonts: checks CSS rendering of a small set of common fonts
      - Connection type: navigator.connection.effectiveType if available
      - Timing: performance.now() (page load relative timing)
    """
    report_url = f"{base_url}/b/{token}"
    return f"""(function() {{
  'use strict';
  var fp = {{}};

  // Screen and display
  try {{
    fp.screen_width = screen.width;
    fp.screen_height = screen.height;
    fp.avail_width = screen.availWidth;
    fp.avail_height = screen.availHeight;
    fp.color_depth = screen.colorDepth;
    fp.pixel_ratio = window.devicePixelRatio || 1;
  }} catch(e) {{}}

  // Browser and OS signals
  try {{
    fp.language = navigator.language;
    fp.languages = (navigator.languages || []).slice(0, 5);
    fp.platform = navigator.platform;
    fp.hardware_concurrency = navigator.hardwareConcurrency;
    fp.device_memory = navigator.deviceMemory;
    fp.max_touch_points = navigator.maxTouchPoints;
    fp.cookie_enabled = navigator.cookieEnabled;
    fp.do_not_track = navigator.doNotTrack;
  }} catch(e) {{}}

  // Timezone
  try {{
    fp.timezone = Intl.DateTimeFormat().resolvedOptions().timeZone;
    fp.timezone_offset = new Date().getTimezoneOffset();
  }} catch(e) {{}}

  // Connection (if available)
  try {{
    if (navigator.connection) {{
      fp.connection_type = navigator.connection.effectiveType;
      fp.downlink = navigator.connection.downlink;
      fp.rtt = navigator.connection.rtt;
    }}
  }} catch(e) {{}}

  // Canvas fingerprint — standard 2D canvas API
  try {{
    var c = document.createElement('canvas');
    c.width = 200; c.height = 50;
    var ctx = c.getContext('2d');
    ctx.textBaseline = 'top';
    ctx.font = '14px Arial';
    ctx.fillStyle = '#f60';
    ctx.fillRect(125, 1, 62, 20);
    ctx.fillStyle = '#069';
    ctx.fillText('PHANTOM', 2, 15);
    ctx.fillStyle = 'rgba(102, 204, 0, 0.7)';
    ctx.fillText('PHANTOM', 4, 17);
    fp.canvas_fp = c.toDataURL().slice(-50);
  }} catch(e) {{}}

  // WebGL renderer strings — voluntarily exposed by browser
  try {{
    var gl = document.createElement('canvas').getContext('webgl');
    if (gl) {{
      var ext = gl.getExtension('WEBGL_debug_renderer_info');
      if (ext) {{
        fp.webgl_vendor = gl.getParameter(ext.UNMASKED_VENDOR_WEBGL);
        fp.webgl_renderer = gl.getParameter(ext.UNMASKED_RENDERER_WEBGL);
      }}
    }}
  }} catch(e) {{}}

  // Font detection via CSS rendering width measurement
  try {{
    var fonts = ['Arial', 'Georgia', 'Courier New', 'Times New Roman',
                 'Verdana', 'Trebuchet MS', 'Comic Sans MS'];
    var detected = [];
    var base = document.createElement('span');
    base.style.cssText = 'position:absolute;visibility:hidden;font-size:72px';
    base.innerHTML = 'mmmmmmmmmlli';
    document.body.appendChild(base);
    var bw = base.offsetWidth;
    fonts.forEach(function(font) {{
      base.style.fontFamily = font + ',monospace';
      if (base.offsetWidth !== bw) detected.push(font);
    }});
    document.body.removeChild(base);
    fp.detected_fonts = detected;
  }} catch(e) {{}}

  // Timing
  var t = {{}};
  try {{
    t.now = performance.now();
    if (performance.timing) {{
      var pt = performance.timing;
      t.navigation_start = pt.navigationStart;
      t.dom_content_loaded = pt.domContentLoadedEventEnd - pt.navigationStart;
      t.load_complete = pt.loadEventEnd - pt.navigationStart;
    }}
  }} catch(e) {{}}

  // POST fingerprint back — this request also records source IP etc.
  try {{
    var payload = JSON.stringify({{browser_fingerprint: fp, timing: t}});
    if (navigator.sendBeacon) {{
      navigator.sendBeacon("{report_url}", new Blob([payload], {{type:'application/json'}}));
    }} else {{
      var xhr = new XMLHttpRequest();
      xhr.open('POST', "{report_url}", true);
      xhr.setRequestHeader('Content-Type', 'application/json');
      xhr.send(payload);
    }}
  }} catch(e) {{}}
}})();
"""
