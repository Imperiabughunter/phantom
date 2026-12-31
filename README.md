<!--
  ██████╗ ██╗  ██╗ █████╗ ███╗   ██╗████████╗ ██████╗ ███╗   ███╗
  ██╔══██╗██║  ██║██╔══██╗████╗  ██║╚══██╔══╝██╔═══██╗████╗ ████║
  ██████╔╝███████║███████║██╔██╗ ██║   ██║   ██║   ██║██╔████╔██║
  ██╔═══╝ ██╔══██║██╔══██║██║╚██╗██║   ██║   ██║   ██║██║╚██╔╝██║
  ██║     ██║  ██║██║  ██║██║ ╚████║   ██║   ╚██████╔╝██║ ╚═╝ ██║
  ╚═╝     ╚═╝  ╚═╝╚═╝  ╚═╝╚═╝  ╚═══╝   ╚═╝    ╚═════╝ ╚═╝     ╚═╝
-->

# PHANTOM

**An entry for the [Virtax Holiday Hackathon](https://virtax.dev/hackathon).** PHANTOM diverts
attackers into decoy microVMs on Virtax, gives each one a private copy, and keeps that copy's
state as evidence.

**▶ [Watch the demo (2:55)](https://youtu.be/u0t9QXTionU)**

## What was built during the hackathon

The hackathon opened on 21 December 2026; this repository's history starts on 27 December.

- **Virtax provider** (`backend/app/modules/nerve/provider.py`): decoy microVMs, capture to points, forks
- **Decoy Forks** ([`docs/DECOY_FORK.md`](docs/DECOY_FORK.md)): a warm pool and one microVM per attacker
- **Gateway** (`gateway/`, `backend/app/api/gateway_routes.py`): nginx asks PHANTOM where each request goes
- Detection, decoy sessions, evidence vault, console and Python SDK

## How PHANTOM uses Virtax

| Virtax primitive | What PHANTOM does with it | Why it matters |
|---|---|---|
| Machine from an OCI image | Each decoy is a microVM | An attacker is never on a production host |
| Point (capture) | Template of a clean decoy; evidence of a used one | The state the attacker left can be examined later |
| Machine from a point | A warm pool of forks, one per attacker, carrying on from the template's memory and disk | Attackers cannot see or affect each other |
| Network per machine, `egress=False` | Every decoy and fork gets its own | A decoy has no way out |
| `inside.tunnel` | The only route from the gateway to a decoy's web service | Web decoys need no public port |

## See it run on Virtax

On a Linux server with KVM and kernel 6.17 or later
([one-server install](https://docs.virtax.dev/setup/install/one-server)), with
`backend/requirements.txt` installed:

```bash
VIRTAX_API=<node address> VIRTAX_API_KEY=<key> python scripts/virtax_proof.py
```

It provisions a decoy, diverts two attackers to their own forks, serves a request from inside one,
captures it as evidence and tears everything down. It needs no Postgres or Redis.

## Measured on a real cluster

30 December 2026, one Virtax worker with 8 CPUs and 24 GB, decoys of 512 MiB.
Single runs, not averages.

| What | Result |
|---|---|
| Decoy from image until its web service answers | 4.6 s |
| Capture of the clean decoy to a point | 0.78 s |
| Fork from that point until its web service answers | 0.27 s and 0.28 s |
| Evidence capture of a fork | 0.26 s |
| Request served from inside a fork | 0.06 s |

`scripts/virtax_proof.py` passed every step. In `backend/tests/test_virtax_live.py`, 7 of 8 tests passed:

- A fork's connections to the cluster host and to public addresses all timed out.
- A machine restored from an evidence point still had the file written before the capture.
- Ten forks ran at once.

The eighth test expects a cluster with no other PHANTOM machines, and this one was also running two decoys.

<div align="center">

```
  ██████╗ ██╗  ██╗ █████╗ ███╗   ██╗████████╗ ██████╗ ███╗   ███╗
  ██╔══██╗██║  ██║██╔══██╗████╗  ██║╚══██╔══╝██╔═══██╗████╗ ████║
  ██████╔╝███████║███████║██╔██╗ ██║   ██║   ██║   ██║██╔████╔██║
  ██╔═══╝ ██╔══██║██╔══██║██║╚██╗██║   ██║   ██║   ██║██║╚██╔╝██║
  ██║     ██║  ██║██║  ██║██║ ╚████║   ██║   ╚██████╔╝██║ ╚═╝ ██║
  ╚═╝     ╚═╝  ╚═╝╚═╝  ╚═╝╚═╝  ╚═══╝   ╚═╝    ╚═════╝ ╚═╝     ╚═╝
```

### `[ ADAPTIVE CYBER DECEPTION & THREAT INTELLIGENCE PLATFORM ]`

---

**`◈ DETECT ──▶ DECEIVE ──▶ OBSERVE ──▶ ATTRIBUTE ──▶ RESPOND ◈`**

---

![Python](https://img.shields.io/badge/Python-3.12-0a0c10?style=flat-square&logo=python&logoColor=58a6ff&labelColor=161b22&color=58a6ff)
![FastAPI](https://img.shields.io/badge/FastAPI-0.111-0a0c10?style=flat-square&logo=fastapi&logoColor=3fb950&labelColor=161b22&color=3fb950)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-15-0a0c10?style=flat-square&logo=postgresql&logoColor=58a6ff&labelColor=161b22&color=58a6ff)
![Redis](https://img.shields.io/badge/Redis-7-0a0c10?style=flat-square&logo=redis&logoColor=f85149&labelColor=161b22&color=f85149)
![Virtax](https://img.shields.io/badge/Infra-Virtax_microVM-0a0c10?style=flat-square&logoColor=d29922&labelColor=161b22&color=d29922)
![License](https://img.shields.io/badge/License-MIT-0a0c10?style=flat-square&labelColor=161b22&color=3fb950)

</div>

---

> **`// DIRECTIVE`**
> *Don't just detect the intrusion.*
> *Understand the adversary — without sacrificing the environment being protected.*

---

## `◉ TABLE OF CONTENTS`

```
 01 ── What PHANTOM Does
 02 ── Philosophy
 03 ── How It Works
 04 ── System Architecture
 05 ── Module Reference
 06 ── Technology Stack
 07 ── Project Structure
 08 ── Prerequisites
 09 ── Installation
 10 ── Environment Configuration
 11 ── Database Setup
 12 ── Redis Setup
 13 ── Backend Startup
 14 ── Frontend Startup
 15 ── Running Tests
 16 ── Python SDK
 17 ── API Documentation
 18 ── nginx Gateway Integration
 19 ── Virtax Integration
 20 ── Mock vs Real Infrastructure
 21 ── Security Considerations
 22 ── Current Limitations
 23 ── Licence
 24 ── Authorised Use
```

---

## `◈ 01 — WHAT PHANTOM DOES`

PHANTOM is an **API-first adaptive cyber deception and threat intelligence platform** built on
Virtax microVM infrastructure. It helps developers and security teams detect suspicious
activity, divert attackers into isolated decoy environments, observe adversarial behaviour,
and generate actionable intelligence — without exposing the production environment.

| `MODULE` | `CAPABILITY` |
|---|---|
| **◈ SENTINEL** | Real-time event ingestion, detection rule evaluation, risk scoring, incident creation |
| **◎ GHOST** | Decoy environment provisioning, per-attacker fork pool, synthetic data generation, session collection, traffic routing |
| **◇ GATEWAY** | Traffic routing decision engine — nginx `auth_request` and app-middleware patterns; Redis divert cache for closed-circuit guarantee |
| **⬡ PARALLEL** | Static and sandboxed file analysis with MITRE ATT&CK mapping and forensic evidence preservation |
| **◆ DETECTIVE** | Adversary investigation workspace, callback infrastructure, beacon tracking, attribution |
| **◉ TRACE** | IP, domain, and ASN enrichment from external threat intelligence providers |
| **⬛ VAULT** | Evidence preservation with SHA-256 integrity verification and chain-of-custody records |
| **◇ INTELLIGENCE** | AI-orchestrated threat report generation (OpenAI · Claude · OpenRouter · rule-based) |
| **⬢ NERVE** | microVM infrastructure provider abstraction — Virtax and mock; fork and point management |
| **◩ RESPONSE** | Defensive recommendation generation, human approval workflow, action execution tracking |

---

## `◈ 02 — PHILOSOPHY`

PHANTOM operates **before compromise, not after.**

Suspicious traffic is routed to an isolated decoy *before* it reaches production. The decoy
contains only synthetic data. The investigator observes the adversary without touching the
real environment.

Attribution is treated with discipline:

```
  OBSERVED FACT  ──▶  INFERENCE  ──▶  HYPOTHESIS  ──▶  UNKNOWN
       │                  │                │               │
   Evidence           Supported        Requires        Declared
   grounded           reasoning      corroboration    explicitly
```

Human identity is **never** asserted from a network observation alone. An IP address is
not a person.

---

## `◈ 03 — HOW IT WORKS`

```
  ┌─────────────────────────────────────────────────────────────┐
  │                      INCOMING TRAFFIC                       │
  └──────────────────────────┬──────────────────────────────────┘
                             │
                    ┌────────▼────────┐
                    │ ROUTING DECISION │
                    │  Risk ≥ threshold│
                    └────┬────────┬───┘
                         │        │
                       NO │        │ YES
                         │        │
              ┌──────────▼──┐  ┌──▼──────────────────────┐
              │ PRODUCTION  │  │  GHOST + NERVE           │
              │ APPLICATION │  │  Decoy Environment       │
              └─────────────┘  └──────────┬───────────────┘
                                          │
                               ┌──────────▼───────────┐
                               │  SENTINEL Incident   │
                               └──────────┬───────────┘
                                          │
                               ┌──────────▼───────────┐
                               │ DETECTIVE Investigation│
                               └────┬─────────────┬────┘
                                    │             │
                             ┌──────▼──┐    ┌────▼──────┐
                             │  TRACE  │    │   VAULT   │
                             │Enrichment│   │ Evidence  │
                             └──────┬──┘    └────┬──────┘
                                    └──────┬──────┘
                                           │
                                  ┌────────▼────────┐
                                  │  INTELLIGENCE   │
                                  │    AI Report    │
                                  └────────┬────────┘
                                           │
                                  ┌────────▼────────┐
                                  │    RESPONSE     │
                                  │ Recommendations │
                                  └─────────────────┘
```

---

## `◈ 04 — SYSTEM ARCHITECTURE`

PHANTOM is a **modular monolith**. All modules run in a single Python process with clean
internal boundaries. Each module owns its routes, models, schemas, and service layer, and
can be extracted into an independent service without a full rewrite.

```
  phantom/
  ├── backend/
  │   └── app/
  │       ├── main.py              ◂ FastAPI entry point, router registration
  │       ├── api/                 ◂ HTTP route definitions (one file per module)
  │       ├── core/                ◂ Config, security, auth, audit, Redis, WebSocket
  │       ├── models/              ◂ SQLAlchemy ORM models (one file per module)
  │       ├── schemas/             ◂ Pydantic request/response schemas
  │       ├── services/            ◂ Business logic (one file per module)
  │       ├── modules/nerve/       ◂ Infrastructure provider abstraction
  │       ├── decoys/              ◂ Fake web application served inside decoy environments
  │       └── workers/             ◂ ARQ background job definitions
  │
  ├── frontend/
  │   └── src/
  │       ├── main.js              ◂ Client-side router and auth guard
  │       ├── pages/               ◂ One JS module per module page (13 pages)
  │       ├── components/          ◂ Shared UI components (modal)
  │       ├── services/            ◂ API client, auth helpers, WebSocket manager
  │       ├── styles/              ◂ CSS modules (base, components, dashboard, layout)
  │       └── utils/               ◂ Formatters, validators, notifications
  │
  ├── phantom_sdk/                 ◂ Official Python SDK
  │   └── phantom_sdk/
  │       ├── client.py            ◂ PhantomClient entry point
  │       ├── auth.py              ◂ Token management
  │       └── resources/           ◂ One resource class per API surface (11 resources)
  │
  ├── gateway/                     ◂ nginx gateway integration
  │   ├── default.conf.template    ◂ HTTP auth_request + decoy proxy
  │   └── ssh.conf.stream-template ◂ TCP stream config for SSH decoy routing
  │
  └── docs/                        ◂ Architecture, API, security, deployment docs
```

Full directory reference with file-level descriptions: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md)

---

## `◈ 05 — MODULE REFERENCE`

| `MODULE` | `PURPOSE` |
|---|---|
| `PHANTOM CORE` | Org management, users, apps, API keys, RBAC (owner/admin/member/viewer), audit logging |
| `SENTINEL` | Event ingestion, detection rules (threshold/pattern/anomaly/composite), risk scoring 0–1, incidents |
| `GHOST` | Decoy profiles, environment lifecycle, synthetic data, session and activity recording, routing policies |
| `GATEWAY` | `/probe` (app-initiated), `/check` (nginx auth_request), `/decoy` (transparent proxy to decoy VM) |
| `PARALLEL` | File submission, SHA-256/MD5 hashing, static analysis, entropy, PE info, MITRE technique mapping |
| `CYBER DETECTIVE` | Investigations, findings, relationships, callbacks, pixel/JS/doc/custom beacons |
| `TRACE` | IP / domain / ASN enrichment — geolocation, ASN, VPN/proxy/Tor detection, WHOIS, DNS |
| `VAULT` | Evidence storage, SHA-256 integrity verification, tamper detection, chain-of-custody access log |
| `INTELLIGENCE` | AI-orchestrated reports: incident summary, behaviour analysis, technique mapping, recommendations |
| `NERVE` | Virtax microVM provisioning or mock provider; infrastructure resource and operation tracking |
| `RESPONSE` | Defensive recommendations, human approval gate, action execution, rollback plans |

---

## `◈ 06 — TECHNOLOGY STACK`

| `LAYER` | `TECHNOLOGY` |
|---|---|
| Backend | Python 3.12 · FastAPI · Pydantic v2 |
| ORM / migrations | SQLAlchemy 2 (async) · Alembic |
| Database | PostgreSQL 15+ |
| Cache / queues | Redis 7+ · ARQ |
| HTTP client | HTTPX |
| Auth | python-jose (JWT HS256) · passlib/bcrypt |
| AI providers | OpenAI · Anthropic Claude · OpenRouter · rule-based fallback |
| Infrastructure | Virtax (microVM / KVM) |
| Testing | Pytest · pytest-asyncio |
| Frontend | Vanilla JavaScript (ES modules) · Vite 5 |

---

## `◈ 07 — PROJECT STRUCTURE`

```
phantom/
├── backend/
│   ├── app/
│   │   ├── main.py                   Application entry point
│   │   ├── api/                      Route handlers
│   │   │   ├── beacon_routes.py
│   │   │   ├── core_routes.py
│   │   │   ├── detective_routes.py
│   │   │   ├── gateway_routes.py
│   │   │   ├── ghost_routes.py
│   │   │   ├── intelligence_routes.py
│   │   │   ├── nerve_routes.py
│   │   │   ├── overview_routes.py
│   │   │   ├── parallel_routes.py
│   │   │   ├── sentinel_routes.py
│   │   │   ├── trace_routes.py
│   │   │   ├── vault_routes.py
│   │   │   └── ws_routes.py
│   │   ├── core/                     Cross-cutting infrastructure
│   │   │   ├── audit.py
│   │   │   ├── config.py
│   │   │   ├── dependencies.py
│   │   │   ├── events.py
│   │   │   ├── exceptions.py
│   │   │   ├── logging.py
│   │   │   ├── redis.py
│   │   │   ├── security.py
│   │   │   └── websocket_manager.py
│   │   ├── database/
│   │   │   └── base.py
│   │   ├── decoys/
│   │   │   └── web.py                Fake web app for decoy environments
│   │   ├── models/                   SQLAlchemy ORM models
│   │   │   ├── core.py               Organisation, User, Application, APIKey, AuditLog
│   │   │   ├── detective.py          Investigation, Finding, Callback, Beacon
│   │   │   ├── ghost.py              DecoyProfile, DecoyEnvironment, DecoySession
│   │   │   ├── intelligence.py       AIReport
│   │   │   ├── mixins.py
│   │   │   ├── nerve.py              InfrastructureResource, InfrastructureOperation
│   │   │   ├── parallel.py           SubmittedFile, AnalysisJob, AnalysisReport
│   │   │   ├── response.py           ResponseRecommendation, ResponseAction, ApprovalRecord
│   │   │   ├── sentinel.py           SecurityEvent, DetectionRule, Incident
│   │   │   ├── trace.py              ThreatIndicator, IndicatorEnrichment
│   │   │   └── vault.py              Evidence, EvidenceAccessRecord
│   │   ├── modules/
│   │   │   └── nerve/
│   │   │       ├── provider.py       BaseProvider + factory
│   │   │       └── service.py
│   │   ├── schemas/                  Pydantic schemas (mirrors models/)
│   │   ├── services/                 Business logic
│   │   │   ├── auth.py
│   │   │   ├── beacon.py
│   │   │   ├── detective.py
│   │   │   ├── ghost.py
│   │   │   ├── intelligence.py
│   │   │   ├── organisations.py
│   │   │   ├── parallel.py
│   │   │   ├── response_module.py
│   │   │   ├── sentinel.py
│   │   │   ├── trace.py
│   │   │   └── vault.py
│   │   └── workers/
│   │       └── ghost_worker.py       ARQ: decoy environment provisioning
│   ├── alembic/
│   │   └── versions/
│   │       ├── 0001_initial.py
│   │       ├── 0002_rename_metadata_columns.py
│   │       └── 0003_add_beacon_tables.py
│   ├── tests/
│   │   ├── conftest.py
│   │   ├── test_core.py
│   │   ├── test_detective.py
│   │   ├── test_gateway.py
│   │   ├── test_ghost.py
│   │   ├── test_integration.py
│   │   ├── test_nerve.py
│   │   ├── test_parallel.py
│   │   ├── test_security.py
│   │   ├── test_sentinel.py
│   │   ├── test_vault.py
│   │   └── test_virtax_live.py
│   ├── requirements.txt
│   └── start.py
│
├── frontend/
│   ├── index.html
│   ├── vite.config.js
│   └── src/
│       ├── main.js                   Client-side router
│       ├── pages/
│       │   ├── overview.js
│       │   ├── sentinel.js
│       │   ├── ghost.js
│       │   ├── parallel.js
│       │   ├── detective.js
│       │   ├── trace.js
│       │   ├── vault.js
│       │   ├── intelligence.js
│       │   ├── response_page.js
│       │   ├── nerve.js
│       │   ├── api_keys.js
│       │   ├── applications.js
│       │   └── settings.js
│       ├── components/
│       │   └── modal.js
│       ├── services/
│       │   ├── api.js                Full backend API client
│       │   ├── auth.js               Token storage and session guard
│       │   └── websocket.js          WebSocket connection and event dispatch
│       ├── styles/
│       │   ├── base.css
│       │   ├── components.css
│       │   ├── dashboard.css
│       │   └── layout.css
│       └── utils/
│           ├── formatters.js
│           ├── notifications.js
│           └── validators.js
│
├── phantom_sdk/
│   ├── phantom_sdk/
│   │   ├── client.py
│   │   ├── auth.py
│   │   ├── exceptions.py
│   │   └── resources/
│   │       ├── base.py
│   │       ├── events.py
│   │       ├── incidents.py
│   │       ├── ghost.py
│   │       ├── parallel.py
│   │       ├── detective.py
│   │       ├── trace.py
│   │       ├── vault.py
│   │       ├── intelligence.py
│   │       └── response.py
│   └── tests/
│       └── test_sdk.py
│
├── gateway/
│   ├── default.conf.template         nginx HTTP gateway
│   └── ssh.conf.stream-template      nginx TCP stream for SSH decoys
│
├── docs/
│   ├── ARCHITECTURE.md
│   ├── API.md
│   ├── CYBER_DETECTIVE.md
│   ├── DATABASE.md
│   ├── DECOY_FORK.md                 ← Decoy fork deep-dive
│   ├── DEPLOYMENT.md
│   ├── DEVELOPER_INTEGRATION_GUIDE.md
│   ├── DEVELOPMENT.md
│   ├── LIMITATIONS.md
│   ├── SECURITY.md
│   └── VIRTAX_INTEGRATION.md
│
├── scripts/
│   └── seed.py
│
├── .env.example
├── docker-compose.yml                Dev: PostgreSQL + Redis
├── docker-compose.server.yml         Production: full stack with nginx gateway
├── AUTHORIZED_USE.md
├── LICENSE
└── NOTICE
```

---

## `◈ 08 — PREREQUISITES`

```
  ◉  Python  3.12+
  ◉  Node.js 18+
  ◉  PostgreSQL 15+
  ◉  Redis   7+
  ◎  Docker  (optional — simplest way to run Postgres and Redis locally)
  ◎  Virtax 0.1.26+ 
```

---

## `◈ 09 — INSTALLATION`

```bash
# ── Backend ───────────────────────────────────────────────────
cd backend
python -m venv .venv
.venv\Scripts\activate        # Windows
# source .venv/bin/activate   # macOS / Linux
pip install -r requirements.txt

# ── Frontend ──────────────────────────────────────────────────
cd ../frontend
npm install

# ── SDK (optional) ────────────────────────────────────────────
cd ../phantom_sdk
pip install -e .
```

---

## `◈ 10 — ENVIRONMENT CONFIGURATION`

```bash
cp .env.example .env
# Edit .env — set SECRET_KEY at minimum
```

**Running on Virtax (the primary path):**

```env
DATABASE_URL=postgresql+asyncpg://phantom:phantom@localhost:5432/phantom
REDIS_URL=redis://localhost:6379/0
SECRET_KEY=<64+ char random string>
PHANTOM_INFRA_PROVIDER=virtax
VIRTAX_API=<a control node's address, no scheme or port>
VIRTAX_API_KEY=<from .virtax-state/api-key>
PHANTOM_DECOY_FORK=true
```

**Development fallback, without a cluster:** set `PHANTOM_INFRA_PROVIDER=mock` (the default).
No real VMs are made, and records are labelled simulated.

**AI provider (optional — rule-based fallback works without any key):**

```env
# ── OpenAI ────────────────────────────────────────────────────
AI_PROVIDER=openai
AI_API_KEY=sk-...
AI_MODEL=gpt-4o

# ── Claude (Anthropic) ────────────────────────────────────────
AI_PROVIDER=claude
AI_API_KEY=sk-ant-...
AI_MODEL=claude-3-5-sonnet-20241022

# ── OpenRouter (unified gateway to many models) ───────────────
AI_PROVIDER=openrouter
AI_API_KEY=sk-or-...
AI_MODEL=openai/gpt-4o
AI_BASE_URL=https://openrouter.ai/api/v1
```

**Decoy fork mode (optional — requires Virtax on Linux/KVM):**

```env
# Enable per-attacker private VM copies for web_app and api_server decoys.
PHANTOM_DECOY_FORK=true

# Warm forks pre-provisioned per environment (default: 2).
DECOY_FORK_POOL_SIZE=2

# Hard cap on live fork machines per environment (default: 10).
DECOY_FORK_MAX=10

# Session idle window in minutes (default: 30).
# Also controls the Redis divert-cache TTL and nginx stale-serve window.
DECOY_SESSION_IDLE_MINUTES=30

# Max activity records kept per session — older ones are counted but not stored (default: 1000).
DECOY_MAX_ACTIVITY=1000
```

See [`.env.example`](.env.example) for all variables.

---

## `◈ 11 — DATABASE SETUP`

**Docker (recommended for local development):**

```bash
docker-compose up -d postgres redis
```

**Without Docker — PostgreSQL must be running separately.**

```bash
# Run migrations
cd backend
alembic upgrade head

# Seed demonstration data (optional)
python ../scripts/seed.py
```

> The seed script creates `admin@phantom.demo` / `PhantomDemo2026!` and prints a demo API key.
> All seed records are tagged `[DEMO DATA]`.

---

## `◈ 12 — REDIS SETUP`

```bash
docker-compose up -d redis
# or: redis-server
```

---

## `◈ 13 — BACKEND STARTUP`

```bash
# ── Standard (from backend/ directory) ────────────────────────
cd backend
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload

# ── Startup helper (works from project root or backend/) ──────
python backend/start.py
```

> ⚠ **Do not run** `python main.py` from inside `backend/app/`.
> Python requires `backend/` to be the working directory so the `app` package resolves correctly.

Backend: `http://localhost:8000`
API docs: `http://localhost:8000/docs`

---

## `◈ 14 — FRONTEND STARTUP`

```bash
cd frontend
npm run dev
```

Frontend: `http://localhost:5173`
All `/api/*` requests proxy automatically to the backend.

```bash
# Production build
npm run build
# Output: frontend/dist/
```

---

## `◈ 15 — RUNNING TESTS`

```bash
# ── Backend (SQLite in-memory — no Postgres required) ─────────
cd backend
pip install aiosqlite
pytest tests/ -v

# ── SDK ───────────────────────────────────────────────────────
cd phantom_sdk
pip install respx
pytest tests/ -v

# ── Integration (requires running Postgres) ───────────────────
cd backend
pytest tests/test_integration.py -v -s

# ── Live Virtax (requires a configured Virtax cluster) ────────
cd backend
pytest tests/test_virtax_live.py -v -s
```

---

## `◈ 16 — PYTHON SDK`

```python
from phantom_sdk import PhantomClient

client = PhantomClient(
    api_key="phx_your_key_here",
    base_url="http://localhost:8000",
    org_id="your-org-id",
)

# Submit a security event
event = client.events.create({
    "event_type": "authentication_failure",
    "source_ip": "203.0.113.42",
    "severity": "high",
    "request_metadata": {"endpoint": "/admin", "attempts": 7},
})
print(event["risk_score"])

# Routing probe
probe = client.gateway.probe({
    "application_id": "<app_id>",
    "risk_score": event["risk_score"],
    "source_ip": "203.0.113.42",
    "path": "/admin",
})
if probe["decision"] == "routed_to_decoy":
    redirect_to_decoy()

# Generate a threat intelligence report
report = client.intelligence.generate_report(
    "incident_summary",
    incident_id=event.get("incident_id"),
)
print(report["executive_summary"])
```

Full SDK documentation: [`phantom_sdk/README.md`](phantom_sdk/README.md)

---

## `◈ 17 — API DOCUMENTATION`

```
  Interactive (Swagger UI) ──▶  http://localhost:8000/docs
  Alternative  (ReDoc)     ──▶  http://localhost:8000/redoc
  Full reference           ──▶  docs/API.md
```

---

## `◈ 18 — NGINX GATEWAY INTEGRATION`

`gateway/default.conf.template` puts nginx transparently in front of any application.
No changes are required to the protected application.

```
nginx receives every request
  │
  ├─ auth_request → GET /api/v1/gateway/check
  │    204  ──▶  proxy to PRODUCTION_URL
  │    403  ──▶  proxy to PHANTOM /api/v1/gateway/decoy
  │    401/500  ──▶  fail-open to PRODUCTION_URL
  │
  └─ /api/v1/gateway/decoy
       Forwards the request to the live decoy VM
       Returns the decoy's response verbatim
       Strips passwords/secrets from activity logs
```

**Four environment variables to set:**

```bash
PRODUCTION_URL=http://10.0.0.5:8080
PHANTOM_URL=http://backend:8000
PHANTOM_API_KEY=phx_...
PHANTOM_APPLICATION_ID=<application_id>
```

An SSH variant (`gateway/ssh.conf.stream-template`) uses nginx `stream {}` to route TCP
connections to SSH decoy environments.

For application-level routing without nginx, use `POST /api/v1/gateway/probe` directly.
See [`docs/DEVELOPER_INTEGRATION_GUIDE.md`](docs/DEVELOPER_INTEGRATION_GUIDE.md).

---

## `◈ 19 — VIRTAX INTEGRATION`

PHANTOM is built to run on **Virtax**: the primary deployment path is `PHANTOM_INFRA_PROVIDER=virtax`.
It talks to the cluster through the Python SDK, and only `backend/app/modules/nerve/provider.py` does.

```
  Website      ──▶  https://virtax.dev
  Repository   ──▶  https://github.com/boxd-sh/virtax
  Rust SDK     ──▶  https://docs.rs/virtax/latest/virtax/
  Control API  ──▶  https://docs.rs/virtax-control-api/latest/virtax_control_api/
```

Full integration documentation: [`docs/VIRTAX_INTEGRATION.md`](docs/VIRTAX_INTEGRATION.md)

> Real machine provisioning requires a **Linux/KVM** host with a configured Virtax cluster.
> Windows development uses the mock provider by default.

---

## `◈ 20 — MOCK vs REAL INFRASTRUCTURE`

| `BEHAVIOUR` | `MOCK PROVIDER` | `REAL VIRTAX PROVIDER` |
|---|---|---|
| Machine provisioning | In-process, no real VMs | Virtax Python SDK (gRPC) |
| Record labelling | `is_simulated: true` on all records | `is_simulated: false` |
| Available on Windows | ✓ Yes | ✗ Requires Linux/KVM |
| Configuration | `PHANTOM_INFRA_PROVIDER=mock` | `PHANTOM_INFRA_PROVIDER=virtax` |
| Required env vars | None | `VIRTAX_API`, `VIRTAX_API_KEY` |

The startup log and system-status endpoint always display which provider is active. A mock
operation is never described as a real infrastructure event.

---

## `◈ 21 — SECURITY CONSIDERATIONS`

```
  ◉  API keys        → SHA-256 hashed. Plaintext returned only at creation.
  ◉  Passwords       → bcrypt. Never stored in plaintext.
  ◉  Tenant isolation → Every query filters by organisation_id.
  ◉  File uploads    → Validated by extension and size. Never executed on host OS.
  ◉  AI agents       → Evidence-scoped only. Cannot execute commands or provision infra.
  ◉  Callbacks       → Require explicit consent. Filtered to allowed fields only.
  ◉  Beacons         → Passive collection only. consent_confirmed required.
  ◉  Gateway secrets → Passwords/tokens in proxied POST bodies are stripped before logging.
  ◉  Attribution     → IP address ≠ person identity. Corroboration required.
  ◉  Geolocation     → Approximate. Does not identify an individual.
```

Full security model: [`docs/SECURITY.md`](docs/SECURITY.md)

---

## `◈ 22 — CURRENT LIMITATIONS`

```
  01  Virtax real provider     — Requires Linux/KVM cluster. Windows environment uses mock provider.
  02  Dynamic file analysis    — Requires live Virtax sandbox. Static analysis
                                 works fully on all platforms.
  03  AI report generation     — Falls back to rule-based when no API key set.
                                 Output is clearly labelled.
  04  WebSocket updates        — Implemented at /ws/updates. Bearer token or
                                 API key required. Frontend subscribes on login.
  05  ARQ background worker    — Must be started separately for production.
                                 Jobs run inline in development.
  06  SSH decoy routing        — Requires Virtax cluster to expose a public TCP
                                 port for the Cowrie SSH environment.
  07  Fork pool refill         — Runs after the gateway has answered. A burst of new
                                 attackers can empty the pool; they share the decoy
                                 until it refills.
  08  Fork isolation (NAT)     — Clients behind the same NAT address are diverted
                                 together. IP change looks new until re-scored.
  09  Evidence point retention — Evidence points remain in Virtax until the Vault
                                 record is manually deleted. No auto-cleanup yet.
```

Full limitations record: [`docs/LIMITATIONS.md`](docs/LIMITATIONS.md)

---

## `◈ 23 — LICENCE`

MIT — see [`LICENSE`](LICENSE)

Third-party component licences: [`NOTICE`](NOTICE)
Virtax licence terms: [`docs/VIRTAX_INTEGRATION.md`](docs/VIRTAX_INTEGRATION.md)

---

## `◈ 24 — AUTHORISED USE`

See [`AUTHORIZED_USE.md`](AUTHORIZED_USE.md).

PHANTOM is designed for **legitimate defensive security work**, authorised assessments, and
controlled research environments. The user is solely responsible for ensuring all activity is
authorised before PHANTOM interacts with any system, network, or device.

> Using PHANTOM against systems you do not own or have explicit written authorisation to
> assess is prohibited.

---

Created for the Virtax Holiday Hackathon. Visit https://virtax.dev/hackathon to learn more.

<div align="center">

```
  ─────────────────────────────────────────────────────────────
  PHANTOM  ◈  Adaptive Cyber Deception & Threat Intelligence
  Copyright (c) 2026 Fredrick Okwudili  ◈  MIT Licence
  ─────────────────────────────────────────────────────────────
```

</div>
