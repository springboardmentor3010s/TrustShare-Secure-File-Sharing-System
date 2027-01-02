import unittest
from types import SimpleNamespace
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

import routers.auth as auth_routes
import security as security_module
from database import Base
from models import AuthSession, User, UserMFAConfig
from schemas import MFACode, PasswordResetCompletion, PasswordResetRequest
from security import (
    decrypt_mfa_secret,
    encrypt_mfa_secret,
    generate_totp_secret,
    totp_code,
    verify_totp,
)
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from fastapi import BackgroundTasks, HTTPException


class AuthenticationModuleTests(unittest.TestCase):
    def setUp(self):
        self.audit_patcher = patch.object(auth_routes, "record_audit_event")
        self.audit_patcher.start()
        self.hash_patcher = patch.object(
            auth_routes,
            "hash_password",
            return_value="reset-hash",
        )
        self.hash_patcher.start()
        self.mfa_key_patcher = patch.object(
            security_module,
            "MFA_ENCRYPTION_KEY",
            "test-only-mfa-encryption-key-material",
        )
        self.mfa_key_patcher.start()
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.db = sessionmaker(bind=self.engine)()
        self.user = User(
            id=700,
            email="member@example.com",
            hashed_password="initial-hash",
            role="user",
            is_active=True,
        )
        self.db.add(self.user)
        self.db.commit()
        self.request = SimpleNamespace(
            method="POST",
            url=SimpleNamespace(path="/auth/login"),
            client=SimpleNamespace(host="192.0.2.20"),
            headers={"user-agent": "test-client"},
            state=SimpleNamespace(),
        )

    def tearDown(self):
        self.db.close()
        Base.metadata.drop_all(self.engine)
        self.engine.dispose()
        self.audit_patcher.stop()
        self.hash_patcher.stop()
        self.mfa_key_patcher.stop()

    def test_totp_codes_and_encrypted_mfa_secret(self):
        secret = generate_totp_secret()
        code = totp_code(secret, 1_700_000_000)

        self.assertTrue(verify_totp(secret, code, 1_700_000_000))
        self.assertTrue(verify_totp(secret, code, 1_700_000_015))
        self.assertFalse(verify_totp(secret, "000000", 1_700_000_000))
        self.assertEqual(decrypt_mfa_secret(encrypt_mfa_secret(secret)), secret)

    def test_mfa_secret_encrypted_with_an_old_key_fails_explicitly(self):
        self.db.add(UserMFAConfig(
            user_id=self.user.id,
            encrypted_secret=encrypt_mfa_secret(generate_totp_secret()),
            enabled=False,
        ))
        self.db.commit()
        config = self.db.query(UserMFAConfig).filter_by(
            user_id=self.user.id,
        ).one()

        with patch.object(
            security_module,
            "MFA_ENCRYPTION_KEY",
            "a-different-valid-mfa-encryption-key",
        ):
            with self.assertRaises(HTTPException) as error:
                auth_routes._read_mfa_secret(config)

        self.assertEqual(error.exception.status_code, 503)
        self.assertIn("MFA_ENCRYPTION_KEY", error.exception.detail)

    def test_enabled_mfa_changes_password_login_to_a_challenge(self):
        secret = generate_totp_secret()
        self.db.add(UserMFAConfig(
            user_id=self.user.id,
            encrypted_secret=encrypt_mfa_secret(secret),
            enabled=True,
        ))
        self.db.commit()
        form = SimpleNamespace(
            username=self.user.email,
            password="test-password",
        )

        with patch.object(auth_routes, "verify_password", return_value=True):
            response = auth_routes._login(form, self.db, "user", self.request)

        self.assertTrue(response["mfa_required"])
        self.assertNotIn("access_token", response)

    def test_access_sessions_are_revocable(self):
        token = auth_routes._issue_access_session(
            self.user,
            self.db,
            self.request,
        )
        self.assertIs(
            auth_routes.get_current_user(self.request, token, self.db),
            self.user,
        )
        session = self.db.query(AuthSession).one()
        auth_routes.revoke_session(
            session.session_id,
            self.request,
            self.user,
            self.db,
        )

        with self.assertRaises(HTTPException) as revoked:
            auth_routes.get_current_user(self.request, token, self.db)
        self.assertEqual(revoked.exception.status_code, 401)

    def test_password_reset_tokens_are_one_time_and_revoke_sessions(self):
        token = auth_routes._issue_access_session(
            self.user,
            self.db,
            self.request,
        )
        self.assertTrue(token)
        background_tasks = BackgroundTasks()
        with patch.object(auth_routes, "email_delivery_configured", return_value=True):
            auth_routes.request_password_reset(
                PasswordResetRequest(email=self.user.email),
                background_tasks,
                self.db,
            )

        reset_url = background_tasks.tasks[0].args[1]
        raw_token = parse_qs(urlparse(reset_url).query)["reset_token"][0]
        result = auth_routes.complete_password_reset(
            PasswordResetCompletion(
                token=raw_token,
                password="a-new-password",
            ),
            self.request,
            self.db,
        )
        self.assertEqual(result["message"], "Password reset successfully")
        self.assertEqual(
            self.db.query(User).filter_by(id=self.user.id).one().hashed_password,
            "reset-hash",
        )
        self.assertIsNotNone(self.db.query(AuthSession).one().revoked_at)
        with self.assertRaises(HTTPException):
            auth_routes.complete_password_reset(
                PasswordResetCompletion(
                    token=raw_token,
                    password="another-password",
                ),
                self.request,
                self.db,
            )


if __name__ == "__main__":
    unittest.main()
