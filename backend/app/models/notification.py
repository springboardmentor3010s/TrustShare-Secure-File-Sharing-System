"""User notification database model."""

from uuid import UUID

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKey,
    Index,
    String,
    Text,
    Uuid,
    false,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.postgres import Base
from app.models.common import (
    CreatedAtMixin,
    UUIDPrimaryKeyMixin,
)


class Notification(
    UUIDPrimaryKeyMixin,
    CreatedAtMixin,
    Base,
):
    """Persistent user notification."""

    __tablename__ = "notifications"

    __table_args__ = (
        CheckConstraint(
            "length(trim(type)) > 0",
            name="ck_notifications_nonempty_type",
        ),
        CheckConstraint(
            "length(trim(title)) > 0",
            name="ck_notifications_nonempty_title",
        ),
        Index(
            "ix_notifications_user_read_created",
            "user_id",
            "is_read",
            "created_at",
        ),
    )

    user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )

    type: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
    )

    title: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    message: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    is_read: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=false(),
    )