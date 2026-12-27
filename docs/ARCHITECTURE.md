# PHANTOM Architecture

## Overview

PHANTOM is an API-first adaptive cyber deception and threat intelligence platform built on Virtax microVM infrastructure. It is implemented as a modular monolith in Python (FastAPI) with a vanilla JavaScript frontend served by Vite.

## Architectural Philosophy

- Modular monolith: all modules share one deployable Python process, with clear internal boundaries that allow future extraction into independent services.
- Infrastructure isolation: only NERVE communicates with Virtax. All other modules use the NERVE interface.
- Provider abstraction: NERVE supports a mock provider (default for local development) and a real Virtax provider (requires a configured Virtax environment).
- Event-driven processing: Redis drives background job processing. API responses never block on slow operations.
- Evidence integrity: every piece of evidence receives a SHA-256 hash at ingestion. Verification compares the stored hash against the current file content.
- Attribution discipline: the system distinguishes observed facts, inferences, hypotheses, and unknowns at every layer.

## Module Map

```
PHANTOM CORE        - Org, user, app, API key, RBAC, audit
SENTINEL            - Event ingestion, detection rules, risk scoring, incidents
GHOST               - Decoy profiles, environment lifecycle, session collection, routing
PARALLEL            - File analysis, static analysis, job lifecycle
CYBER DETECTIVE     - Investigations, callbacks, network correlation, attribution
TRACE               - IP/domain/ASN enrichment, indicator management
VAULT               - Evidence preservation, integrity verification
INTELLIGENCE        - AI-orchestrated report generation, technique mapping
NERVE               - Infrastructure provider abstraction (Virtax / mock)
RESPONSE            - Defensive recommendations, approval workflows
```

## Technology Stack

| Layer | Technology |
|---|---|
| Backend language | Python 3.12 |
| Web framework | FastAPI |
| Data validation | Pydantic v2 |
| ORM | SQLAlchemy 2 (async) |
| Migrations | Alembic |
| Database | PostgreSQL 15+ |
| Event processing | Redis 7+ |
| Background jobs | ARQ (async Redis Queue) |
| HTTP client | HTTPX |
| Testing | Pytest + pytest-asyncio |
| Frontend bundler | Vite |
| Frontend language | Vanilla JavaScript (ES modules) |
| Infrastructure | Virtax (microVM) |

## Directory Layout

```
phantom/
  backend/
    app/
      main.py               FastAPI application entry point
      core/                 Config, security, dependencies, exceptions
      api/                  Route definitions by module
      models/               SQLAlchemy ORM models
      schemas/              Pydantic request/response schemas
      services/             Business logic
      repositories/         Database access layer
      modules/              Module-specific logic
        sentinel/
        ghost/
        parallel/
        detective/
        trace/
        vault/
        intelligence/
        nerve/
        response/
      integrations/         External provider adapters
      workers/              ARQ background job definitions
      database/             Session, engine, base
    tests/
    alembic/
    requirements.txt
  frontend/
    index.html
    package.json
    vite.config.js
    src/
  phantom_sdk/
  docs/
  scripts/
  .env.example
  docker-compose.yml
  README.md
  LICENSE
  AUTHORIZED_USE.md
```

## Request Lifecycle

1. Client sends HTTP request with API key or JWT.
2. FastAPI dependency resolves the authenticated principal and tenant.
3. Route handler validates input via Pydantic schema.
4. Service layer executes business logic, writes to PostgreSQL through repository.
5. Long-running work is dispatched to Redis as an ARQ job.
6. Response is returned immediately with a job reference where appropriate.
7. WebSocket connections receive real-time status updates as jobs progress.
8. Every significant operation appends an audit log entry.

## Tenant Isolation

Every resource model carries an `organisation_id` foreign key. All repository queries filter by the calling organisation's ID resolved from the authenticated API key or session. Cross-organisation data access is impossible through the application layer.

## Infrastructure Provider Strategy

NERVE exposes a `BaseProvider` abstract interface. Two implementations exist:

- `MockProvider`: in-memory simulation of machine lifecycle. Used by default when `PHANTOM_INFRA_PROVIDER=mock`. Never claims to provision real infrastructure.
- `VirtaxProvider`: communicates with a configured Virtax control API endpoint. Requires `VIRTAX_API` and `VIRTAX_API_KEY`. Only available on a Linux/KVM host that can reach a Virtax cluster.

The application startup log clearly states which provider is active. Mock operations set `is_simulated=true` on all resource and operation records. Real Virtax operations set `is_simulated=false`.

## AI Provider Strategy

INTELLIGENCE uses a `BaseAIProvider` interface. Two implementations:

- `RuleBasedProvider`: deterministic rule-based analysis. Used when no AI credentials are configured. Output is labelled `[RULE-BASED ANALYSIS]`.
- `OpenAIProvider`: calls a configured OpenAI-compatible endpoint. Requires `AI_API_KEY`.

AI agents receive only the evidence associated with the current investigation. They cannot directly invoke infrastructure operations.

## Security Controls

- API keys stored as bcrypt hashes; plaintext returned only at creation time.
- Passwords hashed with bcrypt.
- JWT tokens for user sessions (short-lived access + refresh).
- Rate limiting per API key via Redis sliding window.
- File uploads validated by MIME type, extension, and size limit before analysis.
- Uploaded files never executed on the host OS.
- CORS restricted to configured origins.
- Security headers applied via middleware.
- Audit log entries are append-only.

## Known Limitations (Phase 1)

- Virtax real provider requires a Linux/KVM host. Local Windows development uses mock provider only.
- Dynamic malware execution in PARALLEL requires a live Virtax environment; static analysis is always available.
- AI report generation falls back to rule-based analysis when no AI API key is configured.
- Approximate geolocation is derived from public data; it does not identify individuals.
