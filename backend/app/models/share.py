from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.constants import PermissionLevel
from app.models.base import Base, generate_uuid, utc_now


class Share(Base):
    __tablename__ = "shares"
    __table_args__ = (
        Index("ix_shares_file_revoked", "file_id", "is_revoked"),
        Index("ix_shares_recipient_revoked", "recipient_id", "is_revoked"),
    )

    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True, default=generate_uuid)
    file_id: Mapped[str] = mapped_column(
        Uuid(as_uuid=False),
        ForeignKey("files.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    creator_id: Mapped[str] = mapped_column(
        Uuid(as_uuid=False),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    recipient_id: Mapped[str | None] = mapped_column(
        Uuid(as_uuid=False),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    token_hash: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True, index=True)
    permission_level: Mapped[str] = mapped_column(
        String(32), nullable=False, default=PermissionLevel.VIEWER.value
    )
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    max_downloads: Mapped[int | None] = mapped_column(Integer, nullable=True)
    download_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_revoked: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)

    file = relationship("File", back_populates="shares")
    creator = relationship("User", foreign_keys=[creator_id])
    recipient = relationship("User", foreign_keys=[recipient_id])
