
"""Asynchronous Redis database integration."""

from redis.asyncio import Redis

from app.core.config import get_settings


settings = get_settings()


# Redis client managed during the application lifecycle.
_redis_client: Redis | None = None


def get_redis_client() -> Redis:
    """Create or return the asynchronous Redis client."""
    global _redis_client

    if _redis_client is None:
        _redis_client = Redis.from_url(
            settings.redis_url,
            decode_responses=True,
            max_connections=10,
            socket_connect_timeout=5,
            socket_timeout=5,
            socket_keepalive=True,
            health_check_interval=30,
        )

    return _redis_client


async def check_redis_connection() -> bool:
    """Verify Redis connectivity using a ping command."""
    client = get_redis_client()
    return bool(await client.ping())


async def close_redis_connection() -> None:
    """Close Redis connections during application shutdown."""
    global _redis_client

    if _redis_client is not None:
        await _redis_client.aclose()
        _redis_client = None
