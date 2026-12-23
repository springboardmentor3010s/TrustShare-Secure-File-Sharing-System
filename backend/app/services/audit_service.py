from typing import Any

from app.services.activity_service import ActivityService


class AuditService:
    """Backwards-compatible facade delegating structured audit logging to ActivityService."""

    def __init__(self, activity_service: ActivityService | None = None) -> None:
        self.activity = activity_service or ActivityService()

    def log_event(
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
        return self.activity.record(
            action=action,
            actor_id=actor_id,
            actor_email=actor_email,
            resource_type=resource_type,
            resource_id=resource_id,
            outcome=outcome,
            ip_address=ip_address,
            user_agent=user_agent,
            details=details,
        )

    def get_user_recent_activity(self, actor_id: str, limit: int = 12) -> list[dict[str, Any]]:
        return self.activity.get_user_recent_activity(actor_id=actor_id, limit=limit)
