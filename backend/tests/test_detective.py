"""Tests for CYBER DETECTIVE: investigations and callback validation."""
from __future__ import annotations

import pytest


@pytest.mark.asyncio
async def test_create_investigation(client, org_and_headers):
    org, org_headers = org_and_headers
    resp = await client.post("/api/v1/detective/investigations", json={
        "title": "Test Investigation",
        "description": "Testing the investigation workflow.",
        "source_indicators": [{"type": "ip", "value": "198.51.100.42"}],
    }, headers=org_headers)
    assert resp.status_code == 201
    data = resp.json()
    assert data["title"] == "Test Investigation"
    assert data["organisation_id"] == org["id"]


@pytest.mark.asyncio
async def test_list_investigations(client, org_and_headers):
    org, org_headers = org_and_headers
    for i in range(3):
        await client.post("/api/v1/detective/investigations", json={
            "title": f"Inv {i}",
            "source_indicators": [],
        }, headers=org_headers)
    resp = await client.get("/api/v1/detective/investigations", headers=org_headers)
    assert resp.status_code == 200
    assert resp.json()["total"] == 3


@pytest.mark.asyncio
async def test_update_investigation(client, org_and_headers):
    org, org_headers = org_and_headers
    resp = await client.post("/api/v1/detective/investigations", json={
        "title": "Update Test",
        "source_indicators": [],
    }, headers=org_headers)
    inv_id = resp.json()["id"]

    resp = await client.patch(f"/api/v1/detective/investigations/{inv_id}", json={
        "status": "investigating",
        "investigator_notes": "Active investigation underway.",
    }, headers=org_headers)
    assert resp.status_code == 200
    assert resp.json()["status"] == "investigating"


@pytest.mark.asyncio
async def test_investigation_timeline(client, org_and_headers):
    org, org_headers = org_and_headers
    resp = await client.post("/api/v1/detective/investigations", json={
        "title": "Timeline Test",
        "source_indicators": [],
    }, headers=org_headers)
    inv_id = resp.json()["id"]
    # Add a finding
    await client.post(f"/api/v1/detective/investigations/{inv_id}/findings", json={
        "finding_type": "observed_fact",
        "category": "network",
        "title": "Source IP observed",
        "description": "IP 198.51.100.42 made 5 requests.",
        "confidence": 0.9,
    }, headers=org_headers)

    resp = await client.get(
        f"/api/v1/detective/investigations/{inv_id}/timeline",
        headers=org_headers,
    )
    assert resp.status_code == 200
    items = resp.json()
    assert len(items) >= 1
    assert items[0]["type"] == "finding"


@pytest.mark.asyncio
async def test_callback_requires_consent(client, org_and_headers):
    org, org_headers = org_and_headers
    resp = await client.post("/api/v1/detective/investigations", json={
        "title": "Callback Test",
        "source_indicators": [],
    }, headers=org_headers)
    inv_id = resp.json()["id"]

    # Attempt without consent
    resp = await client.post("/api/v1/detective/callbacks/register", json={
        "name": "Test Client",
        "investigation_id": inv_id,
        "consent_confirmed": False,
    }, headers=org_headers)
    assert resp.status_code in (400, 422)


@pytest.mark.asyncio
async def test_callback_registration_with_consent(client, org_and_headers):
    org, org_headers = org_and_headers
    resp = await client.post("/api/v1/detective/investigations", json={
        "title": "Consented Callback Test",
        "source_indicators": [],
    }, headers=org_headers)
    inv_id = resp.json()["id"]

    resp = await client.post("/api/v1/detective/callbacks/register", json={
        "name": "Lab Client",
        "investigation_id": inv_id,
        "consent_confirmed": True,
        "consent_notes": "Testing on owned lab machine.",
        "test_environment_id": "lab-vm-001",
        "allowed_fields": ["source_ip", "user_agent"],
    }, headers=org_headers)
    assert resp.status_code == 201
    data = resp.json()
    assert "plaintext_token" in data
    assert data["consent_confirmed"] is True


@pytest.mark.asyncio
async def test_add_investigation_relationship(client, org_and_headers):
    org, org_headers = org_and_headers
    resp = await client.post("/api/v1/detective/investigations", json={
        "title": "Relationship Test",
        "source_indicators": [],
    }, headers=org_headers)
    inv_id = resp.json()["id"]

    resp = await client.post(
        f"/api/v1/detective/investigations/{inv_id}/relationships", json={
            "source_type": "ip",
            "source_id": "198.51.100.42",
            "target_type": "asn",
            "target_id": "AS64496",
            "relationship_type": "belongs_to",
            "confidence": 0.7,
            "evidence_basis": "TRACE enrichment result",
        }, headers=org_headers)
    assert resp.status_code == 201
    rel = resp.json()
    assert rel["relationship_type"] == "belongs_to"
    assert rel["confidence"] == 0.7
