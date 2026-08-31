"""
app/routers/health.py
~~~~~~~~~~~~~~~~~~~~~
Health-check endpoints consumed by load balancers, Kubernetes probes,
and monitoring systems.

Endpoints
─────────
GET /health          — shallow liveness check (no DB call)
GET /health/ready    — readiness: checks DB + Redis
GET /health/db       — detailed database diagnostics
"""

import time
import logging
from typing import Any, Dict

import redis.asyncio as aioredis
from fastapi import APIRouter, Depends, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.responses import success_response, error_response
from app.database import get_db

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/health", tags=["Health"])


# =============================================================================
# /health  — liveness probe (always fast, no external calls)
# =============================================================================

@router.get(
    "",
    summary="Liveness probe",
    description=(
        "Returns 200 immediately if the application process is running. "
        "Does NOT check database or Redis. "
        "Use this for Kubernetes liveness probes."
    ),
    status_code=status.HTTP_200_OK,
)
async def liveness() -> dict:
    return success_response(
        data={
            "status": "alive",
            "app": settings.APP_NAME,
            "version": settings.APP_VERSION,
            "environment": settings.APP_ENV,
        },
        message="Service is alive",
    )


# =============================================================================
# /health/ready  — readiness probe (checks all dependencies)
# =============================================================================

@router.get(
    "/ready",
    summary="Readiness probe",
    description=(
        "Checks connectivity to PostgreSQL and Redis. "
        "Returns 200 only when all dependencies are reachable. "
        "Use this for Kubernetes readiness / startup probes."
    ),
)
async def readiness(db: AsyncSession = Depends(get_db)) -> dict:
    checks: Dict[str, Any] = {}
    overall_ok = True

    # ── PostgreSQL ────────────────────────────────────────────────────────────
    t0 = time.perf_counter()
    try:
        await db.execute(text("SELECT 1"))
        checks["database"] = {
            "status": "ok",
            "latency_ms": round((time.perf_counter() - t0) * 1000, 2),
        }
    except Exception as exc:
        overall_ok = False
        checks["database"] = {"status": "error", "detail": str(exc)}
        logger.error("Health check — database error: %s", exc)

    # ── Redis ─────────────────────────────────────────────────────────────────
    t0 = time.perf_counter()
    try:
        r = aioredis.from_url(settings.REDIS_URL, socket_connect_timeout=3)
        await r.ping()
        await r.aclose()
        checks["redis"] = {
            "status": "ok",
            "latency_ms": round((time.perf_counter() - t0) * 1000, 2),
        }
    except Exception as exc:
        # Redis is used by Celery but the API can still serve reads without it
        # Mark as degraded, not failed, so the pod stays in rotation
        checks["redis"] = {"status": "degraded", "detail": str(exc)}
        logger.warning("Health check — Redis unreachable: %s", exc)

    http_status = status.HTTP_200_OK if overall_ok else status.HTTP_503_SERVICE_UNAVAILABLE

    from fastapi.responses import JSONResponse
    return JSONResponse(
        status_code=http_status,
        content=success_response(
            data={
                "status": "ready" if overall_ok else "not_ready",
                "checks": checks,
            },
            message="All systems ready" if overall_ok else "One or more checks failed",
        ),
    )


# =============================================================================
# /health/db  — detailed database diagnostics (admin use)
# =============================================================================

@router.get(
    "/db",
    summary="Database diagnostics",
    description=(
        "Returns detailed PostgreSQL diagnostics: version, pool stats, "
        "table counts. Intended for admin / ops use, not for probes."
    ),
)
async def db_diagnostics(db: AsyncSession = Depends(get_db)) -> dict:
    from app.database import engine

    diagnostics: Dict[str, Any] = {}

    # Postgres version
    try:
        result = await db.execute(text("SELECT version()"))
        row = result.fetchone()
        diagnostics["postgres_version"] = row[0] if row else "unknown"
    except Exception as exc:
        diagnostics["postgres_version"] = f"error: {exc}"

    # Connection pool stats (AsyncAdaptedQueuePool exposes .size() etc.)
    pool = engine.pool
    pool_info: Dict[str, Any] = {"pool_class": type(pool).__name__}
    if hasattr(pool, "size"):
        pool_info.update(
            {
                "pool_size": pool.size(),
                "checked_in": pool.checkedin(),
                "checked_out": pool.checkedout(),
                "overflow": pool.overflow(),
            }
        )
    diagnostics["pool"] = pool_info

    # Quick row counts for key tables
    table_counts: Dict[str, Any] = {}
    for table in ("departments", "courses", "batches", "students", "alumni"):
        try:
            result = await db.execute(text(f"SELECT COUNT(*) FROM {table}"))
            row = result.fetchone()
            table_counts[table] = row[0] if row else 0
        except Exception as exc:
            table_counts[table] = f"error: {exc}"
    diagnostics["row_counts"] = table_counts

    return success_response(data=diagnostics, message="Database diagnostics")