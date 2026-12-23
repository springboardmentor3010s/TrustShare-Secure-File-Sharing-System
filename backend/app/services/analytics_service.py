from datetime import datetime, timedelta, timezone

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.constants import FileStatus
from app.database.mongodb import mongo_store
from app.database.postgres import check_postgres_health
from app.database.redis import redis_store
from app.models.file import File
from app.models.notification import Notification
from app.models.security_alert import SecurityAlert
from app.models.share import Share
from app.models.user import User
from app.services.activity_service import ActivityService
from app.services.notification_service import NotificationService


class AnalyticsService:
    """Real database-backed analytics aggregations using PostgreSQL/SQLAlchemy and MongoDB."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.settings = get_settings()
        self.activity = ActivityService()
        self.notifications = NotificationService(db)

    def _since_iso(self, days: int) -> str:
        return (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()

    def _fill_daily_series(
        self,
        raw: list[dict],
        days: int,
        action_map: dict[str, str],
    ) -> list[dict]:
        by_day = {row["date"]: row for row in raw}
        today = datetime.now(timezone.utc).date()
        series: list[dict] = []
        for offset in range(days - 1, -1, -1):
            d = (today - timedelta(days=offset)).isoformat()
            row = by_day.get(d, {})
            entry: dict = {"date": d}
            for action_name, output_key in action_map.items():
                entry[output_key] = int(row.get(action_name, 0))
            series.append(entry)
        return series

    def get_user_analytics(self, user: User) -> dict:
        now = datetime.now(timezone.utc)
        soon = now + timedelta(hours=48)

        total_files = int(
            self.db.scalar(
                select(func.count(File.id)).where(
                    File.owner_id == user.id,
                    File.status == FileStatus.AVAILABLE.value,
                )
            )
            or 0
        )
        storage_used = int(
            self.db.scalar(
                select(func.coalesce(func.sum(File.file_size), 0)).where(
                    File.owner_id == user.id,
                    File.status == FileStatus.AVAILABLE.value,
                )
            )
            or 0
        )
        shared_by_me = int(
            self.db.scalar(
                select(func.count(Share.id))
                .join(File, Share.file_id == File.id)
                .where(
                    Share.creator_id == user.id,
                    Share.is_revoked.is_(False),
                    File.status == FileStatus.AVAILABLE.value,
                )
            )
            or 0
        )
        shared_with_me = int(
            self.db.scalar(
                select(func.count(Share.id))
                .join(File, Share.file_id == File.id)
                .where(
                    Share.recipient_id == user.id,
                    Share.is_revoked.is_(False),
                    or_(Share.expires_at.is_(None), Share.expires_at > now),
                    File.status == FileStatus.AVAILABLE.value,
                )
            )
            or 0
        )
        active_links = int(
            self.db.scalar(
                select(func.count(Share.id))
                .join(File, Share.file_id == File.id)
                .where(
                    Share.creator_id == user.id,
                    Share.token_hash.is_not(None),
                    Share.is_revoked.is_(False),
                    or_(Share.expires_at.is_(None), Share.expires_at > now),
                    File.status == FileStatus.AVAILABLE.value,
                )
            )
            or 0
        )
        expiring_links = int(
            self.db.scalar(
                select(func.count(Share.id))
                .join(File, Share.file_id == File.id)
                .where(
                    Share.creator_id == user.id,
                    Share.is_revoked.is_(False),
                    Share.expires_at.is_not(None),
                    Share.expires_at > now,
                    Share.expires_at <= soon,
                    File.status == FileStatus.AVAILABLE.value,
                )
            )
            or 0
        )

        recent_downloads, _ = self.activity.query_events(
            actor_id=user.id, action="FILE_DOWNLOADED", page=1, page_size=5
        )
        recent_activities = self.activity.get_user_recent_activity(actor_id=user.id, limit=10)
        notifs, _ = self.notifications.list_notifications(user_id=user.id, page=1, page_size=5)

        return {
            "total_files": total_files,
            "storage_used_bytes": storage_used,
            "storage_quota_bytes": user.storage_quota_bytes,
            "shared_by_me_count": shared_by_me,
            "shared_with_me_count": shared_with_me,
            "active_share_links_count": active_links,
            "expiring_share_links_count": expiring_links,
            "unread_notifications_count": self.notifications.unread_count(user.id),
            "recent_downloads": recent_downloads,
            "recent_activity": recent_activities,
            "recent_notifications": [
                {
                    "id": n.id,
                    "category": n.category,
                    "title": n.title,
                    "message": n.message,
                    "is_read": n.is_read,
                    "created_at": n.created_at.isoformat(),
                }
                for n in notifs
            ],
        }

    def get_file_analytics(self, user: User, is_admin: bool, days: int = 14) -> dict:
        days = max(1, min(days, 90))
        file_filter = [File.status == FileStatus.AVAILABLE.value]
        if not is_admin:
            file_filter.append(File.owner_id == user.id)

        total_files = int(self.db.scalar(select(func.count(File.id)).where(*file_filter)) or 0)
        total_storage = int(
            self.db.scalar(select(func.coalesce(func.sum(File.file_size), 0)).where(*file_filter)) or 0
        )

        # File category distribution via SQL GROUP BY
        dist_rows = self.db.execute(
            select(
                File.category,
                func.count(File.id).label("count"),
                func.coalesce(func.sum(File.file_size), 0).label("bytes"),
            )
            .where(*file_filter)
            .group_by(File.category)
        ).all()
        file_type_distribution = [
            {"category": row[0], "count": int(row[1]), "size_bytes": int(row[2])}
            for row in dist_rows
        ]

        # Share counts
        share_filter = [] if is_admin else [Share.creator_id == user.id]
        total_shares = int(self.db.scalar(select(func.count(Share.id)).where(*share_filter)) or 0)
        active_shares = int(
            self.db.scalar(
                select(func.count(Share.id)).where(Share.is_revoked.is_(False), *share_filter)
            )
            or 0
        )

        since_iso = self._since_iso(days)
        daily_raw = mongo_store.aggregate_daily_actions(
            actions=["FILE_UPLOADED", "FILE_DOWNLOADED", "FILE_PREVIEWED"],
            since_iso=since_iso,
        )
        activity_timeline = self._fill_daily_series(
            daily_raw,
            days=days,
            action_map={
                "FILE_UPLOADED": "uploads",
                "FILE_DOWNLOADED": "downloads",
                "FILE_PREVIEWED": "previews",
            },
        )
        most_accessed = mongo_store.aggregate_top_files(action="FILE_DOWNLOADED", limit=5)

        return {
            "total_files": total_files,
            "total_encrypted_storage_bytes": total_storage,
            "total_shares": total_shares,
            "active_shares": active_shares,
            "file_type_distribution": file_type_distribution,
            "activity_timeline": activity_timeline,
            "most_accessed_files": most_accessed,
        }

    def get_security_analytics(self, days: int = 14) -> dict:
        days = max(1, min(days, 90))
        since_iso = self._since_iso(days)
        now = datetime.now(timezone.utc)

        action_counts = mongo_store.aggregate_counts_by_action(since_iso=since_iso)
        open_alerts = int(
            self.db.scalar(
                select(func.count(SecurityAlert.id)).where(SecurityAlert.status == "OPEN")
            )
            or 0
        )
        total_alerts = int(self.db.scalar(select(func.count(SecurityAlert.id))) or 0)
        revoked_shares = int(
            self.db.scalar(select(func.count(Share.id)).where(Share.is_revoked.is_(True))) or 0
        )
        expired_shares = int(
            self.db.scalar(
                select(func.count(Share.id)).where(
                    Share.expires_at.is_not(None),
                    Share.expires_at <= now,
                )
            )
            or 0
        )

        daily_raw = mongo_store.aggregate_daily_actions(
            actions=["USER_LOGIN", "LOGIN_FAILED", "ACCESS_DENIED", "SECURITY_ALERT_CREATED"],
            since_iso=since_iso,
        )
        login_timeline = self._fill_daily_series(
            daily_raw,
            days=days,
            action_map={
                "USER_LOGIN": "successful_logins",
                "LOGIN_FAILED": "failed_logins",
                "ACCESS_DENIED": "unauthorized_attempts",
                "SECURITY_ALERT_CREATED": "alerts",
            },
        )
        recent_events, _ = self.activity.query_events(outcome="FAILURE", page=1, page_size=10)

        return {
            "successful_logins": action_counts.get("USER_LOGIN", 0),
            "failed_logins": action_counts.get("LOGIN_FAILED", 0),
            "unauthorized_access_attempts": action_counts.get("ACCESS_DENIED", 0),
            "open_security_alerts": open_alerts,
            "total_security_alerts": total_alerts,
            "revoked_sharing_permissions": revoked_shares,
            "expired_sharing_links": expired_shares,
            "login_timeline": login_timeline,
            "recent_security_events": recent_events,
        }

    def get_admin_analytics(self) -> dict:
        now = datetime.now(timezone.utc)
        total_users = int(self.db.scalar(select(func.count(User.id))) or 0)
        active_users = int(
            self.db.scalar(select(func.count(User.id)).where(User.is_active.is_(True))) or 0
        )
        suspended_users = total_users - active_users
        total_files = int(
            self.db.scalar(
                select(func.count(File.id)).where(File.status == FileStatus.AVAILABLE.value)
            )
            or 0
        )
        total_storage = int(
            self.db.scalar(
                select(func.coalesce(func.sum(File.file_size), 0)).where(
                    File.status == FileStatus.AVAILABLE.value
                )
            )
            or 0
        )
        total_shares = int(self.db.scalar(select(func.count(Share.id))) or 0)
        active_shares = int(
            self.db.scalar(
                select(func.count(Share.id)).where(
                    Share.is_revoked.is_(False),
                    or_(Share.expires_at.is_(None), Share.expires_at > now),
                )
            )
            or 0
        )
        open_alerts = int(
            self.db.scalar(
                select(func.count(SecurityAlert.id)).where(SecurityAlert.status == "OPEN")
            )
            or 0
        )
        total_notifications = int(self.db.scalar(select(func.count(Notification.id))) or 0)
        recent_admin_events, _ = self.activity.query_events(page=1, page_size=12)

        return {
            "total_users": total_users,
            "active_users": active_users,
            "suspended_users": suspended_users,
            "total_files": total_files,
            "total_storage_bytes": total_storage,
            "total_shares": total_shares,
            "active_shares": active_shares,
            "open_security_alerts": open_alerts,
            "total_notifications": total_notifications,
            "recent_admin_activities": recent_admin_events,
            "system_health": {
                "relational_db": "connected" if check_postgres_health() else "disconnected",
                "audit_mongodb": mongo_store.check_health(),
                "cache_redis": redis_store.check_health(),
                "storage_provider": self.settings.STORAGE_PROVIDER,
                "smtp_enabled": self.settings.SMTP_ENABLED,
            },
        }

    def get_storage_analytics(self, user: User, is_admin: bool) -> dict:
        if is_admin:
            total_quota = int(
                self.db.scalar(select(func.coalesce(func.sum(User.storage_quota_bytes), 0))) or 0
            )
            total_used = int(
                self.db.scalar(
                    select(func.coalesce(func.sum(File.file_size), 0)).where(
                        File.status == FileStatus.AVAILABLE.value
                    )
                )
                or 0
            )
            per_user_rows = self.db.execute(
                select(
                    User.full_name,
                    User.email,
                    User.storage_quota_bytes,
                    func.coalesce(func.sum(File.file_size), 0).label("used"),
                )
                .outerjoin(
                    File,
                    (File.owner_id == User.id) & (File.status == FileStatus.AVAILABLE.value),
                )
                .group_by(User.id, User.full_name, User.email, User.storage_quota_bytes)
                .order_by(func.coalesce(func.sum(File.file_size), 0).desc())
                .limit(10)
            ).all()
            by_user = [
                {
                    "name": row[0],
                    "email": row[1],
                    "quota_bytes": int(row[2]),
                    "used_bytes": int(row[3]),
                }
                for row in per_user_rows
            ]
        else:
            total_quota = int(user.storage_quota_bytes)
            total_used = int(
                self.db.scalar(
                    select(func.coalesce(func.sum(File.file_size), 0)).where(
                        File.owner_id == user.id,
                        File.status == FileStatus.AVAILABLE.value,
                    )
                )
                or 0
            )
            by_user = [
                {
                    "name": user.full_name,
                    "email": user.email,
                    "quota_bytes": total_quota,
                    "used_bytes": total_used,
                }
            ]

        cat_filter = [File.status == FileStatus.AVAILABLE.value]
        if not is_admin:
            cat_filter.append(File.owner_id == user.id)
        cat_rows = self.db.execute(
            select(File.category, func.coalesce(func.sum(File.file_size), 0))
            .where(*cat_filter)
            .group_by(File.category)
        ).all()

        return {
            "total_quota_bytes": total_quota,
            "total_used_bytes": total_used,
            "available_bytes": max(0, total_quota - total_used),
            "utilization_percent": round((total_used / total_quota) * 100, 2) if total_quota > 0 else 0.0,
            "storage_by_category": [{"category": r[0], "size_bytes": int(r[1])} for r in cat_rows],
            "top_users": by_user,
        }
