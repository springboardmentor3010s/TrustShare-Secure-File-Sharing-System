from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.models.share import Share


def _register_user(client, full_name: str, email: str, password: str = "StrongPass!123") -> dict:
    res = client.post(
        "/api/v1/auth/register",
        json={"full_name": full_name, "email": email, "password": password},
    )
    assert res.status_code == 201
    return res.json()


def test_security_tampered_jwt_and_missing_auth_rejected(client):
    assert client.get("/api/v1/files/").status_code == 401
    assert client.get("/api/v1/audit-logs/").status_code == 401
    assert client.get("/api/v1/notifications/").status_code == 401
    assert client.get("/api/v1/analytics/user").status_code == 401

    bad_headers = {"Authorization": "Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiJmYWtlIn0.bad"}
    assert client.get("/api/v1/users/me", headers=bad_headers).status_code == 401


def test_security_path_traversal_and_sqli_inputs_handled_safely(client):
    alice = _register_user(client, "Alice Sec", "alice.sec2@example.com")
    headers = {"Authorization": f"Bearer {alice['access_token']}"}

    # Path traversal filename rejected
    trav_res = client.post(
        "/api/v1/files/upload",
        headers=headers,
        files={"file": ("../../etc/passwd.txt", b"safe bytes", "text/plain")},
    )
    assert trav_res.status_code == 422

    # SQL injection payload in search query does not crash or leak rows
    sqli_res = client.get("/api/v1/files/?search=' OR '1'='1", headers=headers)
    assert sqli_res.status_code == 200
    assert sqli_res.json()["items"] == []

    # Invalid file ID in audit logs returns 404 safely
    bad_file_log = client.get("/api/v1/audit-logs/file/nonexistent-id-123", headers=headers)
    assert bad_file_log.status_code == 404


def test_security_revoked_and_expired_share_links_trigger_alerts(client, db_session):
    alice = _register_user(client, "Alice Alert", "alice.alert@example.com")
    headers = {"Authorization": f"Bearer {alice['access_token']}"}

    upload_res = client.post(
        "/api/v1/files/upload",
        headers=headers,
        files={"file": ("plan.txt", b"top secret plan", "text/plain")},
    )
    file_id = upload_res.json()["id"]

    # Revoked share link attempt triggers REVOKED_ACCESS_ATTEMPT alert immediately (threshold=1)
    rev_link = client.post(
        "/api/v1/shares/",
        headers=headers,
        json={"file_id": file_id, "is_link_share": True, "permission_level": "VIEWER"},
    ).json()
    client.delete(f"/api/v1/shares/{rev_link['id']}", headers=headers)

    attempt = client.get(f"/api/v1/shares/access/{rev_link['share_token']}/preview")
    assert attempt.status_code == 403

    # Expired share link attempt triggers EXPIRED_SHARE_ACCESS_ATTEMPT alert
    exp_link = client.post(
        "/api/v1/shares/",
        headers=headers,
        json={"file_id": file_id, "is_link_share": True, "permission_level": "DOWNLOADER", "expires_in_hours": 1},
    ).json()
    share_obj = db_session.scalar(select(Share).where(Share.id == exp_link["id"]))
    share_obj.expires_at = datetime.now(timezone.utc) - timedelta(seconds=30)
    db_session.commit()

    # ALERT_EXPIRED_LINK_THRESHOLD defaults to 2
    exp_attempt1 = client.get(f"/api/v1/shares/access/{exp_link['share_token']}/download")
    exp_attempt2 = client.get(f"/api/v1/shares/access/{exp_link['share_token']}/download")
    assert exp_attempt1.status_code == 403
    assert exp_attempt2.status_code == 403

    alerts = client.get("/api/v1/security/alerts", headers=headers).json()["items"]
    rule_codes = {a["rule_code"] for a in alerts}
    assert "REVOKED_ACCESS_ATTEMPT" in rule_codes
    assert "EXPIRED_SHARE_ACCESS_ATTEMPT" in rule_codes


def test_security_audit_logs_are_append_only(client):
    alice = _register_user(client, "Alice Audit", "alice.audit@example.com")
    headers = {"Authorization": f"Bearer {alice['access_token']}"}
    logs = client.get("/api/v1/audit-logs/", headers=headers).json()["items"]
    assert len(logs) >= 1
    event_id = logs[0]["event_id"]

    # No DELETE or PATCH endpoints exist on audit logs
    assert client.delete(f"/api/v1/audit-logs/{event_id}", headers=headers).status_code in {404, 405}
    assert client.patch(f"/api/v1/audit-logs/{event_id}", headers=headers, json={}).status_code in {404, 405}
