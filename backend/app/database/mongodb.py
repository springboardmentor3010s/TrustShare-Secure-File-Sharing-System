from datetime import datetime, timezone
from threading import Lock
from typing import Any

from pymongo import MongoClient
from pymongo.collection import Collection
from pymongo.errors import PyMongoError

from app.core.config import get_settings
from app.core.logging import logger


class InMemoryAuditCollection:
    """Thread-safe fallback used strictly when ALLOW_DEV_FALLBACKS=true in local dev without MongoDB."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._docs: list[dict[str, Any]] = []

    def insert_one(self, document: dict[str, Any]) -> None:
        with self._lock:
            self._docs.append(dict(document))
            if len(self._docs) > 2000:
                self._docs = self._docs[-2000:]

    def find_recent(self, actor_id: str | None = None, limit: int = 25) -> list[dict[str, Any]]:
        with self._lock:
            items = self._docs
            if actor_id:
                items = [d for d in items if d.get("actor_id") == actor_id]
            return list(reversed(items[-limit:]))


class MongoAuditStore:
    def __init__(self) -> None:
        self._client: MongoClient | None = None
        self._fallback = InMemoryAuditCollection()
        self._using_fallback = False

    def connect(self) -> None:
        settings = get_settings()
        try:
            client = MongoClient(
                settings.MONGODB_URL,
                serverSelectionTimeoutMS=2000,
                connectTimeoutMS=2000,
            )
            client.admin.command("ping")
            self._client = client
            self._using_fallback = False
            logger.info("Connected to MongoDB audit database.")
        except PyMongoError as exc:
            if settings.ALLOW_DEV_FALLBACKS:
                self._client = None
                self._using_fallback = True
                logger.warning("MongoDB unavailable; using dev fallback audit buffer: %s", exc)
            else:
                logger.error("MongoDB connection failed: %s", exc)
                raise

    def close(self) -> None:
        if self._client is not None:
            self._client.close()
            self._client = None

    def get_collection(self) -> Collection | InMemoryAuditCollection:
        settings = get_settings()
        if self._client is None and not self._using_fallback:
            self.connect()
        if self._client is not None:
            return self._client[settings.MONGODB_DB_NAME]["audit_events"]
        return self._fallback

    def record_event(self, event_doc: dict[str, Any]) -> None:
        payload = {
            **event_doc,
            "timestamp": event_doc.get("timestamp") or datetime.now(timezone.utc).isoformat(),
        }
        try:
            col = self.get_collection()
            col.insert_one(payload)
        except PyMongoError as exc:
            settings = get_settings()
            if settings.ALLOW_DEV_FALLBACKS:
                self._fallback.insert_one(payload)
            else:
                logger.error("Failed to persist audit event to MongoDB: %s", exc)

    def get_recent_events(self, actor_id: str | None = None, limit: int = 20) -> list[dict[str, Any]]:
        try:
            col = self.get_collection()
            if isinstance(col, InMemoryAuditCollection):
                return col.find_recent(actor_id=actor_id, limit=limit)
            query: dict[str, Any] = {"actor_id": actor_id} if actor_id else {}
            cursor = col.find(query, {"_id": 0}).sort("timestamp", -1).limit(limit)
            return list(cursor)
        except PyMongoError:
            return []

    def check_health(self) -> dict[str, str]:
        if self._client is not None:
            try:
                self._client.admin.command("ping")
                return {"status": "connected", "mode": "mongodb"}
            except PyMongoError:
                return {"status": "degraded", "mode": "mongodb"}
        if self._using_fallback:
            return {"status": "fallback", "mode": "memory"}
        return {"status": "disconnected", "mode": "mongodb"}


mongo_store = MongoAuditStore()
