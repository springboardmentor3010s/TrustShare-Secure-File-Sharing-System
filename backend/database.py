import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL
from sqlalchemy.orm import sessionmaker, declarative_base
from pymongo import MongoClient
import redis

Base = declarative_base()

# Load local environment variables when running outside Docker.
BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

# PostgreSQL connection
DATABASE_URL = URL.create(
    drivername="postgresql+pg8000",
    username=os.getenv("POSTGRES_USER"),
    password=os.getenv("POSTGRES_PASSWORD"),
    host=os.getenv("POSTGRES_HOST", "127.0.0.1"),
    port=int(os.getenv("POSTGRES_PORT", "5432")),
    database=os.getenv("POSTGRES_DB"),
).render_as_string(hide_password=False)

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
        results["postgresql"] = f"failed: {error}"

    try:
        mongo_client.admin.command("ping")
        results["mongodb"] = "connected"
    except Exception as error:
        results["mongodb"] = f"failed: {error}"

    try:
        redis_client.ping()
        results["redis"] = "connected"
    except Exception as error:
        results["redis"] = f"failed: {error}"

    return results


# Dependency for FastAPI database sessions
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()