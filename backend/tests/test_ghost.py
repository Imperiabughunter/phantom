"""Tests for GHOST: decoy profiles, environments, sessions."""
from __future__ import annotations

import pytest


@pytest.mark.asyncio
async def test_create_decoy_profile(client, org_and_headers):
    org, org_headers = org_and_headers
    resp = await client.post("/api/v1/ghost/profiles", json={
        "name": "Test Web Decoy",
        "environment_type": "web_app",
        "exposed_services": [{"port": 80, "protocol": "http"}],
        "egress_policy": "blocked",
        "cleanup_policy": "terminate",
    }, headers=org_headers)
    assert resp.status_code == 201
    data = resp.json()
    assert data["name"] == "Test Web Decoy"
    assert data["organisation_id"] == org["id"]


@pytest.mark.asyncio
async def test_list_decoy_profiles(client, org_and_headers):
    org, org_headers = org_and_headers
    for i in range(2):
        await client.post("/api/v1/ghost/profiles", json={
            "name": f"Profile {i}",
            "environment_type": "web_app",
            "egress_policy": "blocked",
            "cleanup_policy": "terminate",
        }, headers=org_headers)
    resp = await client.get("/api/v1/ghost/profiles", headers=org_headers)
    assert resp.status_code == 200
    assert resp.json()["total"] == 2


@pytest.mark.asyncio
async def test_provision_environment(client, org_and_headers):
    org, org_headers = org_and_headers
    # Create profile
    resp = await client.post("/api/v1/ghost/profiles", json={
        "name": "Env Test Profile",
        "environment_type": "web_app",
        "egress_policy": "blocked",
        "cleanup_policy": "terminate",
    }, headers=org_headers)
    profile_id = resp.json()["id"]

    # Provision environment
    resp = await client.post("/api/v1/ghost/environments", json={
        "profile_id": profile_id,
    }, headers=org_headers)
    assert resp.status_code == 201
    env = resp.json()
    assert env["profile_id"] == profile_id
    # Mock provider should set status to running
    assert env["status"] in ("running", "provisioning")
    # Must be labelled simulated when using mock provider
    # (is_simulated depends on provider)


@pytest.mark.asyncio
async def test_terminate_environment(client, org_and_headers):
    org, org_headers = org_and_headers
    resp = await client.post("/api/v1/ghost/profiles", json={
        "name": "Term Profile",
        "environment_type": "web_app",
        "egress_policy": "blocked",
        "cleanup_policy": "terminate",
    }, headers=org_headers)
    profile_id = resp.json()["id"]

    resp = await client.post("/api/v1/ghost/environments", json={
        "profile_id": profile_id,
    }, headers=org_headers)
    env_id = resp.json()["id"]

    resp = await client.post(
        f"/api/v1/ghost/environments/{env_id}/terminate",
        headers=org_headers,
    )
    assert resp.status_code == 200
    assert resp.json()["status"] == "terminated"


@pytest.mark.asyncio
async def test_routing_policy_creation(client, app_and_key):
    application, api_key, org, org_headers = app_and_key
    resp = await client.post("/api/v1/ghost/profiles", json={
        "name": "Route Profile",
        "environment_type": "web_app",
        "egress_policy": "blocked",
        "cleanup_policy": "terminate",
    }, headers=org_headers)
    profile_id = resp.json()["id"]

    resp = await client.post("/api/v1/ghost/routing-policies", json={
        "application_id": application["id"],
        "name": "High Risk Route",
        "conditions": {"risk_score_threshold": 0.7},
        "decoy_profile_id": profile_id,
        "priority": 1,
    }, headers=org_headers)
    assert resp.status_code == 201
    assert resp.json()["name"] == "High Risk Route"


@pytest.mark.asyncio
@pytest.mark.parametrize("policy,visited,broken,kept", [
    ("snapshot", True, False, 1), ("snapshot", False, False, 0),
    ("terminate", True, False, 0), ("snapshot", True, True, 0),
])
async def test_a_visited_decoy_is_kept_as_evidence(
    client, org_and_headers, db_session, monkeypatch, tmp_path, policy, visited, broken, kept,
):
    import json
    from app.core.config import settings
    from app.models.vault import Evidence
    from app.modules.nerve.provider import MockProvider, OperationResult
    from app.services import ghost
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))
    calls = []
    for name in ("create_snapshot", "reset_machine", "terminate_machine"):
        def spy(self, *args, _name=name, _real=getattr(MockProvider, name)):
            calls.append(_name)
            if broken and _name == "create_snapshot":
                async def failed():
                    return OperationResult(_name, None, "failed", error="no room")
                return failed()
            return _real(self, *args)
        monkeypatch.setattr(MockProvider, name, spy)

    org, headers = org_and_headers
    profile = (await client.post("/api/v1/ghost/profiles", headers=headers, json={
        "name": "Portal", "environment_type": "web_app", "cleanup_policy": policy})).json()
    env_id = (await client.post("/api/v1/ghost/environments", headers=headers,
                                json={"profile_id": profile["id"]})).json()["id"]

    async def visit(path):
        env = await ghost.get_environment(db_session, org["id"], env_id)
        await db_session.refresh(env)
        env.status, env.provider_resource_id = "running", env.provider_resource_id or "mock-m-1"
        if visited:
            session = await ghost.open_session(db_session, env, "203.0.113.9", "http")
            await ghost.record_activity(db_session, session, "http_request", {"path": path})
        await db_session.commit()

    for path, action in (("/.env", "reset"), ("/admin", "terminate")):
        await visit(path)
        done = await client.post(f"/api/v1/ghost/environments/{env_id}/{action}", headers=headers)
        assert done.status_code == 200, done.text
    assert done.json()["status"] == "terminated"  # also when the snapshot failed
    assert [c for c in calls if c != "create_snapshot"] == ["reset_machine", "terminate_machine"]
    assert calls.count("create_snapshot") == 2 * (policy == "snapshot" and visited)
    if calls.count("create_snapshot"):
        assert calls == ["create_snapshot", "reset_machine", "create_snapshot", "terminate_machine"]

    items = (await client.get("/api/v1/vault/evidence", headers=headers)).json()["items"]
    assert [i["evidence_type"] for i in items] == ["snapshot"] * 2 * kept
    seen = []
    for item in items:
        checked = await client.post(f"/api/v1/vault/evidence/{item['id']}/verify", headers=headers)
        assert checked.json()["sha256_match"] is True
        record = json.load(open((await db_session.get(Evidence, item["id"])).stored_path))
        assert record["snapshot_id"].startswith("mock-s-") and len(record["sessions"]) == 1
        seen += [a["details"]["path"] for a in record["sessions"][0]["activity"]]
    assert sorted(seen) == sorted(["/.env", "/admin"] * kept)  # each record holds only its own visit
