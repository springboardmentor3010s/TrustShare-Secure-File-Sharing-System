import os
import unittest
from contextlib import contextmanager

os.environ["PYTHON_DOTENV_DISABLED"] = "1"
os.environ["DATABASE_URL"] = "sqlite://"
os.environ["JWT_SECRET_KEY"] = "unit-test-only"

from fastapi import HTTPException
from pydantic import ValidationError

import auth


class MemoryResult:
    def __init__(self, rows=None, scalar=None):
        self.rows = rows or []
        self.scalar = scalar

    def mappings(self):
        return self

    def all(self):
        return self.rows

    def first(self):
        return self.rows[0] if self.rows else None

    def one(self):
        if len(self.rows) != 1:
            raise AssertionError("Expected exactly one result")
        return self.rows[0]

    def scalar_one(self):
        return self.scalar


class MemoryConnection:
    def __init__(self, users):
        self.users = users

    def execute(self, statement, params=None):
        query = " ".join(str(statement).split()).lower()
        params = params or {}

        if query.startswith("lock table users"):
            return MemoryResult()

        if query == "select count(*) from users":
            return MemoryResult(scalar=len(self.users))

        if query == "select count(*) from users where role = 'admin'":
            count = sum(user["role"] == "admin" for user in self.users.values())
            return MemoryResult(scalar=count)

        if "from users where id = :user_id" in query:
            user = self.users.get(params["user_id"])
            return MemoryResult(rows=[dict(user)] if user else [])

        if query.startswith("select id, name, email, role from users"):
            users = [
                dict(self.users[user_id])
                for user_id in sorted(self.users)
            ]
            offset = params.get("offset", 0)
            limit = params.get("limit", len(users))
            return MemoryResult(rows=users[offset:offset + limit])

        if query.startswith("update users set role = :role"):
            user = self.users[params["user_id"]]
            user["role"] = params["role"]
            return MemoryResult(rows=[dict(user)])

        raise AssertionError(f"Unexpected test query: {query}")


class MemoryEngine:
    def __init__(self, users):
        self.connection = MemoryConnection(users)

    @contextmanager
    def connect(self):
        yield self.connection

    @contextmanager
    def begin(self):
        yield self.connection


class AdminUserApiTests(unittest.TestCase):
    def setUp(self):
        self.users = {
            1: {"id": 1, "name": "Admin", "email": "admin@test.invalid", "role": "admin"},
            2: {"id": 2, "name": "Individual", "email": "user@test.invalid", "role": "individual"},
            3: {"id": 3, "name": "Team", "email": "team@test.invalid", "role": "team"},
            4: {"id": 4, "name": "Guest", "email": "guest@test.invalid", "role": "guest"},
        }
        self.previous_engine = auth.engine
        self.previous_log_auth_activity = auth.log_auth_activity
        self.logged_events = []
        auth.engine = MemoryEngine(self.users)
        auth.log_auth_activity = lambda **event: self.logged_events.append(event)

    def tearDown(self):
        auth.engine = self.previous_engine
        auth.log_auth_activity = self.previous_log_auth_activity

    def test_admin_can_list_users_without_password_hashes(self):
        result = auth.admin_list_users(limit=50, offset=0, user=self.users[1])

        self.assertEqual(result["total_users"], 4)
        self.assertEqual(
            set(result["users"][0]),
            {"id", "name", "email", "role"}
        )
        self.assertNotIn("password_hash", result["users"][0])

    def test_admin_user_list_canonicalizes_legacy_role_without_mutating_it(self):
        self.users[5] = {
            "id": 5,
            "name": "Legacy User",
            "email": "legacy@test.invalid",
            "role": "user"
        }

        result = auth.admin_list_users(limit=50, offset=0, user=self.users[1])

        legacy_user = next(
            account for account in result["users"] if account["id"] == 5
        )
        self.assertEqual(legacy_user["role"], "individual")
        self.assertEqual(self.users[5]["role"], "user")

    def test_regular_and_team_roles_are_denied_by_admin_guard(self):
        checker = auth.require_roles("admin")

        for role in ("individual", "team", "guest"):
            with self.subTest(role=role):
                with self.assertRaises(HTTPException) as error:
                    checker(user={"id": 2, "role": role})
                self.assertEqual(error.exception.status_code, 403)

        admin = {"id": 1, "role": "admin"}
        self.assertIs(checker(user=admin), admin)

    def test_admin_can_change_role_and_change_is_audited(self):
        result = auth.admin_update_user_role(
            user_id=2,
            data=auth.RoleUpdateRequest(role="team"),
            user=self.users[1]
        )

        self.assertEqual(result["user"]["role"], "team")
        self.assertEqual(self.logged_events[0]["action"], "USER_ROLE_CHANGE")

    def test_invalid_role_is_rejected(self):
        with self.assertRaises(ValidationError):
            auth.RoleUpdateRequest(role="superadmin")

    def test_last_admin_cannot_be_demoted(self):
        self.users = {
            1: {"id": 1, "name": "Admin", "email": "admin@test.invalid", "role": "admin"}
        }
        auth.engine = MemoryEngine(self.users)

        with self.assertRaises(HTTPException) as error:
            auth.admin_update_user_role(
                user_id=1,
                data=auth.RoleUpdateRequest(role="individual"),
                user=self.users[1]
            )

        self.assertEqual(error.exception.status_code, 409)
        self.assertEqual(self.users[1]["role"], "admin")

    def test_admin_can_be_demoted_when_another_admin_remains(self):
        self.users[5] = {
            "id": 5,
            "name": "Second Admin",
            "email": "admin2@test.invalid",
            "role": "admin"
        }
        auth.engine = MemoryEngine(self.users)

        result = auth.admin_update_user_role(
            user_id=1,
            data=auth.RoleUpdateRequest(role="individual"),
            user=self.users[5]
        )

        self.assertEqual(result["user"]["role"], "individual")
        self.assertEqual(
            sum(user["role"] == "admin" for user in self.users.values()),
            1
        )


if __name__ == "__main__":
    unittest.main()
