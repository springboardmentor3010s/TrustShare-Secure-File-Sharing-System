from datetime import datetime, timezone

from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session, joinedload

from app.core.constants import FileStatus
from app.models.file import File
from app.models.share import Share


class ShareRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_id(self, share_id: str) -> Share | None:
        stmt = (
            select(Share)
            .options(
                joinedload(Share.file),
                joinedload(Share.creator),
                joinedload(Share.recipient),
            )
            .where(Share.id == share_id)
        )
        return self.db.scalar(stmt)

    def get_by_token_hash(self, token_hash: str) -> Share | None:
        stmt = (
            select(Share)
            .options(
                joinedload(Share.file),
                joinedload(Share.creator),
            )
            .where(Share.token_hash == token_hash)
        )
        return self.db.scalar(stmt)

    def get_active_user_share(self, file_id: str, recipient_id: str) -> Share | None:
        now = datetime.now(timezone.utc)
        stmt = (
            select(Share)
            .where(
                Share.file_id == file_id,
                Share.recipient_id == recipient_id,
                Share.is_revoked.is_(False),
                or_(Share.expires_at.is_(None), Share.expires_at > now),
            )
            .order_by(Share.created_at.desc())
        )
        return self.db.scalar(stmt)

    def list_shared_by_user(self, creator_id: str) -> list[Share]:
        stmt = (
            select(Share)
            .join(File, Share.file_id == File.id)
            .options(
                joinedload(Share.file),
                joinedload(Share.creator),
                joinedload(Share.recipient),
            )
            .where(
                Share.creator_id == creator_id,
                File.status == FileStatus.AVAILABLE.value,
            )
            .order_by(Share.created_at.desc())
        )
        return list(self.db.scalars(stmt).unique().all())

    def list_shared_with_user(self, recipient_id: str) -> list[Share]:
        stmt = (
            select(Share)
            .join(File, Share.file_id == File.id)
            .options(
                joinedload(Share.file),
                joinedload(Share.creator),
                joinedload(Share.recipient),
            )
            .where(
                Share.recipient_id == recipient_id,
                Share.is_revoked.is_(False),
                File.status == FileStatus.AVAILABLE.value,
            )
            .order_by(Share.created_at.desc())
        )
        return list(self.db.scalars(stmt).unique().all())

    def count_shared_by_user(self, creator_id: str) -> int:
        stmt = (
            select(func.count(Share.id))
            .join(File, Share.file_id == File.id)
            .where(
                Share.creator_id == creator_id,
                Share.is_revoked.is_(False),
                File.status == FileStatus.AVAILABLE.value,
            )
        )
        return int(self.db.scalar(stmt) or 0)

    def count_shared_with_user(self, recipient_id: str) -> int:
        now = datetime.now(timezone.utc)
        stmt = (
            select(func.count(Share.id))
            .join(File, Share.file_id == File.id)
            .where(
                Share.recipient_id == recipient_id,
                Share.is_revoked.is_(False),
                or_(Share.expires_at.is_(None), Share.expires_at > now),
                File.status == FileStatus.AVAILABLE.value,
            )
        )
        return int(self.db.scalar(stmt) or 0)

    def create(self, share: Share) -> Share:
        self.db.add(share)
        self.db.flush()
        return share

    def atomic_increment_download(self, share_id: str) -> bool:
        """
        Atomically increment download_count only if the share is not revoked,
        not expired, and below max_downloads. Prevents concurrent race bypasses.
        """
        now = datetime.now(timezone.utc)
        stmt = (
            update(Share)
            .where(
                Share.id == share_id,
                Share.is_revoked.is_(False),
                or_(Share.expires_at.is_(None), Share.expires_at > now),
                or_(Share.max_downloads.is_(None), Share.download_count < Share.max_downloads),
            )
            .values(download_count=Share.download_count + 1)
            .execution_options(synchronize_session=False)
        )
        result = self.db.execute(stmt)
        self.db.flush()
        return result.rowcount == 1
