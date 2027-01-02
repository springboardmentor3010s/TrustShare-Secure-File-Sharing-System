import logging
from datetime import datetime, timedelta, timezone
from typing import Any

from database import audit_collection, notifications_collection

logger = logging.getLogger(__name__)

FAILED_LOGIN_THRESHOLD = 5
FAILED_LOGIN_WINDOW_MINUTES = 15
DOWNLOAD_THRESHOLD = 25
DOWNLOAD_WINDOW_MINUTES = 10
AUTHORIZATION_FAILURE_THRESHOLD = 10
AUTHORIZATION_FAILURE_WINDOW_MINUTES = 10
SHARE_CREATION_THRESHOLD = 10
SHARE_CREATION_WINDOW_MINUTES = 10
MFA_FAILURE_THRESHOLD = 5
MFA_FAILURE_WINDOW_MINUTES = 15


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _create_notification(
    *,
    dedupe_key: str,
    title: str,
    message: str,
    severity: str,
    timestamp: datetime,
    evidence: dict[str, Any],
) -> None:
    notifications_collection.update_one(
        {"dedupe_key": dedupe_key},
        {
            "$setOnInsert": {
                "category": "security",
                "title": title,
                "message": message,
                "severity": severity,
                "timestamp": timestamp,
                "read": False,
                "evidence": evidence,
            }
        },
        upsert=True,
    )


def _detect_suspicious_activity(event: dict[str, Any]) -> None:
    timestamp = event["timestamp"]
    action = event["action"]

    if action == "LOGIN_FAILED":
        request_details = event.get("request", {})
        client_ip = request_details.get("client_ip")
        window_start = timestamp - timedelta(
            minutes=FAILED_LOGIN_WINDOW_MINUTES
        )
        query: dict[str, Any] = {
            "action": "LOGIN_FAILED",
            "timestamp": {"$gte": window_start, "$lte": timestamp},
        }
        if client_ip:
            query["request.client_ip"] = client_ip
            identity = f"ip:{client_ip}"
            subject = f"source IP {client_ip}"
        else:
            query["user_email"] = event.get("user_email")
            identity = f"email:{event.get('user_email', 'unknown')}"
            subject = "the same account"

        attempts = audit_collection.count_documents(query)
        if attempts >= FAILED_LOGIN_THRESHOLD:
            bucket = int(
                timestamp.timestamp()
                // (FAILED_LOGIN_WINDOW_MINUTES * 60)
            )
            _create_notification(
                dedupe_key=f"repeated-login-failures:{identity}:{bucket}",
                title="Repeated sign-in failures",
                message=(
                    f"{attempts} failed sign-in attempts were recorded for "
                    f"{subject} within {FAILED_LOGIN_WINDOW_MINUTES} minutes."
                ),
                severity="high",
                timestamp=timestamp,
                evidence={
                    "action": action,
                    "attempts": attempts,
                    "client_ip": client_ip,
                    "user_email": event.get("user_email"),
                },
            )
        return

    if action == "AUTHORIZATION_FAILED":
        client_ip = event.get("request", {}).get("client_ip")
        if not client_ip:
            return
        window_start = timestamp - timedelta(
            minutes=AUTHORIZATION_FAILURE_WINDOW_MINUTES
        )
        attempts = audit_collection.count_documents({
            "action": "AUTHORIZATION_FAILED",
            "request.client_ip": client_ip,
            "timestamp": {"$gte": window_start, "$lte": timestamp},
        })
        if attempts >= AUTHORIZATION_FAILURE_THRESHOLD:
            bucket = int(
                timestamp.timestamp()
                // (AUTHORIZATION_FAILURE_WINDOW_MINUTES * 60)
            )
            _create_notification(
                dedupe_key=f"repeated-authorization-failures:{client_ip}:{bucket}",
                title="Repeated access-denied requests",
                message=(
                    f"{attempts} unauthorized or forbidden requests came "
                    f"from source IP {client_ip} within "
                    f"{AUTHORIZATION_FAILURE_WINDOW_MINUTES} minutes."
                ),
                severity="high",
                timestamp=timestamp,
                evidence={
                    "action": action,
                    "attempts": attempts,
                    "client_ip": client_ip,
                },
            )
        return

    if action == "MFA_LOGIN_FAILED":
        user_id = event.get("user_id")
        client_ip = event.get("request", {}).get("client_ip")
        if user_id is None and not client_ip:
            return
        query = {
            "action": "MFA_LOGIN_FAILED",
            "timestamp": {
                "$gte": timestamp - timedelta(minutes=MFA_FAILURE_WINDOW_MINUTES),
                "$lte": timestamp,
            },
        }
        if user_id is not None:
            query["user_id"] = user_id
            identity = f"user:{user_id}"
            subject = f"user {user_id}"
        else:
            query["request.client_ip"] = client_ip
            identity = f"ip:{client_ip}"
            subject = f"source IP {client_ip}"
        attempts = audit_collection.count_documents(query)
        if attempts >= MFA_FAILURE_THRESHOLD:
            bucket = int(
                timestamp.timestamp() // (MFA_FAILURE_WINDOW_MINUTES * 60)
            )
            _create_notification(
                dedupe_key=f"repeated-mfa-failures:{identity}:{bucket}",
                title="Repeated authenticator failures",
                message=(
                    f"{attempts} invalid MFA codes were recorded for "
                    f"{subject} within {MFA_FAILURE_WINDOW_MINUTES} minutes."
                ),
                severity="high",
                timestamp=timestamp,
                evidence={
                    "action": action,
                    "attempts": attempts,
                    "user_id": user_id,
                    "client_ip": client_ip,
                },
            )
        return

    if action not in ("FILE_DOWNLOAD", "FILE_SHARE_LINK_DOWNLOADED"):
        if action not in ("FILE_SHARE_CREATED", "FILE_SHARE_LINK_CREATED"):
            return

        user_id = event.get("user_id")
        if user_id is None:
            return
        window_start = timestamp - timedelta(
            minutes=SHARE_CREATION_WINDOW_MINUTES
        )
        shares = audit_collection.count_documents({
            "action": {"$in": ["FILE_SHARE_CREATED", "FILE_SHARE_LINK_CREATED"]},
            "user_id": user_id,
            "timestamp": {"$gte": window_start, "$lte": timestamp},
        })
        if shares >= SHARE_CREATION_THRESHOLD:
            bucket = int(
                timestamp.timestamp() // (SHARE_CREATION_WINDOW_MINUTES * 60)
            )
            _create_notification(
                dedupe_key=f"high-volume-sharing:user:{user_id}:{bucket}",
                title="Unusually high file-sharing volume",
                message=(
                    f"User {user_id} created {shares} file shares or links "
                    f"within {SHARE_CREATION_WINDOW_MINUTES} minutes."
                ),
                severity="medium",
                timestamp=timestamp,
                evidence={
                    "action": action,
                    "shares": shares,
                    "user_id": user_id,
                    "user_email": event.get("user_email"),
                },
            )
        return

    user_id = event.get("user_id")
    client_ip = event.get("request", {}).get("client_ip")
    if user_id is None and not client_ip:
        return
    window_start = timestamp - timedelta(minutes=DOWNLOAD_WINDOW_MINUTES)
    query: dict[str, Any] = {
        "action": {"$in": ["FILE_DOWNLOAD", "FILE_SHARE_LINK_DOWNLOADED"]},
        "timestamp": {"$gte": window_start, "$lte": timestamp},
    }
    if user_id is not None:
        query["user_id"] = user_id
        identity = f"user:{user_id}"
        subject = f"user {user_id}"
    else:
        query["request.client_ip"] = client_ip
        identity = f"ip:{client_ip}"
        subject = f"source IP {client_ip}"
    downloads = audit_collection.count_documents(query)
    if downloads >= DOWNLOAD_THRESHOLD:
        bucket = int(
            timestamp.timestamp() // (DOWNLOAD_WINDOW_MINUTES * 60)
        )
        _create_notification(
            dedupe_key=f"high-volume-downloads:{identity}:{bucket}",
            title="Unusually high file-download volume",
            message=(
                f"{subject} downloaded {downloads} files within "
                f"{DOWNLOAD_WINDOW_MINUTES} minutes."
            ),
            severity="medium",
            timestamp=timestamp,
            evidence={
                "action": action,
                "downloads": downloads,
                "user_id": user_id,
                "client_ip": client_ip,
                "user_email": event.get("user_email"),
            },
        )


def record_audit_event(
    action: str,
    *,
    user_id: int | None = None,
    user_email: str | None = None,
    status: str = "success",
    details: dict[str, Any] | None = None,
    request: Any | None = None,
) -> None:
    event = {
        "action": action,
        "status": status,
        "timestamp": utc_now(),
        "user_id": user_id,
        "user_email": user_email,
        "details": details or {},
    }
    if request is not None:
        event["request"] = {
            "method": request.method,
            "path": request.url.path,
            "client_ip": getattr(request.client, "host", None),
            "user_agent": request.headers.get("user-agent"),
        }

    try:
        audit_collection.insert_one(event)
        _detect_suspicious_activity(event)
    except Exception:
        logger.exception("Audit event or alert processing failed: %s", action)
