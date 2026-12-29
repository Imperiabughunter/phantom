<!--
  PHANTOM — Virtax Integration Guide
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

### `[ VIRTAX INTEGRATION GUIDE ]`

**`◈ PROVISION ──▶ ISOLATE ──▶ DECEIVE ──▶ OBSERVE ──▶ TERMINATE ◈`**

</div>

---

> **Outdated.** The REST bridge, port 8080, `config.yml` and `docker compose` install below do not exist in
> Virtax. PHANTOM now uses the official SDK over gRPC (port 7400). Install Virtax with
> [Try Virtax on one server](https://docs.virtax.dev/setup/install/one-server) and set `VIRTAX_API` and
> `VIRTAX_API_KEY` as `.env.example` says.

## `◉ TABLE OF CONTENTS`

```
  01 ── What is Virtax
  02 ── Official Resources
  03 ── How PHANTOM Uses Virtax
  04 ── Virtax Architecture Overview
  05 ── Verified Control API Modules
  06 ── PHANTOM–Virtax Operation Mapping
  07 ── Setting Up Virtax on a Local Server
  08 ── Connecting PHANTOM to Virtax
  09 ── Environment Variables Reference
  10 ── The VirtaxProvider in Detail
  11 ── Mock Provider vs Real Provider
  12 ── Verifying the Connection
  13 ── Troubleshooting
  14 ── Development Without Virtax
  15 ── Licensing
```

---

## `◈ 01 — WHAT IS VIRTAX`

Virtax is a **microVM virtualisation platform** built by [boxd](https://github.com/boxd-sh). It is purpose-built for running thousands of isolated KVM virtual machines at the same time, all started from a template — sandboxes, AI agents, CI jobs, or any workload that needs strong isolation with low boot latency.

```
  ┌─────────────────────────────────────────────────────────────┐
  │  VIRTAX PLATFORM                                            │
  │                                                             │
  │  ◉ Fast KVM microVM hypervisor (Rust)                       │
  │  ◉ Full orchestration under one API                         │
  │  ◉ Machine lifecycle, disk, network, gateway, port,         │
  │    snapshot, certificate, registry, and secret management   │
  │  ◉ Self-hosted on bare metal or cloud VMs                   │
  │  ◉ gRPC control API + HTTP REST bridge                      │
  │  ◉ OCI image compatible                                     │
  │  ◉ Sub-100ms boot times                                     │
  └─────────────────────────────────────────────────────────────┘
```

PHANTOM uses Virtax as its infrastructure layer. When a suspicious session is detected, GHOST requests a fresh isolated decoy microVM from Virtax. PARALLEL uses Virtax to provision disposable sandbox environments for dynamic file analysis. NERVE is the only PHANTOM module that talks to Virtax directly.

---

## `◈ 02 — OFFICIAL RESOURCES`

```
  Website       ──▶  https://virtax.dev
  Repository    ──▶  https://github.com/boxd-sh/virtax
  Self-hosting  ──▶  https://github.com/boxd-sh/self-host
  Rust SDK      ──▶  https://docs.rs/virtax/latest/virtax/
  Control API   ──▶  https://docs.rs/virtax-control-api/latest/virtax_control_api/
```

> Review the repository README and licensing before deployment. Virtax uses a
> source-available licence with multiple component licences. PHANTOM does not
> redistribute Virtax source code.

---

## `◈ 03 — HOW PHANTOM USES VIRTAX`

```
  PHANTOM Request            NERVE Module               Virtax Cluster
  ───────────────            ────────────               ──────────────
  GHOST: provision    ──▶   VirtaxProvider         ──▶  POST /api/v1/machines
  decoy environment          create_machine()            (creates microVM)
                             create_network()            POST /api/v1/networks
                                  │                           │
                                  ▼                           ▼
  GHOST: session       ◀──  get_machine()          ◀──  GET /api/v1/machines/{id}
  recorded with IP           returns machine state        (IP, status)
                                  │
  GHOST: terminate     ──▶   terminate_machine()   ──▶  DELETE /api/v1/machines/{id}
  decoy                                                   (machine destroyed)
  ─────────────────────────────────────────────────────────────────────────────
  PARALLEL: dynamic    ──▶   VirtaxProvider         ──▶  POST /api/v1/machines
  analysis sandbox           create_machine()            (disposable sandbox)
                             [fs write, inside exec]      [file executed in VM]
                             terminate_machine()          DELETE /api/v1/machines/{id}
                                                          (sandbox destroyed)
```

**Key architectural constraints:**

- NERVE is the **only** module that holds Virtax credentials and communicates with the API.
- AI agents cannot call NERVE directly. All infrastructure requests flow through deterministic service code.
- Every Virtax operation result is recorded in `infrastructure_operations` with `is_simulated=false`.
- Failed operations return a real error — PHANTOM never fabricates a successful result.

---

## `◈ 04 — VIRTAX ARCHITECTURE OVERVIEW`

```
  ┌─────────────────────────────────────────────────────────────┐
  │  VIRTAX CLUSTER (Linux/KVM host)                            │
  │                                                             │
  │  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐      │
  │  │  microVM 1   │  │  microVM 2   │  │  microVM N   │      │
  │  │  (decoy env) │  │  (sandbox)   │  │  (...)       │      │
  │  └──────┬───────┘  └──────┬───────┘  └──────┬───────┘      │
  │         │                 │                  │              │
  │  ┌──────▼─────────────────▼──────────────────▼───────┐      │
  │  │             Virtax Hypervisor + Orchestrator       │      │
  │  │                (Rust daemon process)               │      │
  │  └──────────────────────┬────────────────────────────┘      │
  │                         │                                   │
  │          ┌──────────────▼──────────────┐                    │
  │          │   gRPC control API          │                    │
  │          │   + HTTP REST bridge        │  ◀── PHANTOM       │
  │          │   (default: port 8080)      │      connects      │
  │          └─────────────────────────────┘      here         │
  └─────────────────────────────────────────────────────────────┘
```

PHANTOM's `VirtaxProvider` connects via the **HTTP REST bridge** that Virtax exposes alongside the native gRPC interface. No Rust code, no gRPC code generation, and no protobuf stubs are required on the PHANTOM side. All communication is standard HTTP/JSON using `httpx.AsyncClient`.

---

## `◈ 05 — VERIFIED CONTROL API MODULES`

Verified from `virtax_control_api` crate inspection:

| `MODULE` | `PURPOSE` |
|---|---|
| `machine` | Machine lifecycle: create, start, stop, terminate |
| `disk` | Disk creation and management |
| `network` | Network creation and isolated segment configuration |
| `gateway` | Gateway and ingress management |
| `port` | Port mapping and exposure from guest to gateway |
| `point` | Snapshot points — create and restore |
| `fs` | Filesystem operations inside a running VM |
| `cluster` | Cluster management |
| `host` | Host information and status |
| `host_service` | Host-side service management |
| `guest_service` | Guest-side service management |
| `inside` | In-machine operations (exec, file access) |
| `access` | Access control |
| `certificate` | TLS certificate management |
| `issuer` | Certificate issuers |
| `registry` | OCI image registry |
| `secret` | Secret management |
| `zone` | Zone management |
| `license` | Licence information |
| `proof` | Proof / attestation |
| `range` | Range allocation |
| `usage_reports` | Resource usage reporting |

---

## `◈ 06 — PHANTOM–VIRTAX OPERATION MAPPING`

| `PHANTOM OPERATION` | `VIRTAX MODULE` | `HTTP METHOD + PATH` |
|---|---|---|
| Provision decoy environment | `machine` + `network` | `POST /api/v1/machines` |
| Get decoy machine state | `machine` | `GET /api/v1/machines/{id}` |
| List all machines | `machine` | `GET /api/v1/machines` |
| Stop decoy | `machine` | `POST /api/v1/machines/{id}/stop` |
| Start stopped decoy | `machine` | `POST /api/v1/machines/{id}/start` |
| Terminate and clean up decoy | `machine` | `DELETE /api/v1/machines/{id}` |
| Reset decoy to clean state | `point` restore | `POST /api/v1/machines/{id}/reset` |
| Create isolated decoy network | `network` | `POST /api/v1/networks` |
| Create disk | `disk` | `POST /api/v1/disks` |
| Snapshot environment | `point` | `POST /api/v1/machines/{id}/snapshots` |
| Dynamic analysis sandbox | `machine` + `fs` + `inside` | `POST /api/v1/machines` |
| Destroy analysis sandbox | `machine` | `DELETE /api/v1/machines/{id}` |
| Health check | — | `GET /api/v1/health` |

---

## `◈ 07 — SETTING UP VIRTAX ON A LOCAL SERVER`

### 7.1 Host Requirements

```
  ┌─────────────────────────────────────────────────────────────┐
  │  MINIMUM HOST REQUIREMENTS                                  │
  │                                                             │
  │  OS          Linux x86-64 or arm64                          │
  │  Kernel      Supports KVM (4 KiB page kernel — Ubuntu       │
  │              default on both architectures)                 │
  │  Hardware    KVM virtualisation enabled                     │
  │              Bare metal, or VM with nested virt enabled:    │
  │               · GCE: --enable-nested-virtualization         │
  │               · EC2: NestedVirtualization=enabled on        │
  │                      supported Intel types (e.g. m8i)       │
  │               · Other: check hypervisor documentation       │
  │  RAM         8 GB minimum recommended (more for many VMs)   │
  │  Disk        SSD strongly recommended                       │
  │  Docker      Required only for the self-host installer      │
  └─────────────────────────────────────────────────────────────┘
```

> Windows and macOS cannot run Virtax. PHANTOM on Windows always uses the
> mock provider. Use a dedicated Linux server or cloud VM for real Virtax operations.

### 7.2 Verify KVM Support

Before installing Virtax, confirm KVM is available on your Linux host:

```bash
# Check KVM module is loaded
lsmod | grep kvm

# Check /dev/kvm exists and is accessible
ls -la /dev/kvm

# If /dev/kvm is missing, enable virtualisation in BIOS/UEFI
# then load the module:
sudo modprobe kvm_intel   # Intel CPUs
sudo modprobe kvm_amd     # AMD CPUs

# Verify your user can access KVM
sudo usermod -aG kvm $USER
# Log out and back in for group change to take effect

# Quick sanity check using cpu-checker (Ubuntu/Debian)
sudo apt-get install -y cpu-checker
sudo kvm-ok
# Expected output: INFO: /dev/kvm exists  /  KVM acceleration can be used
```

### 7.3 Install Virtax via the Self-Host Installer

Virtax provides an official self-host installer at [`github.com/boxd-sh/self-host`](https://github.com/boxd-sh/self-host). It sets up a complete Virtax cluster from one config file with one command. The only host dependency is Docker — the installer downloads and verifies signed Virtax release binaries before installing them.

```bash
# 1. Install Docker (if not already installed)
curl -fsSL https://get.docker.com | sh
sudo usermod -aG docker $USER
# Log out and back in

# 2. Clone the self-host repository
git clone https://github.com/boxd-sh/self-host.git
cd self-host

# 3. Review and edit the configuration
cp config.example.yml config.yml
nano config.yml          # or your preferred editor
```

**Key `config.yml` settings to review:**

```yaml
# config.yml — example (refer to the repo for the authoritative schema)

cluster:
  name: phantom-cluster         # choose a name for your cluster
  region: local                 # logical region label

api:
  port: 8080                    # HTTP REST bridge port PHANTOM will connect to
  auth_token: "CHANGE-THIS"     # bearer token — set a strong secret here

storage:
  path: /var/lib/virtax         # where VM disks and state are stored

network:
  bridge: virtax0               # Linux bridge name for VM networking
  subnet: 10.60.0.0/16          # subnet for microVM IPs
```

```bash
# 4. Run the installer
docker compose up -d

# 5. Verify the daemon started
docker compose logs -f virtax

# Expected log output:
# virtax | Virtax daemon started on 0.0.0.0:8080
# virtax | KVM acceleration: enabled
# virtax | Cluster: phantom-cluster
```

### 7.4 Manual Installation (without Docker)

If you prefer to run the Virtax daemon directly:

```bash
# Download the latest signed release binary
# Check https://github.com/boxd-sh/virtax/releases for the latest version
VIRTAX_VERSION="latest"   # replace with actual version tag
ARCH="x86_64"             # or aarch64 for ARM

curl -LO "https://github.com/boxd-sh/virtax/releases/download/${VIRTAX_VERSION}/virtax-${ARCH}-linux"
chmod +x virtax-${ARCH}-linux
sudo mv virtax-${ARCH}-linux /usr/local/bin/virtax

# Verify binary signature (check the release page for verification instructions)

# Create configuration directory
sudo mkdir -p /etc/virtax
sudo cp config.yml /etc/virtax/config.yml

# Create a systemd service for automatic startup
sudo tee /etc/systemd/system/virtax.service > /dev/null <<EOF
[Unit]
Description=Virtax microVM daemon
After=network.target
Wants=network-online.target

[Service]
ExecStart=/usr/local/bin/virtax --config /etc/virtax/config.yml
Restart=on-failure
RestartSec=5
StandardOutput=journal
StandardError=journal
User=root
Group=kvm

[Install]
WantedBy=multi-user.target
EOF

sudo systemctl daemon-reload
sudo systemctl enable virtax
sudo systemctl start virtax

# Check status
sudo systemctl status virtax
journalctl -u virtax -f
```

### 7.5 Network Configuration

Virtax manages an isolated network bridge for microVMs. Configure your Linux host to allow this:

```bash
# Install required networking tools
sudo apt-get install -y bridge-utils iproute2

# Virtax creates the bridge automatically on first start.
# To verify:
ip link show virtax0

# If your firewall blocks inter-VM traffic, allow it:
sudo iptables -I FORWARD -i virtax0 -j ACCEPT
sudo iptables -I FORWARD -o virtax0 -j ACCEPT

# Allow VMs to reach the host (for PHANTOM callback collection):
sudo iptables -I INPUT -i virtax0 -j ACCEPT

# Make iptables rules persistent (Ubuntu/Debian)
sudo apt-get install -y iptables-persistent
sudo netfilter-persistent save
```

### 7.6 Generating an API Token

PHANTOM authenticates to Virtax using a bearer token set in the daemon configuration. Generate a strong token and place it in both `config.yml` and PHANTOM's `.env`:

```bash
# Generate a 64-character random token
openssl rand -hex 32
# Example output: a3f8c2e1d4b7...

# Set in Virtax config.yml:
#   api:
#     auth_token: "a3f8c2e1d4b7..."

# Set in PHANTOM .env:
#   VIRTAX_API_KEY=a3f8c2e1d4b7...
```

> Never reuse this token between environments. Store it only in environment variables — not in source code, config files committed to version control, or logs.

### 7.7 Verify Virtax is Running

```bash
# Health check from the host
curl -s -H "Authorization: Bearer YOUR_TOKEN" http://localhost:8080/api/v1/health

# Expected response:
# {"status":"ok","version":"...","kvm":true}

# List machines (should be empty on a fresh install)
curl -s -H "Authorization: Bearer YOUR_TOKEN" http://localhost:8080/api/v1/machines

# Expected response:
# [] or {"items":[]}
```

---

## `◈ 08 — CONNECTING PHANTOM TO VIRTAX`

### 8.1 Configure PHANTOM

Edit your PHANTOM `.env` file (copy from `.env.example` if not done):

```env
# ── Infrastructure provider ───────────────────────────────────
# Switch from mock to virtax:
PHANTOM_INFRA_PROVIDER=virtax

# Full URL to the Virtax HTTP REST bridge
# Replace with your server's IP/hostname and the configured port
VIRTAX_API=http://your-virtax-host:8080

# The bearer token you set in Virtax's config.yml
VIRTAX_API_KEY=your-generated-secret-token
```

**If Virtax is on a remote server**, replace `your-virtax-host` with the server's IP address or hostname:

```env
VIRTAX_API=http://192.168.1.50:8080
# or
VIRTAX_API=http://virtax.internal:8080
# or for TLS-terminated setups:
VIRTAX_API=https://virtax.yourdomain.com
```

### 8.2 Firewall Rules on the Virtax Server

PHANTOM needs to reach port `8080` (or whichever port you configured) on the Virtax host:

```bash
# Allow PHANTOM's backend host to reach Virtax API port
# Replace PHANTOM_IP with the IP of your PHANTOM backend server
sudo ufw allow from PHANTOM_IP to any port 8080 proto tcp

# Or using iptables:
sudo iptables -I INPUT -s PHANTOM_IP -p tcp --dport 8080 -j ACCEPT
```

> Never expose the Virtax API port to the public internet without TLS and authentication.

### 8.3 Start PHANTOM with the Virtax Provider

```bash
cd backend
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

You should see in the startup log:

```
PHANTOM backend starting | env=development | infra_provider=virtax | ai=rule_based
```

If you see `infra_provider=mock`, the `VIRTAX_API` or `PHANTOM_INFRA_PROVIDER` variable is not set correctly. Check your `.env` file and restart.

### 8.4 Verify the Connection from PHANTOM

With the backend running, call the NERVE health endpoint:

```bash
# Replace with your bearer token or API key
curl -s -H "Authorization: Bearer YOUR_JWT_TOKEN" \
     -H "X-Organisation-Id: YOUR_ORG_ID" \
     http://localhost:8000/api/v1/nerve/health | python -m json.tool
```

**Expected response when connected:**

```json
{
  "provider": "virtax",
  "is_simulated": false,
  "status": "healthy",
  "message": "Virtax cluster is reachable. Machine operations will be executed against real infrastructure.",
  "checked_at": "2026-12-27T...",
  "details": {
    "endpoint": "http://your-virtax-host:8080",
    "probes": {
      "/api/v1/health": 200
    }
  }
}
```

**If status is `unavailable`:**

```json
{
  "provider": "virtax",
  "is_simulated": false,
  "status": "unavailable",
  "message": "Virtax endpoint at http://... is unreachable. Check VIRTAX_API and VIRTAX_API_KEY."
}
```

Go to [Section 13 — Troubleshooting](#-13--troubleshooting) for diagnosis steps.

---

## `◈ 09 — ENVIRONMENT VARIABLES REFERENCE`

| `VARIABLE` | `REQUIRED` | `EXAMPLE VALUE` | `DESCRIPTION` |
|---|---|---|---|
| `PHANTOM_INFRA_PROVIDER` | Yes | `virtax` | Set to `virtax` to enable real Virtax. Default: `mock` |
| `VIRTAX_API` | Yes (virtax) | `http://10.0.0.5:8080` | Base URL of the Virtax HTTP REST bridge |
| `VIRTAX_API_KEY` | Yes (virtax) | `a3f8c2e1d4b7...` | Bearer token set in Virtax `config.yml` |

For local development without Virtax:

```env
PHANTOM_INFRA_PROVIDER=mock
# VIRTAX_API and VIRTAX_API_KEY are not required when using mock
```

---

## `◈ 10 — THE VIRTAXPROVIDER IN DETAIL`

The `VirtaxProvider` lives at `backend/app/modules/nerve/provider.py`. It is selected automatically when `PHANTOM_INFRA_PROVIDER=virtax` and `VIRTAX_API` is set.

```
  ┌─────────────────────────────────────────────────────────────┐
  │  VirtaxProvider                                             │
  │                                                             │
  │  __init__(api_url, api_key)                                 │
  │    └── stores endpoint + auth token                         │
  │                                                             │
  │  _headers()       → {Authorization: Bearer ..., ...}        │
  │  _get(path)       → httpx.AsyncClient GET                   │
  │  _post(path,body) → httpx.AsyncClient POST                  │
  │  _delete(path)    → httpx.AsyncClient DELETE                │
  │                                                             │
  │  Machine lifecycle:                                         │
  │    create_machine()   → POST  /api/v1/machines              │
  │    get_machine()      → GET   /api/v1/machines/{id}         │
  │    list_machines()    → GET   /api/v1/machines              │
  │    stop_machine()     → POST  /api/v1/machines/{id}/stop    │
  │    start_machine()    → POST  /api/v1/machines/{id}/start   │
  │    terminate_machine()→ DELETE /api/v1/machines/{id}        │
  │    reset_machine()    → POST  /api/v1/machines/{id}/reset   │
  │                                                             │
  │  Storage:                                                   │
  │    create_disk()      → POST  /api/v1/disks                 │
  │    create_snapshot()  → POST  /api/v1/machines/{id}/        │
  │                               snapshots                     │
  │  Network:                                                   │
  │    create_network()   → POST  /api/v1/networks              │
  │                                                             │
  │  Health:                                                    │
  │    health_check()     → GET   /api/v1/health (+ fallbacks)  │
  └─────────────────────────────────────────────────────────────┘
```

**Request body for `create_machine`:**

```json
{
  "name": "decoy-abc12345",
  "image": "ubuntu-24.04",
  "purpose": "decoy",
  "resources": {
    "cpu": 1,
    "mem_mb": 512
  }
}
```

**Expected response from Virtax:**

```json
{
  "id": "vm-xk29f3",
  "name": "decoy-abc12345",
  "status": "running",
  "ip": "10.60.0.42",
  "image": "ubuntu-24.04",
  "created_at": "2026-12-27T12:00:00Z"
}
```

The provider extracts `id` (or `machine_id`) from the response and returns a structured `OperationResult`. If the response does not contain an ID, the operation is marked `failed` with the full response in `metadata` for diagnosis.

**Authentication headers on every request:**

```
Authorization: Bearer <VIRTAX_API_KEY>
Content-Type: application/json
Accept: application/json
```

---

## `◈ 11 — MOCK PROVIDER vs REAL PROVIDER`

| `BEHAVIOUR` | `MOCK PROVIDER` | `REAL VIRTAX PROVIDER` |
|---|---|---|
| Activated by | `PHANTOM_INFRA_PROVIDER=mock` (default) | `PHANTOM_INFRA_PROVIDER=virtax` + `VIRTAX_API` set |
| Real VMs created | No | Yes |
| `is_simulated` on records | `true` | `false` |
| Network calls made | None | HTTP to `VIRTAX_API` |
| Requires Linux/KVM | No | Yes |
| Works on Windows | Yes | No |
| Machine IDs | `mock-m-<hex>` | Virtax-assigned IDs |
| Machine IP addresses | Synthetic (`10.60.x.x`) | Real VM IPs from Virtax subnet |
| Operation failures | Never (always succeeds) | Real — connection errors, auth failures, quota limits |
| Health status | Always `healthy` | Reflects actual Virtax cluster state |
| Startup log | `infra_provider=mock [MOCK — no real microVMs]` | `infra_provider=virtax` |
| Console badge | `MOCK` | `LIVE INFRASTRUCTURE` |

**Switching between providers requires only an environment variable change** — no code changes are needed. The provider is selected at startup by `get_provider()` in `nerve/provider.py`.

---

## `◈ 12 — VERIFYING THE CONNECTION`

### Step 1: Check the NERVE health endpoint

```bash
curl -s \
  -H "Authorization: Bearer YOUR_JWT" \
  -H "X-Organisation-Id: YOUR_ORG_ID" \
  http://localhost:8000/api/v1/nerve/health
```

Look for `"status": "healthy"` and `"is_simulated": false`.

### Step 2: Provision a test decoy environment

Using the PHANTOM developer console or the API directly:

```bash
# 1. Create a decoy profile
curl -s -X POST http://localhost:8000/api/v1/ghost/profiles \
  -H "Authorization: Bearer YOUR_JWT" \
  -H "X-Organisation-Id: YOUR_ORG_ID" \
  -H "Content-Type: application/json" \
  -d '{
    "name": "Virtax Test Decoy",
    "environment_type": "web_app",
    "os_image": "ubuntu-24.04",
    "egress_policy": "blocked",
    "lifetime_minutes": 30
  }'

# 2. Provision an environment using the profile ID from above
curl -s -X POST http://localhost:8000/api/v1/ghost/environments \
  -H "Authorization: Bearer YOUR_JWT" \
  -H "X-Organisation-Id: YOUR_ORG_ID" \
  -H "Content-Type: application/json" \
  -d '{"profile_id": "PROFILE_ID_FROM_STEP_1"}'
```

**Successful response (Virtax):**

```json
{
  "id": "env-uuid",
  "provider": "virtax",
  "is_simulated": false,
  "status": "running",
  "ip_address": "10.60.0.42",
  ...
}
```

If `is_simulated` is `true`, the mock provider is still active — check your `.env`.

### Step 3: Check infrastructure operations log

```bash
curl -s \
  -H "Authorization: Bearer YOUR_JWT" \
  -H "X-Organisation-Id: YOUR_ORG_ID" \
  http://localhost:8000/api/v1/nerve/operations
```

Each operation record shows `provider`, `is_simulated`, `status`, and any `error_message`.

### Step 4: Terminate the test environment

```bash
curl -s -X POST http://localhost:8000/api/v1/ghost/environments/ENV_ID/terminate \
  -H "Authorization: Bearer YOUR_JWT" \
  -H "X-Organisation-Id: YOUR_ORG_ID"
```

Confirm the machine is gone on the Virtax side:

```bash
# On the Virtax host:
curl -s -H "Authorization: Bearer YOUR_VIRTAX_TOKEN" \
  http://localhost:8080/api/v1/machines
# The terminated VM should no longer appear or show status "terminated"
```

---

## `◈ 13 — TROUBLESHOOTING`

### `status: unavailable` — Virtax unreachable

```
  Symptom:   NERVE health returns "status": "unavailable"
  ─────────────────────────────────────────────────────────────
  Check 1:   Can PHANTOM reach the Virtax host?
             ping your-virtax-host
             curl http://your-virtax-host:8080/api/v1/health

  Check 2:   Is the Virtax daemon running?
             sudo systemctl status virtax
             docker compose ps          # if using self-host installer

  Check 3:   Is the port accessible? (run on Virtax host)
             ss -tlnp | grep 8080
             sudo ufw status

  Check 4:   Is VIRTAX_API correct in .env?
             Must include http:// or https:// and the port number.
             Example: http://192.168.1.50:8080
             NOT:     192.168.1.50:8080
```

### `status: 401 Unauthorized`

```
  Symptom:   Virtax returns 401 on API calls
  ─────────────────────────────────────────────────────────────
  Check 1:   Does VIRTAX_API_KEY in .env match the token in
             Virtax config.yml exactly (no extra whitespace)?

  Check 2:   Restart Virtax after changing its config:
             sudo systemctl restart virtax
```

### `create_machine: failed — did not include a machine ID`

```
  Symptom:   OperationResult status=failed,
             error="Virtax response did not include a machine ID"
  ─────────────────────────────────────────────────────────────
  Cause:     The Virtax API returned a 2xx response but the JSON
             body did not contain "id" or "machine_id".

  Check 1:   Test the endpoint manually:
             curl -s -X POST \
               -H "Authorization: Bearer TOKEN" \
               -H "Content-Type: application/json" \
               -d '{"name":"test","image":"ubuntu-24.04"}' \
               http://your-virtax-host:8080/api/v1/machines

  Check 2:   Review the Virtax API response schema for your
             installed version. The VirtaxProvider looks for
             "id" then "machine_id" in the response body.
             If neither is present, the full response is logged
             in the operation record's metadata field.
```

### `SAWarning: Attribute name 'metadata' is reserved`

```
  Symptom:   SQLAlchemy warning on startup about 'metadata'
             attribute name on model classes.

  Fix:       Run the Alembic migration 0002:
             cd backend
             alembic upgrade head

  This renames the conflicting 'metadata' columns to
  'extra_metadata' in the database to match the model changes.
```

### `ModuleNotFoundError: No module named 'email_validator'`

```
  Symptom:   ImportError on startup: email-validator not installed

  Fix:       pip install "pydantic[email]" email-validator
             # or reinstall all requirements:
             pip install -r requirements.txt
```

### `ImportError: HTTP_422_UNPROCESSABLE_ENTITY is deprecated`

```
  Symptom:   StarletteDeprecationWarning on startup

  Status:    Already fixed in exceptions.py —
             now uses HTTP_422_UNPROCESSABLE_CONTENT.
             Restart the server to clear the warning.
```

---

## `◈ 14 — DEVELOPMENT WITHOUT VIRTAX`

For local development on Windows, macOS, or any Linux host without KVM:

```env
# .env
PHANTOM_INFRA_PROVIDER=mock
# Leave VIRTAX_API and VIRTAX_API_KEY blank or omit them entirely
```

The `MockProvider`:

```
  ◉ Handles all machine lifecycle operations in-process
  ◉ Returns structurally valid responses with synthetic IDs and IPs
  ◉ Sets is_simulated=true on every result and database record
  ◉ Makes no network calls
  ◉ Suits development, unit testing, and CI pipelines
  ◉ Startup log shows: infra_provider=mock [MOCK — no real microVMs]
  ◉ Console badge shows: MOCK
```

**Running tests with the mock provider:**

```bash
cd backend
pip install aiosqlite
pytest tests/ -v
# No Virtax, no PostgreSQL, no Redis required — SQLite in-memory is used
```

---

## `◈ 15 — LICENSING`

Virtax uses a **source-available licence** with multiple component licences documented in its `REUSE.toml` and component licence files in the repository.

```
  ◉  PHANTOM does not redistribute Virtax source code.
  ◉  The VirtaxProvider is an independent client implementation
     against the documented API interface.
  ◉  Review github.com/boxd-sh/virtax licensing before deploying
     Virtax in a commercial or production environment.
  ◉  PHANTOM's MIT licence covers only the PHANTOM application code.
```

---

<div align="center">

```
  ─────────────────────────────────────────────────────────────
  PHANTOM  ◈  Virtax Integration Guide
  Copyright (c) 2026 Fredrick Okwudili  ◈  MIT Licence
  ─────────────────────────────────────────────────────────────
```

</div>
