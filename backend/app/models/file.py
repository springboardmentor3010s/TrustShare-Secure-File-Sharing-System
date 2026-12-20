"""Folder, file metadata and file version database models."""

from uuid import UUID

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    UniqueConstraint,
    Uuid,
    false,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.postgres import Base
from app.models.common import (
    CreatedAtMixin,
    TimestampMixin,
    UUIDPrimaryKeyMixin,
)


class Folder(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """User-owned hierarchical folder."""

    __tablename__ = "folders"

    __table_args__ = (
        UniqueConstraint(
            "id",
            "owner_id",
            name="uq_folders_id_owner",
        ),
        ForeignKeyConstraint(
            ["parent_id", "owner_id"],
            ["folders.id", "folders.owner_id"],
            name="fk_folders_parent_owner",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "parent_id IS NULL OR parent_id <> id",
            name="ck_folders_not_own_parent",
        ),
        CheckConstraint(
            "length(trim(name)) > 0",
            name="ck_folders_nonempty_name",
        ),
        Index(
            "uq_folders_root_name",
            "owner_id",
            "name",
            unique=True,
            postgresql_where=text("parent_id IS NULL"),
        ),
        Index(
            "uq_folders_child_name",
            "owner_id",
            "parent_id",
            "name",
            unique=True,
            postgresql_where=text("parent_id IS NOT NULL"),
        ),
        Index(
            "ix_folders_parent_id",
            "parent_id",
        ),
    )

    owner_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    parent_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        nullable=True,
    )

    name: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )


class File(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """File ownership and current metadata."""

    __tablename__ = "files"

    __table_args__ = (
        ForeignKeyConstraint(
            ["folder_id", "owner_id"],
            ["folders.id", "folders.owner_id"],
            name="fk_files_folder_owner",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "size_bytes >= 0",
            name="ck_files_nonnegative_size",
        ),
        CheckConstraint(
            "length(trim(original_name)) > 0",
            name="ck_files_nonempty_name",
        ),
        Index(
            "ix_files_owner_deleted",
            "owner_id",
            "is_deleted",
        ),
        Index(
            "ix_files_owner_category",
            "owner_id",
            "category",
        ),
    )

    owner_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )

    folder_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        nullable=True,
        index=True,
    )

    original_name: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    category: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        default="other",
        server_default="other",
    )

    mime_type: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    size_bytes: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False,
    )

    is_deleted: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=false(),
    )


class FileVersion(
    UUIDPrimaryKeyMixin,
    CreatedAtMixin,
    Base,
):
    """Individual stored version of a file."""

    __tablename__ = "file_versions"

    __table_args__ = (
        UniqueConstraint(
            "file_id",
            "version_number",
            name="uq_file_versions_number",
        ),
        CheckConstraint(
            "version_number >= 1",
            name="ck_file_versions_positive_number",
        ),
        CheckConstraint(
            "size_bytes >= 0",
            name="ck_file_versions_nonnegative_size",
        ),
        CheckConstraint(
            "checksum ~ '^[0-9a-f]{64}$'",
            name="ck_file_versions_sha256",
        ),
    )

    file_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("files.id", ondelete="RESTRICT"),
        nullable=False,
    )

    version_number: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    storage_key: Mapped[str] = mapped_column(
        String(1024),
        nullable=False,
        unique=True,
    )

    size_bytes: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False,
    )

    checksum: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )

    uploaded_by: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
