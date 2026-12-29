
import os
import smtplib
from email.message import EmailMessage

from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from models import Notification, User


def send_email_notification(email, title, message):
    """
    Send an email notification if SMTP settings are configured.
    Email failures must never interrupt the main application.
    """
    smtp_host = os.getenv("SMTP_HOST")
    smtp_port = int(os.getenv("SMTP_PORT", "587"))
    smtp_username = os.getenv("SMTP_USERNAME")
    smtp_password = os.getenv("SMTP_PASSWORD")
    sender_email = os.getenv("SMTP_FROM_EMAIL")
    use_tls = os.getenv("SMTP_USE_TLS", "true").lower() == "true"

    if not smtp_host or not sender_email:
        return False

    try:
        email_message = EmailMessage()
        email_message["Subject"] = title
        email_message["From"] = sender_email
        email_message["To"] = email
        email_message.set_content(message)

        with smtplib.SMTP(smtp_host, smtp_port, timeout=10) as server:
            if use_tls:
                server.starttls()

            if smtp_username and smtp_password:
                server.login(smtp_username, smtp_password)

            server.send_message(email_message)

        return True

    except Exception as error:
        print(f"Email notification failed: {error}")
        return False


def create_notification(
    db: Session,
    user_id: int,
    title: str,
    message: str,
    notification_type: str,
    reference_type: str = None,
    reference_id: int = None,
    dedupe_key: str = None,
    send_email: bool = True
):
    """
    Create an in-app notification and optionally send an email.
    """

    try:
        if dedupe_key:
            existing = db.query(Notification).filter(
                Notification.dedupe_key == dedupe_key
            ).first()

            if existing:
                return existing

        notification = Notification(
            user_id=user_id,
            title=title,
            message=message,
            notification_type=notification_type,
            reference_type=reference_type,
            reference_id=reference_id,
            dedupe_key=dedupe_key
        )

        db.add(notification)
        db.commit()
        db.refresh(notification)

        if send_email:
            user = db.query(User).filter(User.id == user_id).first()

            if user and user.email:
                send_email_notification(
                    user.email,
                    title,
                    message
                )

        return notification

    except IntegrityError:
        db.rollback()

        if dedupe_key:
            return db.query(Notification).filter(
                Notification.dedupe_key == dedupe_key
            ).first()

        print("Notification could not be created.")
        return None

    except Exception as error:
        db.rollback()
        print(f"Notification creation failed: {error}")
        return None
