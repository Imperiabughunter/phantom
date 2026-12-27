# PHANTOM Known Limitations

## Infrastructure

| Limitation | Status | Notes |
|---|---|---|
| Real Virtax machine provisioning | Requires Linux/KVM | The VirtaxProvider makes real HTTP calls to the Virtax REST bridge. This requires a Linux/KVM host running the Virtax daemon. The mock provider handles all operations in-process on any OS and is the default for local development. |
| Virtax gRPC Python client | Not required | PHANTOM uses the Virtax HTTP REST bridge via HTTPX. No gRPC code generation is needed. |
| Dynamic file analysis | Blocked without Virtax | Requires a disposable VM. Static analysis works fully without Virtax. |

## Features

| Limitation | Status | Notes |
|---|---|---|
| WebSocket real-time updates | Partial | Backend WebSocket route is implemented and functional. The ARQ background worker adds async job support. Inline provisioning runs synchronously if the worker is unavailable. |
| AI report generation (external) | Partial | Rule-based fallback always available. External AI (OpenAI, Claude, OpenRouter) requires a valid AI_API_KEY. |

## Security

| Limitation | Status | Notes |
|---|---|---|
| Active device investigation (callbacks to external devices) | Research | Callback infrastructure built. Requires authorised test environment and consent. Never used against unowned devices. |
| Legal chain of custody | Not claimed | VAULT preserves SHA-256 integrity and access records. Legal admissibility requires specialist assessment. |

## Explicitly Not Implemented

- Covert software installation on third-party devices.
- Remote command execution against unowned systems.
- Arbitrary malware execution on the host OS.
- AI with unrestricted infrastructure credentials.
- Unauthenticated callback data accepted as evidence.

All limitations are documented here and in `docs/VIRTAX_INTEGRATION.md`.
