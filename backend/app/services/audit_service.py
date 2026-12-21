from datetime import datetime, timezone
from typing import Any

from app.database.mongodb import mongo_store


class AuditService:
    """Foundation for activity monitoring and audit logging backed by MongoDB."""

    def log_event(
        self,
        action: str,
        actor_id: str | None = None,
        actor_email: str | None = None,
        resource_type: str | None = None,
        resource_id: str | None = None,
        outcome: str = "SUCCESS",
        details: dict[str, Any] | None = None,
    ) -> None:
        mongo_store.record_event(
            {
                "action": action,
                "actor_id": actor_id,
                "actor_email": actor_email,
                "resource_type": resource_type,
                "resource_id": resource_id,
                "outcome": outcome,
                "details": details or {},
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
        )

    def get_user_recent_activity(self, actor_id: str, limit: int = 12) -> list[dict[str, Any]]:
        return mongo_store.get_recent_events(actor_id=actor_id, limit=limit)
