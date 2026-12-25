from __future__ import annotations

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from redis import Redis

from app.core.config import get_settings
from app.core.database import check_database_connectivity

router = APIRouter(prefix="/health", tags=["Health"])


@router.get("/live", summary="Process liveness probe")
def health_live() -> dict[str, str]:
    settings = get_settings()
    return {"status": "ok", "service": settings.APP_NAME, "env": settings.APP_ENV}


@router.get("/ready", summary="Database and Redis readiness probe")
def health_ready() -> JSONResponse:
    settings = get_settings()
    db_ok, db_err = check_database_connectivity()

    redis_ok = False
    redis_err: str | None = None
    try:
        client = Redis.from_url(settings.REDIS_URL, socket_connect_timeout=1, socket_timeout=1)
        redis_ok = bool(client.ping())
        client.close()
    except Exception as exc:
        redis_err = str(exc)

    overall_ok = db_ok and redis_ok
    payload = {
        "status": "ready" if overall_ok else "degraded",
        "checks": {
            "database": {"ok": db_ok, "error": db_err},
            "redis": {"ok": redis_ok, "error": redis_err},
        },
    }
    return JSONResponse(status_code=200 if overall_ok else 503, content=payload)
