# PHANTOM Development Guide

## Prerequisites

| Tool | Minimum Version | Purpose |
|---|---|---|
| Python | 3.12 | Backend |
| Node.js | 18 | Frontend build |
| PostgreSQL | 15 | Database |
| Redis | 7 | Background jobs |
| Docker (optional) | 24 | Dev dependencies |

## Local Setup (Windows)

### 1. Start dependencies

```bash
# Using Docker (recommended)
docker-compose up -d postgres redis

# Without Docker — start PostgreSQL and Redis natively
```

### 2. Backend

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate

pip install -r requirements.txt

# Copy and configure environment
copy ..\\.env.example ..\\.env
# Edit .env — set SECRET_KEY at minimum

# Run migrations
alembic upgrade head

# Seed demo data (optional)
python ..\scripts\seed.py

# Start backend
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
# or use the startup helper (works from backend/ or project root):
# python start.py
```

Backend is at http://localhost:8000  
API docs at http://localhost:8000/docs

### 3. Frontend

```bash
cd frontend
npm install
npm run dev
```

Frontend is at http://localhost:5173  
All `/api/*` requests proxy to the backend automatically.

### 4. SDK (optional)

```bash
cd phantom_sdk
pip install -e .
pip install respx pytest
pytest tests/ -v
```

## Running Tests

```bash
# Install test dependencies
cd backend
pip install aiosqlite pytest-asyncio

# All backend tests (uses SQLite in-memory — no Postgres required)
pytest tests/ -v

# Integration test only (requires running Postgres)
pytest tests/test_integration.py -v -s
```

## Background Worker (optional)

The ARQ worker handles async provisioning jobs. Without it, jobs run inline.

```bash
cd backend
arq app.workers.WorkerSettings
```

## Environment Variables Quick Reference

| Variable | Default | Required |
|---|---|---|
| `DATABASE_URL` | — | Yes |
| `REDIS_URL` | `redis://localhost:6379/0` | Yes |
| `SECRET_KEY` | — | Yes |
| `PHANTOM_INFRA_PROVIDER` | `mock` | No |
| `AI_PROVIDER` | `rule_based` | No |
| `AI_API_KEY` | — | Only for AI reports |
| `VIRTAX_API` | — | Only for real infra |
| `VIRTAX_API_KEY` | — | Only for real infra |

## Project Conventions

- Python imports: absolute within `app/`.
- FastAPI routes: defined in `app/api/`, business logic in `app/services/`.
- All database access goes through `AsyncSession` from `get_db()`.
- Every route that modifies data writes an audit log entry.
- Operations that claim infrastructure success must receive a real provider result.
- Mock operations are always labelled with `is_simulated: true` in responses.

## Common Issues

**`ModuleNotFoundError: No module named 'app'`**: You ran `python main.py` from inside `backend/app/`. Python puts the current directory on `sys.path`, so it looks for a package called `app` as a sibling of `app/` — it won't find one. Always start the backend from `backend/`:

```bash
cd backend
uvicorn app.main:app --reload
# or
python start.py
```

**`asyncpg.exceptions.InvalidPasswordError`**: Check `DATABASE_URL` credentials match your PostgreSQL setup.

**`redis.exceptions.ConnectionError`**: Ensure Redis is running on the configured port.

**`ModuleNotFoundError` in tests**: Run `pytest` from the `backend/` directory, not `backend/app/` or the project root.

**Vite `EADDRINUSE`**: Port 5173 is in use. Run `npm run dev -- --port 5174`.
