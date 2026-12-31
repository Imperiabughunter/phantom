"""One attack, end to end, on a real Virtax cluster. Exits non-zero if any step fails.

    VIRTAX_API=<node address> VIRTAX_API_KEY=<key> python scripts/virtax_proof.py

Runs PHANTOM's API in this process on a temporary SQLite database, so it needs neither
Postgres nor Redis: only a Virtax cluster and backend/requirements.txt.
"""
from __future__ import annotations

import asyncio
import os
import sys
import tempfile
import time

BACKEND = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "backend")
sys.path.insert(0, BACKEND)

if not os.getenv("VIRTAX_API"):
    sys.exit("Set VIRTAX_API (a control node's address, no scheme or port) and VIRTAX_API_KEY.")

WORK = tempfile.mkdtemp(prefix="phantom-proof-")
os.environ.update(
    PHANTOM_INFRA_PROVIDER="virtax",
    PHANTOM_DECOY_FORK="true",
    DECOY_FORK_POOL_SIZE="2",
    UPLOAD_DIR=os.path.join(WORK, "uploads"),
    REDIS_URL="redis://127.0.0.1:1/0",  # not needed: PHANTOM treats its cache as best effort
    APP_DEBUG="false",
    LOG_LEVEL="ERROR",
)

import httpx
import virtax
from sqlalchemy.dialects.sqlite.base import SQLiteTypeCompiler
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.database.base import Base, get_db
from app.main import app
from app.modules.nerve import provider as nerve

SQLiteTypeCompiler.visit_JSONB = lambda self, type_, **kw: "JSON"
engine = create_async_engine(f"sqlite+aiosqlite:///{os.path.join(WORK, 'proof.db')}")
Session = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)


async def database():
    async with Session() as db:
        yield db
        await db.commit()


app.dependency_overrides[get_db] = database

failures: list[str] = []


def check(label: str, passed: bool, detail: str = "", since: float | None = None) -> bool:
    took = f"  ({time.monotonic() - since:.2f} s)" if since else ""
    print(f"[{'PASS' if passed else 'FAIL'}] {label}{took}  {detail}", flush=True)
    if not passed:
        failures.append(label)
    return passed


async def on_cluster() -> dict[str, int]:
    """What PHANTOM has on the cluster. Frozen disks belong to retained points."""
    async with virtax.AsyncClient(os.environ["VIRTAX_API"], proof=os.getenv("VIRTAX_API_KEY") or None) as c:
        return {
            "machines": len(await c.machine.list(labels=nerve.LABELS)),
            "networks": len(await c.network.list(labels=nerve.LABELS)),
            "disks": len([d for d in await c.disk.list(labels=nerve.LABELS) if not d.frozen]),
            "points": len(await c.point.list(labels=nerve.LABELS)),
        }


async def machine_id(name: str) -> str | None:
    """The cluster's own id for the machine of this name."""
    async with virtax.AsyncClient(os.environ["VIRTAX_API"], proof=os.getenv("VIRTAX_API_KEY") or None) as c:
        return next((str(m.id) for m in await c.machine.list(labels=nerve.LABELS) if m.name == name), None)


async def ok(request) -> dict:
    answer = await request
    if answer.status_code >= 300:
        raise RuntimeError(f"{answer.request.url.path} answered {answer.status_code}: {answer.text[:300]}")
    return answer.json()


async def attack(client: httpx.AsyncClient, before: dict[str, int]) -> None:
    password = "Proof-" + os.urandom(12).hex() + "1!"
    account = {"email": "proof@example.com", "password": password}
    await ok(client.post("/auth/register", json={**account, "full_name": "Proof"}))
    token = (await ok(client.post("/auth/login", json=account)))["access_token"]
    client.headers["Authorization"] = f"Bearer {token}"
    org = await ok(client.post("/organisations", json={"name": "Proof", "slug": "proof"}))
    client.headers["X-Organisation-Id"] = org["id"]
    application = await ok(client.post("/applications", json={"name": "App", "environment": "production"}))
    key = (await ok(client.post("/api-keys", json={
        "name": "proof", "application_id": application["id"], "permissions": ["*"]})))["plaintext_key"]
    profile = await ok(client.post("/ghost/profiles", json={"name": "web", "environment_type": "web_app"}))

    started = time.monotonic()
    env = await ok(client.post("/ghost/environments", json={"profile_id": profile["id"]}))
    env_url = f"/ghost/environments/{env['id']}"
    try:
        if not check("decoy microVM provisioned and captured to a point",
                     env["status"] == "running" and bool(env["template_point_id"]),
                     f"vm={await machine_id('decoy-' + env['id'][:8])} ip={env['ip_address']} "
                     f"point={env['template_point_id']}",
                     started):
            return
        forks = await ok(client.get(f"{env_url}/forks"))
        check("warm fork pool", [f["status"] for f in forks] == ["ready", "ready"], f"{len(forks)} forks ready")
        await ok(client.post("/ghost/routing-policies", json={
            "application_id": application["id"], "name": "r", "decoy_profile_id": profile["id"],
            "conditions": {"risk_score_threshold": 0.7}}))

        gate = {"X-API-Key": key, "X-Phantom-Application": application["id"]}
        attackers = ["203.0.113.10", "203.0.113.11"]
        for ip in attackers:
            answer = await client.get("/gateway/check", headers={
                **gate, "X-Real-IP": ip, "X-Original-URI": "/.env"})
            # Not timed: in process, the call also waits for the pool refill that follows the answer.
            check(f"gateway diverts {ip}", answer.status_code == 403, f"status={answer.status_code}")
        started = time.monotonic()
        answer = await client.get("/gateway/check", headers={**gate, "X-Real-IP": attackers[0]})
        check("gateway decision for a known attacker (database, no Redis)",
              answer.status_code == 403, f"status={answer.status_code}", started)

        sessions = (await ok(client.get("/ghost/sessions")))["items"]
        machines = {s["source_ip"]: s["fork_machine_id"] for s in sessions}
        check("each attacker has a microVM of their own",
              len(set(machines.values())) == 2 and all(machines.values()), str(machines))

        started = time.monotonic()
        page = await client.post("/gateway/decoy", headers={
            **gate, "X-Real-IP": attackers[0], "X-Original-URI": "/login", "X-Original-Method": "GET"})
        check("request answered from inside the fork", page.status_code == 200,
              f"status={page.status_code} bytes={len(page.content)}", started)

        session = next(s for s in sessions if s["source_ip"] == attackers[0])
        started = time.monotonic()
        captured = await ok(client.post(f"/ghost/sessions/{session['id']}/capture"))
        if check("fork captured as evidence", captured.get("captured") is True,
                 f"point={captured.get('point_id')}", started):
            evidence = await ok(client.get(f"/vault/evidence/{captured['evidence_id']}"))
            check("evidence integrity", evidence["integrity_status"] == "verified",
                  f"sha256={evidence['sha256']}")
    finally:
        started = time.monotonic()
        ended = await ok(client.post(f"{env_url}/terminate"))
        after = await on_cluster()
        left = {kind: after[kind] - before[kind] for kind in after}
        check("torn down, nothing left running",
              ended["status"] == "terminated" and not (left["machines"] or left["networks"] or left["disks"]),
              f"left over: {left} (points are retained evidence)", started)


async def main() -> None:
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    before = await on_cluster()
    transport = httpx.ASGITransport(app=app)
    try:
        async with httpx.AsyncClient(transport=transport, base_url="http://phantom/api/v1", timeout=300) as client:
            await attack(client, before)
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
    print(f"\n{'FAILED: ' + ', '.join(failures) if failures else 'All steps passed.'}")
    sys.exit(1 if failures else 0)
