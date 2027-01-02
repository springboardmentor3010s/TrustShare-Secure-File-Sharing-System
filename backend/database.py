import os
from dotenv import load_dotenv
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import sessionmaker, declarative_base
from pymongo import MongoClient
import redis
import logging

load_dotenv()

# PostgreSQL Database Configuration
engine = create_engine(os.getenv("DATABASE_URL"))

SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False
)
Base = declarative_base()

# MongoDB (Audit logs, activity records)[cite: 2]
mongo_client = MongoClient(os.getenv("MONGO_URL"))
mongo_db = mongo_client["trustshare_logs"]
audit_collection = mongo_db["audit_logs"]
activity_collection = mongo_db["activity_logs"]
notifications_collection = mongo_db["notifications"]

# Redis (Caching, sessions, tokens)
redis_client = redis.Redis.from_url(
    os.getenv("REDIS_URL"),
    decode_responses=True
)
logger = logging.getLogger(__name__)

# Function to create PostgreSQL tables
def init_db():
    Base.metadata.create_all(bind=engine)
    try:
        audit_collection.create_index([("timestamp", -1)])
        audit_collection.create_index([("action", 1), ("timestamp", -1)])
        audit_collection.create_index([("user_email", 1), ("timestamp", -1)])
        audit_collection.create_index([("user_id", 1), ("timestamp", -1)])
        activity_collection.create_index([("timestamp", -1)])
        activity_collection.create_index([("user_id", 1), ("timestamp", -1)])
        notifications_collection.create_index(
            [("dedupe_key", 1)],
            unique=True,
        )
        notifications_collection.create_index([("timestamp", -1)])
        notifications_collection.create_index([("read", 1), ("timestamp", -1)])
    except Exception:
        logger.exception("Could not initialize audit log indexes")

    existing_columns = {
        column["name"] for column in inspect(engine).get_columns("files")
    }

    with engine.begin() as connection:
        for column_name in (
            "wrapped_key",
            "encryption_version",
            "size_bytes",
            "current_version",
            "current_version_created_at",
        ):
            if column_name in existing_columns:
                continue

            column_type = Base.metadata.tables["files"].columns[
                column_name
            ].type.compile(dialect=engine.dialect)
            connection.execute(text(
                f"ALTER TABLE files ADD COLUMN {column_name} {column_type}"
            ))
        if "category" not in existing_columns:
            connection.execute(text(
                "ALTER TABLE files ADD COLUMN category "
                "VARCHAR(100) NOT NULL DEFAULT 'General'"
            ))
        connection.execute(text(
            "UPDATE files SET current_version = 1 "
            "WHERE current_version IS NULL"
        ))
        connection.execute(text(
            "UPDATE files SET current_version_created_at = created_at "
            "WHERE current_version_created_at IS NULL"
        ))
        connection.execute(text(
            "UPDATE files SET category = 'General' WHERE category IS NULL"
        ))
        if "file_share_links" in inspect(engine).get_table_names():
            link_columns = {
                column["name"]
                for column in inspect(engine).get_columns("file_share_links")
            }
            if "permission" not in link_columns:
                connection.execute(text(
                    "ALTER TABLE file_share_links "
                    "ADD COLUMN permission VARCHAR(32) NOT NULL DEFAULT 'download'"
                ))
        if "organizations" in inspect(engine).get_table_names():
            organization_columns = {
                column["name"]
                for column in inspect(engine).get_columns("organizations")
            }
            for column_name, column_sql in (
                ("contact_email", "VARCHAR"),
                ("contact_phone", "VARCHAR(50)"),
                ("address", "VARCHAR(500)"),
            ):
                if column_name not in organization_columns:
                    connection.execute(text(
                        f"ALTER TABLE organizations ADD COLUMN {column_name} {column_sql}"
                    ))
