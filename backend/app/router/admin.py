import os
from pathlib import Path

from dotenv import dotenv_values
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import desc, func
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependency import get_current_user
from app.models import ActivityLog, Files, Users

router = APIRouter(prefix="/admin", tags=["admin"])


def require_admin(
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    env_values = dotenv_values(Path(__file__).parents[1] / ".env")
    allowed_emails = {
        email.strip().lower()
        for email in (os.getenv("ADMIN_EMAILS") or env_values.get("ADMIN_EMAILS") or "").split(",")
        if email.strip()
    }
    if current_user.email.lower() in allowed_emails and current_user.role != 1:
        current_user.role = 1
        db.add(current_user)
        db.commit()
    if current_user.role != 1:
        raise HTTPException(status_code=403, detail="Admin access required")
    return current_user


@router.get("/dashboard")
def dashboard(db: Session = Depends(get_db), _admin=Depends(require_admin)):
    return {
        "total_users": db.query(func.count(Users.id)).scalar() or 0,
        "total_files": db.query(func.count(Files.id)).scalar() or 0,
        "total_storage_bytes": db.query(func.coalesce(func.sum(Files.size), 0)).scalar() or 0,
        "total_activities": db.query(func.count(ActivityLog.id)).scalar() or 0,
    }


@router.get("/users")
def list_users(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
    _admin=Depends(require_admin),
):
    total = db.query(func.count(Users.id)).scalar() or 0
    records = (
        db.query(Users)
        .order_by(Users.id.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )
    return {
        "total": total,
        "items": [
            {
                "id": user.id,
                "username": user.username,
                "email": user.email,
                "role": user.role,
                "mfa": user.mfa,
                "oauth": user.oauth,
            }
            for user in records
        ],
    }


@router.get("/activity")
def list_activity(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
    _admin=Depends(require_admin),
):
    total = db.query(func.count(ActivityLog.id)).scalar() or 0
    records = (
        db.query(ActivityLog, Users.username)
        .outerjoin(Users, Users.id == ActivityLog.user_id)
        .order_by(desc(ActivityLog.created_at), desc(ActivityLog.id))
        .offset(skip)
        .limit(limit)
        .all()
    )
    return {
        "total": total,
        "items": [
            {
                "id": activity.id,
                "user_id": activity.user_id,
                "username": username or "Deleted user",
                "action": activity.action,
                "details": activity.details,
                "created_at": activity.created_at,
            }
            for activity, username in records
        ],
    }
