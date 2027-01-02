from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from bson import ObjectId
from pymongo import DESCENDING
from pymongo.errors import PyMongoError
from redis.exceptions import RedisError

from database import (
    activity_collection,
    audit_collection,
    notifications_collection,
    SessionLocal,
    engine,
    mongo_client,
    redis_client,
)
from audit import (
    AUTHORIZATION_FAILURE_THRESHOLD,
    AUTHORIZATION_FAILURE_WINDOW_MINUTES,
    DOWNLOAD_THRESHOLD,
    DOWNLOAD_WINDOW_MINUTES,
    FAILED_LOGIN_THRESHOLD,
    FAILED_LOGIN_WINDOW_MINUTES,
    MFA_FAILURE_THRESHOLD,
    MFA_FAILURE_WINDOW_MINUTES,
    SHARE_CREATION_THRESHOLD,
    SHARE_CREATION_WINDOW_MINUTES,
)
from models import (
    FileModel,
    FileShareGrant,
    FileShareLink,
    Organization,
    OrganizationFolderTeam,
    OrganizationMember,
    Team,
    TeamFileShare,
    TeamMember,
    User,
)
from routers.auth import require_role
from sqlalchemy import func, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

router = APIRouter(prefix="/audit", tags=["Audit and Activity"])


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _serialize(document: dict[str, Any]) -> dict[str, Any]:
    result = dict(document)
    if "_id" in result:
        result["_id"] = str(result["_id"])
    timestamp = result.get("timestamp")
    if isinstance(timestamp, datetime):
        if timestamp.tzinfo is None:
            timestamp = timestamp.replace(tzinfo=timezone.utc)
        result["timestamp"] = timestamp.isoformat()
    return result


@router.get("/logs")
def get_audit_logs(
    action: str | None = None,
    user_email: str | None = None,
    status: str | None = None,
    limit: int = Query(default=100, ge=1, le=1000),
    skip: int = Query(default=0, ge=0),
    current_user: User = Depends(require_role("admin")),
):
    query: dict[str, Any] = {}
    if action:
        query["action"] = action
    if user_email:
        query["user_email"] = user_email
    if status:
        query["status"] = status

    try:
        cursor = (
            audit_collection.find(query)
            .sort("timestamp", DESCENDING)
            .skip(skip)
            .limit(limit)
        )
        items = [_serialize(item) for item in cursor]
        total = audit_collection.count_documents(query)
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail="Audit log store is unavailable",
        ) from exc

    return {"total": total, "limit": limit, "skip": skip, "items": items}


@router.get("/activity")
def get_activity(
    limit: int = Query(default=100, ge=1, le=1000),
    skip: int = Query(default=0, ge=0),
    current_user: User = Depends(require_role("admin")),
):
    try:
        cursor = (
            activity_collection.find({})
            .sort("timestamp", DESCENDING)
            .skip(skip)
            .limit(limit)
        )
        items = [_serialize(item) for item in cursor]
        total = activity_collection.count_documents({})
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail="Activity log store is unavailable",
        ) from exc

    return {"total": total, "limit": limit, "skip": skip, "items": items}


@router.get("/summary")
def get_audit_summary(
    current_user: User = Depends(require_role("admin")),
):
    try:
        action_counts = list(audit_collection.aggregate([
            {"$group": {"_id": "$action", "count": {"$sum": 1}}},
            {"$sort": {"count": -1}},
        ]))
        status_counts = list(audit_collection.aggregate([
            {"$group": {"_id": "$status", "count": {"$sum": 1}}},
        ]))
        return {
            "audit_events": audit_collection.count_documents({}),
            "activity_events": activity_collection.count_documents({}),
            "actions": [
                {"action": item["_id"], "count": item["count"]}
                for item in action_counts
            ],
            "statuses": [
                {"status": item["_id"] or "unknown", "count": item["count"]}
                for item in status_counts
            ],
        }
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail="Audit log store is unavailable",
        ) from exc


@router.get("/analytics")
def get_storage_analytics(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role("admin")),
):
    now = datetime.now(timezone.utc)
    week_ago = now - timedelta(days=7)
    try:
        file_count = db.query(func.count(FileModel.id)).scalar() or 0
        storage_bytes = db.query(
            func.coalesce(func.sum(FileModel.size_bytes), 0)
        ).scalar() or 0
        unknown_size_count = db.query(func.count(FileModel.id)).filter(
            FileModel.size_bytes.is_(None)
        ).scalar() or 0
        files_by_owner = db.query(
            User.id,
            User.email,
            func.count(FileModel.id),
            func.coalesce(func.sum(FileModel.size_bytes), 0),
        ).outerjoin(FileModel, FileModel.owner_id == User.id).group_by(
            User.id,
            User.email,
        ).order_by(func.count(FileModel.id).desc()).all()
        active_shares = db.query(func.count(FileShareGrant.id)).filter(
            FileShareGrant.revoked_at.is_(None),
            FileShareGrant.expires_at > now,
        ).scalar() or 0
        active_links = db.query(func.count(FileShareLink.id)).filter(
            FileShareLink.revoked_at.is_(None),
            FileShareLink.expires_at > now,
        ).scalar() or 0
        activity_last_7_days = activity_collection.count_documents({
            "timestamp": {"$gte": week_ago},
        })
        audit_last_7_days = audit_collection.count_documents({
            "timestamp": {"$gte": week_ago},
        })
        unread_alerts = notifications_collection.count_documents({"read": False})
        active_users = db.query(func.count(User.id)).filter(
            User.is_active.is_(True)
        ).scalar() or 0
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail="Analytics data is unavailable",
        ) from exc

    return {
        "generated_at": now.isoformat(),
        "file_count": file_count,
        "storage_bytes": int(storage_bytes),
        "files_with_unknown_size": unknown_size_count,
        "active_users": active_users,
        "active_user_shares": active_shares,
        "active_share_links": active_links,
        "activity_last_7_days": activity_last_7_days,
        "audit_last_7_days": audit_last_7_days,
        "unread_alerts": unread_alerts,
        "files_by_owner": [
            {
                "user_id": user_id,
                "email": email,
                "file_count": count,
                "storage_bytes": int(size or 0),
            }
            for user_id, email, count, size in files_by_owner
        ],
    }


@router.get("/permissions")
def get_permission_assignments(
            db: Session = Depends(get_db),
            current_user: User = Depends(require_role("admin")),
):
            now = datetime.now(timezone.utc)
            users = db.query(User.id, User.email, User.role, User.is_active).order_by(User.email).all()
            organization_members = db.query(
                Organization.name,
                User.email,
                OrganizationMember.role,
            ).join(
                OrganizationMember,
                OrganizationMember.organization_id == Organization.id,
            ).join(
                User,
                User.id == OrganizationMember.user_id,
            ).order_by(Organization.name, User.email).all()
            team_members = db.query(
                Organization.name,
                Team.name,
                User.email,
                TeamMember.role,
            ).join(
                Team,
                Team.id == TeamMember.team_id,
            ).join(
                Organization,
                Organization.id == Team.organization_id,
            ).join(
                User,
                User.id == TeamMember.user_id,
            ).order_by(Organization.name, Team.name, User.email).all()
            user_shares = db.query(
                FileShareGrant.id,
                FileShareGrant.file_id,
                FileShareGrant.owner_id,
                User.email,
                FileShareGrant.permission,
                FileShareGrant.expires_at,
            ).join(
                User,
                User.id == FileShareGrant.recipient_id,
            ).filter(
                FileShareGrant.revoked_at.is_(None),
                FileShareGrant.expires_at > now,
            ).all()
            team_shares = db.query(
                Organization.name,
                Team.name,
                TeamFileShare.file_id,
                TeamFileShare.permission,
                TeamFileShare.expires_at,
            ).join(
                Team,
                Team.id == TeamFileShare.team_id,
            ).join(
                Organization,
                Organization.id == Team.organization_id,
            ).filter(
                TeamFileShare.revoked_at.is_(None),
                TeamFileShare.expires_at > now,
            ).all()
            folder_grants = db.query(
                Organization.name,
                Team.name,
                OrganizationFolderTeam.folder_id,
                OrganizationFolderTeam.permission,
            ).join(
                Team,
                Team.id == OrganizationFolderTeam.team_id,
            ).join(
                Organization,
                Organization.id == Team.organization_id,
            ).all()
            active_links = db.query(func.count(FileShareLink.id)).filter(
                FileShareLink.revoked_at.is_(None),
                FileShareLink.expires_at > now,
            ).scalar() or 0
            return {
                "generated_at": now.isoformat(),
                "platform_roles": [
                    {"user_id": row.id, "email": row.email, "role": row.role, "is_active": row.is_active}
                    for row in users
                ],
                "organization_roles": [
                    {"organization": row[0], "email": row[1], "role": row[2]}
                    for row in organization_members
                ],
                "team_roles": [
                    {"organization": row[0], "team": row[1], "email": row[2], "role": row[3]}
                    for row in team_members
                ],
                "user_shares": [
                    {
                        "grant_id": row.id,
                        "file_id": row.file_id,
                        "owner_id": row.owner_id,
                        "recipient_email": row.email,
                        "permission": row.permission,
                        "expires_at": row.expires_at.isoformat(),
                    }
                    for row in user_shares
                ],
                "team_shares": [
                    {
                        "organization": row[0],
                        "team": row[1],
                        "file_id": row[2],
                        "permission": row[3],
                        "expires_at": row[4].isoformat(),
                    }
                    for row in team_shares
                ],
                "folder_permissions": [
                    {"organization": row[0], "team": row[1], "folder_id": row[2], "permission": row[3]}
                    for row in folder_grants
                ],
                "active_share_links": active_links,
            }


@router.get("/system-status")
def get_system_status(
            current_user: User = Depends(require_role("admin")),
):
            statuses = {"postgresql": "available", "mongodb": "available", "redis": "available"}
            try:
                with engine.connect() as connection:
                    connection.execute(text("SELECT 1"))
            except SQLAlchemyError:
                statuses["postgresql"] = "unavailable"
            try:
                mongo_client.admin.command("ping")
            except PyMongoError:
                statuses["mongodb"] = "unavailable"
            try:
                redis_client.ping()
            except RedisError:
                statuses["redis"] = "unavailable"
            return {"checked_at": datetime.now(timezone.utc).isoformat(), "services": statuses}


@router.get("/reports/file-activity")
def get_file_activity_report(
    start: datetime | None = None,
    end: datetime | None = None,
    action: str | None = None,
    limit: int = Query(default=200, ge=1, le=1000),
    current_user: User = Depends(require_role("admin")),
):
    end_time = end or datetime.now(timezone.utc)
    start_time = start or end_time - timedelta(days=30)
    if start_time.tzinfo is None:
        start_time = start_time.replace(tzinfo=timezone.utc)
    if end_time.tzinfo is None:
        end_time = end_time.replace(tzinfo=timezone.utc)
    if start_time >= end_time:
        raise HTTPException(status_code=400, detail="start must be before end")

    query: dict[str, Any] = {
        "action": {
            "$in": [
                "FILE_UPLOAD",
                "FILE_DOWNLOAD",
                "FILE_SHARE_LINK_DOWNLOADED",
                "FILE_SHARE_LINK_ACCESSED",
                "FILE_RESTORED",
                "FILE_VIEW",
                "FILE_RENAMED",
                "FILE_CATEGORIZED",
                "FILE_VERSION_UPLOADED",
                "FILE_VERSION_RESTORED",
                "FILE_MOVED",
                "FOLDER_CREATED",
                "FILE_SHARE_CREATED",
                "FILE_SHARE_REVOKED",
                "FILE_SHARE_LINK_CREATED",
                "FILE_SHARE_LINK_REVOKED",
                "ORGANIZATION_PROFILE_CREATED",
                "ORGANIZATION_PROFILE_UPDATED",
                "ORGANIZATION_MEMBER_ADDED",
                "ORGANIZATION_MEMBER_ROLE_UPDATED",
                "ORGANIZATION_MEMBER_REMOVED",
                "ORGANIZATION_INVITATION_SENT",
                "ORGANIZATION_INVITATION_ACCEPTED",
                "ORGANIZATION_TEAM_CREATED",
                "ORGANIZATION_TEAM_MEMBER_ASSIGNED",
                "ORGANIZATION_TEAM_MEMBER_REMOVED",
                "ORGANIZATION_TEAM_FILE_SHARED",
                "ORGANIZATION_TEAM_FILE_DOWNLOADED",
                "ORGANIZATION_TEAM_FILE_VIEWED",
                "ORGANIZATION_SHARED_FOLDER_CREATED",
                "ORGANIZATION_SHARED_FOLDER_FILE_ADDED",
                "ORGANIZATION_SHARED_FOLDER_FILE_REMOVED",
                "ORGANIZATION_FOLDER_PERMISSION_UPDATED",
                "ORGANIZATION_SHARED_FOLDER_FILE_DOWNLOADED",
                "ORGANIZATION_SHARED_FOLDER_FILE_VIEWED",
            ]
        },
        "timestamp": {"$gte": start_time, "$lt": end_time},
    }
    if action:
        if action not in query["action"]["$in"]:
            raise HTTPException(status_code=400, detail="Unsupported file activity action")
        query["action"] = action

    try:
        total = audit_collection.count_documents(query)
        items = [
            _serialize(item)
            for item in audit_collection.find(query)
            .sort("timestamp", DESCENDING)
            .limit(limit)
        ]
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail="File activity report is unavailable",
        ) from exc
    return {
        "start": start_time.isoformat(),
        "end": end_time.isoformat(),
        "total": total,
        "limit": limit,
        "items": items,
    }


@router.get("/reports/security")
def get_security_report(
    start: datetime | None = None,
    end: datetime | None = None,
    limit: int = Query(default=200, ge=1, le=1000),
    current_user: User = Depends(require_role("admin")),
):
    end_time = end or datetime.now(timezone.utc)
    start_time = start or end_time - timedelta(days=30)
    if start_time.tzinfo is None:
        start_time = start_time.replace(tzinfo=timezone.utc)
    if end_time.tzinfo is None:
        end_time = end_time.replace(tzinfo=timezone.utc)
    if start_time >= end_time:
        raise HTTPException(status_code=400, detail="start must be before end")

    query = {
        "action": {
            "$in": [
                "LOGIN_FAILED",
                "LOGIN_SUCCESS",
                "MFA_LOGIN_FAILED",
                "AUTHORIZATION_FAILED",
                "API_REQUEST_FAILED",
            ]
        },
        "timestamp": {"$gte": start_time, "$lt": end_time},
    }
    try:
        events = [
            _serialize(item)
            for item in audit_collection.find(query)
            .sort("timestamp", DESCENDING)
            .limit(limit)
        ]
        alerts = [
            _serialize(item)
            for item in notifications_collection.find({
                "category": "security",
                "timestamp": {"$gte": start_time, "$lt": end_time},
            })
            .sort("timestamp", DESCENDING)
            .limit(limit)
        ]
        total_events = audit_collection.count_documents(query)
        action_counts = list(audit_collection.aggregate([
            {"$match": query},
            {"$group": {"_id": "$action", "count": {"$sum": 1}}},
            {"$sort": {"count": -1}},
        ]))
        total_alerts = notifications_collection.count_documents({
            "category": "security",
            "timestamp": {"$gte": start_time, "$lt": end_time},
        })
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail="Security report is unavailable",
        ) from exc
    return {
        "start": start_time.isoformat(),
        "end": end_time.isoformat(),
        "total_events": total_events,
        "total_alerts": total_alerts,
        "events_by_action": [
            {"action": item["_id"], "count": item["count"]}
            for item in action_counts
        ],
        "events": events,
        "alerts": alerts,
    }


@router.get("/notifications")
def get_notifications(
    limit: int = Query(default=50, ge=1, le=200),
    current_user: User = Depends(require_role("admin")),
):
    try:
        items = [
            _serialize(item)
            for item in notifications_collection.find({})
            .sort("timestamp", DESCENDING)
            .limit(limit)
        ]
        unread = notifications_collection.count_documents({"read": False})
        total = notifications_collection.count_documents({})
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail="Notifications are unavailable",
        ) from exc
    return {"total": total, "unread": unread, "items": items}


@router.patch("/notifications/{notification_id}/read")
def mark_notification_read(
    notification_id: str,
    current_user: User = Depends(require_role("admin")),
):
    if not ObjectId.is_valid(notification_id):
        raise HTTPException(status_code=400, detail="Invalid notification ID")
    try:
        result = notifications_collection.update_one(
            {"_id": ObjectId(notification_id)},
            {"$set": {"read": True}},
        )
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail="Notifications are unavailable",
        ) from exc
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Notification not found")
    return {"message": "Notification marked as read"}


@router.get("/suspicious")
def get_suspicious_activity(
    limit: int = Query(default=50, ge=1, le=200),
    current_user: User = Depends(require_role("admin")),
):
    try:
        alerts = [
            _serialize(item)
            for item in notifications_collection.find({"category": "security"})
            .sort("timestamp", DESCENDING)
            .limit(limit)
        ]
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail="Suspicious activity data is unavailable",
        ) from exc
    return {
        "detection_rules": [
            {
                "name": "Repeated failed sign-ins",
                "threshold": FAILED_LOGIN_THRESHOLD,
                "window_minutes": FAILED_LOGIN_WINDOW_MINUTES,
            },
            {
                "name": "Repeated authenticator failures",
                "threshold": MFA_FAILURE_THRESHOLD,
                "window_minutes": MFA_FAILURE_WINDOW_MINUTES,
            },
            {
                "name": "High-volume file downloads",
                "threshold": DOWNLOAD_THRESHOLD,
                "window_minutes": DOWNLOAD_WINDOW_MINUTES,
            },
            {
                "name": "Repeated access-denied requests",
                "threshold": AUTHORIZATION_FAILURE_THRESHOLD,
                "window_minutes": AUTHORIZATION_FAILURE_WINDOW_MINUTES,
            },
            {
                "name": "High-volume file sharing",
                "threshold": SHARE_CREATION_THRESHOLD,
                "window_minutes": SHARE_CREATION_WINDOW_MINUTES,
            },
        ],
        "alerts": alerts,
    }
