
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from sqlalchemy import func, text

from database import get_db

from models import (
    User,
    Role,
    UserRole,
    Organization,
    OrganizationMembership,
    ActivityLog,
    SecurityEvent
)

from schemas import (
    UserRegister,
    UserLogin,
    UserResponse,
    TokenResponse
)

from security import (
    hash_password,
    verify_password,
    create_access_token
)

from dependencies import get_current_user
from notification_service import create_notification


router = APIRouter(
    prefix="/api/auth",
    tags=["Authentication"]
)


FAILED_LOGIN_LIMIT = 5
FAILED_LOGIN_WINDOW_MINUTES = 10


# --------------------------------------------------
# USER REGISTRATION
# --------------------------------------------------

@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED
)
def register_user(
    data: UserRegister,
    db: Session = Depends(get_db)
):

    normalized_email = data.email.strip().lower()

    existing_user = db.query(User).filter(
        func.lower(User.email) == normalized_email
    ).first()

    if existing_user:
        raise HTTPException(
            status_code=409,
            detail="An account with this email already exists"
        )

    role_names = [
        "File Owner",
        data.account_type
    ]

    try:
        assigned_roles = []

        for role_name in role_names:
            role = db.query(Role).filter(
                Role.name == role_name
            ).first()

            if not role:
                role = Role(name=role_name)
                db.add(role)
                db.flush()

            assigned_roles.append(role)

        new_user = User(
            name=data.name.strip(),
            email=normalized_email,
            password_hash=hash_password(data.password),
            is_active=True
        )

        db.add(new_user)
        db.flush()

        for role in assigned_roles:
            db.add(
                UserRole(
                    user_id=new_user.id,
                    role_id=role.id
                )
            )

        # ------------------------------------------
        # CREATE ORGANIZATION IF REQUIRED
        # ------------------------------------------

        if data.account_type == "Organization User":

            organization = Organization(
                name=data.organization_name,
                created_by=new_user.id
            )

            db.add(organization)
            db.flush()

            # Registering user becomes the first
            # administrator of the organization.
            membership = OrganizationMembership(
                organization_id=organization.id,
                user_id=new_user.id,
                role="Organization Admin",
                status="active"
            )

            db.add(membership)

        # Commit user, roles, organization and
        # membership together.
        db.commit()
        db.refresh(new_user)

        return new_user

    except IntegrityError:
        db.rollback()

        raise HTTPException(
            status_code=409,
            detail="Registration could not be completed because of a database conflict."
        )

    except Exception as error:
        db.rollback()

        print("Registration error:", error)

        raise HTTPException(
            status_code=500,
            detail="Account registration failed. Please try again."
        )


# --------------------------------------------------
# USER LOGIN
# --------------------------------------------------

@router.post(
    "/login",
    response_model=TokenResponse
)
def login_user(
    data: UserLogin,
    db: Session = Depends(get_db)
):

    normalized_email = data.email.strip().lower()

    user = db.query(User).filter(
        func.lower(User.email) == normalized_email
    ).first()

    if not user or not verify_password(
        data.password,
        user.password_hash
    ):

        try:
            failed_event = SecurityEvent(
                user_id=user.id if user else None,
                event_type="failed_login",
                attempted_email=data.email,
                description="Unsuccessful login attempt"
            )

            db.add(failed_event)
            db.flush()

            window_start = (
                func.now()
                - text(
                    f"INTERVAL '{FAILED_LOGIN_WINDOW_MINUTES} minutes'"
                )
            )

            failed_count = db.query(
                func.count(SecurityEvent.id)
            ).filter(
                SecurityEvent.event_type == "failed_login",
                func.lower(
                    SecurityEvent.attempted_email
                ) == normalized_email,
                SecurityEvent.created_at >= window_start
            ).scalar()

            if failed_count == FAILED_LOGIN_LIMIT:

                suspicious_event = SecurityEvent(
                    user_id=user.id if user else None,
                    event_type="suspicious_login_activity",
                    attempted_email=data.email,
                    description=(
                        f"{FAILED_LOGIN_LIMIT} failed login attempts "
                        f"detected within "
                        f"{FAILED_LOGIN_WINDOW_MINUTES} minutes"
                    )
                )

                db.add(suspicious_event)
                db.flush()

                admins = (
                    db.query(User)
                    .join(User.roles)
                    .filter(Role.name == "Administrator")
                    .all()
                )

                for admin in admins:
                    create_notification(
                        db=db,
                        user_id=admin.id,
                        title="Suspicious login activity",
                        message=(
                            f"{FAILED_LOGIN_LIMIT} failed login attempts "
                            f"detected for {data.email} within "
                            f"{FAILED_LOGIN_WINDOW_MINUTES} minutes."
                        ),
                        notification_type="security",
                        reference_type="security_event",
                        reference_id=suspicious_event.id,
                        dedupe_key=(
                            f"suspicious_login_{suspicious_event.id}"
                            f"_admin_{admin.id}"
                        )
                    )

            db.commit()

        except Exception as error:
            db.rollback()

            print(
                "Warning: Failed login monitoring could not be recorded:",
                error
            )

        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
            headers={"WWW-Authenticate": "Bearer"}
        )

    if not user.is_active:

        try:
            db.add(
                SecurityEvent(
                    user_id=user.id,
                    event_type="inactive_account_login",
                    attempted_email=data.email,
                    description=(
                        "Login attempted on an inactive account"
                    )
                )
            )

            db.commit()

        except Exception as error:
            db.rollback()
            print(
                "Warning: Inactive account attempt could not be recorded:",
                error
            )

        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account is inactive"
        )

    role_names = [
        role.name for role in user.roles
    ]

    try:
        activity = ActivityLog(
            user_id=user.id,
            action="login",
            description=(
                f"User logged in successfully: {user.email}"
            )
        )

        db.add(activity)
        db.commit()

    except Exception as error:
        db.rollback()
        print(
            "Warning: Login activity could not be recorded:",
            error
        )

    token = create_access_token(
        user_id=user.id,
        roles=role_names
    )

    return {
        "access_token": token,
        "token_type": "bearer"
    }


# --------------------------------------------------
# CURRENT USER PROFILE
# --------------------------------------------------

@router.get(
    "/me",
    response_model=UserResponse
)
def get_my_profile(
    current_user: User = Depends(get_current_user)
):
    return current_user
