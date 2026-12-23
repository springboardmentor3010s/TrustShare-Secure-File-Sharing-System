import os
import unittest
from contextlib import contextmanager
from datetime import date

os.environ["PYTHON_DOTENV_DISABLED"] = "1"
os.environ["DATABASE_URL"] = "sqlite://"
os.environ["JWT_SECRET_KEY"] = "unit-test-only"

from fastapi import HTTPException

import audit_logs
import auth


class Result:
    def __init__(self, rows=None, scalar=None):
        self.rows = rows or []
        self.scalar = scalar

    def mappings(self):
        return self

    def all(self):
        return self.rows

    def scalar_one(self):
        return self.scalar


class MonitoringConnection:
    def __init__(self):
        self.executed = []

    def execute(self, statement, params=None):
        sql = " ".join(str(statement).split())
        self.executed.append((sql, params or {}))

        if sql.startswith("SELECT COUNT(*) FROM audit_logs a"):
            return Result(scalar=1)
        if "FROM audit_logs a" in sql:
            return Result(rows=[{
                "id": 11,
                "user_id": 7,
                "user_name": "Test User",
                "user_email": "user@test.invalid",
                "action": "SUSPICIOUS_FILE_SHARING",
                "timestamp": "2026-01-01T10:00:00",
                "details": "Repeated file sharing",
                "file_id": None,
                "status": "alert"
            }])
        if "FROM activity_logs l" in sql:
            return Result(rows=[{
                "id": 12,
                "user_id": 7,
                "user_name": "Test User",
                "user_email": "user@test.invalid",
                "action": "LOGIN",
                "timestamp": "2026-01-01T10:01:00",
                "details": "Failed login attempt",
                "status": "failed",
                "file_id": None
            }])
        if "FROM notifications n" in sql:
            return Result(rows=[{
                "id": 13,
                "user_id": 7,
                "user_name": "Test User",
                "user_email": "user@test.invalid",
                "message": "Multiple file shares detected",
                "is_read": False,
                "timestamp": "2026-01-01T10:00:01",
                "status": "unread"
            }])

        raise AssertionError(f"Unexpected test query: {sql}")


class MonitoringEngine:
    def __init__(self):
        self.connection = MonitoringConnection()

    @contextmanager
    def connect(self):
        yield self.connection


class AdminMonitoringTests(unittest.TestCase):
    def setUp(self):
        self.previous_engine = audit_logs.engine
        self.engine = MonitoringEngine()
        audit_logs.engine = self.engine

    def tearDown(self):
        audit_logs.engine = self.previous_engine

    def test_global_audit_filters_are_bound_and_results_are_safe(self):
        result = audit_logs.get_global_audit_logs(
            user_id=7,
            action="LOGIN",
            start_date=date(2026, 1, 1),
            end_date=date(2026, 1, 2),
            limit=25,
            offset=0,
            current_user={"id": 1, "role": "admin"}
        )

        self.assertEqual(result["total"], 1)
        self.assertEqual(result["logs"][0]["status"], "alert")
        self.assertEqual(
            self.engine.connection.executed[0][1],
            {
                "user_id": 7,
                "action": "%LOGIN%",
                "start_date": date(2026, 1, 1),
                "end_date": date(2026, 1, 2)
            }
        )
        for sql, _ in self.engine.connection.executed:
            self.assertNotIn("password_hash", sql.lower())
            self.assertNotIn("jwt_secret", sql.lower())

    def test_security_monitor_reuses_audit_activity_and_notifications(self):
        result = audit_logs.get_global_security_alerts(
            user_id=7,
            action=None,
            start_date=None,
            end_date=None,
            limit=50,
            offset=0,
            current_user={"id": 1, "role": "admin"}
        )

        self.assertEqual(result["alerts"][0]["action"], "SUSPICIOUS_FILE_SHARING")
        self.assertEqual(result["events"][0]["status"], "failed")
        self.assertEqual(result["notifications"][0]["status"], "unread")
        self.assertEqual(len(self.engine.connection.executed), 3)

    def test_invalid_date_range_is_rejected(self):
        with self.assertRaises(HTTPException) as error:
            audit_logs.get_global_audit_logs(
                start_date=date(2026, 2, 1),
                end_date=date(2026, 1, 1),
                current_user={"id": 1, "role": "admin"}
            )

        self.assertEqual(error.exception.status_code, 400)
        self.assertEqual(self.engine.connection.executed, [])

    def test_non_admin_roles_fail_admin_guard(self):
        checker = auth.require_roles("admin")
        original_log = auth.log_auth_activity
        auth.log_auth_activity = lambda **event: None
        try:
            for role in ("individual", "team", "guest"):
                with self.subTest(role=role):
                    with self.assertRaises(HTTPException) as error:
                        checker(user={"id": 2, "role": role})
                    self.assertEqual(error.exception.status_code, 403)
        finally:
            auth.log_auth_activity = original_log


if __name__ == "__main__":
    unittest.main()
