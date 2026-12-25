from __future__ import annotations

import logging

from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)


@celery_app.task(name="cloudguard.health.ping")
def worker_ping() -> dict[str, str]:
    """Lightweight worker health verification task."""
    logger.info("Celery worker ping executed.")
    return {"status": "pong"}
