import smtplib
import threading
from datetime import datetime, timezone
from email.message import EmailMessage

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import ResourceNotFoundError
from app.core.logging import logger
from app.models.notification import Notification


class NotificationService:
    """
    Centralized notification service supporting persistent in-app notifications
    and optional non-blocking SMTP email delivery.
    Email failures are logged safely and never disrupt primary user workflows.
    """

    def __init__(self, db: Session) -> None:
        self.db = db
        self.settings = get_settings()

    def create_notification(
        self,
        user_id: str,
        category: str,
        title: str,
        message: str,
        resource_type: str | None = None,
        resource_id: str | None = None,
        recipient_email: str | None = None,
        send_email: bool = False,
    ) -> Notification:
        notif = Notification(
            user_id=user_id,
            category=category,
            title=title[:180],
            message=message,
            resource_type=resource_type,
            resource_id=resource_id,
            is_read=False,
        )
        self.db.add(notif)
        self.db.commit()
        self.db.refresh(notif)

        if send_email and recipient_email:
            self.dispatch_email_async(
                to_email=recipient_email,
                subject=f"[TrustShare] {title}",
                body=message,
            )
        return notif

    def notify_admins(
        self,
        admin_users: list[tuple[str, str]],
        category: str,
        title: str,
        message: str,
        resource_type: str | None = None,
        resource_id: str | None = None,
        send_email: bool = False,
    ) -> None:
        for admin_id, admin_email in admin_users:
            try:
                self.create_notification(
                    user_id=admin_id,
                    category=category,
                    title=title,
                    message=message,
                    resource_type=resource_type,
                    resource_id=resource_id,
                    recipient_email=admin_email,
                    send_email=send_email,
                )
            except Exception as exc:
                logger.warning("Failed to deliver admin notification: %s", exc)

    def dispatch_email_async(self, to_email: str, subject: str, body: str) -> None:
        if not self.settings.SMTP_ENABLED or not self.settings.SMTP_HOST:
            return
        thread = threading.Thread(
            target=self._send_smtp_email,
            args=(to_email, subject, body),
            daemon=True,
        )
        thread.start()

    def _send_smtp_email(self, to_email: str, subject: str, body: str) -> None:
        try:
            msg = EmailMessage()
            msg["From"] = self.settings.SMTP_FROM_EMAIL
            msg["To"] = to_email
            msg["Subject"] = subject
            msg.set_content(body)

            with smtplib.SMTP(
                self.settings.SMTP_HOST,
                self.settings.SMTP_PORT,
                timeout=self.settings.SMTP_TIMEOUT_SECONDS,
            ) as smtp:
                if self.settings.SMTP_USE_TLS:
                    smtp.starttls()
                if self.settings.SMTP_USERNAME and self.settings.SMTP_PASSWORD:
                    smtp.login(self.settings.SMTP_USERNAME, self.settings.SMTP_PASSWORD)
                smtp.send_message(msg)
        except Exception as exc:
            logger.warning("SMTP email delivery failed (non-blocking): %s", exc)

    def list_notifications(
        self,
        user_id: str,
        unread_only: bool = False,
        category: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[Notification], int]:
        stmt = select(Notification).where(Notification.user_id == user_id)
        count_stmt = select(func.count(Notification.id)).where(Notification.user_id == user_id)

        if unread_only:
            stmt = stmt.where(Notification.is_read.is_(False))
            count_stmt = count_stmt.where(Notification.is_read.is_(False))
        if category and category.lower() != "all":
            stmt = stmt.where(Notification.category == category)
            count_stmt = count_stmt.where(Notification.category == category)

        total = int(self.db.scalar(count_stmt) or 0)
        skip = (page - 1) * page_size
        items = list(
            self.db.scalars(
                stmt.order_by(Notification.created_at.desc()).offset(skip).limit(page_size)
            ).all()
        )
        return items, total

    def unread_count(self, user_id: str) -> int:
        stmt = select(func.count(Notification.id)).where(
            Notification.user_id == user_id,
            Notification.is_read.is_(False),
        )
        return int(self.db.scalar(stmt) or 0)

    def mark_as_read(self, user_id: str, notification_id: str) -> Notification:
        notif = self.db.scalar(
            select(Notification).where(
                Notification.id == notification_id,
                Notification.user_id == user_id,
            )
        )
        if not notif:
            raise ResourceNotFoundError("Notification not found.")
        if not notif.is_read:
            notif.is_read = True
            notif.read_at = datetime.now(timezone.utc)
            self.db.commit()
            self.db.refresh(notif)
        return notif

    def mark_all_read(self, user_id: str) -> int:
        stmt = (
            update(Notification)
            .where(Notification.user_id == user_id, Notification.is_read.is_(False))
            .values(is_read=True, read_at=datetime.now(timezone.utc))
            .execution_options(synchronize_session=False)
        )
        result = self.db.execute(stmt)
        self.db.commit()
        return int(result.rowcount or 0)
