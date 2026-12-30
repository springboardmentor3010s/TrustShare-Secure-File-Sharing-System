"""Optional services; local demo works without accounts or cloud credentials."""
import os, smtplib, ssl, logging
from email.message import EmailMessage
logger = logging.getLogger("trustshare")

def email_enabled():
    return bool(os.getenv("SMTP_HOST") and os.getenv("SMTP_FROM"))

def mail(to, subject, body):
    if not email_enabled():
        return False
    message = EmailMessage()
    message["From"] = os.environ["SMTP_FROM"]
    message["To"] = to
    message["Subject"] = subject
    message.set_content(body)
    try:
        with smtplib.SMTP(os.environ["SMTP_HOST"], int(os.getenv("SMTP_PORT", "587")), timeout=8) as smtp:
            smtp.starttls(context=ssl.create_default_context())
            if os.getenv("SMTP_USER"):
                smtp.login(os.environ["SMTP_USER"], os.environ["SMTP_PASSWORD"])
            smtp.send_message(message)
        return True
    except Exception:
        logger.exception("SMTP delivery failed")
        return False

def mirror(event):
    if os.getenv("MONGO_URL"):
        try:
            from pymongo import MongoClient
            with MongoClient(os.environ["MONGO_URL"], serverSelectionTimeoutMS=2000) as client:
                client.trustshare.audit_logs.update_one({"id": event["id"]}, {"$set": event}, upsert=True)
        except Exception:
            logger.exception("MongoDB audit copy failed; primary database retained the event")

def cache_session(jti, uid, ttl):
    if os.getenv("REDIS_URL"):
        try:
            import redis
            r = redis.Redis.from_url(os.environ["REDIS_URL"], socket_timeout=2)
            if ttl:
                r.setex("trustshare:session:" + jti, ttl, str(uid))
            else:
                r.delete("trustshare:session:" + jti)
        except Exception:
            logger.exception("Redis cache unavailable; primary database remains authoritative")
