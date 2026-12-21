from fastapi import Depends, Request
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from app.core.constants import ADMIN_ROLES
from app.core.exceptions import AuthenticationError, AuthorizationError, RateLimitError
from app.core.security import decode_token
from app.database.postgres import get_db
from app.database.redis import redis_store
from app.models.user import User
from app.repositories.user_repository import UserRepository

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/token", auto_error=False)


def get_current_user(
    token: str | None = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
) -> User:
    if not token:
        raise AuthenticationError("Authentication token is required.")

    payload = decode_token(token, expected_type="access")
    jti = payload["jti"]
    if redis_store.is_access_jti_blacklisted(jti):
        raise AuthenticationError("Authentication token has been revoked.")

    user_repo = UserRepository(db)
    user = user_repo.get_by_id(payload["sub"])
    if not user:
        raise AuthenticationError("User account no longer exists.")
    if not user.is_active:
        raise AuthorizationError("User account is deactivated.")
    return user


def require_admin(current_user: User = Depends(get_current_user)) -> User:
    if current_user.role.name not in ADMIN_ROLES:
        raise AuthorizationError("Administrator privileges required.")
    return current_user


def rate_limit(scope: str, limit: int = 60, window_seconds: int = 60):
    def _dependency(request: Request) -> None:
        client_ip = request.client.host if request.client else "unknown"
        key = f"rl:{scope}:{client_ip}"
        count = redis_store.incr_with_ttl(key, window_seconds)
        if count > limit:
            raise RateLimitError()

    return _dependency
