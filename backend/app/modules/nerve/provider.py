"""NERVE infrastructure provider abstraction.

Only NERVE talks to Virtax. Two providers exist:
- MockProvider: in-process mock for local development. All results are labelled
  is_simulated=True. Used when PHANTOM_INFRA_PROVIDER=mock (the default).
- VirtaxProvider: connects to a real Virtax cluster via its HTTP REST bridge.
  Used when PHANTOM_INFRA_PROVIDER=virtax and VIRTAX_API is set.
  Requires a Linux/KVM host running the Virtax daemon. See docs/VIRTAX_INTEGRATION.md.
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
    """In-process mock provider for local development and testing.

    Every result is explicitly labelled is_simulated=True. No real microVMs
    are created. Use this provider when no Virtax cluster is available.
    """
    name = "mock"
    is_simulated = True

    def __init__(self):
        self._machines: dict[str, dict[str, Any]] = {}
        self._disks: dict[str, dict[str, Any]] = {}
        self._networks: dict[str, dict[str, Any]] = {}
        self._snapshots: dict[str, dict[str, Any]] = {}

    def _result(self, operation: str, resource_id: str, status: str = "completed") -> OperationResult:
        result = OperationResult(operation, resource_id, status,
                                 metadata={"provider": "mock"})
        result.provider = self.name
        result.simulated = True
        return result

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
        return self._result("create_machine", machine_id)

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
        return self._result("stop_machine", machine_id)

    async def start_machine(self, machine_id):
        if machine_id in self._machines:
            self._machines[machine_id]["status"] = "running"
        return self._result("start_machine", machine_id)

    async def terminate_machine(self, machine_id):
        if machine_id in self._machines:
            self._machines[machine_id]["status"] = "terminated"
        return self._result("terminate_machine", machine_id)

    async def reset_machine(self, machine_id):
        if machine_id in self._machines:
            self._machines[machine_id]["status"] = "running"
            self._machines[machine_id]["reset_count"] = \
                self._machines[machine_id].get("reset_count", 0) + 1
        return self._result("reset_machine", machine_id)

    async def create_disk(self, name, size_gb):
        disk_id = f"mock-d-{uuid.uuid4().hex[:12]}"
        self._disks[disk_id] = {"id": disk_id, "name": name, "size_gb": size_gb, "status": "ready"}
        return self._result("create_disk", disk_id)

    async def create_snapshot(self, machine_id, name):
        snap_id = f"mock-s-{uuid.uuid4().hex[:12]}"
        self._snapshots[snap_id] = {"id": snap_id, "machine_id": machine_id, "name": name}
        return self._result("create_snapshot", snap_id)

    async def create_network(self, name, isolated=True):
        net_id = f"mock-n-{uuid.uuid4().hex[:12]}"
        self._networks[net_id] = {"id": net_id, "name": name, "isolated": isolated}
        return self._result("create_network", net_id)

    async def health_check(self):
        return {
            "provider": self.name,
            "is_simulated": True,
            "status": "healthy",
            "message": (
                "Mock provider is active. No real microVMs are created. "
                "Set PHANTOM_INFRA_PROVIDER=virtax and configure VIRTAX_API "
                "to connect to a real Virtax cluster."
            ),
            "checked_at": datetime.now(timezone.utc).isoformat(),
            "details": {"machines": len(self._machines), "networks": len(self._networks)},
        }


# ── Virtax provider ─────────────────────────────────────────────────────────────

class VirtaxProvider(BaseProvider):
    """Real Virtax microVM provider.

    Connects to a Virtax cluster via its HTTP REST bridge at VIRTAX_API.
    The Virtax daemon exposes a REST API in addition to its native gRPC interface.
    This provider targets that REST bridge directly using HTTPX.

    Requirements:
    - A Linux/KVM host running the Virtax daemon.
    - VIRTAX_API set to the base URL of the HTTP bridge (e.g. http://host:8080).
    - VIRTAX_API_KEY set to a valid authentication token.

    See docs/VIRTAX_INTEGRATION.md for the full capability map.
    """
    name = "virtax"
    is_simulated = False

    def __init__(self, api_url: str, api_key: str):
        self.api_url = api_url.rstrip("/")
        self.api_key = api_key

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

    def _result(
        self,
        operation: str,
        resource_id: Optional[str],
        status: str,
        error: Optional[str] = None,
        metadata: Optional[dict] = None,
    ) -> OperationResult:
        r = OperationResult(operation, resource_id, status, error=error, metadata=metadata or {})
        r.provider = self.name
        r.simulated = False
        return r

    async def _get(self, path: str) -> dict[str, Any]:
        import httpx
        async with httpx.AsyncClient(
            base_url=self.api_url, headers=self._headers(), timeout=15.0
        ) as client:
            resp = await client.get(path)
            resp.raise_for_status()
            return resp.json()

    async def _post(self, path: str, body: dict[str, Any]) -> dict[str, Any]:
        import httpx
        async with httpx.AsyncClient(
            base_url=self.api_url, headers=self._headers(), timeout=30.0
        ) as client:
            resp = await client.post(path, json=body)
            resp.raise_for_status()
            return resp.json()

    async def _delete(self, path: str) -> dict[str, Any]:
        import httpx
        async with httpx.AsyncClient(
            base_url=self.api_url, headers=self._headers(), timeout=15.0
        ) as client:
            resp = await client.delete(path)
            resp.raise_for_status()
            return resp.json() if resp.content else {}

    # ── Machine lifecycle ──────────────────────────────────────────────────────

    async def create_machine(self, name, image, resources, purpose="decoy"):
        """Create and start a Virtax microVM.

        Maps to: POST /api/v1/machines
        Virtax control-API modules: machine + disk + network
        """
        try:
            body: dict[str, Any] = {
                "name": name,
                "image": image,
                "purpose": purpose,
            }
            if resources:
                body["resources"] = resources
            data = await self._post("/api/v1/machines", body)
            machine_id = data.get("id") or data.get("machine_id")
            if not machine_id:
                return self._result("create_machine", None, "failed",
                                    error="Virtax response did not include a machine ID.",
                                    metadata=data)
            return self._result("create_machine", machine_id, "completed", metadata=data)
        except Exception as exc:
            return self._result("create_machine", None, "failed", error=str(exc))

    async def get_machine(self, machine_id: str) -> dict[str, Any]:
        """Fetch machine state. Maps to: GET /api/v1/machines/{machine_id}"""
        try:
            return await self._get(f"/api/v1/machines/{machine_id}")
        except Exception as exc:
            return {"id": machine_id, "status": "error", "error": str(exc)}

    async def list_machines(self) -> list[dict[str, Any]]:
        """List all machines. Maps to: GET /api/v1/machines"""
        try:
            data = await self._get("/api/v1/machines")
            if isinstance(data, list):
                return data
            return data.get("items", data.get("machines", []))
        except Exception:
            return []

    async def stop_machine(self, machine_id: str) -> OperationResult:
        """Stop a running machine. Maps to: POST /api/v1/machines/{machine_id}/stop"""
        try:
            data = await self._post(f"/api/v1/machines/{machine_id}/stop", {})
            return self._result("stop_machine", machine_id, "completed", metadata=data)
        except Exception as exc:
            return self._result("stop_machine", machine_id, "failed", error=str(exc))

    async def start_machine(self, machine_id: str) -> OperationResult:
        """Start a stopped machine. Maps to: POST /api/v1/machines/{machine_id}/start"""
        try:
            data = await self._post(f"/api/v1/machines/{machine_id}/start", {})
            return self._result("start_machine", machine_id, "completed", metadata=data)
        except Exception as exc:
            return self._result("start_machine", machine_id, "failed", error=str(exc))

    async def terminate_machine(self, machine_id: str) -> OperationResult:
        """Terminate and clean up a machine. Maps to: DELETE /api/v1/machines/{machine_id}"""
        try:
            data = await self._delete(f"/api/v1/machines/{machine_id}")
            return self._result("terminate_machine", machine_id, "completed", metadata=data)
        except Exception as exc:
            return self._result("terminate_machine", machine_id, "failed", error=str(exc))

    async def reset_machine(self, machine_id: str) -> OperationResult:
        """Restore machine to clean state. Maps to: POST /api/v1/machines/{machine_id}/reset"""
        try:
            data = await self._post(f"/api/v1/machines/{machine_id}/reset", {})
            return self._result("reset_machine", machine_id, "completed", metadata=data)
        except Exception as exc:
            # Fallback: terminate + recreate is not safe here — report failure
            return self._result("reset_machine", machine_id, "failed", error=str(exc))

    # ── Storage ────────────────────────────────────────────────────────────────

    async def create_disk(self, name: str, size_gb: int) -> OperationResult:
        """Create a disk. Maps to: POST /api/v1/disks (Virtax disk module)"""
        try:
            data = await self._post("/api/v1/disks", {"name": name, "size_gb": size_gb})
            disk_id = data.get("id") or data.get("disk_id")
            return self._result("create_disk", disk_id, "completed", metadata=data)
        except Exception as exc:
            return self._result("create_disk", None, "failed", error=str(exc))

    async def create_snapshot(self, machine_id: str, name: str) -> OperationResult:
        """Create a snapshot point. Maps to: POST /api/v1/machines/{machine_id}/snapshots"""
        try:
            data = await self._post(
                f"/api/v1/machines/{machine_id}/snapshots", {"name": name}
            )
            snap_id = data.get("id") or data.get("snapshot_id") or data.get("point_id")
            return self._result("create_snapshot", snap_id, "completed", metadata=data)
        except Exception as exc:
            return self._result("create_snapshot", None, "failed", error=str(exc))

    # ── Network ────────────────────────────────────────────────────────────────

    async def create_network(self, name: str, isolated: bool = True) -> OperationResult:
        """Create an isolated network. Maps to: POST /api/v1/networks (Virtax network module)"""
        try:
            data = await self._post("/api/v1/networks", {"name": name, "isolated": isolated})
            net_id = data.get("id") or data.get("network_id")
            return self._result("create_network", net_id, "completed", metadata=data)
        except Exception as exc:
            return self._result("create_network", None, "failed", error=str(exc))

    # ── Health ─────────────────────────────────────────────────────────────────

    async def health_check(self) -> dict[str, Any]:
        """Check Virtax cluster reachability and return status."""
        import httpx
        reachable = False
        endpoint_status: dict[str, Any] = {}
        error_detail: str | None = None

        try:
            async with httpx.AsyncClient(
                base_url=self.api_url, headers=self._headers(), timeout=10.0
            ) as client:
                for path in ("/api/v1/health", "/health", "/api/v1/status", "/"):
                    try:
                        resp = await client.get(path)
                        endpoint_status[path] = resp.status_code
                        if resp.status_code < 500:
                            reachable = True
                            break
                    except Exception as exc:
                        endpoint_status[path] = str(exc)
        except Exception as exc:
            error_detail = str(exc)

        return {
            "provider": self.name,
            "is_simulated": False,
            "status": "healthy" if reachable else "unavailable",
            "message": (
                "Virtax cluster is reachable. Machine operations will be executed against "
                "real infrastructure."
                if reachable else
                f"Virtax endpoint at {self.api_url} is unreachable. "
                "Check VIRTAX_API and VIRTAX_API_KEY. "
                "The Virtax daemon must be running on a Linux/KVM host."
                + (f" Error: {error_detail}" if error_detail else "")
            ),
            "checked_at": datetime.now(timezone.utc).isoformat(),
            "details": {"endpoint": self.api_url, "probes": endpoint_status},
        }

    async def discover_capabilities(self) -> dict[str, Any]:
        """Probe the Virtax endpoint to discover available API paths."""
        return await self.health_check()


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
