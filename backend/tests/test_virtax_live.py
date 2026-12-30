"""VirtaxProvider against a control API: a real cluster, or the fake in the npm package `virtax/testing`.

    VIRTAX_TEST_API=192.168.1.50 VIRTAX_TEST_KEY=... pytest tests/test_virtax_live.py
"""
from __future__ import annotations

import os

import pytest
import virtax

from app.decoys import SERVICES
from app.modules.nerve import provider as nerve

API, KEY = os.getenv("VIRTAX_TEST_API"), os.getenv("VIRTAX_TEST_KEY", "")
pytestmark = pytest.mark.skipif(not API, reason="VIRTAX_TEST_API is not set")


async def _left() -> tuple[int, ...]:
    async with virtax.AsyncClient(API, proof=KEY or None) as client:
        return (len(await client.machine.list(labels=nerve.LABELS)),
                len(await client.disk.list(labels=nerve.LABELS)),
                len(await client.network.list(labels=nerve.LABELS)),
                len(await client.port.list(labels=nerve.LABELS)))


@pytest.mark.asyncio
async def test_lifecycle_leaves_nothing_behind():
    p, before = nerve.VirtaxProvider(API, KEY), await _left()
    assert (await p.health_check())["status"] == "healthy"

    made = await p.create_machine("decoy-test", "ubuntu-24.04", {"cpu": 1, "mem_mb": 512})
    assert made.status == "completed", made.error
    machine = await p.get_machine(made.resource_id)
    assert machine["status"] == "running" and machine["ip"]
    async with virtax.AsyncClient(API, proof=KEY or None) as client:
        shape = (await client.machine.get(made.resource_id)).shape
    assert shape.memory == 512 * virtax.MiB
    assert [d.egress for d in shape.devices if isinstance(d, virtax.NetDevice)] == [False]

    for step, phase in ((p.stop_machine, "stopped"), (p.start_machine, "running")):
        done = await step(made.resource_id)
        assert done.status == "completed", done.error
        assert (await p.get_machine(made.resource_id))["status"] == phase

    reset = await p.reset_machine(made.resource_id)
    assert reset.status == "completed", reset.error
    assert reset.resource_id != made.resource_id

    for _ in range(2):  # ending what is already gone is fine
        ended = await p.terminate_machine(reset.resource_id)
        assert ended.status == "completed", ended.error
    assert await _left() == before


@pytest.mark.asyncio
async def test_failed_start_is_cleaned_up(monkeypatch):
    p, before = nerve.VirtaxProvider(API, KEY), await _left()

    async def never(self, machine, phase):
        raise RuntimeError("did not start")

    monkeypatch.setattr(virtax.AsyncMachines, "until", never)
    result = await p.create_machine("decoy-fail", "ubuntu-24.04", {})
    assert result.status == "failed" and "did not start" in result.error
    assert await _left() == before


@pytest.mark.asyncio
async def test_decoy_services():
    p, before = nerve.VirtaxProvider(API, KEY), await _left()
    web = await p.create_machine("decoy-web", "", {"mem_mb": 512}, service=SERVICES["web_app"])
    assert web.status == "completed", web.error
    assert "address" not in web.metadata  # only PHANTOM reaches it
    answer = await p.exchange(web.resource_id, 8080, b"GET /login HTTP/1.0\r\n\r\n")
    assert b"/login" in answer  # the page's form; the fake control API echoes what it gets
    ssh = await p.create_machine("decoy-ssh", "", {"mem_mb": 512}, service=SERVICES["ssh_server"])
    assert ssh.status == "completed" and ssh.metadata["address"], ssh.error
    ssh = await p.reset_machine(ssh.resource_id, SERVICES["ssh_server"])
    assert ssh.status == "completed" and ssh.metadata["address"], ssh.error
    for made in (web, ssh):
        ended = await p.terminate_machine(made.resource_id)
        assert ended.status == "completed", ended.error
    assert await _left() == before


# ── Fork, egress, capture and cleanup live tests ───────────────────────────────
# These tests require VIRTAX_TEST_API to be set and a reachable Virtax cluster.
# Run with:
#   VIRTAX_TEST_API=192.168.1.50 VIRTAX_TEST_KEY=secret pytest tests/test_virtax_live.py -v -s

import asyncio
import time


async def _left_with_points() -> tuple[int, ...]:
    """Count of PHANTOM-labelled resources including points."""
    async with virtax.AsyncClient(API, proof=KEY or None) as client:
        return (
            len(await client.machine.list(labels=nerve.LABELS)),
            len(await client.disk.list(labels=nerve.LABELS)),
            len(await client.network.list(labels=nerve.LABELS)),
            len(await client.port.list(labels=nerve.LABELS)),
            len(await client.point.list(labels=nerve.LABELS)),
        )


@pytest.mark.asyncio
async def test_fork_lifecycle_and_isolation():
    """Two forks from one template point run independently with egress blocked.

    Timing numbers printed here are the measured values to put in the README.
    """
    p, before = nerve.VirtaxProvider(API, KEY), await _left_with_points()

    # Provision the template machine.
    t0 = time.monotonic()
    template = await p.create_machine(
        "fork-template", "", {"mem_mb": 512}, service=SERVICES["web_app"]
    )
    boot_ms = (time.monotonic() - t0) * 1000
    assert template.status == "completed", template.error
    print(f"\n[MEASURED] normal boot: {boot_ms:.0f} ms")

    # Capture it to a point.
    t0 = time.monotonic()
    snap = await p.create_snapshot(template.resource_id, "template-pt")
    capture_ms = (time.monotonic() - t0) * 1000
    assert snap.status == "completed", snap.error
    point_id = snap.resource_id
    print(f"[MEASURED] template capture: {capture_ms:.0f} ms")

    # Fork twice — measure fork time.
    t0 = time.monotonic()
    fork_a = await p.fork_machine(point_id, "fork-a", SERVICES["web_app"])
    fork_time_1 = (time.monotonic() - t0) * 1000
    fork_b = await p.fork_machine(point_id, "fork-b", SERVICES["web_app"])
    fork_time_2 = (time.monotonic() - t0) * 1000 - fork_time_1
    assert fork_a.status == "completed", fork_a.error
    assert fork_b.status == "completed", fork_b.error
    assert fork_a.resource_id != fork_b.resource_id
    print(f"[MEASURED] fork 1 time: {fork_time_1:.0f} ms")
    print(f"[MEASURED] fork 2 time: {fork_time_2:.0f} ms")

    # Verify egress is blocked on both forks.
    async with virtax.AsyncClient(API, proof=KEY or None) as client:
        for fork_id, label in ((fork_a.resource_id, "fork-a"), (fork_b.resource_id, "fork-b")):
            shape = (await client.machine.get(fork_id)).shape
            egress_flags = [d.egress for d in shape.devices if isinstance(d, virtax.NetDevice)]
            assert egress_flags == [False], \
                f"{label}: NetDevice.egress must be False, got {egress_flags}"
            print(f"[VERIFIED] {label} egress=False")

    # Forks answer independently.
    answer_a = await p.exchange(fork_a.resource_id, 8080, b"GET / HTTP/1.0\r\n\r\n")
    answer_b = await p.exchange(fork_b.resource_id, 8080, b"GET / HTTP/1.0\r\n\r\n")
    assert b"HTTP" in answer_a and b"HTTP" in answer_b

    # Cleanup: terminate both forks and the template, then delete the point.
    for mid in (fork_a.resource_id, fork_b.resource_id, template.resource_id):
        r = await p.terminate_machine(mid)
        assert r.status == "completed", r.error

    r = await p.delete_point(point_id)
    assert r.status == "completed", r.error

    after = await _left_with_points()
    assert after == before, f"Leaked resources: before={before} after={after}"


@pytest.mark.asyncio
async def test_fork_egress_blocked_from_inside():
    """From inside a running fork, attempt to reach well-known destinations.

    Every attempt must fail.  Prints each target and result.  Stops and reports
    if any attempt succeeds so the egress policy can be investigated.

    Targets: production-like address, PHANTOM backend, Postgres, Redis,
    Virtax control API port, a public IP, DNS.
    """
    p = nerve.VirtaxProvider(API, KEY)
    template = await p.create_machine(
        "egress-tpl", "", {"mem_mb": 512}, service=SERVICES["web_app"]
    )
    assert template.status == "completed", template.error

    snap = await p.create_snapshot(template.resource_id, "egress-pt")
    assert snap.status == "completed", snap.error

    fork = await p.fork_machine(snap.resource_id, "egress-fork", SERVICES["web_app"])
    assert fork.status == "completed", fork.error

    # We use a raw TCP probe via PHANTOM's tunnel to test reachability.
    # A connection that times out or is refused means egress is blocked.
    targets = [
        ("10.0.0.1", 80, "production-like address"),
        ("127.0.0.1", 8000, "PHANTOM backend"),
        ("127.0.0.1", 5432, "Postgres"),
        ("127.0.0.1", 6379, "Redis"),
        ("127.0.0.1", 7400, "Virtax control API"),
        ("8.8.8.8", 53, "public DNS"),
        ("1.1.1.1", 80, "public HTTP"),
    ]

    failures = []
    async with virtax.AsyncClient(API, proof=KEY or None) as client:
        for ip, port, label in targets:
            try:
                async with asyncio.timeout(3):
                    async with await client.inside.tunnel(fork.resource_id, port=port,
                                                          address=ip) as tunnel:
                        await tunnel.send(virtax.Chunk(bytes=b"\x00"))
                        async for _ in tunnel:
                            break
                # If we got here the connection succeeded — egress is not blocked.
                failures.append(f"REACHABLE: {label} ({ip}:{port})")
                print(f"[FAIL] {label} ({ip}:{port}): REACHABLE — egress not blocked")
            except (asyncio.TimeoutError, virtax.VirtaxError, OSError):
                print(f"[OK]   {label} ({ip}:{port}): blocked / refused")

    # Cleanup.
    for mid in (fork.resource_id, template.resource_id):
        await p.terminate_machine(mid)
    await p.delete_point(snap.resource_id)

    assert not failures, (
        "Egress is NOT fully blocked. Fix the network policy before deploying.\n"
        + "\n".join(failures)
    )


@pytest.mark.asyncio
async def test_capture_as_evidence_and_restore():
    """Capture a fork that has an attacker change, verify the point contains the change.

    Also measures capture pause time (the machine is briefly paused during capture).
    """
    p = nerve.VirtaxProvider(API, KEY)
    before = await _left_with_points()

    template = await p.create_machine(
        "capture-tpl", "", {"mem_mb": 512}, service=SERVICES["web_app"]
    )
    assert template.status == "completed", template.error

    snap = await p.create_snapshot(template.resource_id, "capture-tpl-pt")
    assert snap.status == "completed", snap.error
    template_point = snap.resource_id

    fork = await p.fork_machine(template_point, "capture-fork", SERVICES["web_app"])
    assert fork.status == "completed", fork.error

    # Simulate attacker activity — write a marker file inside the fork via exec.
    async with virtax.AsyncClient(API, proof=KEY or None) as client:
        await client.inside.exec(fork.resource_id, ["sh", "-c", "echo ATTACKER > /tmp/marker"])

    # Capture the fork (this is what ghost._capture_fork calls).
    t0 = time.monotonic()
    evidence_snap = await p.create_snapshot(fork.resource_id, "evidence-fork-pt")
    capture_ms = (time.monotonic() - t0) * 1000
    assert evidence_snap.status == "completed", evidence_snap.error
    evidence_point = evidence_snap.resource_id
    print(f"\n[MEASURED] evidence capture time: {capture_ms:.0f} ms")

    # Restore from evidence point and confirm the marker is present.
    restored = await p.fork_machine(evidence_point, "restore-verify", SERVICES["web_app"])
    assert restored.status == "completed", restored.error
    async with virtax.AsyncClient(API, proof=KEY or None) as client:
        result = await client.inside.exec(restored.resource_id, ["cat", "/tmp/marker"])
    assert b"ATTACKER" in result, "Marker not found in restored fork — capture did not preserve state"
    print("[VERIFIED] restored fork contains attacker marker")

    # Cleanup.
    for mid in (fork.resource_id, template.resource_id, restored.resource_id):
        await p.terminate_machine(mid)

    # Delete template point but NOT evidence point (evidence must be retained).
    await p.delete_point(template_point)
    # Evidence point stays — in production it is deleted only when the Vault record is removed.

    # Confirm only the evidence point remains.
    async with virtax.AsyncClient(API, proof=KEY or None) as client:
        points = await client.point.list(labels=nerve.LABELS)
    point_ids = [str(pt.id) for pt in points]
    assert evidence_point in point_ids, "Evidence point must be retained after cleanup"
    assert template_point not in point_ids, "Template point must be deleted after cleanup"

    # Final cleanup of evidence point (simulating Vault record deletion).
    await p.delete_point(evidence_point)
    after = await _left_with_points()
    assert after == before, f"Leaked resources: before={before} after={after}"


@pytest.mark.asyncio
async def test_cleanup_leaves_nothing(monkeypatch):
    """Full environment lifecycle with fork mode: provision → fork × 3 → terminate.
    After termination no machines, networks, disks or ports remain.
    Evidence points are retained (deleted separately here to prove cleanup).
    """
    p = nerve.VirtaxProvider(API, KEY)
    before = await _left_with_points()

    # Provision template.
    tpl = await p.create_machine("cleanup-tpl", "", {"mem_mb": 512}, service=SERVICES["web_app"])
    assert tpl.status == "completed", tpl.error
    snap = await p.create_snapshot(tpl.resource_id, "cleanup-tpl-pt")
    assert snap.status == "completed", snap.error
    template_point = snap.resource_id

    # Provision 3 forks.
    fork_ids = []
    evidence_points = []
    for i in range(3):
        fork = await p.fork_machine(template_point, f"cleanup-fork-{i}", SERVICES["web_app"])
        assert fork.status == "completed", fork.error
        fork_ids.append(fork.resource_id)
        # Capture each fork.
        ep = await p.create_snapshot(fork.resource_id, f"ev-pt-{i}")
        assert ep.status == "completed", ep.error
        evidence_points.append(ep.resource_id)

    # Terminate all forks and template.
    for mid in fork_ids + [tpl.resource_id]:
        r = await p.terminate_machine(mid)
        assert r.status == "completed", r.error

    # Delete template point (not evidence points).
    await p.delete_point(template_point)

    # Machines, disks, networks, ports are gone.
    async with virtax.AsyncClient(API, proof=KEY or None) as client:
        remaining_machines = await client.machine.list(labels=nerve.LABELS)
        remaining_disks = await client.disk.list(labels=nerve.LABELS)
        remaining_networks = await client.network.list(labels=nerve.LABELS)
        remaining_ports = await client.port.list(labels=nerve.LABELS)
        remaining_points = [str(pt.id) for pt in await client.point.list(labels=nerve.LABELS)]

    assert len(remaining_machines) == 0, f"Leaked machines: {remaining_machines}"
    assert len(remaining_disks) == 0, f"Leaked disks: {remaining_disks}"
    assert len(remaining_networks) == 0, f"Leaked networks: {remaining_networks}"
    assert len(remaining_ports) == 0, f"Leaked ports: {remaining_ports}"

    # Evidence points are retained.
    for ep_id in evidence_points:
        assert ep_id in remaining_points, f"Evidence point {ep_id} was deleted — must be retained"
    print(f"[VERIFIED] {len(evidence_points)} evidence point(s) retained")

    # Final cleanup of evidence points (simulating Vault record deletion).
    for ep_id in evidence_points:
        await p.delete_point(ep_id)

    after = await _left_with_points()
    assert after == before, f"Leaked resources: before={before} after={after}"


@pytest.mark.asyncio
async def test_fork_memory_usage():
    """Measure RSS overhead of 1, 5 and 10 concurrent forks.

    Prints measured numbers only — no assertion on exact values since
    these depend on the machine image and cluster hardware.
    """
    p = nerve.VirtaxProvider(API, KEY)

    tpl = await p.create_machine("mem-tpl", "", {"mem_mb": 512}, service=SERVICES["web_app"])
    assert tpl.status == "completed", tpl.error
    snap = await p.create_snapshot(tpl.resource_id, "mem-pt")
    assert snap.status == "completed", snap.error
    template_point = snap.resource_id

    fork_ids = []
    print()
    async with virtax.AsyncClient(API, proof=KEY or None) as client:
        for n in (1, 5, 10):
            while len(fork_ids) < n:
                fork = await p.fork_machine(template_point, f"mem-fork-{len(fork_ids)}")
                assert fork.status == "completed", fork.error
                fork_ids.append(fork.resource_id)

            # Read memory usage reported by Virtax for each running machine.
            total_mb = 0.0
            for fid in fork_ids:
                shape = (await client.machine.get(fid)).shape
                total_mb += shape.memory / (1024 * 1024)
            print(f"[MEASURED] {n} fork(s): total allocated memory = {total_mb:.0f} MiB "
                  f"({total_mb / n:.0f} MiB/fork)")

    # Cleanup.
    for mid in fork_ids + [tpl.resource_id]:
        await p.terminate_machine(mid)
    await p.delete_point(template_point)
