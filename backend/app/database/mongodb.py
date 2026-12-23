from datetime import datetime, timezone
from threading import Lock
from typing import Any
from uuid import uuid4

from pymongo import ASCENDING, DESCENDING, MongoClient
from pymongo.collection import Collection
from pymongo.errors import PyMongoError

from app.core.config import get_settings
from app.core.logging import logger


class InMemoryAuditCollection:
    """Thread-safe append-only fallback used strictly when ALLOW_DEV_FALLBACKS=true without MongoDB."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._docs: list[dict[str, Any]] = []

    def insert_one(self, document: dict[str, Any]) -> None:
        with self._lock:
            self._docs.append(dict(document))
            if len(self._docs) > 10000:
                self._docs = self._docs[-10000:]

    def clear(self) -> None:
        with self._lock:
            self._docs.clear()

    def get_by_event_id(self, event_id: str) -> dict[str, Any] | None:
        with self._lock:
            for doc in reversed(self._docs):
                if doc.get("event_id") == event_id:
                    return dict(doc)
        return None

    def query(
        self,
        actor_id: str | None = None,
        action: str | None = None,
        resource_type: str | None = None,
        resource_id: str | None = None,
        outcome: str | None = None,
        start_date: str | None = None,
        end_date: str | None = None,
        skip: int = 0,
        limit: int = 25,
    ) -> tuple[list[dict[str, Any]], int]:
        with self._lock:
            matched = []
            for doc in reversed(self._docs):
                if actor_id and doc.get("actor_id") != actor_id:
                    continue
                if action and doc.get("action") != action:
                    continue
                if resource_type and doc.get("resource_type") != resource_type:
                    continue
                if resource_id and doc.get("resource_id") != resource_id:
                    continue
                if outcome and doc.get("outcome") != outcome:
                    continue
                ts = str(doc.get("timestamp", ""))
                if start_date and ts < start_date:
                    continue
                if end_date and ts > end_date:
                    continue
                matched.append(dict(doc))
            total = len(matched)
            return matched[skip : skip + limit], total

    def all_events(self, since_iso: str | None = None) -> list[dict[str, Any]]:
        with self._lock:
            if not since_iso:
                return [dict(d) for d in self._docs]
            return [dict(d) for d in self._docs if str(d.get("timestamp", "")) >= since_iso]


class MongoAuditStore:
    """Append-only MongoDB audit log store with structured indexes and TTL retention."""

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
            self._ensure_indexes()
            logger.info("Connected to MongoDB audit database.")
        except PyMongoError as exc:
            if settings.ALLOW_DEV_FALLBACKS:
                self._client = None
                self._using_fallback = True
                logger.warning("MongoDB unavailable; using dev fallback audit buffer: %s", exc)
            else:
                logger.error("MongoDB connection failed: %s", exc)
                raise

    def _ensure_indexes(self) -> None:
        if self._client is None:
            return
        settings = get_settings()
        col = self._client[settings.MONGODB_DB_NAME]["audit_events"]
        col.create_index([("event_id", ASCENDING)], unique=True)
        col.create_index([("timestamp", DESCENDING)])
        col.create_index([("actor_id", ASCENDING), ("timestamp", DESCENDING)])
        col.create_index([("resource_id", ASCENDING), ("timestamp", DESCENDING)])
        col.create_index([("action", ASCENDING), ("timestamp", DESCENDING)])
        col.create_index([("outcome", ASCENDING), ("timestamp", DESCENDING)])
        retention_seconds = max(1, settings.MONGODB_AUDIT_RETENTION_DAYS) * 86400
        col.create_index(
            [("created_at_dt", ASCENDING)],
            expireAfterSeconds=retention_seconds,
            name="idx_audit_ttl_retention",
        )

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

    def record_event(self, event_doc: dict[str, Any]) -> dict[str, Any]:
        now = datetime.now(timezone.utc)
        payload = {
            "event_id": event_doc.get("event_id") or str(uuid4()),
            **event_doc,
            "timestamp": event_doc.get("timestamp") or now.isoformat(),
        }
        mongo_payload = {**payload, "created_at_dt": now}
        try:
            col = self.get_collection()
            if isinstance(col, InMemoryAuditCollection):
                col.insert_one(payload)
            else:
                col.insert_one(mongo_payload)
        except PyMongoError as exc:
            settings = get_settings()
            if settings.ALLOW_DEV_FALLBACKS:
                self._fallback.insert_one(payload)
            else:
                logger.error("Failed to persist audit event to MongoDB: %s", exc)
        return payload

    def get_by_event_id(self, event_id: str) -> dict[str, Any] | None:
        try:
            col = self.get_collection()
            if isinstance(col, InMemoryAuditCollection):
                return col.get_by_event_id(event_id)
            doc = col.find_one({"event_id": event_id}, {"_id": 0, "created_at_dt": 0})
            return doc
        except PyMongoError:
            return None

    def query_events(
        self,
        actor_id: str | None = None,
        action: str | None = None,
        resource_type: str | None = None,
        resource_id: str | None = None,
        outcome: str | None = None,
        start_date: str | None = None,
        end_date: str | None = None,
        skip: int = 0,
        limit: int = 25,
    ) -> tuple[list[dict[str, Any]], int]:
        try:
            col = self.get_collection()
            if isinstance(col, InMemoryAuditCollection):
                return col.query(
                    actor_id=actor_id,
                    action=action,
                    resource_type=resource_type,
                    resource_id=resource_id,
                    outcome=outcome,
                    start_date=start_date,
                    end_date=end_date,
                    skip=skip,
                    limit=limit,
                )

            query: dict[str, Any] = {}
            if actor_id:
                query["actor_id"] = actor_id
            if action:
                query["action"] = action
            if resource_type:
                query["resource_type"] = resource_type
            if resource_id:
                query["resource_id"] = resource_id
            if outcome:
                query["outcome"] = outcome
            if start_date or end_date:
                ts_filter: dict[str, str] = {}
                if start_date:
                    ts_filter["$gte"] = start_date
                if end_date:
                    ts_filter["$lte"] = end_date
                query["timestamp"] = ts_filter

            total = col.count_documents(query)
            cursor = (
                col.find(query, {"_id": 0, "created_at_dt": 0})
                .sort("timestamp", DESCENDING)
                .skip(skip)
                .limit(limit)
            )
            return list(cursor), int(total)
        except PyMongoError:
            return [], 0

    def get_recent_events(self, actor_id: str | None = None, limit: int = 20) -> list[dict[str, Any]]:
        items, _ = self.query_events(actor_id=actor_id, skip=0, limit=limit)
        return items

    def aggregate_counts_by_action(self, since_iso: str | None = None) -> dict[str, int]:
        try:
            col = self.get_collection()
            if isinstance(col, InMemoryAuditCollection):
                counts: dict[str, int] = {}
                for d in col.all_events(since_iso=since_iso):
                    key = str(d.get("action", "UNKNOWN"))
                    counts[key] = counts.get(key, 0) + 1
                return counts

            pipeline: list[dict[str, Any]] = []
            if since_iso:
                pipeline.append({"$match": {"timestamp": {"$gte": since_iso}}})
            pipeline.append({"$group": {"_id": "$action", "count": {"$sum": 1}}})
            return {row["_id"]: int(row["count"]) for row in col.aggregate(pipeline) if row.get("_id")}
        except PyMongoError:
            return {}

    def aggregate_daily_actions(self, actions: list[str], since_iso: str) -> list[dict[str, Any]]:
        """Aggregate event counts per UTC day for the requested action types."""
        try:
            col = self.get_collection()
            buckets: dict[str, dict[str, int]] = {}
            if isinstance(col, InMemoryAuditCollection):
                for d in col.all_events(since_iso=since_iso):
                    act = str(d.get("action", ""))
                    if act not in actions:
                        continue
                    day = str(d.get("timestamp", ""))[:10]
                    if len(day) == 10:
                        buckets.setdefault(day, {})
                        buckets[day][act] = buckets[day].get(act, 0) + 1
                return [
                    {"date": day, **counts}
                    for day, counts in sorted(buckets.items())
                ]

            pipeline = [
                {"$match": {"action": {"$in": actions}, "timestamp": {"$gte": since_iso}}},
                {
                    "$group": {
                        "_id": {
                            "date": {"$substrCP": ["$timestamp", 0, 10]},
                            "action": "$action",
                        },
                        "count": {"$sum": 1},
                    }
                },
            ]
            for row in col.aggregate(pipeline):
                day = row["_id"]["date"]
                act = row["_id"]["action"]
                buckets.setdefault(day, {})
                buckets[day][act] = int(row["count"])
            return [{"date": day, **counts} for day, counts in sorted(buckets.items())]
        except PyMongoError:
            return []

    def aggregate_top_files(self, action: str = "FILE_DOWNLOADED", limit: int = 5) -> list[dict[str, Any]]:
        try:
            col = self.get_collection()
            if isinstance(col, InMemoryAuditCollection):
                counts: dict[str, dict[str, Any]] = {}
                for d in col.all_events():
                    if d.get("action") != action or not d.get("resource_id"):
                        continue
                    fid = str(d["resource_id"])
                    entry = counts.setdefault(
                        fid,
                        {
                            "file_id": fid,
                            "filename": str((d.get("details") or {}).get("filename", "Unknown")),
                            "count": 0,
                        },
                    )
                    entry["count"] += 1
                return sorted(counts.values(), key=lambda x: x["count"], reverse=True)[:limit]

            pipeline = [
                {"$match": {"action": action, "resource_id": {"$ne": None}}},
                {
                    "$group": {
                        "_id": "$resource_id",
                        "filename": {"$last": "$details.filename"},
                        "count": {"$sum": 1},
                    }
                },
                {"$sort": {"count": -1}},
                {"$limit": limit},
            ]
            return [
                {
                    "file_id": str(row["_id"]),
                    "filename": str(row.get("filename") or "Unknown"),
                    "count": int(row["count"]),
                }
                for row in col.aggregate(pipeline)
            ]
        except PyMongoError:
            return []

    def reset_fallback_for_tests(self) -> None:
        self._fallback.clear()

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
