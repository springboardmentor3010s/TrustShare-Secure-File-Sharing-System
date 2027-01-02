from datetime import datetime, timezone

from sqlalchemy.orm import Session

from models import FileShareGrant


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def is_expired(expires_at: datetime) -> bool:
    return as_utc(expires_at) <= utc_now()


def active_file_grant(
    db: Session,
    file_id: int,
    recipient_id: int
) -> FileShareGrant | None:
    grant = db.query(FileShareGrant).filter(
        FileShareGrant.file_id == file_id,
        FileShareGrant.recipient_id == recipient_id,
        FileShareGrant.revoked_at.is_(None)
    ).first()
    if grant is None or is_expired(grant.expires_at):
        return None
    return grant
