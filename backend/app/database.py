"""
app/database.py
~~~~~~~~~~~~~~~
Async SQLAlchemy engine, session factory, declarative base, and
per-request session dependency.

Architecture
────────────
  create_async_engine()          — one engine, one pool, shared for app lifetime
  async_sessionmaker()           — session factory bound to the engine
  get_db()                       — FastAPI dependency: yields a session per request,
                                   commits on success, rolls back on exception
  Base                           — SQLAlchemy declarative base; all ORM models
                                   must inherit from this
  check_db_connection()          — called at startup to fail fast if DB is unreachable
"""

import logging
from contextlib import asynccontextmanager
from typing import AsyncGenerator

from sqlalchemy import event, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import (
    AsyncConnection,
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase, declared_attr
from sqlalchemy.pool import NullPool, AsyncAdaptedQueuePool

from app.core.config import settings

logger = logging.getLogger(__name__)


# =============================================================================
# Declarative base
# =============================================================================

class Base(DeclarativeBase):
    """
    All ORM models inherit from this class.

    Provides:
    - Auto-generated __tablename__ from the class name
      (override per model when needed)
    - Shared metadata object
    """

    @declared_attr.directive
    @classmethod
    def __tablename__(cls) -> str:
        """
        Convert CamelCase class name to snake_case table name.
        e.g.  StudentDocument  →  student_document
        Override by defining __tablename__ explicitly in the model class.
        """
        import re
        name = re.sub(r"(?<!^)(?=[A-Z])", "_", cls.__name__).lower()
        return name


# =============================================================================
# Engine creation
# =============================================================================

def _build_engine() -> AsyncEngine:
    """
    Create the async SQLAlchemy engine with a tuned connection pool.

    Pool strategy
    ─────────────
    - Development: NullPool  — no pooling; each connection is opened and closed
      immediately. Avoids stale-connection issues during rapid restarts.
    - Production:  AsyncAdaptedQueuePool  — maintains a pool of persistent
      connections for throughput.  Sized by DB_POOL_SIZE + DB_MAX_OVERFLOW.

    asyncpg connect_args
    ─────────────────────
    server_settings:
      application_name — identifies this app in pg_stat_activity
      jit              — disabled; JIT warm-up latency outweighs benefit for
                         OLTP workloads typical in ERP systems
    """
    connect_args = {
        "server_settings": {
            "application_name": settings.APP_NAME,
            "jit": "off",
        },
        "command_timeout": 60,         # cancel query if it runs > 60 s
        "statement_cache_size": 100,   # asyncpg prepared-statement cache
    }

    common_kwargs = dict(
        echo=settings.DEBUG,           # log all SQL when DEBUG=true
        echo_pool=settings.DEBUG,      # log pool events
        connect_args=connect_args,
        pool_pre_ping=settings.DB_POOL_PRE_PING,
    )

    if settings.is_development:
        # NullPool: straightforward for local dev / pytest
        logger.info("Database pool: NullPool (development mode)")
        return create_async_engine(
            settings.DATABASE_URL,
            poolclass=NullPool,
            **common_kwargs,
        )

    # Production / staging: use the queue pool
    logger.info(
        "Database pool: AsyncAdaptedQueuePool "
        "(size=%d, max_overflow=%d, timeout=%ds, recycle=%ds)",
        settings.DB_POOL_SIZE,
        settings.DB_MAX_OVERFLOW,
        settings.DB_POOL_TIMEOUT,
        settings.DB_POOL_RECYCLE,
    )
    return create_async_engine(
        settings.DATABASE_URL,
        poolclass=AsyncAdaptedQueuePool,
        pool_size=settings.DB_POOL_SIZE,
        max_overflow=settings.DB_MAX_OVERFLOW,
        pool_timeout=settings.DB_POOL_TIMEOUT,
        pool_recycle=settings.DB_POOL_RECYCLE,
        **common_kwargs,
    )


# Module-level engine — created once at import time
engine: AsyncEngine = _build_engine()


# =============================================================================
# Session factory
# =============================================================================

AsyncSessionLocal: async_sessionmaker[AsyncSession] = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,    # objects remain accessible after commit
    autocommit=False,
    autoflush=False,           # explicit flush gives us control over timing
)


# =============================================================================
# FastAPI dependency — one session per HTTP request
# =============================================================================

async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """
    FastAPI dependency that provides an async database session.

    Usage in a router
    ─────────────────
        from sqlalchemy.ext.asyncio import AsyncSession
        from fastapi import Depends
        from app.database import get_db

        @router.get("/students")
        async def list_students(db: AsyncSession = Depends(get_db)):
            result = await db.execute(select(Student))
            return result.scalars().all()

    Transaction behaviour
    ─────────────────────
    - BEGIN is implicit when the first statement is issued.
    - On normal completion: COMMIT.
    - On any exception:     ROLLBACK + re-raise (FastAPI returns 500).
    - Session is always closed (returned to pool) in the finally block.
    """
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except SQLAlchemyError as exc:
            await session.rollback()
            logger.error("Database error — transaction rolled back: %s", exc)
            raise
        except Exception as exc:
            await session.rollback()
            logger.error("Unexpected error — transaction rolled back: %s", exc)
            raise
        finally:
            await session.close()


# =============================================================================
# Context-manager session (for use outside a request — Celery tasks, scripts)
# =============================================================================

@asynccontextmanager
async def get_db_context() -> AsyncGenerator[AsyncSession, None]:
    """
    Async context manager for database access outside the request lifecycle.

    Usage in Celery tasks or standalone scripts
    ───────────────────────────────────────────
        from app.database import get_db_context

        async def some_celery_task():
            async with get_db_context() as db:
                result = await db.execute(...)
                await db.commit()
    """
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except SQLAlchemyError as exc:
            await session.rollback()
            logger.error("DB context error — rolled back: %s", exc)
            raise
        finally:
            await session.close()


# =============================================================================
# Startup / shutdown helpers
# =============================================================================

async def check_db_connection() -> dict:
    """
    Verify the database is reachable and return version information.
    Called during FastAPI startup — raises RuntimeError on failure so the
    application refuses to start with a broken database connection.

    Returns
    ───────
    dict with keys: status, postgres_version, pool_status
    """
    try:
        async with engine.connect() as conn:
            result = await conn.execute(text("SELECT version()"))
            row = result.fetchone()
            pg_version = row[0] if row else "unknown"

        pool_status = {
            "pool_class": type(engine.pool).__name__,
        }
        # Queue pool exposes size info; NullPool does not
        if hasattr(engine.pool, "size"):
            pool_status.update(
                {
                    "pool_size": engine.pool.size(),
                    "checked_in": engine.pool.checkedin(),
                    "checked_out": engine.pool.checkedout(),
                    "overflow": engine.pool.overflow(),
                }
            )

        logger.info("Database connection OK — %s", pg_version)
        return {
            "status": "connected",
            "postgres_version": pg_version,
            "pool": pool_status,
        }

    except Exception as exc:
        logger.critical("Database connection FAILED: %s", exc)
        raise RuntimeError(f"Cannot connect to database: {exc}") from exc


async def dispose_engine() -> None:
    """
    Gracefully close all pool connections.
    Called during FastAPI shutdown lifespan event.
    """
    logger.info("Disposing database connection pool …")
    await engine.dispose()
    logger.info("Database pool disposed.")