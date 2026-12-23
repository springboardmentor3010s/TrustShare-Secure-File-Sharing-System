import math

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.constants import ADMIN_ROLES
from app.core.dependencies import get_current_user
from app.core.exceptions import AuthorizationError, ResourceNotFoundError
from app.database.postgres import get_db
from app.models.user import User
from app.repositories.file_repository import FileRepository
from app.schemas.common import PaginatedMeta, PaginatedResponse
from app.schemas.monitoring import AuditLogItem
from app.services.activity_service import ActivityService

router = APIRouter(prefix="/audit-logs", tags=["Audit Logs & Activity"])


def _to_item(doc: dict) -> AuditLogItem:
    return AuditLogItem(
        event_id=doc.get("event_id", ""),
        action=doc.get("action", ""),
        actor_id=doc.get("actor_id"),
        actor_email=doc.get("actor_email"),
        resource_type=doc.get("resource_type"),
        resource_id=doc.get("resource_id"),
        outcome=doc.get("outcome", "SUCCESS"),
        ip_address=doc.get("ip_address"),
        user_agent=doc.get("user_agent"),
        details=doc.get("details") or {},
        timestamp=doc.get("timestamp", ""),
    )


@router.get("/", response_model=PaginatedResponse[AuditLogItem])
def list_audit_logs(
    action: str | None = Query(default=None, max_length=100),
    actor_id: str | None = Query(default=None, max_length=64),
    resource_type: str | None = Query(default=None, max_length=64),
    resource_id: str | None = Query(default=None, max_length=64),
    outcome: str | None = Query(default=None, max_length=32),
    start_date: str | None = Query(default=None, max_length=64),
    end_date: str | None = Query(default=None, max_length=64),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    current_user: User = Depends(get_current_user),
) -> PaginatedResponse[AuditLogItem]:
    """Append-only audit log query. Admins view organization-wide logs; standard users view only their own."""
    is_admin = current_user.role.name in ADMIN_ROLES
    effective_actor = actor_id if is_admin else current_user.id

    events, total = ActivityService().query_events(
        actor_id=effective_actor,
        action=action or None,
        resource_type=resource_type or None,
        resource_id=resource_id or None,
        outcome=outcome or None,
        start_date=start_date or None,
        end_date=end_date or None,
        page=page,
        page_size=page_size,
    )
    total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1
    return PaginatedResponse[AuditLogItem](
        items=[_to_item(e) for e in events],
        meta=PaginatedMeta(page=page, page_size=page_size, total=total, total_pages=total_pages),
    )


@router.get("/user/{user_id}", response_model=PaginatedResponse[AuditLogItem])
def list_user_audit_logs(
    user_id: str,
    action: str | None = Query(default=None, max_length=100),
    outcome: str | None = Query(default=None, max_length=32),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    current_user: User = Depends(get_current_user),
) -> PaginatedResponse[AuditLogItem]:
    is_admin = current_user.role.name in ADMIN_ROLES
    if not is_admin and user_id != current_user.id:
        raise AuthorizationError("You do not have permission to view another user's activity history.")

    events, total = ActivityService().query_events(
        actor_id=user_id,
        action=action or None,
        outcome=outcome or None,
        page=page,
        page_size=page_size,
    )
    total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1
    return PaginatedResponse[AuditLogItem](
        items=[_to_item(e) for e in events],
        meta=PaginatedMeta(page=page, page_size=page_size, total=total, total_pages=total_pages),
    )


@router.get("/file/{file_id}", response_model=PaginatedResponse[AuditLogItem])
def list_file_audit_logs(
    file_id: str,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaginatedResponse[AuditLogItem]:
    is_admin = current_user.role.name in ADMIN_ROLES
    file_obj = FileRepository(db).get_by_id(file_id)
    if not file_obj:
        raise ResourceNotFoundError("File not found.")
    if not is_admin and file_obj.owner_id != current_user.id:
        raise AuthorizationError("Only the file owner or an administrator can view file audit logs.")

    events, total = ActivityService().query_events(
        resource_id=file_id,
        page=page,
        page_size=page_size,
    )
    total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1
    return PaginatedResponse[AuditLogItem](
        items=[_to_item(e) for e in events],
        meta=PaginatedMeta(page=page, page_size=page_size, total=total, total_pages=total_pages),
    )


@router.get("/{event_id}", response_model=AuditLogItem)
def get_audit_log(
    event_id: str,
    current_user: User = Depends(get_current_user),
) -> AuditLogItem:
    event = ActivityService().get_event_by_id(event_id)
    if not event:
        raise ResourceNotFoundError("Audit log event not found.")
    is_admin = current_user.role.name in ADMIN_ROLES
    if not is_admin and event.get("actor_id") != current_user.id:
        raise AuthorizationError("You do not have permission to view this audit log event.")
    return _to_item(event)
