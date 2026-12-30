import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL, make_url
from sqlalchemy.orm import sessionmaker, declarative_base
from pymongo import MongoClient
import redis


Base = declarative_base()

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


# PostgreSQL connection
cloud_database_url = os.getenv("DATABASE_URL", "").strip()

if cloud_database_url:
    # Cloud PostgreSQL - Neon
    database_url = make_url(cloud_database_url).set(
        drivername="postgresql+psycopg"
    )

    if "sslmode" not in database_url.query:
        database_url = database_url.update_query_dict(
            {"sslmode": "require"}
        )

else:
    # Local PostgreSQL - Docker
    database_url = URL.create(
        drivername="postgresql+pg8000",
        username=os.getenv("POSTGRES_USER"),
        password=os.getenv("POSTGRES_PASSWORD"),
        host=os.getenv("POSTGRES_HOST", "127.0.0.1"),
        port=int(os.getenv("POSTGRES_PORT", "5432")),
        database=os.getenv("POSTGRES_DB"),
    )

DATABASE_URL = database_url.render_as_string(
    hide_password=False
)

engine = create_engine(
    DATABASE_URL,
    pool_pre_ping=True
)

SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine
)


# MongoDB connection
mongodb_uri = os.getenv("MONGODB_URI", "").strip()

if mongodb_uri:
    # Cloud MongoDB - Atlas
    mongo_client = MongoClient(
        mongodb_uri,
        serverSelectionTimeoutMS=5000
    )
else:
    # Local MongoDB - Docker
    mongo_client = MongoClient(
        host=os.getenv("MONGO_HOST", "127.0.0.1"),
        port=int(os.getenv("MONGO_PORT", "27017")),
        username=os.getenv("MONGO_INITDB_ROOT_USERNAME"),
        password=os.getenv("MONGO_INITDB_ROOT_PASSWORD"),
        authSource="admin",
        serverSelectionTimeoutMS=5000
    )

mongo_db = mongo_client["trustshare_logs"]
activity_collection = mongo_db["activities"]


# Redis connection
redis_url = os.getenv("REDIS_URL", "").strip()

if redis_url:
    # Cloud Redis - Render
    redis_client = redis.Redis.from_url(
        redis_url,
        decode_responses=True,
        socket_connect_timeout=5,
        socket_timeout=5
    )
else:
    # Local Redis - Docker
    redis_client = redis.Redis(
        host=os.getenv("REDIS_HOST", "127.0.0.1"),
        port=int(os.getenv("REDIS_PORT", "6379")),
        password=os.getenv("REDIS_PASSWORD"),
        decode_responses=True,
        socket_connect_timeout=5
    )


# Database connection test
def check_connections():
    results = {}

    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        results["postgresql"] = "connected"
    except Exception as error:
        results["postgresql"] = f"failed: {type(error).__name__}"

    try:
        mongo_client.admin.command("ping")
        results["mongodb"] = "connected"
    except Exception as error:
        results["mongodb"] = f"failed: {type(error).__name__}"

    try:
        redis_client.ping()
        results["redis"] = "connected"
    except Exception as error:
        results["redis"] = f"failed: {type(error).__name__}"

    return results


# Dependency for FastAPI database sessions
def get_db():
    db = SessionLocal()

    try:
        yield db
    finally:
        db.close()