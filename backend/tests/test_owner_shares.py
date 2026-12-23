import os
import unittest
from contextlib import contextmanager

os.environ["PYTHON_DOTENV_DISABLED"] = "1"
os.environ["DATABASE_URL"] = "sqlite://"
os.environ["JWT_SECRET_KEY"] = "unit-test-only"
os.environ["AES_SECRET_KEY"] = "00" * 32
os.environ["AWS_ACCESS_KEY_ID"] = "unit-test-access-key"
os.environ["AWS_SECRET_ACCESS_KEY"] = "unit-test-secret-key"
os.environ["AWS_DEFAULT_REGION"] = "us-east-1"
os.environ["AWS_STORAGE_BUCKET_NAME"] = "unit-test-bucket"

from fastapi import HTTPException

import sharing


class Result:
    def __init__(self, rows=None):
        self.rows = rows or []

    def mappings(self):
        return self

    def all(self):
        return self.rows


class Connection:
    def __init__(self, rows):
        self.rows = rows
        self.executed = []

    def execute(self, statement, params=None):
        self.executed.append((" ".join(str(statement).split()), params or {}))
        return Result(self.rows)


class Engine:
    def __init__(self, rows):
        self.connection = Connection(rows)

    @contextmanager
    def connect(self):
        yield self.connection

    @contextmanager
    def begin(self):
        yield self.connection


class OwnerSharesTests(unittest.TestCase):
    def setUp(self):
        self.previous_engine = sharing.engine
        self.previous_record_activity = sharing.record_activity
        self.engine = Engine([{
            "share_id": 17,
            "file_id": 9,
            "original_filename": "report.pdf",
            "recipient_name": "Recipient",
            "recipient_email": "recipient@example.test",
            "permission": "view",
            "created_at": "2026-01-01T00:00:00+00:00",
            "expires_at": None,
            "revoked_at": None,
            "status": "active"
        }])
        sharing.engine = self.engine
        sharing.record_activity = lambda **event: None

    def tearDown(self):
        sharing.engine = self.previous_engine
        sharing.record_activity = self.previous_record_activity

    def test_owner_lists_only_their_shares_with_status_and_recipient(self):
        shares = sharing.get_my_shares(
            user={"id": 4, "role": "individual"}
        )

        self.assertEqual(shares[0]["share_id"], 17)
        self.assertEqual(shares[0]["recipient_email"], "recipient@example.test")
        self.assertEqual(shares[0]["status"], "active")
        sql, params = self.engine.connection.executed[0]
        self.assertIn("WHERE fs.owner_id = :user_id", sql)
        self.assertIn("CASE", sql)
        self.assertEqual(params, {"user_id": 4})

    def test_admin_cannot_use_owner_share_listing(self):
        with self.assertRaises(HTTPException) as raised:
            sharing.get_my_shares(user={"id": 1, "role": "admin"})

        self.assertEqual(raised.exception.status_code, 403)
        self.assertFalse(any(
            "FROM file_shares fs" in sql
            for sql, _ in self.engine.connection.executed
        ))

    def test_only_individual_and_team_can_create_shares(self):
        for role in ("individual", "team"):
            with self.subTest(role=role):
                self.assertIsNone(
                    sharing.check_sharing_permission(
                        user={"id": 2, "role": role},
                        allowed_roles=sharing.SHARING_ROLES
                    )
                )

        for role in ("guest", "admin"):
            with self.subTest(role=role):
                with self.assertRaises(HTTPException) as raised:
                    sharing.check_sharing_permission(
                        user={"id": 2, "role": role},
                        allowed_roles=sharing.SHARING_ROLES
                    )
                self.assertEqual(raised.exception.status_code, 403)

    def test_guest_can_access_received_shares_but_admin_cannot(self):
        for role in ("individual", "team", "guest"):
            with self.subTest(role=role):
                self.assertIsNone(
                    sharing.check_sharing_permission(
                        user={"id": 2, "role": role},
                        allowed_roles=sharing.ACCESS_ROLES
                    )
                )

        with self.assertRaises(HTTPException) as raised:
            sharing.check_sharing_permission(
                user={"id": 1, "role": "admin"},
                allowed_roles=sharing.ACCESS_ROLES
            )
        self.assertEqual(raised.exception.status_code, 403)


if __name__ == "__main__":
    unittest.main()
