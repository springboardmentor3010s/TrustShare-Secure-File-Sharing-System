from pathlib import Path

from app.models.encryption import EncryptionMetadata
from app.models.file import File


def test_alice_bob_end_to_end_encrypted_sharing_lifecycle(test_env) -> None:
    client = test_env["client"]
    vault_dir: Path = test_env["vault_dir"]
    session_factory = test_env["session_factory"]

    # 1. Register Alice and Bob
    reg_alice = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Alice Mercer",
            "email": "alice@example.com",
            "password": "AliceStrong#2026",
        },
    )
    assert reg_alice.status_code == 201
    alice_token = reg_alice.json()["access_token"]
    assert reg_alice.json()["user"]["role"]["name"] == "Super Admin"

    reg_bob = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Bob Vance",
            "email": "bob@example.com",
            "password": "BobStrong#2026",
        },
    )
    assert reg_bob.status_code == 201
    assert reg_bob.json()["user"]["role"]["name"] == "Employee"

    # 2. Authenticate Alice and Bob via login
    login_alice = client.post(
        "/api/v1/auth/login",
        json={"email": "alice@example.com", "password": "AliceStrong#2026"},
    )
    assert login_alice.status_code == 200
    alice_headers = {"Authorization": f"Bearer {login_alice.json()['access_token']}"}

    login_bob = client.post(
        "/api/v1/auth/login",
        json={"email": "bob@example.com", "password": "BobStrong#2026"},
    )
    assert login_bob.status_code == 200
    bob_headers = {"Authorization": f"Bearer {login_bob.json()['access_token']}"}

    # 3. Alice creates a folder and uploads a PDF
    folder_resp = client.post(
        "/api/v1/folders/",
        json={"name": "Q4 Financials"},
        headers=alice_headers,
    )
    assert folder_resp.status_code == 201
    folder_id = folder_resp.json()["id"]

    pdf_content = b"%PDF-1.7\n1 0 obj\n<< /Type /Catalog >>\nendobj\nTRUSTSHARE_CONFIDENTIAL_PAYLOAD"
    upload_resp = client.post(
        "/api/v1/files/upload",
        data={"folder_id": folder_id},
        files={"file": ("quarterly_report.pdf", pdf_content, "application/pdf")},
        headers=alice_headers,
    )
    assert upload_resp.status_code == 201
    file_data = upload_resp.json()
    file_id = file_data["id"]
    assert file_data["encryption"]["algorithm"] == "AES-256-GCM"

    # 4. Verify ONLY ciphertext is stored in vault and metadata is in DB
    with session_factory() as db:
        file_row = db.query(File).filter_by(id=file_id).one()
        enc_row = db.query(EncryptionMetadata).filter_by(file_id=file_id).one()
        assert enc_row.algorithm == "AES-256-GCM"
        assert len(enc_row.wrapped_encryption_key) > 32
        stored_blob = (vault_dir / file_row.storage_object_key).read_bytes()
        assert stored_blob.startswith(b"TSAEAD1")
        assert b"TRUSTSHARE_CONFIDENTIAL_PAYLOAD" not in stored_blob

    # 5. Alice views dashboard & downloads decrypted PDF
    dash = client.get("/api/v1/files/dashboard", headers=alice_headers)
    assert dash.status_code == 200
    assert dash.json()["total_files"] == 1

    dl_alice = client.get(f"/api/v1/files/{file_id}/download", headers=alice_headers)
    assert dl_alice.status_code == 200
    assert dl_alice.content == pdf_content

    # 6. Bob cannot access Alice's private file before sharing
    assert client.get(f"/api/v1/files/{file_id}/download", headers=bob_headers).status_code == 403

    # 7. Alice shares the file with Bob (DOWNLOADER permission)
    share_resp = client.post(
        "/api/v1/shares/",
        json={
            "file_id": file_id,
            "recipient_email": "bob@example.com",
            "permission_level": "DOWNLOADER",
        },
        headers=alice_headers,
    )
    assert share_resp.status_code == 201
    share_id = share_resp.json()["id"]

    # 8. Bob sees the share and downloads the decrypted original PDF
    bob_shares = client.get("/api/v1/shares/?scope=with_me", headers=bob_headers)
    assert bob_shares.status_code == 200
    assert len(bob_shares.json()["shared_with_me"]) == 1

    dl_bob = client.get(f"/api/v1/files/{file_id}/download", headers=bob_headers)
    assert dl_bob.status_code == 200
    assert dl_bob.content == pdf_content

    # 9. Alice revokes Bob's access; Bob is rejected
    revoke_resp = client.delete(f"/api/v1/shares/{share_id}", headers=alice_headers)
    assert revoke_resp.status_code == 200

    dl_bob_after = client.get(f"/api/v1/files/{file_id}/download", headers=bob_headers)
    assert dl_bob_after.status_code == 403

    # 10. Alice creates a temporary share link and verifies token download
    link_resp = client.post(
        "/api/v1/shares/",
        json={
            "file_id": file_id,
            "is_link_share": True,
            "permission_level": "DOWNLOADER",
            "expires_in_hours": 24,
            "max_downloads": 1,
        },
        headers=alice_headers,
    )
    assert link_resp.status_code == 201
    share_token = link_resp.json()["share_token"]
    assert share_token

    validate_resp = client.post("/api/v1/shares/access/validate", json={"token": share_token})
    assert validate_resp.status_code == 200
    assert validate_resp.json()["remaining_downloads"] == 1

    link_dl_1 = client.get(f"/api/v1/shares/access/{share_token}/download")
    assert link_dl_1.status_code == 200
    assert link_dl_1.content == pdf_content

    # Second download exceeds max_downloads=1
    link_dl_2 = client.get(f"/api/v1/shares/access/{share_token}/download")
    assert link_dl_2.status_code == 403
