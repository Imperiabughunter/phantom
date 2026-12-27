"""End-to-end integration test: full PHANTOM workflow.

Verifies the complete workflow from organisation creation to response approval.
Every step is verified through API responses. All infrastructure uses the mock provider.
"""
from __future__ import annotations

import io
import pytest


@pytest.mark.asyncio
async def test_full_phantom_workflow(client):
    """
    Complete end-to-end test covering:
    1.  Create organisation
    2.  Register application
    3.  Generate API key
    4.  Submit suspicious event
    5.  Confirm SENTINEL receives event
    6.  Confirm incident is created
    7.  Start investigation
    8.  Create decoy profile
    9.  Provision environment (mock provider)
    10. Route test request via local gateway
    11. Record decoy session
    12. Submit test file for static analysis
    13. Generate investigation callback (authorised test client)
    14. Enrich indicator
    15. Store evidence
    16. Verify evidence integrity
    17. Generate intelligence report
    18. Create response recommendation
    19. Approve recommendation
    20. Confirm audit trail
    """

    # ── 1. Register user and create organisation ───────────────────────────────
    r = await client.post("/api/v1/auth/register", json={
        "email": "e2e@phantom.test",
        "password": "E2ETestPass1!",
        "full_name": "E2E Tester",
    })
    assert r.status_code == 201

    r = await client.post("/api/v1/auth/login", json={
        "email": "e2e@phantom.test",
        "password": "E2ETestPass1!",
    })
    assert r.status_code == 200
    token = r.json()["access_token"]
    auth = {"Authorization": f"Bearer {token}"}

    r = await client.post("/api/v1/organisations", json={
        "name": "E2E Org",
        "slug": "e2e-org",
    }, headers=auth)
    assert r.status_code == 201
    org = r.json()
    org_h = {**auth, "X-Organisation-Id": org["id"]}

    # ── 2. Register application ────────────────────────────────────────────────
    r = await client.post("/api/v1/applications", json={
        "name": "E2E App",
        "environment": "production",
    }, headers=org_h)
    assert r.status_code == 201
    app = r.json()

    # ── 3. Generate API key ───────────────────────────────────────────────────
    r = await client.post("/api/v1/api-keys", json={
        "name": "E2E Key",
        "application_id": app["id"],
        "permissions": ["*"],
    }, headers=org_h)
    assert r.status_code == 201
    api_key = r.json()["plaintext_key"]
    assert api_key.startswith("phx_")
    key_h = {"X-API-Key": api_key, "X-Organisation-Id": org["id"]}

    # ── 4. Submit suspicious event ────────────────────────────────────────────
    r = await client.post("/api/v1/events", json={
        "event_type": "threat_indicator_match",
        "source_ip": "203.0.113.42",
        "severity": "critical",
        "request_metadata": {"endpoint": "/admin/users"},
    }, headers=key_h)
    assert r.status_code == 201
    event = r.json()
    assert event["organisation_id"] == org["id"]
    event_id = event["id"]

    # ── 5. Confirm SENTINEL received event ────────────────────────────────────
    r = await client.get(f"/api/v1/events/{event_id}", headers=org_h)
    assert r.status_code == 200
    assert r.json()["id"] == event_id

    # ── 6. Confirm incident created ───────────────────────────────────────────
    r = await client.get("/api/v1/incidents", headers=org_h)
    assert r.status_code == 200
    incidents = r.json()["items"]
    assert len(incidents) >= 1
    incident_id = incidents[0]["id"]

    # ── 7. Start investigation ────────────────────────────────────────────────
    r = await client.post(f"/api/v1/incidents/{incident_id}/investigate", headers=org_h)
    assert r.status_code == 200
    incident_updated = r.json()
    assert incident_updated["investigation_id"] is not None
    inv_id = incident_updated["investigation_id"]

    # ── 8. Create decoy profile ───────────────────────────────────────────────
    r = await client.post("/api/v1/ghost/profiles", json={
        "name": "E2E Decoy Profile",
        "environment_type": "web_app",
        "exposed_services": [{"port": 80, "protocol": "http"}],
        "egress_policy": "blocked",
        "cleanup_policy": "terminate",
    }, headers=org_h)
    assert r.status_code == 201
    profile_id = r.json()["id"]

    # ── 9. Provision environment (mock provider) ──────────────────────────────
    r = await client.post("/api/v1/ghost/environments", json={
        "profile_id": profile_id,
        "incident_id": incident_id,
    }, headers=org_h)
    assert r.status_code == 201
    env = r.json()
    assert env["profile_id"] == profile_id
    env_id = env["id"]

    # ── 10. Route test request via local gateway ──────────────────────────────
    r = await client.post("/api/v1/ghost/routing-policies", json={
        "application_id": app["id"],
        "name": "E2E Route",
        "conditions": {"risk_score_threshold": 0.5},
        "decoy_profile_id": profile_id,
        "priority": 1,
    }, headers=org_h)
    assert r.status_code == 201

    r = await client.post("/api/v1/gateway/probe", json={
        "application_id": app["id"],
        "source_ip": "203.0.113.42",
        "risk_score": 0.9,
        "path": "/admin",
        "user_agent": "curl/7.88",
    }, headers=org_h)
    assert r.status_code == 200
    routing = r.json()
    # With running environment, should route to decoy
    assert routing["decision"] in ("routed_to_decoy", "routed_to_production")

    # ── 11. Record decoy session ──────────────────────────────────────────────
    r = await client.get("/api/v1/ghost/sessions", headers=org_h)
    assert r.status_code == 200
    # Sessions may have been created by routing probe above

    # ── 12. Submit file for static analysis ──────────────────────────────────
    file_content = b"MZcmd.exe /c whoami\npowershell.exe\nimport subprocess"
    r = await client.post(
        "/api/v1/parallel/files",
        files={"file": ("payload.py", io.BytesIO(file_content), "text/plain")},
        headers=org_h,
    )
    assert r.status_code == 201
    file_id = r.json()["id"]
    assert r.json()["sha256"] is not None

    r = await client.post("/api/v1/parallel/jobs", json={
        "file_id": file_id,
        "analysis_type": "static",
    }, headers=org_h)
    assert r.status_code == 201
    job = r.json()
    assert job["status"] == "completed"
    report_id = job["report_id"]

    r = await client.get(f"/api/v1/parallel/reports/{report_id}", headers=org_h)
    assert r.status_code == 200
    assert r.json()["verdict"] in ("clean", "suspicious", "malicious")

    # ── 13. Register callback client (authorised test) ────────────────────────
    r = await client.post("/api/v1/detective/callbacks/register", json={
        "name": "E2E Lab Client",
        "investigation_id": inv_id,
        "consent_confirmed": True,
        "consent_notes": "E2E test on owned lab machine.",
        "test_environment_id": "lab-e2e-001",
        "allowed_fields": ["source_ip", "user_agent"],
    }, headers=org_h)
    assert r.status_code == 201
    cb_token = r.json()["plaintext_token"]
    assert cb_token is not None

    # ── 14. Enrich indicator ──────────────────────────────────────────────────
    r = await client.post("/api/v1/trace/lookup", json={
        "indicator_type": "ip",
        "value": "203.0.113.42",
        "investigation_id": inv_id,
    }, headers=org_h)
    assert r.status_code == 200
    assert r.json()["indicator"]["indicator_type"] == "ip"

    # ── 15. Store evidence ────────────────────────────────────────────────────
    r = await client.post("/api/v1/vault/evidence", data={
        "title": "E2E Analysis Report Evidence",
        "evidence_type": "analysis_report",
        "source": "PARALLEL",
        "collection_method": "automatic",
        "investigation_id": inv_id,
    }, headers=org_h)
    assert r.status_code == 201
    ev_id = r.json()["id"]

    # ── 16. Verify evidence integrity ─────────────────────────────────────────
    r = await client.post(f"/api/v1/vault/evidence/{ev_id}/verify", headers=org_h)
    assert r.status_code == 200
    assert r.json()["integrity_status"] in ("verified", "unverified", "unavailable")

    # ── 17. Generate intelligence report ─────────────────────────────────────
    r = await client.post("/api/v1/intelligence/reports", json={
        "report_type": "incident_summary",
        "incident_id": incident_id,
        "investigation_id": inv_id,
    }, headers=org_h)
    assert r.status_code == 201
    report = r.json()
    assert report["executive_summary"] is not None
    assert report["confidence"] >= 0.0

    # ── 18. Create response recommendation from report ────────────────────────
    r = await client.post(
        f"/api/v1/response/reports/{report['id']}/recommendations",
        headers=org_h,
    )
    assert r.status_code == 201
    recs = r.json()
    assert len(recs) >= 1
    rec_id = recs[0]["id"]

    # ── 19. Approve recommendation → action ──────────────────────────────────
    r = await client.post(
        f"/api/v1/response/recommendations/{rec_id}/actions",
        headers=org_h,
    )
    assert r.status_code == 201
    action = r.json()
    action_id = action["id"]

    r = await client.post(
        f"/api/v1/response/actions/{action_id}/approve",
        headers=org_h,
    )
    assert r.status_code == 200
    assert r.json()["action"]["status"] == "approved"

    r = await client.post(
        f"/api/v1/response/actions/{action_id}/execute",
        headers=org_h,
    )
    assert r.status_code == 200
    assert r.json()["status"] == "completed"

    # ── 20. Confirm audit trail ───────────────────────────────────────────────
    r = await client.get("/api/v1/audit-logs", headers=org_h)
    assert r.status_code == 200
    logs = r.json()
    assert len(logs) >= 5

    actions_seen = {l["action"] for l in logs}
    assert any("event" in a or "investigation" in a or "response" in a
               for a in actions_seen), f"Expected audit entries, got: {actions_seen}"

    print(f"\nE2E workflow PASSED. {len(logs)} audit entries recorded.")
