import os
from abc import ABC, abstractmethod

import boto3
from botocore.exceptions import BotoCoreError, ClientError
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.core.config import get_settings
from app.core.constants import DEK_BYTES, GCM_NONCE_BYTES
from app.core.exceptions import EncryptionError, StorageConfigurationError


class KeyProvider(ABC):
    """Abstract Key Encryption Key (KEK) provider for envelope encryption."""

    @property
    @abstractmethod
    def key_version(self) -> str:
        raise NotImplementedError

    @abstractmethod
    def wrap_data_key(self, plaintext_dek: bytes, file_id: str) -> bytes:
        raise NotImplementedError

    @abstractmethod
    def unwrap_data_key(self, wrapped_dek: bytes, file_id: str, key_version: str) -> bytes:
        raise NotImplementedError


class LocalMasterKeyProvider(KeyProvider):
    """
    Wraps per-file 256-bit DEKs using AES-256-GCM under the server-side master key.
    Wire format: 12-byte wrap_nonce || AESGCM(master_key, wrap_nonce, dek, aad=file_id)
    """

    def __init__(self, master_key: bytes, version: str = "v1") -> None:
        if len(master_key) != DEK_BYTES:
            raise EncryptionError("Master key must be 256 bits (32 bytes).")
        self._master_key = master_key
        self._version = version

    @property
    def key_version(self) -> str:
        return self._version

    def wrap_data_key(self, plaintext_dek: bytes, file_id: str) -> bytes:
        if len(plaintext_dek) != DEK_BYTES:
            raise EncryptionError("Data encryption key must be 256 bits.")
        wrap_nonce = os.urandom(GCM_NONCE_BYTES)
        aesgcm = AESGCM(self._master_key)
        aad = f"trustshare-dek-wrap:{file_id}:{self._version}".encode("utf-8")
        wrapped = aesgcm.encrypt(wrap_nonce, plaintext_dek, aad)
        return wrap_nonce + wrapped

    def unwrap_data_key(self, wrapped_dek: bytes, file_id: str, key_version: str) -> bytes:
        if len(wrapped_dek) <= GCM_NONCE_BYTES + 16:
            raise EncryptionError("Corrupted wrapped encryption key.")
        wrap_nonce = wrapped_dek[:GCM_NONCE_BYTES]
        ciphertext = wrapped_dek[GCM_NONCE_BYTES:]
        aesgcm = AESGCM(self._master_key)
        aad = f"trustshare-dek-wrap:{file_id}:{key_version}".encode("utf-8")
        try:
            dek = aesgcm.decrypt(wrap_nonce, ciphertext, aad)
        except Exception as exc:
            raise EncryptionError("Failed to unwrap file encryption key.") from exc
        if len(dek) != DEK_BYTES:
            raise EncryptionError("Unwrapped key has invalid length.")
        return dek


class AWSKMSKeyProvider(KeyProvider):
    """Production KMS provider using AWS KMS Encrypt/Decrypt with file_id EncryptionContext."""

    def __init__(self, kms_key_id: str, region: str) -> None:
        if not kms_key_id:
            raise StorageConfigurationError("AWS_KMS_KEY_ID is required for aws_kms provider.")
        self._kms_key_id = kms_key_id
        self._client = boto3.client("kms", region_name=region)

    @property
    def key_version(self) -> str:
        return f"kms:{self._kms_key_id}"

    def wrap_data_key(self, plaintext_dek: bytes, file_id: str) -> bytes:
        try:
            resp = self._client.encrypt(
                KeyId=self._kms_key_id,
                Plaintext=plaintext_dek,
                EncryptionContext={"file_id": file_id, "service": "trustshare"},
            )
            return resp["CiphertextBlob"]
        except (BotoCoreError, ClientError) as exc:
            raise EncryptionError("KMS key wrapping failed.") from exc

    def unwrap_data_key(self, wrapped_dek: bytes, file_id: str, key_version: str) -> bytes:
        try:
            resp = self._client.decrypt(
                CiphertextBlob=wrapped_dek,
                EncryptionContext={"file_id": file_id, "service": "trustshare"},
            )
            return resp["Plaintext"]
        except (BotoCoreError, ClientError) as exc:
            raise EncryptionError("KMS key unwrapping failed.") from exc


class KeyManagementService:
    def __init__(self, provider: KeyProvider | None = None) -> None:
        if provider is not None:
            self._provider = provider
        else:
            settings = get_settings()
            if settings.KEY_PROVIDER == "aws_kms":
                self._provider = AWSKMSKeyProvider(
                    kms_key_id=settings.AWS_KMS_KEY_ID,
                    region=settings.AWS_REGION,
                )
            else:
                self._provider = LocalMasterKeyProvider(
                    master_key=settings.get_master_key_bytes(),
                    version=settings.ENCRYPTION_KEY_VERSION,
                )

    @property
    def key_version(self) -> str:
        return self._provider.key_version

    def generate_data_key(self) -> bytes:
        return os.urandom(DEK_BYTES)

    def wrap_data_key(self, plaintext_dek: bytes, file_id: str) -> bytes:
        return self._provider.wrap_data_key(plaintext_dek, file_id)

    def unwrap_data_key(self, wrapped_dek: bytes, file_id: str, key_version: str) -> bytes:
        return self._provider.unwrap_data_key(wrapped_dek, file_id, key_version)
