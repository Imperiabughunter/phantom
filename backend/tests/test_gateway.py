"""The gateway: who is diverted, what the decoy gets to see, and what is recorded."""
from __future__ import annotations

import asyncio
import json
import threading
from datetime import datetime, timedelta, timezone
from http.server import ThreadingHTTPServer

import pytest
import pytest_asyncio

from app.decoys.web import Decoy
from app.modules.nerve.provider import MockProvider
from app.services import ghost
from app.core.config import settings

ATTACKER, VISITOR = "203.0.113.7", "198.51.100.9"


@pytest_asyncio.fixture
async def gateway(client, app_and_key, monkeypatch):
    """A running web decoy with a policy that sends risk >= 0.7 to it, and the calls nginx makes."""
    application, key, _, org_headers = app_and_key
    server = ThreadingHTTPServer(("127.0.0.1", 0), Decoy)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    seen = []

    async def exchange(self, machine_id, port, data):
        seen.append(data)
        reader, writer = await asyncio.open_connection(*server.server_address)
        writer.write(data)
        answer = await reader.read()
        writer.close()
        return answer

    monkeypatch.setattr(MockProvider, "exchange", exchange)
    profile = (await client.post("/api/v1/ghost/profiles", headers=org_headers, json={
        "name": "p", "environment_type": "web_app"})).json()
    env = (await client.post("/api/v1/ghost/environments", headers=org_headers, json={
        "profile_id": profile["id"]})).json()
    await client.post("/api/v1/ghost/routing-policies", headers=org_headers, json={
        "application_id": application["id"], "name": "r", "decoy_profile_id": profile["id"],
        "conditions": {"risk_score_threshold": 0.7}})

    class Gateway:
        headers, environment, sent = org_headers, env, seen
        key_headers = {"X-API-Key": key, "X-Phantom-Application": application["id"]}

        async def diverts(self, ip, uri="/"):
            resp = await client.get("/api/v1/gateway/check", headers={
                **self.key_headers, "X-Real-IP": ip, "X-Original-URI": uri})
            assert resp.status_code in (204, 403)
            return resp.status_code == 403

        async def decoy(self, method="GET", uri="/", body=b"", **headers):
            return await client.post("/api/v1/gateway/decoy", content=body, headers={
                **self.key_headers, "X-Real-IP": ATTACKER, "X-Original-URI": uri, "X-Original-Method": method,
                **{k.replace("_", "-"): v for k, v in headers.items()}})

        async def failed_login(self, ip):
            return (await client.post("/api/v1/events", headers=self.key_headers, json={
                "event_type": "authentication_failure", "source_ip": ip})).json()

        async def recorded(self):
            sessions = (await client.get("/api/v1/ghost/sessions", headers=org_headers)).json()["items"]
            return sessions, [a for s in sessions for a in (await client.get(
                f"/api/v1/ghost/sessions/{s['id']}/activity", headers=org_headers)).json()]

        async def terminate(self):
            await client.post(f"/api/v1/ghost/environments/{env['id']}/terminate", headers=org_headers)

    yield Gateway()
    server.shutdown()
    server.server_close()


@pytest.mark.asyncio
async def test_only_suspicious_addresses_are_diverted_and_stay_diverted(gateway):
    assert not await gateway.diverts(ATTACKER)
    assert not await gateway.diverts(VISITOR, "/admin")  # 0.6, below this policy
    assert await gateway.diverts(ATTACKER, "/%2eenv")
    assert await gateway.diverts(ATTACKER, "/")  # and from now on, whatever it asks
    assert not await gateway.diverts(VISITOR)
    assert not await gateway.diverts("not an address", "/.env")
    await gateway.terminate()
    assert not await gateway.diverts(ATTACKER, "/.env")  # no decoy: production


@pytest.mark.asyncio
async def test_a_typo_in_a_password_does_not_divert(gateway):
    for _ in range(4):
        assert (await gateway.failed_login(ATTACKER))["risk_score"] == 0
    assert not await gateway.diverts(ATTACKER)
    assert (await gateway.failed_login(VISITOR))["risk_score"] == 0  # counted per address
    assert (await gateway.failed_login(ATTACKER))["risk_score"] == 0.8
    assert await gateway.diverts(ATTACKER) and not await gateway.diverts(VISITOR)


@pytest.mark.asyncio
async def test_a_visit_to_the_decoy_is_recorded_without_secrets(gateway):
    assert (await gateway.decoy(uri="/.env")).status_code == 502  # not diverted, so no way in
    await gateway.diverts(ATTACKER, "/.env")
    form = {"Content_Type": "application/x-www-form-urlencoded"}
    page = await gateway.decoy(uri="/login")
    assert page.status_code == 200 and "Staff portal" in page.text
    wrong = await gateway.decoy("POST", "/login?token=S3cret", b"username=root&password=Hunter2", **form)
    assert wrong.status_code == 401
    right = await gateway.decoy("POST", "/login", b"username=admin&password=admin123", **form)
    assert right.status_code == 302 and right.headers["location"] == "/admin"
    inside = await gateway.decoy(uri="/admin", Cookie="shop=REAL; " + right.headers["set-cookie"].split(";")[0],
                                 X_Original_Authorization="Bearer REAL")
    assert "svc_backup" in inside.text
    assert not any(b"REAL" in data for data in gateway.sent)
    await gateway.decoy("POST", "/x", json.dumps({"user": {"password": "Hunter2"}, "a": "\0"}).encode())
    await gateway.decoy("POST", "/x", b'--b\r\nname="password"\r\n\r\nHunter2\r\n--b--')
    assert (await gateway.decoy("POST", "/x", b"x" * 70000)).status_code == 413

    sessions, activity = await gateway.recorded()
    assert [(s["source_ip"], s["activity_count"]) for s in sessions] == [(ATTACKER, 7)]
    assert [a["activity_type"] for a in activity].count("login_attempt") == 2
    text = json.dumps(activity)
    assert "Hunter2" not in text and "S3cret" not in text and "admin123" not in text
    assert "root" in text and "/admin" in text


@pytest.mark.asyncio
async def test_request_line_cannot_be_split(gateway):
    await gateway.diverts(ATTACKER, "/.env")
    await gateway.decoy("GET / HTTP/1.0 X", "http://elsewhere/ x")
    assert gateway.sent[-1].startswith(b"GET / HTTP/1.0\r\n")


@pytest.mark.asyncio
async def test_a_dead_decoy_is_a_502(gateway, monkeypatch):
    await gateway.diverts(ATTACKER, "/.env")
    for answer in (b"", b"nonsense", b"HTTP/1.0 200 OK\r\nContent-Length: 99\r\n\r\nshort"):
        async def exchange(*_):
            return answer
        monkeypatch.setattr(MockProvider, "exchange", exchange)
        assert (await gateway.decoy()).status_code == 502


@pytest.mark.asyncio
async def test_a_flood_is_counted_but_not_kept(gateway, monkeypatch):
    monkeypatch.setattr(settings, "DECOY_MAX_ACTIVITY", 3)
    await gateway.diverts(ATTACKER, "/.env")
    for _ in range(5):
        await gateway.decoy()
    sessions, activity = await gateway.recorded()
    assert sessions[0]["activity_count"] == 5 and len(activity) == 3


@pytest.mark.asyncio
async def test_ssh_log_becomes_sessions(client, org_and_headers, db_session, monkeypatch):
    org, headers = org_and_headers
    now = datetime.now(timezone.utc) + timedelta(seconds=1)

    def line(event, when=now, **fields):
        return json.dumps({"eventid": event, "timestamp": when.isoformat(), "src_ip": ATTACKER, **fields}).encode()

    log = b"\n".join([
        line("cowrie.login.failed", now - timedelta(days=1), username="old", password="x"),
        line("cowrie.login.success", username="root", password="toor"),
        b"not json", b"[]", line("cowrie.login.failed", src_ip="nonsense"),
        line("cowrie.command.input", input="cat /etc/passwd\0"),
    ]) + b"\n" + line("cowrie.command.input", input="half a li")[:-9]

    async def read_file(self, machine_id, path, offset):
        return log[offset:]

    monkeypatch.setattr(MockProvider, "read_file", read_file)
    profile = (await client.post("/api/v1/ghost/profiles", headers=headers, json={
        "name": "p", "environment_type": "ssh_server"})).json()
    env_id = (await client.post("/api/v1/ghost/environments", headers=headers, json={
        "profile_id": profile["id"]})).json()["id"]
    env = await ghost.get_environment(db_session, org["id"], env_id)
    assert await ghost.collect_ssh(db_session, env) == 2
    assert await ghost.collect_ssh(db_session, env) == 0  # nothing twice
    await client.post(f"/api/v1/ghost/environments/{env_id}/terminate", headers=headers)

    session, = (await client.get("/api/v1/ghost/sessions", headers=headers)).json()["items"]
    assert (session["protocol"], session["status"], session["activity_count"]) == ("ssh", "ended", 2)
    activity = (await client.get(f"/api/v1/ghost/sessions/{session['id']}/activity", headers=headers)).json()
    assert [a["activity_type"] for a in activity] == ["login_attempt", "ssh_command"]
    assert activity[0]["details"] == {"username": "root", "password": "toor", "success": True}
