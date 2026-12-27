<!--
  ██████╗ ██╗  ██╗ █████╗ ███╗   ██╗████████╗ ██████╗ ███╗   ███╗
  ██╔══██╗██║  ██║██╔══██╗████╗  ██║╚══██╔══╝██╔═══██╗████╗ ████║
  ██████╔╝███████║███████║██╔██╗ ██║   ██║   ██║   ██║██╔████╔██║
  ██╔═══╝ ██╔══██║██╔══██║██║╚██╗██║   ██║   ██║   ██║██║╚██╔╝██║
  ██║     ██║  ██║██║  ██║██║ ╚████║   ██║   ╚██████╔╝██║ ╚═╝ ██║
  ╚═╝     ╚═╝  ╚═╝╚═╝  ╚═╝╚═╝  ╚═══╝   ╚═╝    ╚═════╝ ╚═╝     ╚═╝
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
 07 ── Prerequisites
 08 ── Installation
 09 ── Environment Configuration
 10 ── Database Setup
 11 ── Redis Setup
 12 ── Backend Startup
 13 ── Frontend Startup
 14 ── Running Tests
 15 ── Python SDK
 16 ── API Documentation
 17 ── Virtax Integration
 18 ── Mock vs Real Infrastructure
 19 ── Security Considerations
 20 ── Current Limitations
 21 ── Licence
 22 ── Authorised Use
```

---

## `◈ 01 — WHAT PHANTOM DOES`

PHANTOM is an **API-first adaptive cyber deception and threat intelligence platform** built on Virtax microVM infrastructure. It helps developers and security teams detect suspicious activity, divert attackers into isolated decoy environments, observe adversarial behaviour, and generate actionable intelligence — without exposing the production environment.

| `MODULE` | `CAPABILITY` |
|---|---|
| **◈ SENTINEL** | Real-time event ingestion, detection rule evaluation, risk scoring, incident creation |
| **◎ GHOST** | Decoy environment provisioning, synthetic data generation, session collection, traffic routing |
| **⬡ PARALLEL** | Static and sandboxed file analysis with forensic evidence preservation |
| **◆ DETECTIVE** | Adversary investigation workspace, network correlation, callback infrastructure, attribution |
| **◉ TRACE** | IP, domain, and ASN enrichment from external intelligence providers |
| **⬛ VAULT** | Evidence preservation with SHA-256 integrity verification and chain of custody records |
| **◇ INTELLIGENCE** | AI-orchestrated threat report generation with evidence grounding and attribution discipline |
| **⬢ NERVE** | microVM infrastructure provider abstraction — Virtax and mock |
| **◩ RESPONSE** | Defensive recommendation generation, human approval workflow, action execution tracking |

---

## `◈ 02 — PHILOSOPHY`

PHANTOM operates **before compromise, not after.**

Suspicious traffic is routed to an isolated decoy *before* it reaches production. The decoy contains only synthetic data. The investigator observes the adversary without touching the real environment.

Attribution is treated with discipline:

```
  OBSERVED FACT  ──▶  INFERENCE  ──▶  HYPOTHESIS  ──▶  UNKNOWN
       │                  │                │               │
   Evidence           Supported        Requires        Declared
   grounded           reasoning      corroboration    explicitly
```

Human identity is **never** asserted from a network observation alone. An IP address is not a person.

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

PHANTOM is a **modular monolith**. All modules run in a single Python process with clean internal boundaries. Each module can be extracted into an independent service without a full rewrite.

```
  phantom/
  ├── backend/
  │   └── app/
  │       ├── main.py              ◂ FastAPI application entry point
  │       ├── core/                ◂ Config, security, auth, audit, Redis
  │       ├── api/                 ◂ HTTP route definitions (one file per module)
  │       ├── models/              ◂ SQLAlchemy ORM models
  │       ├── schemas/             ◂ Pydantic request/response schemas
  │       ├── services/            ◂ Business logic per module
  │       ├── modules/nerve/       ◂ Infrastructure provider abstraction
  │       └── workers/             ◂ ARQ background job definitions
  │
  ├── frontend/
  │   └── src/
  │       ├── main.js              ◂ Client-side router (no framework)
  │       ├── services/api.js      ◂ Backend API client
  │       ├── pages/               ◂ One JS file per module page
  │       ├── components/          ◂ Shared UI components
  │       └── utils/               ◂ Formatters, validators, notifications
  │
  ├── phantom_sdk/                 ◂ Official Python SDK
  └── docs/                        ◂ Architecture and integration documentation
```

Full architecture decisions: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md)

---

## `◈ 05 — MODULE REFERENCE`

| `MODULE` | `PURPOSE` |
|---|---|
| `PHANTOM CORE` | Org management, users, apps, API keys, RBAC, audit logging |
| `SENTINEL` | Event ingestion, detection rules, risk scoring, incidents |
| `GHOST` | Decoy profiles, environment lifecycle, session collection, routing |
| `PARALLEL` | File submission, hashing, static analysis, job lifecycle |
| `CYBER DETECTIVE` | Investigations, callbacks, network correlation, attribution |
| `TRACE` | IP / domain / ASN enrichment |
| `VAULT` | Evidence preservation, SHA-256 integrity verification |
| `INTELLIGENCE` | AI-orchestrated report generation (OpenAI / Claude / OpenRouter) |
| `NERVE` | Virtax / mock infrastructure provider |
| `RESPONSE` | Defensive recommendations, approval workflows, execution tracking |

---

## `◈ 06 — TECHNOLOGY STACK`

| `LAYER` | `TECHNOLOGY` |
|---|---|
| Backend | Python 3.12 · FastAPI · Pydantic v2 |
| ORM | SQLAlchemy 2 (async) |
| Migrations | Alembic |
| Database | PostgreSQL 15+ |
| Event processing | Redis 7+ · ARQ |
| HTTP client | HTTPX |
| AI providers | OpenAI · Anthropic Claude · OpenRouter |
| Infrastructure | Virtax (microVM) |
| Testing | Pytest · pytest-asyncio |
| Frontend | Vanilla JavaScript (ES modules) |
| Frontend build | Vite 5 |

```
  Vite docs  ──▶  https://vite.dev/guide
  Vite repo  ──▶  https://github.com/vitejs/vite
```

---

## `◈ 07 — PREREQUISITES`

```
  ◉  Python  3.12+
  ◉  Node.js 18+
  ◉  PostgreSQL 15+
  ◉  Redis   7+
  ◎  Docker  (optional — for running dependencies)
```

---

## `◈ 08 — INSTALLATION`

```bash
# ── Clone or extract the project ──────────────────────────────
cd phantom

# ── Backend ───────────────────────────────────────────────────
cd backend
python -m venv .venv
.venv\Scripts\activate        # Windows
# source .venv/bin/activate   # macOS / Linux
pip install -r requirements.txt

# ── Frontend ──────────────────────────────────────────────────
cd ../frontend
npm install

# ── SDK ───────────────────────────────────────────────────────
cd ../phantom_sdk
pip install -e .
```

---

## `◈ 09 — ENVIRONMENT CONFIGURATION`

```bash
cp .env.example .env
# Edit .env — set SECRET_KEY at minimum
```

**Minimum required:**

```env
DATABASE_URL=postgresql+asyncpg://phantom:phantom@localhost:5432/phantom
REDIS_URL=redis://localhost:6379/0
SECRET_KEY=<64+ char random string>
PHANTOM_INFRA_PROVIDER=mock
```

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

See [`.env.example`](.env.example) for all variables.

---

## `◈ 10 — DATABASE SETUP`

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

## `◈ 11 — REDIS SETUP`

```bash
docker-compose up -d redis
# or: redis-server
```

---

## `◈ 12 — BACKEND STARTUP`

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

## `◈ 13 — FRONTEND STARTUP`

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

## `◈ 14 — RUNNING TESTS`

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
```

---

## `◈ 15 — PYTHON SDK`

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

# Generate a threat intelligence report
report = client.intelligence.generate_report(
    "incident_summary",
    incident_id=event.get("incident_id"),
)
print(report["executive_summary"])
```

Full SDK documentation: [`phantom_sdk/README.md`](phantom_sdk/README.md)

---

## `◈ 16 — API DOCUMENTATION`

```
  Interactive (Swagger UI) ──▶  http://localhost:8000/docs
  Alternative  (ReDoc)     ──▶  http://localhost:8000/redoc
```

---

## `◈ 17 — VIRTAX INTEGRATION`

PHANTOM uses **Virtax** as its microVM infrastructure provider.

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

## `◈ 18 — MOCK vs REAL INFRASTRUCTURE`

| `BEHAVIOUR` | `MOCK PROVIDER` | `REAL VIRTAX PROVIDER` |
|---|---|---|
| Machine provisioning | In-process, no real VMs | HTTP calls to Virtax REST bridge |
| Record labelling | `is_simulated: true` on all records | `is_simulated: false` |
| Available on Windows | ✓ Yes | ✗ Requires Linux/KVM |
| Configuration | `PHANTOM_INFRA_PROVIDER=mock` | `PHANTOM_INFRA_PROVIDER=virtax` |

The startup log and console UI always display which provider is active. A mock operation is never described as a real infrastructure event.

---

## `◈ 19 — SECURITY CONSIDERATIONS`

```
  ◉  API keys        → SHA-256 hashed. Plaintext returned only at creation.
  ◉  Passwords       → bcrypt. Never stored in plaintext.
  ◉  Tenant isolation → Every query filters by organisation_id.
  ◉  File uploads    → Validated by extension and size. Never executed on host OS.
  ◉  AI agents       → Evidence-scoped only. Cannot execute commands or provision infra.
  ◉  Callbacks       → Require explicit consent. Filtered to allowed fields only.
  ◉  Attribution     → IP address ≠ person identity. Corroboration required.
  ◉  Geolocation     → Approximate. Does not identify an individual.
```

Full security model: [`docs/SECURITY.md`](docs/SECURITY.md)

---

## `◈ 20 — CURRENT LIMITATIONS`

```
  01  Virtax real provider     — Requires Linux/KVM cluster. Windows uses mock.
  02  Dynamic file analysis    — Requires live Virtax sandbox. Static analysis
                                 works fully on all platforms.
  03  AI report generation     — Falls back to rule-based when no API key set.
                                 Output is clearly labelled.
  04  WebSocket updates        — Implemented at /ws/updates. Bearer token or
                                 API key required. Frontend subscribes on login.
  05  ARQ background worker    — Must be started separately for production.
                                 Jobs run inline in development.
```

Full limitations record: [`docs/LIMITATIONS.md`](docs/LIMITATIONS.md)

---

## `◈ 21 — LICENCE`

MIT — see [`LICENSE`](LICENSE)

Third-party component licences: [`NOTICE`](NOTICE)
Virtax licence terms: [`docs/VIRTAX_INTEGRATION.md`](docs/VIRTAX_INTEGRATION.md)

---

## `◈ 22 — AUTHORISED USE`

See [`AUTHORIZED_USE.md`](AUTHORIZED_USE.md).

PHANTOM is designed for **legitimate defensive security work**, authorised assessments, and controlled research environments. The user is solely responsible for ensuring all activity is authorised before PHANTOM interacts with any system, network, or device.

> Using PHANTOM against systems you do not own or have explicit written authorisation to assess is prohibited.

---

<div align="center">

```
  ─────────────────────────────────────────────────────────────
  PHANTOM  ◈  Adaptive Cyber Deception & Threat Intelligence
  Copyright (c) 2026 Fredrick Okwudili  ◈  MIT Licence
  ─────────────────────────────────────────────────────────────
```

</div>
