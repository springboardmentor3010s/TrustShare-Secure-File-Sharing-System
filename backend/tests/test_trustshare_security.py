import io
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from app.core.exceptions import EncryptionError, StorageOperationError
from app.integrations.aws_s3 import create_s3_client
from app.services.encryption_service import EncryptionService
from app.services.key_management_service import KeyManagementService, LocalMasterKeyProvider
from app.services.storage_service import LocalEncryptedStorageProvider, S3StorageProvider


def _make_pdf(label: str, size_pad: int = 0) -> bytes:
    body = f"%PDF-1.4\n%TrustShare-{label}\n".encode("utf-8")
    if size_pad > 0:
        body += (b"A" * size_pad)
    return body + b"\n%%EOF\n"


def test_ts_aead1_multi_chunk_roundtrip_and_tamper_protection():
    kms = KeyManagementService(
        provider=LocalMasterKeyProvider(b"0123456789abcdef0123456789abcdef", version="v1")
    )
    enc = EncryptionService(kms=kms)
    plaintext = _make_pdf("chunked", size_pad=512)

    artifact = enc.encrypt_file(io.BytesIO(plaintext), file_id="file-123", chunk_size=64)
    assert artifact.total_chunks > 2
    ciphertext_bytes = artifact.ciphertext_stream.read()
    assert b"%PDF-" not in ciphertext_bytes

    # Valid decryption
    out = enc.decrypt_file(
        encrypted_stream=io.BytesIO(ciphertext_bytes),
        file_id="file-123",
        wrapped_dek=artifact.wrapped_dek,
        base_nonce=artifact.base_nonce,
        key_version=artifact.key_version,
        expected_total_chunks=artifact.total_chunks,
        expected_plaintext_sha256=artifact.plaintext_sha256,
    )
    assert out.read() == plaintext
    out.close()

    # Cross-file AAD binding prevents swapping ciphertext between file IDs
    with pytest.raises(EncryptionError):
        enc.decrypt_file(
            encrypted_stream=io.BytesIO(ciphertext_bytes),
            file_id="different-file-id",
            wrapped_dek=artifact.wrapped_dek,
            base_nonce=artifact.base_nonce,
            key_version=artifact.key_version,
            expected_total_chunks=artifact.total_chunks,
            expected_plaintext_sha256=artifact.plaintext_sha256,
        )

    # Bit-flip tamper inside ciphertext must fail GCM tag verification
    tampered = bytearray(ciphertext_bytes)
    tampered[-5] ^= 0xFF
    with pytest.raises(EncryptionError):
        enc.decrypt_file(
            encrypted_stream=io.BytesIO(bytes(tampered)),
            file_id="file-123",
            wrapped_dek=artifact.wrapped_dek,
            base_nonce=artifact.base_nonce,
            key_version=artifact.key_version,
            expected_total_chunks=artifact.total_chunks,
            expected_plaintext_sha256=artifact.plaintext_sha256,
        )

    # Truncation must fail
    with pytest.raises(EncryptionError):
        enc.decrypt_file(
            encrypted_stream=io.BytesIO(ciphertext_bytes[:-32]),
            file_id="file-123",
            wrapped_dek=artifact.wrapped_dek,
            base_nonce=artifact.base_nonce,
            key_version=artifact.key_version,
            expected_total_chunks=artifact.total_chunks,
            expected_plaintext_sha256=artifact.plaintext_sha256,
        )


def test_local_vault_blocks_path_traversal(tmp_path):
    provider = LocalEncryptedStorageProvider(vault_root=str(tmp_path / "vault"))
    with pytest.raises(StorageOperationError):
        provider.upload_encrypted_file("../escape.enc", io.BytesIO(b"abc"), 3)
    with pytest.raises(StorageOperationError):
        provider.upload_encrypted_file("/abs/escape.enc", io.BytesIO(b"abc"), 3)


def test_s3_provider_upload_download_and_custom_endpoint(monkeypatch):
    monkeypatch.setenv("AWS_S3_BUCKET_NAME", "trustshare-private-bucket")
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "test-ak")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "test-sk")
    monkeypatch.setenv("AWS_REGION", "us-east-1")
    monkeypatch.setenv("AWS_S3_ACL", "")
    monkeypatch.setenv("AWS_S3_ENDPOINT_URL", "http://localhost:9000")

    from app.core.config import get_settings

    get_settings.cache_clear()
    try:
        mock_client = MagicMock()
        mock_body = io.BytesIO(b"TSAEAD1ciphertext")
        mock_client.get_object.return_value = {"Body": mock_body}
        mock_client.head_object.return_value = {
            "ContentLength": 17,
            "ETag": '"etag123"',
            "ServerSideEncryption": "AES256",
        }

        with patch("app.integrations.aws_s3.boto3.client", return_value=mock_client) as boto_factory:
            # Verify http:// custom endpoint disables SSL requirement for local MinIO/LocalStack
            client = create_s3_client()
            assert client is mock_client
            assert boto_factory.call_args.kwargs["use_ssl"] is False
            assert boto_factory.call_args.kwargs["endpoint_url"] == "http://localhost:9000"

        with patch("app.services.storage_service.create_s3_client", return_value=mock_client):
            s3 = S3StorageProvider()
            s3.upload_encrypted_file("tenants/u1/files/f1/v1/blob.enc", io.BytesIO(b"TSAEAD1ciphertext"), 17)
            put_kwargs = mock_client.put_object.call_args.kwargs
            assert put_kwargs["Bucket"] == "trustshare-private-bucket"
            assert put_kwargs["ServerSideEncryption"] == "AES256"
            assert "ACL" not in put_kwargs  # BucketOwnerEnforced-safe

            downloaded = s3.download_encrypted_file("tenants/u1/files/f1/v1/blob.enc")
            assert downloaded.read() == b"TSAEAD1ciphertext"
            downloaded.close()

            assert s3.check_file_exists("tenants/u1/files/f1/v1/blob.enc") is True
            meta = s3.get_object_metadata("tenants/u1/files/f1/v1/blob.enc")
            assert meta["content_length"] == 17
            s3.delete_file("tenants/u1/files/f1/v1/blob.enc")
            mock_client.delete_object.assert_called_once()
    finally:
        get_settings.cache_clear()


def _register_and_headers(client, email: str, full_name: str) -> dict[str, str]:
    resp = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": full_name,
            "email": email,
            "password": "StrongPassword!123",
        },
    )
    assert resp.status_code == 201, resp.text
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_file_listing_encryption_versioning_and_sharing_e2e(client, test_env):
    owner_headers = _register_and_headers(client, "owner@example.com", "Owner User")
    other_headers = _register_and_headers(client, "other@example.com", "Other User")

    v1_bytes = _make_pdf("version-1")
    upload_resp = client.post(
        "/api/v1/files/upload",
        headers=owner_headers,
        files={"file": ("contract.pdf", v1_bytes, "application/pdf")},
    )
    assert upload_resp.status_code == 201, upload_resp.text
    file_data = upload_resp.json()
    file_id = file_data["id"]
    assert file_data["current_version"] == 1
    assert file_data["storage_provider"] == "local"

    # Verify stored vault artifact does NOT contain plaintext
    enc_files = list(test_env["vault_dir"].rglob("*.enc"))
    assert len(enc_files) == 1
    assert b"%PDF-" not in enc_files[0].read_bytes()

    # Verify the exact failing query from the bug report works cleanly
    list_resp = client.get(
        "/api/v1/files/?filter_by_folder=true&page=1&page_size=15",
        headers=owner_headers,
    )
    assert list_resp.status_code == 200, list_resp.text
    items = list_resp.json()["items"]
    assert len(items) == 1
    assert items[0]["id"] == file_id
    assert items[0]["current_version"] == 1

    # Unauthorized user cannot access or upload a new version
    assert client.get(f"/api/v1/files/{file_id}/download", headers=other_headers).status_code == 403
    assert (
        client.post(
            f"/api/v1/files/{file_id}/versions",
            headers=other_headers,
            files={"file": ("contract.pdf", _make_pdf("hijack"), "application/pdf")},
        ).status_code
        == 403
    )

    # Upload Version 2
    v2_bytes = _make_pdf("version-2", size_pad=128)
    ver_resp = client.post(
        f"/api/v1/files/{file_id}/versions",
        headers=owner_headers,
        files={"file": ("contract_v2.pdf", v2_bytes, "application/pdf")},
    )
    assert ver_resp.status_code == 201, ver_resp.text
    ver_detail = ver_resp.json()
    assert ver_detail["current_version"] == 2
    assert [v["version_number"] for v in ver_detail["versions"]] == [2, 1]

    # Current download returns v2; explicit v1 download returns v1
    dl_latest = client.get(f"/api/v1/files/{file_id}/download", headers=owner_headers)
    assert dl_latest.status_code == 200
    assert dl_latest.content == v2_bytes

    dl_v1 = client.get(f"/api/v1/files/{file_id}/versions/1/download", headers=owner_headers)
    assert dl_v1.status_code == 200
    assert dl_v1.content == v1_bytes

    # Expiring single-download share link
    share_resp = client.post(
        "/api/v1/shares/",
        headers=owner_headers,
        json={
            "file_id": file_id,
            "is_link_share": True,
            "permission_level": "DOWNLOADER",
            "expires_in_hours": 24,
            "max_downloads": 1,
        },
    )
    assert share_resp.status_code == 201, share_resp.text
    share_json = share_resp.json()
    share_token = share_json["share_token"]
    share_id = share_json["id"]

    val_resp = client.post("/api/v1/shares/access/validate", json={"token": share_token})
    assert val_resp.status_code == 200
    assert val_resp.json()["file_name"] == "contract.pdf"

    dl_share_1 = client.get(f"/api/v1/shares/access/{share_token}/download")
    assert dl_share_1.status_code == 200
    assert dl_share_1.content == v2_bytes

    # Second download must be blocked by max_downloads=1
    dl_share_2 = client.get(f"/api/v1/shares/access/{share_token}/download")
    assert dl_share_2.status_code == 403

    # Revoke and confirm health endpoint
    assert client.delete(f"/api/v1/shares/{share_id}", headers=owner_headers).status_code == 200
    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"
    assert health.json()["storage"]["provider"] == "local"
