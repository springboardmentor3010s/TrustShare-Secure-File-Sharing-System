from sqlalchemy.orm import Session

from app.core.constants import ADMIN_ROLES, RoleName
from app.core.exceptions import AuthorizationError, ConflictError, ResourceNotFoundError
from app.database.seed import seed_roles
from app.models.user import User
from app.repositories.user_repository import UserRepository
from app.schemas.user import (
    RoleResponse,
    UserResponse,
    UserRoleUpdateRequest,
    UserSearchItem,
    UserStatusUpdateRequest,
    UserUpdateRequest,
)
from app.services.audit_service import AuditService


class UserService:
    def __init__(self, db: Session, audit_service: AuditService | None = None) -> None:
        self.db = db
        self.user_repo = UserRepository(db)
        self.audit = audit_service or AuditService()

    def to_user_response(self, user: User) -> UserResponse:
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

    def update_profile(self, current_user: User, payload: UserUpdateRequest) -> UserResponse:
        current_user.full_name = payload.full_name.strip()
        self.db.commit()
        self.db.refresh(current_user)
        return self.to_user_response(current_user)

    def search_collaborators(self, query: str, current_user: User) -> list[UserSearchItem]:
        users = self.user_repo.search_collaborators(query=query, exclude_user_id=current_user.id, limit=12)
        return [
            UserSearchItem(
                id=u.id,
                full_name=u.full_name,
                email=u.email,
                role_name=u.role.name,
            )
            for u in users
        ]

    def list_roles(self, current_user: User) -> list[RoleResponse]:
        seed_roles(self.db)
        if current_user.role.name not in ADMIN_ROLES:
            raise AuthorizationError("Administrator privileges required to view system roles.")
        return [RoleResponse.model_validate(r) for r in self.user_repo.list_roles()]

    def list_users(
        self, current_user: User, search: str | None = None, page: int = 1, page_size: int = 25
    ) -> tuple[list[UserResponse], int]:
        if current_user.role.name not in ADMIN_ROLES:
            raise AuthorizationError("Administrator privileges required to list users.")
        skip = (page - 1) * page_size
        users, total = self.user_repo.list_users(search=search, skip=skip, limit=page_size)
        return [self.to_user_response(u) for u in users], total

    def update_user_role(
        self, current_user: User, target_user_id: str, payload: UserRoleUpdateRequest
    ) -> UserResponse:
        if current_user.role.name not in ADMIN_ROLES:
            raise AuthorizationError("Administrator privileges required to change user roles.")
        if target_user_id == current_user.id:
            raise ConflictError("You cannot modify your own role.")

        target_user = self.user_repo.get_by_id(target_user_id)
        if not target_user:
            raise ResourceNotFoundError("User not found.")

        new_role = self.user_repo.get_role_by_id(payload.role_id)
        if not new_role:
            raise ResourceNotFoundError("Target role not found.")

        if (
            new_role.name == RoleName.SUPER_ADMIN.value
            or target_user.role.name == RoleName.SUPER_ADMIN.value
        ) and current_user.role.name != RoleName.SUPER_ADMIN.value:
            raise AuthorizationError("Only a Super Admin can assign or modify Super Admin roles.")

        previous_role = target_user.role.name
        target_user.role_id = new_role.id
        self.db.commit()
        refreshed = self.user_repo.get_by_id(target_user.id) or target_user

        self.audit.log_event(
            action="USER_ROLE_UPDATED",
            actor_id=current_user.id,
            actor_email=current_user.email,
            resource_type="user",
            resource_id=target_user.id,
            details={"from": previous_role, "to": new_role.name},
        )
        return self.to_user_response(refreshed)

    def update_user_status(
        self, current_user: User, target_user_id: str, payload: UserStatusUpdateRequest
    ) -> UserResponse:
        if current_user.role.name not in ADMIN_ROLES:
            raise AuthorizationError("Administrator privileges required to update account status.")
        if target_user_id == current_user.id:
            raise ConflictError("You cannot deactivate your own account.")

        target_user = self.user_repo.get_by_id(target_user_id)
        if not target_user:
            raise ResourceNotFoundError("User not found.")

        if (
            target_user.role.name == RoleName.SUPER_ADMIN.value
            and current_user.role.name != RoleName.SUPER_ADMIN.value
        ):
            raise AuthorizationError("Only a Super Admin can modify another Super Admin's status.")

        target_user.is_active = payload.is_active
        self.db.commit()
        refreshed = self.user_repo.get_by_id(target_user.id) or target_user

        self.audit.log_event(
            action="USER_STATUS_UPDATED",
            actor_id=current_user.id,
            actor_email=current_user.email,
            resource_type="user",
            resource_id=target_user.id,
            details={"is_active": payload.is_active},
        )
        return self.to_user_response(refreshed)
