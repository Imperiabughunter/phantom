"""Tests for PARALLEL: file submission and static analysis."""
from __future__ import annotations

import io
import pytest


@pytest.mark.asyncio
async def test_submit_file(client, org_and_headers):
    org, org_headers = org_and_headers
    content = b"MZ This is a test PE-like file for PHANTOM analysis testing."
    resp = await client.post(
        "/api/v1/parallel/files",
        files={"file": ("test.exe", io.BytesIO(content), "application/octet-stream")},
        headers=org_headers,
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["sha256"] is not None
    assert len(data["sha256"]) == 64
    assert data["original_filename"] == "test.exe"


@pytest.mark.asyncio
async def test_file_size_rejection(client, org_and_headers):
    org, org_headers = org_and_headers
    # We can't easily test 50MB in unit tests, but validate extension blocking
    content = b"malware content"
    resp = await client.post(
        "/api/v1/parallel/files",
        files={"file": ("test.vbs", io.BytesIO(content), "application/octet-stream")},
        headers=org_headers,
    )
    # vbs is not in allowed extensions
    assert resp.status_code in (422, 400)


@pytest.mark.asyncio
async def test_create_analysis_job_and_get_report(client, org_and_headers):
    org, org_headers = org_and_headers
    # Submit file
    content = b"import os\nimport subprocess\nsubprocess.call(['cmd.exe', '/c', 'whoami'])\n"
    resp = await client.post(
        "/api/v1/parallel/files",
        files={"file": ("payload.py", io.BytesIO(content), "text/plain")},
        headers=org_headers,
    )
    assert resp.status_code == 201
    file_id = resp.json()["id"]

    # Create job
    resp = await client.post("/api/v1/parallel/jobs", json={
        "file_id": file_id,
        "analysis_type": "static",
    }, headers=org_headers)
    assert resp.status_code == 201
    job = resp.json()
    assert job["status"] == "completed"
    assert job["report_id"] is not None

    # Get report
    resp = await client.get(f"/api/v1/parallel/reports/{job['report_id']}", headers=org_headers)
    assert resp.status_code == 200
    report = resp.json()
    assert report["verdict"] in ("clean", "suspicious", "malicious")
    assert report["entropy"] is not None
    assert isinstance(report["embedded_urls"], list)


@pytest.mark.asyncio
async def test_list_analysis_jobs(client, org_and_headers):
    org, org_headers = org_and_headers
    content = b"simple text file content for analysis"
    resp = await client.post(
        "/api/v1/parallel/files",
        files={"file": ("note.txt", io.BytesIO(content), "text/plain")},
        headers=org_headers,
    )
    file_id = resp.json()["id"]
    await client.post("/api/v1/parallel/jobs", json={
        "file_id": file_id, "analysis_type": "static",
    }, headers=org_headers)

    resp = await client.get("/api/v1/parallel/jobs", headers=org_headers)
    assert resp.status_code == 200
    assert resp.json()["total"] >= 1
