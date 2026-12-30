import os
import smtplib
import hashlib
from datetime import datetime, timezone
from email.message import EmailMessage
from pathlib import Path

import requests
from dotenv import load_dotenv


BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def check_emailjs_limits(recipient_email: str):
    from database import redis_client

    now = datetime.now(timezone.utc)
    day = now.strftime("%Y-%m-%d")
    month = now.strftime("%Y-%m")

    recipient_hash = hashlib.sha256(
        recipient_email.lower().encode("utf-8")
    ).hexdigest()

    if not redis_client.set(
        "trustshare:emailjs:sending",
        "1",
        nx=True,
        ex=1
    ):
        raise RuntimeError(
            "Please wait before sending another invitation"
        )

    daily_key = f"trustshare:emailjs:daily:{day}"
    monthly_key = f"trustshare:emailjs:monthly:{month}"
    recipient_key = (
        f"trustshare:emailjs:recipient:{day}:{recipient_hash}"
    )

    with redis_client.pipeline(transaction=True) as pipe:
        pipe.incr(daily_key)
        pipe.expire(daily_key, 172800)

        pipe.incr(monthly_key)
        pipe.expire(monthly_key, 3456000)

        pipe.incr(recipient_key)
        pipe.expire(recipient_key, 172800)

        results = pipe.execute()

    if (
        results[0] > 25
        or results[2] > 180
        or results[4] > 10
    ):
        raise RuntimeError(
            "Invitation sending limit reached"
        )


def send_with_emailjs(
    recipient_email: str,
    subject: str,
    html_body: str
):
    from email_validator import validate_email

    recipient_email = validate_email(
        recipient_email,
        check_deliverability=False
    ).normalized

    service_id = os.getenv("EMAILJS_SERVICE_ID", "").strip()
    template_id = os.getenv("EMAILJS_TEMPLATE_ID", "").strip()
    public_key = os.getenv("EMAILJS_PUBLIC_KEY", "").strip()
    private_key = os.getenv("EMAILJS_PRIVATE_KEY", "").strip()

    if not all([
        service_id,
        template_id,
        public_key,
        private_key
    ]):
        raise RuntimeError(
            "EmailJS configuration is incomplete"
        )

    check_emailjs_limits(recipient_email)

    safe_subject = subject.replace(
        "\r", " "
    ).replace("\n", " ")

    payload = {
        "service_id": service_id,
        "template_id": template_id,
        "user_id": public_key,
        "accessToken": private_key,
        "template_params": {
            "recipient_email": recipient_email,
            "subject": safe_subject,
            "html_body": html_body
        }
    }

    try:
        response = requests.post(
            "https://api.emailjs.com/api/v1.0/email/send",
            json=payload,
            timeout=30,
            allow_redirects=False
        )

    except requests.RequestException:
        raise RuntimeError(
            "EmailJS connection failed"
        ) from None

    if not 200 <= response.status_code < 300:
        print(
            f"EmailJS delivery failed: HTTP {response.status_code}",
            flush=True
        )

        raise RuntimeError(
            "EmailJS could not send the invitation"
        )

    return True


def send_with_smtp(
    recipient_email: str,
    subject: str,
    text_body: str,
    html_body: str
):
    smtp_host = os.getenv("SMTP_HOST", "smtp.gmail.com")
    smtp_port = int(os.getenv("SMTP_PORT", "587"))
    smtp_email = os.getenv("SMTP_EMAIL", "").strip()

    smtp_password = os.getenv(
        "SMTP_PASSWORD", ""
    ).replace(" ", "").strip()

    if not smtp_email or not smtp_password:
        raise ValueError(
            "SMTP_EMAIL or SMTP_PASSWORD is missing"
        )

    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = smtp_email
    message["To"] = recipient_email

    message.set_content(text_body)
    message.add_alternative(html_body, subtype="html")

    try:
        if smtp_port == 465:
            with smtplib.SMTP_SSL(
                smtp_host,
                smtp_port,
                timeout=30
            ) as server:

                server.login(
                    smtp_email,
                    smtp_password
                )

                server.send_message(message)

        else:
            with smtplib.SMTP(
                smtp_host,
                smtp_port,
                timeout=30
            ) as server:

                server.ehlo()
                server.starttls()
                server.ehlo()

                server.login(
                    smtp_email,
                    smtp_password
                )

                server.send_message(message)

    except Exception as error:
        raise RuntimeError(
            f"SMTP email delivery failed: {type(error).__name__}"
        ) from error

    return True


def send_share_email(
    recipient_email: str,
    subject: str,
    text_body: str,
    html_body: str
):
    email_provider = os.getenv(
        "EMAIL_PROVIDER", "smtp"
    ).strip().lower()

    provider_label = (
        email_provider
        if email_provider in ["smtp", "emailjs"]
        else "unknown"
    )

    print(
        f"TrustShare email provider: {provider_label}",
        flush=True
    )

    try:
        if email_provider == "emailjs":
            return send_with_emailjs(
                recipient_email=recipient_email,
                subject=subject,
                html_body=html_body
            )

        if email_provider == "smtp":
            return send_with_smtp(
                recipient_email=recipient_email,
                subject=subject,
                text_body=text_body,
                html_body=html_body
            )

        raise RuntimeError("Unsupported email provider")

    except Exception as error:
        safe_messages = [
            "EmailJS configuration is incomplete",
            "EmailJS connection failed",
            "EmailJS could not send the invitation",
            "Invitation sending limit reached",
            "Please wait before sending another invitation",
            "Unsupported email provider",
            "SMTP_EMAIL or SMTP_PASSWORD is missing"
        ]

        reason = (
            str(error)
            if str(error) in safe_messages
            else type(error).__name__
        )

        print(
            f"TrustShare email error: {reason}",
            flush=True
        )

        raise