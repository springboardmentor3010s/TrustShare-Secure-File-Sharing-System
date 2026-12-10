"""Database setup: PostgreSQL (SQLAlchemy), MongoDB and Redis connections + tables."""
import os
from datetime import datetime

import redis
from pymongo import MongoClient
from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String, create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

POSTGRES_URL = os.getenv("POSTGRES_URL", "postgresql+psycopg2://trustshare:trustshare@localhost:5432/trustshare")
MONGO_URL = os.getenv("MONGO_URL", "mongodb://localhost:27017")
REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379")

# --- PostgreSQL: users, folders and file metadata ---
engine = create_engine(POSTGRES_URL)
SessionLocal = sessionmaker(bind=engine)
Base = declarative_base()

# --- MongoDB and Redis: connected now, used in later milestones (logs) / for sessions ---
mongo_db = MongoClient(MONGO_URL)["trustshare"]
redis_client = redis.Redis.from_url(REDIS_URL, decode_responses=True)


class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True)
    email = Column(String, unique=True, nullable=False)
    password_hash = Column(String, nullable=False)
    role = Column(String, default="user")  # "user" or "admin"
    created_at = Column(DateTime, default=datetime.utcnow)


class Folder(Base):
    __tablename__ = "folders"
    id = Column(Integer, primary_key=True)
    name = Column(String, nullable=False)
    owner_id = Column(Integer, ForeignKey("users.id"), nullable=False)


class StoredFile(Base):
    __tablename__ = "files"
    id = Column(Integer, primary_key=True)
    name = Column(String, nullable=False)          # original file name
    stored_name = Column(String, nullable=False)   # random name on disk
    content_type = Column(String)
    category = Column(String)                      # image / document / other
    size = Column(Integer)                         # bytes
    version = Column(Integer, default=1)
    folder_id = Column(Integer, ForeignKey("folders.id"), nullable=True)
    owner_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    file_key = Column(String)                      # per-file AES-256 key, locked with the master key
    key_created_at = Column(DateTime)              # when the current key was made (for rotation)
    created_at = Column(DateTime, default=datetime.utcnow)


class Share(Base):
    """A secure share link for one file (Milestone 2: sharing, permissions, expiry)."""
    __tablename__ = "shares"
    id = Column(Integer, primary_key=True)
    token = Column(String, unique=True, nullable=False, index=True)   # secret part of the link
    file_id = Column(Integer, ForeignKey("files.id", ondelete="CASCADE"), nullable=False)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    access_level = Column(String, default="anyone")  # anyone / logged_in / specific_user
    shared_with = Column(String)                     # email, only for specific_user
    expires_at = Column(DateTime, nullable=False)    # temporary access
    max_downloads = Column(Integer)                  # empty = unlimited
    download_count = Column(Integer, default=0)
    revoked = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)


def get_db():
    """FastAPI dependency: gives each request its own database session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
