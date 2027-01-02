import asyncio
import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import patch

from fastapi import BackgroundTasks
import audit
import routers.audit as audit_routes
from database import Base
from main import activity_monitor
from models import FileModel, User
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from user_notifications import notify_file_download


class MonitoringFeatureTests(unittest.TestCase):
    def setUp(self):
        self.request = SimpleNamespace(
            method="POST",
            url=SimpleNamespace(path="/auth/user/login"),
            client=SimpleNamespace(host="192.0.2.10"),
            headers={"user-agent": "test-client"},
        )

    def test_file_download_notifies_downloader_and_owner_once(self):
        with patch("user_notifications.notify_user") as notify:
            notify_file_download(
                file_id=7,
                filename="report.pdf",
                owner_user_id=10,
                owner_email="owner@example.com",
                downloader_user_id=20,
                downloader_email="member@example.com",
                background_tasks=BackgroundTasks(),
            )

        self.assertEqual(
            [call.kwargs["user_id"] for call in notify.call_args_list],
            [20, 10],
        )
        self.assertEqual(
            [call.kwargs["category"] for call in notify.call_args_list],
            ["file_download", "file_download"],
        )

        with patch("user_notifications.notify_user") as notify:
            notify_file_download(
                file_id=7,
                filename="report.pdf",
                owner_user_id=20,
                owner_email="member@example.com",
                downloader_user_id=20,
                downloader_email="member@example.com",
                background_tasks=BackgroundTasks(),
            )
        notify.assert_called_once()

    def test_repeated_login_failures_create_an_ip_alert(self):
        with patch.object(audit, "audit_collection") as logs, patch.object(
            audit, "notifications_collection"
        ) as notifications:
            logs.count_documents.return_value = 5

            audit.record_audit_event(
                "LOGIN_FAILED",
                status="failure",
                user_email="member@example.com",
                request=self.request,
            )

        event = logs.insert_one.call_args.args[0]
        self.assertEqual(event["request"]["client_ip"], "192.0.2.10")
        self.assertEqual(event["request"]["path"], "/auth/user/login")
        notifications.update_one.assert_called_once()
        alert = notifications.update_one.call_args.args[1]["$setOnInsert"]
        self.assertEqual(alert["severity"], "high")
        self.assertEqual(alert["evidence"]["attempts"], 5)

    def test_download_burst_creates_one_deduplicated_alert(self):
        timestamp = datetime.now(timezone.utc)
        event = {
            "action": "FILE_DOWNLOAD",
            "timestamp": timestamp,
            "user_id": 42,
            "user_email": "member@example.com",
        }
        with patch.object(audit, "audit_collection") as logs, patch.object(
            audit, "notifications_collection"
        ) as notifications:
            logs.count_documents.return_value = 25
            audit._detect_suspicious_activity(event)

        query = logs.count_documents.call_args.args[0]
        self.assertEqual(query["user_id"], 42)
        self.assertEqual(query["action"]["$in"], [
            "FILE_DOWNLOAD",
            "FILE_SHARE_LINK_DOWNLOADED",
        ])
        notification = notifications.update_one.call_args.args[1]["$setOnInsert"]
        self.assertEqual(notification["severity"], "medium")
        self.assertFalse(notification["read"])

    def test_repeated_authorization_failures_create_an_ip_alert(self):
        event = {
            "action": "AUTHORIZATION_FAILED",
            "timestamp": datetime.now(timezone.utc),
            "request": {"client_ip": "192.0.2.10"},
        }
        with patch.object(audit, "audit_collection") as logs, patch.object(
            audit, "notifications_collection"
        ) as notifications:
            logs.count_documents.return_value = 10
            audit._detect_suspicious_activity(event)

        query = logs.count_documents.call_args.args[0]
        self.assertEqual(query["action"], "AUTHORIZATION_FAILED")
        self.assertEqual(query["request.client_ip"], "192.0.2.10")
        alert = notifications.update_one.call_args.args[1]["$setOnInsert"]
        self.assertEqual(alert["severity"], "high")
        self.assertIn("access-denied", alert["title"])

    def test_share_creation_burst_creates_a_deduplicated_alert(self):
        event = {
            "action": "FILE_SHARE_LINK_CREATED",
            "timestamp": datetime.now(timezone.utc),
            "user_id": 42,
            "user_email": "member@example.com",
        }
        with patch.object(audit, "audit_collection") as logs, patch.object(
            audit, "notifications_collection"
        ) as notifications:
            logs.count_documents.return_value = 10
            audit._detect_suspicious_activity(event)

        query = logs.count_documents.call_args.args[0]
        self.assertEqual(query["user_id"], 42)
        self.assertEqual(
            query["action"]["$in"],
            ["FILE_SHARE_CREATED", "FILE_SHARE_LINK_CREATED"],
        )
        alert = notifications.update_one.call_args.args[1]["$setOnInsert"]
        self.assertEqual(alert["severity"], "medium")
        self.assertEqual(alert["evidence"]["shares"], 10)

    def test_anonymous_share_download_burst_uses_source_ip(self):
        event = {
            "action": "FILE_SHARE_LINK_DOWNLOADED",
            "timestamp": datetime.now(timezone.utc),
            "request": {"client_ip": "192.0.2.10"},
        }
        with patch.object(audit, "audit_collection") as logs, patch.object(
            audit, "notifications_collection"
        ) as notifications:
            logs.count_documents.return_value = 25
            audit._detect_suspicious_activity(event)

        self.assertEqual(
            logs.count_documents.call_args.args[0]["request.client_ip"],
            "192.0.2.10",
        )
        key = notifications.update_one.call_args.args[0]["dedupe_key"]
        self.assertIn("ip:192.0.2.10", key)

    def test_login_failures_below_threshold_do_not_create_alerts(self):
        with patch.object(audit, "audit_collection") as logs, patch.object(
            audit, "notifications_collection"
        ) as notifications:
            logs.count_documents.return_value = 4
            audit.record_audit_event(
                "LOGIN_FAILED",
                status="failure",
                user_email="member@example.com",
                request=self.request,
            )

        notifications.update_one.assert_not_called()

    def test_activity_monitor_records_authenticated_request_context(self):
        request = SimpleNamespace(
            url=SimpleNamespace(path="/files/9/download"),
            state=SimpleNamespace(
                user=SimpleNamespace(id=12, email="member@example.com")
            ),
            method="GET",
            client=SimpleNamespace(host="192.0.2.10"),
            headers={"user-agent": "test-client"},
        )
        response = SimpleNamespace(status_code=200)

        async def call_next(_request):
            return response

        with patch("main.activity_collection.insert_one") as insert_one:
            result = asyncio.run(activity_monitor(request, call_next))

        self.assertIs(result, response)
        activity = insert_one.call_args.args[0]
        self.assertEqual(activity["user_id"], 12)
        self.assertEqual(activity["user_email"], "member@example.com")
        self.assertEqual(activity["status_code"], 200)

    def test_activity_monitor_audits_failed_authorization_requests(self):
        request = SimpleNamespace(
            url=SimpleNamespace(path="/files/9/download"),
            state=SimpleNamespace(),
            method="GET",
            client=SimpleNamespace(host="192.0.2.10"),
            headers={"user-agent": "test-client"},
        )
        response = SimpleNamespace(status_code=403)

        async def call_next(_request):
            return response

        with patch("main.activity_collection.insert_one"), patch(
            "main.record_audit_event"
        ) as record_audit_event:
            result = asyncio.run(activity_monitor(request, call_next))

        self.assertIs(result, response)
        self.assertEqual(record_audit_event.call_args.args[0], "AUTHORIZATION_FAILED")
        self.assertEqual(
            record_audit_event.call_args.kwargs["details"]["status_code"],
            403,
        )
        self.assertIs(record_audit_event.call_args.kwargs["request"], request)

    def test_security_report_includes_authorization_and_api_failures(self):
        admin = User(
            id=21,
            email="admin@example.com",
            hashed_password="unused",
            role="admin",
        )
        with patch.object(audit_routes, "audit_collection") as logs, patch.object(
            audit_routes, "notifications_collection"
        ) as notifications:
            logs.aggregate.return_value = [
                {"_id": "AUTHORIZATION_FAILED", "count": 3},
            ]
            logs.count_documents.return_value = 3
            notifications.count_documents.return_value = 0
            result = audit_routes.get_security_report(current_user=admin)

        action_filter = logs.find.call_args.args[0]["action"]["$in"]
        self.assertIn("AUTHORIZATION_FAILED", action_filter)
        self.assertIn("API_REQUEST_FAILED", action_filter)
        self.assertEqual(
            result["events_by_action"],
            [{"action": "AUTHORIZATION_FAILED", "count": 3}],
        )

    def test_storage_analytics_reports_known_and_unknown_file_sizes(self):
        engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(engine)
        db = sessionmaker(bind=engine)()
        try:
            owner = User(
                id=20,
                email="owner@example.com",
                hashed_password="unused",
                role="user",
            )
            db.add_all([
                owner,
                FileModel(
                    id=30,
                    filename="known.txt",
                    file_path="users/20/files/known.enc",
                    owner_id=20,
                    size_bytes=123,
                ),
                FileModel(
                    id=31,
                    filename="legacy.txt",
                    file_path="users/20/files/legacy.enc",
                    owner_id=20,
                    size_bytes=None,
                ),
            ])
            db.commit()
            admin = User(
                id=21,
                email="admin@example.com",
                hashed_password="unused",
                role="admin",
            )
            with patch.object(audit_routes, "activity_collection") as activity, patch.object(
                audit_routes, "audit_collection"
            ) as logs, patch.object(audit_routes, "notifications_collection") as notifications:
                activity.count_documents.return_value = 4
                logs.count_documents.return_value = 3
                notifications.count_documents.return_value = 1
                result = audit_routes.get_storage_analytics(db, admin)

            self.assertEqual(result["file_count"], 2)
            self.assertEqual(result["storage_bytes"], 123)
            self.assertEqual(result["files_with_unknown_size"], 1)
            self.assertEqual(result["activity_last_7_days"], 4)
            self.assertEqual(result["files_by_owner"][0]["email"], "owner@example.com")
        finally:
            db.close()
            Base.metadata.drop_all(engine)
            engine.dispose()

    def test_admin_permission_report_lists_platform_roles_and_share_counts(self):
        engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(engine)
        db = sessionmaker(bind=engine)()
        try:
            admin = User(
                id=21,
                email="admin@example.com",
                hashed_password="unused",
                role="admin",
                is_active=True,
            )
            member = User(
                id=22,
                email="member@example.com",
                hashed_password="unused",
                role="user",
                is_active=False,
            )
            db.add_all([admin, member])
            db.commit()

            result = audit_routes.get_permission_assignments(db, admin)

            self.assertEqual(
                result["platform_roles"],
                [
                    {
                        "user_id": 21,
                        "email": "admin@example.com",
                        "role": "admin",
                        "is_active": True,
                    },
                    {
                        "user_id": 22,
                        "email": "member@example.com",
                        "role": "user",
                        "is_active": False,
                    },
                ],
            )
            self.assertEqual(result["active_share_links"], 0)
            self.assertEqual(result["user_shares"], [])
        finally:
            db.close()
            Base.metadata.drop_all(engine)
            engine.dispose()

    def test_system_status_reports_service_availability(self):
        admin = User(
            id=21,
            email="admin@example.com",
            hashed_password="unused",
            role="admin",
        )
        connection = SimpleNamespace(execute=lambda _statement: None)
        with patch.object(audit_routes, "engine") as database_engine, patch.object(
            audit_routes, "mongo_client"
        ) as mongo_client, patch.object(audit_routes, "redis_client") as redis_client:
            database_engine.connect.return_value.__enter__.return_value = connection
            result = audit_routes.get_system_status(admin)

        self.assertEqual(
            result["services"],
            {
                "postgresql": "available",
                "mongodb": "available",
                "redis": "available",
            },
        )
        mongo_client.admin.command.assert_called_once_with("ping")
        redis_client.ping.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
