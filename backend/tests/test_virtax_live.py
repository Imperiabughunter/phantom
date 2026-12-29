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
