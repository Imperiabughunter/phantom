# PHANTOM Deployment Guide

## Overview

PHANTOM is a modular monolith. Production deployment requires:

- Python 3.12 environment (Linux recommended for real Virtax integration)
- PostgreSQL 15+
- Redis 7+
- A production WSGI/ASGI server (Gunicorn + Uvicorn workers)
- A reverse proxy (Nginx or Caddy)
- A Virtax cluster (for real infrastructure operations)

## Environment

Copy `.env.example` to `.env` and set all required values:

```bash
APP_ENV=production
SECRET_KEY=<64+ character random string>
DATABASE_URL=postgresql+asyncpg://phantom:SECURE_PASS@db:5432/phantom
REDIS_URL=redis://redis:6379/0
CORS_ORIGINS=https://your-domain.com
PHANTOM_INFRA_PROVIDER=virtax        # or mock
VIRTAX_API=http://your-virtax-host:port
VIRTAX_API_KEY=your-virtax-api-key
AI_PROVIDER=openai                   # or rule_based
AI_API_KEY=sk-...
```

## Backend (Production)

```bash
pip install -r requirements.txt
alembic upgrade head
gunicorn app.main:app \
  --workers 4 \
  --worker-class uvicorn.workers.UvicornWorker \
  --bind 0.0.0.0:8000
```

## Background Worker

```bash
arq app.workers.WorkerSettings
```

## Frontend Build

```bash
cd frontend
npm install
npm run build
# Serve frontend/dist/ as static files via Nginx
```

## Nginx Example

```nginx
server {
    listen 443 ssl;
    server_name your-domain.com;

    location /api/ {
        proxy_pass http://localhost:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
    }

    location / {
        root /path/to/phantom/frontend/dist;
        try_files $uri $uri/ /index.html;
    }
}
```

## Virtax Requirements

- Real Virtax infrastructure requires a Linux host with KVM support.
- Configure `VIRTAX_API` to point at your Virtax control endpoint.
- See `docs/VIRTAX_INTEGRATION.md` for the full integration status and limitations.
- On Windows, `PHANTOM_INFRA_PROVIDER=mock` must be used.

## Hardening Checklist

- [ ] `SECRET_KEY` is at least 64 random characters, not the default.
- [ ] `APP_ENV=production`.
- [ ] `APP_DEBUG=false`.
- [ ] Database credentials are not in source control.
- [ ] CORS is restricted to your actual frontend origin.
- [ ] Upload directory is outside the web root.
- [ ] PostgreSQL is not publicly accessible.
- [ ] Redis is not publicly accessible.
- [ ] TLS is configured on the reverse proxy.
- [ ] API keys are rotated if compromised.
