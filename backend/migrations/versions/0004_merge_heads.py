"""Merge parallel 0003 migration heads into a single linear head.

Revision ID: 0004_merge_heads
Revises: 0003_milestone3_monitoring, 0003_reconcile_versioning
Create Date: 2026-12-26 00:00:00.000000
"""
from typing import Sequence, Union

revision: str = "0004_merge_heads"
down_revision: Union[str, Sequence[str], None] = (
    "0003_milestone3_monitoring",
    "0003_reconcile_versioning",
)
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
