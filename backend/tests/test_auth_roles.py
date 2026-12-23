import os
import unittest
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone

os.environ["PYTHON_DOTENV_DISABLED"] = "1"
os.environ["DATABASE_URL"] = "sqlite://"
os.environ["JWT_SECRET_KEY"] = "unit-test-only"

import jwt
from pydantic import ValidationError

import auth


class Result:
    def __init__(self, row):
        self.row = row

    def mappings(self):
        return self

    def first(self):
        return self.row


class Connection:
    def __init__(self, user):
        self.user = user

    def execute(self, statement, params=None):
        query = " ".join(str(statement).split()).lower()
        if "from users" not in query or "where email = :email" not in query:
            raise AssertionError(f"Unexpected auth query: {query}")
        if params["email"] != self.user["email"]:
            return Result(None)
        return Result(dict(self.user))


class Engine:
    def __init__(self, user):
        self.connection = Connection(user)

    @contextmanager
    def connect(self):
        yield self.connection


class AuthRoleTests(unittest.TestCase):
    def setUp(self):
        self.previous_engine = auth.engine
        self.previous_log_auth_activity = auth.log_auth_activity
        self.previous_secret_key = auth.SECRET_KEY
        auth.SECRET_KEY = "role-test-signing-key-with-at-least-32-bytes"
        auth.log_auth_activity = lambda **event: None

    def tearDown(self):
        auth.engine = self.previous_engine
        auth.log_auth_activity = self.previous_log_auth_activity
        auth.SECRET_KEY = self.previous_secret_key

    def make_token(self, email, role_claim):
        return jwt.encode(
            {
                "sub": email,
                "role": role_claim,
                "exp": datetime.now(timezone.utc) + timedelta(minutes=5)
            },
            auth.SECRET_KEY,
            algorithm="HS256"
        )

    def test_database_role_overrides_token_role_for_all_supported_roles(self):
        roles = ("individual", "team", "guest", "admin")

        for index, stored_role in enumerate(roles, start=1):
            with self.subTest(stored_role=stored_role):
                user = {
                    "id": index,
                    "name": "Test User",
                    "email": f"{stored_role}@example.com",
                    "role": stored_role
                }
                auth.engine = Engine(user)
                token = self.make_token(user["email"], "admin")

                authenticated_user = auth.get_current_user(token=token)

                self.assertEqual(authenticated_user["role"], stored_role)

    def test_legacy_user_role_is_canonicalized_to_individual(self):
        user = {
            "id": 1,
            "name": "Legacy User",
            "email": "legacy@example.com",
            "role": "user"
        }
        auth.engine = Engine(user)
        token = self.make_token(user["email"], "user")

        authenticated_user = auth.get_current_user(token=token)

        self.assertEqual(authenticated_user["role"], "individual")

    def test_public_registration_rejects_admin_but_accepts_permitted_roles(self):
        for role in ("individual", "team", "guest"):
            with self.subTest(role=role):
                request = auth.RegisterRequest(
                    name="Test User",
                    email="person@example.com",
                    password="password123",
                    role=role
                )
                self.assertEqual(request.role, role)

        with self.assertRaises(ValidationError):
            auth.RegisterRequest(
                name="Admin",
                email="admin@example.com",
                password="password123",
                role="admin"
            )

    def test_only_admin_can_use_admin_role_guard(self):
        checker = auth.require_roles("admin")

        for role in ("individual", "team", "guest"):
            with self.subTest(role=role):
                with self.assertRaises(auth.HTTPException) as error:
                    checker(user={"id": 1, "role": role})
                self.assertEqual(error.exception.status_code, 403)

        admin = {"id": 2, "role": "admin"}
        self.assertIs(checker(user=admin), admin)


if __name__ == "__main__":
    unittest.main()
