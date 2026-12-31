"""Decides which requests go to a decoy, and takes them there.

/check and /decoy serve the nginx in front of an application (gateway/default.conf.template).
/probe only answers what would be decided, for applications that divert by themselves.

Closed-circuit guarantee
------------------------
Rule 4 of the brief: a diverted attacker must NEVER reach production because PHANTOM is
slow or down.  We handle this in two layers:

  1. nginx: gateway/default.conf.template caches a 403 keyed on (address, application)
     and serves it stale (up to DECOY_SESSION_IDLE_MINUTES) when PHANTOM is unreachable.
     Unknown visitors still go to production when PHANTOM is down.

  2. /check (here): on each successful divert decision we write a Redis key
     ``divert:{org_id}:{app_id}:{source_ip}`` that expires after DECOY_SESSION_IDLE_MINUTES
     minutes (read from settings at call time).  When PHANTOM IS reachable but the DB is
     slow, /check can answer 403 faster than querying the DB.  This is a defence-in-depth
     layer; the nginx cache is the primary guarantee.

     The key is set only after a session is committed to the DB, so the first request
     from a new address always goes through the full DB path.

Remaining limit: an attacker who changes IP address looks new until something scores them
again.  NAT groups mean everyone behind the same address is diverted together.
"""
from __future__ import annotations

import http.client
import io
import ipaddress
import json
import logging
import re
from urllib.parse import parse_qsl, unquote

from fastapi import APIRouter, BackgroundTasks, Depends, Header, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import AuthContext, get_auth_context
from app.core.config import settings
from app.core.redis import get_redis
from app.database.base import get_db
from app.models.ghost import DecoyEnvironment, DecoyProfile
from app.core.exceptions import InfrastructureError
from app.modules.nerve.provider import get_provider
from app.services import ghost
from app.services.sentinel import source_risk

logger = logging.getLogger("phantom.gateway")

router = APIRouter(prefix="/api/v1/gateway", tags=["gateway"])


def _divert_ttl() -> int:
    """Redis TTL for divert keys — always matches the live DECOY_SESSION_IDLE_MINUTES value."""
    return settings.DECOY_SESSION_IDLE_MINUTES * 60


def _divert_key(org_id: str, app_id: str, source_ip: str) -> str:
    return f"divert:{org_id}:{app_id}:{source_ip}"


async def _mark_diverted(org_id: str, app_id: str, source_ip: str) -> None:
    """Record in Redis that this address is diverted.  Best-effort — never raises."""
    try:
        await get_redis().setex(_divert_key(org_id, app_id, source_ip), _divert_ttl(), "1")
    except Exception:
        pass


async def _is_diverted_cached(org_id: str, app_id: str, source_ip: str) -> bool:
    """True when Redis says this address was diverted recently."""
    try:
        return bool(await get_redis().get(_divert_key(org_id, app_id, source_ip)))
    except Exception:
        return False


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
    local_gateway: bool = True


@router.post("/probe", response_model=GatewayProbeResponse)
async def probe_routing(
    data: GatewayProbeRequest,
    request: Request,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    """Evaluate the routing decision for a request using real HTTP request data."""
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


# ── nginx gateway endpoints ────────────────────────────────────────────────────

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


_refilling: set[str] = set()


async def _refill_pool(open_db, env_id: str) -> None:
    """Tops the fork pool up after /check has answered, on a database session of its own."""
    if env_id in _refilling:
        return
    _refilling.add(env_id)
    try:
        async for db in open_db():
            env = await db.get(DecoyEnvironment, env_id)
            if env and env.status == "running":
                await ghost.fill_fork_pool(db, env, await db.get(DecoyProfile, env.profile_id))
    except Exception:
        logger.exception("Pool refill failed for env %s", env_id)
    finally:
        _refilling.discard(env_id)


@router.get("/check", include_in_schema=False)
async def check(
    request: Request,
    background: BackgroundTasks,
    x_real_ip: str | None = Header(default=None),
    x_original_uri: str = Header(default="/"),
    x_phantom_application: str = Header(default=""),
    user_agent: str | None = Header(default=None),
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
):
    """nginx auth_request endpoint: 204 → production, 403 → decoy.

    Rule 5: never create or capture a machine inside /check.
    Rule 4: diverted addresses stay out of production even if PHANTOM is slow.
    """
    await db.commit()  # release the API key row early
    org_id = ctx.organisation.id
    source_ip = _address(x_real_ip)

    if not source_ip:
        return Response(status_code=204)

    # Fast path: Redis cache says this address is already diverted.
    if await _is_diverted_cached(org_id, x_phantom_application, source_ip):
        return Response(status_code=403)

    # Slow path: DB lookup.
    if not await ghost.active_session(db, org_id, source_ip, "http", app_id=x_phantom_application):
        risk = await source_risk(db, org_id, x_phantom_application, source_ip, unquote(x_original_uri))
        _, env = await ghost.find_decoy(db, org_id, x_phantom_application, source_ip, risk)
        if not env or not ghost.http_port(env):
            return Response(status_code=204)
        await ghost.open_session(db, env, source_ip, "http", user_agent, x_phantom_application,
                                   refill_pool=False)
        # Commit before answering: the decoy request arrives immediately after.
        await db.commit()
        # Write to Redis so the nginx stale cache has a companion server-side record.
        await _mark_diverted(org_id, x_phantom_application, source_ip)
        if settings.PHANTOM_DECOY_FORK:
            # Rule 5: the replacement machine is made after the answer, never during it.
            open_db = request.app.dependency_overrides.get(get_db, get_db)
            background.add_task(_refill_pool, open_db, env.id)

    return Response(status_code=403)


def _hide(value):
    if isinstance(value, dict):
        return {k: "[hidden]" if SECRET_FIELD.search(k) else _hide(v) for k, v in value.items()}
    return [_hide(v) for v in value] if isinstance(value, list) else value


def _redacted(body: bytes, content_type: str) -> tuple[str | None, bool]:
    """What was posted, stripped of secrets, and whether it was a login."""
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
    return kept or None, isinstance(fields, dict) and any(
        re.search("pass|pwd", k, re.IGNORECASE) for k in fields
    )


class _Answer(io.BytesIO):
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
    """Takes a diverted request to the decoy, brings back its answer and records both.

    When the session owns a fork (PHANTOM_DECOY_FORK on), the exchange goes to the
    fork's private machine.  Otherwise it uses the shared environment machine — the
    same behaviour as before the flag existed.
    """
    await db.commit()  # release the API key row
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
    path = x_original_uri if re.fullmatch(r"/[\x21-\x7e]*", x_original_uri) else "/"
    headers = {
        "Host": x_original_host, "User-Agent": user_agent, "Content-Type": content_type,
        "Content-Length": str(len(body)), "Connection": "close",
        "Cookie": m.group(1) if (m := DECOY_COOKIE.search(cookie)) else "",
        "Authorization": x_original_authorization if DECOY_TOKEN.fullmatch(x_original_authorization) else "",
    }
    head = f"{method} {path} HTTP/1.0\r\n" + "".join(f"{k}: {v}\r\n" for k, v in headers.items() if v)

    # Route to the session's private fork if one is attached; otherwise the shared machine.
    target_machine_id = ghost.fork_machine_id(session) or env.provider_resource_id
    target_port = ghost.http_port(env)

    if too_big or not target_machine_id or not target_port:
        answer = Response("Request Entity Too Large" if too_big else "Bad Gateway",
                          413 if too_big else 502, media_type="text/plain")
    else:
        try:
            raw = await get_provider().exchange(
                target_machine_id, target_port,
                head.encode("latin-1", "replace") + b"\r\n" + body,
            )
            said = http.client.HTTPResponse(_Answer(raw), method=method)
            said.begin()
            answer = Response(said.read(), said.status, {
                name: value for name in ("Content-Type", "Location", "Set-Cookie")
                if (value := said.getheader(name))
                and (name != "Set-Cookie" or value.startswith("adm_sid="))
            })
        except (InfrastructureError, http.client.HTTPException, OSError, ValueError) as exc:
            logger.warning("Decoy %s (machine %s) gave no usable answer: %s",
                           env.id, target_machine_id, exc)
            answer = Response("Bad Gateway", 502, media_type="text/plain")

    posted, is_login = _redacted(body[:MAX_BODY], content_type)
    await ghost.record_activity(db, session, "login_attempt" if is_login else "http_request", {
        "method": x_original_method,
        "path": SECRET_QUERY.sub(r"\1[hidden]", x_original_uri),
        "status": answer.status_code,
        "user_agent": user_agent or None,
        "body": posted,
    })
    return answer
