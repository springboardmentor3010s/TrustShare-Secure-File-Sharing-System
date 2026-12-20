"""Encryption key and secure sharing database models."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    false,
    true,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.postgres import Base
from app.models.common import (
    CreatedAtMixin,
    UUIDPrimaryKeyMixin,
)


class EncryptionKey(
    UUIDPrimaryKeyMixin,
    CreatedAtMixin,
    Base,
):
    """Protected encryption key for an individual file version."""

    __tablename__ = "encryption_keys"

    __table_args__ = (
        CheckConstraint(
            "algorithm = 'AES-256-GCM'",
            name="ck_encryption_keys_algorithm",
        ),
        CheckConstraint(
            "key_version >= 1",
            name="ck_encryption_keys_positive_version",
        ),
        CheckConstraint(
            "nonce ~ '^[0-9a-f]{24}$'",
            name="ck_encryption_keys_nonce",
        ),
        CheckConstraint(
            "length(encrypted_key) > 0",
            name="ck_encryption_keys_nonempty_key",
        ),
    )

    version_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey(
            "file_versions.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
        unique=True,
    )

    encrypted_key: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    nonce: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
    )

    algorithm: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="AES-256-GCM",
        server_default="AES-256-GCM",
    )

    key_version: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
        server_default="1",
    )

    rotated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )


class ShareLink(
    UUIDPrimaryKeyMixin,
    CreatedAtMixin,
    Base,
):
    """Secure temporary file-sharing link."""

    __tablename__ = "share_links"

    __table_args__ = (
        CheckConstraint(
            "access_level IN ('view', 'edit')",
            name="ck_share_links_access_level",
        ),
        CheckConstraint(
            "token_hash ~ '^[0-9a-f]{64}$'",
            name="ck_share_links_token_hash",
        ),
        CheckConstraint(
            "max_downloads IS NULL OR max_downloads > 0",
            name="ck_share_links_max_downloads",
        ),
        CheckConstraint(
            "download_count >= 0",
            name="ck_share_links_download_count",
        ),
        CheckConstraint(
            """
            max_downloads IS NULL
            OR download_count <= max_downloads
            """,
            name="ck_share_links_download_limit",
        ),
        CheckConstraint(
            "expires_at > created_at",
            name="ck_share_links_expiration",
        ),
        Index(
            "ix_share_links_file_active",
            "file_id",
            "is_active",
        ),
        Index(
            "ix_share_links_expiration",
            "expires_at",
        ),
    )

    file_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("files.id", ondelete="RESTRICT"),
        nullable=False,
    )

    created_by: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    token_hash: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        unique=True,
    )

    access_level: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="view",
        server_default="view",
    )

    allow_download: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=false(),
    )

    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=true(),
    )

    max_downloads: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    download_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default="0",
    )


class FilePermission(
    UUIDPrimaryKeyMixin,
    CreatedAtMixin,
    Base,
):
    """User-specific permission to access a file."""

    __tablename__ = "file_permissions"

    __table_args__ = (
        UniqueConstraint(
            "file_id",
            "user_id",
            name="uq_file_permissions_file_user",
        ),
        CheckConstraint(
            "access_level IN ('view', 'edit')",
            name="ck_file_permissions_access_level",
        ),
        CheckConstraint(
            """
            expires_at IS NULL
            OR expires_at > created_at
            """,
            name="ck_file_permissions_expiration",
        ),
        Index(
            "ix_file_permissions_user_expiration",
            "user_id",
            "expires_at",
        ),
    )

    file_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("files.id", ondelete="RESTRICT"),
        nullable=False,
    )

    user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )

    granted_by: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    access_level: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="view",
        server_default="view",
    )

    allow_download: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=false(),
    )

    expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )