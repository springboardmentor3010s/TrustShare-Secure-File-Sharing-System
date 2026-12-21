"""Milestone 2 extensions: encryption_metadata and file_versions tables.

Revision ID: 0002_milestone2_crypto
Revises: 0001_milestone1_core
Create Date: 2026-12-02 00:05:00.000000
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0002_milestone2_crypto"
down_revision: Union[str, None] = "0001_milestone1_core"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "encryption_metadata",
        sa.Column("id", sa.Uuid(as_uuid=False), nullable=False),
        sa.Column("file_id", sa.Uuid(as_uuid=False), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("algorithm", sa.String(length=32), nullable=False),
        sa.Column("nonce", sa.LargeBinary(length=32), nullable=False),
        sa.Column("wrapped_encryption_key", sa.LargeBinary(length=512), nullable=False),
        sa.Column("key_version", sa.String(length=64), nullable=False),
        sa.Column("format_version", sa.String(length=32), nullable=False),
        sa.Column("chunk_size", sa.Integer(), nullable=False),
        sa.Column("total_chunks", sa.Integer(), nullable=False),
        sa.Column("authentication_tag", sa.LargeBinary(length=64), nullable=True),
        sa.Column("plaintext_sha256", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["file_id"], ["files.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("file_id", "version_number", name="uq_encryption_file_version"),
    )
    op.create_index("ix_encryption_metadata_file_id", "encryption_metadata", ["file_id"], unique=False)

    op.create_table(
        "file_versions",
        sa.Column("id", sa.Uuid(as_uuid=False), nullable=False),
        sa.Column("file_id", sa.Uuid(as_uuid=False), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("storage_object_key", sa.String(length=512), nullable=False),
        sa.Column("file_size", sa.BigInteger(), nullable=False),
        sa.Column("content_type", sa.String(length=150), nullable=False),
        sa.Column("encryption_metadata_id", sa.Uuid(as_uuid=False), nullable=False),
        sa.Column("uploaded_by", sa.Uuid(as_uuid=False), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["encryption_metadata_id"], ["encryption_metadata.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["file_id"], ["files.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["uploaded_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("file_id", "version_number", name="uq_file_version_number"),
    )
    op.create_index("ix_file_versions_file_id", "file_versions", ["file_id"], unique=False)


def downgrade() -> None:
    op.drop_table("file_versions")
    op.drop_table("encryption_metadata")
