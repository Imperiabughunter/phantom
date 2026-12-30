"""NERVE infrastructure provider abstraction.

Only NERVE talks to Virtax. Two providers exist:
- MockProvider: in-process mock for local development. All results are labelled
  is_simulated=True. Used when PHANTOM_INFRA_PROVIDER=mock (the default).
- VirtaxProvider: real microVMs on a Virtax cluster, through the official SDK.
  Used when PHANTOM_INFRA_PROVIDER=virtax and VIRTAX_API is set.
"""
from __future__ import annotations

import asyncio
import logging
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Optional

import virtax

from app.core.exceptions import InfrastructureError

logger = logging.getLogger("phantom.nerve")


MAX_ANSWER = 1024 * 1024  # a decoy may have been taken over: never read more from one at a time


@dataclass(frozen=True)
class Service:
    """What a decoy runs, and the port it answers on."""
    image: str
    port: int
    protocol: str
    command: tuple[str, ...] | None = None  # the image's own, when None
    env: dict[str, str] = field(default_factory=dict)
    public: bool = False  # reached straight from the outside, not through PHANTOM's gateway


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
        self, name: str, image: str, resources: dict[str, Any], purpose: str = "decoy",
        service: Service | None = None,
    ) -> OperationResult:
        ...

    @abstractmethod
    async def exchange(self, machine_id: str, port: int, data: bytes) -> bytes:
        """Sends data to a port of the machine and answers all it says until it hangs up."""

    @abstractmethod
    async def read_file(self, machine_id: str, path: str, offset: int) -> bytes:
        """At most MAX_ANSWER bytes of a file in the machine, from offset on."""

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

    async def reset_machine(self, machine_id: str, service: Service | None = None) -> OperationResult:
        return await self.terminate_machine(machine_id)

    # Storage
    @abstractmethod
    async def create_disk(self, name: str, size_gb: int) -> OperationResult:
        ...

    @abstractmethod
    async def create_snapshot(self, machine_id: str, name: str) -> OperationResult:
        """Capture the machine to a point.  Returns the point id as resource_id."""
        ...

    @abstractmethod
    async def fork_machine(
        self, point_id: str, name: str, service: Service | None = None,
    ) -> OperationResult:
        """Start a new machine from an existing point with a fresh isolated network.

        Egress is always blocked on the fork — the caller must not override this.
        Returns the new machine id as resource_id.
        """
        ...

    @abstractmethod
    async def delete_point(self, point_id: str) -> OperationResult:
        """Delete a snapshot point.  Safe to call on a non-existent id."""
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

    async def exchange(self, machine_id, port, data):
        """Talks to the decoy service that docker-compose.server.yml runs in a container."""
        try:
            async with asyncio.timeout(10):
                reader, writer = await asyncio.open_connection(f"decoy-{port}", port)
                try:
                    writer.write(data)
                    await writer.drain()
                    answer = b""
                    while len(answer) < MAX_ANSWER and (part := await reader.read(65536)):
                        answer += part
                    return answer
                finally:
                    writer.close()
        except (OSError, TimeoutError) as exc:
            raise InfrastructureError(f"The local decoy did not answer: {exc}") from exc

    async def read_file(self, machine_id, path, offset):
        """The file at the same path here: docker-compose.server.yml shares the decoy's log directory."""
        try:
            with open(path, "rb") as file:
                file.seek(offset)
                return file.read(MAX_ANSWER)
        except OSError as exc:
            raise InfrastructureError(f"The local decoy's file could not be read: {exc}") from exc

    async def create_machine(self, name, image, resources, purpose="decoy", service=None):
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

    async def reset_machine(self, machine_id, service=None):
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
        # [SIMULATED] Captures the machine state to a point id.
        snap_id = f"mock-s-{uuid.uuid4().hex[:12]}"
        self._snapshots[snap_id] = {
            "id": snap_id, "machine_id": machine_id, "name": name, "simulated": True,
        }
        return self._result("create_snapshot", snap_id)

    async def fork_machine(self, point_id, name, service=None):
        # [SIMULATED] Creates a new machine from a point with its own isolated network.
        # Egress is always blocked; no real VM is created.
        if point_id not in self._snapshots:
            result = OperationResult("fork_machine", None, "failed",
                                     error=f"Point {point_id!r} not found (simulated)")
            result.provider = self.name
            result.simulated = True
            return result
        machine_id = f"mock-m-{uuid.uuid4().hex[:12]}"
        net_id = f"mock-n-{uuid.uuid4().hex[:12]}"
        self._networks[net_id] = {"id": net_id, "name": name, "isolated": True, "egress": False}
        self._machines[machine_id] = {
            "id": machine_id,
            "name": name,
            "from_point": point_id,
            "status": "running",
            "ip": f"10.61.{len(self._machines) % 255}.{(len(self._machines) * 7) % 254 + 1}",
            "network_id": net_id,
            "egress": False,       # closed circuit — always False for forks
            "simulated": True,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        result = self._result("fork_machine", machine_id)
        result.metadata["network_id"] = net_id
        result.metadata["from_point"] = point_id
        return result

    async def delete_point(self, point_id):
        # [SIMULATED] Deletes a snapshot point.  Safe when the point does not exist.
        self._snapshots.pop(point_id, None)
        return self._result("delete_point", point_id)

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

LABELS = {"managed-by": "phantom"}
UBUNTU = "docker.io/library/ubuntu:24.04"
IMAGES = {"ubuntu-24.04": UBUNTU}  # PHANTOM's own names; anything else is an OCI image reference


class VirtaxProvider(BaseProvider):
    """Real microVMs through Virtax's control API (gRPC, port 7400) and its official SDK.

    VIRTAX_API is a control node's address without a scheme or port, or https:// and the API's
    public name. VIRTAX_API_KEY is the operator key virtax-install saves in .virtax-state/api-key.

    Every machine gets a network of its own and may send nothing to the outside.
    """
    name = "virtax"
    is_simulated = False

    def __init__(self, api_url: str, api_key: str):
        self.api_url = api_url
        self.api_key = api_key
        self._client: virtax.AsyncClient | None = None
        self._connecting = asyncio.Lock()

    async def _connected(self) -> virtax.AsyncClient:
        """One client for all calls: connecting takes a second, which a visitor of a decoy would notice."""
        async with self._connecting:
            if self._client is None:
                client = virtax.AsyncClient(self.api_url, proof=self.api_key or None)
                await client.__aenter__()
                self._client = client
        return self._client

    async def _run(self, operation: str, work, resource_id: Optional[str] = None,
                   timeout: float = 60) -> OperationResult:
        """Runs work(client), which answers (resource id, metadata). Any failure is a failed result."""
        try:
            async with asyncio.timeout(timeout):
                resource_id, metadata = await work(await self._connected())
            result = OperationResult(operation, resource_id, "completed", metadata=metadata)
        except Exception as exc:
            result = OperationResult(operation, resource_id, "failed",
                                     error=f"{type(exc).__name__}: {exc}")
        result.provider = self.name
        result.simulated = False
        return result

    @staticmethod
    def _describe(machine: virtax.Placed) -> dict[str, Any]:
        nets = [d for d in machine.shape.devices if isinstance(d, virtax.NetDevice)]
        return {
            "id": str(machine.id),
            "name": machine.name,
            "status": str(machine.phase),
            "ip": str(nets[0].address) if nets and nets[0].address else None,
            "worker": machine.on,
            "waiting": machine.waiting,
        }

    # ── Machine lifecycle ──────────────────────────────────────────────────────

    @staticmethod
    async def _exchange(client, machine_id: str, port: int, data: bytes) -> bytes:
        async with await client.inside.tunnel(machine_id, port=port) as tunnel:
            await tunnel.send(virtax.Chunk(bytes=data))
            await tunnel.end()
            answer = b""
            async for chunk in tunnel:
                answer += chunk.bytes
                if len(answer) >= MAX_ANSWER:
                    break
            return answer

    async def _answers(self, client, machine_id: str, port: int) -> None:
        """Waits until the service in the machine says something."""
        while True:
            try:
                async with asyncio.timeout(5):
                    async with await client.inside.tunnel(machine_id, port=port) as tunnel:
                        await tunnel.send(virtax.Chunk(bytes=b"HEAD / HTTP/1.0\r\n\r\n"))
                        async for _ in tunnel:
                            return
            except (virtax.VirtaxError, TimeoutError):
                pass
            await asyncio.sleep(1)

    async def _create(self, client, name: str, image: str, cpus: int, memory: int,
                      service: Service | None = None):
        # A bare Ubuntu image runs a shell that ends at once, and the machine with it.
        command = list(service.command or ()) if service else ["sleep", "infinity"] if image == UBUNTU else []
        network = await client.network.create(name=name, labels=LABELS)
        disk = machine = None
        try:
            disk = await client.disk.from_image(image, name=name, labels=LABELS)
            disk = await client.disk.ready(disk)
            if disk.failed:
                raise RuntimeError(f"image {image} could not be made into a disk: {disk.failed}")
            machine = await client.machine.create(
                virtax.FromOci(disk=disk.id, says=disk.says),
                cpus=cpus,
                memory=memory,
                # Said in two parts: left out, the image's own arguments would come after the command.
                command=command[:1] or None,
                args=command[1:] or None,
                env=service.env if service else None,
                devices=[virtax.NetDevice(network=network.id, name="eth0", egress=False)],
                name=name,
                labels=LABELS,
            )
            machine = await client.machine.until(machine, "running")
            described = self._describe(machine)
            if service:
                await self._answers(client, machine.id, service.port)
                if service.public:
                    pool = next((r.name for r in await client.range.list() if str(r.use) == "ports"), None)
                    if not pool:
                        raise RuntimeError("the cluster has no range of public ports for this decoy")
                    port = await client.port.allocate(
                        pool, "tcp", to=virtax.Target(machine=machine.id, net="eth0", port=service.port),
                        name=name, labels=LABELS,
                    )
                    described["address"] = f"{port.address}:{port.port}"
            return str(machine.id), described
        except BaseException:
            # Also on a timeout: leave nothing behind that nobody knows of.
            try:
                async with asyncio.timeout(30):
                    if machine:
                        await self._remove(client, machine.id)
                    else:
                        if disk:
                            await client.disk.remove(disk)
                        await client.network.remove(network)
            except Exception:
                logger.exception("Virtax cleanup failed; remove what is named %s by hand", name)
            raise

    async def _remove(self, client, machine_id: str) -> None:
        machine = await client.machine.get(machine_id)
        for port in await client.port.list(machine=machine_id, labels=LABELS):
            await client.port.release(port)
        # A machine that is still starting has the phase "stopped" too: what is wanted of it tells them apart.
        if not {machine.phase, machine.wanted} <= {"stopped", "hibernated"}:
            await client.machine.stop(machine_id, force=True, wait=True)
        for attempt in range(20):
            try:
                await client.machine.remove(machine_id, disks="boot")
                break
            except virtax.Conflict:  # its worker is not done with it yet
                if attempt == 19:
                    raise
                await asyncio.sleep(1)
        for device in machine.shape.devices:
            if isinstance(device, virtax.NetDevice):
                network = await client.network.get(device.network)
                if network.labels.get("managed-by") == "phantom":
                    await client.network.remove(network)

    async def exchange(self, machine_id, port, data):
        async def work(client):
            return machine_id, {"answer": await self._exchange(client, machine_id, port, data)}
        result = await self._run("exchange", work, machine_id, timeout=10)
        if result.error:
            raise InfrastructureError(result.error)
        return result.metadata["answer"]

    async def read_file(self, machine_id, path, offset):
        async def work(client):
            parts = await client.fs.read(machine_id, path, offset=offset, length=MAX_ANSWER)
            return machine_id, {"bytes": b"".join([p.bytes async for p in parts if isinstance(p, virtax.Chunk)])}
        result = await self._run("read_file", work, machine_id, timeout=20)
        if result.error:
            raise InfrastructureError(result.error)
        return result.metadata["bytes"]

    async def create_machine(self, name, image, resources, purpose="decoy", service=None):
        async def work(client):
            return await self._create(
                client, name, service.image if service else IMAGES.get(image, image),
                cpus=int(resources.get("cpu", 1)),
                memory=int(resources.get("mem_mb", 1024)) * virtax.MiB,
                service=service,
            )
        # The first machine of an image waits until the cluster has fetched it.
        return await self._run("create_machine", work, timeout=170)

    async def get_machine(self, machine_id):
        async def work(client):
            return machine_id, self._describe(await client.machine.get(machine_id))
        result = await self._run("get_machine", work, machine_id)
        if result.error:
            return {"id": machine_id, "status": "error", "error": result.error}
        return result.metadata

    async def list_machines(self):
        async def work(client):
            return None, {"machines": [self._describe(m) for m in await client.machine.list(labels=LABELS)]}
        result = await self._run("list_machines", work)
        if result.error:
            raise InfrastructureError(result.error)
        return result.metadata["machines"]

    async def stop_machine(self, machine_id):
        async def work(client):
            await client.machine.stop(machine_id)
            return machine_id, self._describe(await client.machine.until(machine_id, "stopped"))
        return await self._run("stop_machine", work, machine_id)

    async def start_machine(self, machine_id):
        async def work(client):
            await client.machine.start(machine_id)
            return machine_id, self._describe(await client.machine.until(machine_id, "running"))
        return await self._run("start_machine", work, machine_id)

    async def terminate_machine(self, machine_id):
        async def work(client):
            try:
                await self._remove(client, machine_id)
            except virtax.Missing as exc:
                if not isinstance(exc.failure, virtax.NoSuchMachine):
                    raise
            return machine_id, {}
        return await self._run("terminate_machine", work, machine_id)

    async def reset_machine(self, machine_id, service=None):
        """A new machine from the same image in place of this one: the result has the new id."""
        async def work(client):
            old = await client.machine.get(machine_id)
            boot = next(d.disk for d in old.shape.devices if isinstance(d, virtax.BlockDevice))
            says = (await client.disk.get(boot)).says
            if not says:
                raise RuntimeError("the machine's disk was not made from an image")
            await self._remove(client, machine_id)
            return await self._create(client, old.name or machine_id,
                                      service.image if service else str(says.image),
                                      old.shape.cpus, old.shape.memory, service)
        return await self._run("reset_machine", work, machine_id, timeout=170)

    # ── Storage and network ────────────────────────────────────────────────────

    async def create_disk(self, name, size_gb):
        async def work(client):
            disk = await client.disk.create(size_gb * virtax.GiB, name=name, labels=LABELS, wait=True)
            if disk.failed:
                raise RuntimeError(disk.failed)
            return str(disk.id), {}
        return await self._run("create_disk", work)

    async def create_snapshot(self, machine_id, name):
        async def work(client):
            point = await client.machine.capture(machine_id, name=name, labels=LABELS, wait=True)
            if point.failed:
                raise RuntimeError(point.failed)
            return str(point.id), {}
        return await self._run("create_snapshot", work)

    async def fork_machine(self, point_id: str, name: str, service: Service | None = None) -> OperationResult:
        """Create a new machine from an existing Virtax point with a fresh isolated network.

        The point is a captured machine state produced by create_snapshot / client.machine.capture.
        Virtax restores the full disk state; the new machine gets its own network with egress=False.
        The service is waited-on before the result is returned, identical to _create.
        """
        async def work(client):
            # Retrieve the point to get its disk reference.
            # client.machine.capture returns a Point whose .disk is the boot disk id.
            # We create a new network for this fork so it is isolated from every other machine.
            network = await client.network.create(name=name, labels=LABELS)
            machine = None
            try:
                # FromPoint restores the captured disk state onto a new machine.
                # egress=False is set explicitly — a restored machine does not inherit the
                # original's network settings; we must declare it on the new NetDevice.
                command: list[str] = list(service.command or ()) if service else []
                machine = await client.machine.create(
                    virtax.FromPoint(point=point_id),
                    command=command[:1] or None,
                    args=command[1:] or None,
                    env=service.env if service else None,
                    devices=[virtax.NetDevice(network=network.id, name="eth0", egress=False)],
                    name=name,
                    labels=LABELS,
                )
                machine = await client.machine.until(machine, "running")
                described = self._describe(machine)
                described["network_id"] = str(network.id)
                described["from_point"] = point_id
                if service:
                    await self._answers(client, machine.id, service.port)
                return str(machine.id), described
            except BaseException:
                try:
                    async with asyncio.timeout(30):
                        if machine:
                            await self._remove(client, machine.id)
                        else:
                            await client.network.remove(network)
                except Exception:
                    logger.exception("Fork cleanup failed; remove what is named %s by hand", name)
                raise

        return await self._run("fork_machine", work, timeout=120)

    async def delete_point(self, point_id: str) -> OperationResult:
        """Delete a Virtax point (snapshot).  Safe to call when the point no longer exists."""
        async def work(client):
            try:
                await client.point.remove(point_id)
            except virtax.Missing:
                pass  # already gone — not an error
            return point_id, {}
        return await self._run("delete_point", work, point_id, timeout=30)

    async def create_network(self, name, isolated=True):
        """Virtax networks never reach each other; what leaves the cluster is set per machine."""
        async def work(client):
            return str((await client.network.create(name=name, labels=LABELS)).id), {}
        return await self._run("create_network", work)

    # ── Health ─────────────────────────────────────────────────────────────────

    async def health_check(self) -> dict[str, Any]:
        """Healthy only when an authenticated call succeeds and a worker is alive to run machines."""
        async def work(client):
            members = (await client.cluster.nodes()).members
            return None, {"workers": {
                str(m.name): str(m.health) for m in members if isinstance(m, virtax.Worker)
            }}
        result = await self._run("health_check", work, timeout=15)
        workers = result.metadata.get("workers", {})
        healthy = "alive" in workers.values()
        if healthy:
            message = "Virtax cluster is reachable. Machine operations run on real infrastructure."
        elif result.error:
            message = f"Virtax at {self.api_url} did not answer. {result.error}"
        else:
            message = f"Virtax at {self.api_url} answers, but has no live worker to run machines on."
        return {
            "provider": self.name,
            "is_simulated": False,
            "status": "healthy" if healthy else "unavailable",
            "message": message,
            "checked_at": datetime.now(timezone.utc).isoformat(),
            "details": {"endpoint": self.api_url, "workers": workers},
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
