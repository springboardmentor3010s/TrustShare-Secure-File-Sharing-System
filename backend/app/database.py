import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker

load_dotenv(Path(__file__).with_name(".env"))
DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/mydb")
engine = create_engine(DATABASE_URL)
base = declarative_base()
session = sessionmaker(autoflush=False, autocommit=False, bind=engine)


def init_db():
    base.metadata.create_all(bind=engine)


def ensure_file_security_schema():
    """Add security columns to databases created before the encryption upgrade."""
    from sqlalchemy import inspect, text

    inspector = inspect(engine)
    if not inspector.has_table("files"):
        return

    existing = {column["name"] for column in inspector.get_columns("files")}
    with engine.begin() as connection:
        if "encrypted_key" not in existing:
            connection.execute(text("ALTER TABLE files ADD COLUMN encrypted_key TEXT"))
        if "encryption_key_id" not in existing:
            connection.execute(text("ALTER TABLE files ADD COLUMN encryption_key_id VARCHAR(36)"))


def get_db():
    db = session()
    try:
        yield db
    finally:
        db.close()
