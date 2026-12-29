
import sys
from pathlib import Path
from datetime import datetime, timedelta

# Make the backend folder available for imports
BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from database import SessionLocal
from models import Share, File
from notification_service import create_notification


def send_expiry_reminders():
    db = SessionLocal()

    try:
        now = datetime.utcnow()
        reminder_deadline = now + timedelta(hours=24)

        expiring_shares = (
            db.query(Share)
            .filter(
                Share.is_revoked == False,
                Share.expires_at.isnot(None),
                Share.expires_at > now,
                Share.expires_at <= reminder_deadline
            )
            .all()
        )

        sent_count = 0

        for share in expiring_shares:
            file_record = (
                db.query(File)
                .filter(File.id == share.file_id)
                .first()
            )

            filename = (
                file_record.original_filename
                if file_record
                else "a shared file"
            )

            notification = create_notification(
                db=db,
                user_id=share.owner_id,
                title="Share link expiring soon",
                message=(
                    f"Your share link for {filename} will expire within "
                    "the next 24 hours."
                ),
                notification_type="sharing",
                reference_type="share",
                reference_id=share.id,
                dedupe_key=f"share_expiry_24h_{share.id}"
            )

            if notification:
                sent_count += 1

        print(f"Expiry reminder check completed.")
        print(f"Expiring share links found: {len(expiring_shares)}")
        print(f"Notifications created or already present: {sent_count}")

    except Exception as error:
        db.rollback()
        print(f"Expiry reminder process failed: {error}")

    finally:
        db.close()


if __name__ == "__main__":
    send_expiry_reminders()
