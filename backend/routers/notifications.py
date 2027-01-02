from datetime import datetime, timezone
from typing import Any

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, Query
from pymongo import DESCENDING
from pymongo.errors import PyMongoError

from database import notifications_collection
from models import User
from routers.auth import get_current_user

router = APIRouter(prefix="/notifications", tags=["Notifications"])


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


@router.get("")
def list_my_notifications(
    limit: int = Query(default=50, ge=1, le=200),
    skip: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
):
    query = {"user_id": current_user.id}
    try:
        items = [
            _serialize(item)
            for item in notifications_collection.find(query)
            .sort("timestamp", DESCENDING)
            .skip(skip)
            .limit(limit)
        ]
        unread = notifications_collection.count_documents({
            **query,
            "read": False,
        })
        total = notifications_collection.count_documents(query)
    except PyMongoError as exc:
        raise HTTPException(
            status_code=503,
            detail="Notifications are unavailable",
        ) from exc
    return {"total": total, "unread": unread, "limit": limit, "skip": skip, "items": items}


@router.patch("/{notification_id}/read")
def mark_my_notification_read(
    notification_id: str,
    current_user: User = Depends(get_current_user),
):
    if not ObjectId.is_valid(notification_id):
        raise HTTPException(status_code=400, detail="Invalid notification ID")
    try:
        result = notifications_collection.update_one(
            {
                "_id": ObjectId(notification_id),
                "user_id": current_user.id,
            },
            {"$set": {"read": True}},
        )
    except PyMongoError as exc:
        raise HTTPException(
            status_code=503,
            detail="Notifications are unavailable",
        ) from exc
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Notification not found")
    return {"message": "Notification marked as read"}
