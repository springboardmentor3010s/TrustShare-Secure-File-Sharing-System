import ast
import os
import unittest
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace

from fastapi import HTTPException
from sqlalchemy.engine import make_url
from sqlalchemy.exc import OperationalError

os.environ["PYTHON_DOTENV_DISABLED"] = "1"
os.environ["DATABASE_URL"] = "sqlite://"
os.environ["JWT_SECRET_KEY"] = "unit-test-only"

import auth


BACKEND_DIR = Path(__file__).resolve().parents[1]
DDL_PREFIXES = ("CREATE ", "ALTER ", "DROP ")


def module_level_calls(tree):
    for statement in tree.body:
        if isinstance(
            statement,
            (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
        ):
            continue
        yield from ast.walk(statement)


def sql_argument(call):
    for argument in call.args:
        if isinstance(argument, ast.Call):
            function = argument.func
            if isinstance(function, ast.Name) and function.id == "text":
                argument = argument.args[0] if argument.args else argument
        if isinstance(argument, ast.Constant) and isinstance(argument.value, str):
            return argument.value.strip().upper()
    return ""


class FakeResult:
    def __init__(self, row=None):
        self.row = row

    def mappings(self):
        return self

    def first(self):
        return self.row


class FakeConnection:
    def __init__(self, row=None):
        self.row = row
        self.statements = []

    def execute(self, statement, params=None):
        sql = " ".join(str(statement).split())
        self.statements.append(sql)
        return FakeResult(self.row)


class FakeEngine:
    def __init__(self, row=None):
        self.connection = FakeConnection(row)

    @contextmanager
    def connect(self):
        yield self.connection

    @contextmanager
    def begin(self):
        yield self.connection


class FailingEngine:
    url = make_url(
        "postgresql://diagnostic-user:diagnostic-secret@db.example.test/trustshare"
    )

    def connect(self):
        raise OperationalError(
            "SELECT 1",
            {},
            Exception("password authentication failed")
        )


class DiagnosticEngine:
    url = FailingEngine.url

    @contextmanager
    def connect(self):
        yield FakeConnection()


class UndefinedTableError(Exception):
    pass


class MissingLoginSchemaConnection(FakeConnection):
    def execute(self, statement, params=None):
        if "FROM users" in str(statement):
            raise OperationalError(
                str(statement),
                params,
                UndefinedTableError("relation users does not exist")
            )
        return super().execute(statement, params)


class MissingLoginSchemaEngine:
    url = FailingEngine.url

    @contextmanager
    def connect(self):
        yield MissingLoginSchemaConnection()


class StartupSafetyTests(unittest.TestCase):
    def test_database_ddl_is_not_executed_at_module_import(self):
        module_names = (
            "auth.py",
            "file_upload.py",
            "sharing.py",
            "notifications.py",
            "teams.py",
        )
        for module_name in module_names:
            with self.subTest(module=module_name):
                source = (BACKEND_DIR / module_name).read_text(encoding="utf-8")
                tree = ast.parse(source)
                ddl_calls = []
                for node in module_level_calls(tree):
                    if not isinstance(node, ast.Call):
                        continue
                    function = node.func
                    if not (
                        isinstance(function, ast.Attribute)
                        and function.attr in ("execute", "exec_driver_sql")
                    ):
                        continue
                    sql = sql_argument(node)
                    if sql.startswith(DDL_PREFIXES):
                        ddl_calls.append(sql.splitlines()[0])

                self.assertEqual(ddl_calls, [])

    def setUp(self):
        self.previous_engine = auth.engine
        self.previous_password_hash = auth.password_hash
        self.previous_log_auth_activity = auth.log_auth_activity
        self.previous_detect_suspicious_login = auth.detect_suspicious_login
        self.previous_secret_key = auth.SECRET_KEY
        auth.SECRET_KEY = "unit-test-secret-key-for-offline-auth-tests"

    def tearDown(self):
        auth.engine = self.previous_engine
        auth.password_hash = self.previous_password_hash
        auth.log_auth_activity = self.previous_log_auth_activity
        auth.detect_suspicious_login = self.previous_detect_suspicious_login
        auth.SECRET_KEY = self.previous_secret_key

    def test_registration_does_not_create_schema_or_migrate_roles(self):
        engine = FakeEngine()
        auth.engine = engine
        auth.password_hash = SimpleNamespace(hash=lambda password: "hashed")

        auth.register(auth.RegisterRequest(
            name="New User",
            email="new@example.com",
            password="long-enough-password"
        ))

        self.assertEqual(len(engine.connection.statements), 1)
        self.assertTrue(engine.connection.statements[0].startswith("INSERT INTO users"))
        self.assertFalse(any(
            statement.upper().startswith(("CREATE ", "ALTER ", "UPDATE USERS"))
            for statement in engine.connection.statements
        ))

    def test_login_keeps_legacy_role_compatible_without_database_update(self):
        row = {
            "id": 7,
            "email": "legacy@example.com",
            "password_hash": "hashed",
            "role": "user"
        }
        engine = FakeEngine(row)
        auth.engine = engine
        auth.password_hash = SimpleNamespace(
            verify=lambda password, hashed: True
        )
        auth.log_auth_activity = lambda **event: None
        auth.detect_suspicious_login = lambda user_id: None

        result = auth.login(SimpleNamespace(
            username="legacy@example.com",
            password="valid-password"
        ))

        payload = auth.jwt.decode(
            result["access_token"],
            auth.SECRET_KEY,
            algorithms=["HS256"]
        )
        self.assertEqual(payload["role"], "individual")
        self.assertEqual(len(engine.connection.statements), 1)
        self.assertTrue(engine.connection.statements[0].startswith("SELECT "))

    def test_login_returns_safe_service_error_when_database_is_unavailable(self):
        auth.engine = FailingEngine()

        with self.assertLogs("auth", level="ERROR") as captured:
            with self.assertRaises(HTTPException) as raised:
                auth.login(SimpleNamespace(
                    username="user@example.com",
                    password="password"
                ))

        self.assertEqual(raised.exception.status_code, 503)
        self.assertNotIn("password authentication failed", raised.exception.detail)
        output = "\n".join(captured.output)
        self.assertIn("host=db.example.test", output)
        self.assertIn("database=trustshare", output)
        self.assertNotIn("diagnostic-secret", output)
        self.assertNotIn("password authentication failed", output)

    def test_database_connection_diagnostic_logs_target_on_success(self):
        auth.engine = DiagnosticEngine()

        with self.assertLogs("auth", level="INFO") as captured:
            auth.log_database_connection_status()

        output = "\n".join(captured.output)
        self.assertIn("host=db.example.test", output)
        self.assertIn("database=trustshare", output)
        self.assertIn("connection established", output)
        self.assertNotIn("diagnostic-secret", output)

    def test_database_connection_diagnostic_reports_missing_login_schema(self):
        auth.engine = MissingLoginSchemaEngine()

        with self.assertLogs("auth", level="INFO") as captured:
            auth.log_database_connection_status()

        output = "\n".join(captured.output)
        self.assertIn("connection established", output)
        self.assertIn("host=db.example.test", output)
        self.assertIn("database=trustshare", output)
        self.assertIn("login schema check failed", output)
        self.assertIn("UndefinedTableError", output)
        self.assertNotIn("diagnostic-secret", output)
        self.assertNotIn("relation users does not exist", output)

    def test_database_connection_diagnostic_redacts_failure_details(self):
        auth.engine = FailingEngine()

        with self.assertLogs("auth", level="ERROR") as captured:
            auth.log_database_connection_status()

        output = "\n".join(captured.output)
        self.assertIn("host=db.example.test", output)
        self.assertIn("database=trustshare", output)
        self.assertIn("connection failed", output)
        self.assertNotIn("diagnostic-secret", output)
        self.assertNotIn("password authentication failed", output)

    def test_current_user_canonicalizes_legacy_role_without_database_update(self):
        row = {
            "id": 7,
            "name": "Legacy User",
            "email": "legacy@example.com",
            "role": "user"
        }
        engine = FakeEngine(row)
        auth.engine = engine
        token = auth.create_token("legacy@example.com", "individual")

        user = auth.get_current_user(token=token)

        self.assertEqual(user["role"], "individual")
        self.assertEqual(len(engine.connection.statements), 1)
        self.assertTrue(engine.connection.statements[0].startswith("SELECT "))


if __name__ == "__main__":
    unittest.main()
