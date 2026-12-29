# PHANTOM Developer Integration Guide

Connect your application to PHANTOM to detect suspicious activity, divert attackers into isolated
decoy environments, and generate threat intelligence — without exposing your production system.

---

## Table of Contents

```
 1 — How the integration works
 2 — Prerequisites
 3 — Step 1: Account and organisation setup
 4 — Step 2: Register your application
 5 — Step 3: Create an API key
 6 — Step 4: Authenticating requests
 7 — Step 5: Submitting security events
 8 — Step 6: Routing decisions — the gateway probe
 9 — Step 7: Setting up a decoy environment
10 — Step 8: Defining routing policies
11 — Step 9: Wiring it all together in your application
12 — Step 10: Reading incidents and investigations
13 — Real-time updates via WebSocket
14 — SDK quick reference
15 — Error reference
16 — Security checklist
```

---

## 1 — How the integration works

```
  Your application
       │
       ├── 1. Submit a security event to PHANTOM SENTINEL
       │        (every suspicious request, login failure, scan, etc.)
       │
       ├── 2. SENTINEL scores the event and may create an Incident
       │
       ├── 3. Call the Gateway Probe with the request's risk score
       │
       │       risk < threshold  ──▶  route to your production backend
       │       risk ≥ threshold  ──▶  route to GHOST decoy environment
       │                                    │
       │                              adversary observed
       │                              in isolation
       │
       └── 4. PHANTOM records sessions, generates intelligence,
               preserves evidence in VAULT
```

PHANTOM never sits inline in your traffic by default. You call it and act on its answer.
You own the routing logic in your reverse proxy or application middleware.

---

## 2 — Prerequisites

- PHANTOM backend running and accessible (default: `http://localhost:8000`)
- Postgres and Redis running (`docker-compose up -d postgres redis` from the project root)
- Database migrations applied (`cd backend && alembic upgrade head`)
- Interactive API docs available at `http://localhost:8000/docs`

---

## 3 — Step 1: Account and organisation setup

### Register a user account

```http
POST /api/v1/auth/register
Content-Type: application/json

{
  "email": "dev@yourcompany.com",
  "password": "StrongPassword123!",
  "full_name": "Your Name"
}
```

### Log in and get tokens

```http
POST /api/v1/auth/login
Content-Type: application/json

{
  "email": "dev@yourcompany.com",
  "password": "StrongPassword123!"
}
```

Response:

```json
{
  "access_token": "eyJ...",
  "refresh_token": "eyJ...",
  "token_type": "bearer",
  "expires_in": 1800
}
```

Store the `access_token`. It expires in 30 minutes. Refresh it using the `refresh_token`:

```http
POST /api/v1/auth/refresh
Content-Type: application/json

{ "refresh_token": "eyJ..." }
```

### Create an organisation

```http
POST /api/v1/organisations
Authorization: Bearer <access_token>
Content-Type: application/json

{
  "name": "Acme Security",
  "slug": "acme-security",
  "description": "Production monitoring organisation"
}
```

The response contains your `organisation_id`. Keep it — you will need it for API key calls.

---

## 4 — Step 2: Register your application

Each distinct service (web app, API, internal tool) should be its own application record.
This scopes events, incidents, and routing policies to the correct service.

```http
POST /api/v1/applications
Authorization: Bearer <access_token>
X-Organisation-Id: <organisation_id>
Content-Type: application/json

{
  "name": "Main Web Application",
  "description": "Customer-facing frontend and API",
  "environment": "production"
}
```

Valid `environment` values: `production`, `staging`, `development`.

The response contains your `application_id`. Record it — API keys and routing policies
are scoped to this ID.

---

## 5 — Step 3: Create an API key

API keys are what your application uses at runtime. JWT tokens are for the dashboard and
one-off API calls. Never deploy JWTs to production services.

```http
POST /api/v1/api-keys
Authorization: Bearer <access_token>
X-Organisation-Id: <organisation_id>
Content-Type: application/json

{
  "name": "main-app-prod",
  "application_id": "<application_id>",
  "permissions": ["*"]
}
```

Response (the key is shown **once** — store it immediately):

```json
{
  "id": "...",
  "key_prefix": "phx_abcd",
  "plaintext_key": "phx_abcdefghij...",
  "created_at": "..."
}
```

The key format is `phx_` followed by 40 random alphanumeric characters. Store it in an
environment variable or secrets manager — never in source code.

```bash
# .env
PHANTOM_API_KEY=phx_abcdefghij...
PHANTOM_ORG_ID=<organisation_id>
PHANTOM_BASE_URL=http://localhost:8000
```

### Rotating a key

If a key is compromised, rotate it without downtime:

```http
POST /api/v1/api-keys/<key_id>/rotate
Authorization: Bearer <access_token>
X-Organisation-Id: <organisation_id>
```

The old key is immediately revoked. The response contains the new plaintext key.

### Revoking a key

```http
DELETE /api/v1/api-keys/<key_id>
Authorization: Bearer <access_token>
X-Organisation-Id: <organisation_id>
```

---

## 6 — Step 4: Authenticating requests

Every PHANTOM API call from your application uses the `X-API-Key` header.

```http
X-API-Key: phx_abcdefghij...
```

You do **not** need `Authorization: Bearer ...` or `X-Organisation-Id` when using an API key —
the key is already scoped to your organisation.

### Python example

```python
import httpx

PHANTOM_BASE = "http://localhost:8000/api/v1"
PHANTOM_KEY  = "phx_abcdefghij..."  # from env var

headers = {"X-API-Key": PHANTOM_KEY}

with httpx.Client(base_url=PHANTOM_BASE, headers=headers) as client:
    resp = client.get("/auth/me")  # sanity check
    resp.raise_for_status()
```

### Node.js / fetch example

```javascript
const PHANTOM_BASE = process.env.PHANTOM_BASE_URL + '/api/v1'
const PHANTOM_KEY  = process.env.PHANTOM_API_KEY

async function phantom(method, path, body) {
  const res = await fetch(`${PHANTOM_BASE}${path}`, {
    method,
    headers: {
      'Content-Type': 'application/json',
      'X-API-Key': PHANTOM_KEY,
    },
    body: body ? JSON.stringify(body) : undefined,
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({}))
    throw Object.assign(new Error(err.message || `HTTP ${res.status}`), { status: res.status })
  }
  return res.status === 204 ? null : res.json()
}
```

---

## 7 — Step 5: Submitting security events

SENTINEL is PHANTOM's event ingestion engine. Submit an event for every request or action
in your system that looks suspicious, or instrument everything and let the detection rules decide.

### Endpoint

```
POST /api/v1/events
```

### Payload fields

| Field | Type | Required | Description |
|---|---|---|---|
| `event_type` | string | ✓ | Your event category (see examples below) |
| `severity` | string | ✓ | `info` / `low` / `medium` / `high` / `critical` |
| `source_ip` | string | — | IP address of the request origin |
| `destination` | string | — | Endpoint or resource being accessed |
| `user_agent` | string | — | User-Agent header from the request |
| `session_id` | string | — | Your application's session identifier |
| `request_metadata` | object | — | Arbitrary key/value pairs from the request |
| `raw_payload` | object | — | Full request body or other raw context |

### Common event types

| Situation | `event_type` |
|---|---|
| Login failure | `authentication_failure` |
| Login from new country / unusual IP | `suspicious_login` |
| Repeated 404s / path scanning | `path_scanning` |
| SQL injection string in input | `injection_attempt` |
| Unusual API access pattern | `api_abuse` |
| Brute-force detected | `brute_force` |
| Privilege escalation attempt | `privilege_escalation` |
| Data exfiltration indicator | `data_exfiltration` |
| Automated tool fingerprint | `bot_activity` |

There is no fixed enum — use descriptive strings that match your domain.

### Python example

```python
def report_event(event_type: str, request, severity: str = "medium", extra: dict = None):
    return client.post("/events", json={
        "event_type": event_type,
        "source_ip": request.remote_addr,
        "user_agent": request.headers.get("User-Agent"),
        "destination": request.path,
        "severity": severity,
        "request_metadata": {
            "method": request.method,
            "path": request.path,
            "query": dict(request.args),
        },
        **(extra or {}),
    })
```

### Response

```json
{
  "id": "evt_...",
  "risk_score": 0.73,
  "matched_rules": ["high_risk_ip", "repeated_auth_failure"],
  "severity": "high",
  "incident_id": "inc_...",
  "status": "incident_created",
  "created_at": "..."
}
```

The `risk_score` is a 0.0–1.0 float computed by SENTINEL's detection rules. Use it in
your routing decision in the next step.

If `incident_id` is non-null, SENTINEL has grouped this event into an active incident.

---

## 8 — Step 6: Routing decisions — the gateway probe

Once you have a `risk_score` from a submitted event, ask PHANTOM whether this request
should proceed to production or be diverted to a decoy.

### Endpoint

```
POST /api/v1/gateway/probe
```

### Payload

| Field | Type | Required | Description |
|---|---|---|---|
| `application_id` | string | ✓ | Your application's ID |
| `risk_score` | float 0–1 | ✓ | From the SENTINEL event response |
| `source_ip` | string | — | The request's source IP |
| `path` | string | — | The request path being accessed |
| `user_agent` | string | — | User-Agent from the request |

### Python example

```python
def routing_decision(app_id, risk_score, source_ip, path, user_agent=None):
    resp = client.post("/gateway/probe", json={
        "application_id": app_id,
        "risk_score": risk_score,
        "source_ip": source_ip,
        "path": path,
        "user_agent": user_agent,
    })
    return resp.json()
```

### Response

```json
{
  "decision": "routed_to_decoy",
  "decoy_environment_id": "env_...",
  "reason": "Routing policy matched; request diverted to decoy environment ...",
  "local_gateway": true
}
```

`decision` is either `routed_to_production` or `routed_to_decoy`.

When `decision` is `routed_to_decoy`, redirect the request to the decoy environment.
When it is `routed_to_production`, let the request proceed normally.

> `local_gateway: true` indicates this is PHANTOM's test gateway endpoint. In a production
> deployment you implement the same logic at your reverse proxy layer (see Step 9).

---

## 9 — Step 7: Setting up a decoy environment

A decoy environment is a disposable isolated VM (via NERVE/Virtax) running a fake version
of your service. GHOST manages its lifecycle.

### 7a — Create a decoy profile

A profile is the template. You create it once and reuse it.

```http
POST /api/v1/ghost/profiles
X-API-Key: phx_...
Content-Type: application/json

{
  "name": "Web App Decoy",
  "environment_type": "web_app",
  "os_image": "ubuntu-24.04",
  "session_limit": 10,
  "lifetime_minutes": 120,
  "egress_policy": "blocked",
  "cleanup_policy": "terminate",
  "exposed_services": [
    {"port": 80, "protocol": "http", "service": "nginx"},
    {"port": 443, "protocol": "https", "service": "nginx"}
  ],
  "synthetic_data_config": {
    "generate_users": true,
    "generate_files": true,
    "fake_database": true
  }
}
```

Valid `environment_type` values: `web_app`, `api_server`, `database`, `ssh_server`, `custom`.
Valid `egress_policy` values: `blocked` (recommended), `monitored`, `open`.

The response contains a `profile_id`.

### 7b — Provision an environment from the profile

```http
POST /api/v1/ghost/environments
X-API-Key: phx_...
Content-Type: application/json

{
  "profile_id": "<profile_id>"
}
```

The response includes:

```json
{
  "id": "env_...",
  "status": "running",
  "ip_address": "10.0.0.42",
  "provider": "mock",
  "is_simulated": true,
  "created_at": "..."
}
```

> On a local Windows machine, `is_simulated: true` means the mock provider handled the
> provisioning. No real VM was created. Set `PHANTOM_INFRA_PROVIDER=virtax` and configure
> `VIRTAX_API` / `VIRTAX_API_KEY` on a Linux/KVM host to provision real microVMs.

### 7c — Terminate an environment when finished

```http
POST /api/v1/ghost/environments/<environment_id>/terminate
X-API-Key: phx_...
```

---

## 10 — Step 8: Defining routing policies

A routing policy tells PHANTOM when to divert traffic to a decoy. The gateway probe
consults these policies when you call it.

```http
POST /api/v1/ghost/routing-policies
X-API-Key: phx_...
Content-Type: application/json

{
  "name": "High risk diversion",
  "application_id": "<application_id>",
  "decoy_profile_id": "<profile_id>",
  "priority": 10,
  "action": "route_to_decoy",
  "conditions": {
    "risk_score_threshold": 0.65
  }
}
```

`priority` is an integer — lower numbers are evaluated first. The first matching policy wins.
`risk_score_threshold` is the minimum `risk_score` (0.0–1.0) that triggers diversion.

You can create multiple policies for the same application with different thresholds and
different target profiles — for example, divert at 0.65 to a web decoy and at 0.90 to a
high-interaction database decoy.

---

## 11 — Step 9: Wiring it all together

### Middleware pattern (Python / WSGI / ASGI)

The recommended integration point is a middleware layer that runs before your route handlers.

```python
# middleware/phantom.py
import os, httpx

PHANTOM_BASE = os.environ["PHANTOM_BASE_URL"] + "/api/v1"
PHANTOM_KEY  = os.environ["PHANTOM_API_KEY"]
APP_ID       = os.environ["PHANTOM_APP_ID"]
DECOY_HOST   = os.environ.get("PHANTOM_DECOY_HOST", "")  # ip/hostname of your decoy

_client = httpx.AsyncClient(
    base_url=PHANTOM_BASE,
    headers={"X-API-Key": PHANTOM_KEY},
    timeout=1.5,  # never slow your app down waiting for PHANTOM
)


async def phantom_middleware(request, call_next):
    source_ip  = request.client.host
    user_agent = request.headers.get("user-agent", "")
    path       = request.url.path

    try:
        # 1. Submit the event to SENTINEL
        event_resp = await _client.post("/events", json={
            "event_type": "http_request",
            "source_ip": source_ip,
            "user_agent": user_agent,
            "destination": path,
            "severity": "info",
            "request_metadata": {
                "method": request.method,
                "path": path,
            },
        })
        event_resp.raise_for_status()
        event = event_resp.json()
        risk_score = event.get("risk_score", 0.0)

        # 2. Only call the gateway if the risk score is non-trivial
        if risk_score >= 0.3:
            probe_resp = await _client.post("/gateway/probe", json={
                "application_id": APP_ID,
                "risk_score": risk_score,
                "source_ip": source_ip,
                "path": path,
                "user_agent": user_agent,
            })
            probe_resp.raise_for_status()
            probe = probe_resp.json()

            if probe["decision"] == "routed_to_decoy" and DECOY_HOST:
                # Redirect at the HTTP level to the decoy
                from starlette.responses import RedirectResponse
                return RedirectResponse(
                    url=f"http://{DECOY_HOST}{path}",
                    status_code=307,
                )

    except Exception:
        # PHANTOM is unavailable — fail open (let the request through)
        # Log this in your own observability system
        pass

    return await call_next(request)
```

Register it in your FastAPI/Starlette app:

```python
from starlette.middleware.base import BaseHTTPMiddleware
app.add_middleware(BaseHTTPMiddleware, dispatch=phantom_middleware)
```

### Express.js (Node.js) example

```javascript
const axios = require('axios')

const phantom = axios.create({
  baseURL: process.env.PHANTOM_BASE_URL + '/api/v1',
  headers: { 'X-API-Key': process.env.PHANTOM_API_KEY },
  timeout: 1500,
})

async function phantomMiddleware(req, res, next) {
  try {
    const eventRes = await phantom.post('/events', {
      event_type: 'http_request',
      source_ip: req.ip,
      user_agent: req.headers['user-agent'],
      destination: req.path,
      severity: 'info',
      request_metadata: { method: req.method, path: req.path },
    })
    const { risk_score } = eventRes.data

    if (risk_score >= 0.3) {
      const probeRes = await phantom.post('/gateway/probe', {
        application_id: process.env.PHANTOM_APP_ID,
        risk_score,
        source_ip: req.ip,
        path: req.path,
        user_agent: req.headers['user-agent'],
      })
      const { decision } = probeRes.data

      if (decision === 'routed_to_decoy') {
        const decoyHost = process.env.PHANTOM_DECOY_HOST
        if (decoyHost) {
          return res.redirect(307, `http://${decoyHost}${req.path}`)
        }
      }
    }
  } catch (_) {
    // Fail open — PHANTOM unavailable should not block your app
  }
  next()
}

app.use(phantomMiddleware)
```

### Nginx reverse proxy pattern

This keeps the routing out of your application, and is the only pattern in which PHANTOM records what a
diverted visitor does. Put nginx with [`gateway/default.conf.template`](../gateway/default.conf.template) in
front of your application; the official nginx image fills in the four variables named at its top.

1. nginx asks PHANTOM about every request (`auth_request`, `GET /api/v1/gateway/check`).
2. PHANTOM scores it: detection rules on the path, and the highest risk of the events you sent for this
   address in the last 30 minutes. A routing policy decides whether that is enough.
3. Production requests go straight to your application. Diverted ones go through PHANTOM to the decoy, and the
   address stays there until it has been quiet for 30 minutes.

If PHANTOM does not answer, everything goes to production. To stop diverting, terminate the decoy.

An address is all PHANTOM has to go by, so everyone behind the same NAT is diverted together. The rule "Admin
Endpoint Access" scores 0.6: use a `risk_score_threshold` above it unless nobody should open `/admin`.
Passwords and other secrets that are posted to the decoy are not stored; those typed into an SSH decoy are.

| `environment_type` | What the decoy runs | How it is reached |
|---|---|---|
| `web_app` | Login page and fake admin page | Through the gateway |
| `api_server` | Fake JSON API | Through the gateway |
| `ssh_server` | [Cowrie](https://github.com/cowrie/cowrie), an SSH server with a fake shell | A public port of the Virtax cluster |
| `database`, `custom` | The profile's `os_image`, as it is | `custom`: the first `http` entry of `exposed_services`, through the gateway |

---

## 12 — Step 10: Reading incidents and investigations

### List active incidents

```http
GET /api/v1/incidents?status=open&page=1&page_size=25
X-API-Key: phx_...
```

### Get a specific incident

```http
GET /api/v1/incidents/<incident_id>
X-API-Key: phx_...
```

Response includes `source_ips`, `indicators`, `risk_score`, and `investigation_id` if an
investigation has been opened.

### Promote an incident to a detective investigation

```http
POST /api/v1/incidents/<incident_id>/investigate
X-API-Key: phx_...
```

This creates a CYBER DETECTIVE investigation linked to the incident. The investigation ID
is returned in the response as `investigation_id`. Use the PHANTOM dashboard to work
through findings, callbacks, and attribution from there.

### Create an investigation directly

```http
POST /api/v1/detective/investigations
X-API-Key: phx_...
Content-Type: application/json

{
  "title": "Suspicious scanning from 203.0.113.42",
  "source_indicators": [
    {"type": "ip",     "value": "203.0.113.42"},
    {"type": "domain", "value": "scan.example.com"}
  ]
}
```

---

## 13 — Real-time updates via WebSocket

Connect to receive live push notifications for events, incident creation, decoy session
activity, and beacon hits — without polling.

### Connection

```
ws://localhost:8000/ws/updates
```

Authentication is via query parameter:

```
ws://localhost:8000/ws/updates?token=<access_token>
# or
ws://localhost:8000/ws/updates?api_key=phx_...
```

### JavaScript example

```javascript
function connectPhantomWS(token) {
  const ws = new WebSocket(`ws://localhost:8000/ws/updates?token=${token}`)

  ws.onmessage = (event) => {
    const msg = JSON.parse(event.data)
    switch (msg.type) {
      case 'incident.created':
        console.log('New incident:', msg.data.incident_id, 'risk:', msg.data.risk_score)
        break
      case 'environment.status_changed':
        console.log('Decoy env', msg.data.environment_id, '→', msg.data.status)
        break
      case 'investigation.updated':
        console.log('Investigation updated:', msg.data.investigation_id)
        break
      case 'beacon.hit':
        console.log('Beacon hit from', msg.data.source_ip, 'on inv', msg.data.investigation_id)
        break
    }
  }

  ws.onclose = () => setTimeout(() => connectPhantomWS(token), 5000)
  return ws
}
```

### Python asyncio example

```python
import asyncio, json, websockets

async def phantom_ws_listener(token: str):
    url = f"ws://localhost:8000/ws/updates?token={token}"
    async with websockets.connect(url) as ws:
        async for raw in ws:
            msg = json.loads(raw)
            print(f"[PHANTOM] {msg['type']}", msg.get('data', {}))

asyncio.create_task(phantom_ws_listener(access_token))
```

---

## 14 — SDK quick reference

The official Python SDK wraps every endpoint shown above.

```bash
pip install -e ./phantom_sdk
```

```python
from phantom_sdk import PhantomClient

client = PhantomClient(
    api_key="phx_...",
    base_url="http://localhost:8000",
    org_id="<organisation_id>",
)

# Submit an event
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

---

## 15 — Error reference

PHANTOM returns structured JSON errors on all failure responses.

```json
{
  "code": "authentication_error",
  "message": "Invalid or revoked API key.",
  "details": null
}
```

| HTTP status | `code` | Meaning |
|---|---|---|
| 400 | `validation_error` | Request body failed schema validation |
| 401 | `authentication_error` | Missing, invalid, or expired credential |
| 403 | `authorisation_error` | Valid credential but insufficient permission |
| 404 | `not_found` | Resource does not exist in your organisation |
| 409 | `conflict` | Duplicate resource (e.g. slug already in use) |
| 422 | `validation_error` | Pydantic field validation failure (details field populated) |
| 429 | `rate_limit_error` | Too many requests from this API key |
| 500 | `internal_error` | Unexpected server error |

Always check the `code` field, not just the HTTP status, for programmatic error handling.

---

## 16 — Security checklist

Before connecting a production system to PHANTOM:

- [ ] API key stored in an environment variable or secrets manager — not in source code
- [ ] API key created with `"permissions": ["*"]` only if needed; scope it to specific
      operations for untrusted contexts
- [ ] PHANTOM running behind TLS in any non-local environment (`HTTPS` for all API calls)
- [ ] `SECRET_KEY` in `.env` is a randomly generated string of 64+ characters —
      never the example value
- [ ] CORS origins in `.env` (`CORS_ORIGINS`) restricted to your actual frontend domains
- [ ] PHANTOM calls in middleware wrapped in `try/except` — always fail open (let the
      request through) if PHANTOM is unreachable; never block production traffic on it
- [ ] Timeout set on all PHANTOM HTTP calls (1–2 seconds recommended); PHANTOM should
      not add latency to your critical path
- [ ] Decoy environments use `egress_policy: blocked` unless you have a specific reason
      to allow outbound traffic from the decoy
- [ ] Routing policies target `staging` or test traffic first; validate the full flow
      before enabling for production
- [ ] Review `AUTHORIZED_USE.md` — callback and beacon infrastructure is for authorised
      test environments only

---

*Full API reference: `http://localhost:8000/docs` (Swagger UI) or `http://localhost:8000/redoc`*
*Architecture detail: `docs/ARCHITECTURE.md`*
*Virtax infrastructure: `docs/VIRTAX_INTEGRATION.md`*
