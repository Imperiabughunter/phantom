"""Tests for NERVE: infrastructure provider behaviour."""
from __future__ import annotations

import pytest
from app.modules.nerve.provider import MockProvider, VirtaxProvider, reset_provider


@pytest.mark.asyncio
async def test_mock_provider_create_machine():
    provider = MockProvider()
    result = await provider.create_machine(
        name="test-decoy",
        image="ubuntu-24.04",
        resources={"cpu": 1, "mem_mb": 512},
        purpose="decoy",
    )
    assert result.status == "completed"
    assert result.resource_id is not None
    assert result.resource_id.startswith("mock-m-")
    assert result.simulated is True


@pytest.mark.asyncio
async def test_mock_provider_lifecycle():
    provider = MockProvider()
    create = await provider.create_machine("m1", "ubuntu-24.04", {})
    machine_id = create.resource_id

    machine = await provider.get_machine(machine_id)
    assert machine["status"] == "running"

    stop = await provider.stop_machine(machine_id)
    assert stop.status == "completed"
    machine = await provider.get_machine(machine_id)
    assert machine["status"] == "stopped"

    start = await provider.start_machine(machine_id)
    assert start.status == "completed"

    term = await provider.terminate_machine(machine_id)
    assert term.status == "completed"
    machine = await provider.get_machine(machine_id)
    assert machine["status"] == "terminated"


@pytest.mark.asyncio
async def test_mock_provider_health():
    provider = MockProvider()
    health = await provider.health_check()
    assert health["status"] == "healthy"
    assert health["is_simulated"] is True
    # Mock provider message should not claim it is real infrastructure
    assert "mock" in health["message"].lower() or "no real" in health["message"].lower()


@pytest.mark.asyncio
async def test_virtax_provider_reports_unavailable():
    """VirtaxProvider must report failure when the endpoint is unreachable."""
    provider = VirtaxProvider("http://localhost:19999", "fake-key")
    result = await provider.create_machine("test", "ubuntu-24.04", {})
    assert result.status == "failed"
    assert result.error is not None
    # Error should be a real connection error, not a fake message
    assert len(result.error) > 0


@pytest.mark.asyncio
async def test_provider_selection_mock(monkeypatch):
    reset_provider()
    monkeypatch.setenv("PHANTOM_INFRA_PROVIDER", "mock")
    from app.modules.nerve.provider import get_provider
    reset_provider()
    provider = get_provider()
    assert provider.name == "mock"
    assert provider.is_simulated is True
    reset_provider()


@pytest.mark.asyncio
async def test_nerve_health_endpoint(client, org_and_headers):
    org, org_headers = org_and_headers
    resp = await client.get("/api/v1/nerve/health", headers=org_headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["provider"] == "mock"
    assert data["is_simulated"] is True
    assert data["status"] == "healthy"
