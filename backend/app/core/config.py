
"""Centralized configuration for the TrustShare backend."""

from functools import lru_cache
from pathlib import Path
from urllib.parse import quote

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL


# Resolve the project root independently of the terminal location.
PROJECT_ROOT = Path(__file__).resolve().parents[3]
ENV_FILE = PROJECT_ROOT / ".env"


class Settings(BaseSettings):
    """Validated application and database settings."""

    model_config = SettingsConfigDict(
        env_file=ENV_FILE,
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application settings
    app_name: str = "TrustShare"
    app_environment: str = "development"
    app_debug: bool = False

    # PostgreSQL settings
    postgres_host: str = "127.0.0.1"
    postgres_port: int = Field(default=5432, ge=1, le=65535)
    postgres_user: str
    postgres_password: SecretStr
    postgres_db: str

    # MongoDB settings
    mongo_host: str = "127.0.0.1"
    mongo_port: int = Field(default=27017, ge=1, le=65535)
    mongo_initdb_root_username: str
    mongo_initdb_root_password: SecretStr
    mongo_database: str

    # Redis settings
    redis_host: str = "127.0.0.1"
    redis_port: int = Field(default=6379, ge=1, le=65535)
    redis_password: SecretStr
    redis_db: int = Field(default=0, ge=0, le=15)

    @field_validator(
        "postgres_password",
        "mongo_initdb_root_password",
        "redis_password",
    )
    @classmethod
    def validate_password(cls, value: SecretStr) -> SecretStr:
        """Reject empty, weak-length or placeholder credentials."""
        password = value.get_secret_value()

        if (
            len(password) < 16
            or password != password.strip()
            or password.lower() in {
                "replace_me",
                "password",
                "changeme",
            }
        ):
            raise ValueError(
                "Database password must contain at least "
                "16 characters and must not be a placeholder."
            )

        return value

    @property
    def postgres_url(self) -> URL:
        """Construct the SQLAlchemy PostgreSQL connection URL."""
        return URL.create(
            drivername="postgresql+psycopg",
            username=self.postgres_user,
            password=self.postgres_password.get_secret_value(),
            host=self.postgres_host,
            port=self.postgres_port,
            database=self.postgres_db,
        )

    @property
    def mongodb_url(self) -> str:
        """Construct an authenticated MongoDB connection URI."""
        username = quote(
            self.mongo_initdb_root_username, safe=""
        )
        password = quote(
            self.mongo_initdb_root_password.get_secret_value(),
            safe="",
        )
        database = quote(self.mongo_database, safe="")

        return (
            f"mongodb://{username}:{password}"
            f"@{self.mongo_host}:{self.mongo_port}"
            f"/{database}?authSource=admin"
        )

    @property
    def redis_url(self) -> str:
        """Construct an authenticated Redis connection URL."""
        password = quote(
            self.redis_password.get_secret_value(), safe=""
        )

        return (
            f"redis://:{password}"
            f"@{self.redis_host}:{self.redis_port}"
            f"/{self.redis_db}"
        )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Load and cache application settings."""
    return Settings()
