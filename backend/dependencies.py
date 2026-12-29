
from datetime import datetime, timedelta

import jwt
from fastapi import Depends, HTTPException, status, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
from sqlalchemy import func

from database import get_db
from models import (
    User,
    Role,
    SecurityEvent,
    ActivityLog,
    ShareAccess
)
from security import decode_access_token
from notification_service import create_notification


bearer_scheme = HTTPBearer(auto_error=False)


# --------------------------------------------------
# SECURITY EVENT RECORDING
# --------------------------------------------------

def record_security_event(
    db: Session,
    event_type: str,
    description: str,
    user_id: int = None
):
    """
    Record a security event and notify administrators.

    Identical events with the same description are suppressed
    for 10 minutes to prevent repeated alerts.
    """

    try:
        cutoff = datetime.utcnow() - timedelta(minutes=10)

        existing_event = db.query(SecurityEvent).filter(
            SecurityEvent.event_type == event_type,
            SecurityEvent.description == description,
            SecurityEvent.created_at >= cutoff
        ).first()

        if existing_event:
            return existing_event

        event = SecurityEvent(
            user_id=user_id,
            event_type=event_type,
            description=description
        )

        db.add(event)
        db.commit()
        db.refresh(event)

        admins = (
            db.query(User)
            .join(User.roles)
            .filter(Role.name == "Administrator")
            .all()
        )

        for admin in admins:
            create_notification(
                db=db,
                user_id=admin.id,
                title="Security alert",
                message=f"{event_type}: {description}",
                notification_type="security",
                reference_type="security_event",
                reference_id=event.id,
                dedupe_key=f"security_event_{event.id}_admin_{admin.id}"
            )

        return event

    except Exception as error:
        db.rollback()
        print(
            "Warning: Security event or notification "
            f"could not be recorded: {error}"
        )
        return None


# --------------------------------------------------
# SUSPICIOUS DOWNLOAD DETECTION
# --------------------------------------------------

def detect_suspicious_downloads(
    db: Session,
    user_id: int,
    file_id: int
):
    """
    Flag a user who downloads files 20 or more times
    within a rolling 5-minute period.

    A 15-minute cooldown prevents repeated alerts.
    """

    try:
        now = datetime.utcnow()
        cutoff = now - timedelta(minutes=5)

        download_count = db.query(
            func.count(ActivityLog.id)
        ).filter(
            ActivityLog.user_id == user_id,
            func.lower(ActivityLog.action) == "download",
            ActivityLog.created_at >= cutoff
        ).scalar() or 0

        if download_count < 20:
            return

        marker = f"user_{user_id}_suspicious_downloads"
        cooldown_cutoff = now - timedelta(minutes=15)

        recent_alert = db.query(SecurityEvent).filter(
            SecurityEvent.event_type == "suspicious_download_activity",
            SecurityEvent.description.contains(marker),
            SecurityEvent.created_at >= cooldown_cutoff
        ).first()

        if recent_alert:
            return

        description = (
            f"User ID {user_id} downloaded files {download_count} times "
            f"within 5 minutes. Latest file ID: {file_id}. "
            f"Detection marker: {marker}"
        )

        record_security_event(
            db=db,
            event_type="suspicious_download_activity",
            description=description,
            user_id=user_id
        )

    except Exception as error:
        db.rollback()
        print(f"Warning: Download monitoring failed: {error}")


# --------------------------------------------------
# REPEATED SHARED-FILE ACCESS DETECTION
# --------------------------------------------------

def detect_repeated_share_access(
    db: Session,
    share_id: int,
    ip_address: str = None
):
    """
    Flag 10 or more accesses to the same share from
    the same IP address within a rolling 5-minute period.

    A 15-minute cooldown prevents repeated alerts.
    """

    try:
        now = datetime.utcnow()
        cutoff = now - timedelta(minutes=5)

        query = db.query(
            func.count(ShareAccess.id)
        ).filter(
            ShareAccess.share_id == share_id,
            ShareAccess.accessed_at >= cutoff
        )

        if ip_address:
            query = query.filter(
                ShareAccess.ip_address == ip_address
            )
        else:
            query = query.filter(
                ShareAccess.ip_address.is_(None)
            )

        access_count = query.scalar() or 0

        if access_count < 10:
            return

        marker = f"share_{share_id}_ip_{ip_address or 'unknown'}"
        cooldown_cutoff = now - timedelta(minutes=15)

        recent_alert = db.query(SecurityEvent).filter(
            SecurityEvent.event_type == "repeated_share_access",
            SecurityEvent.description.contains(marker),
            SecurityEvent.created_at >= cooldown_cutoff
        ).first()

        if recent_alert:
            return

        description = (
            f"Share ID {share_id} was accessed {access_count} times "
            f"from IP {ip_address or 'Unknown'} within 5 minutes. "
            f"Detection marker: {marker}"
        )

        record_security_event(
            db=db,
            event_type="repeated_share_access",
            description=description
        )

    except Exception as error:
        db.rollback()
        print(f"Warning: Share access monitoring failed: {error}")


# --------------------------------------------------
# CURRENT USER AUTHENTICATION
# --------------------------------------------------

def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    db: Session = Depends(get_db)
):
    endpoint = request.url.path
    client_ip = request.client.host if request.client else "Unknown"

    if credentials is None:
        record_security_event(
            db,
            "unauthorized_access",
            f"Missing authentication token. Endpoint: {endpoint}, IP: {client_ip}"
        )

        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication token is required",
            headers={"WWW-Authenticate": "Bearer"}
        )

    try:
        payload = decode_access_token(credentials.credentials)
        user_id = int(payload["sub"])

    except (jwt.InvalidTokenError, KeyError, ValueError, TypeError):
        record_security_event(
            db,
            "invalid_token",
            f"Invalid or expired token used. Endpoint: {endpoint}, IP: {client_ip}"
        )

        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token",
            headers={"WWW-Authenticate": "Bearer"}
        )

    user = db.query(User).filter(
        User.id == user_id
    ).first()

    if not user or not user.is_active:
        record_security_event(
            db,
            "inactive_or_unknown_user",
            f"Inactive or unknown user attempted access. "
            f"Endpoint: {endpoint}, IP: {client_ip}",
            user_id=user.id if user else None
        )

        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found or inactive"
        )

    return user


# --------------------------------------------------
# ROLE-BASED AUTHORIZATION
# --------------------------------------------------

def require_roles(*allowed_roles):

    def role_checker(
        request: Request,
        current_user: User = Depends(get_current_user),
        db: Session = Depends(get_db)
    ):
        user_roles = {
            role.name for role in current_user.roles
        }

        if not user_roles.intersection(allowed_roles):
            client_ip = (
                request.client.host
                if request.client
                else "Unknown"
            )

            record_security_event(
                db,
                "forbidden_access",
                f"User {current_user.email} attempted restricted access. "
                f"Endpoint: {request.url.path}, IP: {client_ip}",
                user_id=current_user.id
            )

            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to access this resource"
            )

        return current_user

    return role_checker
