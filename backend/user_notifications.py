import logging
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from fastapi import BackgroundTasks
from pymongo.errors import DuplicateKeyError, PyMongoError

from database import notifications_collection
from mail_service import (
    EmailDeliveryError,
    email_delivery_configured,
    send_email,
)

logger = logging.getLogger(__name__)


def send_notification_email(
    recipient_email: str,
    title: str,
    message: str,
) -> None:
    if not email_delivery_configured():
        return
    try:
        send_email(recipient_email, title, message)
    except EmailDeliveryError:
        logger.exception("Could not send notification email to %s", recipient_email)


def notify_user(
    *,
    user_id: int,
    recipient_email: str,
    category: str,
    title: str,
    message: str,
    dedupe_key: str,
    evidence: dict[str, Any] | None = None,
    background_tasks: BackgroundTasks | None = None,
    timestamp: datetime | None = None,
) -> bool:
    notification = {
        "category": category,
        "user_id": user_id,
        "title": title,
        "message": message,
        "timestamp": timestamp or datetime.now(timezone.utc),
        "read": False,
        "evidence": evidence or {},
    }
    try:
        result = notifications_collection.update_one(
            {"dedupe_key": dedupe_key},
            {"$setOnInsert": {**notification, "dedupe_key": dedupe_key}},
            upsert=True,
        )
    except DuplicateKeyError:
        return False
    except PyMongoError:
        logger.exception("Could not save an in-app notification for user %s", user_id)
        return False

    if result.upserted_id is None:
        return False

    if background_tasks is not None:
        background_tasks.add_task(
            send_notification_email,
            recipient_email,
            title,
            message,
        )
    return True


def notify_file_download(
    *,
    file_id: int,
    filename: str,
    owner_user_id: int,
    owner_email: str | None,
    downloader_user_id: int,
    downloader_email: str,
    background_tasks: BackgroundTasks | None,
) -> None:
    if background_tasks is None:
        return

    notify_user(
        user_id=downloader_user_id,
        recipient_email=downloader_email,
        category="file_download",
        title="File downloaded",
        message=f"You downloaded {filename}.",
        dedupe_key=f"file-download:downloader:{file_id}:{uuid4().hex}",
        evidence={"file_id": file_id, "filename": filename},
        background_tasks=background_tasks,
    )
    if owner_user_id == downloader_user_id or owner_email is None:
        return

    notify_user(
        user_id=owner_user_id,
        recipient_email=owner_email,
        category="file_download",
        title="Your shared file was downloaded",
        message=f"{filename} was downloaded by {downloader_email}.",
        dedupe_key=f"file-download:owner:{file_id}:{uuid4().hex}",
        evidence={
            "file_id": file_id,
            "filename": filename,
            "downloader_id": downloader_user_id,
        },
        background_tasks=background_tasks,
    )
