import base64
import os
import secrets
from functools import lru_cache
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    ENVIRONMENT: Literal["development", "test", "staging", "production"] = "development"
    APP_NAME: str = "TrustShare"
    APP_VERSION: str = "3.0.0"
    API_V1_PREFIX: str = "/api/v1"
    CORS_ORIGINS: str = "http://localhost:3000,http://127.0.0.1:3000"

    # Databases
    DATABASE_URL: str = Field(
        default="sqlite:///./trustshare_dev.db",
        description="SQLAlchemy database URL (PostgreSQL in production/Docker).",
    )
    MONGODB_URL: str = "mongodb://localhost:27017"
    MONGODB_DB_NAME: str = "trustshare_audit"
    MONGODB_AUDIT_RETENTION_DAYS: int = 365
    REDIS_URL: str = "redis://localhost:6379/0"

    # Security & JWT
    JWT_SECRET_KEY: str = ""
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    # Encryption & KMS
    KEY_PROVIDER: Literal["local", "aws_kms"] = "local"
    ENCRYPTION_MASTER_KEY: str = ""
    ENCRYPTION_KEY_VERSION: str = "v1"
    AWS_KMS_KEY_ID: str = ""

    # Cloud Storage
    STORAGE_PROVIDER: Literal["s3", "local"] = "local"
    AWS_REGION: str = "us-east-1"
    AWS_ACCESS_KEY_ID: str = ""
    AWS_SECRET_ACCESS_KEY: str = ""
    AWS_S3_BUCKET_NAME: str = ""
    AWS_S3_ENDPOINT_URL: str = ""
    AWS_S3_ACL: str = ""
    LOCAL_VAULT_PATH: str = "./storage_vault"

    # SMTP Email Notifications (optional; failures never block core workflows)
    SMTP_ENABLED: bool = False
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USERNAME: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM_EMAIL: str = "noreply@trustshare.local"
    SMTP_USE_TLS: bool = True
    SMTP_TIMEOUT_SECONDS: int = 5

    # Rule-based Security Alert Thresholds
    SECURITY_WINDOW_SECONDS: int = 300
    ALERT_FAILED_LOGIN_THRESHOLD: int = 3
    ALERT_UNAUTHORIZED_ACCESS_THRESHOLD: int = 2
    ALERT_EXPIRED_LINK_THRESHOLD: int = 2
    ALERT_REVOKED_LINK_THRESHOLD: int = 1
    ALERT_UNUSUAL_DOWNLOAD_THRESHOLD: int = 10
    ALERT_ABNORMAL_SHARING_THRESHOLD: int = 10

    # Policies
    MAX_UPLOAD_SIZE_BYTES: int = 104_857_600  # 100 MiB
    DEFAULT_STORAGE_QUOTA_BYTES: int = 1_073_741_824  # 1 GiB
    ENCRYPTION_CHUNK_SIZE_BYTES: int = 1_048_576  # 1 MiB
    RATE_LIMIT_REQUESTS_PER_MINUTE: int = 120
    ALLOW_DEV_FALLBACKS: bool = False

    # Ephemeral runtime secrets generated strictly in memory for dev/test when unset
    _ephemeral_jwt_secret: str = ""
    _ephemeral_master_key: str = ""

    @model_validator(mode="after")
    def validate_security_configuration(self) -> "Settings":
        # Normalize Render/Neon/Railway Postgres URLs for SQLAlchemy 2 + psycopg2
        if self.DATABASE_URL.startswith("postgres://"):
            self.DATABASE_URL = self.DATABASE_URL.replace("postgres://", "postgresql+psycopg2://", 1)
        elif self.DATABASE_URL.startswith("postgresql://"):
            self.DATABASE_URL = self.DATABASE_URL.replace("postgresql://", "postgresql+psycopg2://", 1)

        is_strict = self.ENVIRONMENT in {"staging", "production"}

        if is_strict:
            if not self.JWT_SECRET_KEY or len(self.JWT_SECRET_KEY) < 32:
                raise ValueError(
                    "JWT_SECRET_KEY must be set to at least 32 characters in staging/production."
                )
            if self.DATABASE_URL.startswith("sqlite"):
                raise ValueError("PostgreSQL DATABASE_URL is required in staging/production.")
            if self.KEY_PROVIDER == "local" and not self.ENCRYPTION_MASTER_KEY:
                raise ValueError(
                    "ENCRYPTION_MASTER_KEY is required when KEY_PROVIDER=local in staging/production."
                )
            if self.KEY_PROVIDER == "aws_kms" and not self.AWS_KMS_KEY_ID:
                raise ValueError("AWS_KMS_KEY_ID is required when KEY_PROVIDER=aws_kms.")
            if self.ALLOW_DEV_FALLBACKS:
                raise ValueError("ALLOW_DEV_FALLBACKS must be false in staging/production.")

        # Validate master key format if provided
        if self.ENCRYPTION_MASTER_KEY:
            raw = self.decode_master_key(self.ENCRYPTION_MASTER_KEY)
            if len(raw) != 32:
                raise ValueError("ENCRYPTION_MASTER_KEY must decode to exactly 32 bytes (256 bits).")

        return self

    @staticmethod
    def decode_master_key(encoded: str) -> bytes:
        try:
            # Support URL-safe base64, standard base64, or 64-char hex
            if len(encoded) == 64 and all(c in "0123456789abcdefABCDEF" for c in encoded):
                return bytes.fromhex(encoded)
            padded = encoded + "=" * (-len(encoded) % 4)
            return base64.urlsafe_b64decode(padded.encode("utf-8"))
        except Exception as exc:
            raise ValueError("ENCRYPTION_MASTER_KEY must be valid base64 or 64-char hex.") from exc

    def get_jwt_secret(self) -> str:
        if self.JWT_SECRET_KEY:
            return self.JWT_SECRET_KEY
        if not self._ephemeral_jwt_secret:
            self._ephemeral_jwt_secret = secrets.token_urlsafe(48)
        return self._ephemeral_jwt_secret

    def get_master_key_bytes(self) -> bytes:
        if self.ENCRYPTION_MASTER_KEY:
            return self.decode_master_key(self.ENCRYPTION_MASTER_KEY)
        if not self._ephemeral_master_key:
            # Persist ephemeral dev key only if explicitly in dev/test; keep in memory by default
            self._ephemeral_master_key = base64.urlsafe_b64encode(os.urandom(32)).decode("utf-8")
        return self.decode_master_key(self._ephemeral_master_key)

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip().rstrip("/") for origin in self.CORS_ORIGINS.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
