from fastapi import APIRouter, Depends, Request, Response, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.dependencies import get_current_user, oauth2_scheme, rate_limit
from app.core.exceptions import AuthenticationError
from app.database.postgres import get_db
from app.models.user import User
from app.schemas.auth import (
    LoginRequest,
    LogoutRequest,
    RefreshRequest,
    RegisterRequest,
    TokenResponse,
)
from app.schemas.common import MessageResponse
from app.services.auth_service import AuthService
from app.utils.file_validation import extract_client_meta

router = APIRouter(prefix="/auth", tags=["Authentication"])

REFRESH_COOKIE_NAME = "trustshare_refresh_token"


def _set_refresh_cookie(request: Request, response: Response, refresh_token: str) -> None:
    settings = get_settings()
    is_https = (
        request.headers.get("x-forwarded-proto") == "https"
        or request.url.scheme == "https"
        or settings.ENVIRONMENT in {"staging", "production"}
    )
    max_age = settings.REFRESH_TOKEN_EXPIRE_DAYS * 86400
    response.set_cookie(
        key=REFRESH_COOKIE_NAME,
        value=refresh_token,
        max_age=max_age,
        httponly=True,
        secure=is_https,
        samesite="none" if is_https else "lax",
        path="/api/v1/auth",
    )


def _clear_refresh_cookie(request: Request, response: Response) -> None:
    settings = get_settings()
    is_https = (
        request.headers.get("x-forwarded-proto") == "https"
        or request.url.scheme == "https"
        or settings.ENVIRONMENT in {"staging", "production"}
    )
    response.delete_cookie(
        key=REFRESH_COOKIE_NAME,
        path="/api/v1/auth",
        secure=is_https,
        samesite="none" if is_https else "lax",
    )


@router.post(
    "/register",
    response_model=TokenResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit("auth_register", limit=20, window_seconds=60))],
)
def register(
    payload: RegisterRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> TokenResponse:
    ip, ua = extract_client_meta(request)
    service = AuthService(db)
    result = service.register(payload, ip_address=ip, user_agent=ua)
    _set_refresh_cookie(request, response, result.refresh_token)
    return result


@router.post(
    "/login",
    response_model=TokenResponse,
    dependencies=[Depends(rate_limit("auth_login", limit=30, window_seconds=60))],
)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> TokenResponse:
    ip, ua = extract_client_meta(request)
    service = AuthService(db)
    result = service.login(payload, ip_address=ip, user_agent=ua)
    _set_refresh_cookie(request, response, result.refresh_token)
    return result


@router.post("/token", response_model=TokenResponse)
def oauth2_token(
    request: Request,
    response: Response,
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db),
) -> TokenResponse:
    """OAuth2PasswordBearer-compatible token endpoint."""
    ip, ua = extract_client_meta(request)
    service = AuthService(db)
    result = service.login(
        LoginRequest(email=form_data.username, password=form_data.password),
        ip_address=ip,
        user_agent=ua,
    )
    _set_refresh_cookie(request, response, result.refresh_token)
    return result


@router.post("/refresh", response_model=TokenResponse)
def refresh_tokens(
    request: Request,
    response: Response,
    payload: RefreshRequest | None = None,
    db: Session = Depends(get_db),
) -> TokenResponse:
    token = payload.refresh_token if payload and payload.refresh_token else request.cookies.get(REFRESH_COOKIE_NAME)
    if not token:
        raise AuthenticationError("Refresh token not provided.")
    ip, ua = extract_client_meta(request)
    service = AuthService(db)
    result = service.refresh(token, ip_address=ip, user_agent=ua)
    _set_refresh_cookie(request, response, result.refresh_token)
    return result


@router.post("/logout", response_model=MessageResponse)
def logout(
    request: Request,
    response: Response,
    payload: LogoutRequest | None = None,
    access_token: str | None = Depends(oauth2_scheme),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    refresh_token = (
        payload.refresh_token
        if payload and payload.refresh_token
        else request.cookies.get(REFRESH_COOKIE_NAME)
    )
    ip, ua = extract_client_meta(request)
    service = AuthService(db)
    service.logout(
        access_token=access_token,
        refresh_token=refresh_token,
        actor=current_user,
        ip_address=ip,
        user_agent=ua,
    )
    _clear_refresh_cookie(request, response)
    return MessageResponse(message="Logged out successfully.")
