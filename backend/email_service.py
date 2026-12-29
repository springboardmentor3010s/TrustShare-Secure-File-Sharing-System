import os
import smtplib
from email.message import EmailMessage
from pathlib import Path

from dotenv import load_dotenv


# Load the project's root .env file
BASE_DIR = Path(__file__).resolve().parent.parent
ENV_FILE = BASE_DIR / ".env"

load_dotenv(ENV_FILE)


def send_share_email(
    recipient_email: str,
    subject: str,
    text_body: str,
    html_body: str
):
    smtp_host = os.getenv("SMTP_HOST", "smtp.gmail.com")
    smtp_port = int(os.getenv("SMTP_PORT", "587"))
    smtp_email = os.getenv("SMTP_EMAIL", "").strip()
    smtp_password = os.getenv("SMTP_PASSWORD", "").replace(" ", "").strip()

    if not smtp_email or not smtp_password:
        raise ValueError(
            "SMTP_EMAIL or SMTP_PASSWORD is missing from the root .env file"
        )

    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = smtp_email
    message["To"] = recipient_email

    message.set_content(text_body)

    message.add_alternative(
        html_body,
        subtype="html"
    )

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
            f"Email delivery failed: {error}"
        ) from error

    return True