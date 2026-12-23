import math

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.database.postgres import get_db
from app.models.user import User
from app.schemas.common import MessageResponse, PaginatedMeta, PaginatedResponse
from app.schemas.monitoring import NotificationItem, UnreadCountResponse
from app.services.notification_service import NotificationService

router = APIRouter(prefix="/notifications", tags=["Notifications"])


@router.get("/", response_model=PaginatedResponse[NotificationItem])
def list_notifications(
    unread_only: bool = Query(default=False),
    category: str | None = Query(default=None, max_length=40),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaginatedResponse[NotificationItem]:
    items, total = NotificationService(db).list_notifications(
        user_id=current_user.id,
        unread_only=unread_only,
        category=category,
        page=page,
        page_size=page_size,
    )
    total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1
    return PaginatedResponse[NotificationItem](
        items=[NotificationItem.model_validate(i) for i in items],
        meta=PaginatedMeta(page=page, page_size=page_size, total=total, total_pages=total_pages),
    )


@router.get("/unread-count", response_model=UnreadCountResponse)
def get_unread_count(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UnreadCountResponse:
    count = NotificationService(db).unread_count(current_user.id)
    return UnreadCountResponse(unread_count=count)


@router.patch("/read-all", response_model=MessageResponse)
def mark_all_notifications_read(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    updated = NotificationService(db).mark_all_read(current_user.id)
    return MessageResponse(message=f"Marked {updated} notification(s) as read.")


@router.patch("/{notification_id}/read", response_model=NotificationItem)
def mark_notification_read(
    notification_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> NotificationItem:
    notif = NotificationService(db).mark_as_read(current_user.id, notification_id)
    return NotificationItem.model_validate(notif)
