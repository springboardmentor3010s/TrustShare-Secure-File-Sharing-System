from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.core.constants import RoleName
from app.core.exceptions import AuthenticationError, AuthorizationError, ConflictError
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    validate_password_strength,
    verify_password,
)
from app.database.redis import redis_store
from app.database.seed import seed_roles
from app.models.user import User
from app.repositories.user_repository import UserRepository
from app.schemas.auth import LoginRequest, RegisterRequest, TokenResponse
from app.schemas.user import RoleResponse, UserResponse
from app.services.audit_service import AuditService
from app.services.notification_service import NotificationService
from app.services.security_alert_service import SecurityAlertService


class AuthService:
    def __init__(self, db: Session, audit_service: AuditService | None = None) -> None:
        self.db = db
        self.user_repo = UserRepository(db)
        self.audit = audit_service or AuditService()
        self.security_alerts = SecurityAlertService(db, self.audit.activity)
        self.notifications = NotificationService(db)

    def build_user_response(self, user: User) -> UserResponse:
        used = self.user_repo.get_storage_used(user.id)
        return UserResponse(
            id=user.id,
            full_name=user.full_name,
            email=user.email,
            is_active=user.is_active,
            is_verified=user.is_verified,
            storage_quota_bytes=user.storage_quota_bytes,
            storage_used_bytes=used,
            role=RoleResponse(
                id=user.role.id,
                name=user.role.name,
                description=user.role.description,
            ),
            created_at=user.created_at,
            updated_at=user.updated_at,
        )

    def _issue_tokens_for_user(
        self,
        user: User,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> TokenResponse:
        access_token, _access_jti, expires_in = create_access_token(
            subject=user.id,
            role=user.role.name,
            email=user.email,
        )
        refresh_token, refresh_jti, refresh_ttl = create_refresh_token(subject=user.id)
        redis_store.store_refresh_jti(refresh_jti, user.id, refresh_ttl)

        self.audit.log_event(
            action="SESSION_CREATED",
            actor_id=user.id,
            actor_email=user.email,
            resource_type="session",
            resource_id=refresh_jti[:12],
            ip_address=ip_address,
            user_agent=user_agent,
            details={"expires_in_seconds": expires_in},
        )

        return TokenResponse(
            access_token=access_token,
            refresh_token=refresh_token,
            token_type="bearer",
            expires_in=expires_in,
            user=self.build_user_response(user),
        )

    def register(
        self,
        payload: RegisterRequest,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> TokenResponse:
        normalized_email = payload.email.strip().lower()
        existing = self.user_repo.get_by_email(normalized_email)
        if existing:
            raise ConflictError("An account with this email address already exists.")

        validate_password_strength(payload.password)
        roles = seed_roles(self.db)

        # First registered account bootstraps Super Admin; all subsequent users default to Employee.
        is_first_user = self.user_repo.count_users() == 0
        default_role_name = RoleName.SUPER_ADMIN.value if is_first_user else RoleName.EMPLOYEE.value
        role = roles[default_role_name]

        user = User(
            full_name=payload.full_name.strip(),
            email=normalized_email,
            password_hash=hash_password(payload.password),
            role_id=role.id,
            is_active=True,
            is_verified=True,
        )
        self.user_repo.create(user)
        self.db.commit()
        user = self.user_repo.get_by_id(user.id) or user

        self.audit.log_event(
            action="USER_REGISTERED",
            actor_id=user.id,
            actor_email=user.email,
            resource_type="user",
            resource_id=user.id,
            ip_address=ip_address,
            user_agent=user_agent,
            details={"assigned_role": role.name},
        )
        return self._issue_tokens_for_user(user, ip_address=ip_address, user_agent=user_agent)

    def login(
        self,
        payload: LoginRequest,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> TokenResponse:
        normalized_email = payload.email.strip().lower()
        user = self.user_repo.get_by_email(normalized_email)
        if not user or not verify_password(payload.password, user.password_hash):
            self.audit.log_event(
                action="LOGIN_FAILED",
                actor_id=user.id if user else None,
                actor_email=normalized_email,
                outcome="FAILURE",
                ip_address=ip_address,
                user_agent=user_agent,
                details={"reason": "invalid_credentials"},
            )
            self.security_alerts.record_failed_login(
                email=normalized_email,
                user_id=user.id if user else None,
                ip_address=ip_address,
            )
            raise AuthenticationError("Invalid email or password.")

        if not user.is_active:
            self.audit.log_event(
                action="LOGIN_FAILED",
                actor_id=user.id,
                actor_email=user.email,
                outcome="FAILURE",
                ip_address=ip_address,
                user_agent=user_agent,
                details={"reason": "account_inactive"},
            )
            self.security_alerts.record_failed_login(
                email=user.email,
                user_id=user.id,
                ip_address=ip_address,
            )
            raise AuthorizationError("This account has been deactivated by an administrator.")

        self.audit.log_event(
            action="USER_LOGIN",
            actor_id=user.id,
            actor_email=user.email,
            resource_type="user",
            resource_id=user.id,
            ip_address=ip_address,
            user_agent=user_agent,
        )
        return self._issue_tokens_for_user(user, ip_address=ip_address, user_agent=user_agent)

    def refresh(
        self,
        refresh_token: str,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> TokenResponse:
        if not refresh_token:
            raise AuthenticationError("Refresh token is required.")
        payload = decode_token(refresh_token, expected_type="refresh")
        jti = payload["jti"]
        user_id = payload["sub"]

        stored_user_id = redis_store.consume_refresh_jti(jti)
        if stored_user_id is None or stored_user_id != user_id:
            raise AuthenticationError("Refresh token has been revoked or already used.")

        user = self.user_repo.get_by_id(user_id)
        if not user:
            raise AuthenticationError("Account no longer exists.")
        if not user.is_active:
            raise AuthorizationError("This account has been deactivated.")

        return self._issue_tokens_for_user(user, ip_address=ip_address, user_agent=user_agent)

    def logout(
        self,
        access_token: str | None,
        refresh_token: str | None,
        actor: User,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> None:
        if access_token:
            try:
                payload = decode_token(access_token, expected_type="access")
                exp = int(payload.get("exp", 0))
                ttl = max(exp - int(datetime.now(timezone.utc).timestamp()), 1)
                redis_store.blacklist_access_jti(payload["jti"], ttl)
            except AuthenticationError:
                pass

        if refresh_token:
            try:
                r_payload = decode_token(refresh_token, expected_type="refresh")
                redis_store.revoke_refresh_jti(r_payload["jti"])
            except AuthenticationError:
                pass

        self.audit.log_event(
            action="SESSION_TERMINATED",
            actor_id=actor.id,
            actor_email=actor.email,
            resource_type="user",
            resource_id=actor.id,
            ip_address=ip_address,
            user_agent=user_agent,
        )
        self.audit.log_event(
            action="USER_LOGOUT",
            actor_id=actor.id,
            actor_email=actor.email,
            resource_type="user",
            resource_id=actor.id,
            ip_address=ip_address,
            user_agent=user_agent,
        )

    def change_password(
        self,
        actor: User,
        current_password: str,
        new_password: str,
        access_token: str | None = None,
        refresh_token: str | None = None,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> None:
        if not verify_password(current_password, actor.password_hash):
            self.audit.log_event(
                action="PASSWORD_CHANGE_FAILED",
                actor_id=actor.id,
                actor_email=actor.email,
                resource_type="user",
                resource_id=actor.id,
                outcome="FAILURE",
                ip_address=ip_address,
                user_agent=user_agent,
                details={"reason": "incorrect_current_password"},
            )
            raise AuthenticationError("Current password is incorrect.")

        validate_password_strength(new_password)
        if verify_password(new_password, actor.password_hash):
            raise ConflictError("New password must be different from your current password.")

        actor.password_hash = hash_password(new_password)
        self.db.commit()

        # Revoke the active tokens so callers must re-authenticate with the new password
        if access_token:
            try:
                payload = decode_token(access_token, expected_type="access")
                exp = int(payload.get("exp", 0))
                ttl = max(exp - int(datetime.now(timezone.utc).timestamp()), 1)
                redis_store.blacklist_access_jti(payload["jti"], ttl)
            except AuthenticationError:
                pass
        if refresh_token:
            try:
                r_payload = decode_token(refresh_token, expected_type="refresh")
                redis_store.revoke_refresh_jti(r_payload["jti"])
            except AuthenticationError:
                pass

        self.audit.log_event(
            action="PASSWORD_CHANGED",
            actor_id=actor.id,
            actor_email=actor.email,
            resource_type="user",
            resource_id=actor.id,
            ip_address=ip_address,
            user_agent=user_agent,
        )
        self.notifications.create_notification(
            user_id=actor.id,
            category="SECURITY",
            title="Your password was changed",
            message="Your TrustShare account password was updated. Please sign in again with your new password.",
            resource_type="user",
            resource_id=actor.id,
            recipient_email=actor.email,
            send_email=True,
        )
