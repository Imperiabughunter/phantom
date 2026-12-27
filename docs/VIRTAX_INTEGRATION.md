# Virtax Integration

## Summary

Virtax is a microVM virtualisation platform built by boxd. It runs thousands of isolated KVM microVMs from templates, providing machine lifecycle, disk, network, gateway, snapshot, and port management through a gRPC control API.

## Official Resources

- Website: https://virtax.dev
- Repository: https://github.com/boxd-sh/virtax
- Rust SDK: https://docs.rs/virtax/latest/virtax/
- Control API: https://docs.rs/virtax-control-api/latest/virtax_control_api/

## Verified Control API Modules

From inspection of `virtax_control_api` (version 0.1.20):

| Module | Purpose |
|---|---|
| `machine` | Machine lifecycle: create, start, stop, terminate |
| `disk` | Disk creation and management |
| `network` | Network creation and configuration |
| `gateway` | Gateway and ingress management |
| `port` | Port mapping and exposure |
| `point` | Snapshot points |
| `fs` | Filesystem operations |
| `cluster` | Cluster management |
| `host` | Host information |
| `host_service` | Host-side services |
| `guest_service` | Guest-side services |
| `inside` | In-machine operations |
| `access` | Access control |
| `certificate` | TLS certificate management |
| `issuer` | Certificate issuers |
| `registry` | Image registry |
| `secret` | Secret management |
| `zone` | Zone management |
| `license` | Licence information |
| `proof` | Proof/attestation |
| `range` | Range allocation |
| `usage_reports` | Resource usage |

## Integration Approach

The control API is a gRPC interface described in Rust protobuf definitions. PHANTOM's backend is Python. The integration strategy is:

### Python gRPC client

The Virtax control API listens on a documented gRPC port (`PORT` constant in the crate). Python can communicate via standard `grpcio` and generated protobuf stubs if the `.proto` files are available from the repository.

**Status**: The `.proto` files must be sourced from the Virtax repository to generate Python stubs. Until confirmed available and licensed for use, the `VirtaxProvider` in PHANTOM uses HTTP REST assumptions based on documented module names, with a placeholder for the real gRPC integration.

### Fallback: REST adapter

If Virtax exposes a REST gateway in addition to gRPC, HTTPX can call it directly from Python without code generation. This will be confirmed from the repository README.

## Verified Capabilities

Based on control API module inspection:

| Capability | Available | Notes |
|---|---|---|
| Machine create | Yes | `machine` module |
| Machine start | Yes | `machine` module |
| Machine stop | Yes | `machine` module |
| Machine terminate | Yes | `machine` module |
| Disk create | Yes | `disk` module |
| Network create | Yes | `network` module |
| Gateway management | Yes | `gateway` module |
| Port mapping | Yes | `port` module |
| Snapshot (point) | Yes | `point` module |
| Filesystem ops | Yes | `fs` module |
| Secret management | Yes | `secret` module |
| Certificate management | Yes | `certificate` module |
| Registry | Yes | `registry` module |
| Usage reporting | Yes | `usage_reports` module |

## Environment Requirements

- Virtax requires a Linux host with KVM support.
- Windows development laptops cannot run the Virtax daemon locally.
- PHANTOM is designed to point at a remote Virtax cluster via `VIRTAX_API`.
- Local development always uses the mock provider.

## Environment Variables

```
PHANTOM_INFRA_PROVIDER=mock          # or "virtax"
VIRTAX_API=http://your-virtax-host:port
VIRTAX_API_KEY=your-key
```

## Licensing

The Virtax repository uses a source-available licence with multiple component licences as documented in its REUSE.toml and component licence files. PHANTOM does not redistribute Virtax source code. The integration is an independent client implementation against the documented API interface.

## PHANTOM–Virtax Operation Mapping

| PHANTOM Operation | Virtax Module | Notes |
|---|---|---|
| Provision decoy environment | `machine` create + start | Requires disk and network setup first |
| Terminate decoy | `machine` terminate | Triggers cleanup |
| Reset decoy | `point` restore + `machine` start | Restores from snapshot |
| Create decoy network | `network` create | Isolated network segment |
| Expose decoy service port | `port` create | Maps guest port to gateway |
| Snapshot environment | `point` create | Before or after session |
| File analysis sandbox | `machine` create + `fs` write + `inside` exec | PARALLEL disposable environment |
| Destroy analysis sandbox | `machine` terminate | Guaranteed cleanup |

## Blocked Operations (Windows Development)

The following cannot be tested locally on Windows:

- Real machine provisioning (requires KVM)
- Real network creation
- Real gateway routing
- Real snapshot operations
- Dynamic file execution in analysis sandbox

All these operations use the mock provider during local development. The mock provider simulates state transitions with accurate timing and lifecycle management, and clearly labels all operations as `[SIMULATED]`.
