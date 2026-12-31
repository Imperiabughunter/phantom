"""PHANTOM FastAPI application entry point."""
from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware

from app.core.config import settings
from app.core.exceptions import (
    PhantomException, generic_exception_handler, phantom_exception_handler,
)
from app.core.logging import configure_logging, get_logger
from app.api import (
    core_routes, sentinel_routes, ghost_routes, parallel_routes,
    detective_routes, trace_routes, vault_routes, intelligence_routes,
    nerve_routes, gateway_routes, overview_routes,
)
from app.api.ws_routes import router as ws_router
from app.api.beacon_routes import mgmt_router as beacon_mgmt_router, public_router as beacon_public_router

logger = get_logger("phantom.main")


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging()
    from app.modules.nerve.provider import get_provider
    provider = get_provider()
    logger.info(
        "PHANTOM starting",
        extra={
            "env": settings.APP_ENV,
            "infra_provider": provider.name,
            "infra_mock": provider.is_simulated,
            "ai_provider": settings.AI_PROVIDER,
        },
    )
    provider_note = " [MOCK — no real microVMs]" if provider.is_simulated else ""
    print(
        f"PHANTOM backend starting | env={settings.APP_ENV} | "
        f"infra_provider={provider.name}{provider_note} | ai={settings.AI_PROVIDER}"
    )
    from app.core.events import forward_events
    forwarding = asyncio.create_task(forward_events())
    yield
    forwarding.cancel()
    from app.core.redis import close_redis
    await close_redis()
    logger.info("PHANTOM shutdown complete")


app = FastAPI(
    title="PHANTOM API",
    description=(
        "API-first adaptive cyber deception and threat intelligence platform. "
        "Set PHANTOM_INFRA_PROVIDER=virtax and configure VIRTAX_API to connect to a real "
        "Virtax microVM cluster. When PHANTOM_INFRA_PROVIDER=mock (the default), the mock "
        "provider handles infrastructure requests in-process without creating real microVMs."
    ),
    version=settings.APP_VERSION,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.add_middleware(GZipMiddleware, minimum_size=1024)


@app.middleware("http")
async def security_headers(request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Powered-By"] = "PHANTOM"
    return response


app.add_exception_handler(PhantomException, phantom_exception_handler)
app.add_exception_handler(Exception, generic_exception_handler)


@app.get("/api/v1/health", tags=["health"])
async def health():
    return {"status": "ok", "service": "PHANTOM", "version": settings.APP_VERSION}


# Register routers
app.include_router(core_routes.router)
app.include_router(overview_routes.router)
app.include_router(sentinel_routes.router)
app.include_router(ghost_routes.router)
app.include_router(gateway_routes.router)
app.include_router(parallel_routes.router)
app.include_router(detective_routes.router)
app.include_router(trace_routes.router)
app.include_router(vault_routes.router)
app.include_router(intelligence_routes.router)
app.include_router(nerve_routes.router)
app.include_router(ws_router)
app.include_router(beacon_mgmt_router)
app.include_router(beacon_public_router)
