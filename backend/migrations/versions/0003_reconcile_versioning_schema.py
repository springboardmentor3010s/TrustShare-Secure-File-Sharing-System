"""Reconcile versioning columns and file_versions table for existing dev databases.

Revision ID: 0003_reconcile_versioning
Revises: 0002_milestone2_crypto
Create Date: 2026-12-02 18:00:00.000000
"""
from typing import Sequence, Union
import uuid

import sqlalchemy as sa
from alembic import op

revision: str = "0003_reconcile_versioning"
down_revision: Union[str, None] = "0002_milestone2_crypto"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())

    if "files" in tables:
        file_cols = {c["name"] for c in inspector.get_columns("files")}
        if "current_version" not in file_cols:
            with op.batch_alter_table("files") as batch_op:
                batch_op.add_column(
                    sa.Column("current_version", sa.Integer(), nullable=False, server_default="1")
                )

    if "encryption_metadata" in tables:
        enc_cols = {c["name"] for c in inspector.get_columns("encryption_metadata")}
        if "version_number" not in enc_cols:
            with op.batch_alter_table("encryption_metadata") as batch_op:
                batch_op.add_column(
                    sa.Column("version_number", sa.Integer(), nullable=False, server_default="1")
                )

        existing_uqs = {uq["name"] for uq in inspector.get_unique_constraints("encryption_metadata")}
        existing_indexes = {idx["name"] for idx in inspector.get_indexes("encryption_metadata")}
        if "uq_encryption_file_version" not in existing_uqs and "uq_encryption_file_version" not in existing_indexes:
            with op.batch_alter_table("encryption_metadata") as batch_op:
                batch_op.create_unique_constraint(
                    "uq_encryption_file_version", ["file_id", "version_number"]
                )

    if "file_versions" not in tables:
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

    # Backfill initial v1 file_versions rows for any pre-existing files missing version history
    rows = bind.execute(
        sa.text(
            """
            SELECT f.id, f.owner_id, f.storage_object_key, f.file_size, f.content_type,
                   f.created_at, em.id AS enc_id
            FROM files f
            JOIN encryption_metadata em ON em.file_id = f.id AND em.version_number = 1
            LEFT JOIN file_versions fv ON fv.file_id = f.id AND fv.version_number = 1
            WHERE fv.id IS NULL
            """
        )
    ).fetchall()

    for row in rows:
        bind.execute(
            sa.text(
                """
                INSERT INTO file_versions (
                    id, file_id, version_number, storage_object_key,
                    file_size, content_type, encryption_metadata_id,
                    uploaded_by, created_at
                ) VALUES (
                    :id, :file_id, 1, :storage_object_key,
                    :file_size, :content_type, :encryption_metadata_id,
                    :uploaded_by, :created_at
                )
                """
            ),
            {
                "id": str(uuid.uuid4()).replace("-", "") if len(str(row.id)) == 32 else str(uuid.uuid4()),
                "file_id": row.id,
                "storage_object_key": row.storage_object_key,
                "file_size": row.file_size,
                "content_type": row.content_type,
                "encryption_metadata_id": row.enc_id,
                "uploaded_by": row.owner_id,
                "created_at": row.created_at,
            },
        )


def downgrade() -> None:
    # Reconciliation migration is non-destructive on downgrade.
    pass
