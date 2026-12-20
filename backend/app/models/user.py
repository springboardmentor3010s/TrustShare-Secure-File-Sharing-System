
"""User account and authentication database model."""

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Index,
    String,
    Text,
    UniqueConstraint,
    false,
    text,
    true,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.postgres import Base
from app.models.common import (
    TimestampMixin,
    UUIDPrimaryKeyMixin,
)


class User(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Registered TrustShare user."""

    __tablename__ = "users"

    __table_args__ = (
        CheckConstraint(
            "role IN ('user', 'admin')",
            name="ck_users_valid_role",
        ),
        CheckConstraint(
            "length(trim(full_name)) > 0",
            name="ck_users_nonempty_name",
        ),
        CheckConstraint(
            """
            (oauth_provider IS NULL AND oauth_subject IS NULL)
            OR
            (oauth_provider IS NOT NULL AND oauth_subject IS NOT NULL)
            """,
            name="ck_users_oauth_identity",
        ),
        CheckConstraint(
            "password_hash IS NOT NULL OR oauth_subject IS NOT NULL",
            name="ck_users_authentication_method",
        ),
        CheckConstraint(
            "NOT mfa_enabled OR mfa_secret_encrypted IS NOT NULL",
            name="ck_users_mfa_secret",
        ),
        UniqueConstraint(
            "oauth_provider",
            "oauth_subject",
            name="uq_users_oauth_identity",
        ),
        Index(
            "uq_users_email_lower",
            text("lower(email)"),
            unique=True,
        ),
    )

    full_name: Mapped[str] = mapped_column(
        String(150),
        nullable=False,
    )

    email: Mapped[str] = mapped_column(
        String(254),
        nullable=False,
    )

    password_hash: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
    )

    role: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="user",
        server_default="user",
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=true(),
    )

    is_verified: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=false(),
    )

    mfa_enabled: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=false(),
    )

    mfa_secret_encrypted: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    oauth_provider: Mapped[str | None] = mapped_column(
        String(50),
        nullable=True,
    )

    oauth_subject: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
    )
