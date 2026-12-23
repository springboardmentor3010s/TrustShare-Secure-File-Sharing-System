
import logging
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Literal

import jwt
from dotenv import load_dotenv
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from pydantic import BaseModel, EmailStr
from pwdlib import PasswordHash
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError, IntegrityError, SQLAlchemyError

load_dotenv(Path(__file__).resolve().parent / ".env")

DATABASE_URL = os.getenv("DATABASE_URL")
SECRET_KEY = os.getenv("JWT_SECRET_KEY")

if not DATABASE_URL or not SECRET_KEY:
    raise RuntimeError("DATABASE_URL or JWT_SECRET_KEY is missing")

engine = create_engine(DATABASE_URL)

router = APIRouter()
logger = logging.getLogger(__name__)
password_hash = PasswordHash.recommended()
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/login")


def log_database_connection_status():
    target = engine.url
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        logger.error(
            "Database connection failed host=%s database=%s error_type=%s",
            target.host,
            target.database,
            type(exc).__name__,
        )
        return

    logger.info(
        "Database connection established host=%s database=%s",
        target.host,
        target.database,
    )

    try:
        with engine.connect() as connection:
            connection.execute(text("""
                SELECT id, email, password_hash, role
                FROM users
                WHERE 1 = 0
            """))
    except SQLAlchemyError as exc:
        error_type = (
            type(exc.orig).__name__
            if isinstance(exc, DBAPIError)
            else type(exc).__name__
        )
        logger.error(
            "Database login schema check failed host=%s database=%s "
            "error_type=%s",
            target.host,
            target.database,
            error_type,
        )
    else:
        logger.info(
            "Database login schema is available host=%s database=%s",
            target.host,
            target.database,
        )


# USER ROLES

USER_ROLES = ("individual", "team", "guest", "admin")


def canonical_role(role: str) -> str:
    return "individual" if role == "user" else role


# REQUEST MODELS

class RegisterRequest(BaseModel):
    name: str
    email: EmailStr
    password: str
    role: Literal["individual", "team", "guest"] = "individual"


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class RoleUpdateRequest(BaseModel):
    role: Literal["individual", "team", "guest", "admin"]


# ACTIVITY MONITORING

def log_activity(user_id, action, details=None, status="success"):

    with engine.begin() as conn:
        conn.execute(
            text("""
                INSERT INTO activity_logs
                (user_id, action, details, status)
                VALUES (:user_id, :action, :details, :status)
            """),
            {
                "user_id": user_id,
                "action": action,
                "details": details,
                "status": status
            }
        )


# AUTHENTICATION ACTIVITY + AUDIT LOGGING

def log_auth_activity(
    user_id,
    action,
    details=None,
    status="success"
):

    try:
        log_activity(
            user_id=user_id,
            action=action,
            details=details,
            status=status
        )
    except Exception as e:
        print("Authentication activity logging error:", e)

    if user_id is not None:
        try:
            with engine.begin() as conn:
                conn.execute(
                    text("""
                        INSERT INTO audit_logs
                        (user_id, action, details, file_id, created_at)
                        VALUES
                        (:user_id, :action, :details, NULL, CURRENT_TIMESTAMP)
                    """),
                    {
                        "user_id": user_id,
                        "action": action,
                        "details": f"{details} | Status: {status}"
                    }
                )
        except Exception as e:
            print("Authentication audit logging error:", e)


# SUSPICIOUS LOGIN DETECTION

def detect_suspicious_login(user_id):

    if user_id is None:
        return

    with engine.connect() as conn:

        failed_attempts = conn.execute(
            text("""
                SELECT COUNT(*)
                FROM audit_logs
                WHERE user_id = :user_id
                AND action = 'LOGIN'
                AND details ILIKE '%Status: failed%'
                AND created_at >=
                    CURRENT_TIMESTAMP - INTERVAL '5 minutes'
            """),
            {"user_id": user_id}
        ).scalar()

        existing_alert = conn.execute(
            text("""
                SELECT COUNT(*)
                FROM audit_logs
                WHERE user_id = :user_id
                AND action = 'SUSPICIOUS_LOGIN_ACTIVITY'
                AND created_at >=
                    CURRENT_TIMESTAMP - INTERVAL '5 minutes'
            """),
            {"user_id": user_id}
        ).scalar()

    if failed_attempts >= 5 and existing_alert == 0:

        log_auth_activity(
            user_id=user_id,
            action="SUSPICIOUS_LOGIN_ACTIVITY",
            details="Alert: 5 or more failed login attempts within 5 minutes",
            status="failed"
        )

        print("SECURITY ALERT: Suspicious login activity detected!")


# JWT TOKEN CREATION

def create_token(email: str, role: str):

    payload = {
        "sub": email,
        "role": role,
        "exp": datetime.now(timezone.utc) + timedelta(hours=2)
    }

    return jwt.encode(
        payload,
        SECRET_KEY,
        algorithm="HS256"
    )


# USER REGISTRATION

@router.post("/register")
def register(data: RegisterRequest):

    if len(data.password) < 8:
        raise HTTPException(
            400,
            "Password must contain at least 8 characters"
        )

    hashed_password = password_hash.hash(data.password)

    try:
        with engine.begin() as conn:

            conn.execute(
                text("""
                    INSERT INTO users
                    (name, email, password_hash, role)
                    VALUES
                    (:name, :email, :password_hash, :role)
                """),
                {
                    "name": data.name,
                    "email": data.email,
                    "password_hash": hashed_password,
                    "role": data.role
                }
            )

    except IntegrityError:
        raise HTTPException(
            409,
            "Email already registered"
        )

    return {
        "message": "Registration successful",
        "role": data.role
    }


# USER LOGIN WITH SUSPICIOUS ACTIVITY DETECTION

@router.post("/login")
def login(data: OAuth2PasswordRequestForm = Depends()):

    try:
        with engine.connect() as conn:
            result = conn.execute(
                text("""
                    SELECT id, email, password_hash, role
                    FROM users
                    WHERE email = :email
                """),
                {"email": data.username}
            ).mappings().first()
    except DBAPIError as exc:
        logger.error(
            "Login database request failed host=%s database=%s error_type=%s",
            engine.url.host,
            engine.url.database,
            type(exc.orig).__name__
        )
        raise HTTPException(
            503,
            (
                "Login is temporarily unavailable because the database "
                "cannot be reached"
            )
        ) from exc

    # FAILED LOGIN TRACKING

    if not result or not password_hash.verify(
        data.password,
        result["password_hash"]
    ):

        user_id = result["id"] if result else None

        log_auth_activity(
            user_id=user_id,
            action="LOGIN",
            details="Failed login attempt",
            status="failed"
        )

        detect_suspicious_login(user_id)

        raise HTTPException(
            401,
            "Invalid email or password"
        )

    # CREATE JWT TOKEN

    role = canonical_role(result["role"])
    token = create_token(
        result["email"],
        role
    )

    # SUCCESSFUL LOGIN TRACKING

    log_auth_activity(
        user_id=result["id"],
        action="LOGIN",
        details=f"{role} logged in successfully",
        status="success"
    )

    return {
        "access_token": token,
        "token_type": "bearer"
    }


# CURRENT USER AUTHENTICATION

def get_current_user(token: str = Depends(oauth2_scheme)):

    try:

        payload = jwt.decode(
            token,
            SECRET_KEY,
            algorithms=["HS256"]
        )

        email = payload.get("sub")

        if not email:
            raise HTTPException(
                401,
                "Invalid token"
            )

        with engine.connect() as conn:
            user = conn.execute(
                text("""
                    SELECT id, name, email, role
                    FROM users
                    WHERE email = :email
                """),
                {"email": email}
            ).mappings().first()

        if not user:
            raise HTTPException(
                401,
                "User not found"
            )

        user = dict(user)
        user["role"] = canonical_role(user["role"])

        if user["role"] not in USER_ROLES:
            raise HTTPException(
                403,
                "Invalid user role"
            )

        return user

    except jwt.ExpiredSignatureError:
        raise HTTPException(
            401,
            "Session expired. Please login again."
        )

    except jwt.InvalidTokenError:
        raise HTTPException(
            401,
            "Invalid or expired token"
        )


# ROLE-BASED ACCESS CONTROL

def require_roles(*allowed_roles):

    def role_checker(user=Depends(get_current_user)):

        if user["role"] not in allowed_roles:

            log_auth_activity(
                user_id=user["id"],
                action="UNAUTHORIZED_ROLE_ACCESS",
                details=f"Role {user['role']} tried to access a restricted feature",
                status="failed"
            )

            raise HTTPException(
                403,
                "You do not have permission to perform this action"
            )

        return user

    return role_checker


# GET CURRENT USER

@router.get("/me")
def get_me(user=Depends(get_current_user)):
    return user


# ADMIN ACCESS

@router.get("/admin")
def admin_only(
    user=Depends(require_roles("admin"))
):

    return {
        "message": "Welcome Admin",
        "role": user["role"],
        "permissions": [
            "view_all_users",
            "view_all_files",
            "manage_users",
            "manage_roles",
            "monitor_activity",
            "view_audit_logs",
            "manage_security"
        ]
    }


@router.get("/admin/users")
def admin_list_users(
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    user=Depends(require_roles("admin"))
):
    with engine.connect() as conn:
        total_users = conn.execute(
            text("SELECT COUNT(*) FROM users")
        ).scalar_one()

        users = conn.execute(
            text("""
                SELECT id, name, email, role
                FROM users
                ORDER BY id
                LIMIT :limit OFFSET :offset
            """),
            {"limit": limit, "offset": offset}
        ).mappings().all()

    accounts = [dict(account) for account in users]
    for account in accounts:
        account["role"] = canonical_role(account["role"])

    return {
        "total_users": total_users,
        "limit": limit,
        "offset": offset,
        "users": accounts
    }


@router.patch("/admin/users/{user_id}/role")
def admin_update_user_role(
    user_id: int,
    data: RoleUpdateRequest,
    user=Depends(require_roles("admin"))
):
    with engine.begin() as conn:
        # Serialize role changes so concurrent demotions cannot remove the
        # last administrator.
        conn.execute(text("LOCK TABLE users IN SHARE ROW EXCLUSIVE MODE"))

        target = conn.execute(
            text("""
                SELECT id, name, email, role
                FROM users
                WHERE id = :user_id
            """),
            {"user_id": user_id}
        ).mappings().first()

        if not target:
            raise HTTPException(404, "User not found")

        if target["role"] == data.role:
            return {
                "message": "User already has this role",
                "user": dict(target)
            }

        if target["role"] == "admin" and data.role != "admin":
            admin_count = conn.execute(
                text("SELECT COUNT(*) FROM users WHERE role = 'admin'")
            ).scalar_one()

            if admin_count <= 1:
                raise HTTPException(
                    409,
                    "The last active admin cannot be demoted"
                )

        updated = conn.execute(
            text("""
                UPDATE users
                SET role = :role
                WHERE id = :user_id
                RETURNING id, name, email, role
            """),
            {"user_id": user_id, "role": data.role}
        ).mappings().one()

    log_auth_activity(
        user_id=user["id"],
        action="USER_ROLE_CHANGE",
        details=(
            f"Changed role for user ID {user_id} "
            f"from {target['role']} to {data.role}"
        ),
        status="success"
    )

    return {
        "message": "User role updated successfully",
        "user": dict(updated)
    }
