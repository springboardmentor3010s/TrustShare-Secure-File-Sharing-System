from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.core.config import get_settings
from app.core.constants import ADMIN_ROLES
from app.core.exceptions import ResourceNotFoundError, ValidationError
from app.database.redis import redis_store
from app.models.role import Role
from app.models.security_alert import SecurityAlert
from app.models.user import User
from app.services.activity_service import ActivityService
from app.services.notification_service import NotificationService

VALID_ALERT_STATUSES = {"OPEN", "ACKNOWLEDGED", "RESOLVED", "DISMISSED"}


class SecurityAlertService:
    """
    Transparent, rule-based security monitoring and alerting service.
    Uses Redis sliding/fixed time-window counters and persists alerts in the relational database.
    """

    def __init__(self, db: Session, activity_service: ActivityService | None = None) -> None:
        self.db = db
        self.settings = get_settings()
        self.activity = activity_service or ActivityService()
        self.notifications = NotificationService(db)

    def _get_admin_recipients(self) -> list[tuple[str, str]]:
        stmt = (
            select(User.id, User.email)
            .join(Role, User.role_id == Role.id)
            .where(Role.name.in_(list(ADMIN_ROLES)), User.is_active.is_(True))
        )
        return [(row[0], row[1]) for row in self.db.execute(stmt).all()]

    def _upsert_or_create_alert(
        self,
        rule_code: str,
        title: str,
        description: str,
        severity: str,
        user_id: str | None = None,
        user_email: str | None = None,
        resource_type: str | None = None,
        resource_id: str | None = None,
        source_ip: str | None = None,
        trigger_count: int = 1,
    ) -> SecurityAlert:
        window_start = datetime.now(timezone.utc) - timedelta(seconds=self.settings.SECURITY_WINDOW_SECONDS)
        stmt = select(SecurityAlert).where(
            SecurityAlert.rule_code == rule_code,
            SecurityAlert.status == "OPEN",
            SecurityAlert.created_at >= window_start,
        )
        if user_email:
            stmt = stmt.where(SecurityAlert.user_email == user_email)
        elif source_ip:
            stmt = stmt.where(SecurityAlert.source_ip == source_ip)
        if resource_id:
            stmt = stmt.where(SecurityAlert.resource_id == resource_id)

        existing = self.db.scalar(stmt.order_by(SecurityAlert.created_at.desc()))
        if existing:
            existing.trigger_count = max(existing.trigger_count + 1, trigger_count)
            existing.description = description
            existing.severity = severity
            self.db.commit()
            self.db.refresh(existing)
            return existing

        alert = SecurityAlert(
            rule_code=rule_code,
            title=title,
            description=description,
            severity=severity,
            status="OPEN",
            user_id=user_id,
            user_email=user_email,
            resource_type=resource_type,
            resource_id=resource_id,
            source_ip=source_ip,
            trigger_count=trigger_count,
        )
        self.db.add(alert)
        self.db.commit()
        self.db.refresh(alert)

        # Record structured audit event and notify administrators
        self.activity.record(
            action="SECURITY_ALERT_CREATED",
            actor_id=user_id,
            actor_email=user_email,
            resource_type="security_alert",
            resource_id=alert.id,
            outcome="ALERT",
            ip_address=source_ip,
            details={"rule_code": rule_code, "severity": severity, "trigger_count": trigger_count},
        )
        self.notifications.notify_admins(
            admin_users=self._get_admin_recipients(),
            category="SECURITY",
            title=f"Security Alert ({severity}): {title}",
            message=description,
            resource_type="security_alert",
            resource_id=alert.id,
            send_email=severity in {"HIGH", "CRITICAL"},
        )
        return alert

    def record_failed_login(
        self,
        email: str,
        user_id: str | None = None,
        ip_address: str | None = None,
    ) -> SecurityAlert | None:
        key = f"sec:failed_login:{email.lower()}:{ip_address or 'unknown'}"
        count = redis_store.incr_with_ttl(key, self.settings.SECURITY_WINDOW_SECONDS)
        if count >= self.settings.ALERT_FAILED_LOGIN_THRESHOLD:
            severity = "CRITICAL" if count >= self.settings.ALERT_FAILED_LOGIN_THRESHOLD * 2 else "HIGH"
            alert = self._upsert_or_create_alert(
                rule_code="REPEATED_FAILED_LOGIN",
                title="Repeated Failed Login Attempts",
                description=f"{count} failed login attempts detected for {email} within {self.settings.SECURITY_WINDOW_SECONDS}s.",
                severity=severity,
                user_id=user_id,
                user_email=email,
                resource_type="user",
                resource_id=user_id,
                source_ip=ip_address,
                trigger_count=count,
            )
            if user_id:
                self.notifications.create_notification(
                    user_id=user_id,
                    category="SECURITY",
                    title="Multiple failed sign-in attempts",
                    message=f"We detected {count} unsuccessful sign-in attempts on your account recently.",
                    resource_type="security_alert",
                    resource_id=alert.id,
                    recipient_email=email,
                    send_email=True,
                )
            return alert
        return None

    def record_unauthorized_access(
        self,
        user_id: str | None,
        user_email: str | None,
        resource_id: str,
        operation: str,
        ip_address: str | None = None,
    ) -> SecurityAlert | None:
        actor_key = user_id or ip_address or "anonymous"
        key = f"sec:unauth:{actor_key}:{resource_id}"
        count = redis_store.incr_with_ttl(key, self.settings.SECURITY_WINDOW_SECONDS)
        if count >= self.settings.ALERT_UNAUTHORIZED_ACCESS_THRESHOLD:
            return self._upsert_or_create_alert(
                rule_code="REPEATED_UNAUTHORIZED_ACCESS",
                title="Repeated Unauthorized File Access",
                description=f"{count} denied attempts ({operation}) on file {resource_id[:8]}… within {self.settings.SECURITY_WINDOW_SECONDS}s.",
                severity="HIGH",
                user_id=user_id,
                user_email=user_email,
                resource_type="file",
                resource_id=resource_id,
                source_ip=ip_address,
                trigger_count=count,
            )
        return None

    def record_expired_link_attempt(
        self,
        share_id: str,
        file_id: str,
        ip_address: str | None = None,
    ) -> SecurityAlert | None:
        key = f"sec:expired_link:{share_id}:{ip_address or 'unknown'}"
        count = redis_store.incr_with_ttl(key, self.settings.SECURITY_WINDOW_SECONDS)
        if count >= self.settings.ALERT_EXPIRED_LINK_THRESHOLD:
            return self._upsert_or_create_alert(
                rule_code="EXPIRED_SHARE_ACCESS_ATTEMPT",
                title="Expired Share Link Access Attempts",
                description=f"{count} access attempts detected against expired share {share_id[:8]}….",
                severity="MEDIUM",
                resource_type="share",
                resource_id=share_id,
                source_ip=ip_address,
                trigger_count=count,
            )
        return None

    def record_revoked_access_attempt(
        self,
        share_id: str,
        file_id: str,
        user_id: str | None = None,
        user_email: str | None = None,
        ip_address: str | None = None,
    ) -> SecurityAlert | None:
        key = f"sec:revoked_access:{share_id}:{user_id or ip_address or 'unknown'}"
        count = redis_store.incr_with_ttl(key, self.settings.SECURITY_WINDOW_SECONDS)
        if count >= self.settings.ALERT_REVOKED_LINK_THRESHOLD:
            return self._upsert_or_create_alert(
                rule_code="REVOKED_ACCESS_ATTEMPT",
                title="Access Attempt After Revocation",
                description=f"Attempted access to revoked share {share_id[:8]}… for file {file_id[:8]}….",
                severity="HIGH",
                user_id=user_id,
                user_email=user_email,
                resource_type="share",
                resource_id=share_id,
                source_ip=ip_address,
                trigger_count=count,
            )
        return None

    def record_download_activity(
        self,
        user_id: str,
        user_email: str,
        file_id: str,
        ip_address: str | None = None,
    ) -> SecurityAlert | None:
        key = f"sec:downloads:{user_id}"
        count = redis_store.incr_with_ttl(key, self.settings.SECURITY_WINDOW_SECONDS)
        if count >= self.settings.ALERT_UNUSUAL_DOWNLOAD_THRESHOLD:
            return self._upsert_or_create_alert(
                rule_code="UNUSUAL_DOWNLOAD_VOLUME",
                title="Unusual Download Activity",
                description=f"User {user_email} performed {count} downloads within {self.settings.SECURITY_WINDOW_SECONDS}s.",
                severity="MEDIUM",
                user_id=user_id,
                user_email=user_email,
                resource_type="file",
                resource_id=file_id,
                source_ip=ip_address,
                trigger_count=count,
            )
        return None

    def record_sharing_activity(
        self,
        user_id: str,
        user_email: str,
        share_id: str,
        ip_address: str | None = None,
    ) -> SecurityAlert | None:
        key = f"sec:shares:{user_id}"
        count = redis_store.incr_with_ttl(key, self.settings.SECURITY_WINDOW_SECONDS)
        if count >= self.settings.ALERT_ABNORMAL_SHARING_THRESHOLD:
            return self._upsert_or_create_alert(
                rule_code="ABNORMAL_SHARING_VOLUME",
                title="Abnormal Sharing Activity",
                description=f"User {user_email} created {count} shares within {self.settings.SECURITY_WINDOW_SECONDS}s.",
                severity="MEDIUM",
                user_id=user_id,
                user_email=user_email,
                resource_type="share",
                resource_id=share_id,
                source_ip=ip_address,
                trigger_count=count,
            )
        return None

    def list_alerts(
        self,
        status: str | None = None,
        severity: str | None = None,
        page: int = 1,
        page_size: int = 25,
    ) -> tuple[list[SecurityAlert], int]:
        stmt = select(SecurityAlert)
        count_stmt = select(func.count(SecurityAlert.id))
        if status and status.upper() != "ALL":
            stmt = stmt.where(SecurityAlert.status == status.upper())
            count_stmt = count_stmt.where(SecurityAlert.status == status.upper())
        if severity and severity.upper() != "ALL":
            stmt = stmt.where(SecurityAlert.severity == severity.upper())
            count_stmt = count_stmt.where(SecurityAlert.severity == severity.upper())

        total = int(self.db.scalar(count_stmt) or 0)
        skip = (page - 1) * page_size
        items = list(
            self.db.scalars(
                stmt.order_by(SecurityAlert.created_at.desc()).offset(skip).limit(page_size)
            ).all()
        )
        return items, total

    def get_alert(self, alert_id: str) -> SecurityAlert:
        alert = self.db.scalar(select(SecurityAlert).where(SecurityAlert.id == alert_id))
        if not alert:
            raise ResourceNotFoundError("Security alert not found.")
        return alert

    def update_alert_status(
        self,
        alert_id: str,
        new_status: str,
        admin: User,
        ip_address: str | None = None,
    ) -> SecurityAlert:
        normalized = new_status.upper().strip()
        if normalized not in VALID_ALERT_STATUSES:
            raise ValidationError(f"Invalid alert status '{new_status}'.")
        alert = self.get_alert(alert_id)
        old_status = alert.status
        alert.status = normalized
        now = datetime.now(timezone.utc)
        if normalized == "ACKNOWLEDGED":
            alert.acknowledged_by = admin.id
            alert.acknowledged_at = now
        elif normalized == "RESOLVED":
            alert.resolved_at = now
        self.db.commit()
        self.db.refresh(alert)

        self.activity.record(
            action="SECURITY_ALERT_STATUS_UPDATED",
            actor_id=admin.id,
            actor_email=admin.email,
            resource_type="security_alert",
            resource_id=alert.id,
            ip_address=ip_address,
            details={"from": old_status, "to": normalized, "rule_code": alert.rule_code},
        )
        return alert
