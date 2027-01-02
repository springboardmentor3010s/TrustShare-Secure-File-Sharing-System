
import base64
import hashlib
import hmac
import json
import logging
import os
import secrets
from datetime import datetime, timedelta, timezone
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request as URLRequest, urlopen

from cryptography.exceptions import InvalidTag
from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    HTTPException,
    Header,
    Request,
    status,
)
from fastapi.responses import RedirectResponse
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from sqlalchemy import func
from sqlalchemy.orm import Session
from jose import jwt, JWTError
from redis.exceptions import RedisError

from database import SessionLocal, redis_client
from models import AuthSession, PasswordResetToken, User, UserMFAConfig
from schemas import (
    MFACode,
    MFALoginVerification,
    PasswordResetCompletion,
    PasswordResetRequest,
    UserCreate,
    UserResponse,
    Token,
    UserAccountUpdate,
)
from security import (
    hash_password,
    verify_password,
    create_access_token,
    ADMIN_BOOTSTRAP_TOKEN,
    SECRET_KEY,
    ALGORITHM,
    MFAEncryptionConfigurationError,
    decrypt_mfa_secret,
    encrypt_mfa_secret,
    generate_totp_secret,
    matching_totp_counter,
)
from audit import record_audit_event
from mail_service import EmailDeliveryError, email_delivery_configured, send_email

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/auth", tags=["Authentication"])

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/user/login")
ACCESS_TOKEN_LIFETIME = timedelta(minutes=30)
MFA_CHALLENGE_LIFETIME = timedelta(minutes=5)
PASSWORD_RESET_LIFETIME = timedelta(hours=1)
FRONTEND_BASE_URL = os.getenv("FRONTEND_BASE_URL", "http://localhost:3000").rstrip("/")


def _issue_access_session(
    user: User,
    db: Session,
    request: Request | None,
) -> str:
    session_id = secrets.token_urlsafe(32)
    expires_at = datetime.now(timezone.utc) + ACCESS_TOKEN_LIFETIME
    db.add(AuthSession(
        session_id=session_id,
        user_id=user.id,
        client_ip=getattr(getattr(request, "client", None), "host", None),
        user_agent=request.headers.get("user-agent") if request else None,
        expires_at=expires_at,
    ))
    db.commit()
    return create_access_token(
        {
            "sub": user.email,
            "role": user.role,
            "jti": session_id,
        },
        expires_delta=ACCESS_TOKEN_LIFETIME,
    )


def _mfa_challenge_token(user: User) -> str:
    return create_access_token(
        {"sub": user.email, "purpose": "mfa"},
        expires_delta=MFA_CHALLENGE_LIFETIME,
    )


def _read_mfa_secret(config: UserMFAConfig) -> str:
    try:
        return decrypt_mfa_secret(config.encrypted_secret)
    except MFAEncryptionConfigurationError as exc:
        raise HTTPException(
            status_code=503,
            detail="MFA encryption is not configured",
        ) from exc
    except InvalidTag as exc:
        raise HTTPException(
            status_code=503,
            detail="MFA secret cannot be decrypted; verify MFA_ENCRYPTION_KEY has not changed",
        ) from exc


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def get_current_user(
    request: Request,
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
):
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"}
    )

    try:
        payload = jwt.decode(
            token,
            SECRET_KEY,
            algorithms=[ALGORITHM]
        )

        email = payload.get("sub")

        if email is None or payload.get("purpose") is not None:
            raise credentials_exception

    except JWTError:
        raise credentials_exception

    session_id = payload.get("jti")
    if session_id:
        auth_session = db.query(AuthSession).filter(
            AuthSession.session_id == session_id,
            AuthSession.revoked_at.is_(None),
        ).first()
        if auth_session is None:
            raise credentials_exception

    user = db.query(User).filter(User.email == email).first()

    if user is None or not user.is_active:
        raise credentials_exception

    if request is not None:
        request.state.user = user
        request.state.auth_session_id = session_id
    return user


def require_role(*allowed_roles: str):
    def role_checker(current_user: User = Depends(get_current_user)):
        if current_user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to access this resource"
            )
        return current_user

    return role_checker


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED
)
def register(
    user_data: UserCreate,
    db: Session = Depends(get_db),
    request: Request = None,
):
    existing_user = db.query(User).filter(
        User.email == user_data.email
    ).first()

    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email already registered"
        )

    new_user = User(
        email=user_data.email,
        hashed_password=hash_password(user_data.password),
        role="user"
    )

    db.add(new_user)
    db.commit()
    db.refresh(new_user)
    record_audit_event(
        "USER_REGISTERED",
        user_id=new_user.id,
        user_email=new_user.email,
        request=request,
    )

    return new_user


@router.post(
    "/organization/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED
)
def register_organization(
    user_data: UserCreate,
    db: Session = Depends(get_db),
    request: Request = None,
):
    existing_user = db.query(User).filter(
        User.email == user_data.email
    ).first()
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email already registered"
        )

    new_user = User(
        email=user_data.email,
        hashed_password=hash_password(user_data.password),
        role="organization"
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)
    record_audit_event(
        "ORGANIZATION_REGISTERED",
        user_id=new_user.id,
        user_email=new_user.email,
        request=request,
    )
    return new_user


def _login(
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db),
    expected_role: str = "user",
    request: Request | None = None,
):
    user = db.query(User).filter(
        User.email == form_data.username
    ).first()

    if (
        not user
        or not user.is_active
        or user.role != expected_role
        or not verify_password(form_data.password, user.hashed_password)
    ):
        record_audit_event(
            "LOGIN_FAILED",
            status="failure",
            user_email=form_data.username,
            details={"expected_role": expected_role},
            request=request,
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"}
        )

    mfa_config = db.query(UserMFAConfig).filter(
        UserMFAConfig.user_id == user.id,
        UserMFAConfig.enabled.is_(True),
    ).first()
    if mfa_config is not None:
        record_audit_event(
            "MFA_CHALLENGE_ISSUED",
            user_id=user.id,
            user_email=user.email,
            request=request,
        )
        return {
            "mfa_required": True,
            "challenge_token": _mfa_challenge_token(user),
        }

    access_token = _issue_access_session(user, db, request)
    record_audit_event(
        "LOGIN_SUCCESS",
        user_id=user.id,
        user_email=user.email,
        details={"role": user.role},
        request=request,
    )

    return {
        "access_token": access_token,
        "token_type": "bearer"
    }


@router.post("/user/login")
def user_login(
    request: Request,
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db),
):
    return _login(form_data, db, "user", request)


@router.post("/admin/login")
def admin_login(
    request: Request,
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db),
):
    return _login(form_data, db, "admin", request)


@router.post("/organization/login")
def organization_login(
    request: Request,
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db),
):
    return _login(form_data, db, "organization", request)


@router.post("/login", include_in_schema=False)
def login(
    request: Request,
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db),
):
    return _login(form_data, db, "user", request)


@router.get("/mfa/status")
def get_mfa_status(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    config = db.query(UserMFAConfig).filter(
        UserMFAConfig.user_id == current_user.id
    ).first()
    return {"enabled": bool(config and config.enabled)}


@router.post("/mfa/setup")
def setup_mfa(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    config = db.query(UserMFAConfig).filter(
        UserMFAConfig.user_id == current_user.id
    ).first()
    if config is not None and config.enabled:
        raise HTTPException(status_code=409, detail="MFA is already enabled")

    secret = generate_totp_secret()
    try:
        encrypted_secret = encrypt_mfa_secret(secret)
    except MFAEncryptionConfigurationError as exc:
        raise HTTPException(
            status_code=503,
            detail="MFA encryption is not configured",
        ) from exc
    if config is None:
        config = UserMFAConfig(
            user_id=current_user.id,
            encrypted_secret=encrypted_secret,
            enabled=False,
        )
        db.add(config)
    else:
        config.encrypted_secret = encrypted_secret
    db.commit()
    label = f"TrustShare:{current_user.email}"
    uri = (
        "otpauth://totp/"
        + urlencode({"label": label}).split("=", 1)[1]
        + "?"
        + urlencode({
            "secret": secret,
            "issuer": "TrustShare",
            "algorithm": "SHA1",
            "digits": 6,
            "period": 30,
        })
    )
    return {"secret": secret, "otpauth_uri": uri}


@router.post("/mfa/enable")
def enable_mfa(
    payload: MFACode,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    config = db.query(UserMFAConfig).filter(
        UserMFAConfig.user_id == current_user.id,
        UserMFAConfig.enabled.is_(False),
    ).first()
    if config is None:
        raise HTTPException(status_code=409, detail="Start MFA setup first")
    accepted_counter = matching_totp_counter(
        _read_mfa_secret(config),
        payload.code,
    )
    if accepted_counter is None or (
        config.last_accepted_counter is not None
        and accepted_counter <= config.last_accepted_counter
    ):
        record_audit_event(
            "MFA_SETUP_FAILED",
            user_id=current_user.id,
            user_email=current_user.email,
            status="failure",
            request=request,
        )
        raise HTTPException(status_code=400, detail="Invalid authenticator code")

    config.enabled = True
    config.last_accepted_counter = accepted_counter
    db.query(AuthSession).filter(
        AuthSession.user_id == current_user.id,
        AuthSession.revoked_at.is_(None),
        AuthSession.session_id != getattr(request.state, "auth_session_id", ""),
    ).update(
        {AuthSession.revoked_at: datetime.now(timezone.utc)},
        synchronize_session=False,
    )
    db.commit()
    record_audit_event(
        "MFA_ENABLED",
        user_id=current_user.id,
        user_email=current_user.email,
        request=request,
    )
    return {"message": "Multi-factor authentication enabled"}


@router.post("/mfa/disable")
def disable_mfa(
    payload: MFACode,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    config = db.query(UserMFAConfig).filter(
        UserMFAConfig.user_id == current_user.id,
        UserMFAConfig.enabled.is_(True),
    ).first()
    if config is None:
        raise HTTPException(status_code=409, detail="MFA is not enabled")
    accepted_counter = matching_totp_counter(
        _read_mfa_secret(config),
        payload.code,
    )
    if accepted_counter is None or (
        config.last_accepted_counter is not None
        and accepted_counter <= config.last_accepted_counter
    ):
        record_audit_event(
            "MFA_DISABLE_FAILED",
            user_id=current_user.id,
            user_email=current_user.email,
            status="failure",
            request=request,
        )
        raise HTTPException(status_code=400, detail="Invalid authenticator code")

    config.enabled = False
    config.last_accepted_counter = accepted_counter
    db.commit()
    record_audit_event(
        "MFA_DISABLED",
        user_id=current_user.id,
        user_email=current_user.email,
        request=request,
    )
    return {"message": "Multi-factor authentication disabled"}


@router.post("/mfa/verify")
def verify_mfa_login(
    payload: MFALoginVerification,
    request: Request,
    db: Session = Depends(get_db),
):
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="MFA challenge is invalid or expired",
    )
    try:
        challenge = jwt.decode(
            payload.challenge_token,
            SECRET_KEY,
            algorithms=[ALGORITHM],
        )
    except JWTError as exc:
        raise credentials_exception from exc
    if challenge.get("purpose") != "mfa" or not challenge.get("sub"):
        raise credentials_exception

    challenge_fingerprint = hashlib.sha256(
        payload.challenge_token.encode("ascii")
    ).hexdigest()
    attempts_key = f"mfa:challenge-attempts:{challenge_fingerprint}"
    try:
        attempts = redis_client.incr(attempts_key)
        if attempts == 1:
            redis_client.expire(
                attempts_key,
                int(MFA_CHALLENGE_LIFETIME.total_seconds()),
            )
        if attempts > 5:
            raise HTTPException(
                status_code=429,
                detail="Too many authenticator attempts; sign in again",
            )
    except RedisError as exc:
        logger.exception("Could not check MFA challenge attempt limit")
        raise HTTPException(
            status_code=503,
            detail="MFA verification is temporarily unavailable",
        ) from exc

    user = db.query(User).filter(User.email == challenge["sub"]).first()
    if user is None or not user.is_active:
        raise credentials_exception
    config = db.query(UserMFAConfig).filter(
        UserMFAConfig.user_id == user.id,
        UserMFAConfig.enabled.is_(True),
    ).with_for_update().first()
    accepted_counter = (
        matching_totp_counter(
            _read_mfa_secret(config),
            payload.code,
        )
        if config is not None
        else None
    )
    if config is None or accepted_counter is None or (
        config.last_accepted_counter is not None
        and accepted_counter <= config.last_accepted_counter
    ):
        record_audit_event(
            "MFA_LOGIN_FAILED",
            user_id=user.id,
            user_email=user.email,
            status="failure",
            request=request,
        )
        raise HTTPException(status_code=401, detail="Invalid authenticator code")

    try:
        consumed = redis_client.set(
            f"mfa:challenge-used:{challenge_fingerprint}",
            "1",
            ex=int(MFA_CHALLENGE_LIFETIME.total_seconds()),
            nx=True,
        )
    except RedisError as exc:
        logger.exception("Could not consume MFA challenge")
        raise HTTPException(
            status_code=503,
            detail="MFA verification is temporarily unavailable",
        ) from exc
    if not consumed:
        raise credentials_exception
    config.last_accepted_counter = accepted_counter
    db.commit()
    access_token = _issue_access_session(user, db, request)
    record_audit_event(
        "LOGIN_SUCCESS",
        user_id=user.id,
        user_email=user.email,
        details={"role": user.role, "mfa": True},
        request=request,
    )
    return {"access_token": access_token, "token_type": "bearer"}


def _send_password_reset_email(email: str, reset_url: str) -> None:
    try:
        send_email(
            email,
            "Reset your TrustShare password",
            (
                "A password reset was requested for your TrustShare account.\n\n"
                f"Use this one-time link within one hour: {reset_url}\n\n"
                "If you did not request this, you can ignore this message."
            ),
        )
    except EmailDeliveryError:
        logger.exception("Password reset email delivery failed")


@router.post("/password/forgot", status_code=status.HTTP_202_ACCEPTED)
def request_password_reset(
    payload: PasswordResetRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    if not email_delivery_configured():
        raise HTTPException(
            status_code=503,
            detail="Password recovery email is not configured",
        )

    user = db.query(User).filter(
        func.lower(User.email) == str(payload.email).lower()
    ).first()
    if user is not None and user.is_active:
        raw_token = secrets.token_urlsafe(32)
        db.add(PasswordResetToken(
            user_id=user.id,
            token_hash=hashlib.sha256(raw_token.encode("ascii")).hexdigest(),
            expires_at=datetime.now(timezone.utc) + PASSWORD_RESET_LIFETIME,
        ))
        db.commit()
        reset_url = (
            f"{FRONTEND_BASE_URL}/user/login?"
            + urlencode({"reset_token": raw_token})
        )
        background_tasks.add_task(
            _send_password_reset_email,
            user.email,
            reset_url,
        )
    return {
        "message": "If an active account exists, password reset instructions will be sent."
    }


@router.post("/password/reset")
def complete_password_reset(
    payload: PasswordResetCompletion,
    request: Request,
    db: Session = Depends(get_db),
):
    token_hash = hashlib.sha256(payload.token.encode("ascii")).hexdigest()
    reset_token = db.query(PasswordResetToken).filter(
        PasswordResetToken.token_hash == token_hash,
        PasswordResetToken.used_at.is_(None),
        PasswordResetToken.expires_at > datetime.now(timezone.utc),
    ).with_for_update().first()
    if reset_token is None:
        raise HTTPException(status_code=400, detail="Reset token is invalid or expired")

    user = db.query(User).filter(User.id == reset_token.user_id).first()
    if user is None or not user.is_active:
        raise HTTPException(status_code=400, detail="Reset token is invalid or expired")
    now = datetime.now(timezone.utc)
    user.hashed_password = hash_password(payload.password)
    reset_token.used_at = now
    db.query(AuthSession).filter(
        AuthSession.user_id == user.id,
        AuthSession.revoked_at.is_(None),
    ).update(
        {AuthSession.revoked_at: now},
        synchronize_session=False,
    )
    db.commit()
    record_audit_event(
        "PASSWORD_RESET",
        user_id=user.id,
        user_email=user.email,
        request=request,
    )
    return {"message": "Password reset successfully"}


@router.get("/sessions")
def list_sessions(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    sessions = db.query(AuthSession).filter(
        AuthSession.user_id == current_user.id,
        AuthSession.revoked_at.is_(None),
        AuthSession.expires_at > datetime.now(timezone.utc),
    ).order_by(AuthSession.created_at.desc()).all()
    current_session_id = getattr(request.state, "auth_session_id", None)
    return {
        "items": [
            {
                "session_id": session.session_id,
                "client_ip": session.client_ip,
                "user_agent": session.user_agent,
                "created_at": session.created_at,
                "expires_at": session.expires_at,
                "current": session.session_id == current_session_id,
            }
            for session in sessions
        ]
    }


@router.delete("/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
def revoke_session(
    session_id: str,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    auth_session = db.query(AuthSession).filter(
        AuthSession.session_id == session_id,
        AuthSession.user_id == current_user.id,
        AuthSession.revoked_at.is_(None),
    ).first()
    if auth_session is None:
        raise HTTPException(status_code=404, detail="Session not found")
    auth_session.revoked_at = datetime.now(timezone.utc)
    db.commit()
    record_audit_event(
        "SESSION_REVOKED",
        user_id=current_user.id,
        user_email=current_user.email,
        details={"current_session": session_id == getattr(request.state, "auth_session_id", None)},
        request=request,
    )
    return None


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    session_id = getattr(request.state, "auth_session_id", None)
    if session_id:
        db.query(AuthSession).filter(
            AuthSession.session_id == session_id,
            AuthSession.user_id == current_user.id,
            AuthSession.revoked_at.is_(None),
        ).update(
            {AuthSession.revoked_at: datetime.now(timezone.utc)},
            synchronize_session=False,
        )
        db.commit()
    record_audit_event(
        "LOGOUT",
        user_id=current_user.id,
        user_email=current_user.email,
        request=request,
    )
    return None


def _google_settings() -> tuple[str, str, str]:
    client_id = os.getenv("GOOGLE_OAUTH_CLIENT_ID")
    client_secret = os.getenv("GOOGLE_OAUTH_CLIENT_SECRET")
    redirect_uri = os.getenv("GOOGLE_OAUTH_REDIRECT_URI")
    if not client_id or not client_secret or not redirect_uri:
        raise HTTPException(
            status_code=503,
            detail="Google sign-in is not configured",
        )
    return client_id, client_secret, redirect_uri


@router.get("/google/start")
def start_google_login():
    client_id, _, redirect_uri = _google_settings()
    state = secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(
        hashlib.sha256(verifier.encode("ascii")).digest()
    ).decode("ascii").rstrip("=")
    try:
        redis_client.setex(
            f"oauth:google:{state}",
            600,
            json.dumps({"verifier": verifier}),
        )
    except RedisError as exc:
        logger.exception("Could not store Google OAuth state")
        raise HTTPException(
            status_code=503,
            detail="Google sign-in is temporarily unavailable",
        ) from exc

    authorization_url = "https://accounts.google.com/o/oauth2/v2/auth?" + urlencode({
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": "openid email profile",
        "state": state,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
        "prompt": "select_account",
    })
    return RedirectResponse(authorization_url, status_code=302)


@router.get("/google/callback")
def google_login_callback(
    code: str,
    state: str,
    request: Request,
    db: Session = Depends(get_db),
):
    client_id, client_secret, redirect_uri = _google_settings()
    state_key = f"oauth:google:{state}"
    try:
        saved_state = redis_client.get(state_key)
        if saved_state is not None and not redis_client.delete(state_key):
            saved_state = None
    except RedisError as exc:
        logger.exception("Could not retrieve Google OAuth state")
        raise HTTPException(
            status_code=503,
            detail="Google sign-in is temporarily unavailable",
        ) from exc
    if not saved_state:
        raise HTTPException(status_code=400, detail="Google sign-in state expired")

    try:
        verifier = json.loads(saved_state)["verifier"]
        token_request = URLRequest(
            "https://oauth2.googleapis.com/token",
            data=urlencode({
                "code": code,
                "client_id": client_id,
                "client_secret": client_secret,
                "redirect_uri": redirect_uri,
                "grant_type": "authorization_code",
                "code_verifier": verifier,
            }).encode("ascii"),
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            method="POST",
        )
        with urlopen(token_request, timeout=10) as response:
            token_payload = json.loads(response.read(65536))
        google_access_token = token_payload.get("access_token")
        if not google_access_token:
            raise ValueError("Google did not return an access token")
        profile_request = URLRequest(
            "https://openidconnect.googleapis.com/v1/userinfo",
            headers={"Authorization": f"Bearer {google_access_token}"},
        )
        with urlopen(profile_request, timeout=10) as response:
            profile = json.loads(response.read(65536))
    except (HTTPError, URLError, TimeoutError, ValueError, KeyError) as exc:
        logger.exception("Google OAuth exchange failed")
        raise HTTPException(
            status_code=401,
            detail="Google sign-in could not be completed",
        ) from exc

    email = profile.get("email")
    if (
        not isinstance(email, str)
        or not email
        or profile.get("email_verified") is not True
    ):
        raise HTTPException(
            status_code=403,
            detail="Google must provide a verified email address",
        )

    user = db.query(User).filter(func.lower(User.email) == email.lower()).first()
    if user is None:
        user = User(
            email=email,
            hashed_password=hash_password(secrets.token_urlsafe(32)),
            role="user",
            is_active=True,
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        record_audit_event(
            "USER_REGISTERED",
            user_id=user.id,
            user_email=user.email,
            details={"provider": "google"},
            request=request,
        )
    if not user.is_active or user.role != "user":
        raise HTTPException(status_code=403, detail="This account cannot use Google sign-in")

    mfa_config = db.query(UserMFAConfig).filter(
        UserMFAConfig.user_id == user.id,
        UserMFAConfig.enabled.is_(True),
    ).first()
    fragment: dict[str, str]
    if mfa_config is not None:
        fragment = {
            "mfa_required": "true",
            "challenge_token": _mfa_challenge_token(user),
        }
    else:
        fragment = {
            "access_token": _issue_access_session(user, db, request),
            "token_type": "bearer",
        }
    record_audit_event(
        "LOGIN_SUCCESS",
        user_id=user.id,
        user_email=user.email,
        details={"role": user.role, "provider": "google"},
        request=request,
    )
    return RedirectResponse(
        f"{FRONTEND_BASE_URL}/user/login#{urlencode(fragment)}",
        status_code=302,
    )


@router.get("/me", response_model=UserResponse)
def get_my_profile(
    current_user: User = Depends(get_current_user)
):
    return current_user


@router.post(
    "/create-admin",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED
)
def create_admin_user(
    user_data: UserCreate,
    db: Session = Depends(get_db),
    bootstrap_token: str | None = Header(
        default=None,
        alias="X-Admin-Bootstrap-Token"
    ),
    request: Request = None,
):
    existing_admin = db.query(User).filter(User.role == "admin").first()

    if existing_admin is not None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only one admin account is allowed in this system"
        )

    if not ADMIN_BOOTSTRAP_TOKEN:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Admin bootstrap is not configured"
        )

    if not bootstrap_token or not hmac.compare_digest(
        bootstrap_token,
        ADMIN_BOOTSTRAP_TOKEN
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="A valid admin bootstrap token is required"
        )

    existing_user = db.query(User).filter(
        User.email == user_data.email
    ).first()

    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email already registered"
        )

    new_user = User(
        email=user_data.email,
        hashed_password=hash_password(user_data.password),
        role="admin",
        is_active=True
    )

    db.add(new_user)
    db.commit()
    db.refresh(new_user)
    record_audit_event(
        "ADMIN_CREATED",
        user_id=new_user.id,
        user_email=new_user.email,
        request=request,
    )

    return new_user


@router.get("/users")
def list_users(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role("admin"))
):
    users = db.query(User).order_by(User.created_at.desc()).all()

    return [
        {
            "id": user.id,
            "email": user.email,
            "role": user.role,
            "is_active": user.is_active,
            "created_at": user.created_at
        }
        for user in users
    ]


@router.patch("/users/{user_id}")
def update_user_account(
    user_id: int,
    update: UserAccountUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role("admin")),
    request: Request = None,
):
    user = db.query(User).filter(User.id == user_id).first()
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    if user.id == current_user.id:
        raise HTTPException(status_code=400, detail="Administrator account cannot be changed here")

    if update.role is not None:
        user.role = update.role
    if update.is_active is not None:
        user.is_active = update.is_active
        if not update.is_active:
            db.query(AuthSession).filter(
                AuthSession.user_id == user.id,
                AuthSession.revoked_at.is_(None),
            ).update(
                {AuthSession.revoked_at: datetime.now(timezone.utc)},
                synchronize_session=False,
            )
    try:
        db.commit()
        db.refresh(user)
    except Exception as exc:
        db.rollback()
        raise HTTPException(status_code=500, detail="Could not update account") from exc

    record_audit_event(
        "ADMIN_USER_UPDATED",
        user_id=current_user.id,
        user_email=current_user.email,
        details={
            "target_user_id": user.id,
            "target_user_email": user.email,
            "role": user.role,
            "is_active": user.is_active,
        },
        request=request,
    )
    return {
        "id": user.id,
        "email": user.email,
        "role": user.role,
        "is_active": user.is_active,
        "created_at": user.created_at,
    }


@router.get("/admin-only")
def admin_only(
    current_user: User = Depends(require_role("admin"))
):
    return {
        "message": "Welcome Admin",
        "email": current_user.email
    }


@router.get("/user-only")
def user_only(
    current_user: User = Depends(require_role("user"))
):
    return {
        "message": "Welcome User",
        "email": current_user.email
    }
