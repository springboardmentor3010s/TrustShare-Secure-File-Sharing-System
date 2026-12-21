import math

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user, require_admin
from app.database.postgres import get_db
from app.models.user import User
from app.schemas.common import PaginatedMeta, PaginatedResponse
from app.schemas.user import (
    RoleResponse,
    UserResponse,
    UserRoleUpdateRequest,
    UserSearchItem,
    UserStatusUpdateRequest,
    UserUpdateRequest,
)
from app.services.user_service import UserService

router = APIRouter(prefix="/users", tags=["Users & RBAC"])


@router.get("/me", response_model=UserResponse)
def get_me(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserResponse:
    return UserService(db).to_user_response(current_user)


@router.patch("/me", response_model=UserResponse)
def update_me(
    payload: UserUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserResponse:
    return UserService(db).update_profile(current_user, payload)


@router.get("/collaborators", response_model=list[UserSearchItem])
def search_collaborators(
    q: str = Query(default="", max_length=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[UserSearchItem]:
    return UserService(db).search_collaborators(q, current_user)


@router.get("/roles", response_model=list[RoleResponse])
def list_roles(
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> list[RoleResponse]:
    return UserService(db).list_roles(current_user)


@router.get("/", response_model=PaginatedResponse[UserResponse])
def list_users(
    search: str | None = Query(default=None, max_length=100),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> PaginatedResponse[UserResponse]:
    items, total = UserService(db).list_users(current_user, search=search, page=page, page_size=page_size)
    total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1
    return PaginatedResponse[UserResponse](
        items=items,
        meta=PaginatedMeta(page=page, page_size=page_size, total=total, total_pages=total_pages),
    )


@router.patch("/{user_id}/role", response_model=UserResponse)
def update_user_role(
    user_id: str,
    payload: UserRoleUpdateRequest,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> UserResponse:
    return UserService(db).update_user_role(current_user, user_id, payload)


@router.patch("/{user_id}/status", response_model=UserResponse)
def update_user_status(
    user_id: str,
    payload: UserStatusUpdateRequest,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> UserResponse:
    return UserService(db).update_user_status(current_user, user_id, payload)
