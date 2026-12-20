
"""Live database health-check service for TrustShare."""

import asyncio
import logging
from collections.abc import Awaitable, Callable
from typing import Literal

from app.db.postgres import check_postgres_connection
from app.db.mongodb import check_mongodb_connection
from app.db.redis import check_redis_connection


logger = logging.getLogger("uvicorn.error")


# Maximum waiting time for an individual connectivity check.
HEALTH_CHECK_TIMEOUT = 8.0


DatabaseStatus = Literal["connected", "unavailable"]


async def check_database(
    name: str,
    check_connection: Callable[[], Awaitable[bool]],
) -> DatabaseStatus:
    """Safely check an individual database connection."""

    try:
        connected = await asyncio.wait_for(
            check_connection(),
            timeout=HEALTH_CHECK_TIMEOUT,
        )

        if connected:
            return "connected"

        logger.warning("%s health check returned false", name)

        return "unavailable"

    except TimeoutError:
        logger.warning("%s health check timed out", name)

        return "unavailable"

    except Exception as exc:
        logger.warning(
            "%s health check failed (%s)",
            name,
            type(exc).__name__,
        )

        return "unavailable"


async def get_database_health() -> dict[str, DatabaseStatus]:
    """Check all required databases concurrently."""

    postgres_status, mongodb_status, redis_status = (
        await asyncio.gather(
            check_database(
                "PostgreSQL",
                check_postgres_connection,
            ),
            check_database(
                "MongoDB",
                check_mongodb_connection,
            ),
            check_database(
                "Redis",
                check_redis_connection,
            ),
        )
    )

    return {
        "postgresql": postgres_status,
        "mongodb": mongodb_status,
        "redis": redis_status,
    }
