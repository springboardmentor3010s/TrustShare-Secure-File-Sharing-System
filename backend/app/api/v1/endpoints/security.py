import math

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app.core.dependencies import require_admin
from app.database.postgres import get_db
from app.models.user import User
from app.schemas.common import PaginatedMeta, PaginatedResponse
from app.schemas.monitoring import SecurityAlertItem, SecurityAlertStatusUpdateRequest
from app.services.security_alert_service import SecurityAlertService
from app.utils.file_validation import extract_client_meta

router = APIRouter(prefix="/security", tags=["Security Alerts"])


@router.get("/alerts", response_model=PaginatedResponse[SecurityAlertItem])
def list_security_alerts(
    status: str | None = Query(default=None, max_length=32),
    severity: str | None = Query(default=None, max_length=32),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> PaginatedResponse[SecurityAlertItem]:
    items, total = SecurityAlertService(db).list_alerts(
        status=status,
        severity=severity,
        page=page,
        page_size=page_size,
    )
    total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1
    return PaginatedResponse[SecurityAlertItem](
        items=[SecurityAlertItem.model_validate(i) for i in items],
        meta=PaginatedMeta(page=page, page_size=page_size, total=total, total_pages=total_pages),
    )


@router.get("/alerts/{alert_id}", response_model=SecurityAlertItem)
def get_security_alert(
    alert_id: str,
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> SecurityAlertItem:
    alert = SecurityAlertService(db).get_alert(alert_id)
    return SecurityAlertItem.model_validate(alert)


@router.patch("/alerts/{alert_id}/status", response_model=SecurityAlertItem)
def update_security_alert_status(
    alert_id: str,
    payload: SecurityAlertStatusUpdateRequest,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> SecurityAlertItem:
    ip, _ua = extract_client_meta(request)
    alert = SecurityAlertService(db).update_alert_status(alert_id, payload.status, admin, ip_address=ip)
    return SecurityAlertItem.model_validate(alert)


@router.post("/alerts/{alert_id}/acknowledge", response_model=SecurityAlertItem)
def acknowledge_security_alert(
    alert_id: str,
    request: Request,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> SecurityAlertItem:
    ip, _ua = extract_client_meta(request)
    alert = SecurityAlertService(db).update_alert_status(alert_id, "ACKNOWLEDGED", admin, ip_address=ip)
    return SecurityAlertItem.model_validate(alert)
