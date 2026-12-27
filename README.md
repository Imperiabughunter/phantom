# PHANTOM

**API-first adaptive cyber deception and threat intelligence platform**

PHANTOM helps developers, security teams, and organisations detect suspicious
activity, divert suspicious sessions into isolated decoy environments, observe
adversarial behaviour, investigate infrastructure, preserve evidence, and
generate actionable threat intelligence.

> **Don't just detect the intrusion. Understand the adversary without
> sacrificing the environment being protected.**

---

## Table of Contents

1. [What PHANTOM Does](#what-phantom-does)
2. [Philosophy](#philosophy)
3. [How It Works](#how-it-works)
4. [System Architecture](#system-architecture)
5. [Module Reference](#module-reference)
6. [Technology Stack](#technology-stack)
7. [Prerequisites](#prerequisites)
8. [Installation](#installation)
9. [Environment Configuration](#environment-configuration)
10. [Database Setup](#database-setup)
11. [Redis Setup](#redis-setup)
12. [Backend Startup](#backend-startup)
13. [Frontend Startup](#frontend-startup)
14. [Running Tests](#running-tests)
15. [Python SDK](#python-sdk)
16. [API Documentation](#api-documentation)
17. [Virtax Integration](#virtax-integration)
18. [Mock vs Real Infrastructure](#mock-vs-real-infrastructure)
19. [Security Considerations](#security-considerations)
20. [Current Limitations](#current-limitations)
21. [Licence](#licence)
22. [Authorised Use](#authorised-use)

---

## What PHANTOM Does

PHANTOM provides:

- **SENTINEL** — real-time event ingestion, detection rule evaluation, risk scoring, and incident creation.
- **GHOST** — decoy environment provisioning, synthetic data generation, session collection, and traffic routing.
- **PARALLEL** — static and sandboxed file analysis with forensic evidence preservation.
- **CYBER DETECTIVE** — adversary investigation workspace, network correlation, callback infrastructure, and attribution analysis.
- **TRACE** — IP, domain, and ASN enrichment from external intelligence providers.
- **VAULT** — evidence preservation with SHA-256 integrity verification and chain of custody records.
- **INTELLIGENCE** — AI-orchestrated threat report generation with evidence grounding and attribution discipline.
- **NERVE** — microVM infrastructure provider abstraction (Virtax / mock).
- **RESPONSE** — defensive recommendation generation, human approval workflow, and action execution tracking.

---

## Philosophy

PHANTOM operates before compromise, not after. Suspicious traffic is routed to an
isolated decoy *before* it reaches production. The decoy contains only synthetic
data. The investigator observes the adversary without exposing the real environment.

Attribution is treated with discipline. PHANTOM distinguishes observed facts from
inferences, inferences from hypotheses, and hypotheses from unknowns. Human identity
is never asserted from a network observation alone.

---

## How It Works

```
Incoming traffic
      │
      ▼
[Routing Decision]
  Risk ≥ threshold?
      │              │
      No             Yes
      │              │
      ▼              ▼
  Production      Decoy Environment (GHOST + NERVE)
  Application         │
                      ▼
              Session Recorded
                      │
                      ▼
              SENTINEL Incident
                      │
                      ▼
              CYBER DETECTIVE Investigation
                      │
                 ┌────┴────┐
                 │         │
              TRACE      VAULT
           Enrichment   Evidence
                 │         │
                 └────┬────┘
                      │
                 INTELLIGENCE
                   Report
                      │
                   RESPONSE
                 Recommendations
```

---

## System Architecture

PHANTOM is a **modular monolith**. All modules run in one Python process with
clear internal boundaries. The architecture is designed to allow any module to
become an independent service without a full rewrite.

```
backend/
  app/
    main.py              FastAPI application
    core/                Config, security, auth, audit, Redis
    api/                 HTTP route definitions
    models/              SQLAlchemy ORM models
    schemas/             Pydantic request/response schemas
    services/            Business logic per module
    modules/nerve/       Infrastructure provider abstraction
    workers/             ARQ background job definitions

frontend/
  src/
    main.js              Client-side router
    services/api.js      Backend API client
    pages/               One file per module page
    components/          Shared UI components
    utils/               Formatters, validators, notifications

phantom_sdk/             Official Python SDK
docs/                    Architecture and integration documentation
```

For the full architecture decision record see [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

---

## Module Reference

| Module | Purpose |
|---|---|
| PHANTOM CORE | Org, user, app, API key, RBAC, audit |
| SENTINEL | Event ingestion, detection, incidents |
| GHOST | Decoy profiles, environment lifecycle, routing |
| PARALLEL | File analysis, static analysis, job lifecycle |
| CYBER DETECTIVE | Investigations, callbacks, attribution |
| TRACE | IP/domain/ASN enrichment |
| VAULT | Evidence preservation, integrity verification |
| INTELLIGENCE | AI-orchestrated report generation |
| NERVE | Virtax / mock infrastructure provider |
| RESPONSE | Defensive recommendations, approval workflow |

---

## Technology Stack

| Layer | Technology |
|---|---|
| Backend | Python 3.12, FastAPI, Pydantic v2 |
| ORM | SQLAlchemy 2 (async) |
| Migrations | Alembic |
| Database | PostgreSQL 15+ |
| Event processing | Redis 7+, ARQ |
| HTTP client | HTTPX |
| Testing | Pytest, pytest-asyncio |
| Frontend | Vanilla JavaScript (ES modules) |
| Frontend build | Vite 5 |
| Infrastructure | Virtax (microVM) |

Vite documentation: https://vite.dev/guide  
Vite repository: https://github.com/vitejs/vite

---

## Prerequisites

- Python 3.12+
- Node.js 18+
- PostgreSQL 15+
- Redis 7+
- Docker (optional, for running dependencies)

---

## Installation

```bash
# Clone or extract the project
cd phantom

# Backend
cd backend
python -m venv .venv
.venv\Scripts\activate        # Windows
pip install -r requirements.txt

# Frontend
cd ../frontend
npm install

# SDK
cd ../phantom_sdk
pip install -e .
```

---

## Environment Configuration

```bash
cp .env.example .env
# Edit .env with your values
```

Required variables at minimum:

```
DATABASE_URL=postgresql+asyncpg://phantom:phantom@localhost:5432/phantom
REDIS_URL=redis://localhost:6379/0
SECRET_KEY=<64+ char random string>
PHANTOM_INFRA_PROVIDER=mock
```

**AI provider (optional — rule-based fallback works without any key):**

```
# OpenAI
AI_PROVIDER=openai
AI_API_KEY=sk-...
AI_MODEL=gpt-4o

# Claude (Anthropic)
AI_PROVIDER=claude
AI_API_KEY=sk-ant-...
AI_MODEL=claude-3-5-sonnet-20241022

# OpenRouter (access to many models via one key)
AI_PROVIDER=openrouter
AI_API_KEY=sk-or-...
AI_MODEL=openai/gpt-4o        # or anthropic/claude-3-5-sonnet, etc.
AI_BASE_URL=https://openrouter.ai/api/v1
```

See `.env.example` for all options.

---

## Database Setup

**Using Docker (recommended for local development):**

```bash
docker-compose up -d postgres redis
```

**Without Docker — PostgreSQL must be running separately.**

Then run migrations:

```bash
cd backend
alembic upgrade head
```

Seed demonstration data (optional):

```bash
python ../scripts/seed.py
```

The seed script creates a demo user (`admin@phantom.demo` / `PhantomDemo2026!`) and
prints the demo API key. All seed data is labelled `[DEMO DATA]`.

---

## Redis Setup

```bash
docker-compose up -d redis
# or install Redis natively and run: redis-server
```

---

## Backend Startup

```bash
cd backend
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

The backend starts on `http://localhost:8000`.

---

## Frontend Startup

```bash
cd frontend
npm run dev
```

The frontend starts on `http://localhost:5173` and proxies API calls to the backend.

For a production build:

```bash
npm run build
# Output in frontend/dist/
```

---

## Running Tests

**Backend:**

```bash
cd backend
pip install aiosqlite
pytest tests/ -v
```

**SDK:**

```bash
cd phantom_sdk
pip install respx
pytest tests/ -v
```

**Integration test (requires running database):**

```bash
cd backend
pytest tests/test_integration.py -v -s
```

---

## Python SDK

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
    "request_metadata": {"endpoint": "/admin"},
})

# Generate a report
report = client.intelligence.generate_report(
    "incident_summary",
    incident_id=event.get("incident_id"),
)
print(report["executive_summary"])
```

See [phantom_sdk/README.md](phantom_sdk/README.md) for full SDK documentation.

---

## API Documentation

With the backend running, the interactive OpenAPI documentation is available at:

```
http://localhost:8000/docs
```

ReDoc alternative:

```
http://localhost:8000/redoc
```

---

## Virtax Integration

PHANTOM uses Virtax as its microVM infrastructure provider.

Official resources:
- Website: https://virtax.dev
- Repository: https://github.com/boxd-sh/virtax
- Rust SDK: https://docs.rs/virtax/latest/virtax/
- Control API: https://docs.rs/virtax-control-api/latest/virtax_control_api/

The integration is documented in [docs/VIRTAX_INTEGRATION.md](docs/VIRTAX_INTEGRATION.md).

**Key limitation:** The Virtax control API is a Rust/gRPC interface. Real
machine provisioning requires a Linux/KVM environment with a configured Virtax
cluster. Windows development uses the mock provider by default.

---

## Mock vs Real Infrastructure

| Behaviour | Mock Provider | Real Virtax Provider |
|---|---|---|
| Machine provisioning | Simulated in-memory | Calls Virtax control API |
| Response labelling | `is_simulated=true` on all records | Real operation result, `is_simulated=false` |
| Available on Windows | Yes | No (requires Linux/KVM) |
| Configuration | `PHANTOM_INFRA_PROVIDER=mock` | `PHANTOM_INFRA_PROVIDER=virtax` |

The application startup log and console UI clearly identify which provider is active.
A simulated operation is never described as a real infrastructure event.

---

## Security Considerations

- API keys are stored as SHA-256 hashes. Plaintext is returned only at creation time.
- Passwords use bcrypt with appropriate work factor.
- Every organisation's data is isolated at the query layer by `organisation_id`.
- File uploads are validated by extension and size before storage. Files are never executed on the host OS.
- AI agents receive only evidence from the current investigation. They cannot execute commands or provision infrastructure.
- Callback clients require explicit consent confirmation and may only be used against owned or authorised systems.
- Approximate geolocation does not identify a person.
- Human attribution requires independent corroborated evidence.

See [docs/SECURITY.md](docs/SECURITY.md) for the full security model.

---

## Current Limitations

1. **Virtax real provider**: Real machine provisioning requires a Linux/KVM environment with a Virtax cluster. The Virtax control API is gRPC; a confirmed Python-accessible HTTP bridge endpoint has not been verified. All infrastructure operations on Windows use the mock provider.

2. **Dynamic file analysis**: Executing uploaded files in disposable sandboxes requires a live Virtax environment. Static analysis (entropy, string extraction, file type identification) works fully on all platforms.

3. **AI report generation**: Falls back to rule-based analysis when no AI API key is configured. Output is clearly labelled as rule-based.

4. **WebSocket real-time updates**: The backend WebSocket route is not yet implemented. The frontend polls on navigation.

5. **ARQ background worker**: The worker process (`arq app.workers.WorkerSettings`) must be started separately for background jobs. Environment provisioning falls back to inline execution in development.

See [docs/LIMITATIONS.md](docs/LIMITATIONS.md) for the complete limitations record.

---

## Licence

MIT — see [LICENSE](LICENSE).

Third-party component licences are listed in [NOTICE](NOTICE). Virtax components
have separate licence terms; review [docs/VIRTAX_INTEGRATION.md](docs/VIRTAX_INTEGRATION.md)
before redistribution.

---

## Authorised Use

See [AUTHORIZED_USE.md](AUTHORIZED_USE.md).

PHANTOM is intended for legitimate defensive security work, authorised assessments,
and controlled research. The user is responsible for ensuring all activity is
authorised before PHANTOM interacts with any system, network, or device.
