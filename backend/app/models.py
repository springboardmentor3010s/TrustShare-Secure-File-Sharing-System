import uuid
from .database import base
from sqlalchemy.orm import relationship
from sqlalchemy import DateTime
from datetime import datetime
from sqlalchemy import (
    Column,
    String,
    Boolean,
    SmallInteger,
    BigInteger,
    DateTime,
    Text,
    func,
    text,
    Integer
)
from sqlalchemy.dialects.postgresql import UUID, ARRAY
from sqlalchemy import ForeignKey


class Users(base):
    __tablename__ = 'users'

    id = Column(Integer,
        primary_key=True,
        index=True,
        autoincrement=True
    )

    # Basic user details
    username = Column(String(100), unique=True, nullable=False)
    email = Column(String(255), unique=True, nullable=False, index=True)
    role = Column(SmallInteger, nullable=False, default=0)
    password= Column(Text, nullable=False)
    mfa = Column(Boolean, default=False)
    oauth = Column(Boolean, default=False)

    files = relationship("Files", back_populates="user")


class Files(base):
    __tablename__ = "files"

    id = Column(Integer,
        primary_key=True,
        index=True,
        autoincrement=True
    )

    name = Column(String(255), nullable=False)
    type = Column(String(100), nullable=False)
    size = Column(BigInteger, nullable=False)

    storage_path = Column(Text, nullable=False)
    encrypted_key = Column(Text, nullable=True)
    encryption_key_id = Column(String(36), nullable=True)

    user_id = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=False
    )

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False
    )

    user = relationship("Users", back_populates="files")


class FilePermission(base):
    __tablename__ = "file_permissions"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    file_id = Column(Integer, ForeignKey("files.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    permission = Column(String(20), nullable=False, default="read")
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class ShareLink(base):
    __tablename__ = "share_links"

    id = Column(String(36), primary_key=True, index=True)
    file_id = Column(Integer, ForeignKey("files.id", ondelete="CASCADE"), nullable=False, index=True)
    owner_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    expires_at = Column(DateTime(timezone=True), nullable=False, index=True)
    revoked_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class ActivityLog(base):
    __tablename__ = "activity_logs"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    action = Column(String(100), nullable=False, index=True)
    details = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False, index=True)