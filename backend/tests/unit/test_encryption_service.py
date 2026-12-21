import base64
import io
import os

import pytest

from app.core.exceptions import EncryptionError
from app.services.encryption_service import EncryptionService
from app.services.key_management_service import KeyManagementService, LocalMasterKeyProvider


def _make_service(master_key: bytes | None = None) -> EncryptionService:
    key = master_key or os.urandom(32)
    kms = KeyManagementService(provider=LocalMasterKeyProvider(key, version="v1"))
    return EncryptionService(kms=kms)


def test_key_generation_and_wrapping_roundtrip() -> None:
    svc = _make_service()
    dek1 = svc.generate_data_key()
    dek2 = svc.generate_data_key()
    assert len(dek1) == 32
    assert dek1 != dek2

    wrapped = svc.wrap_data_key(dek1, "file-1")
    assert wrapped != dek1
    unwrapped = svc.unwrap_data_key(wrapped, "file-1", "v1")
    assert unwrapped == dek1

    # Wrong file_id AAD must fail key unwrapping
    with pytest.raises(EncryptionError):
        svc.unwrap_data_key(wrapped, "file-2", "v1")


def test_chunked_aes_gcm_encryption_and_decryption_roundtrip() -> None:
    svc = _make_service()
    # 2.5 chunks when chunk_size=1024
    plaintext = b"%PDF-1.7\n" + os.urandom(2500)
    artifact = svc.encrypt_file(io.BytesIO(plaintext), file_id="file-abc", chunk_size=1024)

    assert artifact.total_chunks == 3
    assert artifact.algorithm == "AES-256-GCM"
    encrypted_bytes = artifact.ciphertext_stream.read()
    assert plaintext not in encrypted_bytes
    assert encrypted_bytes.startswith(b"TSAEAD1")

    decrypted_stream = svc.decrypt_file(
        encrypted_stream=io.BytesIO(encrypted_bytes),
        file_id="file-abc",
        wrapped_dek=artifact.wrapped_dek,
        base_nonce=artifact.base_nonce,
        key_version=artifact.key_version,
        expected_total_chunks=artifact.total_chunks,
        expected_plaintext_sha256=artifact.plaintext_sha256,
    )
    assert decrypted_stream.read() == plaintext
    decrypted_stream.close()
    artifact.ciphertext_stream.close()


def test_tamper_detection_ciphertext_wrong_key_and_nonce() -> None:
    master_a = os.urandom(32)
    master_b = os.urandom(32)
    svc_a = _make_service(master_a)
    svc_b = _make_service(master_b)

    plaintext = b"Confidential financial report 2026" * 50
    artifact = svc_a.encrypt_file(io.BytesIO(plaintext), file_id="file-tamper", chunk_size=512)
    encrypted_bytes = bytearray(artifact.ciphertext_stream.read())
    artifact.ciphertext_stream.close()

    # 1. Flip a byte inside ciphertext
    tampered = bytearray(encrypted_bytes)
    tampered[40] ^= 0xFF
    with pytest.raises(EncryptionError):
        svc_a.decrypt_file(
            io.BytesIO(bytes(tampered)),
            "file-tamper",
            artifact.wrapped_dek,
            artifact.base_nonce,
            artifact.key_version,
            artifact.total_chunks,
            artifact.plaintext_sha256,
        )

    # 2. Incorrect master key
    with pytest.raises(EncryptionError):
        svc_b.decrypt_file(
            io.BytesIO(bytes(encrypted_bytes)),
            "file-tamper",
            artifact.wrapped_dek,
            artifact.base_nonce,
            artifact.key_version,
            artifact.total_chunks,
            artifact.plaintext_sha256,
        )

    # 3. Incorrect base nonce
    wrong_nonce = bytes([artifact.base_nonce[0] ^ 0x01]) + artifact.base_nonce[1:]
    with pytest.raises(EncryptionError):
        svc_a.decrypt_file(
            io.BytesIO(bytes(encrypted_bytes)),
            "file-tamper",
            artifact.wrapped_dek,
            wrong_nonce,
            artifact.key_version,
            artifact.total_chunks,
            artifact.plaintext_sha256,
        )

    # 4. Truncated ciphertext (missing final chunk)
    with pytest.raises(EncryptionError):
        svc_a.decrypt_file(
            io.BytesIO(bytes(encrypted_bytes[:300])),
            "file-tamper",
            artifact.wrapped_dek,
            artifact.base_nonce,
            artifact.key_version,
            artifact.total_chunks,
            artifact.plaintext_sha256,
        )
