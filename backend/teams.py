
import hashlib
import logging
import os
import secrets
import smtplib
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, EmailStr
from sqlalchemy import text

from auth import canonical_role, engine, get_current_user, require_roles
from notifications import create_notification

router = APIRouter(prefix="/teams", tags=["Teams"])
logger = logging.getLogger(__name__)


# REQUEST MODELS

class TeamCreate(BaseModel):
    name: str


class InvitationRequest(BaseModel):
    email: EmailStr


class InvitationAccept(BaseModel):
    invitation_id: int | None = None
    token: str | None = None


class InvitationReject(BaseModel):
    invitation_id: int


# EMAIL SENDING

def send_invitation_email(email, team_name):

    smtp_host = os.getenv("SMTP_HOST")
    smtp_port = os.getenv("SMTP_PORT")
    smtp_email = os.getenv("SMTP_EMAIL")
    smtp_password = os.getenv("SMTP_PASSWORD")

    frontend_url = os.getenv(
        "FRONTEND_URL",
        "http://localhost:5173"
    )

    invitation_link = frontend_url.rstrip("/")

    # Invitations remain available in the recipient's authenticated dashboard.
    if not all([smtp_host, smtp_port, smtp_email, smtp_password]):
        return False

    message = EmailMessage()
    message["Subject"] = f"Invitation to join {team_name}"
    message["From"] = smtp_email
    message["To"] = email

    message.set_content(
        f"""
Hello,

You have been invited to join the organization: {team_name}.

Please accept your invitation using this link:

{invitation_link}

This invitation expires in 48 hours.
After signing in, open Team Workspace & Invitations to accept or decline it.

TrustShare Team
"""
    )

    with smtplib.SMTP(smtp_host, int(smtp_port)) as server:
        server.starttls()
        server.login(smtp_email, smtp_password)
        server.send_message(message)

    return True


def utc_now_naive():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def invitation_select_sql():
    return """
        SELECT
            ti.id,
            ti.team_id,
            ti.email,
            ti.expires_at,
            ti.accepted,
            t.name AS team_name,
            t.owner_id
        FROM team_invitations ti
        JOIN teams t ON t.id = ti.team_id
    """


# CREATE ORGANIZATION

@router.post("/create")
def create_team(
    data: TeamCreate,
    user=Depends(require_roles("team"))
):

    with engine.begin() as conn:

        existing = conn.execute(
            text("""
                SELECT id FROM team_members
                WHERE user_id = :user_id
            """),
            {"user_id": user["id"]}
        ).first()

        if existing:
            raise HTTPException(
                400,
                "You already belong to an organization"
            )

        existing_owner = conn.execute(
            text("""
                SELECT id FROM teams
                WHERE owner_id = :user_id
            """),
            {"user_id": user["id"]}
        ).first()

        if existing_owner:
            raise HTTPException(
                400,
                "You have already created an organization"
            )

        team_id = conn.execute(
            text("""
                INSERT INTO teams (name, owner_id)
                VALUES (:name, :owner_id)
                RETURNING id
            """),
            {
                "name": data.name,
                "owner_id": user["id"]
            }
        ).scalar_one()

        conn.execute(
            text("""
                INSERT INTO team_members (team_id, user_id)
                VALUES (:team_id, :user_id)
            """),
            {
                "team_id": team_id,
                "user_id": user["id"]
            }
        )

    return {
        "message": "Organization created successfully",
        "team_id": team_id,
        "team_name": data.name
    }


# INVITE TEAM MEMBER

@router.post("/{team_id}/invite")
def invite_member(
    team_id: int,
    data: InvitationRequest,
    user=Depends(require_roles("team"))
):

    token = secrets.token_urlsafe(32)

    # Store invitation expiry as UTC-naive datetime.
    now_utc = utc_now_naive()
    expires_at = now_utc + timedelta(hours=48)

    with engine.begin() as conn:

        team = conn.execute(
            text("""
                SELECT id, name
                FROM teams
                WHERE id = :team_id
                AND owner_id = :owner_id
            """),
            {
                "team_id": team_id,
                "owner_id": user["id"]
            }
        ).mappings().first()

        if not team:
            raise HTTPException(
                403,
                "Only the organization owner can invite members"
            )

        member = conn.execute(
            text("""
                SELECT id, email, role
                FROM users
                WHERE LOWER(email) = LOWER(:email)
            """),
            {"email": data.email}
        ).mappings().first()

        if not member:
            raise HTTPException(
                404,
                "User must register before receiving an invitation"
            )

        member_role = canonical_role(member["role"])
        if member_role not in ("individual", "team"):
            raise HTTPException(
                400,
                "Only registered Individual or Team users can join an organization"
            )

        existing_membership = conn.execute(
            text("""
                SELECT id FROM team_members
                WHERE user_id = :user_id
            """),
            {"user_id": member["id"]}
        ).first()

        if existing_membership:
            raise HTTPException(
                400,
                "This user already belongs to an organization"
            )

        pending = conn.execute(
            text("""
                SELECT id
                FROM team_invitations
                WHERE LOWER(email) = LOWER(:email)
                AND accepted = FALSE
                AND expires_at > :now_utc
            """),
            {
                "email": data.email,
                "now_utc": now_utc
            }
        ).first()

        if pending:
            raise HTTPException(
                409,
                "A pending invitation already exists for this user"
            )

        conn.execute(
            text("""
                INSERT INTO team_invitations
                (team_id, email, token, expires_at)
                VALUES (
                    :team_id,
                    :email,
                    :token,
                    :expires_at
                )
            """),
            {
                "team_id": team_id,
                "email": data.email,
                "token": hashlib.sha256(
                    token.encode("utf-8")
                ).hexdigest(),
                "expires_at": expires_at
            }
        )

        create_notification(
            conn=conn,
            user_id=member["id"],
            actor_id=user["id"],
            message=(
                f'{user["name"]} invited you to join '
                f'"{team["name"]}".'
            ),
            notification_type="team_invitation"
        )

    try:
        email_sent = send_invitation_email(
            member["email"],
            team["name"]
        )
    except (OSError, smtplib.SMTPException, ValueError) as error:
        logger.error(
            "Team invitation email delivery failed team_id=%s error_type=%s",
            team_id,
            type(error).__name__
        )
        email_sent = False

    return {
        "message": (
            "Invitation created successfully"
            if email_sent
            else (
                "Invitation created. The recipient can view it after signing "
                "in, but email delivery is unavailable."
            )
        ),
        "email": member["email"],
        "email_sent": email_sent
    }


# VIEW PENDING INVITATIONS FOR THE CURRENT USER

@router.get("/invitations")
def get_my_invitations(
    user=Depends(require_roles("individual", "team"))
):
    now_utc = utc_now_naive()

    with engine.connect() as conn:
        invitations = conn.execute(
            text("""
                SELECT
                    ti.id AS invitation_id,
                    ti.team_id,
                    t.name AS team_name,
                    ti.expires_at
                FROM team_invitations ti
                JOIN teams t ON t.id = ti.team_id
                WHERE LOWER(ti.email) = LOWER(:email)
                AND ti.accepted = FALSE
                AND ti.expires_at > :now_utc
                AND NOT EXISTS (
                    SELECT 1
                    FROM team_members tm
                    WHERE tm.user_id = :user_id
                )
                ORDER BY ti.expires_at, ti.id
            """),
            {
                "email": user["email"],
                "user_id": user["id"],
                "now_utc": now_utc
            }
        ).mappings().all()

    return [dict(invitation) for invitation in invitations]


# ACCEPT INVITATION

@router.post("/accept-invitation")
def accept_invitation(
    data: InvitationAccept,
    user=Depends(require_roles("individual", "team"))
):
    has_invitation_id = data.invitation_id is not None
    has_token = bool(data.token)
    if has_invitation_id == has_token:
        raise HTTPException(
            400,
            "Provide exactly one invitation ID or invitation token"
        )

    with engine.begin() as conn:
        if has_invitation_id:
            invitation = conn.execute(
                text(
                    invitation_select_sql()
                    + """
                    WHERE ti.id = :invitation_id
                    AND LOWER(ti.email) = LOWER(:email)
                    FOR UPDATE OF ti
                    """
                ),
                {
                    "invitation_id": data.invitation_id,
                    "email": user["email"]
                }
            ).mappings().first()
        else:
            token_hash = hashlib.sha256(
                data.token.encode("utf-8")
            ).hexdigest()
            invitation = conn.execute(
                text(
                    invitation_select_sql()
                    + """
                    WHERE ti.token IN (:token_hash, :legacy_token)
                    FOR UPDATE OF ti
                    """
                ),
                {
                    "token_hash": token_hash,
                    "legacy_token": data.token
                }
            ).mappings().first()

        if not invitation:
            raise HTTPException(
                404,
                "Invalid invitation"
            )

        if invitation["accepted"]:
            raise HTTPException(
                400,
                "Invitation has already been accepted"
            )

        if invitation["expires_at"] <= utc_now_naive():
            raise HTTPException(
                400,
                "Invitation has expired"
            )

        if invitation["email"].lower() != user["email"].lower():
            raise HTTPException(
                403,
                "This invitation belongs to another email address"
            )

        existing = conn.execute(
            text("""
                SELECT id FROM team_members
                WHERE user_id = :user_id
            """),
            {"user_id": user["id"]}
        ).first()

        if existing:
            raise HTTPException(
                400,
                "You already belong to an organization"
            )

        conn.execute(
            text("""
                INSERT INTO team_members (team_id, user_id)
                VALUES (:team_id, :user_id)
            """),
            {
                "team_id": invitation["team_id"],
                "user_id": user["id"]
            }
        )

        conn.execute(
            text("""
                UPDATE team_invitations
                SET accepted = TRUE
                WHERE id = :id
            """),
            {"id": invitation["id"]}
        )

        create_notification(
            conn=conn,
            user_id=invitation["owner_id"],
            actor_id=user["id"],
            message=(
                f'{user["name"]} accepted the invitation to join '
                f'"{invitation["team_name"]}".'
            ),
            notification_type="team_invitation_accepted"
        )

    return {
        "message": "You successfully joined the organization"
    }


# DECLINE INVITATION

@router.post("/reject-invitation")
def reject_invitation(
    data: InvitationReject,
    user=Depends(require_roles("individual", "team"))
):
    with engine.begin() as conn:
        invitation = conn.execute(
            text(
                invitation_select_sql()
                + """
                WHERE ti.id = :invitation_id
                AND LOWER(ti.email) = LOWER(:email)
                FOR UPDATE OF ti
                """
            ),
            {
                "invitation_id": data.invitation_id,
                "email": user["email"]
            }
        ).mappings().first()

        if not invitation:
            raise HTTPException(404, "Pending invitation not found")

        if invitation["accepted"]:
            raise HTTPException(409, "Invitation has already been accepted")

        if invitation["expires_at"] <= utc_now_naive():
            raise HTTPException(400, "Invitation has expired")

        conn.execute(
            text("""
                DELETE FROM team_invitations
                WHERE id = :invitation_id
            """),
            {"invitation_id": data.invitation_id}
        )

        create_notification(
            conn=conn,
            user_id=invitation["owner_id"],
            actor_id=user["id"],
            message=(
                f'{user["name"]} declined the invitation to join '
                f'"{invitation["team_name"]}".'
            ),
            notification_type="team_invitation_rejected"
        )

    return {"message": "Invitation declined"}


# VIEW MY ORGANIZATION

@router.get("/my-team")
def my_team(user=Depends(require_roles("team", "individual"))):

    with engine.connect() as conn:

        result = conn.execute(
            text("""
                SELECT
                    t.id,
                    t.name,
                    t.owner_id,
                    t.created_at
                FROM teams t
                JOIN team_members tm ON tm.team_id = t.id
                WHERE tm.user_id = :user_id
            """),
            {"user_id": user["id"]}
        ).mappings().first()

    if not result:
        return {"message": "You are not part of any organization"}

    return dict(result)


# VIEW ORGANIZATION MEMBERS

@router.get("/{team_id}/members")
def get_team_members(
    team_id: int,
    user=Depends(require_roles("team", "individual", "admin"))
):

    with engine.connect() as conn:

        if user["role"] == "admin":
            allowed = True
        else:
            allowed = conn.execute(
                text("""
                    SELECT id FROM team_members
                    WHERE team_id = :team_id
                    AND user_id = :user_id
                """),
                {
                    "team_id": team_id,
                    "user_id": user["id"]
                }
            ).first() is not None

        if not allowed:
            raise HTTPException(
                403,
                "You cannot view this organization's members"
            )

        members = conn.execute(
            text("""
                SELECT u.id, u.name, u.email, u.role
                FROM team_members tm
                JOIN users u ON u.id = tm.user_id
                WHERE tm.team_id = :team_id
                ORDER BY u.name
            """),
            {"team_id": team_id}
        ).mappings().all()

    return [dict(member) for member in members]


# ADMIN: VIEW ALL ORGANIZATIONS

@router.get("/admin/all")
def get_all_teams(
    user=Depends(require_roles("admin"))
):

    with engine.connect() as conn:

        teams = conn.execute(
            text("""
                SELECT
                    t.id,
                    t.name,
                    t.owner_id,
                    u.name AS owner_name,
                    u.email AS owner_email,
                    t.created_at,
                    COUNT(tm.user_id) AS member_count
                FROM teams t
                JOIN users u ON u.id = t.owner_id
                LEFT JOIN team_members tm ON tm.team_id = t.id
                GROUP BY t.id, u.name, u.email
                ORDER BY t.created_at DESC
            """)
        ).mappings().all()

    return [dict(team) for team in teams]
