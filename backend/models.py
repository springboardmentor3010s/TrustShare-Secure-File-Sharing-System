
from sqlalchemy import (
    Column,
    BigInteger,
    Integer,
    String,
    Text,
    Boolean,
    DateTime,
    ForeignKey,
    func
)
from sqlalchemy.orm import relationship

from database import Base


class Role(Base):
    __tablename__ = "roles"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(50), unique=True, nullable=False)


class User(Base):
    __tablename__ = "users"

    id = Column(BigInteger, primary_key=True, index=True)
    name = Column(String(100), nullable=False)
    email = Column(String(255), unique=True, nullable=False, index=True)
    password_hash = Column(Text, nullable=False)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, server_default=func.now())

    roles = relationship("Role", secondary="user_roles", lazy="joined")


class UserRole(Base):
    __tablename__ = "user_roles"

    user_id = Column(
        BigInteger,
        ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True
    )
    role_id = Column(
        Integer,
        ForeignKey("roles.id", ondelete="CASCADE"),
        primary_key=True
    )

class Organization(Base):
    __tablename__ = "organizations"

    id = Column(BigInteger, primary_key=True, index=True)

    name = Column(String(150), nullable=False)

    created_by = Column(
        BigInteger,
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False
    )

    created_at = Column(
        DateTime,
        server_default=func.now()
    )


class OrganizationMembership(Base):
    __tablename__ = "organization_memberships"

    organization_id = Column(
        BigInteger,
        ForeignKey("organizations.id", ondelete="CASCADE"),
        primary_key=True
    )

    user_id = Column(
        BigInteger,
        ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True
    )

    # Organization Admin or Organization Member
    role = Column(
        String(30),
        nullable=False,
        default="Organization Admin"
    )

    status = Column(
        String(20),
        nullable=False,
        default="active"
    )

    joined_at = Column(
        DateTime,
        server_default=func.now()
    )


class Folder(Base):
    __tablename__ = "folders"

    id = Column(BigInteger, primary_key=True, index=True)
    user_id = Column(
        BigInteger,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False
    )
    organization_id = Column(
    BigInteger,
    ForeignKey("organizations.id", ondelete="CASCADE"),
    nullable=True,
    index=True
    )
    parent_folder_id = Column(
        BigInteger,
        ForeignKey("folders.id", ondelete="CASCADE"),
        nullable=True
    )
    name = Column(String(255), nullable=False)
    created_at = Column(DateTime, server_default=func.now())

class File(Base):
    __tablename__ = "files"

    id = Column(BigInteger, primary_key=True, index=True)
    user_id = Column(
        BigInteger,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False
    )
    organization_id = Column(
    BigInteger,
    ForeignKey("organizations.id", ondelete="CASCADE"),
    nullable=True,
    index=True
    )
    folder_id = Column(
        BigInteger,
        ForeignKey("folders.id", ondelete="SET NULL"),
        nullable=True
    )
    original_filename = Column(String(255), nullable=False)
    storage_key = Column(String(500), unique=True, nullable=False)
    content_type = Column(String(150))
    file_size = Column(BigInteger, nullable=False)
    created_at = Column(DateTime, server_default=func.now())
class ActivityLog(Base):
    __tablename__ = "activity_logs"

    id = Column(BigInteger, primary_key=True, index=True)

    user_id = Column(
        BigInteger,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False
    )

    action = Column(String(50), nullable=False)

    description = Column(Text, nullable=False)

    file_id = Column(
        BigInteger,
        ForeignKey("files.id", ondelete="SET NULL"),
        nullable=True
    )

    folder_id = Column(
        BigInteger,
        ForeignKey("folders.id", ondelete="SET NULL"),
        nullable=True
    )

    created_at = Column(DateTime, server_default=func.now())


class Share(Base):
    __tablename__ = "shares"

    id = Column(BigInteger, primary_key=True, index=True)

    file_id = Column(
        BigInteger,
        ForeignKey("files.id", ondelete="CASCADE"),
        nullable=False
    )

    owner_id = Column(
        BigInteger,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False
    )
    recipient_user_id = Column(
    BigInteger,
    ForeignKey("users.id", ondelete="CASCADE"),
    nullable=True,
    index=True
    )

    token_hash = Column(Text, unique=True, nullable=False)
    permission = Column(String(20), nullable=False)
    expires_at = Column(DateTime, nullable=True)
    is_revoked = Column(Boolean, default=False)
    created_at = Column(DateTime, server_default=func.now())


class ShareAccess(Base):
    __tablename__ = "share_access"

    id = Column(BigInteger, primary_key=True, index=True)

    share_id = Column(
        BigInteger,
        ForeignKey("shares.id", ondelete="CASCADE"),
        nullable=False
    )

    accessed_at = Column(DateTime, server_default=func.now())
    action = Column(String(50), nullable=False)
    ip_address = Column(String(45), nullable=True)

class SecurityEvent(Base):
    __tablename__ = "security_events"

    id = Column(BigInteger, primary_key=True, index=True)

    user_id = Column(
        BigInteger,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True
    )

    event_type = Column(String(50), nullable=False)

    attempted_email = Column(String(255), nullable=True)

    description = Column(Text, nullable=False)

    created_at = Column(DateTime, server_default=func.now())


class Notification(Base):
    __tablename__ = "notifications"

    id = Column(BigInteger, primary_key=True, index=True)

    user_id = Column(
        BigInteger,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )

    title = Column(String(200), nullable=False)

    message = Column(Text, nullable=False)

    notification_type = Column(String(50), nullable=False)

    is_read = Column(Boolean, default=False, nullable=False)

    reference_type = Column(String(50), nullable=True)

    reference_id = Column(BigInteger, nullable=True)

    dedupe_key = Column(String(255), unique=True, nullable=True)

    created_at = Column(DateTime, server_default=func.now(), index=True)
