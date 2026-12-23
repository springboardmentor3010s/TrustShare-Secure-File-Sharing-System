import os
import unittest
from contextlib import contextmanager
from types import SimpleNamespace

os.environ["PYTHON_DOTENV_DISABLED"] = "1"
os.environ["DATABASE_URL"] = "sqlite://"
os.environ["JWT_SECRET_KEY"] = "unit-test-only"

import auth
import create_admin


class Result:
    def __init__(self, scalar=None, row=None):
        self.scalar = scalar
        self.row = row

    def scalar_one(self):
        return self.scalar

    def first(self):
        return self.row


class MemoryConnection:
    def __init__(self, users):
        self.users = users
        self.statements = []

    def execute(self, statement, params=None):
        query = " ".join(str(statement).split())
        params = params or {}
        self.statements.append((query, params))
        normalized_query = query.lower()

        if normalized_query.startswith("lock table users"):
            return Result()

        if normalized_query == "select count(*) from users where role = 'admin'":
            return Result(scalar=sum(
                user["role"] == "admin" for user in self.users
            ))

        if "where lower(email) = lower(:email)" in normalized_query:
            email = params["email"].casefold()
            row = next(
                (
                    {"id": user["id"]}
                    for user in self.users
                    if user["email"].casefold() == email
                ),
                None
            )
            return Result(row=row)

        if normalized_query.startswith(
            "insert into users (name, email, password_hash, role)"
        ):
            self.users.append({
                "id": len(self.users) + 1,
                "name": params["name"],
                "email": params["email"],
                "password_hash": params["password_hash"],
                "role": "admin"
            })
            return Result()

        raise AssertionError(f"Unexpected setup query: {query}")


class MemoryEngine:
    def __init__(self, users=None):
        self.connection = MemoryConnection(users if users is not None else [])

    @contextmanager
    def begin(self):
        yield self.connection


class CreateAdminTests(unittest.TestCase):
    def setUp(self):
        self.previous_engine = auth.engine
        self.previous_password_hash = auth.password_hash
        self.engine = MemoryEngine()
        auth.engine = self.engine
        self.hashed_passwords = []
        auth.password_hash = SimpleNamespace(
            hash=lambda password: self.hashed_passwords.append(password) or "test-digest"
        )

    def tearDown(self):
        auth.engine = self.previous_engine
        auth.password_hash = self.previous_password_hash

    def test_creates_admin_with_existing_columns_and_password_hash(self):
        create_admin.create_first_admin(
            "Initial Admin",
            "owner@example.com",
            "a-secure-password"
        )

        self.assertEqual(self.hashed_passwords, ["a-secure-password"])
        self.assertEqual(
            self.engine.connection.users,
            [{
                "id": 1,
                "name": "Initial Admin",
                "email": "owner@example.com",
                "password_hash": "test-digest",
                "role": "admin"
            }]
        )
        insert_query, insert_params = self.engine.connection.statements[-1]
        self.assertIn(
            "INSERT INTO users (name, email, password_hash, role)",
            insert_query
        )
        self.assertNotIn("a-secure-password", str(insert_params))

    def test_refuses_to_create_a_second_admin(self):
        self.engine.connection.users.append({
            "id": 1,
            "email": "existing-admin@example.com",
            "role": "admin"
        })

        with self.assertRaisesRegex(
            create_admin.AdminSetupError,
            "An Admin already exists"
        ):
            create_admin.create_first_admin(
                "Another Admin",
                "new-admin@example.com",
                "a-secure-password"
            )

        self.assertFalse(any(
            query.lower().startswith("insert into users")
            for query, _ in self.engine.connection.statements
        ))

    def test_refuses_case_insensitive_duplicate_email(self):
        self.engine.connection.users.append({
            "id": 1,
            "email": "owner@example.com",
            "role": "individual"
        })

        with self.assertRaisesRegex(
            create_admin.AdminSetupError,
            "already registered"
        ):
            create_admin.create_first_admin(
                "Initial Admin",
                "OWNER@example.com",
                "a-secure-password"
            )

        self.assertFalse(any(
            query.lower().startswith("insert into users")
            for query, _ in self.engine.connection.statements
        ))

    def test_rejects_short_password_before_database_access(self):
        with self.assertRaisesRegex(
            create_admin.AdminSetupError,
            "at least 12 characters"
        ):
            create_admin.create_first_admin(
                "Initial Admin",
                "owner@example.com",
                "too-short"
            )

        self.assertEqual(self.engine.connection.statements, [])
        self.assertEqual(self.hashed_passwords, [])

    def test_rejects_invalid_email_before_database_access(self):
        with self.assertRaisesRegex(
            create_admin.AdminSetupError,
            "valid email"
        ):
            create_admin.create_first_admin(
                "Initial Admin",
                "not-an-email",
                "a-secure-password"
            )

        self.assertEqual(self.engine.connection.statements, [])


if __name__ == "__main__":
    unittest.main()
