# PHANTOM API Reference

All endpoints are prefixed `/api/v1/`.

Interactive documentation: http://localhost:8000/docs (OpenAPI/Swagger)
ReDoc: http://localhost:8000/redoc

## Authentication

Provide one of:
- `Authorization: Bearer <jwt_token>` — for user sessions
- `X-API-Key: phx_...` — for application integrations

Include `X-Organisation-Id: <org_id>` with bearer tokens when you belong to multiple organisations.

## Standard Response Shapes

### Success (paginated)
```json
{
  "items": [...],
  "total": 42,
  "page": 1,
  "page_size": 25,
  "pages": 2
}
```

### Error
```json
{
  "code": "NOT_FOUND",
  "message": "Resource not found.",
  "details": {},
  "request_id": "uuid",
  "timestamp": "2026-01-01T00:00:00Z"
}
```

## Endpoint Summary

### Auth
| Method | Path | Description |
|---|---|---|
| POST | `/auth/register` | Create user |
| POST | `/auth/login` | Authenticate, receive tokens |
| POST | `/auth/refresh` | Refresh access token |
| GET | `/auth/me` | Current user |

### Organisations & Applications
| Method | Path | Description |
|---|---|---|
| GET | `/organisations` | List user's organisations |
| POST | `/organisations` | Create organisation |
| PATCH | `/organisations/{id}` | Update organisation |
| GET | `/applications` | List applications |
| POST | `/applications` | Register application |
| GET | `/applications/{id}` | Get application |
| PATCH | `/applications/{id}` | Update application |

### API Keys
| Method | Path | Description |
|---|---|---|
| GET | `/api-keys` | List keys |
| POST | `/api-keys` | Generate key (plaintext returned once) |
| POST | `/api-keys/{id}/rotate` | Rotate key |
| DELETE | `/api-keys/{id}` | Revoke key |

### SENTINEL
| Method | Path | Description |
|---|---|---|
| POST | `/events` | Submit security event |
| GET | `/events` | List events |
| GET | `/events/{id}` | Get event |
| GET | `/incidents` | List incidents |
| GET | `/incidents/{id}` | Get incident |
| PATCH | `/incidents/{id}` | Update incident |
| POST | `/incidents/{id}/investigate` | Start investigation |

### GHOST
| Method | Path | Description |
|---|---|---|
| POST | `/ghost/profiles` | Create decoy profile |
| GET | `/ghost/profiles` | List profiles |
| GET | `/ghost/profiles/{id}` | Get profile |
| POST | `/ghost/environments` | Provision environment |
| GET | `/ghost/environments` | List environments |
| GET | `/ghost/environments/{id}` | Get environment |
| POST | `/ghost/environments/{id}/reset` | Reset environment |
| POST | `/ghost/environments/{id}/terminate` | Terminate environment |
| GET | `/ghost/sessions` | List sessions |
| GET | `/ghost/sessions/{id}` | Get session |
| GET | `/ghost/sessions/{id}/activity` | Session activity |
| POST | `/ghost/routing-policies` | Create routing policy |
| GET | `/ghost/routing-policies` | List routing policies |
| POST | `/gateway/probe` | Test routing decision |

### PARALLEL
| Method | Path | Description |
|---|---|---|
| POST | `/parallel/files` | Submit file |
| GET | `/parallel/files/{id}` | Get file |
| POST | `/parallel/jobs` | Create analysis job |
| GET | `/parallel/jobs` | List jobs |
| GET | `/parallel/jobs/{id}` | Get job |
| GET | `/parallel/reports/{id}` | Get analysis report |

### CYBER DETECTIVE
| Method | Path | Description |
|---|---|---|
| POST | `/detective/investigations` | Create investigation |
| GET | `/detective/investigations` | List investigations |
| GET | `/detective/investigations/{id}` | Get investigation |
| PATCH | `/detective/investigations/{id}` | Update investigation |
| GET | `/detective/investigations/{id}/timeline` | Timeline |
| GET | `/detective/investigations/{id}/relationships` | Relationships |
| GET | `/detective/investigations/{id}/evidence` | Evidence |
| GET | `/detective/investigations/{id}/callbacks` | Callbacks |
| POST | `/detective/investigations/{id}/findings` | Add finding |
| POST | `/detective/investigations/{id}/relationships` | Add relationship |
| POST | `/detective/callbacks/register` | Register callback client |
| POST | `/detective/callbacks/{token}` | Receive callback |
| GET | `/detective/callbacks` | List callbacks |

### TRACE
| Method | Path | Description |
|---|---|---|
| POST | `/trace/lookup` | Enrich indicator |
| GET | `/trace/indicators` | List indicators |
| GET | `/trace/indicators/{id}` | Get indicator |
| GET | `/trace/indicators/{id}/relationships` | Relationships |

### VAULT
| Method | Path | Description |
|---|---|---|
| POST | `/vault/evidence` | Store evidence |
| GET | `/vault/evidence` | List evidence |
| GET | `/vault/evidence/{id}` | Get evidence |
| POST | `/vault/evidence/{id}/verify` | Verify integrity |
| GET | `/vault/evidence/{id}/history` | Access history |

### INTELLIGENCE
| Method | Path | Description |
|---|---|---|
| POST | `/intelligence/reports` | Generate report |
| GET | `/intelligence/reports` | List reports |
| GET | `/intelligence/reports/{id}` | Get report |
| GET | `/intelligence/provider-status` | AI provider status |

### RESPONSE
| Method | Path | Description |
|---|---|---|
| GET | `/response/recommendations` | List recommendations |
| POST | `/response/reports/{id}/recommendations` | Create from report |
| POST | `/response/actions` | Create action |
| GET | `/response/actions` | List actions |
| GET | `/response/actions/{id}` | Get action |
| POST | `/response/actions/{id}/approve` | Approve |
| POST | `/response/actions/{id}/reject` | Reject |
| POST | `/response/actions/{id}/execute` | Execute |

### NERVE
| Method | Path | Description |
|---|---|---|
| GET | `/nerve/health` | Provider health |
| GET | `/nerve/resources` | List resources |
| GET | `/nerve/operations` | List operations |
| POST | `/nerve/cleanup` | Run cleanup |

### Overview
| Method | Path | Description |
|---|---|---|
| GET | `/overview/metrics` | Platform metrics |
| GET | `/overview/system-status` | System status |
