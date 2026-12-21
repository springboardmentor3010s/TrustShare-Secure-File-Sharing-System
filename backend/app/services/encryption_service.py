import hashlib
import hmac
import os
import struct
from dataclasses import dataclass
from tempfile import SpooledTemporaryFile
from typing import BinaryIO

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.core.constants import (
    CHUNKED_ENCRYPTION_MAGIC,
    CHUNKED_ENCRYPTION_VERSION,
    DEFAULT_CHUNK_SIZE_BYTES,
    DEK_BYTES,
    ENCRYPTION_ALGORITHM,
)
from app.core.exceptions import EncryptionError
from app.services.key_management_service import KeyManagementService

# Header: 7B magic ("TSAEAD1") + 1B version + 4B chunk_size + 4B reserved = 16 bytes
HEADER_STRUCT = struct.Struct(">7sBII")
CHUNK_LEN_STRUCT = struct.Struct(">I")
CHUNK_INDEX_STRUCT = struct.Struct(">I")
BASE_NONCE_BYTES = 8
SPOOLED_MEM_LIMIT = 4 * 1024 * 1024  # Keep small files in RAM, spill large files safely to unlinked temp file


@dataclass
class EncryptedArtifact:
    ciphertext_stream: SpooledTemporaryFile
    ciphertext_size: int
    plaintext_size: int
    plaintext_sha256: str
    algorithm: str
    base_nonce: bytes
    wrapped_dek: bytes
    key_version: str
    format_version: str
    chunk_size: int
    total_chunks: int
    last_chunk_tag: bytes


class EncryptionService:
    """
    Server-side AES-256-GCM envelope encryption using authenticated chunked AEAD (TSAEAD1).

    Format specification (TSAEAD1):
    - Fixed 16-byte header: magic("TSAEAD1") | version(1) | chunk_size(uint32 BE) | reserved(0)
    - Each chunk i (0..N-1) uses deterministic 96-bit nonce:
        nonce_i = base_nonce (8 random bytes) || uint32_be(i)
    - Associated Authenticated Data (AAD) binds chunk to file_id, index, and finality:
        aad_i = b"TSAEAD1" || file_id_utf8 || uint32_be(i) || uint8(is_final)
    - Each chunk record is written as: uint32_be(len(ct_with_tag)) || ct_with_tag
    """

    def __init__(self, kms: KeyManagementService | None = None) -> None:
        self.kms = kms or KeyManagementService()

    def generate_data_key(self) -> bytes:
        return self.kms.generate_data_key()

    @staticmethod
    def generate_base_nonce() -> bytes:
        return os.urandom(BASE_NONCE_BYTES)

    def wrap_data_key(self, plaintext_dek: bytes, file_id: str) -> bytes:
        return self.kms.wrap_data_key(plaintext_dek, file_id)

    def unwrap_data_key(self, wrapped_dek: bytes, file_id: str, key_version: str) -> bytes:
        return self.kms.unwrap_data_key(wrapped_dek, file_id, key_version)

    @staticmethod
    def _derive_chunk_nonce(base_nonce: bytes, chunk_index: int) -> bytes:
        if len(base_nonce) != BASE_NONCE_BYTES:
            raise EncryptionError("Invalid base nonce length.")
        return base_nonce + CHUNK_INDEX_STRUCT.pack(chunk_index)

    @staticmethod
    def _build_aad(file_id: str, chunk_index: int, is_final: bool) -> bytes:
        return (
            CHUNKED_ENCRYPTION_MAGIC
            + file_id.encode("utf-8")
            + CHUNK_INDEX_STRUCT.pack(chunk_index)
            + (b"\x01" if is_final else b"\x00")
        )

    def encrypt_file(
        self,
        plaintext_stream: BinaryIO,
        file_id: str,
        chunk_size: int = DEFAULT_CHUNK_SIZE_BYTES,
    ) -> EncryptedArtifact:
        if chunk_size <= 0:
            raise EncryptionError("Chunk size must be positive.")

        dek = self.generate_data_key()
        base_nonce = self.generate_base_nonce()
        aesgcm = AESGCM(dek)

        ciphertext_stream = SpooledTemporaryFile(max_size=SPOOLED_MEM_LIMIT, mode="w+b")
        plaintext_hasher = hashlib.sha256()
        plaintext_size = 0
        total_chunks = 0
        last_tag = b""

        try:
            header = HEADER_STRUCT.pack(
                CHUNKED_ENCRYPTION_MAGIC,
                CHUNKED_ENCRYPTION_VERSION,
                chunk_size,
                0,
            )
            ciphertext_stream.write(header)

            current = plaintext_stream.read(chunk_size)
            while True:
                next_chunk = plaintext_stream.read(chunk_size)
                is_final = len(next_chunk) == 0

                plaintext_hasher.update(current)
                plaintext_size += len(current)

                nonce_i = self._derive_chunk_nonce(base_nonce, total_chunks)
                aad_i = self._build_aad(file_id, total_chunks, is_final)
                ct_with_tag = aesgcm.encrypt(nonce_i, current, aad_i)
                last_tag = ct_with_tag[-16:]

                ciphertext_stream.write(CHUNK_LEN_STRUCT.pack(len(ct_with_tag)))
                ciphertext_stream.write(ct_with_tag)

                total_chunks += 1
                if is_final:
                    break
                current = next_chunk

            wrapped_dek = self.wrap_data_key(dek, file_id)
            ciphertext_size = ciphertext_stream.tell()
            ciphertext_stream.seek(0)

            return EncryptedArtifact(
                ciphertext_stream=ciphertext_stream,
                ciphertext_size=ciphertext_size,
                plaintext_size=plaintext_size,
                plaintext_sha256=plaintext_hasher.hexdigest(),
                algorithm=ENCRYPTION_ALGORITHM,
                base_nonce=base_nonce,
                wrapped_dek=wrapped_dek,
                key_version=self.kms.key_version,
                format_version="TSAEAD1",
                chunk_size=chunk_size,
                total_chunks=total_chunks,
                last_chunk_tag=last_tag,
            )
        except Exception as exc:
            ciphertext_stream.close()
            if isinstance(exc, EncryptionError):
                raise
            raise EncryptionError("Failed to encrypt file stream.") from exc
        finally:
            # Overwrite local reference to DEK
            dek = b"\x00" * DEK_BYTES

    def decrypt_file(
        self,
        encrypted_stream: BinaryIO,
        file_id: str,
        wrapped_dek: bytes,
        base_nonce: bytes,
        key_version: str,
        expected_total_chunks: int,
        expected_plaintext_sha256: str,
    ) -> SpooledTemporaryFile:
        """
        Verify and decrypt every chunk into a bounded SpooledTemporaryFile.
        Authentication tags and full-file SHA-256 are verified BEFORE returning plaintext.
        """
        dek = self.unwrap_data_key(wrapped_dek, file_id, key_version)
        aesgcm = AESGCM(dek)
        plaintext_stream = SpooledTemporaryFile(max_size=SPOOLED_MEM_LIMIT, mode="w+b")
        sha256 = hashlib.sha256()

        try:
            header_bytes = encrypted_stream.read(HEADER_STRUCT.size)
            if len(header_bytes) != HEADER_STRUCT.size:
                raise EncryptionError("Encrypted payload header is incomplete.")

            magic, version, chunk_size, _reserved = HEADER_STRUCT.unpack(header_bytes)
            if magic != CHUNKED_ENCRYPTION_MAGIC or version != CHUNKED_ENCRYPTION_VERSION:
                raise EncryptionError("Unsupported or corrupted encryption container header.")

            chunk_index = 0
            saw_final = False

            while True:
                len_bytes = encrypted_stream.read(CHUNK_LEN_STRUCT.size)
                if not len_bytes:
                    break
                if len(len_bytes) != CHUNK_LEN_STRUCT.size:
                    raise EncryptionError("Truncated encrypted chunk length prefix.")

                (ct_len,) = CHUNK_LEN_STRUCT.unpack(len_bytes)
                if ct_len < 16 or ct_len > chunk_size + 16:
                    raise EncryptionError("Invalid encrypted chunk size detected.")

                ct_with_tag = encrypted_stream.read(ct_len)
                if len(ct_with_tag) != ct_len:
                    raise EncryptionError("Truncated encrypted chunk payload.")

                is_final = chunk_index == (expected_total_chunks - 1)
                nonce_i = self._derive_chunk_nonce(base_nonce, chunk_index)
                aad_i = self._build_aad(file_id, chunk_index, is_final)

                try:
                    plain_chunk = aesgcm.decrypt(nonce_i, ct_with_tag, aad_i)
                except Exception as exc:
                    raise EncryptionError(
                        "Ciphertext authentication failed; file integrity could not be verified."
                    ) from exc

                sha256.update(plain_chunk)
                plaintext_stream.write(plain_chunk)
                if is_final:
                    saw_final = True
                chunk_index += 1

            if chunk_index != expected_total_chunks or not saw_final:
                raise EncryptionError("Encrypted chunk count mismatch or premature EOF.")

            if not hmac.compare_digest(sha256.hexdigest(), expected_plaintext_sha256):
                raise EncryptionError("Decrypted plaintext checksum verification failed.")

            plaintext_stream.seek(0)
            return plaintext_stream
        except Exception:
            plaintext_stream.close()
            raise
        finally:
            dek = b"\x00" * DEK_BYTES

    def get_encryption_metadata(self, artifact: EncryptedArtifact) -> dict:
        return {
            "algorithm": artifact.algorithm,
            "key_version": artifact.key_version,
            "format_version": artifact.format_version,
            "chunk_size": artifact.chunk_size,
            "total_chunks": artifact.total_chunks,
            "plaintext_sha256": artifact.plaintext_sha256,
        }

    def verify_file_integrity(
        self,
        encrypted_stream: BinaryIO,
        file_id: str,
        wrapped_dek: bytes,
        base_nonce: bytes,
        key_version: str,
        expected_total_chunks: int,
        expected_plaintext_sha256: str,
    ) -> bool:
        decrypted = self.decrypt_file(
            encrypted_stream=encrypted_stream,
            file_id=file_id,
            wrapped_dek=wrapped_dek,
            base_nonce=base_nonce,
            key_version=key_version,
            expected_total_chunks=expected_total_chunks,
            expected_plaintext_sha256=expected_plaintext_sha256,
        )
        decrypted.close()
        return True
