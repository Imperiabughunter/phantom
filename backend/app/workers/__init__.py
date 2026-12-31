"""ARQ worker settings — start with: arq app.workers.WorkerSettings"""
from __future__ import annotations

from arq import cron
from arq.connections import RedisSettings

from app.core.config import settings
from app.workers.ghost_worker import cleanup_expired_environments_job, record_sessions_job


class WorkerSettings:
    # Clean up every minute, take over SSH logs every 10 seconds.
    cron_jobs = [
        cron(cleanup_expired_environments_job, second=0),
        cron(record_sessions_job, second=set(range(5, 60, 10))),
    ]
    redis_settings = RedisSettings.from_dsn(settings.REDIS_URL)
