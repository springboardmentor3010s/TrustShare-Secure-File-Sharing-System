from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from app.database.mongodb import mongo_store

# Never persist secrets, credentials, raw tokens, keys, or decrypted content in activity/audit logs
SENSITIVE_KEYS = {
    "password",
    "password_hash",
    "plain_password",
    "current_password",
    "new_password",
    "token",
    "access_token",
    "refresh_token",
    "share_token",
    "authorization",
    "secret",
    "jwt",
    "dek",
    "key",
    "wrapped_encryption_key",
    "master_key",
    "content",
    "plaintext",
}


def sanitize_metadata(data: dict[str, Any] | None) -> dict[str, Any]:
    if not data:
        return {}
    cleaned: dict[str, Any] = {}
    for k, v in data.items():
        if any(s in str(k).lower() for s in SENSITIVE_KEYS):
            cleaned[k] = "[REDACTED]"
        elif isinstance(v, dict):
            cleaned[k] = sanitize_metadata(v)
        else:
            cleaned[k] = v
    return cleaned


class ActivityService:
    """
    Centralized append-only activity & audit logging service.
    Records structured user, file, sharing, security, and administrative events to MongoDB.
    """

    def record(
        self,
        action: str,
        actor_id: str | None = None,
        actor_email: str | None = None,
        resource_type: str | None = None,
        resource_id: str | None = None,
        outcome: str = "SUCCESS",
        ip_address: str | None = None,
        user_agent: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        event_doc = {
            "event_id": str(uuid4()),
            "action": action,
            "actor_id": actor_id,
            "actor_email": actor_email,
            "resource_type": resource_type,
            "resource_id": resource_id,
            "outcome": outcome,
            "ip_address": ip_address,
            "user_agent": (user_agent or "")[:250] if user_agent else None,
            "details": sanitize_metadata(details),
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        return mongo_store.record_event(event_doc)

    def get_event_by_id(self, event_id: str) -> dict[str, Any] | None:
        return mongo_store.get_by_event_id(event_id)

    def query_events(
        self,
        actor_id: str | None = None,
        action: str | None = None,
        resource_type: str | None = None,
        resource_id: str | None = None,
        outcome: str | None = None,
        start_date: str | None = None,
        end_date: str | None = None,
        page: int = 1,
        page_size: int = 25,
    ) -> tuple[list[dict[str, Any]], int]:
        skip = (page - 1) * page_size
        return mongo_store.query_events(
            actor_id=actor_id,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            outcome=outcome,
            start_date=start_date,
            end_date=end_date,
            skip=skip,
            limit=page_size,
        )

    def get_user_recent_activity(self, actor_id: str, limit: int = 12) -> list[dict[str, Any]]:
        return mongo_store.get_recent_events(actor_id=actor_id, limit=limit)
