"""NERVE infrastructure provider abstraction.

Only NERVE talks to Virtax. Two providers exist:
- MockProvider: simulated lifecycle, clearly labelled.
- VirtaxProvider: calls the configured Virtax control API over HTTP/gRPC bridge.
"""
from __future__ import annotations

import uuid
from abc import ABC, abstractmethod
from datetime import datetime, timezone
from typing import Any, Optional


class OperationResult:
    def __init__(
        self,
        operation: str,
        resource_id: Optional[str],
        status: str,
        error: Optional[str] = None,
        metadata: Optional[dict[str, Any]] = None,
    ):
        self.operation_id = str(uuid.uuid4())
        self.operation = operation
        self.resource_id = resource_id
        self.status = status  # completed | failed
        self.error = error
        self.metadata = metadata or {}
        self.timestamp = datetime.now(timezone.utc).isoformat()

    def to_dict(self) -> dict[str, Any]:
        return {
            "operation_id": self.operation_id,
            "operation": self.operation,
            "resource_id": self.resource_id,
            "status": self.status,
            "error": self.error,
            "metadata": self.metadata,
            "timestamp": self.timestamp,
            "provider": getattr(self, "provider", "unknown"),
            "simulated": getattr(self, "simulated", False),
        }


class BaseProvider(ABC):
    name: str = "base"
    is_simulated: bool = False

    # Machine lifecycle
    @abstractmethod
    async def create_machine(
        self, name: str, image: str, resources: dict[str, Any], purpose: str = "decoy"
    ) -> OperationResult:
        ...

    @abstractmethod
    async def get_machine(self, machine_id: str) -> dict[str, Any]:
        ...

    @abstractmethod
    async def list_machines(self) -> list[dict[str, Any]]:
        ...

    @abstractmethod
    async def stop_machine(self, machine_id: str) -> OperationResult:
        ...

    @abstractmethod
    async def start_machine(self, machine_id: str) -> OperationResult:
        ...

    @abstractmethod
    async def terminate_machine(self, machine_id: str) -> OperationResult:
        ...

    async def reset_machine(self, machine_id: str) -> OperationResult:
        return await self.terminate_machine(machine_id)

    # Storage
    @abstractmethod
    async def create_disk(self, name: str, size_gb: int) -> OperationResult:
        ...

    @abstractmethod
    async def create_snapshot(self, machine_id: str, name: str) -> OperationResult:
        ...

    # Network
    @abstractmethod
    async def create_network(self, name: str, isolated: bool = True) -> OperationResult:
        ...

    # Health
    @abstractmethod
    async def health_check(self) -> dict[str, Any]:
        ...


# ── Mock provider ──────────────────────────────────────────────────────────────

class MockProvider(BaseProvider):
    """Simulated infrastructure. Every result is labelled simulated=True."""
    name = "mock"
    is_simulated = True

    def __init__(self):
        self._machines: dict[str, dict[str, Any]] = {}
        self._disks: dict[str, dict[str, Any]] = {}
        self._networks: dict[str, dict[str, Any]] = {}
        self._snapshots: dict[str, dict[str, Any]] = {}

    async def create_machine(self, name, image, resources, purpose="decoy"):
        machine_id = f"mock-m-{uuid.uuid4().hex[:12]}"
        self._machines[machine_id] = {
            "id": machine_id,
            "name": name,
            "image": image,
            "purpose": purpose,
            "status": "running",
            "ip": f"10.60.{len(self._machines) % 255}.{(len(self._machines)*7) % 254 + 1}",
            "resources": resources,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        result = OperationResult("create_machine", machine_id, "completed",
                                 metadata={"simulated": True})
        result.provider = self.name
        result.simulated = True
        return result

    async def get_machine(self, machine_id):
        m = self._machines.get(machine_id)
        if not m:
            return {"id": machine_id, "status": "not_found"}
        return m

    async def list_machines(self):
        return list(self._machines.values())

    async def stop_machine(self, machine_id):
        if machine_id in self._machines:
            self._machines[machine_id]["status"] = "stopped"
        result = OperationResult("stop_machine", machine_id, "completed",
                                 metadata={"simulated": True})
        result.provider = self.name
        result.simulated = True
        return result

    async def start_machine(self, machine_id):
        if machine_id in self._machines:
            self._machines[machine_id]["status"] = "running"
        result = OperationResult("start_machine", machine_id, "completed",
                                 metadata={"simulated": True})
        result.provider = self.name
        result.simulated = True
        return result

    async def terminate_machine(self, machine_id):
        if machine_id in self._machines:
            self._machines[machine_id]["status"] = "terminated"
        result = OperationResult("terminate_machine", machine_id, "completed",
                                 metadata={"simulated": True})
        result.provider = self.name
        result.simulated = True
        return result

    async def reset_machine(self, machine_id):
        if machine_id in self._machines:
            self._machines[machine_id]["status"] = "running"
            self._machines[machine_id]["reset_count"] = \
                self._machines[machine_id].get("reset_count", 0) + 1
        result = OperationResult("reset_machine", machine_id, "completed",
                                 metadata={"simulated": True})
        result.provider = self.name
        result.simulated = True
        return result

    async def create_disk(self, name, size_gb):
        disk_id = f"mock-d-{uuid.uuid4().hex[:12]}"
        self._disks[disk_id] = {"id": disk_id, "name": name, "size_gb": size_gb,
                                "status": "ready"}
        result = OperationResult("create_disk", disk_id, "completed",
                                 metadata={"simulated": True})
        result.provider = self.name
        result.simulated = True
        return result

    async def create_snapshot(self, machine_id, name):
        snap_id = f"mock-s-{uuid.uuid4().hex[:12]}"
        self._snapshots[snap_id] = {"id": snap_id, "machine_id": machine_id, "name": name}
        result = OperationResult("create_snapshot", snap_id, "completed",
                                 metadata={"simulated": True})
        result.provider = self.name
        result.simulated = True
        return result

    async def create_network(self, name, isolated=True):
        net_id = f"mock-n-{uuid.uuid4().hex[:12]}"
        self._networks[net_id] = {"id": net_id, "name": name, "isolated": isolated}
        result = OperationResult("create_network", net_id, "completed",
                                 metadata={"simulated": True})
        result.provider = self.name
        result.simulated = True
        return result

    async def health_check(self):
        return {
            "provider": self.name,
            "is_simulated": True,
            "status": "healthy",
            "message": "[SIMULATED] Mock infrastructure provider is active.",
            "checked_at": datetime.now(timezone.utc).isoformat(),
            "details": {"machines": len(self._machines), "networks": len(self._networks)},
        }


# ── Virtax provider ─────────────────────────────────────────────────────────────

class VirtaxProvider(BaseProvider):
    """Real Virtax control API provider.

    NOTE: The verified Virtax control API surface is a Rust/gRPC interface
    (virtax_control_api). A documented HTTP/REST bridge is not verified as
    generally available. This provider therefore performs capability discovery
    against the configured endpoint, and reports operations explicitly rather
    than fabricating success. Any operation that cannot be confirmed returns
    status='failed' with a clear reason. It never pretends a VM exists.
    """
    name = "virtax"
    is_simulated = False

    def __init__(self, api_url: str, api_key: str):
        self.api_url = api_url.rstrip("/")
        self.api_key = api_key
        self._capabilities: dict[str, Any] = {}

    async def _client(self):
        import httpx
        return httpx.AsyncClient(
            base_url=self.api_url,
            headers={"Authorization": f"Bearer {self.api_key}"},
            timeout=10.0,
        )

    async def discover_capabilities(self) -> dict[str, Any]:
        """Probe the configured endpoint for reachable API surfaces."""
        import httpx
        capabilities: dict[str, Any] = {"base_url": self.api_url, "probes": {}}
        try:
            async with await self._client() as client:
                for path in ("/", "/health", "/v1", "/api", "/grpc", "/machine",
                              "/machine/list", "/api/v1/machines"):
                    try:
                        resp = await client.get(path)
                        capabilities["probes"][path] = {
                            "status_code": resp.status_code,
                            "reachable": resp.status_code < 500,
                        }
                    except Exception as exc:
                        capabilities["probes"][path] = {"reachable": False, "error": str(exc)}
        except Exception as exc:
            capabilities["probes"]["_client"] = {"reachable": False, "error": str(exc)}
        self._capabilities = capabilities
        return capabilities

    def _unsupported(self, operation: str) -> OperationResult:
        result = OperationResult(
            operation, None, "failed",
            error=(
                "Real Virtax integration is not verified as available for this operation. "
                "The Virtax control API is a Rust/gRPC surface; PHANTOM requires a confirmed "
                "HTTP/gRPC bridge endpoint to perform this operation against real "
                "infrastructure. No success is claimed without a real provider response."
            ),
        )
        result.provider = self.name
        result.simulated = False
        return result

    async def create_machine(self, name, image, resources, purpose="decoy"):
        return self._unsupported("create_machine")

    async def get_machine(self, machine_id):
        return {"id": machine_id, "status": "unverified",
                "note": "No verified Virtax HTTP bridge available."}

    async def list_machines(self):
        return []

    async def stop_machine(self, machine_id):
        return self._unsupported("stop_machine")

    async def start_machine(self, machine_id):
        return self._unsupported("start_machine")

    async def terminate_machine(self, machine_id):
        return self._unsupported("terminate_machine")

    async def create_disk(self, name, size_gb):
        return self._unsupported("create_disk")

    async def create_snapshot(self, machine_id, name):
        return self._unsupported("create_snapshot")

    async def create_network(self, name, isolated=True):
        return self._unsupported("create_network")

    async def health_check(self):
        caps = await self.discover_capabilities()
        reachable = any(p.get("reachable") for p in caps.get("probes", {}).values())
        return {
            "provider": self.name,
            "is_simulated": False,
            "status": "degraded" if reachable else "unavailable",
            "message": (
                "Virtax endpoint reachable, but machine operations require a verified "
                "gRPC/HTTP bridge. Operations are not claimed as successful."
                if reachable else
                "Virtax endpoint unreachable. Check VIRTAX_API and VIRTAX_API_KEY."
            ),
            "checked_at": datetime.now(timezone.utc).isoformat(),
            "details": caps,
        }


# ── Selection ─────────────────────────────────────────────────────────────────

_provider: BaseProvider | None = None


def get_provider() -> BaseProvider:
    global _provider
    if _provider is None:
        from app.core.config import settings
        if settings.PHANTOM_INFRA_PROVIDER == "virtax" and settings.VIRTAX_API:
            _provider = VirtaxProvider(settings.VIRTAX_API, settings.VIRTAX_API_KEY)
        else:
            _provider = MockProvider()
    return _provider


def reset_provider() -> None:
    """Used by tests and config reloads."""
    global _provider
    _provider = None
