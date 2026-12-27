# PHANTOM Known Limitations

## Infrastructure

| Limitation | Status | Notes |
|---|---|---|
| Real Virtax machine provisioning | BLOCKED | Requires Linux/KVM + Virtax cluster. Windows dev uses mock. |
| Virtax gRPC Python client | BLOCKED | Virtax control API is Rust/gRPC; confirmed Python HTTP bridge not verified. VirtaxProvider returns explicit failure rather than false success. |
| Dynamic file analysis | BLOCKED (without Virtax) | Requires disposable VM. Static analysis works fully. |

## Features

| Limitation | Status | Notes |
|---|---|---|
| WebSocket real-time updates | PARTIAL | Frontend WS client implemented; backend WS route not yet implemented. Frontend uses navigation-based refresh. |
| ARQ background worker | PARTIAL | Worker definitions exist. Inline fallback runs jobs synchronously in dev. |
| AI report generation (external) | PARTIAL | Rule-based fallback always available. External AI requires API key configuration. |

## Security

| Limitation | Status | Notes |
|---|---|---|
| Active device investigation (callbacks to external devices) | RESEARCH | Callback infrastructure built. Requires authorised test environment and consent. Never used against unowned devices. |
| Legal chain of custody | NOT CLAIMED | VAULT preserves SHA-256 integrity and access records. Legal admissibility requires specialist assessment. |

## Explicitly Not Implemented

- Covert software installation on third-party devices.
- Remote command execution against unowned systems.
- Arbitrary malware execution on the host OS.
- AI with unrestricted infrastructure credentials.
- Unauthenticated callback data accepted as evidence.

All limitations are documented here and in `docs/VIRTAX_INTEGRATION.md`.
