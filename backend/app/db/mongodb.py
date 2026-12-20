
"""Asynchronous MongoDB database integration."""

from pymongo import AsyncMongoClient
from pymongo.asynchronous.database import AsyncDatabase

from app.core.config import get_settings


settings = get_settings()


# MongoDB client managed during the application lifecycle.
_mongo_client: AsyncMongoClient | None = None


def get_mongo_client() -> AsyncMongoClient:
    """Create or return the asynchronous MongoDB client."""
    global _mongo_client

    if _mongo_client is None:
        _mongo_client = AsyncMongoClient(
            settings.mongodb_url,
            appname="TrustShare",
            maxPoolSize=10,
            minPoolSize=0,
            maxIdleTimeMS=60000,
            serverSelectionTimeoutMS=5000,
            connectTimeoutMS=5000,
            socketTimeoutMS=10000,
            waitQueueTimeoutMS=5000,
            tz_aware=True,
        )

    return _mongo_client


def get_mongo_database() -> AsyncDatabase:
    """Return the TrustShare MongoDB database."""
    return get_mongo_client()[settings.mongo_database]


async def check_mongodb_connection() -> bool:
    """Verify MongoDB connectivity using a ping command."""
    client = get_mongo_client()
    result = await client.admin.command("ping")
    return result.get("ok") == 1


async def close_mongodb_connection() -> None:
    """Close MongoDB connections during application shutdown."""
    global _mongo_client

    if _mongo_client is not None:
        await _mongo_client.close()
        _mongo_client = None
