import os
import shutil
from abc import ABC, abstractmethod
from pathlib import Path
from tempfile import SpooledTemporaryFile
from typing import BinaryIO

from botocore.exceptions import BotoCoreError, ClientError

from app.core.config import get_settings
from app.core.exceptions import StorageOperationError
from app.integrations.aws_s3 import create_s3_client

SPOOLED_MEM_LIMIT = 4 * 1024 * 1024


class StorageProvider(ABC):
    """Abstract cloud/object storage adapter for encrypted blobs only."""

    @property
    @abstractmethod
    def provider_name(self) -> str:
        raise NotImplementedError

    @abstractmethod
    def upload_encrypted_file(self, object_key: str, data_stream: BinaryIO, content_length: int) -> None:
        raise NotImplementedError

    @abstractmethod
    def download_encrypted_file(self, object_key: str) -> BinaryIO:
        raise NotImplementedError

    @abstractmethod
    def delete_file(self, object_key: str) -> None:
        raise NotImplementedError

    @abstractmethod
    def check_file_exists(self, object_key: str) -> bool:
        raise NotImplementedError

    @abstractmethod
    def get_object_metadata(self, object_key: str) -> dict:
        raise NotImplementedError


class S3StorageProvider(StorageProvider):
    """AWS S3 private-bucket encrypted object storage via boto3."""

    def __init__(self) -> None:
        settings = get_settings()
        self.bucket_name = settings.AWS_S3_BUCKET_NAME
        self.acl = settings.AWS_S3_ACL.strip()
        self.client = create_s3_client()

    @property
    def provider_name(self) -> str:
        return "s3"

    def upload_encrypted_file(self, object_key: str, data_stream: BinaryIO, content_length: int) -> None:
        try:
            data_stream.seek(0)
            put_kwargs: dict = {
                "Bucket": self.bucket_name,
                "Key": object_key,
                "Body": data_stream,
                "ContentLength": content_length,
                "ContentType": "application/octet-stream",
                "ServerSideEncryption": "AES256",
                "Metadata": {
                    "trustshare-cipher": "aes-256-gcm",
                    "trustshare-format": "TSAEAD1",
                },
            }
            if self.acl:
                put_kwargs["ACL"] = self.acl
            self.client.put_object(**put_kwargs)
        except (BotoCoreError, ClientError) as exc:
            raise StorageOperationError("Failed to upload encrypted object to AWS S3.") from exc

    def download_encrypted_file(self, object_key: str) -> BinaryIO:
        try:
            response = self.client.get_object(Bucket=self.bucket_name, Key=object_key)
            spooled = SpooledTemporaryFile(max_size=SPOOLED_MEM_LIMIT, mode="w+b")
            body = response["Body"]
            try:
                while chunk := body.read(1024 * 1024):
                    spooled.write(chunk)
            finally:
                body.close()
            spooled.seek(0)
            return spooled
        except ClientError as exc:
            code = exc.response.get("Error", {}).get("Code", "")
            if code in {"NoSuchKey", "404"}:
                raise StorageOperationError("Encrypted object was not found in AWS S3.") from exc
            raise StorageOperationError("Failed to retrieve encrypted object from AWS S3.") from exc
        except BotoCoreError as exc:
            raise StorageOperationError("AWS S3 connection error during retrieval.") from exc

    def delete_file(self, object_key: str) -> None:
        try:
            self.client.delete_object(Bucket=self.bucket_name, Key=object_key)
        except (BotoCoreError, ClientError) as exc:
            raise StorageOperationError("Failed to delete object from AWS S3.") from exc

    def check_file_exists(self, object_key: str) -> bool:
        try:
            self.client.head_object(Bucket=self.bucket_name, Key=object_key)
            return True
        except ClientError:
            return False

    def get_object_metadata(self, object_key: str) -> dict:
        try:
            resp = self.client.head_object(Bucket=self.bucket_name, Key=object_key)
            return {
                "content_length": resp.get("ContentLength", 0),
                "etag": resp.get("ETag", "").strip('"'),
                "server_side_encryption": resp.get("ServerSideEncryption"),
                "version_id": resp.get("VersionId"),
            }
        except (BotoCoreError, ClientError) as exc:
            raise StorageOperationError("Failed to fetch object metadata from AWS S3.") from exc


class LocalEncryptedStorageProvider(StorageProvider):
    """
    Private local encrypted vault adapter for local development without AWS credentials.
    Stores ONLY AES-256-GCM ciphertext; enforces strict directory boundary confinement.
    """

    def __init__(self, vault_root: str | None = None) -> None:
        settings = get_settings()
        root = vault_root or settings.LOCAL_VAULT_PATH
        self.base_dir = Path(root).resolve()
        self.base_dir.mkdir(parents=True, exist_ok=True)

    @property
    def provider_name(self) -> str:
        return "local"

    def _resolve_confined_path(self, object_key: str) -> Path:
        if not object_key or ".." in object_key or object_key.startswith("/"):
            raise StorageOperationError("Invalid storage object key.")
        target = (self.base_dir / object_key).resolve()
        base_str = str(self.base_dir)
        target_str = str(target)
        if not target_str.startswith(base_str + os.sep):
            raise StorageOperationError("Storage path escaped confined vault boundary.")
        return target

    def upload_encrypted_file(self, object_key: str, data_stream: BinaryIO, content_length: int) -> None:
        target = self._resolve_confined_path(object_key)
        target.parent.mkdir(parents=True, exist_ok=True)
        data_stream.seek(0)
        with open(target, "wb") as f:
            shutil.copyfileobj(data_stream, f, length=1024 * 1024)

    def download_encrypted_file(self, object_key: str) -> BinaryIO:
        target = self._resolve_confined_path(object_key)
        if not target.is_file():
            raise StorageOperationError("Encrypted object missing from storage vault.")
        spooled = SpooledTemporaryFile(max_size=SPOOLED_MEM_LIMIT, mode="w+b")
        with open(target, "rb") as f:
            shutil.copyfileobj(f, spooled, length=1024 * 1024)
        spooled.seek(0)
        return spooled

    def delete_file(self, object_key: str) -> None:
        target = self._resolve_confined_path(object_key)
        if target.is_file():
            target.unlink()

    def check_file_exists(self, object_key: str) -> bool:
        target = self._resolve_confined_path(object_key)
        return target.is_file()

    def get_object_metadata(self, object_key: str) -> dict:
        target = self._resolve_confined_path(object_key)
        if not target.is_file():
            raise StorageOperationError("Encrypted object missing from storage vault.")
        stat = target.stat()
        return {"content_length": stat.st_size, "provider": "local"}


class StorageService:
    def __init__(self, provider: StorageProvider | None = None) -> None:
        if provider is not None:
            self._provider = provider
        else:
            settings = get_settings()
            if settings.STORAGE_PROVIDER == "s3":
                self._provider = S3StorageProvider()
            else:
                self._provider = LocalEncryptedStorageProvider()

    @property
    def provider_name(self) -> str:
        return self._provider.provider_name

    def upload_encrypted_file(self, object_key: str, data_stream: BinaryIO, content_length: int) -> None:
        self._provider.upload_encrypted_file(object_key, data_stream, content_length)

    def download_encrypted_file(self, object_key: str) -> BinaryIO:
        return self._provider.download_encrypted_file(object_key)

    def delete_file(self, object_key: str) -> None:
        self._provider.delete_file(object_key)

    def check_file_exists(self, object_key: str) -> bool:
        return self._provider.check_file_exists(object_key)

    def get_object_metadata(self, object_key: str) -> dict:
        return self._provider.get_object_metadata(object_key)

    @staticmethod
    def get_storage_posture() -> dict[str, object]:
        settings = get_settings()
        if settings.STORAGE_PROVIDER == "s3":
            configured = bool(
                settings.AWS_S3_BUCKET_NAME
                and settings.AWS_ACCESS_KEY_ID
                and settings.AWS_SECRET_ACCESS_KEY
            )
            return {
                "provider": "s3",
                "configured": configured,
                "region": settings.AWS_REGION,
                "bucket_configured": bool(settings.AWS_S3_BUCKET_NAME),
                "custom_endpoint": bool(settings.AWS_S3_ENDPOINT_URL),
                "key_provider": settings.KEY_PROVIDER,
            }
        return {
            "provider": "local",
            "configured": True,
            "vault_initialized": Path(settings.LOCAL_VAULT_PATH).exists(),
            "key_provider": settings.KEY_PROVIDER,
        }
