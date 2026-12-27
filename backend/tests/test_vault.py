"""Tests for VAULT: evidence preservation and integrity verification."""
from __future__ import annotations

import pytest


@pytest.mark.asyncio
async def test_store_evidence_without_file(client, org_and_headers):
    org, org_headers = org_and_headers
    resp = await client.post("/api/v1/vault/evidence", data={
        "title": "Test Event Evidence",
        "evidence_type": "event",
        "source": "SENTINEL",
        "collection_method": "automatic",
        "description": "Security event captured by SENTINEL.",
    }, headers=org_headers)
    assert resp.status_code == 201
    data = resp.json()
    assert data["evidence_type"] == "event"
    assert data["integrity_status"] == "unverified"


@pytest.mark.asyncio
async def test_store_evidence_with_file(client, org_and_headers):
    import io
    org, org_headers = org_and_headers
    content = b"Evidence file content for integrity test."
    resp = await client.post("/api/v1/vault/evidence",
        data={
            "title": "File Evidence",
            "evidence_type": "file",
            "source": "PARALLEL",
            "collection_method": "automatic",
        },
        files={"file": ("capture.bin", io.BytesIO(content), "application/octet-stream")},
        headers=org_headers,
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["sha256"] is not None
    assert data["integrity_status"] == "verified"


@pytest.mark.asyncio
async def test_verify_evidence_integrity(client, org_and_headers):
    import io
    org, org_headers = org_and_headers
    content = b"Verifiable content."
    resp = await client.post("/api/v1/vault/evidence",
        data={
            "title": "Verify Me",
            "evidence_type": "file",
            "source": "test",
            "collection_method": "manual",
        },
        files={"file": ("ev.bin", io.BytesIO(content), "application/octet-stream")},
        headers=org_headers,
    )
    ev_id = resp.json()["id"]

    resp = await client.post(f"/api/v1/vault/evidence/{ev_id}/verify", headers=org_headers)
    assert resp.status_code == 200
    result = resp.json()
    assert result["integrity_status"] == "verified"
    assert result["sha256_match"] is True


@pytest.mark.asyncio
async def test_evidence_history(client, org_and_headers):
    import io
    org, org_headers = org_and_headers
    content = b"History test content."
    resp = await client.post("/api/v1/vault/evidence",
        data={"title": "History Ev", "evidence_type": "file", "source": "test",
              "collection_method": "manual"},
        files={"file": ("h.bin", io.BytesIO(content), "application/octet-stream")},
        headers=org_headers,
    )
    ev_id = resp.json()["id"]
    # Verify twice to build history
    await client.post(f"/api/v1/vault/evidence/{ev_id}/verify", headers=org_headers)
    await client.post(f"/api/v1/vault/evidence/{ev_id}/verify", headers=org_headers)

    resp = await client.get(f"/api/v1/vault/evidence/{ev_id}/history", headers=org_headers)
    assert resp.status_code == 200
    assert len(resp.json()) >= 2


@pytest.mark.asyncio
async def test_list_evidence(client, org_and_headers):
    org, org_headers = org_and_headers
    for i in range(3):
        await client.post("/api/v1/vault/evidence", data={
            "title": f"Ev {i}", "evidence_type": "event", "source": "test",
            "collection_method": "automatic",
        }, headers=org_headers)
    resp = await client.get("/api/v1/vault/evidence", headers=org_headers)
    assert resp.status_code == 200
    assert resp.json()["total"] == 3
