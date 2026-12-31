# PHANTOM Known Limitations

## Infrastructure

| Limitation | Status | Notes |
|---|---|---|
| Real Virtax machine provisioning | Requires Linux/KVM | The VirtaxProvider makes real gRPC calls to the Virtax control API. This requires a Linux/KVM host running the Virtax daemon. The mock provider handles all operations in-process on any OS and is the default for local development. |
| Dynamic file analysis | Blocked without Virtax | Requires a disposable VM sandbox. Static analysis works fully without Virtax. |
| SSH decoy | Requires Virtax TCP port exposure | SSH decoys run Cowrie and need the Virtax cluster to allocate a public TCP port. SSH environments are not forked. |

## Decoy Fork Feature

| Limitation | Status | Notes |
|---|---|---|
| Fork pool refill | After each gateway decision | Refilled after the gateway has answered. A burst of new attackers can empty the pool; they share the decoy until it refills. No ARQ job refills it. |
| IP-based divert key | Shared NAT | All clients behind the same NAT address are diverted together. An attacker who changes IP address looks new until SENTINEL scores them again. |
| Evidence point retention | Manual cleanup | Evidence points remain in Virtax until the corresponding Vault record is manually deleted. No automatic retention policy is enforced yet. |
| Fork on mock provider | Fully simulated | MockProvider forks are in-process only — no real VM isolation. Use `PHANTOM_INFRA_PROVIDER=virtax` for real isolation. |
| Capture pause | VM briefly paused | `create_snapshot` briefly pauses the fork machine. An attacker may notice a request stall during capture. Measure on the real cluster with `test_virtax_live.py`. |

## Features

| Limitation | Status | Notes |
|---|---|---|
| WebSocket real-time updates | Partial | Backend WebSocket route is implemented and functional. The ARQ background worker adds async job support. Inline provisioning runs synchronously if the worker is unavailable. |
| AI report generation (external) | Partial | Rule-based fallback always available. External AI (OpenAI, Claude, OpenRouter) requires a valid `AI_API_KEY`. |

## Security

| Limitation | Status | Notes |
|---|---|---|
| Active device investigation (callbacks to external devices) | Research | Callback infrastructure built. Requires authorised test environment and consent. Never used against unowned devices. |
| Legal chain of custody | Not claimed | VAULT preserves SHA-256 integrity and access records. Legal admissibility requires specialist assessment. |
| Evidence point cryptographic integrity | Delegated | The Vault SHA-256 covers the JSON manifest and activity log. It does not hash the Virtax point's memory or disk. That integrity is Virtax's responsibility. |

## Explicitly Not Implemented

- Covert software installation on third-party devices.
- Remote command execution against unowned systems.
- Arbitrary malware execution on the host OS.
- AI with unrestricted infrastructure credentials.
- Unauthenticated callback data accepted as evidence.
- Automatic deletion of Vault evidence records or their linked Virtax points.

All limitations are documented here and in `docs/ARCHITECTURE.md`.
