"""Pytest configuration and fixtures for PHANTOM backend tests.

Uses SQLite in-memory with JSON columns (not JSONB) for portability.
The JSONB columns in models are replaced by JSON for the test database via
SQLAlchemy's render_as_batch + type override at engine level.
"""
from __future__ import annotations

import pytest
import pytest_asyncio
from httpx import AsyncClient, ASGITransport
from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy import JSON

from app.database.base import Base, get_db
from app.main import app

# SQLite in-memory — replace JSONB with JSON for test compatibility
TEST_DB_URL = "sqlite+aiosqlite:///:memory:"

test_engine = create_async_engine(
    TEST_DB_URL,
    echo=False,
    connect_args={"check_same_thread": False},
)
TestSessionLocal = async_sessionmaker(
    bind=test_engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
    autocommit=False,
)

# Patch JSONB -> JSON for SQLite
import sqlalchemy.dialects.postgresql as pg_dialect
_original_jsonb_visit = None

def _patch_jsonb():
    """Make JSONB render as JSON for SQLite test database."""
    from sqlalchemy.dialects import sqlite
    from sqlalchemy import types

    class JSONBCompat(types.TypeDecorator):
        impl = types.JSON
        cache_ok = True

    # Replace JSONB compile for sqlite
    from sqlalchemy.dialects.sqlite.base import SQLiteTypeCompiler
    if not hasattr(SQLiteTypeCompiler, '_phantom_patched'):
        original_visit_JSONB = getattr(SQLiteTypeCompiler, 'visit_JSONB', None)
        def visit_JSONB(self, type_, **kw):
            return 'JSON'
        SQLiteTypeCompiler.visit_JSONB = visit_JSONB
        SQLiteTypeCompiler._phantom_patched = True

_patch_jsonb()


async def _override_get_db():
    async with TestSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


@pytest.fixture(scope="session")
def event_loop_policy():
    """Use default asyncio event loop policy for the test session."""
    import asyncio
    return asyncio.DefaultEventLoopPolicy()


@pytest_asyncio.fixture(scope="function")
async def db_session():
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async with TestSessionLocal() as session:
        yield session
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


@pytest_asyncio.fixture(scope="function")
async def client(db_session):
    app.dependency_overrides[get_db] = lambda: db_session

    # Also seed system detection rules for the test org when needed
    async def override_db():
        yield db_session

    app.dependency_overrides[get_db] = override_db

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as c:
        yield c
    app.dependency_overrides.clear()


@pytest_asyncio.fixture
async def registered_user(client):
    resp = await client.post("/api/v1/auth/register", json={
        "email": "test@example.com",
        "password": "TestPass123!",
        "full_name": "Test User",
    })
    assert resp.status_code == 201, resp.text
    return resp.json()


@pytest_asyncio.fixture
async def auth_headers(client, registered_user):
    resp = await client.post("/api/v1/auth/login", json={
        "email": "test@example.com",
        "password": "TestPass123!",
    })
    assert resp.status_code == 200, resp.text
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest_asyncio.fixture
async def org_and_headers(client, auth_headers):
    resp = await client.post("/api/v1/organisations", json={
        "name": "Test Org",
        "slug": "test-org",
    }, headers=auth_headers)
    assert resp.status_code == 201, resp.text
    org = resp.json()
    org_headers = {**auth_headers, "X-Organisation-Id": org["id"]}
    return org, org_headers


@pytest_asyncio.fixture
async def app_and_key(client, org_and_headers):
    org, org_headers = org_and_headers
    resp = await client.post("/api/v1/applications", json={
        "name": "Test App",
        "environment": "production",
    }, headers=org_headers)
    assert resp.status_code == 201, resp.text
    application = resp.json()

    resp = await client.post("/api/v1/api-keys", json={
        "name": "Test Key",
        "application_id": application["id"],
        "permissions": ["*"],
    }, headers=org_headers)
    assert resp.status_code == 201, resp.text
    key_data = resp.json()
    api_key = key_data["plaintext_key"]
    return application, api_key, org, org_headers
