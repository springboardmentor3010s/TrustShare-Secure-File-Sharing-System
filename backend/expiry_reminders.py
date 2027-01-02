import logging
from datetime import datetime, timedelta, timezone

from pymongo.errors import PyMongoError
from sqlalchemy.exc import SQLAlchemyError

from database import SessionLocal
from models import FileModel, FileShareGrant, FileShareLink, User
from user_notifications import notify_user, send_notification_email

logger = logging.getLogger(__name__)


def send_expiry_reminders() -> None:
    now = datetime.now(timezone.utc)
    reminder_end = now + timedelta(hours=24)
    db = SessionLocal()
    try:
        grants = db.query(FileShareGrant, FileModel).join(
            FileModel,
            FileModel.id == FileShareGrant.file_id,
        ).filter(
            FileShareGrant.revoked_at.is_(None),
            FileShareGrant.expires_at > now,
            FileShareGrant.expires_at <= reminder_end,
        ).all()
        for grant, file in grants:
            owner = db.query(User).filter(User.id == grant.owner_id).first()
            recipient = db.query(User).filter(User.id == grant.recipient_id).first()
            expiry = grant.expires_at.isoformat()
            for user in (owner, recipient):
                if user is None or not user.is_active:
                    continue
                title = "Shared file access expires soon"
                message = (
                    f"Access to {file.filename} expires within 24 hours "
                    f"({expiry})."
                )
                created = notify_user(
                    user_id=user.id,
                    recipient_email=user.email,
                    category="share_expiry",
                    title=title,
                    message=message,
                    dedupe_key=(
                        f"share-expiry:grant:{grant.id}:user:{user.id}:{expiry}"
                    ),
                    evidence={
                        "file_id": file.id,
                        "grant_id": grant.id,
                        "expires_at": expiry,
                    },
                    timestamp=now,
                )
                if created:
                    send_notification_email(user.email, title, message)

        links = db.query(FileShareLink, FileModel).join(
            FileModel,
            FileModel.id == FileShareLink.file_id,
        ).filter(
            FileShareLink.revoked_at.is_(None),
            FileShareLink.expires_at > now,
            FileShareLink.expires_at <= reminder_end,
        ).all()
        for link, file in links:
            owner_ids = {file.owner_id, link.created_by_id}
            expiry = link.expires_at.isoformat()
            for user_id in owner_ids:
                user = db.query(User).filter(User.id == user_id).first()
                if user is None or not user.is_active:
                    continue
                title = "Shared link expires soon"
                message = (
                    f"A share link for {file.filename} expires within "
                    f"24 hours ({expiry})."
                )
                created = notify_user(
                    user_id=user.id,
                    recipient_email=user.email,
                    category="share_expiry",
                    title=title,
                    message=message,
                    dedupe_key=(
                        f"share-expiry:link:{link.id}:user:{user.id}:{expiry}"
                    ),
                    evidence={
                        "file_id": file.id,
                        "link_id": link.id,
                        "expires_at": expiry,
                    },
                    timestamp=now,
                )
                if created:
                    send_notification_email(user.email, title, message)
    except (PyMongoError, SQLAlchemyError):
        logger.exception("Could not generate share expiration reminders")
        raise
    finally:
        db.close()
