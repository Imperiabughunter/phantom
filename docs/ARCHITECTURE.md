# PHANTOM Architecture

## Overview

PHANTOM is an API-first adaptive cyber deception and threat intelligence platform built on
Virtax microVM infrastructure. It is implemented as a modular monolith in Python (FastAPI)
with a vanilla JavaScript frontend served by Vite.

The operational loop is: **Detect → Deceive → Observe → Attribute → Respond**

---

## Architectural Philosophy

- **Modular monolith.** All modules share one deployable Python process with clean internal
  boundaries. Each module owns its routes, models, schemas, and service layer. Any module can
  be extracted into an independent service without a full rewrite.
- **Infrastructure isolation.** Only NERVE communicates with Virtax. All other modules request
  infrastructure through the NERVE service interface.
- **Provider abstraction.** NERVE supports a mock provider (default for local development) and
  a real Virtax provider (requires a configured Virtax/KVM environment). One env-var switch.
- **Event-driven processing.** Redis drives background job processing via ARQ. API responses
  never block on slow operations — long jobs return a job reference immediately.
- **Evidence integrity.** Every piece of evidence receives a SHA-256 hash at ingestion.
  Verification recomputes and compares; mismatches are flagged `tampered`.
- **Attribution discipline.** The system distinguishes observed facts, inferences, hypotheses,
  and unknowns at every layer. Human identity is never asserted from a network observation
  alone.

---

## Module Map

```
PHANTOM CORE        — Org, user, app, API key, RBAC, audit
SENTINEL            — Event ingestion, detection rules, risk scoring, incidents
GHOST               — Decoy profiles, environment lifecycle, fork pool, session collection, routing
GATEWAY             — Traffic routing decision engine (nginx + app-middleware patterns)
PARALLEL            — File analysis: static analysis, job lifecycle, MITRE mapping
CYBER DETECTIVE     — Investigations, callbacks, beacons, network correlation, attribution
TRACE               — IP / domain / ASN enrichment, indicator management
VAULT               — Evidence preservation, SHA-256 integrity, chain of custody
INTELLIGENCE        — AI-orchestrated report generation (OpenAI / Claude / OpenRouter)
NERVE               — Infrastructure provider abstraction (Virtax / mock)
RESPONSE            — Defensive recommendations, human approval workflows, action execution
```

---

## Technology Stack

| Layer | Technology |
|---|---|
| Backend language | Python 3.12 |
| Web framework | FastAPI (ASGI) |
| Data validation | Pydantic v2 |
| ORM | SQLAlchemy 2 (async) |
| Migrations | Alembic |
| Database | PostgreSQL 15+ |
| Cache / queues | Redis 7+ |
| Background jobs | ARQ (async Redis Queue) |
| HTTP client | HTTPX |
| Auth | python-jose (JWT HS256), passlib/bcrypt |
| Testing | Pytest + pytest-asyncio |
| Frontend bundler | Vite 5 |
| Frontend language | Vanilla JavaScript (ES modules) |
| Infrastructure | Virtax (microVM / KVM) |
| AI providers | OpenAI · Anthropic Claude · OpenRouter |

---

## Directory Layout

```
phantom/
├── backend/
│   ├── app/
│   │   ├── main.py                   FastAPI application entry point, router registration
│   │   ├── __main__.py               python -m app entry
│   │   ├── api/                      HTTP route definitions — one file per module
│   │   │   ├── beacon_routes.py      Beacon management + public /b/{token} endpoint
│   │   │   ├── core_routes.py        Auth, orgs, apps, API keys, audit
│   │   │   ├── detective_routes.py   Investigations, findings, callbacks
│   │   │   ├── gateway_routes.py     /probe, /check (nginx), /decoy (proxy)
│   │   │   ├── ghost_routes.py       Decoy profiles, environments, sessions, policies
│   │   │   ├── intelligence_routes.py AI report generation
│   │   │   ├── nerve_routes.py       Infrastructure health, resources, operations
│   │   │   ├── overview_routes.py    Dashboard metrics, system status
│   │   │   ├── parallel_routes.py    File upload, analysis jobs, reports
│   │   │   ├── sentinel_routes.py    Security events, detection rules, incidents
│   │   │   ├── trace_routes.py       Indicator lookup and enrichment
│   │   │   ├── vault_routes.py       Evidence store and verification
│   │   │   └── ws_routes.py          WebSocket /ws/updates endpoint
│   │   ├── core/                     Cross-cutting infrastructure
│   │   │   ├── audit.py              Append-only audit log helper
│   │   │   ├── config.py             Pydantic Settings — all env vars
│   │   │   ├── dependencies.py       FastAPI dependency injection (auth, DB session)
│   │   │   ├── events.py             Lifespan event helpers
│   │   │   ├── exceptions.py         PhantomException hierarchy + handlers
│   │   │   ├── logging.py            Structured JSON logging configuration
│   │   │   ├── redis.py              Redis connection pool
│   │   │   ├── security.py           JWT, bcrypt, API key generation + hashing
│   │   │   └── websocket_manager.py  Org-scoped WebSocket connection registry
│   │   ├── database/
│   │   │   └── base.py               Async engine, session factory, declarative base
│   │   ├── decoys/
│   │   │   └── web.py                Fake web application served inside decoy environments
│   │   ├── integrations/             Placeholder for external provider adapters
│   │   ├── models/                   SQLAlchemy ORM models — one file per module
│   │   │   ├── core.py               Organisation, User, Membership, Application, APIKey, AuditLog
│   │   │   ├── detective.py          Investigation, Finding, Relationship, CallbackClient,
│   │   │   │                         CallbackEvent, BeaconClient, BeaconHit
│   │   │   ├── ghost.py              DecoyProfile, DecoyEnvironment, DecoySession,
│   │   │   │                         SessionActivity, RoutingPolicy, DecoyFork
│   │   │   ├── intelligence.py       AIReport
│   │   │   ├── mixins.py             UUIDPrimaryKeyMixin, TimestampMixin, utcnow
│   │   │   ├── nerve.py              InfrastructureResource, InfrastructureOperation
│   │   │   ├── parallel.py           SubmittedFile, AnalysisJob, AnalysisReport
│   │   │   ├── response.py           ResponseRecommendation, ResponseAction, ApprovalRecord
│   │   │   ├── sentinel.py           SecurityEvent, DetectionRule, Incident
│   │   │   ├── trace.py              ThreatIndicator, IndicatorEnrichment
│   │   │   └── vault.py              Evidence, EvidenceAccessRecord
│   │   ├── modules/
│   │   │   └── nerve/                Infrastructure provider module
│   │   │       ├── provider.py       BaseProvider interface + factory (get_provider())
│   │   │       └── service.py        NERVE business logic
│   │   ├── schemas/                  Pydantic request/response schemas — one file per module
│   │   │   ├── common.py             Shared pagination and envelope types
│   │   │   ├── core.py               Auth, org, app, API key schemas
│   │   │   ├── detective.py          Investigation, finding, callback, beacon schemas
│   │   │   ├── ghost.py              Decoy profile, environment, session, fork, policy schemas
│   │   │   ├── intelligence.py       Report request/response schemas
│   │   │   ├── nerve.py              Infrastructure resource/operation schemas
│   │   │   ├── parallel.py           File, job, report schemas
│   │   │   ├── response_module.py    Recommendation and action schemas
│   │   │   ├── sentinel.py           Event, rule, incident schemas
│   │   │   ├── trace.py              Indicator and enrichment schemas
│   │   │   └── vault.py              Evidence and access record schemas
│   │   ├── services/                 Business logic — one file per module
│   │   │   ├── auth.py               Registration, login, token management
│   │   │   ├── beacon.py             Beacon client/hit create and query
│   │   │   ├── detective.py          Investigation CRUD, findings, callbacks
│   │   │   ├── ghost.py              Decoy lifecycle, session management, routing lookup
│   │   │   ├── intelligence.py       AI provider dispatch, report persistence
│   │   │   ├── organisations.py      Org and membership management
│   │   │   ├── parallel.py           File ingestion, analysis job dispatch
│   │   │   ├── response_module.py    Recommendation generation, approval workflow
│   │   │   ├── sentinel.py           Event ingestion, risk scoring, incident correlation
│   │   │   ├── trace.py              Indicator lookup and enrichment dispatch
│   │   │   └── vault.py              Evidence storage, SHA-256 verification
│   │   └── workers/
│   │       └── ghost_worker.py       ARQ background job: decoy environment provisioning
│   ├── alembic/
│   │   ├── env.py                    Alembic async migration environment
│   │   ├── script.py.mako            Migration script template
│   │   └── versions/
│   │       ├── 0001_initial.py       Core schema
│   │       ├── 0002_rename_metadata_columns.py
│   │       ├── 0003_add_beacon_tables.py
│   │       └── 0004_add_decoy_forks.py  DecoyFork table + template_point_id column
│   ├── tests/
│   │   ├── conftest.py               Shared fixtures (in-memory SQLite, test client)
│   │   ├── test_core.py              Auth, org, app, API key tests
│   │   ├── test_detective.py         Investigation, callback, beacon tests
│   │   ├── test_fork.py              DecoyFork feature tests (mock, flag-on and flag-off)
│   │   ├── test_gateway.py           Gateway probe and routing tests
│   │   ├── test_ghost.py             Decoy profile, environment, session tests
│   │   ├── test_integration.py       End-to-end integration tests (requires Postgres)
│   │   ├── test_nerve.py             NERVE provider tests
│   │   ├── test_parallel.py          File analysis tests
│   │   ├── test_security.py          JWT, API key, password hashing tests
│   │   ├── test_sentinel.py          Event ingestion and risk scoring tests
│   │   ├── test_vault.py             Evidence and integrity verification tests
│   │   └── test_virtax_live.py       Live Virtax provider tests (requires KVM cluster)
│   ├── alembic.ini
│   ├── pytest.ini
│   ├── requirements.txt
│   └── start.py                      Startup helper (sets cwd, runs uvicorn)
│
├── frontend/
│   ├── index.html                    SPA shell — strict CSP, no inline scripts
│   ├── vite.config.js                Dev proxy: /api/* → localhost:8000
│   ├── package.json
│   └── src/
│       ├── main.js                   Client-side router, auth guard, nav rendering
│       ├── pages/                    One JS module per module page
│       │   ├── overview.js           Dashboard metrics and system status
│       │   ├── sentinel.js           Events, detection rules, incidents
│       │   ├── ghost.js              Decoy profiles, environments, sessions, policies
│       │   ├── parallel.js           File submission, jobs, analysis reports
│       │   ├── detective.js          Investigations, findings, callbacks, beacons
│       │   ├── trace.js              Indicator lookup and enrichment
│       │   ├── vault.js              Evidence list and verification
│       │   ├── intelligence.js       Report generation and listing
│       │   ├── response_page.js      Recommendations, actions, approval workflow
│       │   ├── nerve.js              Infrastructure resources and operations
│       │   ├── api_keys.js           API key management
│       │   ├── applications.js       Application management
│       │   └── settings.js           Organisation settings
│       ├── components/
│       │   └── modal.js              Reusable modal dialog component
│       ├── services/
│       │   ├── api.js                Full backend API client (every endpoint)
│       │   ├── auth.js               Token storage, login/logout, session guard
│       │   └── websocket.js          WebSocket connection management + event dispatch
│       ├── styles/
│       │   ├── base.css              CSS variables, reset, typography
│       │   ├── components.css        Buttons, badges, cards, forms, tables
│       │   ├── dashboard.css         Dashboard layout, metric cards, charts
│       │   └── layout.css            Sidebar, top bar, page container
│       └── utils/
│           ├── formatters.js         Date, risk score, severity, bytes formatting
│           ├── notifications.js      Toast notification system
│           └── validators.js         Input validation helpers
│
├── phantom_sdk/                      Official Python SDK
│   ├── pyproject.toml
│   ├── README.md
│   ├── phantom_sdk/
│   │   ├── client.py                 PhantomClient — entry point with all resources
│   │   ├── auth.py                   Token refresh and auth header management
│   │   ├── exceptions.py             PhantomAPIError hierarchy
│   │   └── resources/                One resource class per API surface
│   │       ├── base.py               BaseResource with shared request logic
│   │       ├── events.py             events.create(), events.list()
│   │       ├── incidents.py          incidents.list(), incidents.get(), incidents.investigate()
│   │       ├── ghost.py              Decoy profiles, environments, sessions, policies
│   │       ├── parallel.py           File submission, jobs, reports
│   │       ├── detective.py          Investigations, findings, callbacks
│   │       ├── trace.py              Indicator lookup
│   │       ├── vault.py              Evidence storage and verification
│   │       ├── intelligence.py       Report generation
│   │       └── response.py           Recommendations and actions
│   └── tests/
│       └── test_sdk.py
│
├── gateway/                          nginx gateway integration
│   ├── default.conf.template         HTTP gateway — auth_request + decoy proxy
│   └── ssh.conf.stream-template      TCP stream config for SSH decoy port routing
│
├── docs/
│   ├── ARCHITECTURE.md               This document
│   ├── API.md                        Full REST API reference
│   ├── CYBER_DETECTIVE.md            Investigation, callback, and beacon deep-dive
│   ├── DATABASE.md                   Schema diagrams and migration notes
│   ├── DECOY_FORK.md                 Decoy fork deep-dive: what it is, how it works, evidence
│   ├── DEPLOYMENT.md                 Production deployment guide
│   ├── DEVELOPER_INTEGRATION_GUIDE.md Step-by-step SDK/API integration walkthrough
│   ├── DEVELOPMENT.md                Local development setup and conventions
│   ├── LIMITATIONS.md                Known limitations and future work
│   ├── SECURITY.md                   Full security model and threat model
│   └── VIRTAX_INTEGRATION.md         Virtax microVM cluster setup and usage
│
├── scripts/
│   └── seed.py                       Seed demo org, user, app, detection rules, events
│
├── .env.example                      All supported environment variables with comments
├── docker-compose.yml                Dev: PostgreSQL 15 + Redis 7 (backend/frontend run outside)
├── docker-compose.server.yml         Production compose (backend + nginx gateway included)
├── AUTHORIZED_USE.md                 Authorised use policy
├── LICENSE                           MIT
└── NOTICE                            Third-party component licences
```

---

## Request Lifecycle

```
Client HTTP request
        │
        ▼
FastAPI middleware stack
  ├─ CORSMiddleware       — origin allow-list from CORS_ORIGINS env var
  ├─ GZipMiddleware       — responses ≥ 1 KB
  └─ security_headers     — X-Content-Type-Options, X-Frame-Options: DENY,
                            Referrer-Policy: no-referrer
        │
        ▼
Route handler  (api/)
  └─ Pydantic schema validation on request body
        │
        ▼
Dependency injection  (core/dependencies.py)
  ├─ Resolve authenticated principal from X-API-Key or Authorization: Bearer
  ├─ Scope to organisation (every query filtered by organisation_id)
  └─ Provide async DB session
        │
        ▼
Service layer  (services/)
  └─ Business logic, DB reads/writes via SQLAlchemy async session
        │
        ├─ Long-running work ──▶ Redis/ARQ job ──▶ Workers
        │                                               │
        │                                    WebSocket push on completion
        │
        └─ Audit log entry appended (append-only)
        │
        ▼
Pydantic response schema serialisation
        │
        ▼
HTTP response to client
```

---

## Gateway Traffic Diversion Architecture

PHANTOM supports two integration patterns. Both converge on the same GHOST session and
intelligence pipeline.

### Pattern A — nginx reverse proxy (transparent, recommended for production)

```
Incoming request
        │
        ▼
  ┌─────────────────────────────────────────────────────────┐
  │  nginx  (gateway/default.conf.template)                 │
  │                                                         │
  │  1. auth_request → GET /gateway/check (2 s timeout)     │
  │     204  → production                                   │
  │     403  → @decoy  (cached DECOY_SESSION_IDLE_MINUTES)  │
  │     401  → production (bad key — unknown visitor)       │
  │     500/timeout → @check_stale                          │
  │       cached 403 → decoy  (attacker stays out)          │
  │       no cache entry → production (unknown visitor)     │
  │                                                         │
  │  2. @decoy → POST /gateway/decoy                        │
  │     PHANTOM proxies to live decoy VM (or fork machine)  │
  │     Records session activity; strips passwords from logs│
  └─────────────────────────────────────────────────────────┘
```

**Closed-circuit guarantee (Rule 4):** A previously-diverted attacker stays out of
production even when PHANTOM is unreachable, via two layers:

1. nginx caches the 403 decision keyed on `(source_ip, application_id)` and serves it
   stale for `DECOY_SESSION_IDLE_MINUTES` when PHANTOM errors. Unknown visitors fall
   through to production — only addresses with a cached 403 are held back.
2. `/check` writes `divert:{org_id}:{app_id}:{source_ip}` to Redis (TTL =
   `DECOY_SESSION_IDLE_MINUTES × 60`) after committing the session. When PHANTOM is
   up but the DB is momentarily slow, the Redis fast path answers 403 without a DB query.

nginx config receives four environment variables:
- `PRODUCTION_URL` — the backend being protected
- `PHANTOM_URL` — PHANTOM backend base URL
- `PHANTOM_API_KEY` — scoped API key
- `PHANTOM_APPLICATION_ID` — registered application ID

An SSH gateway variant (`gateway/ssh.conf.stream-template`) uses nginx `stream {}` to
route TCP connections to SSH decoy environments running Cowrie.

### Pattern B — application middleware (self-managed routing)

The application calls `POST /gateway/probe` with a `risk_score` and decides the routing
itself. Used when inserting nginx is not possible.

```
App middleware
  │
  ├─ POST /events            → get risk_score from SENTINEL
  │
  └─ if risk_score ≥ 0.3
       POST /gateway/probe   → decision: routed_to_production | routed_to_decoy
       if routed_to_decoy    → redirect/proxy to decoy host
```

---

## Infrastructure Provider Strategy

NERVE exposes a `BaseProvider` abstract interface (`modules/nerve/provider.py`).
Two implementations exist:

| | MockProvider | VirtaxProvider |
|---|---|---|
| Activation | `PHANTOM_INFRA_PROVIDER=mock` | `PHANTOM_INFRA_PROVIDER=virtax` |
| Mechanism | In-process simulation, no real VMs | HTTP calls to Virtax REST bridge |
| `is_simulated` flag | `true` on all records | `false` |
| Available on Windows | Yes | No — requires Linux/KVM |
| Required env vars | None | `VIRTAX_API`, `VIRTAX_API_KEY` |

The startup log and system-status endpoint always declare which provider is active.
Mock operations are never described as real infrastructure events.

---

## AI Provider Strategy

INTELLIGENCE uses a `BaseAIProvider` interface. Three live implementations plus a fallback:

| Provider | Activation | Model config |
|---|---|---|
| OpenAI | `AI_PROVIDER=openai` | `AI_MODEL=gpt-4o` (default) |
| Anthropic Claude | `AI_PROVIDER=claude` | `AI_MODEL=claude-3-5-sonnet-20241022` |
| OpenRouter | `AI_PROVIDER=openrouter` | Any model slug; set `AI_BASE_URL` |
| Rule-based | `AI_PROVIDER=rule_based` | Deterministic, no API key needed |

AI agents receive only the evidence associated with the current investigation. They cannot
invoke infrastructure operations or execute shell commands. Rule-based output is explicitly
labelled `[RULE-BASED ANALYSIS]`.

---

## Beacon Infrastructure

CYBER DETECTIVE includes a passive beacon system for adversary tracking inside decoy content.

| Beacon type | What is served | How the hit is recorded |
|---|---|---|
| `pixel` | 1×1 transparent GIF | Server-side HTTP connection metadata |
| `js` | JavaScript snippet (standard Web APIs) | Browser fingerprint POSTed back by the script |
| `doc` | HTML redirect + embedded pixel | Same as pixel; intended for document/email embeds |
| `custom` | Developer-uploaded file | Served verbatim; hit recorded on GET |

The public endpoint `/b/{token}` requires no authentication — the token is the credential.
All collection is passive (no code pushed to target). `consent_confirmed=True` is required
to activate a beacon client.

---

## Decoy Fork System (PHANTOM_DECOY_FORK)

When `PHANTOM_DECOY_FORK=true`, each new attacker diverted to a `web_app` or `api_server`
decoy receives a **private copy** of the environment instead of sharing the template machine.
SSH decoys are unaffected.

### How it works

```
Environment provisioned
        │
        ▼
create_snapshot(template_machine) → template_point_id stored on DecoyEnvironment
        │
        ▼
fill_fork_pool() — pre-fork DECOY_FORK_POOL_SIZE machines from the point (async, best-effort)
        │
New attacker arrives → /check → open_session()
        │
        ▼
claim_fork() — SELECT … FOR UPDATE SKIP LOCKED — atomic; two sessions never share one fork
        │
        ├─ Fork available → session routed to its private machine via /decoy
        └─ Pool empty     → session uses the shared environment (graceful degradation)
        │
Session ends / environment terminated
        │
        ▼
_capture_fork() — create_snapshot(fork_machine) → evidence_point_id
                  Build JSON manifest (point id, session id, source IP, activity SHA-256)
                  vault.store_evidence() → Vault record with SHA-256 of manifest
        │
        ▼
_terminate_fork() — terminate fork machine + network
        │
_cleanup_template_point() — delete template point only when no evidence record references it
                             Evidence points are NEVER deleted by PHANTOM
```

### Closed circuit

Every fork machine is created with `egress=False` on its `NetDevice`. This is set
explicitly on `fork_machine()` — a machine restored from a point does not inherit the
original's network settings.

### Vault evidence

The Vault record's file content is a JSON manifest with schema
`phantom-decoy-capture-v1`. Its SHA-256 proves the manifest and activity log are
unchanged. It does not hash the point's memory or disk — that is Virtax's responsibility.

Evidence points are retained in Virtax until the Vault record is explicitly deleted. The
template point is deleted when the environment is reset or terminated, provided no evidence
record references it.

### Configuration (all from `.env`)

| Variable | Default | Purpose |
|---|---|---|
| `PHANTOM_DECOY_FORK` | `false` | Master switch — off leaves all existing behaviour unchanged |
| `DECOY_FORK_POOL_SIZE` | `2` | Warm forks pre-provisioned per environment |
| `DECOY_FORK_MAX` | `10` | Hard cap on live forks per environment |
| `DECOY_SESSION_IDLE_MINUTES` | `30` | Session idle window; also the Redis divert-cache TTL |
| `DECOY_MAX_ACTIVITY` | `1000` | Activity records kept per session |

### New API endpoints

| Endpoint | Description |
|---|---|
| `GET /ghost/environments/{id}/forks` | List all fork records for an environment |
| `POST /ghost/sessions/{id}/capture` | Capture the fork attached to a session on demand |

### New database objects (migration 0004)

- `decoy_environments.template_point_id` — Virtax point id captured once after provisioning
- `decoy_forks` table — per-fork lifecycle, capture timing, evidence linkage

Full decoy fork documentation: [`DECOY_FORK.md`](DECOY_FORK.md)

---

## WebSocket Real-Time Updates

`/ws/updates` maintains per-organisation connection registries via `websocket_manager.py`.
Authentication: `?token=<JWT>` or `?api_key=phx_...` query parameter.
Keep-alive ping every 25 seconds.

Event types pushed to connected clients:

| Event | Trigger |
|---|---|
| `incident.created` | SENTINEL creates a new incident |
| `incident.updated` | Incident status or risk score changes |
| `environment.status_changed` | Decoy environment transitions state |
| `analysis_job.completed` | PARALLEL job finishes |
| `investigation.updated` | Detective investigation modified |
| `response.action_updated` | Response action status changes |
| `beacon.hit` | Beacon URL receives a hit |

---

## Tenant Isolation

Every resource model carries an `organisation_id` column. All service-layer queries filter
by the calling organisation's ID, resolved from the authenticated API key or JWT session.
Cross-organisation data access is structurally impossible through the application layer.

---

## Security Controls

| Control | Implementation |
|---|---|
| API keys at rest | SHA-256 hash — plaintext returned only at creation |
| Passwords | bcrypt via passlib |
| Session tokens | JWT HS256 — 30-min access, 7-day refresh |
| Rate limiting | Redis sliding window per API key (default 120 req/min) |
| File uploads | Validated by extension allowlist, MIME type, and size (≤ 50 MB). Never executed on host OS. |
| Secret field redaction | Passwords/tokens in gateway-proxied POST bodies are stripped before logging |
| Security response headers | `X-Content-Type-Options`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer` |
| Frontend CSP | `default-src 'none'` — no inline scripts, no external resources |
| CORS | Restricted to `CORS_ORIGINS` env var allow-list |
| Audit log | Append-only. Actor, action, target, IP, and context recorded for every significant operation. |
| Decoy egress | Default policy `blocked` — no outbound traffic from decoy environments |

---

## Known Limitations (Phase 1)

| # | Area | Detail |
|---|---|---|
| 1 | Real infrastructure | Virtax provider requires Linux/KVM. Windows/macOS uses mock only. |
| 2 | Dynamic file analysis | Requires a live Virtax sandbox. Static analysis works on all platforms. |
| 3 | AI reports | Falls back to rule-based analysis when no `AI_API_KEY` is set. Output is labelled. |
| 4 | ARQ workers | Must be started separately for production (`arq app.workers.ghost_worker.WorkerSettings`). Jobs run inline in development. |
| 5 | SSH decoy | Requires the Virtax cluster to expose a public TCP port for Cowrie. SSH decoys are not forked. |
| 6 | Geolocation | Derived from public data. Approximate. Does not identify individuals. |
| 7 | Fork pool refill | Pool is refilled synchronously during provisioning (best-effort). Background refill on request arrival. No dedicated ARQ job yet. |
| 8 | Fork isolation | Attackers who share a NAT address are diverted together (by IP). An attacker who changes IP looks new until SENTINEL scores them again. |
| 9 | Evidence point retention | Evidence points remain in Virtax until the Vault record is manually deleted. No automatic retention policy is enforced yet. |

Full limitations record: [`LIMITATIONS.md`](LIMITATIONS.md)
