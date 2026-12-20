
"""Centralized database lifecycle management for TrustShare."""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.db.postgres import (
    check_postgres_connection,
    close_postgres_connection,
)
from app.db.mongodb import (
    check_mongodb_connection,
    close_mongodb_connection,
)
from app.db.redis import (
    check_redis_connection,
    close_redis_connection,
)


logger = logging.getLogger("uvicorn.error")


async def initialize_databases() -> None:
    """Initialize and verify all required database services."""

    logger.info("Initializing TrustShare database services...")

    checks = (
        ("PostgreSQL", check_postgres_connection),
        ("MongoDB", check_mongodb_connection),
        ("Redis", check_redis_connection),
    )

    for name, check_connection in checks:
        try:
            connected = await check_connection()

            if not connected:
                raise RuntimeError("Connectivity check failed")

            logger.info("%s connectivity: PASSED", name)

        except Exception as exc:
            logger.error(
                "%s initialization failed (%s)",
                name,
                type(exc).__name__,
            )
            raise RuntimeError(
                f"{name} initialization failed"
            ) from None

    logger.info("All database services initialized successfully")


async def shutdown_databases() -> None:
    """Safely release all database connections."""

    logger.info("Closing TrustShare database connections...")

    connections = (
        ("Redis", close_redis_connection),
        ("MongoDB", close_mongodb_connection),
        ("PostgreSQL", close_postgres_connection),
    )

    cleanup_failed = False

    for name, close_connection in connections:
        try:
            await close_connection()
            logger.info("%s connection cleanup: PASSED", name)

        except Exception as exc:
            cleanup_failed = True
            logger.error(
                "%s connection cleanup failed (%s)",
                name,
                type(exc).__name__,
            )

    if cleanup_failed:
        logger.warning("Database cleanup completed with errors")
    else:
        logger.info("All database connections closed successfully")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage database resources throughout the FastAPI lifecycle."""

    app.state.databases_ready = False

    try:
        await initialize_databases()

        app.state.databases_ready = True
        logger.info("TrustShare database lifecycle startup: PASSED")

        yield

    finally:
        app.state.databases_ready = False

        await shutdown_databases()

        logger.info("TrustShare database lifecycle shutdown finished")
