
from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from sqlalchemy import desc, func

from database import get_db
from models import (
    User,
    ActivityLog,
    SecurityEvent,
    ShareAccess,
    Share,
    File
)
from dependencies import require_roles
from schemas import UserResponse
from datetime import datetime

router = APIRouter(
    prefix="/api/admin",
    tags=["Administration"]
)


# --------------------------------------------------
# DATE FILTER HELPER
# --------------------------------------------------

def apply_date_filters(query, column, start_date, end_date):

    if start_date:
        start_datetime = datetime.combine(
            start_date,
            datetime.min.time()
        )
        query = query.filter(column >= start_datetime)

    if end_date:
        # Include the entire end date
        end_datetime = datetime.combine(
            end_date + timedelta(days=1),
            datetime.min.time()
        )
        query = query.filter(column < end_datetime)

    return query


# --------------------------------------------------
# LIST USERS
# --------------------------------------------------

@router.get(
    "/users",
    response_model=list[UserResponse],
    dependencies=[Depends(require_roles("Administrator"))]
)
def list_users(
    db: Session = Depends(get_db)
):
    return db.query(User).all()


# --------------------------------------------------
# ADMIN AUDIT LOGS
# --------------------------------------------------

@router.get("/audit-logs")
def get_audit_logs(
    category: str = Query(
        default="all",
        pattern="^(all|activity|security|share_access)$"
    ),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    current_user=Depends(require_roles("Administrator"))
):
    records = []

    fetch_limit = limit + offset

    total_activity = 0
    total_security = 0
    total_share_access = 0

    # Activity logs
    if category in ["all", "activity"]:

        total_activity = db.query(
            func.count(ActivityLog.id)
        ).scalar() or 0

        activities = db.query(
            ActivityLog
        ).order_by(
            desc(ActivityLog.created_at),
            desc(ActivityLog.id)
        ).limit(fetch_limit).all()

        for item in activities:
            records.append({
                "category": "activity",
                "id": item.id,
                "user_id": item.user_id,
                "event_type": item.action,
                "description": item.description,
                "file_id": item.file_id,
                "folder_id": item.folder_id,
                "ip_address": None,
                "created_at": item.created_at
            })

    # Security events
    if category in ["all", "security"]:

        total_security = db.query(
            func.count(SecurityEvent.id)
        ).scalar() or 0

        events = db.query(
            SecurityEvent
        ).order_by(
            desc(SecurityEvent.created_at),
            desc(SecurityEvent.id)
        ).limit(fetch_limit).all()

        for item in events:
            records.append({
                "category": "security",
                "id": item.id,
                "user_id": item.user_id,
                "event_type": item.event_type,
                "description": item.description,
                "attempted_email": item.attempted_email,
                "file_id": None,
                "folder_id": None,
                "ip_address": None,
                "created_at": item.created_at
            })

    # Shared file access logs
    if category in ["all", "share_access"]:

        share_access_query = db.query(
            ShareAccess,
            Share,
            File
        ).join(
            Share,
            ShareAccess.share_id == Share.id
        ).join(
            File,
            Share.file_id == File.id
        )

        total_share_access = share_access_query.count()

        accesses = share_access_query.order_by(
            desc(ShareAccess.accessed_at),
            desc(ShareAccess.id)
        ).limit(fetch_limit).all()

        for access, share, file_record in accesses:
            records.append({
                "category": "share_access",
                "id": access.id,
                "user_id": share.owner_id,
                "event_type": access.action,
                "description": (
                    f"External share access for file: "
                    f"{file_record.original_filename}"
                ),
                "file_id": file_record.id,
                "share_id": share.id,
                "permission": share.permission,
                "folder_id": file_record.folder_id,
                "ip_address": access.ip_address,
                "created_at": access.accessed_at
            })

    records.sort(
        key=lambda item: (
            item["created_at"],
            item["id"]
        ),
        reverse=True
    )

    if category == "all":
        total_records = (
            total_activity
            + total_security
            + total_share_access
        )
    elif category == "activity":
        total_records = total_activity
    elif category == "security":
        total_records = total_security
    else:
        total_records = total_share_access

    paginated_records = records[offset:offset + limit]

    return {
        "category": category,
        "total_records": total_records,
        "limit": limit,
        "offset": offset,
        "audit_logs": paginated_records
    }


# --------------------------------------------------
# FILE ACTIVITY REPORT
# --------------------------------------------------

@router.get("/reports/file-activity")
def get_file_activity_report(
    start_date: date = None,
    end_date: date = None,
    action: str = None,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    current_user=Depends(require_roles("Administrator"))
):

    if start_date and end_date and start_date > end_date:
        return {
            "error": "start_date cannot be after end_date"
        }

    query = db.query(
        ActivityLog,
        User,
        File
    ).outerjoin(
        User,
        ActivityLog.user_id == User.id
    ).outerjoin(
        File,
        ActivityLog.file_id == File.id
    )

    query = apply_date_filters(
        query,
        ActivityLog.created_at,
        start_date,
        end_date
    )

    if action:
        query = query.filter(ActivityLog.action == action)

    total_records = query.count()

    records = query.order_by(
        desc(ActivityLog.created_at),
        desc(ActivityLog.id)
    ).offset(offset).limit(limit).all()

    # Summary grouped by action
    summary_query = db.query(
        ActivityLog.action,
        func.count(ActivityLog.id)
    )

    summary_query = apply_date_filters(
        summary_query,
        ActivityLog.created_at,
        start_date,
        end_date
    )

    if action:
        summary_query = summary_query.filter(
            ActivityLog.action == action
        )

    summary = summary_query.group_by(
        ActivityLog.action
    ).all()

    return {
        "report": "File Activity Report",
        "start_date": start_date,
        "end_date": end_date,
        "total_records": total_records,
        "action_summary": [
            {
                "action": item[0],
                "count": item[1]
            }
            for item in summary
        ],
        "activities": [
            {
                "id": activity.id,
                "user_id": activity.user_id,
                "user_name": user.name if user else None,
                "user_email": user.email if user else None,
                "action": activity.action,
                "description": activity.description,
                "file_id": activity.file_id,
                "file_name": (
                    file_record.original_filename
                    if file_record else None
                ),
                "folder_id": activity.folder_id,
                "created_at": activity.created_at
            }
            for activity, user, file_record in records
        ],
        "limit": limit,
        "offset": offset
    }


# --------------------------------------------------
# SECURITY EVENT REPORT
# --------------------------------------------------

@router.get("/reports/security")
def get_security_report(
    start_date: date = None,
    end_date: date = None,
    event_type: str = None,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    current_user=Depends(require_roles("Administrator"))
):

    if start_date and end_date and start_date > end_date:
        return {
            "error": "start_date cannot be after end_date"
        }

    query = db.query(SecurityEvent)

    query = apply_date_filters(
        query,
        SecurityEvent.created_at,
        start_date,
        end_date
    )

    if event_type:
        query = query.filter(
            SecurityEvent.event_type == event_type
        )

    total_records = query.count()

    events = query.order_by(
        desc(SecurityEvent.created_at),
        desc(SecurityEvent.id)
    ).offset(offset).limit(limit).all()

    # Summary by security event type
    summary_query = db.query(
        SecurityEvent.event_type,
        func.count(SecurityEvent.id)
    )

    summary_query = apply_date_filters(
        summary_query,
        SecurityEvent.created_at,
        start_date,
        end_date
    )

    if event_type:
        summary_query = summary_query.filter(
            SecurityEvent.event_type == event_type
        )

    summary = summary_query.group_by(
        SecurityEvent.event_type
    ).all()

    return {
        "report": "Security Event Report",
        "start_date": start_date,
        "end_date": end_date,
        "total_records": total_records,
        "event_summary": [
            {
                "event_type": item[0],
                "count": item[1]
            }
            for item in summary
        ],
        "security_events": [
            {
                "id": event.id,
                "user_id": event.user_id,
                "event_type": event.event_type,
                "attempted_email": event.attempted_email,
                "description": event.description,
                "created_at": event.created_at
            }
            for event in events
        ],
        "limit": limit,
        "offset": offset
    }


# --------------------------------------------------
# USER ACTIVITY REPORT
# --------------------------------------------------

@router.get("/reports/user-activity")
def get_user_activity_report(
    start_date: date = None,
    end_date: date = None,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    current_user=Depends(require_roles("Administrator"))
):

    if start_date and end_date and start_date > end_date:
        return {
            "error": "start_date cannot be after end_date"
        }

    query = db.query(
        User.id.label("user_id"),
        User.name.label("user_name"),
        User.email.label("user_email"),
        func.count(ActivityLog.id).label("total_activities"),
        func.max(ActivityLog.created_at).label("last_activity")
    ).join(
        ActivityLog,
        ActivityLog.user_id == User.id
    )

    query = apply_date_filters(
        query,
        ActivityLog.created_at,
        start_date,
        end_date
    )

    query = query.group_by(
        User.id,
        User.name,
        User.email
    )

    total_users = query.count()

    users = query.order_by(
        desc(func.count(ActivityLog.id))
    ).offset(offset).limit(limit).all()

    return {
        "report": "User Activity Report",
        "start_date": start_date,
        "end_date": end_date,
        "total_active_users": total_users,
        "users": [
            {
                "user_id": user.user_id,
                "name": user.user_name,
                "email": user.user_email,
                "total_activities": user.total_activities,
                "last_activity": user.last_activity
            }
            for user in users
        ],
        "limit": limit,
        "offset": offset
    }

# --------------------------------------------------
# STORAGE ANALYTICS OVERVIEW
# --------------------------------------------------

@router.get(
    "/analytics/overview",
    dependencies=[Depends(require_roles("Administrator"))]
)
def get_storage_analytics_overview(
    db: Session = Depends(get_db)
):
    total_files = db.query(
        func.count(File.id)
    ).scalar() or 0

    total_storage = db.query(
        func.coalesce(func.sum(File.file_size), 0)
    ).scalar() or 0

    total_users = db.query(
        func.count(User.id)
    ).scalar() or 0

    active_users = db.query(
        func.count(User.id)
    ).filter(
        User.is_active == True
    ).scalar() or 0

    total_shares = db.query(
        func.count(Share.id)
    ).scalar() or 0

    now = datetime.utcnow()

    active_shares = db.query(
        func.count(Share.id)
    ).filter(
        Share.is_revoked == False,
        (Share.expires_at.is_(None)) | (Share.expires_at > now)
    ).scalar() or 0

    total_accesses = db.query(
        func.count(ShareAccess.id)
    ).scalar() or 0

    upload_count = db.query(
        func.count(ActivityLog.id)
    ).filter(
        func.lower(ActivityLog.action).like("%upload%")
    ).scalar() or 0

    download_count = db.query(
        func.count(ActivityLog.id)
    ).filter(
        func.lower(ActivityLog.action).like("%download%")
    ).scalar() or 0

    return {
        "total_files": total_files,
        "total_storage_bytes": total_storage,
        "total_storage_mb": round(total_storage / (1024 * 1024), 2),
        "total_storage_gb": round(total_storage / (1024 ** 3), 4),
        "total_users": total_users,
        "active_users": active_users,
        "total_shares": total_shares,
        "active_shares": active_shares,
        "total_share_accesses": total_accesses,
        "total_uploads": upload_count,
        "total_downloads": download_count
    }


# --------------------------------------------------
# STORAGE USAGE PER USER
# --------------------------------------------------

@router.get(
    "/analytics/storage-by-user",
    dependencies=[Depends(require_roles("Administrator"))]
)
def get_storage_by_user(
    db: Session = Depends(get_db)
):
    results = db.query(
        User.id.label("user_id"),
        User.name,
        User.email,
        func.count(File.id).label("total_files"),
        func.coalesce(
            func.sum(File.file_size), 0
        ).label("storage_bytes")
    ).outerjoin(
        File,
        File.user_id == User.id
    ).group_by(
        User.id,
        User.name,
        User.email
    ).order_by(
        desc(func.coalesce(func.sum(File.file_size), 0))
    ).all()

    return {
        "total_users": len(results),
        "storage_by_user": [
            {
                "user_id": item.user_id,
                "name": item.name,
                "email": item.email,
                "total_files": item.total_files,
                "storage_bytes": int(item.storage_bytes),
                "storage_mb": round(
                    int(item.storage_bytes) / (1024 * 1024), 2
                )
            }
            for item in results
        ]
    }


# --------------------------------------------------
# FILE TYPE DISTRIBUTION
# --------------------------------------------------

@router.get(
    "/analytics/file-types",
    dependencies=[Depends(require_roles("Administrator"))]
)
def get_file_type_analytics(
    db: Session = Depends(get_db)
):
    results = db.query(
        func.coalesce(
            File.content_type, "Unknown"
        ).label("file_type"),
        func.count(File.id).label("total_files"),
        func.coalesce(
            func.sum(File.file_size), 0
        ).label("storage_bytes")
    ).group_by(
        File.content_type
    ).order_by(
        desc(func.count(File.id))
    ).all()

    return {
        "file_type_distribution": [
            {
                "file_type": item.file_type,
                "total_files": item.total_files,
                "storage_bytes": int(item.storage_bytes),
                "storage_mb": round(
                    int(item.storage_bytes) / (1024 * 1024), 2
                )
            }
            for item in results
        ]
    }


# --------------------------------------------------
# UPLOAD AND DOWNLOAD STATISTICS
# --------------------------------------------------

@router.get(
    "/analytics/activity-summary",
    dependencies=[Depends(require_roles("Administrator"))]
)
def get_activity_analytics(
    db: Session = Depends(get_db)
):
    results = db.query(
        ActivityLog.action,
        func.count(ActivityLog.id).label("total")
    ).group_by(
        ActivityLog.action
    ).order_by(
        desc(func.count(ActivityLog.id))
    ).all()

    return {
        "total_activity_records": sum(item.total for item in results),
        "activity_summary": [
            {
                "action": item.action,
                "count": item.total
            }
            for item in results
        ]
    }


# --------------------------------------------------
# RECENT STORAGE ACTIVITY
# --------------------------------------------------

@router.get(
    "/analytics/recent-activity",
    dependencies=[Depends(require_roles("Administrator"))]
)
def get_recent_storage_activity(
    limit: int = Query(default=10, ge=1, le=100),
    db: Session = Depends(get_db)
):
    records = db.query(
        ActivityLog,
        User,
        File
    ).outerjoin(
        User,
        ActivityLog.user_id == User.id
    ).outerjoin(
        File,
        ActivityLog.file_id == File.id
    ).order_by(
        desc(ActivityLog.created_at),
        desc(ActivityLog.id)
    ).limit(limit).all()

    return {
        "total_records": len(records),
        "recent_activity": [
            {
                "activity_id": activity.id,
                "user_id": activity.user_id,
                "user_name": user.name if user else None,
                "user_email": user.email if user else None,
                "action": activity.action,
                "description": activity.description,
                "file_name": (
                    file_record.original_filename
                    if file_record else None
                ),
                "created_at": activity.created_at
            }
            for activity, user, file_record in records
        ]
    }
