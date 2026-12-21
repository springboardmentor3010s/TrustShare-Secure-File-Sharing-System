from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.core.security import hash_token
from app.models.file import File
from app.models.share import Share


def _register(client, name: str, email: str, password: str = "SecurePass#2026") -> dict[str, str]:
    resp = client.post(
        "/api/v1/auth/register",
        json={"full_name": name, "email": email, "password": password},
    )
    assert resp.status_code == 201
    data = resp.json()
    return {
        "user_id": data["user"]["id"],
        "access_token": data["access_token"],
        "refresh_token": data["refresh_token"],
    }


def test_authentication_and_rbac_security_controls(test_env) -> None:
    client = test_env["client"]
    alice = _register(client, "Alice Admin", "alice@sec.example.com")
    bob = _register(client, "Bob Employee", "bob@sec.example.com")

    # Unauthenticated access rejected
    assert client.get("/api/v1/files/").status_code == 401
    assert client.get("/api/v1/users/me").status_code == 401

    # Invalid JWT rejected
    assert client.get("/api/v1/files/", headers={"Authorization": "Bearer invalid.jwt.token"}).status_code == 401

    # Privilege escalation: Employee cannot access admin endpoints
    bob_headers = {"Authorization": f"Bearer {bob['access_token']}"}
    assert client.get("/api/v1/users/", headers=bob_headers).status_code == 403
    assert client.get("/api/v1/users/roles", headers=bob_headers).status_code == 403

    # Refresh token rotation & reuse prevention
    ref1 = client.post("/api/v1/auth/refresh", json={"refresh_token": bob["refresh_token"]})
    assert ref1.status_code == 200
    # Reusing the rotated refresh token must fail
    ref_reuse = client.post("/api/v1/auth/refresh", json={"refresh_token": bob["refresh_token"]})
    assert ref_reuse.status_code == 401

    # Logout blacklists access token immediately
    new_access = ref1.json()["access_token"]
    logout_resp = client.post(
        "/api/v1/auth/logout",
        json={"refresh_token": ref1.json()["refresh_token"]},
        headers={"Authorization": f"Bearer {new_access}"},
    )
    assert logout_resp.status_code == 200
    assert client.get("/api/v1/users/me", headers={"Authorization": f"Bearer {new_access}"}).status_code == 401


def test_upload_validation_path_traversal_and_idor(test_env) -> None:
    client = test_env["client"]
    alice = _register(client, "Alice", "alice2@sec.example.com")
    bob = _register(client, "Bob", "bob2@sec.example.com")
    alice_h = {"Authorization": f"Bearer {alice['access_token']}"}
    bob_h = {"Authorization": f"Bearer {bob['access_token']}"}

    # Path traversal filename rejected
    bad_path = client.post(
        "/api/v1/files/upload",
        files={"file": ("../../etc/passwd.txt", b"root:x:0:0", "text/plain")},
        headers=alice_h,
    )
    assert bad_path.status_code == 422

    # Disallowed executable extension rejected
    bad_ext = client.post(
        "/api/v1/files/upload",
        files={"file": ("payload.exe", b"MZ\x90\x00", "application/octet-stream")},
        headers=alice_h,
    )
    assert bad_ext.status_code == 422

    # Spoofed PDF magic bytes rejected
    fake_pdf = client.post(
        "/api/v1/files/upload",
        files={"file": ("spoof.pdf", b"NOT_A_REAL_PDF_HEADER", "application/pdf")},
        headers=alice_h,
    )
    assert fake_pdf.status_code == 422

    # Valid PDF upload by Alice
    valid_pdf = b"%PDF-1.7\nValid content"
    up = client.post(
        "/api/v1/files/upload",
        files={"file": ("valid.pdf", valid_pdf, "application/pdf")},
        headers=alice_h,
    )
    assert up.status_code == 201
    file_id = up.json()["id"]

    # Bob IDOR attempts on Alice's file
    assert client.get(f"/api/v1/files/{file_id}", headers=bob_h).status_code == 403
    assert client.get(f"/api/v1/files/{file_id}/download", headers=bob_h).status_code == 403
    assert client.delete(f"/api/v1/files/{file_id}", headers=bob_h).status_code == 403
    assert (
        client.post(
            "/api/v1/shares/",
            json={"file_id": file_id, "is_link_share": True, "permission_level": "DOWNLOADER"},
            headers=bob_h,
        ).status_code
        == 403
    )


def test_corrupted_ciphertext_and_concurrent_download_limits(test_env) -> None:
    client = test_env["client"]
    vault_dir: Path = test_env["vault_dir"]
    session_factory = test_env["session_factory"]

    alice = _register(client, "Alice", "alice3@sec.example.com")
    alice_h = {"Authorization": f"Bearer {alice['access_token']}"}

    pdf_bytes = b"%PDF-1.7\nConcurrent & Integrity Test Document"
    up = client.post(
        "/api/v1/files/upload",
        files={"file": ("integrity.pdf", pdf_bytes, "application/pdf")},
        headers=alice_h,
    )
    assert up.status_code == 201
    file_id = up.json()["id"]

    # Create share link with max_downloads=2
    link = client.post(
        "/api/v1/shares/",
        json={
            "file_id": file_id,
            "is_link_share": True,
            "permission_level": "DOWNLOADER",
            "max_downloads": 2,
        },
        headers=alice_h,
    )
    assert link.status_code == 201
    token = link.json()["share_token"]

    # Fire 6 concurrent download requests; strictly 2 must succeed
    def _attempt(_i: int) -> int:
        return client.get(f"/api/v1/shares/access/{token}/download").status_code

    with ThreadPoolExecutor(max_workers=6) as pool:
        statuses = list(pool.map(_attempt, range(6)))

    assert statuses.count(200) == 2
    assert statuses.count(403) == 4

    # Invalid share token rejected
    assert client.post("/api/v1/shares/access/validate", json={"token": "nonexistent_token_value_12345"}).status_code == 404

    # Expired link rejected
    with session_factory() as db:
        exp_token = "expired_share_token_xyz_123456"
        db.add(
            Share(
                file_id=file_id,
                creator_id=alice["user_id"],
                token_hash=hash_token(exp_token),
                permission_level="DOWNLOADER",
                expires_at=datetime.now(timezone.utc) - timedelta(hours=1),
            )
        )
        db.commit()

    assert client.post("/api/v1/shares/access/validate", json={"token": exp_token}).status_code == 403

    # Corrupt ciphertext in storage vault -> download must fail verification and never return plaintext
    with session_factory() as db:
        f_row = db.query(File).filter_by(id=file_id).one()
        blob_path = vault_dir / f_row.storage_object_key
        raw = bytearray(blob_path.read_bytes())
        raw[-5] ^= 0xAA
        blob_path.write_bytes(bytes(raw))

    corrupt_dl = client.get(f"/api/v1/files/{file_id}/download", headers=alice_h)
    assert corrupt_dl.status_code == 500
    assert pdf_bytes not in corrupt_dl.content
