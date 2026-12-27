# PHANTOM Security Model

## Authentication

- Users authenticate with email and password (bcrypt hashed, never stored plaintext).
- JWT access tokens (30 minute default) and refresh tokens (7 day default).
- Applications authenticate with API keys: `phx_` prefix + 40 random chars.
- API keys stored as SHA-256 hashes. Plaintext exposed only at creation time.
- Key rotation and revocation are supported.

## Tenant Isolation

- Every resource carries an `organisation_id`.
- All repository queries include an explicit `organisation_id` filter from the authenticated context.
- Cross-organisation data retrieval is not possible through the application layer.

## Infrastructure Security

- NERVE is the only module that communicates with Virtax.
- AI agents cannot directly invoke infrastructure operations.
- Decoy environments are network-isolated from production.
- Egress from decoys is blocked by policy.

## File Analysis Security

- Uploaded files are never executed on the host OS.
- Dynamic analysis (when available) runs only in disposable Virtax environments.
- Static analysis extracts strings, computes entropy, identifies file types.
- File size and extension limits are enforced before storage.

## Investigation Security

- Approximate geolocation does not identify a person.
- IP addresses do not prove human identity.
- Shared IPs (VPN, proxy, CGN) are explicitly noted.
- Callback tokens require consent confirmation.
- Callback data is filtered to explicitly allowed fields.
- Unauthenticated callbacks are not accepted as verified evidence.

## AI Security

- AI agents receive only evidence from the current investigation.
- AI output labelled as rule-based when no external AI is configured.
- AI cannot execute shell commands or provision infrastructure.
- All AI recommendations require human review before execution.

## Audit

- Every significant operation writes an audit log entry.
- Audit entries are append-only.
- Evidence access is tracked separately in `EvidenceAccessRecord`.
