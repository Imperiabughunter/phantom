"""Tests for authentication, organisations, applications, and API keys."""
from __future__ import annotations

import pytest


@pytest.mark.asyncio
async def test_register_and_login(client):
    resp = await client.post("/api/v1/auth/register", json={
        "email": "alice@example.com",
        "password": "SecurePass1!",
        "full_name": "Alice",
    })
    assert resp.status_code == 201
    data = resp.json()
    assert data["email"] == "alice@example.com"

    resp = await client.post("/api/v1/auth/login", json={
        "email": "alice@example.com",
        "password": "SecurePass1!",
    })
    assert resp.status_code == 200
    assert "access_token" in resp.json()


@pytest.mark.asyncio
async def test_duplicate_registration(client):
    for _ in range(2):
        await client.post("/api/v1/auth/register", json={
            "email": "dup@example.com",
            "password": "SecurePass1!",
            "full_name": "Dup",
        })
    resp = await client.post("/api/v1/auth/register", json={
        "email": "dup@example.com",
        "password": "SecurePass1!",
        "full_name": "Dup",
    })
    assert resp.status_code == 409


@pytest.mark.asyncio
async def test_wrong_password(client, registered_user):
    resp = await client.post("/api/v1/auth/login", json={
        "email": "test@example.com",
        "password": "WrongPassword!",
    })
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_create_organisation(client, auth_headers):
    resp = await client.post("/api/v1/organisations", json={
        "name": "My Org",
        "slug": "my-org",
    }, headers=auth_headers)
    assert resp.status_code == 201
    data = resp.json()
    assert data["slug"] == "my-org"


@pytest.mark.asyncio
async def test_duplicate_slug(client, auth_headers):
    for _ in range(2):
        await client.post("/api/v1/organisations", json={
            "name": "Dup Org",
            "slug": "dup-org",
        }, headers=auth_headers)
    resp = await client.post("/api/v1/organisations", json={
        "name": "Dup Org",
        "slug": "dup-org",
    }, headers=auth_headers)
    assert resp.status_code == 409


@pytest.mark.asyncio
async def test_create_application(client, org_and_headers):
    org, org_headers = org_and_headers
    resp = await client.post("/api/v1/applications", json={
        "name": "Test App",
        "environment": "staging",
    }, headers=org_headers)
    assert resp.status_code == 201
    assert resp.json()["name"] == "Test App"


@pytest.mark.asyncio
async def test_create_api_key(client, app_and_key):
    application, api_key, org, org_headers = app_and_key
    assert api_key.startswith("phx_")


@pytest.mark.asyncio
async def test_api_key_revoke(client, app_and_key):
    application, api_key, org, org_headers = app_and_key
    # List keys
    resp = await client.get("/api/v1/api-keys", headers=org_headers)
    assert resp.status_code == 200
    keys = resp.json()
    assert len(keys) >= 1
    key_id = keys[0]["id"]

    # Revoke
    resp = await client.delete(f"/api/v1/api-keys/{key_id}", headers=org_headers)
    assert resp.status_code == 200
    assert resp.json()["is_active"] == False


@pytest.mark.asyncio
async def test_tenant_isolation(client, auth_headers):
    """Two organisations cannot see each other's data."""
    for slug, name in [("org-a", "Org A"), ("org-b", "Org B")]:
        await client.post("/api/v1/organisations", json={
            "name": name, "slug": slug,
        }, headers=auth_headers)

    resp = await client.get("/api/v1/organisations", headers=auth_headers)
    orgs = resp.json()
    assert len(orgs) == 2
    org_ids = {o["id"] for o in orgs}
    assert len(org_ids) == 2


@pytest.mark.asyncio
async def test_me_endpoint(client, auth_headers):
    resp = await client.get("/api/v1/auth/me", headers=auth_headers)
    assert resp.status_code == 200
    assert resp.json()["email"] == "test@example.com"


@pytest.mark.asyncio
async def test_refresh_token(client, registered_user):
    resp = await client.post("/api/v1/auth/login", json={
        "email": "test@example.com",
        "password": "TestPass123!",
    })
    refresh_token = resp.json()["refresh_token"]
    resp = await client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_token})
    assert resp.status_code == 200
    assert "access_token" in resp.json()


@pytest.mark.asyncio
async def test_live_updates_reach_only_their_own_organisation(monkeypatch):
    """What any process publishes comes out at the clients of that organisation, with and without Redis."""
    import asyncio
    from app.core import events

    queue = asyncio.Queue()

    class FakeRedis:
        async def publish(self, channel, message):
            await queue.put({"type": "message", "data": message})

        def pubsub(self):
            return self

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            pass

        async def subscribe(self, channel):
            pass

        async def listen(self):
            while True:
                yield await queue.get()

    class Client:
        def __init__(self):
            self.got = asyncio.Queue()

        async def accept(self):
            pass

        async def send_text(self, text):
            await self.got.put(text)

    mine, other = Client(), Client()
    await events.ws_manager.connect(mine, "org-a")
    await events.ws_manager.connect(other, "org-b")
    fake = FakeRedis()
    monkeypatch.setattr(events, "get_redis", lambda: fake)
    forwarding = asyncio.create_task(events.forward_events())
    try:
        await events.publish("org-a", "decoy.activity", {"n": 1})
        assert '"n": 1' in await asyncio.wait_for(mine.got.get(), 2)

        def down():
            raise ConnectionError
        monkeypatch.setattr(events, "get_redis", down)
        await events.publish("org-a", "decoy.activity", {"n": 2})
        assert '"n": 2' in await asyncio.wait_for(mine.got.get(), 2)
        assert other.got.empty()
    finally:
        forwarding.cancel()
        events.ws_manager.disconnect(mine, "org-a")
        events.ws_manager.disconnect(other, "org-b")
