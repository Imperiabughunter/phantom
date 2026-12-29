"""Regressions for access across organisations and for writing outside the upload directory."""
from __future__ import annotations

from pathlib import Path

import pytest

from app.core.config import settings


@pytest.mark.asyncio
async def test_outsider_cannot_use_another_organisation(client, org_and_headers):
    org, _ = org_and_headers
    outsider = {"email": "outsider@example.com", "password": "TestPass123!", "full_name": "Outsider"}
    assert (await client.post("/api/v1/auth/register", json=outsider)).status_code == 201
    token = (await client.post("/api/v1/auth/login", json=outsider)).json()["access_token"]
    resp = await client.get("/api/v1/detective/investigations", headers={
        "Authorization": f"Bearer {token}", "X-Organisation-Id": org["id"],
    })
    assert resp.status_code == 403


@pytest.mark.asyncio
@pytest.mark.parametrize("name", ["../../../escaped.txt", "..\\..\\..\\escaped.txt", "/tmp/escaped.txt", ".."])
async def test_payload_stays_in_the_upload_directory(client, org_and_headers, monkeypatch, tmp_path, name):
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path / "uploads"))
    _, headers = org_and_headers
    inv = (await client.post("/api/v1/detective/investigations", json={"title": "x"}, headers=headers)).json()
    beacon = (await client.post(f"/api/v1/detective/investigations/{inv['id']}/beacons", headers=headers, data={
        "name": "b", "beacon_type": "custom", "consent_confirmed": "true",
    })).json()
    resp = await client.post(f"/api/v1/detective/beacons/{beacon['id']}/payload", headers=headers,
                             files={"file": (name, b"harmless")})
    assert resp.status_code == 200, resp.text
    written = [p for p in tmp_path.rglob("*") if p.is_file()]
    assert [p.name for p in written] == ["payload"]
    assert written[0].parent.name == beacon["id"]
    assert not Path("/tmp/escaped.txt").exists()
    served = await client.get(f"/b/{beacon['beacon_token']}")
    assert served.content == b"harmless"
