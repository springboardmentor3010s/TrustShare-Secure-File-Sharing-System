import os
import unittest
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone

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
    def __init__(self, rows=None, scalar=None):
        self.rows = rows or []
        self.scalar = scalar

    def mappings(self):
        return self

    def all(self):
        return self.rows

    def first(self):
        return self.rows[0] if self.rows else None

    def scalar_one(self):
        return self.scalar


class Connection:
    def __init__(self, database):
        self.database = database
        self.executed = []

    def execute(self, statement, params=None):
        query = " ".join(str(statement).split()).lower()
        params = params or {}
        self.executed.append((query, params))
        database = self.database

        if query.startswith("select id from file_records"):
            if (
                params["file_id"] == database["file"]["id"]
                and params["owner_id"] == database["file"]["owner_id"]
            ):
                return Result([{"id": database["file"]["id"]}])
            return Result()

        if query.startswith("select id, name from teams"):
            team = database["teams"].get(params["owner_id"])
            return Result([dict(team)] if team else [])

        if query.startswith("select distinct tm.user_id, u.role"):
            return Result([
                dict(member)
                for member in database["members"]
                if member["team_id"] == params["team_id"]
            ])

        if query.startswith(
            "select recipient_id, permission, expires_at from file_shares"
        ):
            now = datetime.now(timezone.utc)
            rows = [
                {
                    "recipient_id": share["recipient_id"],
                    "permission": share["permission"],
                    "expires_at": share["expires_at"]
                }
                for share in database["shares"]
                if share["file_id"] == params["file_id"]
                and share["owner_id"] == params["owner_id"]
                and share["revoked_at"] is None
                and (
                    share["expires_at"] is None
                    or share["expires_at"] > now
                )
            ]
            return Result(rows)

        if query.startswith("update file_shares"):
            for share in database["shares"]:
                if (
                    share["file_id"] == params["file_id"]
                    and share["owner_id"] == params["owner_id"]
                    and share["recipient_id"] == params["recipient_id"]
                    and share["revoked_at"] is None
                ):
                    share["permission"] = params["permission"]
                    share["expires_at"] = params["expires_at"]
            return Result()

        if query.startswith("select id, name, role from users"):
            recipient = next(
                (
                    user for user in database["users"]
                    if user["email"] == params["email"]
                ),
                None
            )
            return Result([dict(recipient)] if recipient else [])

        if query.startswith("select id from file_shares"):
            duplicate = next(
                (
                    share for share in database["shares"]
                    if share["file_id"] == params["file_id"]
                    and share["recipient_id"] == params["recipient_id"]
                    and share["revoked_at"] is None
                    and (
                        share["expires_at"] is None
                        or share["expires_at"] > datetime.now(timezone.utc)
                    )
                ),
                None
            )
            return Result([{"id": duplicate["id"]}] if duplicate else [])

        if query.startswith("insert into file_shares"):
            share = {
                "id": database["next_share_id"],
                **params,
                "revoked_at": None
            }
            database["next_share_id"] += 1
            database["shares"].append(share)
            return Result(scalar=share["id"])

        raise AssertionError(f"Unexpected test query: {query}")


class Engine:
    def __init__(self, database):
        self.connection = Connection(database)

    @contextmanager
    def connect(self):
        yield self.connection

    @contextmanager
    def begin(self):
        yield self.connection


class TeamShareTests(unittest.TestCase):
    def setUp(self):
        self.owner = {"id": 1, "name": "Team Owner", "role": "team"}
        self.recipient = {
            "id": 2,
            "name": "Existing Member",
            "email": "member@example.com",
            "role": "individual"
        }
        self.database = {
            "file": {"id": 50, "owner_id": self.owner["id"]},
            "teams": {
                self.owner["id"]: {
                    "id": 8,
                    "name": "Example Organization"
                }
            },
            "members": [
                {"team_id": 8, "user_id": 1, "role": "team"},
                {"team_id": 8, "user_id": 2, "role": "individual"},
                {"team_id": 8, "user_id": 3, "role": "team"},
                {"team_id": 8, "user_id": 4, "role": "admin"}
            ],
            "users": [
                self.recipient,
                {
                    "id": 3,
                    "name": "Second Member",
                    "email": "second@example.com",
                    "role": "team"
                },
                {
                    "id": 5,
                    "name": "Outside User",
                    "email": "outside@example.com",
                    "role": "individual"
                }
            ],
            "shares": [{
                "id": 10,
                "file_id": 50,
                "owner_id": 1,
                "recipient_id": 2,
                "permission": "view",
                "expires_at": None,
                "revoked_at": None
            }],
            "next_share_id": 11
        }
        self.previous_engine = sharing.engine
        self.previous_record_activity = sharing.record_activity
        self.previous_detect_suspicious = sharing.detect_suspicious_sharing
        self.previous_create_notification = sharing.create_notification
        self.engine = Engine(self.database)
        self.activity_events = []
        self.notifications = []
        self.suspicious_checks = []
        sharing.engine = self.engine
        sharing.record_activity = lambda **event: self.activity_events.append(event)
        sharing.detect_suspicious_sharing = (
            lambda user_id: self.suspicious_checks.append(user_id)
        )
        sharing.create_notification = (
            lambda **notification: self.notifications.append(notification)
        )

    def tearDown(self):
        sharing.engine = self.previous_engine
        sharing.record_activity = self.previous_record_activity
        sharing.detect_suspicious_sharing = self.previous_detect_suspicious
        sharing.create_notification = self.previous_create_notification

    def team_request(self, **overrides):
        request = {
            "file_id": 50,
            "permission": "download",
            "share_with_team": True,
            **overrides
        }
        return sharing.ShareRequest(**request)

    def test_team_owner_shares_only_with_other_members_and_skips_active_duplicates(self):
        expiry = datetime.now(timezone.utc) + timedelta(days=2)
        result = sharing.share_file(
            data=self.team_request(expires_at=expiry),
            user=self.owner
        )

        self.assertEqual(result["shared_count"], 1)
        self.assertEqual(result["already_shared_count"], 1)
        self.assertEqual(result["permission"], "download")
        self.assertEqual(result["expires_at"], expiry)
        self.assertEqual(
            [share["recipient_id"] for share in self.database["shares"]],
            [2, 3]
        )
        new_share = self.database["shares"][-1]
        self.assertEqual(new_share["permission"], "download")
        self.assertEqual(new_share["expires_at"], expiry)
        self.assertEqual(self.database["shares"][0]["permission"], "download")
        self.assertEqual(self.database["shares"][0]["expires_at"], expiry)
        self.assertEqual(
            [notification["user_id"] for notification in self.notifications],
            [3]
        )
        self.assertEqual(
            self.activity_events[0]["action"],
            "FILE_SHARE_WITH_TEAM"
        )
        self.assertIn("New recipients: 1", self.activity_events[0]["details"])
        self.assertEqual(self.suspicious_checks, [self.owner["id"]])

        member_query = next(
            query for query, _ in self.engine.connection.executed
            if query.startswith("select distinct tm.user_id")
        )
        self.assertIn("where tm.team_id = :team_id", member_query)
        file_lock_query = next(
            query for query, _ in self.engine.connection.executed
            if query.startswith("select id from file_records")
        )
        self.assertIn("for update", file_lock_query)
        self.assertNotIn(5, [share["recipient_id"] for share in self.database["shares"]])

    def test_repeating_team_share_reports_active_duplicates_without_duplicate_rows(self):
        self.database["shares"].extend([{
            "id": 11,
            "file_id": 50,
            "owner_id": 1,
            "recipient_id": 3,
            "permission": "download",
            "expires_at": None,
            "revoked_at": None
        }, {
            "id": 12,
            "file_id": 50,
            "owner_id": 1,
            "recipient_id": 3,
            "permission": "view",
            "expires_at": None,
            "revoked_at": None
        }])

        result = sharing.share_file(
            data=self.team_request(),
            user=self.owner
        )

        self.assertEqual(result["shared_count"], 0)
        self.assertEqual(result["already_shared_count"], 2)
        self.assertEqual(result["updated_count"], 2)
        self.assertEqual(len(self.database["shares"]), 3)
        self.assertTrue(all(
            share["permission"] == "download"
            for share in self.database["shares"]
        ))
        self.assertEqual(self.notifications, [])

    def test_team_share_is_rejected_for_non_team_and_non_owner_users(self):
        with self.assertRaises(HTTPException) as error:
            sharing.share_file(
                data=self.team_request(),
                user={"id": 20, "name": "Individual", "role": "individual"}
            )
        self.assertEqual(error.exception.status_code, 403)
        self.assertFalse(self.engine.connection.executed)

        self.database["file"]["owner_id"] = 3
        with self.assertRaises(HTTPException) as error:
            sharing.share_file(
                data=self.team_request(),
                user={"id": 3, "name": "Team Member", "role": "team"}
            )
        self.assertEqual(error.exception.status_code, 403)
        self.assertEqual(
            len(self.database["shares"]),
            1
        )

        for role in ("guest", "admin"):
            with self.subTest(role=role):
                with self.assertRaises(HTTPException) as error:
                    sharing.share_file(
                        data=self.team_request(),
                        user={"id": 20, "name": "Unauthorized", "role": role}
                    )
                self.assertEqual(error.exception.status_code, 403)

    def test_expired_team_share_is_rejected_before_database_access(self):
        with self.assertRaises(HTTPException) as error:
            sharing.share_file(
                data=self.team_request(
                    expires_at=datetime.now(timezone.utc) - timedelta(seconds=1)
                ),
                user=self.owner
            )

        self.assertEqual(error.exception.status_code, 400)
        self.assertFalse(self.engine.connection.executed)

    def test_existing_individual_share_request_still_works(self):
        request = sharing.ShareRequest(
            file_id=50,
            recipient_email=self.database["users"][1]["email"],
            permission="view"
        )
        result = sharing.share_file(
            data=request,
            user={"id": 1, "name": "Individual Owner", "role": "individual"}
        )

        self.assertEqual(result["recipient"], "second@example.com")
        self.assertEqual(len(self.database["shares"]), 2)
        self.assertEqual(self.database["shares"][-1]["recipient_id"], 3)


if __name__ == "__main__":
    unittest.main()
