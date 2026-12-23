from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.core.security import hash_password
from app.database.mongodb import mongo_store
from app.models.permission import FilePermission
from app.models.share import Share
from app.services.activity_service import sanitize_metadata

MINIMAL_PDF = (
    b"%PDF-1.4\n1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n"
    b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n"
    b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 200 200] >> endobj\n"
    b"xref\n0 4\n0000000000 65535 f \ntrailer << /Size 4 /Root 1 0 R >>\nstartxref\n190\n%%EOF\n"
)


def _register_user(client, full_name: str, email: str, password: str = "StrongPass!123") -> dict:
    res = client.post(
        "/api/v1/auth/register",
        json={"full_name": full_name, "email": email, "password": password},
    )
    assert res.status_code == 201, res.text
    return res.json()


def _auth_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_full_alice_bob_lifecycle_preview_download_revoke_audit_notifications_analytics(client):
    # Alice registers first -> bootstraps Super Admin
    alice = _register_user(client, "Alice Admin", "alice@example.com")
    alice_h = _auth_header(alice["access_token"])

    # Bob registers second -> Employee
    bob = _register_user(client, "Bob Collaborator", "bob@example.com")
    bob_h = _auth_header(bob["access_token"])

    # Alice uploads a confidential PDF
    upload_res = client.post(
        "/api/v1/files/upload",
        headers=alice_h,
        files={"file": ("quarterly_report.pdf", MINIMAL_PDF, "application/pdf")},
    )
    assert upload_res.status_code == 201, upload_res.text
    file_id = upload_res.json()["id"]

    # Alice shares file with Bob as VIEWER
    share_res = client.post(
        "/api/v1/shares/",
        headers=alice_h,
        json={
            "file_id": file_id,
            "is_link_share": False,
            "recipient_email": "bob@example.com",
            "permission_level": "VIEWER",
        },
    )
    assert share_res.status_code == 201, share_res.text
    share_id = share_res.json()["id"]

    # Bob receives share notification
    unread_bob = client.get("/api/v1/notifications/unread-count", headers=bob_h)
    assert unread_bob.status_code == 200
    assert unread_bob.json()["unread_count"] >= 1

    bob_notifs = client.get("/api/v1/notifications/", headers=bob_h).json()["items"]
    assert any("shared" in n["title"].lower() for n in bob_notifs)
    notif_id = bob_notifs[0]["id"]
    mark_res = client.patch(f"/api/v1/notifications/{notif_id}/read", headers=bob_h)
    assert mark_res.status_code == 200
    assert mark_res.json()["is_read"] is True

    # Bob CAN preview the actual decrypted PDF inline
    preview_res = client.get(f"/api/v1/files/{file_id}/preview", headers=bob_h)
    assert preview_res.status_code == 200, preview_res.text
    assert preview_res.content == MINIMAL_PDF
    assert preview_res.headers["content-disposition"].startswith("inline;")
    assert "no-store" in preview_res.headers["cache-control"]
    assert preview_res.headers["x-content-type-options"] == "nosniff"

    # Bob CANNOT download as VIEWER (strict server-side enforcement)
    dl_denied = client.get(f"/api/v1/files/{file_id}/download", headers=bob_h)
    assert dl_denied.status_code == 403

    # Alice upgrades Bob to DOWNLOADER
    upd_res = client.patch(
        f"/api/v1/shares/{share_id}",
        headers=alice_h,
        json={"permission_level": "DOWNLOADER"},
    )
    assert upd_res.status_code == 200
    assert upd_res.json()["permission_level"] == "DOWNLOADER"

    # Now Bob CAN download decrypted bytes
    dl_ok = client.get(f"/api/v1/files/{file_id}/download", headers=bob_h)
    assert dl_ok.status_code == 200
    assert dl_ok.content == MINIMAL_PDF
    assert dl_ok.headers["content-disposition"].startswith("attachment;")

    # Alice revokes Bob's share
    rev_res = client.delete(f"/api/v1/shares/{share_id}", headers=alice_h)
    assert rev_res.status_code == 200

    # Bob is now denied both preview and download
    assert client.get(f"/api/v1/files/{file_id}/preview", headers=bob_h).status_code == 403
    assert client.get(f"/api/v1/files/{file_id}/download", headers=bob_h).status_code == 403

    # Alice inspects audit logs for the file -> verifies full trail
    file_logs = client.get(f"/api/v1/audit-logs/file/{file_id}", headers=alice_h)
    assert file_logs.status_code == 200
    actions = {item["action"] for item in file_logs.json()["items"]}
    assert "FILE_UPLOADED" in actions
    assert "FILE_PREVIEWED" in actions
    assert "FILE_DOWNLOADED" in actions
    assert "ACCESS_DENIED" in actions

    # Bob cannot read Alice's audit logs or admin security analytics
    assert client.get(f"/api/v1/audit-logs/user/{alice['user']['id']}", headers=bob_h).status_code == 403
    assert client.get("/api/v1/analytics/security", headers=bob_h).status_code == 403
    assert client.get("/api/v1/analytics/admin", headers=bob_h).status_code == 403
    assert client.get("/api/v1/security/alerts", headers=bob_h).status_code == 403

    # Real database-backed analytics for Alice
    u_analytics = client.get("/api/v1/analytics/user", headers=alice_h).json()
    assert u_analytics["total_files"] == 1
    assert u_analytics["storage_used_bytes"] == len(MINIMAL_PDF)

    f_analytics = client.get("/api/v1/analytics/files", headers=alice_h).json()
    assert f_analytics["total_files"] == 1
    assert len(f_analytics["file_type_distribution"]) == 1
    assert f_analytics["file_type_distribution"][0]["category"] == "Document"

    a_analytics = client.get("/api/v1/analytics/admin", headers=alice_h).json()
    assert a_analytics["total_users"] == 2
    assert a_analytics["total_files"] == 1
    assert a_analytics["total_shares"] == 1

    s_analytics = client.get("/api/v1/analytics/storage", headers=alice_h).json()
    assert s_analytics["total_used_bytes"] == len(MINIMAL_PDF)
    assert len(s_analytics["top_users"]) == 2


def test_temporary_link_preview_vs_download_separation(client):
    alice = _register_user(client, "Alice Owner", "alice.link@example.com")
    alice_h = _auth_header(alice["access_token"])

    upload_res = client.post(
        "/api/v1/files/upload",
        headers=alice_h,
        files={"file": ("notes.txt", b"Confidential meeting notes", "text/plain")},
    )
    file_id = upload_res.json()["id"]

    # Create VIEWER temporary share link
    link_res = client.post(
        "/api/v1/shares/",
        headers=alice_h,
        json={
            "file_id": file_id,
            "is_link_share": True,
            "permission_level": "VIEWER",
            "expires_in_hours": 2,
        },
    )
    assert link_res.status_code == 201
    token = link_res.json()["share_token"]
    assert token

    # Validate succeeds with can_download=False
    val_res = client.post("/api/v1/shares/access/validate", json={"token": token})
    assert val_res.status_code == 200
    assert val_res.json()["can_download"] is False

    # Preview via link succeeds with decrypted content
    prev_res = client.get(f"/api/v1/shares/access/{token}/preview")
    assert prev_res.status_code == 200
    assert prev_res.content == b"Confidential meeting notes"
    assert prev_res.headers["content-disposition"].startswith("inline;")

    # Download via link is rejected (403)
    dl_res = client.get(f"/api/v1/shares/access/{token}/download")
    assert dl_res.status_code == 403

    # Raw share token must never appear in audit logs
    all_logs = client.get("/api/v1/audit-logs/", headers=alice_h).json()["items"]
    for log_item in all_logs:
        assert token not in str(log_item)


def test_expired_share_denied_even_with_stale_file_permission(client, db_session):
    alice = _register_user(client, "Alice Owner", "alice.exp@example.com")
    bob = _register_user(client, "Bob User", "bob.exp@example.com")
    alice_h = _auth_header(alice["access_token"])
    bob_h = _auth_header(bob["access_token"])

    upload_res = client.post(
        "/api/v1/files/upload",
        headers=alice_h,
        files={"file": ("secret.txt", b"Secret expired content", "text/plain")},
    )
    file_id = upload_res.json()["id"]

    share_res = client.post(
        "/api/v1/shares/",
        headers=alice_h,
        json={
            "file_id": file_id,
            "is_link_share": False,
            "recipient_email": "bob.exp@example.com",
            "permission_level": "DOWNLOADER",
            "expires_in_hours": 1,
        },
    )
    share_id = share_res.json()["id"]

    # Force expiration in DB while intentionally leaving FilePermission row intact
    share_obj = db_session.scalar(select(Share).where(Share.id == share_id))
    share_obj.expires_at = datetime.now(timezone.utc) - timedelta(minutes=5)
    db_session.commit()
    assert (
        db_session.scalar(
            select(FilePermission).where(
                FilePermission.file_id == file_id,
                FilePermission.user_id == bob["user"]["id"],
            )
        )
        is not None
    )

    # Bob must be denied despite stale FilePermission record
    assert client.get(f"/api/v1/files/{file_id}/preview", headers=bob_h).status_code == 403
    assert client.get(f"/api/v1/files/{file_id}/download", headers=bob_h).status_code == 403


def test_repeated_failed_logins_trigger_security_alert_and_admin_workflow(client):
    alice = _register_user(client, "Alice Admin", "alice.sec@example.com")
    alice_h = _auth_header(alice["access_token"])
    _register_user(client, "Target User", "target.sec@example.com")

    # Threshold defaults to 5 failed attempts
    for _ in range(5):
        r = client.post(
            "/api/v1/auth/login",
            json={"email": "target.sec@example.com", "password": "WrongPassword!99"},
        )
        assert r.status_code == 401

    alerts_res = client.get("/api/v1/security/alerts", headers=alice_h)
    assert alerts_res.status_code == 200
    items = alerts_res.json()["items"]
    assert len(items) >= 1
    alert = items[0]
    assert alert["rule_code"] == "REPEATED_FAILED_LOGIN"
    assert alert["status"] == "OPEN"

    # Acknowledge and resolve alert
    ack_res = client.post(f"/api/v1/security/alerts/{alert['id']}/acknowledge", headers=alice_h)
    assert ack_res.status_code == 200
    assert ack_res.json()["status"] == "ACKNOWLEDGED"

    res_upd = client.patch(
        f"/api/v1/security/alerts/{alert['id']}/status",
        headers=alice_h,
        json={"status": "RESOLVED"},
    )
    assert res_upd.status_code == 200
    assert res_upd.json()["status"] == "RESOLVED"


def test_audit_metadata_redaction_strips_secrets():
    cleaned = sanitize_metadata(
        {
            "filename": "doc.pdf",
            "password": "my-secret-password",
            "access_token": "eyJhbGciOi...",
            "share_token": "raw_token_123",
            "dek": "base64dek==",
            "nested": {"master_key": "abc", "safe_field": "ok"},
        }
    )
    assert cleaned["filename"] == "doc.pdf"
    assert cleaned["password"] == "[REDACTED]"
    assert cleaned["access_token"] == "[REDACTED]"
    assert cleaned["share_token"] == "[REDACTED]"
    assert cleaned["dek"] == "[REDACTED]"
    assert cleaned["nested"]["master_key"] == "[REDACTED]"
    assert cleaned["nested"]["safe_field"] == "ok"


def test_password_change_revokes_previous_token_and_enforces_new_password(client):
    alice = _register_user(client, "Alice Pw", "alice.pw@example.com", "OldStrong!123")
    old_h = _auth_header(alice["access_token"])

    # Wrong current password rejected
    bad = client.patch(
        "/api/v1/users/me/password",
        headers=old_h,
        json={"current_password": "WrongPassword!1", "new_password": "NewStrong!456"},
    )
    assert bad.status_code == 401

    # Valid password change succeeds
    ok = client.patch(
        "/api/v1/users/me/password",
        headers=old_h,
        json={"current_password": "OldStrong!123", "new_password": "NewStrong!456"},
    )
    assert ok.status_code == 200

    # Previous JWT access token is blacklisted immediately
    assert client.get("/api/v1/users/me", headers=old_h).status_code == 401

    # Old password fails; new password works
    assert (
        client.post(
            "/api/v1/auth/login",
            json={"email": "alice.pw@example.com", "password": "OldStrong!123"},
        ).status_code
        == 401
    )
    new_login = client.post(
        "/api/v1/auth/login",
        json={"email": "alice.pw@example.com", "password": "NewStrong!456"},
    )
    assert new_login.status_code == 200
