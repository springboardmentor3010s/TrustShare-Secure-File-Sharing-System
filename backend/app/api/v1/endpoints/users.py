import math

from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy.orm import Session

from app.api.v1.endpoints.auth import REFRESH_COOKIE_NAME, _clear_refresh_cookie
from app.core.dependencies import get_current_user, oauth2_scheme, require_admin
from app.database.postgres import get_db
from app.models.user import User
from app.schemas.common import MessageResponse, PaginatedMeta, PaginatedResponse
from app.schemas.user import (
    PasswordChangeRequest,
    RoleResponse,
    UserResponse,
    UserRoleUpdateRequest,
    UserSearchItem,
    UserStatusUpdateRequest,
    UserUpdateRequest,
)
from app.services.auth_service import AuthService
from app.services.user_service import UserService
from app.utils.file_validation import extract_client_meta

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
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserResponse:
    ip, ua = extract_client_meta(request)
    return UserService(db).update_profile(current_user, payload, ip_address=ip, user_agent=ua)


@router.patch("/me/password", response_model=MessageResponse)
def change_my_password(
    payload: PasswordChangeRequest,
    request: Request,
    response: Response,
    access_token: str | None = Depends(oauth2_scheme),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    ip, ua = extract_client_meta(request)
    refresh_token = request.cookies.get(REFRESH_COOKIE_NAME)
    AuthService(db).change_password(
        actor=current_user,
        current_password=payload.current_password,
        new_password=payload.new_password,
        access_token=access_token,
        refresh_token=refresh_token,
        ip_address=ip,
        user_agent=ua,
    )
    _clear_refresh_cookie(request, response)
    return MessageResponse(message="Password updated successfully. Please sign in again.")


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
    request: Request,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> UserResponse:
    ip, ua = extract_client_meta(request)
    return UserService(db).update_user_role(current_user, user_id, payload, ip_address=ip, user_agent=ua)


@router.patch("/{user_id}/status", response_model=UserResponse)
def update_user_status(
    user_id: str,
    payload: UserStatusUpdateRequest,
    request: Request,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> UserResponse:
    ip, ua = extract_client_meta(request)
    return UserService(db).update_user_status(current_user, user_id, payload, ip_address=ip, user_agent=ua)
