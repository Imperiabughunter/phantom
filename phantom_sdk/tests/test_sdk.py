"""SDK tests using respx to mock HTTP calls."""
from __future__ import annotations

import pytest
import respx
import httpx

from phantom_sdk import PhantomClient
from phantom_sdk.exceptions import AuthenticationError, NotFoundError


BASE = "http://localhost:8000"


@pytest.fixture
def client():
    return PhantomClient(api_key="phx_testkey123456789012345678901234567890", base_url=BASE)


@respx.mock
def test_health(client):
    respx.get(f"{BASE}/api/v1/health").mock(
        return_value=httpx.Response(200, json={"status": "ok", "service": "PHANTOM"})
    )
    result = client.health()
    assert result["status"] == "ok"


@respx.mock
def test_create_event(client):
    respx.post(f"{BASE}/api/v1/events").mock(
        return_value=httpx.Response(201, json={
            "id": "evt-001", "event_type": "authentication_failure",
            "source_ip": "192.0.2.1", "severity": "high", "risk_score": 0.8,
            "organisation_id": "org-001", "status": "new",
            "matched_rules": [], "request_metadata": {}, "created_at": "2026-01-01T00:00:00Z",
        })
    )
    event = client.events.create({
        "event_type": "authentication_failure",
        "source_ip": "192.0.2.1",
        "severity": "high",
    })
    assert event["id"] == "evt-001"
    assert event["event_type"] == "authentication_failure"


@respx.mock
def test_list_events(client):
    respx.get(f"{BASE}/api/v1/events").mock(
        return_value=httpx.Response(200, json={"items": [], "total": 0, "page": 1, "page_size": 25})
    )
    result = client.events.list()
    assert result["total"] == 0


@respx.mock
def test_get_event_not_found(client):
    respx.get(f"{BASE}/api/v1/events/nonexistent").mock(
        return_value=httpx.Response(404, json={"message": "Event not found.", "code": "NOT_FOUND"})
    )
    with pytest.raises(NotFoundError):
        client.events.get("nonexistent")


@respx.mock
def test_authentication_error(client):
    respx.post(f"{BASE}/api/v1/events").mock(
        return_value=httpx.Response(401, json={"message": "Invalid API key.", "code": "AUTHENTICATION_FAILED"})
    )
    with pytest.raises(AuthenticationError):
        client.events.create({"event_type": "test"})


@respx.mock
def test_trace_lookup(client):
    respx.post(f"{BASE}/api/v1/trace/lookup").mock(
        return_value=httpx.Response(200, json={
            "indicator": {"id": "ind-001", "indicator_type": "ip", "value": "198.51.100.42",
                          "observation_count": 1, "risk_score": 0.0, "is_enriched": True,
                          "first_seen": "2026-01-01T00:00:00Z", "last_seen": "2026-01-01T00:00:00Z",
                          "tags": [], "organisation_id": "org-001", "created_at": "2026-01-01T00:00:00Z"},
            "enrichment": {"id": "enr-001", "indicator_id": "ind-001", "provider": "ip-api.com",
                           "is_available": True, "country_name": "United States", "country_code": "US",
                           "asn": "AS64496", "asn_org": "Test ISP", "is_vpn": False,
                           "organisation_id": "org-001", "observed_at": "2026-01-01T00:00:00Z",
                           "dns_records": {}, "unavailability_reason": None},
        })
    )
    result = client.trace.lookup("ip", "198.51.100.42")
    assert result["indicator"]["value"] == "198.51.100.42"
    assert result["enrichment"]["country_code"] == "US"


@respx.mock
def test_create_investigation(client):
    respx.post(f"{BASE}/api/v1/detective/investigations").mock(
        return_value=httpx.Response(201, json={
            "id": "inv-001", "title": "Test Investigation", "status": "open",
            "organisation_id": "org-001", "attribution_level": 1,
            "source_indicators": [], "related_session_ids": [], "related_callback_ids": [],
            "confidence_scores": {}, "network_intelligence": {},
            "created_at": "2026-01-01T00:00:00Z", "updated_at": "2026-01-01T00:00:00Z",
        })
    )
    inv = client.detective.create_investigation({"title": "Test Investigation"})
    assert inv["id"] == "inv-001"
    assert inv["status"] == "open"


@respx.mock
def test_evidence_verify(client):
    respx.post(f"{BASE}/api/v1/vault/evidence/ev-001/verify").mock(
        return_value=httpx.Response(200, json={
            "evidence_id": "ev-001", "integrity_status": "verified",
            "verified_at": "2026-01-01T00:00:00Z", "sha256_match": True,
            "message": "Integrity status: verified",
        })
    )
    result = client.vault.verify("ev-001")
    assert result["integrity_status"] == "verified"
    assert result["sha256_match"] is True


@respx.mock
def test_generate_report(client):
    respx.post(f"{BASE}/api/v1/intelligence/reports").mock(
        return_value=httpx.Response(201, json={
            "id": "rep-001", "report_type": "incident_summary",
            "provider": "rule_based", "is_rule_based": True,
            "executive_summary": "[RULE-BASED ANALYSIS] Test summary.",
            "confidence": 0.5, "organisation_id": "org-001",
            "observed_activity": [], "relevant_indicators": [], "possible_techniques": [],
            "mitre_mappings": [], "evidence_references": [], "alternative_explanations": [],
            "unknowns": ["Human attribution unknown."], "recommended_actions": [],
            "created_at": "2026-01-01T00:00:00Z",
        })
    )
    report = client.intelligence.generate_report("incident_summary", incident_id="inc-001")
    assert report["id"] == "rep-001"
    assert report["is_rule_based"] is True


@respx.mock
def test_context_manager(client):
    respx.get(f"{BASE}/api/v1/health").mock(
        return_value=httpx.Response(200, json={"status": "ok"})
    )
    with PhantomClient(api_key="phx_test123456789012345678901234567890xx", base_url=BASE) as c:
        result = c.health()
        assert result["status"] == "ok"
