import base64
import os
import shutil
import tempfile
from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker

# Configure deterministic test environment before importing app modules
TEST_MASTER_KEY = base64.urlsafe_b64encode(b"0123456789abcdef0123456789abcdef").decode("utf-8")
os.environ["ENVIRONMENT"] = "test"
os.environ["JWT_SECRET_KEY"] = "test-jwt-secret-key-at-least-32-bytes-long-12345"
os.environ["ENCRYPTION_MASTER_KEY"] = TEST_MASTER_KEY
os.environ["STORAGE_PROVIDER"] = "local"
os.environ["ALLOW_DEV_FALLBACKS"] = "true"

from app.core.config import get_settings  # noqa: E402
from app.database.mongodb import mongo_store  # noqa: E402
from app.database.postgres import get_db  # noqa: E402
from app.database.redis import redis_store  # noqa: E402
from app.database.seed import seed_roles  # noqa: E402
from app.main import create_app  # noqa: E402
from app.models import Base  # noqa: E402


@pytest.fixture(scope="function")
def test_env(tmp_path) -> Generator[dict, None, None]:
    db_file = tmp_path / "test_trustshare.db"
    vault_dir = tmp_path / "vault"
    vault_dir.mkdir(parents=True, exist_ok=True)

    os.environ["DATABASE_URL"] = f"sqlite:///{db_file}"
    os.environ["LOCAL_VAULT_PATH"] = str(vault_dir)
    get_settings.cache_clear()
    mongo_store.reset_fallback_for_tests()
    redis_store.reset_fallback_for_tests()

    engine = create_engine(
        f"sqlite:///{db_file}",
        connect_args={"check_same_thread": False},
        future=True,
    )

    @event.listens_for(engine, "connect")
    def _fk_on(dbapi_conn, _rec):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(
        bind=engine,
        autocommit=False,
        autoflush=False,
        expire_on_commit=False,
        class_=Session,
    )

    with TestingSessionLocal() as db:
        seed_roles(db)

    app = create_app()

    def override_get_db() -> Generator[Session, None, None]:
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db

    with TestClient(app) as client:
        yield {
            "client": client,
            "session_factory": TestingSessionLocal,
            "vault_dir": vault_dir,
            "engine": engine,
        }

    app.dependency_overrides.clear()
    engine.dispose()
    if vault_dir.exists():
        shutil.rmtree(vault_dir, ignore_errors=True)
    get_settings.cache_clear()


@pytest.fixture
def client(test_env) -> TestClient:
    return test_env["client"]


@pytest.fixture
def db_session(test_env) -> Generator[Session, None, None]:
    session = test_env["session_factory"]()
    try:
        yield session
    finally:
        session.close()
