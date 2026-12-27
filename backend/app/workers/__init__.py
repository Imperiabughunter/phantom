"""ARQ worker settings — start with: arq app.workers.WorkerSettings"""
from __future__ import annotations

from app.workers.ghost_worker import (
    provision_environment_job,
    cleanup_expired_environments_job,
)


class WorkerSettings:
    functions = [
        provision_environment_job,
        cleanup_expired_environments_job,
    ]

    @classmethod
    def get_redis_settings(cls):
        from arq.connections import RedisSettings
        from urllib.parse import urlparse
        from app.core.config import settings
        parsed = urlparse(settings.REDIS_URL)
        return RedisSettings(
            host=parsed.hostname or "localhost",
            port=parsed.port or 6379,
            database=int((parsed.path or "/0").lstrip("/") or 0),
        )

    redis_settings = property(lambda self: WorkerSettings.get_redis_settings())
