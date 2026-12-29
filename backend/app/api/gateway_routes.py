"""Decides which requests go to a decoy, and takes them there.

/check and /decoy serve the nginx in front of an application (gateway/default.conf.template).
/probe only answers what would be decided, for applications that divert by themselves.
"""
from __future__ import annotations

import http.client
import io
import ipaddress
import json
import logging
import re
from urllib.parse import parse_qsl, unquote

from fastapi import APIRouter, Depends, Header, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import AuthContext, get_auth_context
from app.database.base import get_db
from app.core.exceptions import InfrastructureError
from app.modules.nerve.provider import get_provider
from app.services import ghost
from app.services.sentinel import source_risk

logger = logging.getLogger("phantom.gateway")

router = APIRouter(prefix="/api/v1/gateway", tags=["gateway"])


class GatewayProbeRequest(BaseModel):
    application_id: str
    source_ip: str | None = None
    risk_score: float = Field(default=0.0, ge=0.0, le=1.0)
    path: str = "/"
    user_agent: str | None = None


class GatewayProbeResponse(BaseModel):
    decision: str  # routed_to_production | routed_to_decoy
    decoy_environment_id: str | None = None
    reason: str
    local_gateway: bool = True  # This endpoint is a local test gateway, not a live production ingress


@router.post("/probe", response_model=GatewayProbeResponse)
async def probe_routing(
    data: GatewayProbeRequest,
    request: Request,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    """Evaluate the routing decision for a request using real HTTP request data.

    This local gateway consults routing policies and active decoy environments.
    """
    policy, env = await ghost.find_decoy(
        db, ctx.organisation.id, data.application_id, data.source_ip, data.risk_score
    )
    if not policy:
        return GatewayProbeResponse(
            decision="routed_to_production",
            reason="No routing policy matched; request would proceed to production.",
        )
    if not env:
        return GatewayProbeResponse(
            decision="routed_to_production",
            reason="Routing policy matched but no running decoy environment is "
                   "available for the configured profile. Request proceeds to "
                   "production rather than being dropped.",
        )

    session = await ghost.open_session(
        db, env, data.source_ip or (request.client.host if request.client else "unknown"), "http",
        data.user_agent, data.application_id,
    )
    await ghost.record_activity(db, session, "http_request", {"path": data.path, "routed_by_policy": policy.id})
    return GatewayProbeResponse(
        decision="routed_to_decoy",
        decoy_environment_id=env.id,
        reason=(
            "[LOCAL GATEWAY] Routing policy matched; request is diverted to decoy "
            f"environment {env.id} before reaching production. Session {session.id} recorded."
        ),
    )


# ── The gateway in front of an application (gateway/default.conf.template) ──────

MAX_BODY = 64 * 1024
SECRET = "pass|pwd|secret|token|card|cvv|iban"
SECRET_FIELD = re.compile(SECRET, re.IGNORECASE)
SECRET_QUERY = re.compile(rf"([?&][^=&]*(?:{SECRET})[^=&]*=)[^&]*", re.IGNORECASE)
SECRET_PART = re.compile(rf'(name="[^"]*(?:{SECRET})[^"]*"\r\n\r\n)[^\r]*', re.IGNORECASE)
# Only what a decoy itself handed out goes to a decoy: never a visitor's real session.
DECOY_COOKIE = re.compile(r"(?:^|;\s*)(adm_sid=[0-9a-f]{32})(?:;|$)")
DECOY_TOKEN = re.compile(r"Bearer dk_[0-9a-f]{32}")


def _address(value: str | None) -> str | None:
    try:
        return str(ipaddress.ip_address(value or ""))
    except ValueError:
        return None


@router.get("/check", include_in_schema=False)
async def check(
    x_real_ip: str | None = Header(default=None),
    x_original_uri: str = Header(default="/"),
    x_phantom_application: str = Header(default=""),
    user_agent: str | None = Header(default=None),
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    """nginx asks this for every request (auth_request): 204 is production, 403 is the decoy."""
    await db.commit()  # lets go of the API key's row, which every request updates
    org_id, source_ip = ctx.organisation.id, _address(x_real_ip)
    if not source_ip:
        return Response(status_code=204)
    if not await ghost.active_session(db, org_id, source_ip, "http", app_id=x_phantom_application):
        risk = await source_risk(db, org_id, x_phantom_application, source_ip, unquote(x_original_uri))
        _, env = await ghost.find_decoy(db, org_id, x_phantom_application, source_ip, risk)
        if not env or not ghost.http_port(env):
            return Response(status_code=204)
        await ghost.open_session(db, env, source_ip, "http", user_agent, x_phantom_application)
        # Before the answer: the request itself follows at once and looks for this session.
        await db.commit()
    return Response(status_code=403)


def _hide(value):
    if isinstance(value, dict):
        return {k: "[hidden]" if SECRET_FIELD.search(k) else _hide(v) for k, v in value.items()}
    return [_hide(v) for v in value] if isinstance(value, list) else value


def _redacted(body: bytes, content_type: str) -> tuple[str | None, bool]:
    """What was posted, for the record, and whether it was a login. Whoever is diverted by mistake types a real
    password here, so secrets are left out."""
    text = body.decode(errors="replace")
    try:
        fields = json.loads(text)
        kept = json.dumps(_hide(fields))
    except (ValueError, RecursionError):
        if "urlencoded" in content_type:
            fields = dict(parse_qsl(text, keep_blank_values=True))
            kept = json.dumps(_hide(fields))
        else:
            fields, kept = {}, SECRET_PART.sub(r"\1[hidden]", text)
    return kept or None, isinstance(fields, dict) and any(re.search("pass|pwd", k, re.IGNORECASE) for k in fields)


class _Answer(io.BytesIO):
    """Lets http.client read an answer that is already here."""

    def makefile(self, *_):
        return self


@router.post("/decoy", include_in_schema=False)
async def decoy(
    request: Request,
    x_real_ip: str | None = Header(default=None),
    x_original_uri: str = Header(default="/"),
    x_original_method: str = Header(default="GET"),
    x_original_host: str = Header(default="localhost"),
    x_original_authorization: str = Header(default=""),
    x_phantom_application: str = Header(default=""),
    user_agent: str = Header(default=""),
    content_type: str = Header(default=""),
    cookie: str = Header(default=""),
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    """Takes a diverted request to the decoy, brings back its answer and records both."""
    await db.commit()  # lets go of the API key's row: a slow decoy must not hold up /check
    source_ip = _address(x_real_ip)
    found = source_ip and await ghost.active_session(
        db, ctx.organisation.id, source_ip, "http", app_id=x_phantom_application
    )
    if not found:
        return Response("Bad Gateway", 502, media_type="text/plain")
    session, env = found

    body = b""
    async for part in request.stream():
        body += part
        if len(body) > MAX_BODY:
            break
    too_big = len(body) > MAX_BODY

    method = x_original_method if re.fullmatch(r"[A-Z]{1,20}", x_original_method) else "GET"
    # Header values cannot hold a line break; a space would still end the request line early.
    path = x_original_uri if re.fullmatch(r"/[\x21-\x7e]*", x_original_uri) else "/"
    headers = {
        "Host": x_original_host, "User-Agent": user_agent, "Content-Type": content_type,
        "Content-Length": str(len(body)), "Connection": "close",
        "Cookie": m.group(1) if (m := DECOY_COOKIE.search(cookie)) else "",
        "Authorization": x_original_authorization if DECOY_TOKEN.fullmatch(x_original_authorization) else "",
    }
    head = f"{method} {path} HTTP/1.0\r\n" + "".join(f"{k}: {v}\r\n" for k, v in headers.items() if v)

    if too_big:
        answer = Response("Request Entity Too Large", 413, media_type="text/plain")
    else:
        try:
            raw = await get_provider().exchange(
                env.provider_resource_id, ghost.http_port(env), head.encode("latin-1", "replace") + b"\r\n" + body
            )
            said = http.client.HTTPResponse(_Answer(raw), method=method)
            said.begin()
            answer = Response(said.read(), said.status, {
                name: value for name in ("Content-Type", "Location", "Set-Cookie")
                if (value := said.getheader(name)) and (name != "Set-Cookie" or value.startswith("adm_sid="))
            })
        except (InfrastructureError, http.client.HTTPException, OSError, ValueError) as exc:
            logger.warning("Decoy %s gave no usable answer: %s", env.id, exc)
            answer = Response("Bad Gateway", 502, media_type="text/plain")

    posted, is_login = _redacted(body[:MAX_BODY], content_type)
    await ghost.record_activity(db, session, "login_attempt" if is_login else "http_request", {
        "method": x_original_method, "path": SECRET_QUERY.sub(r"\1[hidden]", x_original_uri), "status": answer.status_code,
        "user_agent": user_agent or None, "body": posted,
    })
    return answer
