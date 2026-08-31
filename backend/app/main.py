"""
app/main.py
~~~~~~~~~~~
FastAPI application factory for the Academic ERP System.

Responsibilities
────────────────
  - Build and configure the FastAPI application instance
  - Configure structured logging before any other import side-effects
  - Register CORS middleware with environment-specific origin policy
  - Register request-timing and correlation-ID middleware
  - Handle all application lifecycle events (startup / shutdown)
    via the modern asynccontextmanager lifespan pattern
  - Register global exception handlers that map domain exceptions
    to consistent JSON error envelopes (see app/core/responses.py)
  - Mount all API routers under /api/v1
  - Expose OpenAPI docs only in non-production environments

Entry points
────────────
  Development:
    uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

  Production (Gunicorn + Uvicorn workers):
    gunicorn app.main:app \
        -k uvicorn.workers.UvicornWorker \
        -w 4 --bind 0.0.0.0:8000 \
        --access-logfile - --error-logfile -
"""

from __future__ import annotations

import logging
import logging.config
import sys
import time
import uuid
from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.responses import Response

from app.core.config import settings
from app.core.exceptions import ERPBaseException
from app.core.responses import error_response
from app.database import check_db_connection, dispose_engine

# ── Routers (add more here as modules are built) ──────────────────────────────
from app.routers import health
from app.routers import student as students_router
from app.routers import documents as documents_router
from app.routers import fee       as fee_router
from app.routers import attendance as attendance_router
from app.routers import faculty   as faculty_router
from app.routers import timetable as timetable_router
from app.routers import alumni as alumni_router
from app.routers import timetable_gen as timetable_gen_router
# =============================================================================
# SECTION 1 — Logging
# =============================================================================

def configure_logging() -> None:
    """
    Set up structured logging for the entire application.

    Strategy
    ────────
    - Development : human-readable format, DEBUG level, coloured by uvicorn
    - Production  : JSON-style format (one log line = one JSON object),
                    INFO level, written to stdout for log-aggregation pipelines
                    (ELK, Loki, CloudWatch, etc.)

    All third-party chatty loggers are quieted to WARNING so they don't
    drown out application logs.
    """
    log_level = "DEBUG" if settings.DEBUG else "INFO"

    # Format differs by environment
    fmt_dev  = "%(asctime)s | %(levelname)-8s | %(name)s:%(lineno)d | %(message)s"
    fmt_prod = (
        '{"time":"%(asctime)s","level":"%(levelname)s",'
        '"logger":"%(name)s","line":%(lineno)d,"msg":"%(message)s"}'
    )
    fmt = fmt_dev if settings.is_development else fmt_prod

    logging_config: dict = {
        "version": 1,
        "disable_existing_loggers": False,
        "formatters": {
            "standard": {
                "format": fmt,
                "datefmt": "%Y-%m-%dT%H:%M:%S",
            },
        },
        "handlers": {
            "console": {
                "class": "logging.StreamHandler",
                "stream": "ext://sys.stdout",
                "formatter": "standard",
                "level": log_level,
            },
        },
        "loggers": {
            # Root logger — catches everything not matched below
            "": {
                "handlers": ["console"],
                "level": log_level,
                "propagate": False,
            },
            # Application namespace
            "app": {
                "handlers": ["console"],
                "level": log_level,
                "propagate": False,
            },
            # Third-party noise reduction
            "uvicorn": {"level": "INFO", "propagate": True},
            "uvicorn.access": {"level": "WARNING", "propagate": True},
            "sqlalchemy.engine": {
                # Set to INFO to see all SQL; WARNING to silence it
                "level": "INFO" if settings.DEBUG else "WARNING",
                "propagate": True,
            },
            "sqlalchemy.pool": {"level": "WARNING", "propagate": True},
            "asyncio": {"level": "WARNING", "propagate": True},
        },
    }

    logging.config.dictConfig(logging_config)


# Configure logging immediately — before any logger.getLogger() calls below
configure_logging()

logger = logging.getLogger("app.main")


# =============================================================================
# SECTION 2 — Middleware
# =============================================================================

class RequestTimingMiddleware(BaseHTTPMiddleware):
    """
    Injects two headers into every response:
      X-Request-ID  — unique UUID per request (echoed from client header if provided)
      X-Process-Time — wall-clock milliseconds to process the request

    Also logs every request at INFO level with method, path, status, and
    processing time so ops teams have a basic access log without relying
    on uvicorn's access log format.
    """

    async def dispatch(
        self, request: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        # Honour a client-supplied request ID, or generate a fresh one
        request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())

        # Attach to request state so downstream handlers can reference it
        request.state.request_id = request_id

        start = time.perf_counter()

        try:
            response: Response = await call_next(request)
        except Exception:
            # Let exception handlers deal with it; still log the failure
            elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
            logger.error(
                "Unhandled exception  %s %s  [%s]  %.2fms",
                request.method,
                request.url.path,
                request_id,
                elapsed_ms,
            )
            raise

        elapsed_ms = round((time.perf_counter() - start) * 1000, 2)

        response.headers["X-Request-ID"]   = request_id
        response.headers["X-Process-Time"] = f"{elapsed_ms}ms"

        # Skip logging health-check spam in production
        path = request.url.path
        is_health = path.startswith("/health") or path == "/api/v1/health"
        if not (is_health and settings.is_production):
            logger.info(
                "%s %s → %d  [%s]  %.2fms",
                request.method,
                path,
                response.status_code,
                request_id,
                elapsed_ms,
            )

        return response


# =============================================================================
# SECTION 3 — Exception handlers
# =============================================================================

async def erp_exception_handler(request: Request, exc: ERPBaseException) -> JSONResponse:
    """
    Convert any ERPBaseException (and its subclasses) into a consistent
    JSON envelope using the error_response() helper.

    The HTTP status code is read from the exception class attribute
    set in app/core/exceptions.py.
    """
    status_code = getattr(exc, "status_code", status.HTTP_500_INTERNAL_SERVER_ERROR)

    # Derive a screaming-snake-case error code from the class name
    # e.g.  StudentNotFoundException  →  STUDENT_NOT_FOUND_EXCEPTION
    import re
    error_code = re.sub(r"(?<!^)(?=[A-Z])", "_", type(exc).__name__).upper()

    logger.warning(
        "Domain exception [%s] %s: %s  detail=%s",
        getattr(request.state, "request_id", "-"),
        error_code,
        exc.message,
        exc.detail,
    )

    return JSONResponse(
        status_code=status_code,
        content=error_response(error=error_code, detail=exc.detail or exc.message),
    )


async def http_exception_handler(
    request: Request, exc: StarletteHTTPException
) -> JSONResponse:
    """
    Override Starlette's default HTTPException handler so that even
    framework-level 404s and 405s use our envelope format.
    """
    error_map = {
        400: "BAD_REQUEST",
        401: "UNAUTHORIZED",
        403: "FORBIDDEN",
        404: "NOT_FOUND",
        405: "METHOD_NOT_ALLOWED",
        408: "REQUEST_TIMEOUT",
        409: "CONFLICT",
        413: "PAYLOAD_TOO_LARGE",
        422: "UNPROCESSABLE_ENTITY",
        429: "TOO_MANY_REQUESTS",
        500: "INTERNAL_SERVER_ERROR",
        502: "BAD_GATEWAY",
        503: "SERVICE_UNAVAILABLE",
    }

    error_code = error_map.get(exc.status_code, f"HTTP_{exc.status_code}")

    logger.warning(
        "HTTP %d [%s] %s %s — %s",
        exc.status_code,
        getattr(request.state, "request_id", "-"),
        request.method,
        request.url.path,
        exc.detail,
    )

    return JSONResponse(
        status_code=exc.status_code,
        content=error_response(error=error_code, detail=exc.detail),
    )


async def validation_exception_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    """
    Convert Pydantic / FastAPI validation errors (422) into a clean list
    of field-level error messages.

    Input:  Pydantic's nested error structure
    Output: { "success": false, "error": "VALIDATION_ERROR",
              "detail": [{"field": "mobile", "msg": "value is not a valid phone number"}] }
    """
    errors = []
    for err in exc.errors():
        # loc is a tuple like ("body", "mobile") → join to "body.mobile"
        field = ".".join(str(part) for part in err.get("loc", []))
        errors.append(
            {
                "field": field,
                "msg": err.get("msg", "Invalid value"),
                "type": err.get("type", ""),
            }
        )

    logger.warning(
        "Validation error [%s] %s %s — %d field(s) failed",
        getattr(request.state, "request_id", "-"),
        request.method,
        request.url.path,
        len(errors),
    )

    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content=error_response(error="VALIDATION_ERROR", detail=errors),
    )


async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """
    Catch-all handler for any exception not matched above.
    Logs the full traceback at ERROR level.
    In production, returns a generic message so internal details are not leaked.
    """
    logger.exception(
        "Unhandled exception [%s] %s %s",
        getattr(request.state, "request_id", "-"),
        request.method,
        request.url.path,
    )

    detail = str(exc) if settings.DEBUG else "An unexpected error occurred."

    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content=error_response(error="INTERNAL_SERVER_ERROR", detail=detail),
    )


# =============================================================================
# SECTION 4 — Application lifespan
# =============================================================================

@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """
    Manage application startup and shutdown via the modern asynccontextmanager
    lifespan pattern (preferred over deprecated on_event decorators in FastAPI
    0.93+).

    Everything before `yield` runs at startup.
    Everything after  `yield` runs at shutdown.
    """

    # ── STARTUP ───────────────────────────────────────────────────────────────
    logger.info("=" * 60)
    logger.info("Starting %s v%s [%s]", settings.APP_NAME, settings.APP_VERSION, settings.APP_ENV)
    logger.info("=" * 60)

    # Verify database connectivity — hard-fail the process if unreachable so
    # that the process supervisor (systemd / Kubernetes) can restart it.
    logger.info("Checking database connectivity …")
    try:
        db_info = await check_db_connection()
        logger.info(
            "Database connected  pool=%s  pg=%s",
            db_info["pool"]["pool_class"],
            db_info["postgres_version"].split(",")[0],   # first segment only
        )
    except RuntimeError as exc:
        logger.critical("STARTUP ABORTED — database unreachable: %s", exc)
        sys.exit(1)

    if settings.DEBUG:
        logger.debug("OpenAPI docs available at http://localhost:8000/docs")
        logger.debug("ReDoc available at       http://localhost:8000/redoc")

    logger.info("Application startup complete.")

    yield  # ← application is live and serving requests

    # ── SHUTDOWN ──────────────────────────────────────────────────────────────
    logger.info("Shutting down %s …", settings.APP_NAME)
    await dispose_engine()
    logger.info("Shutdown complete. Goodbye.")


# =============================================================================
# SECTION 5 — Application factory
# =============================================================================

def create_application() -> FastAPI:
    """
    Construct and configure the FastAPI application.

    Kept as a factory function (rather than module-level code) so that
    tests can call create_application() to get a fresh, isolated instance.
    """

    # ── OpenAPI metadata ──────────────────────────────────────────────────────
    # Disable interactive docs in production — they expose your schema and
    # consume server resources. Re-enable behind an auth proxy if needed.
    docs_url   = "/docs"   if not settings.is_production else None
    redoc_url  = "/redoc"  if not settings.is_production else None
    openapi_url = "/openapi.json" if not settings.is_production else None

    application = FastAPI(
        title=settings.APP_NAME,
        version=settings.APP_VERSION,
        description=(
            "Academic ERP System — REST API\n\n"
            "Modules: Student Admissions · Fee Management · Attendance · "
            "Timetable · Alumni & Passout\n\n"
            "All responses use a standard envelope:\n"
            "`{ success, message, data, pagination }` for success;\n"
            "`{ success, error, detail }` for errors."
        ),
        docs_url=docs_url,
        redoc_url=redoc_url,
        openapi_url=openapi_url,
        lifespan=lifespan,
        # Return validation errors in our envelope, not FastAPI's default format
        # (overridden by the exception handler registered below)
        generate_unique_id_function=lambda route: f"{route.tags[0]}-{route.name}"
        if route.tags
        else route.name,
    )

    # ── CORS ──────────────────────────────────────────────────────────────────
    # Origins are read from ALLOWED_ORIGINS in .env (comma-separated).
    # Production should list exact origins; development can use ["*"].
    allowed_origins = settings.get_allowed_origins()

    application.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins,
        allow_credentials=True,        # required for cookies / auth headers
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=[
            "Authorization",
            "Content-Type",
            "Accept",
            "X-Request-ID",
            "X-API-Key",
        ],
        expose_headers=[
            "X-Request-ID",
            "X-Process-Time",
            "Content-Disposition",     # needed for PDF download responses
        ],
        max_age=600,                   # preflight cache: 10 minutes
    )

    # ── Custom middleware ──────────────────────────────────────────────────────
    # Starlette applies middleware in reverse registration order, so
    # RequestTimingMiddleware (registered last) runs first on the way in.
    application.add_middleware(RequestTimingMiddleware)

    # ── Exception handlers ────────────────────────────────────────────────────
    # Registration order matters: most-specific first.
    application.add_exception_handler(ERPBaseException,         erp_exception_handler)      # type: ignore[arg-type]
    application.add_exception_handler(StarletteHTTPException,   http_exception_handler)     # type: ignore[arg-type]
    application.add_exception_handler(RequestValidationError,   validation_exception_handler) # type: ignore[arg-type]
    application.add_exception_handler(Exception,                unhandled_exception_handler)

    # ── Routers ───────────────────────────────────────────────────────────────
    # All routes live under /api/v1 so the base path can be
    # forwarded cleanly through Nginx without path rewriting.
    API_PREFIX = "/api/v1"

    application.include_router(health.router,           prefix=API_PREFIX)
    application.include_router(students_router.router,  prefix=API_PREFIX)
    application.include_router(documents_router.router, prefix=API_PREFIX)
    application.include_router(fee_router.router, prefix=API_PREFIX)
    application.include_router(attendance_router.router, prefix=API_PREFIX)
    application.include_router(faculty_router.router,   prefix=API_PREFIX)
    application.include_router(timetable_router.router, prefix=API_PREFIX)
    application.include_router(alumni_router.router, prefix=API_PREFIX)
    application.include_router(timetable_gen_router.router, prefix="/api/v1")
    # Future module routers are added here, e.g.:
    # application.include_router(fees.router,        prefix=API_PREFIX)
    # application.include_router(attendance.router,  prefix=API_PREFIX)
    # application.include_router(timetable.router,   prefix=API_PREFIX)
    # application.include_router(alumni.router,      prefix=API_PREFIX)

    # ── Root endpoint ─────────────────────────────────────────────────────────
    @application.get(
        "/",
        tags=["Root"],
        summary="API root",
        include_in_schema=False,    # hide from OpenAPI docs
    )
    async def root() -> dict:
        return {
            "success": True,
            "app": settings.APP_NAME,
            "version": settings.APP_VERSION,
            "environment": settings.APP_ENV,
            "docs": "/docs" if not settings.is_production else "disabled",
            "health": "/api/v1/health",
        }

    return application


# =============================================================================
# SECTION 6 — Application instance
# =============================================================================

# `app` is the ASGI callable used by Uvicorn / Gunicorn.
#
# Uvicorn dev:
#   uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
#
# Gunicorn production:
#   gunicorn app.main:app -k uvicorn.workers.UvicornWorker -w 4 --bind 0.0.0.0:8000
app: FastAPI = create_application()