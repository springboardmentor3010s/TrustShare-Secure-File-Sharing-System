from datetime import datetime
from typing import Any

from pydantic import BaseModel


class AuditLogItem(BaseModel):
    event_id: str
    action: str
    actor_id: str | None = None
    actor_email: str | None = None
    resource_type: str | None = None
    resource_id: str | None = None
    outcome: str
    ip_address: str | None = None
    user_agent: str | None = None
    details: dict[str, Any] = {}
    timestamp: str


class NotificationItem(BaseModel):
    id: str
    user_id: str
    category: str
    title: str
    message: str
    resource_type: str | None = None
    resource_id: str | None = None
    is_read: bool
    read_at: datetime | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class UnreadCountResponse(BaseModel):
    unread_count: int


class SecurityAlertItem(BaseModel):
    id: str
    rule_code: str
    title: str
    description: str
    severity: str
    status: str
    user_id: str | None = None
    user_email: str | None = None
    resource_type: str | None = None
    resource_id: str | None = None
    source_ip: str | None = None
    trigger_count: int
    acknowledged_by: str | None = None
    acknowledged_at: datetime | None = None
    resolved_at: datetime | None = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class SecurityAlertStatusUpdateRequest(BaseModel):
    status: str
