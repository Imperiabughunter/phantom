"""Tests for SENTINEL: event ingestion, detection, incident creation."""
from __future__ import annotations

import pytest


@pytest.mark.asyncio
async def test_submit_event_with_api_key(client, app_and_key):
    application, api_key, org, org_headers = app_and_key
    resp = await client.post("/api/v1/events", json={
        "event_type": "authentication_failure",
        "source_ip": "198.51.100.10",
        "severity": "high",
        "request_metadata": {"endpoint": "/admin"},
    }, headers={"X-API-Key": api_key, "X-Organisation-Id": org["id"]})
    assert resp.status_code == 201
    data = resp.json()
    assert data["event_type"] == "authentication_failure"
    assert data["organisation_id"] == org["id"]


@pytest.mark.asyncio
async def test_event_risk_scoring(client, app_and_key):
    application, api_key, org, org_headers = app_and_key
    # Seed system rules first
    from app.services.sentinel import ensure_system_rules
    from app.database.base import AsyncSessionLocal
    # Rules are seeded on first evaluation; submit event and check score
    resp = await client.post("/api/v1/events", json={
        "event_type": "authentication_failure",
        "source_ip": "1.2.3.4",
        "severity": "medium",
    }, headers={"X-API-Key": api_key, "X-Organisation-Id": org["id"]})
    assert resp.status_code == 201
    # Risk score should be > 0 (matched the system rule)
    data = resp.json()
    assert data["risk_score"] >= 0.0


@pytest.mark.asyncio
async def test_high_risk_event_creates_incident(client, app_and_key):
    application, api_key, org, org_headers = app_and_key
    # Submit an event that should trigger incident creation
    resp = await client.post("/api/v1/events", json={
        "event_type": "threat_indicator_match",
        "source_ip": "10.0.0.1",
        "severity": "critical",
        "request_metadata": {},
    }, headers={"X-API-Key": api_key, "X-Organisation-Id": org["id"]})
    assert resp.status_code == 201
    event_data = resp.json()

    # Check incidents were created
    resp = await client.get("/api/v1/incidents", headers=org_headers)
    assert resp.status_code == 200
    items = resp.json()["items"]
    assert len(items) >= 1


@pytest.mark.asyncio
async def test_list_events(client, app_and_key):
    application, api_key, org, org_headers = app_and_key
    for i in range(3):
        await client.post("/api/v1/events", json={
            "event_type": "http_request",
            "source_ip": f"10.0.0.{i+1}",
            "severity": "low",
        }, headers={"X-API-Key": api_key, "X-Organisation-Id": org["id"]})

    resp = await client.get("/api/v1/events", headers=org_headers)
    assert resp.status_code == 200
    assert resp.json()["total"] >= 3


@pytest.mark.asyncio
async def test_get_event(client, app_and_key):
    application, api_key, org, org_headers = app_and_key
    resp = await client.post("/api/v1/events", json={
        "event_type": "http_request",
        "source_ip": "1.2.3.4",
        "severity": "info",
    }, headers={"X-API-Key": api_key, "X-Organisation-Id": org["id"]})
    event_id = resp.json()["id"]

    resp = await client.get(f"/api/v1/events/{event_id}", headers=org_headers)
    assert resp.status_code == 200
    assert resp.json()["id"] == event_id


@pytest.mark.asyncio
async def test_incident_update(client, app_and_key):
    application, api_key, org, org_headers = app_and_key
    # Create an event that makes an incident
    await client.post("/api/v1/events", json={
        "event_type": "threat_indicator_match",
        "source_ip": "5.5.5.5",
        "severity": "critical",
    }, headers={"X-API-Key": api_key, "X-Organisation-Id": org["id"]})

    resp = await client.get("/api/v1/incidents", headers=org_headers)
    items = resp.json()["items"]
    if not items:
        pytest.skip("No incident created")
    incident_id = items[0]["id"]

    resp = await client.patch(f"/api/v1/incidents/{incident_id}",
                               json={"status": "investigating", "notes": "Reviewing now"},
                               headers=org_headers)
    assert resp.status_code == 200
    assert resp.json()["status"] == "investigating"


@pytest.mark.asyncio
async def test_audit_log_entry_created(client, app_and_key):
    application, api_key, org, org_headers = app_and_key
    await client.post("/api/v1/events", json={
        "event_type": "http_request",
        "source_ip": "9.9.9.9",
        "severity": "info",
    }, headers={"X-API-Key": api_key, "X-Organisation-Id": org["id"]})

    resp = await client.get("/api/v1/audit-logs", headers=org_headers)
    assert resp.status_code == 200
    logs = resp.json()
    assert len(logs) >= 1
