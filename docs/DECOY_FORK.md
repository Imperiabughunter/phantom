# PHANTOM Decoy Fork

## What it is

A decoy fork is a **private, disposable copy of a running decoy environment**, created on
demand for a single attacker and destroyed — with an evidence snapshot — when their session
ends.

Without forking, every attacker diverted to a `web_app` or `api_server` decoy shares one
running machine. They can observe each other's actions, interfere with each other's sessions,
and gradually corrupt the synthetic data. With forking on, each attacker gets their own
isolated VM restored from a known-clean point. What they do in it is theirs alone. It
cannot be seen by or affect any other session.

The feature is controlled entirely by environment variables. With `PHANTOM_DECOY_FORK=false`
(the default), nothing about the system changes — the flag is a strict on/off switch with
no partial modes.

---

## Where it fits in PHANTOM's defensive chain

PHANTOM's loop is **Detect → Deceive → Observe → Attribute → Respond**.

Forking makes the **Observe** step dramatically more valuable by removing the ambiguity
that shared environments introduce.

```
  Attacker arrives
        │
        ▼
  SENTINEL scores the request
        │ risk ≥ threshold
        ▼
  GHOST diverts the attacker to the decoy
        │
        ├─ PHANTOM_DECOY_FORK=false → shared machine (all attackers, one VM)
        │
        └─ PHANTOM_DECOY_FORK=true  → fork claimed from pool (one VM per attacker)
                │
                ▼
        Attacker interacts with fake login, fake API, fake files
                │
                ▼
        GHOST records every request and response
        (passwords stripped; only what the attacker chose to send)
                │
                ▼
        Session ends (idle timeout or environment closed)
                │
                ▼
        Fork is captured → Virtax point (evidence snapshot)
        Vault evidence record created with SHA-256 manifest
        Fork machine terminated
                │
                ▼
        DETECTIVE investigates using captured evidence
        INTELLIGENCE generates threat report from session + Vault
        RESPONSE generates recommended actions
```

Forking does not change how diversion is detected or triggered. It changes what happens
after an attacker lands in the decoy — their actions are now isolated, attributable, and
preserved as immutable evidence.

---

## The technical mechanism

### 1. Template point capture

When a decoy environment finishes provisioning and its service answers HTTP requests, PHANTOM
captures it once to a Virtax snapshot point (`client.machine.capture`). This is called the
**template point**. It is a frozen image of a clean, fully-booted decoy with all synthetic
data in place and no attacker activity. Its id is stored on the `DecoyEnvironment` record
as `template_point_id`.

```
  POST /ghost/environments
        │
        ▼
  create_machine() — VM boots, service answers
        │
        ▼
  create_snapshot() — template point captured
  env.template_point_id = point_id
        │
        ▼
  fill_fork_pool() — DECOY_FORK_POOL_SIZE forks pre-provisioned
```

The template point is never served to an attacker directly. It is only ever used as the
source for forks.

### 2. Fork pool

After capturing the template point, PHANTOM immediately provisions `DECOY_FORK_POOL_SIZE`
(default 2) fork machines from it. These are called **ready forks** — they are running,
warm, and waiting in the pool. When an attacker arrives they can be assigned instantly
without waiting for a new VM to boot.

Each fork is a full Virtax machine created from the template point's disk state
(`FromPoint(disk=point.disk)`). It has:

- Its own isolated network created for it at fork time
- `egress=False` on its `NetDevice` — no outbound traffic is possible under any circumstances
- A private IP reachable only through PHANTOM's gateway tunnel

```
  fill_fork_pool()
        │
        ├─ fork_machine(template_point_id) → new VM, new network, egress=False
        │   DecoyFork.status = "ready"
        │
        ├─ fork_machine(template_point_id) → new VM, new network, egress=False
        │   DecoyFork.status = "ready"
        │
        └─ ... up to DECOY_FORK_POOL_SIZE
```

The pool is refilled after every claim, so it stays at the configured size as long as the
cap (`DECOY_FORK_MAX`) permits.

### 3. Atomic claim

When a new HTTP session opens for a diverted attacker, PHANTOM performs an atomic claim:

```sql
SELECT * FROM decoy_forks
WHERE environment_id = $env AND status = 'ready'
ORDER BY created_at ASC
LIMIT 1
FOR UPDATE SKIP LOCKED;
```

`FOR UPDATE SKIP LOCKED` means two concurrent requests for the same environment can never
claim the same fork. The first one to execute the query locks the row; the second skips
it and claims the next ready fork. On SQLite (tests) the advisory lock is omitted, which
is safe because tests are single-threaded.

The session's `extra_metadata` is updated with `fork_machine_id` and `fork_id` immediately
after the claim. All subsequent requests in that session are proxied to the fork's private
machine.

If the pool is empty when a new attacker arrives, the session opens normally using the
shared template machine — no attacker is ever rejected.

### 4. Routing to the fork

The gateway `/decoy` endpoint reads `fork_machine_id` from the session. If it is set, the
request is exchanged with the fork's machine. If not (pool was empty), the shared environment
machine is used. The attacker cannot tell the difference.

```python
target_machine_id = ghost.fork_machine_id(session) or env.provider_resource_id
raw = await get_provider().exchange(target_machine_id, port, request_bytes)
```

### 5. Capture as evidence

When a session ends — either through idle timeout (`DECOY_SESSION_IDLE_MINUTES`) or explicit
environment termination — PHANTOM captures the fork's machine state to a second Virtax point.
This is called the **evidence point**. It is distinct from the template point.

The capture produces:

**A Virtax point** — a full memory and disk snapshot of the machine at the moment the
attacker's session ended. The machine is briefly paused during capture; the duration is
measurable with `test_virtax_live.py`. This point is never deleted by PHANTOM automatically.

**A Vault evidence record** — a JSON manifest stored through `vault.store_evidence`. The
manifest contains:

```json
{
  "schema": "phantom-decoy-capture-v1",
  "point_id": "<evidence_point_id>",
  "template_point_id": "<clean_state_point_id>",
  "fork_machine_id": "<vm_id>",
  "session_id": "<session_id>",
  "environment_id": "<env_id>",
  "organisation_id": "<org_id>",
  "source_ip": "203.0.113.42",
  "captured_at_utc": "2026-12-30T14:23:11.000000+00:00",
  "activity_count": 7,
  "activity_log_sha256": "<sha256_of_activity_log>",
  "is_simulated": false,
  "note": "The SHA-256 stored in Vault hashes this manifest and the activity log above..."
}
```

The manifest is hashed with SHA-256 and stored in Vault. This hash proves the manifest
and activity log are unchanged. It does not hash the point's memory or disk — that
integrity is Virtax's responsibility.

**What the evidence proves:**

- The source IP that generated the activity
- Exactly when the capture happened
- How many actions were recorded and that the log has not been modified
- Which clean-state template the fork was derived from (allowing before/after comparison)
- Whether the capture was real or simulated

A DETECTIVE investigation can use the evidence point to restore the fork's state and
re-examine what the attacker installed, changed, or attempted to exfiltrate.

### 6. Fork termination

After capture, the fork machine is terminated and its network is removed. No VMs or networks
are left behind. Only the evidence point is retained in Virtax.

Forks whose capture failed (`status = capture_failed`) have their machine terminated anyway
but the DB record is preserved with the error message for manual review. These forks do not
count against the live cap.

The template point is deleted when the environment is reset or terminated, provided no
active forks (`ready` or `claimed` status) still depend on it. It is never deleted while
forks are still being provisioned from it.

---

## Closed circuit

Every machine created by PHANTOM — template, fork, or shared decoy — has `egress=False` on
its `NetDevice`. This is set explicitly on every creation call. A machine restored from a
point does not inherit the original's network settings; the `egress` flag must be declared
on the new device at creation time.

What this means in practice: from inside a fork, it is impossible to:

- Reach the production application
- Reach PHANTOM's backend
- Reach the PostgreSQL or Redis instances
- Reach the Virtax control API
- Reach any other fork or the template machine
- Reach the public internet or DNS

The only way traffic enters or leaves a fork is through PHANTOM's internal tunnel (used by
`exchange` to proxy attacker requests). PHANTOM controls this tunnel and strips credentials
before anything is logged.

The `test_virtax_live.py` test `test_fork_egress_blocked_from_inside` verifies this against
real external IP addresses on the cluster host, distinguishing genuine connection failures
from Virtax API errors.

---

## What happens on idle timeout

When the ARQ background worker (`record_sessions_job`) runs, it calls `end_sessions(db)`
which sweeps sessions whose `updated_at` is older than `DECOY_SESSION_IDLE_MINUTES`. For
each expired session:

1. `_close_session_fork` is called: the fork is captured (if activity > 0) then terminated.
2. The Redis divert key is deleted so the address is re-evaluated normally on the next request.
3. The session is marked `ended`.

The idle window is controlled by `DECOY_SESSION_IDLE_MINUTES` (default 30). It also controls
the nginx stale cache TTL and the Redis key TTL, so all three clocks stay in sync from a
single variable.

---

## What happens on reset

When an operator resets a decoy environment:

1. All active session forks are captured and their machines terminated.
2. The template point is deleted (if no `ready`/`claimed` forks still exist).
3. The shared machine is replaced by a fresh one from the same image.
4. A **new template point** is captured from the fresh machine.
5. The fork pool is pre-filled from the new template point.

After reset, fork mode is fully operational — no manual steps are needed.

---

## Configuration reference

All settings are read from `.env` at runtime. No code changes are needed to adjust them.

| Variable | Default | Effect |
|---|---|---|
| `PHANTOM_DECOY_FORK` | `false` | Master switch. `false` leaves all existing behaviour unchanged. |
| `DECOY_FORK_POOL_SIZE` | `2` | Number of warm forks kept ready per environment. Higher values reduce wait time for the first attacker at the cost of more running VMs. |
| `DECOY_FORK_MAX` | `10` | Hard cap on live forks per environment. Prevents runaway VM creation. `capture_failed` and `terminated` forks do not count. |
| `DECOY_SESSION_IDLE_MINUTES` | `30` | How long a session may be idle before it expires, its fork is captured, and the address is re-admitted. Also sets the nginx stale cache TTL and the Redis divert key TTL. |
| `DECOY_MAX_ACTIVITY` | `1000` | Maximum activity records kept per session. Activity is always counted; only storage is capped. |

---

## Scope

Forking applies to `web_app` and `api_server` decoys only. SSH (`ssh_server`) decoys run
Cowrie and are managed differently — Cowrie is itself a full session recorder and does not
benefit from VM-level isolation in the same way. SSH decoys are unchanged by this feature.

---

## What forking is not

**It is not covert software installation.** PHANTOM never pushes code to the attacker's
device. All collection is passive — PHANTOM observes what the attacker voluntarily sends.

**It is not an exploit or a vulnerability.** The fork is a fake environment with synthetic
data. The attacker interacts with it thinking it is real. No CVEs, payloads, or memory
exploits are involved.

**It is not a legal guarantee.** The Vault SHA-256 proves the manifest and activity log
are unchanged. It does not prove legal chain of custody. That requires specialist assessment.

**It is not attribution.** An IP address is not a person. Everything collected from a fork
is an observed network fact, not an identity claim. PHANTOM's attribution discipline applies
to fork evidence the same as to any other indicator.

---

## Relationship to other PHANTOM modules

| Module | Relationship to fork |
|---|---|
| **SENTINEL** | Scores the risk that triggers diversion. The fork does not change diversion logic. |
| **GHOST** | Owns the fork lifecycle: pool, claim, capture, termination. |
| **GATEWAY** | Routes attacker requests to the fork's machine via `fork_machine_id`. Falls back to the shared machine when the pool is empty. |
| **NERVE** | The only module that talks to Virtax. Provides `fork_machine()`, `create_snapshot()`, and `delete_point()`. |
| **VAULT** | Stores the evidence manifest and SHA-256 hash. Provides chain-of-custody access records. |
| **DETECTIVE** | Investigators can restore a fork from its evidence point to examine what the attacker changed. |
| **INTELLIGENCE** | AI report generation uses session activity and Vault evidence as input. Fork evidence is richer and more precise than shared-environment evidence. |

---

## Running the tests

**Mock tests (no Virtax cluster needed):**

```bash
cd backend
pytest tests/test_fork.py -v
```

Covers: flag-off regression, template point creation, SSH not forked, two attackers get
different forks, isolation, egress, pool fallback, pool refill, capture idempotency, Vault
record contents, capture of idle sessions, cleanup on terminate, `apply_machine` merge.

**Live tests (requires `VIRTAX_TEST_API`):**

```bash
VIRTAX_TEST_API=192.168.1.50 VIRTAX_TEST_KEY=... pytest tests/test_virtax_live.py -v -s
```

Covers: fork lifecycle and isolation, egress blocked from inside (real external IPs),
capture-and-restore proof, cleanup leaves nothing, memory usage at 1/5/10 forks.

Timing numbers from the live tests (measured, not estimated) should be recorded in the
README after running against the real cluster.
