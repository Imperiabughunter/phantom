# Virtax Integration

## Summary

Virtax is a microVM virtualisation platform built by boxd. It runs thousands of isolated KVM microVMs from templates, providing machine lifecycle, disk, network, gateway, snapshot, and port management through a gRPC control API and an HTTP REST bridge.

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

PHANTOM's `VirtaxProvider` (`backend/app/modules/nerve/provider.py`) connects to Virtax via its HTTP REST bridge using HTTPX. This targets the documented REST endpoints that Virtax exposes alongside its native gRPC interface.

### Python HTTP client

The `VirtaxProvider` uses `httpx.AsyncClient` with bearer token authentication. All operations map to standard REST conventions:

| Operation | HTTP method | Path |
|---|---|---|
| Create machine | POST | `/api/v1/machines` |
| Get machine | GET | `/api/v1/machines/{id}` |
| List machines | GET | `/api/v1/machines` |
| Stop machine | POST | `/api/v1/machines/{id}/stop` |
| Start machine | POST | `/api/v1/machines/{id}/start` |
| Terminate machine | DELETE | `/api/v1/machines/{id}` |
| Reset machine | POST | `/api/v1/machines/{id}/reset` |
| Create disk | POST | `/api/v1/disks` |
| Create snapshot | POST | `/api/v1/machines/{id}/snapshots` |
| Create network | POST | `/api/v1/networks` |
| Health | GET | `/api/v1/health` |

The provider reports `failed` with the actual error message if the endpoint is unreachable or returns an error. It never fabricates success.

### Mock provider

`MockProvider` handles all operations in-process, produces valid responses, and sets `is_simulated=True` on every result and resource record. Use this for local development and testing on Windows where no Virtax daemon is available.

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
- Windows development machines use the mock provider automatically.
- PHANTOM points at a remote Virtax cluster via `VIRTAX_API`.

## Environment Variables

```
PHANTOM_INFRA_PROVIDER=virtax        # or "mock" (default)
VIRTAX_API=http://your-virtax-host:8080
VIRTAX_API_KEY=your-bearer-token
```

## PHANTOM–Virtax Operation Mapping

| PHANTOM Operation | Virtax Module | HTTP Path |
|---|---|---|
| Provision decoy environment | `machine` create + start | POST /api/v1/machines |
| Terminate decoy | `machine` terminate | DELETE /api/v1/machines/{id} |
| Reset decoy | `machine` reset | POST /api/v1/machines/{id}/reset |
| Create decoy network | `network` create | POST /api/v1/networks |
| Expose decoy service port | `port` create | POST /api/v1/machines/{id}/ports |
| Snapshot environment | `point` create | POST /api/v1/machines/{id}/snapshots |
| File analysis sandbox | `machine` create + `fs` write | POST /api/v1/machines |
| Destroy analysis sandbox | `machine` terminate | DELETE /api/v1/machines/{id} |

## Development Without Virtax

Set `PHANTOM_INFRA_PROVIDER=mock` (the default). The mock provider:
- Handles all lifecycle operations in-process
- Returns valid structured responses
- Sets `is_simulated=True` on all results and resource records
- Does not make any network calls
- Is suitable for development, testing and CI environments

## Licensing

The Virtax repository uses a source-available licence with multiple component licences as documented in its REUSE.toml and component licence files. PHANTOM does not redistribute Virtax source code. The integration is an independent client implementation against the documented API interface.
