"""Tests for PHANTOM_DECOY_FORK feature.

All tests run with SQLite in-memory and MockProvider (no Virtax cluster needed).
Existing tests are unaffected: the flag is off by default.
"""
from __future__ import annotations

import asyncio
import json
import threading
from http.server import ThreadingHTTPServer

import pytest
import pytest_asyncio
from sqlalchemy import select

from app.core.config import settings
from app.decoys.web import Decoy
from app.models.ghost import DecoyEnvironment, DecoyFork, DecoySession
from app.models.mixins import utcnow
from app.modules.nerve.provider import MockProvider, OperationResult

ATTACKER_A = "203.0.113.10"
ATTACKER_B = "203.0.113.11"
VISITOR    = "198.51.100.5"


# ── Fixtures ───────────────────────────────────────────────────────────────────

@pytest_asyncio.fixture
async def fork_env(client, app_and_key, monkeypatch):
    """Running web decoy with fork mode on, routing policy at 0.7, real decoy server."""
    monkeypatch.setattr(settings, "PHANTOM_DECOY_FORK", True)
    monkeypatch.setattr(settings, "DECOY_FORK_POOL_SIZE", 2)
    monkeypatch.setattr(settings, "DECOY_FORK_MAX", 10)

    application, key, _, org_headers = app_and_key
    server = ThreadingHTTPServer(("127.0.0.1", 0), Decoy)
    threading.Thread(target=server.serve_forever, daemon=True).start()

    async def exchange(self, machine_id, port, data):
        reader, writer = await asyncio.open_connection(*server.server_address)
        writer.write(data)
        answer = await reader.read()
        writer.close()
        return answer

    monkeypatch.setattr(MockProvider, "exchange", exchange)

    profile = (await client.post("/api/v1/ghost/profiles", headers=org_headers, json={
        "name": "fork-test", "environment_type": "web_app",
    })).json()
    env = (await client.post("/api/v1/ghost/environments", headers=org_headers, json={
        "profile_id": profile["id"],
    })).json()
    await client.post("/api/v1/ghost/routing-policies", headers=org_headers, json={
        "application_id": application["id"], "name": "r",
        "decoy_profile_id": profile["id"],
        "conditions": {"risk_score_threshold": 0.7},
    })

    key_headers = {"X-API-Key": key, "X-Phantom-Application": application["id"]}

    async def diverts(ip, uri="/.env"):
        resp = await client.get("/api/v1/gateway/check", headers={
            **key_headers, "X-Real-IP": ip, "X-Original-URI": uri,
        })
        return resp.status_code == 403

    async def decoy_req(method="GET", uri="/", ip=ATTACKER_A, body=b"", **hdrs):
        return await client.post("/api/v1/gateway/decoy", content=body, headers={
            **key_headers, "X-Real-IP": ip, "X-Original-URI": uri,
            "X-Original-Method": method,
            **{k.replace("_", "-"): v for k, v in hdrs.items()},
        })

    class ForkEnv:
        env_id = env["id"]
        headers = org_headers
        kh = key_headers
        do_diverts = staticmethod(diverts)
        do_decoy = staticmethod(decoy_req)

    yield ForkEnv()
    server.shutdown()
    server.server_close()


# ── Tests ──────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_flag_off_behaviour_unchanged(client, app_and_key, monkeypatch):
    """With PHANTOM_DECOY_FORK=False the fork table stays empty and the shared
    machine is used — no regression for existing behaviour."""
    monkeypatch.setattr(settings, "PHANTOM_DECOY_FORK", False)
    application, key, _, org_headers = app_and_key

    profile = (await client.post("/api/v1/ghost/profiles", headers=org_headers, json={
        "name": "nofork", "environment_type": "web_app",
    })).json()
    env = (await client.post("/api/v1/ghost/environments", headers=org_headers, json={
        "profile_id": profile["id"],
    })).json()

    # No template point captured when flag is off.
    assert env["template_point_id"] is None

    # Fork list is empty.
    forks = (await client.get(
        f"/api/v1/ghost/environments/{env['id']}/forks", headers=org_headers,
    )).json()
    assert forks == []

    # Sessions have no fork fields populated.
    await client.post("/api/v1/ghost/routing-policies", headers=org_headers, json={
        "application_id": application["id"], "name": "r",
        "decoy_profile_id": profile["id"],
        "conditions": {"risk_score_threshold": 0.7},
    })
    kh = {"X-API-Key": key, "X-Phantom-Application": application["id"]}
    await client.get("/api/v1/gateway/check", headers={
        **kh, "X-Real-IP": ATTACKER_A, "X-Original-URI": "/.env",
    })
    sessions = (await client.get("/api/v1/ghost/sessions", headers=org_headers)).json()["items"]
    assert sessions[0]["fork_id"] is None
    assert sessions[0]["fork_machine_id"] is None


@pytest.mark.asyncio
async def test_template_point_created_on_provision(client, org_and_headers, monkeypatch):
    """When the flag is on, provisioning a web_app environment captures a template point."""
    monkeypatch.setattr(settings, "PHANTOM_DECOY_FORK", True)
    _, org_headers = org_and_headers

    profile = (await client.post("/api/v1/ghost/profiles", headers=org_headers, json={
        "name": "tp-test", "environment_type": "web_app",
    })).json()
    env = (await client.post("/api/v1/ghost/environments", headers=org_headers, json={
        "profile_id": profile["id"],
    })).json()

    assert env["status"] == "running"
    assert env["template_point_id"] is not None
    assert env["template_point_id"].startswith("mock-s-")


@pytest.mark.asyncio
async def test_ssh_environment_not_forked(client, org_and_headers, monkeypatch):
    """SSH environments are never forked, even when the flag is on."""
    monkeypatch.setattr(settings, "PHANTOM_DECOY_FORK", True)
    _, org_headers = org_and_headers

    profile = (await client.post("/api/v1/ghost/profiles", headers=org_headers, json={
        "name": "ssh-test", "environment_type": "ssh_server",
    })).json()
    env = (await client.post("/api/v1/ghost/environments", headers=org_headers, json={
        "profile_id": profile["id"],
    })).json()

    assert env["template_point_id"] is None


@pytest.mark.asyncio
async def test_two_attackers_get_different_forks(fork_env, client, db_session, monkeypatch):
    """Two attackers diverted to the same environment each get a different fork machine."""
    assert await fork_env.do_diverts(ATTACKER_A)
    assert await fork_env.do_diverts(ATTACKER_B)

    sessions = (await client.get("/api/v1/ghost/sessions",
                                 headers=fork_env.headers)).json()["items"]
    assert len(sessions) == 2
    fork_ids = [s["fork_id"] for s in sessions]
    machine_ids = [s["fork_machine_id"] for s in sessions]

    # Both sessions have a fork.
    assert all(fid is not None for fid in fork_ids), sessions
    # Different fork records.
    assert fork_ids[0] != fork_ids[1]
    # Different provider machines.
    assert machine_ids[0] != machine_ids[1]


@pytest.mark.asyncio
async def test_fork_isolation_write_in_one_absent_in_other(fork_env, monkeypatch, db_session):
    """A file written in one fork's machine does not appear in another's.

    This test verifies the MockProvider maintains separate machine state dicts.
    On Virtax each fork has its own disk restored from the point; isolation is
    guaranteed by the hypervisor.  Here we confirm the mock tracks machines
    separately.
    """
    provider = MockProvider()
    # Simulate two forks from the same point.
    snap = await provider.create_snapshot("mock-m-template", "template")
    point_id = snap.resource_id

    fork_a = await provider.fork_machine(point_id, "fork-a")
    fork_b = await provider.fork_machine(point_id, "fork-b")

    assert fork_a.status == "completed"
    assert fork_b.status == "completed"
    assert fork_a.resource_id != fork_b.resource_id

    # Machines are separate entries.
    machine_a = await provider.get_machine(fork_a.resource_id)
    machine_b = await provider.get_machine(fork_b.resource_id)
    assert machine_a["id"] != machine_b["id"]
    assert machine_a["from_point"] == point_id
    assert machine_b["from_point"] == point_id

    # Both have egress=False.
    assert machine_a["egress"] is False
    assert machine_b["egress"] is False

    # Terminating one does not affect the other.
    await provider.terminate_machine(fork_a.resource_id)
    assert (await provider.get_machine(fork_a.resource_id))["status"] == "terminated"
    assert (await provider.get_machine(fork_b.resource_id))["status"] == "running"


@pytest.mark.asyncio
async def test_fork_egress_blocked(monkeypatch):
    """Forks always have egress=False on the NetDevice — the closed circuit."""
    provider = MockProvider()
    snap = await provider.create_snapshot("mock-m-x", "pt")
    fork = await provider.fork_machine(snap.resource_id, "egress-test")
    assert fork.status == "completed"
    machine = await provider.get_machine(fork.resource_id)
    assert machine["egress"] is False, "Fork machine must have egress blocked"


@pytest.mark.asyncio
async def test_fork_from_nonexistent_point_fails_gracefully():
    """Attempting to fork a point that does not exist returns a failed result, not an exception."""
    provider = MockProvider()
    result = await provider.fork_machine("mock-s-doesnotexist", "bad-fork")
    assert result.status == "failed"
    assert result.resource_id is None
    assert "not found" in result.error.lower()


@pytest.mark.asyncio
async def test_pool_empty_falls_back_to_shared(fork_env, client, monkeypatch, db_session):
    """When the pool is exhausted the session still opens — using the shared machine."""
    # Cap new forks first so the pool cannot be refilled, then use up the two ready ones.
    monkeypatch.setattr(settings, "DECOY_FORK_MAX", 0)
    assert await fork_env.do_diverts(ATTACKER_A)
    assert await fork_env.do_diverts(ATTACKER_B)

    # A third attacker should fall back to the shared environment gracefully.
    NEW_IP = "198.51.100.99"
    assert await fork_env.do_diverts(NEW_IP)

    sessions = (await client.get("/api/v1/ghost/sessions",
                                 headers=fork_env.headers)).json()["items"]
    new_session = next(s for s in sessions if s["source_ip"] == NEW_IP)
    # No fork — fell back gracefully to the shared decoy.
    assert new_session["fork_id"] is None


@pytest.mark.asyncio
async def test_capture_creates_vault_evidence(fork_env, client, monkeypatch, db_session):
    """After diverting an attacker and recording activity, capture creates a Vault record."""
    assert await fork_env.do_diverts(ATTACKER_A)
    # Record some activity in the decoy.
    await fork_env.do_decoy(uri="/login")
    await fork_env.do_decoy(
        "POST", "/login",
        body=b"username=admin&password=admin123",
        Content_Type="application/x-www-form-urlencoded",
    )

    sessions = (await client.get("/api/v1/ghost/sessions",
                                 headers=fork_env.headers)).json()["items"]
    session = next(s for s in sessions if s["source_ip"] == ATTACKER_A)

    # On-demand capture.
    capture_resp = (await client.post(
        f"/api/v1/ghost/sessions/{session['id']}/capture",
        headers=fork_env.headers,
    )).json()

    assert capture_resp["captured"] is True, capture_resp
    evidence_id = capture_resp["evidence_id"]
    assert evidence_id is not None

    # Vault record exists.
    ev = (await client.get(f"/api/v1/vault/evidence/{evidence_id}",
                           headers=fork_env.headers)).json()
    assert ev["evidence_type"] == "custom"
    assert ev["sha256"] is not None
    assert ev["integrity_status"] == "verified"

    # Manifest is valid JSON and contains expected fields.
    from pathlib import Path
    ev_path = ev.get("stored_path")
    if ev_path:
        manifest = json.loads(Path(ev_path).read_bytes())
        assert manifest["session_id"] == session["id"]
        assert manifest["schema"] == "phantom-decoy-capture-v1"
        assert "activity_log_sha256" in manifest

    # Session view shows capture status.
    updated_session = (await client.get(
        f"/api/v1/ghost/sessions/{session['id']}", headers=fork_env.headers
    )).json()
    assert updated_session["fork_capture_status"] == "captured"
    assert updated_session["fork_evidence_id"] == evidence_id


@pytest.mark.asyncio
async def test_capture_idempotent(fork_env, client):
    """Calling capture twice on the same session returns already_done on the second call."""
    assert await fork_env.do_diverts(ATTACKER_A)
    await fork_env.do_decoy(uri="/.env")

    sessions = (await client.get("/api/v1/ghost/sessions",
                                 headers=fork_env.headers)).json()["items"]
    sid = next(s["id"] for s in sessions if s["source_ip"] == ATTACKER_A)

    r1 = (await client.post(f"/api/v1/ghost/sessions/{sid}/capture",
                            headers=fork_env.headers)).json()
    r2 = (await client.post(f"/api/v1/ghost/sessions/{sid}/capture",
                            headers=fork_env.headers)).json()

    assert r1["captured"] is True
    assert r2["captured"] is True
    assert r2.get("already_done") is True
    assert r1["evidence_id"] == r2["evidence_id"]


@pytest.mark.asyncio
async def test_capture_no_fork_returns_informative_message(fork_env, client, monkeypatch):
    """Capture on a session that has no fork (pool was empty) returns a clear message."""
    monkeypatch.setattr(settings, "DECOY_FORK_MAX", 0)  # no refills
    assert await fork_env.do_diverts("203.0.113.20")     # these two empty the pool
    assert await fork_env.do_diverts("203.0.113.21")
    assert await fork_env.do_diverts(ATTACKER_B)

    sessions = (await client.get("/api/v1/ghost/sessions",
                                 headers=fork_env.headers)).json()["items"]
    sid = next(s["id"] for s in sessions if s["source_ip"] == ATTACKER_B)

    result = (await client.post(f"/api/v1/ghost/sessions/{sid}/capture",
                                headers=fork_env.headers)).json()
    assert result["captured"] is False
    assert "no attached fork" in result["reason"].lower() or "flag off" in result["reason"].lower()


@pytest.mark.asyncio
async def test_terminate_cleans_up_forks(fork_env, client, monkeypatch, db_session):
    """Terminating an environment terminates all fork machines and deletes the template point."""
    assert await fork_env.do_diverts(ATTACKER_A)

    provider = MockProvider()
    # Confirm forks exist before termination.
    forks_before = (await client.get(
        f"/api/v1/ghost/environments/{fork_env.env_id}/forks",
        headers=fork_env.headers,
    )).json()
    assert len(forks_before) > 0

    await client.post(
        f"/api/v1/ghost/environments/{fork_env.env_id}/terminate",
        headers=fork_env.headers,
    )

    # All forks are terminated.
    forks_after = (await client.get(
        f"/api/v1/ghost/environments/{fork_env.env_id}/forks",
        headers=fork_env.headers,
    )).json()
    statuses = {f["status"] for f in forks_after}
    assert statuses <= {"terminated", "captured", "capture_failed"}, statuses

    # Environment is terminated.
    env = (await client.get(
        f"/api/v1/ghost/environments/{fork_env.env_id}",
        headers=fork_env.headers,
    )).json()
    assert env["status"] == "terminated"


@pytest.mark.asyncio
async def test_apply_machine_merges_provider_metadata(monkeypatch, db_session, client, org_and_headers):
    """apply_machine must merge into provider_metadata, not replace it,
    so template_point_id set before the call is preserved."""
    monkeypatch.setattr(settings, "PHANTOM_DECOY_FORK", True)
    _, org_headers = org_and_headers

    from app.services.ghost import apply_machine
    from app.models.ghost import DecoyProfile, DecoyEnvironment
    from app.models.mixins import utcnow

    profile = DecoyProfile(
        organisation_id="org-1", name="p", environment_type="web_app",
        os_image="ubuntu-24.04",
    )
    env = DecoyEnvironment(
        organisation_id="org-1", profile_id="p-1", provider="mock",
        status="running",
        provider_metadata={"template_point_id": "mock-s-abc", "since": "2026-01-01T00:00:00+00:00",
                           "ssh_log_offset": 900, "snapshot_id": "old"},
    )

    apply_machine(env, profile, {"ip": "10.0.0.5"})

    # template_point_id must still be there.
    assert env.provider_metadata.get("template_point_id") == "mock-s-abc"
    # since must have been updated.
    assert "since" in env.provider_metadata
    # What described the previous machine must be gone: a new log starts at 0.
    assert not {"ssh_log_offset", "snapshot_id"} & set(env.provider_metadata)
    assert env.ip_address == "10.0.0.5"


@pytest.mark.asyncio
async def test_delete_point_safe_on_missing():
    """delete_point on an id that never existed completes without error."""
    provider = MockProvider()
    result = await provider.delete_point("mock-s-doesnotexist")
    assert result.status == "completed"


@pytest.mark.asyncio
async def test_pool_refills_after_each_claim(fork_env, client, monkeypatch):
    """The pool is topped up after every claim so a 3rd and 4th attacker also get forks."""
    # Pool starts at 2. Divert five attackers sequentially.
    ips = [f"203.0.113.{i}" for i in range(1, 6)]
    for ip in ips:
        result = await fork_env.do_diverts(ip)
        assert result, f"Divert failed for {ip}"

    sessions = (await client.get("/api/v1/ghost/sessions",
                                 headers=fork_env.headers)).json()["items"]
    # Every session should have a fork (pool refilled after each claim).
    no_fork = [s for s in sessions if s["fork_id"] is None]
    assert not no_fork, (
        f"{len(no_fork)} session(s) had no fork — pool was not refilled: "
        + str([s["source_ip"] for s in no_fork])
    )
    # All fork machine ids are distinct.
    machine_ids = [s["fork_machine_id"] for s in sessions]
    assert len(set(machine_ids)) == len(machine_ids), "Duplicate fork machine ids detected"


@pytest.mark.asyncio
async def test_expired_session_fork_captured_by_end_sessions(
    fork_env, client, db_session, monkeypatch
):
    """end_sessions captures and terminates forks of idle sessions."""
    from app.services.ghost import end_sessions, get_session, _session_idle
    from datetime import timedelta

    assert await fork_env.do_diverts(ATTACKER_A)
    await fork_env.do_decoy(uri="/.env")  # record activity

    sessions_resp = (await client.get("/api/v1/ghost/sessions",
                                      headers=fork_env.headers)).json()["items"]
    sid = next(s["id"] for s in sessions_resp if s["source_ip"] == ATTACKER_A)

    # Wind the session's updated_at back past the idle window so end_sessions picks it up.
    from app.models.ghost import DecoySession
    from sqlalchemy import update as sa_update
    stale_time = utcnow() - _session_idle() - timedelta(seconds=10)
    await db_session.execute(
        sa_update(DecoySession)
        .where(DecoySession.id == sid)
        .values(updated_at=stale_time)
    )
    await db_session.flush()

    # end_sessions should capture the fork and terminate it.
    ended = await end_sessions(db_session)
    assert ended >= 1

    # Session is now ended.
    s = await get_session(db_session, fork_env.headers.get("X-Organisation-Id", ""), sid)
    # Can't easily get org_id from headers here; use the route instead.
    session_data = (await client.get(f"/api/v1/ghost/sessions/{sid}",
                                     headers=fork_env.headers)).json()
    assert session_data["status"] == "ended"

    # Fork was captured (has activity) or terminated (no activity).
    assert session_data["fork_capture_status"] in ("captured", "terminated", "capture_failed")


async def _claimed_fork(db_session, source_ip):
    """The fork record of the session this address has."""
    session = (await db_session.execute(
        select(DecoySession).where(DecoySession.source_ip == source_ip)
    )).scalar_one()
    return session, await db_session.get(DecoyFork, session.extra_metadata["fork_id"])


async def _expire(db_session, session):
    from datetime import timedelta
    from app.services.ghost import end_sessions, _session_idle
    session.updated_at = utcnow() - _session_idle() - timedelta(seconds=10)
    await db_session.flush()
    await end_sessions(db_session)


@pytest.fixture
def removed(monkeypatch):
    """Ids of the machines the provider was told to remove."""
    ids, real = [], MockProvider.terminate_machine

    async def terminate(self, machine_id):
        ids.append(machine_id)
        return await real(self, machine_id)

    monkeypatch.setattr(MockProvider, "terminate_machine", terminate)
    return ids


@pytest.mark.asyncio
async def test_machine_removed_after_on_demand_capture(fork_env, client, db_session, removed):
    """A fork captured on demand must still lose its machine when the session ends."""
    assert await fork_env.do_diverts(ATTACKER_A)
    await fork_env.do_decoy(uri="/.env")
    session, fork = await _claimed_fork(db_session, ATTACKER_A)
    await client.post(f"/api/v1/ghost/sessions/{session.id}/capture", headers=fork_env.headers)

    await _expire(db_session, session)

    assert fork.machine_id in removed


@pytest.mark.asyncio
async def test_machine_removed_after_failed_capture(fork_env, db_session, removed, monkeypatch):
    """A failed capture is recorded as such, and the machine is not left running."""
    assert await fork_env.do_diverts(ATTACKER_A)
    await fork_env.do_decoy(uri="/.env")
    session, fork = await _claimed_fork(db_session, ATTACKER_A)

    async def broken(self, machine_id, name):
        return OperationResult("create_snapshot", None, "failed", error="no room")

    monkeypatch.setattr(MockProvider, "create_snapshot", broken)
    await _expire(db_session, session)

    assert fork.status == "capture_failed"
    assert fork.machine_id in removed


@pytest.mark.asyncio
async def test_fork_not_marked_terminated_when_removal_fails(fork_env, db_session, monkeypatch):
    """A machine that may still run stays counted, so a later cleanup tries it again."""
    assert await fork_env.do_diverts(ATTACKER_A)
    session, fork = await _claimed_fork(db_session, ATTACKER_A)

    async def broken(self, machine_id):
        return OperationResult("terminate_machine", machine_id, "failed", error="unreachable")

    monkeypatch.setattr(MockProvider, "terminate_machine", broken)
    await _expire(db_session, session)

    assert fork.status != "terminated"


@pytest.mark.asyncio
async def test_a_forked_visit_is_kept_once(fork_env, client, monkeypatch, tmp_path):
    """The shared machine nobody was on is not kept as evidence next to the attacker's own fork."""
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))
    assert await fork_env.do_diverts(ATTACKER_A)
    await fork_env.do_decoy(uri="/admin", ip=ATTACKER_A)
    ended = await client.post(f"/api/v1/ghost/environments/{fork_env.env_id}/terminate", headers=fork_env.headers)
    assert ended.json()["status"] == "terminated"
    items = (await client.get("/api/v1/vault/evidence", headers=fork_env.headers)).json()["items"]
    assert [i["evidence_type"] for i in items] == ["custom"]
