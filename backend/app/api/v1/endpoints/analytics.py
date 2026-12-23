from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.constants import ADMIN_ROLES
from app.core.dependencies import get_current_user, require_admin
from app.database.postgres import get_db
from app.models.user import User
from app.services.analytics_service import AnalyticsService

router = APIRouter(prefix="/analytics", tags=["Analytics"])


@router.get("/user")
def get_user_analytics(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return AnalyticsService(db).get_user_analytics(current_user)


@router.get("/files")
def get_file_analytics(
    days: int = Query(default=14, ge=1, le=90),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    is_admin = current_user.role.name in ADMIN_ROLES
    return AnalyticsService(db).get_file_analytics(current_user, is_admin=is_admin, days=days)


@router.get("/security")
def get_security_analytics(
    days: int = Query(default=14, ge=1, le=90),
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    return AnalyticsService(db).get_security_analytics(days=days)


@router.get("/admin")
def get_admin_analytics(
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    return AnalyticsService(db).get_admin_analytics()


@router.get("/storage")
def get_storage_analytics(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    is_admin = current_user.role.name in ADMIN_ROLES
    return AnalyticsService(db).get_storage_analytics(current_user, is_admin=is_admin)
