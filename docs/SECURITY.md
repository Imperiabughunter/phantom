<!--
  PHANTOM — Security Model
  ◈ Adaptive Cyber Deception & Threat Intelligence Platform
-->

<div align="center">

```
  ██████╗ ██╗  ██╗ █████╗ ███╗   ██╗████████╗ ██████╗ ███╗   ███╗
  ██╔══██╗██║  ██║██╔══██╗████╗  ██║╚══██╔══╝██╔═══██╗████╗ ████║
  ██████╔╝███████║███████║██╔██╗ ██║   ██║   ██║   ██║██╔████╔██║
  ██╔═══╝ ██╔══██║██╔══██║██║╚██╗██║   ██║   ██║   ██║██║╚██╔╝██║
  ██║     ██║  ██║██║  ██║██║ ╚████║   ██║   ╚██████╔╝██║ ╚═╝ ██║
  ╚═╝     ╚═╝  ╚═╝╚═╝  ╚═╝╚═╝  ╚═══╝   ╚═╝    ╚═════╝ ╚═╝     ╚═╝
```

### `[ SECURITY MODEL ]`

**`◈ AUTHENTICATE ──▶ ISOLATE ──▶ PROTECT ──▶ AUDIT ──▶ RESPOND ◈`**

</div>

---

## `◉ SECURITY DOMAINS`

```
  01 ── Authentication & API Keys
  02 ── Tenant Isolation
  03 ── Infrastructure Security
  04 ── File Analysis Security
  05 ── Investigation Security & Attribution
  06 ── AI Security Constraints
  07 ── Audit Logging
  08 ── Deception Environment Boundaries
```

---

## `◈ 01 — AUTHENTICATION & API KEYS`

```
  ┌─────────────────────────────────────────────────────────────┐
  │  IDENTITY VERIFICATION LAYER                                │
  │                                                             │
  │  User auth   →  email + password (bcrypt, never plaintext)  │
  │  JWT tokens  →  access: 30 min  │  refresh: 7 days         │
  │  API keys    →  phx_ prefix + 40 cryptographically random   │
  │                 characters (secrets.choice)                 │
  │  Key storage →  SHA-256 hash only. Plaintext shown once.    │
  │  Rotation    →  supported. Old hash replaced atomically.    │
  │  Revocation  →  immediate. is_active=False, usage blocked.  │
  └─────────────────────────────────────────────────────────────┘
```

**Key principles:**

- Passwords hashed with `bcrypt` using `passlib`. Work factor is not reduced.
- JWT signed with `HS256` and the application `SECRET_KEY`. Must be ≥ 64 chars in production.
- API key hashes computed with `hashlib.sha256`. Constant-time comparison used for verification.
- Plaintext API key is returned in the creation response body only — it is never stored.
- Expired keys are rejected at the dependency layer before any route handler executes.

---

## `◈ 02 — TENANT ISOLATION`

```
  ┌─────────────────────────────────────────────────────────────┐
  │  MULTI-TENANT BOUNDARY                                      │
  │                                                             │
  │  Every resource carries organisation_id                     │
  │                                                             │
  │  Request → AuthContext resolves org from token / API key    │
  │          → Every service query adds WHERE org_id = ?        │
  │          → Cross-org retrieval is structurally impossible   │
  │            through the application layer                    │
  │                                                             │
  │  User → Membership → Organisation (many-to-many)           │
  │  X-Organisation-Id header selects active org context        │
  └─────────────────────────────────────────────────────────────┘
```

- Organisation membership is verified on every authenticated request.
- A user with memberships in multiple organisations can only act within the selected context.
- Database queries never use `SELECT *` without an `organisation_id` predicate on tenant-scoped tables.

---

## `◈ 03 — INFRASTRUCTURE SECURITY`

```
  ┌─────────────────────────────────────────────────────────────┐
  │  NERVE — INFRASTRUCTURE BOUNDARY                            │
  │                                                             │
  │  NERVE is the ONLY module that communicates with Virtax.    │
  │                                                             │
  │  ◉  AI agents cannot directly invoke NERVE operations.      │
  │  ◉  Decoy environments are network-isolated from production.│
  │  ◉  Egress from decoy networks is blocked by policy.        │
  │  ◉  Infrastructure credentials are stored in env vars only. │
  │  ◉  Credentials are never logged or included in responses.  │
  │  ◉  Mock operations are labelled is_simulated=true in the   │
  │     database. A mock op is never described as real.         │
  └─────────────────────────────────────────────────────────────┘
```

**Provider boundary:**

```
  API request  →  route handler  →  service  →  NERVE module
                                                     │
                                        ┌────────────┴────────────┐
                                        │                         │
                                  MockProvider              VirtaxProvider
                                  (in-process)         (HTTP → Virtax cluster)
```

---

## `◈ 04 — FILE ANALYSIS SECURITY`

```
  ┌─────────────────────────────────────────────────────────────┐
  │  PARALLEL — FILE ANALYSIS BOUNDARY                          │
  │                                                             │
  │  ◉  Uploaded files are NEVER executed on the host OS.       │
  │  ◉  Dynamic analysis runs ONLY inside disposable Virtax VMs.│
  │  ◉  File size limit enforced before storage.                │
  │  ◉  File extension validated against allowlist.             │
  │  ◉  SHA-256 and MD5 computed on upload.                     │
  │  ◉  Identical files are stored once (content-addressed).    │
  │  ◉  Analysis jobs carry is_simulated flag when mock sandbox  │
  │     is used instead of a real Virtax environment.           │
  └─────────────────────────────────────────────────────────────┘
```

**Static analysis extracts (without execution):**

```
  ◉  Entropy           — detects packing / encryption
  ◉  Printable strings — min length 6 chars
  ◉  Embedded URLs     — regex extracted from string set
  ◉  Embedded IPs      — regex extracted from string set
  ◉  Embedded emails   — regex extracted from string set
  ◉  File type magic   — header byte signatures
  ◉  Verdict           — clean / suspicious / malicious (score-based)
```

---

## `◈ 05 — INVESTIGATION SECURITY & ATTRIBUTION`

```
  ┌─────────────────────────────────────────────────────────────┐
  │  ATTRIBUTION DISCIPLINE                                     │
  │                                                             │
  │  OBSERVED FACT   →  direct evidence (packet, log, hash)     │
  │  INFERENCE       →  supported by evidence, explicitly noted │
  │  HYPOTHESIS      →  plausible but unconfirmed               │
  │  UNKNOWN         →  declared explicitly when insufficient   │
  │                                                             │
  │  IP address  ≠  person identity                             │
  │  Geolocation ≠  physical address of a person                │
  │  Shared IPs (VPN / proxy / CGN) are explicitly noted.       │
  └─────────────────────────────────────────────────────────────┘
```

**Callback security:**

```
  ◉  Callback clients require consent_confirmed=true before registration.
  ◉  Each callback client carries a unique token (64-byte urlsafe secret).
  ◉  Token hash (SHA-256) stored. Plaintext returned once at registration.
  ◉  Response fields filtered to the client's declared allowed_fields list.
  ◉  Callbacks beyond max_callbacks are rejected.
  ◉  Expired tokens are rejected.
  ◉  Unauthenticated callback data is never accepted as verified evidence.
  ◉  Active device investigation research is restricted to explicitly
     owned or authorised test environments only.
```

---

## `◈ 06 — AI SECURITY CONSTRAINTS`

```
  ┌─────────────────────────────────────────────────────────────┐
  │  AI AGENT BOUNDARY                                          │
  │                                                             │
  │  ◉  AI receives ONLY evidence from the current investigation│
  │  ◉  AI CANNOT execute shell commands                        │
  │  ◉  AI CANNOT provision infrastructure                      │
  │  ◉  AI CANNOT make production-impacting changes             │
  │  ◉  All AI recommendations require human approval           │
  │     before execution (pending_approval → approved → execute)│
  │  ◉  Rule-based fallback output is explicitly labelled       │
  │     is_rule_based=true — never represented as AI-generated  │
  │  ◉  AI API keys stored in env vars only, never in code      │
  └─────────────────────────────────────────────────────────────┘
```

**Supported AI providers:**

| `PROVIDER` | `SDK` | `ENV VAR` |
|---|---|---|
| OpenAI | `openai>=1.35.0` | `AI_PROVIDER=openai` |
| Anthropic Claude | `anthropic>=0.30.0` | `AI_PROVIDER=claude` |
| OpenRouter | `openai>=1.35.0` | `AI_PROVIDER=openrouter` |
| Rule-based fallback | built-in | `AI_PROVIDER=rule_based` |

---

## `◈ 07 — AUDIT LOGGING`

```
  ┌─────────────────────────────────────────────────────────────┐
  │  AUDIT TRAIL                                                │
  │                                                             │
  │  Every significant operation writes to audit_logs.          │
  │                                                             │
  │  Fields:                                                    │
  │    actor_id      — who performed the action                 │
  │    actor_type    — user | api_key | system                  │
  │    action        — namespaced string (e.g. event.ingested)  │
  │    target_type   — entity type affected                     │
  │    target_id     — entity ID affected                       │
  │    context       — JSON blob with relevant metadata         │
  │    ip_address    — originating IP where available           │
  │    created_at    — UTC timestamp                            │
  │                                                             │
  │  Audit entries are append-only. No update or delete.        │
  │  Evidence access is tracked separately in                   │
  │  EvidenceAccessRecord (action, actor, timestamp, IP).       │
  └─────────────────────────────────────────────────────────────┘
```

**Operations always audited:**

```
  ◉  User registration and login
  ◉  Organisation and application creation
  ◉  API key creation, rotation, revocation
  ◉  Security event ingestion
  ◉  Incident creation and status changes
  ◉  Decoy environment provisioning and termination
  ◉  Investigation creation and updates
  ◉  Callback client registration and callback receipt
  ◉  Evidence storage and integrity verification
  ◉  AI report generation
  ◉  Response action approval, rejection, execution
  ◉  Infrastructure operations (create, start, terminate)
```

---

## `◈ 08 — DECEPTION ENVIRONMENT BOUNDARIES`

```
  ┌─────────────────────────────────────────────────────────────┐
  │  DECEPTION BOUNDARY RULES                                   │
  │                                                             │
  │  ◉  Decoys contain ONLY synthetic data.                     │
  │     Real credentials, PII, production secrets are NEVER     │
  │     copied into a decoy environment.                        │
  │                                                             │
  │  ◉  Routing decision happens BEFORE the suspicious session  │
  │     reaches production. The session never touches the real  │
  │     application and is then transferred — it never enters.  │
  │                                                             │
  │  ◉  Decoy network is isolated from the production network.  │
  │                                                             │
  │  ◉  Egress from decoy environments is blocked by default    │
  │     (egress_policy=blocked). Cannot be used to attack       │
  │     unrelated systems.                                      │
  │                                                             │
  │  ◉  Environments have a configured lifetime (default 2h).   │
  │     Cleanup is automatic on expiry.                         │
  │                                                             │
  │  ◉  All environment operations are recorded with            │
  │     is_simulated reflecting the actual provider used.       │
  └─────────────────────────────────────────────────────────────┘
```

---

<div align="center">

```
  ─────────────────────────────────────────────────────────────
  PHANTOM  ◈  Security Model  ◈  Adaptive Cyber Deception
  Copyright (c) 2026 Fredrick Okwudili  ◈  MIT Licence
  ─────────────────────────────────────────────────────────────
```

</div>
