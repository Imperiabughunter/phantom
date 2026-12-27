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
