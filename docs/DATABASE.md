# PHANTOM Database Design

## Engine

PostgreSQL 15+, accessed via SQLAlchemy 2 async with asyncpg driver.

## Conventions

- Primary keys: `String(36)` UUIDs generated at the application layer.
- Timestamps: `DateTime(timezone=True)`, always stored in UTC.
- JSON data: `JSONB` columns for flexible metadata. Structured columns are preferred; JSONB is used only where the schema is genuinely variable.
- Foreign keys: defined in SQLAlchemy models; enforced at the application layer. Physical FK constraints are omitted for performance in high-write paths but enforced by the application query filters.
- Soft deletes: not used. Resources are deactivated (`is_active=False`) or given a terminal status.

## Model Summary

### Core

| Table | Purpose |
|---|---|
| `organisations` | Tenant root |
| `users` | User accounts |
| `organisation_memberships` | User ↔ Organisation with role |
| `applications` | Registered applications |
| `api_keys` | Hashed API credentials |
| `audit_logs` | Append-only audit trail |
| `background_jobs` | ARQ job tracking |

### SENTINEL

| Table | Purpose |
|---|---|
| `detection_rules` | Detection rule definitions |
| `security_events` | Ingested security events |
| `incidents` | Created from matched events |

### GHOST

| Table | Purpose |
|---|---|
| `decoy_profiles` | Decoy environment templates |
| `decoy_environments` | Provisioned decoy instances |
| `decoy_sessions` | Sessions recorded in decoys |
| `session_activities` | Per-session activity records |
| `routing_policies` | Traffic routing decisions |

### PARALLEL

| Table | Purpose |
|---|---|
| `submitted_files` | Uploaded file metadata and hashes |
| `analysis_jobs` | Analysis job lifecycle |
| `analysis_reports` | Static/dynamic analysis results |

### CYBER DETECTIVE

| Table | Purpose |
|---|---|
| `investigations` | Investigation workspace |
| `investigation_findings` | Individual findings with type and confidence |
| `investigation_relationships` | Evidence-backed entity relationships |
| `callback_clients` | Registered callback clients (consent required) |
| `callback_events` | Received and validated callback records |

### TRACE

| Table | Purpose |
|---|---|
| `threat_indicators` | Observed indicators (IP, domain, hash, etc.) |
| `indicator_enrichments` | Provider enrichment results with TTL |

### VAULT

| Table | Purpose |
|---|---|
| `evidence` | Evidence records with SHA-256 and integrity status |
| `evidence_access_records` | Chain of custody access log |

### INTELLIGENCE

| Table | Purpose |
|---|---|
| `ai_reports` | Generated intelligence reports |

### NERVE

| Table | Purpose |
|---|---|
| `infrastructure_resources` | Tracked provider resources |
| `infrastructure_operations` | Operation records with status and timing |

### RESPONSE

| Table | Purpose |
|---|---|
| `response_recommendations` | AI or rule-generated recommendations |
| `response_actions` | Actionable defensive steps |
| `approval_records` | Approval/rejection decisions |

## Key Indexes

All `organisation_id` columns are indexed. Additional composite indexes are created for the most common query patterns (e.g. `(organisation_id, severity)` on `security_events`).

## Migrations

Alembic manages migrations. The initial migration `0001_initial.py` creates the full schema. Run with:

```bash
cd backend
alembic upgrade head
```
