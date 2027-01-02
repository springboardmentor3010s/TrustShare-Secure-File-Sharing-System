import hashlib
import os
import secrets
from datetime import timedelta

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request, status
from fastapi.responses import Response
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from audit import record_audit_event
from database import SessionLocal, audit_collection
from mail_service import EmailDeliveryError, send_email
from models import (
    FileModel,
    Organization,
    OrganizationInvitation,
    OrganizationFolder,
    OrganizationFolderFile,
    OrganizationFolderTeam,
    OrganizationMember,
    Team,
    TeamFileShare,
    TeamMember,
    User,
)
from access_control import is_expired, utc_now
from routers.auth import get_current_user
from routers.files import download_db_file, inline_preview_response
from schemas import (
    OrganizationCreate,
    OrganizationMemberCreate,
    OrganizationMemberUpdate,
    TeamCreate,
    TeamMemberCreate,
    TeamShareCreate,
    TeamSharePermissionUpdate,
    FolderTeamPermissionCreate,
    OrganizationInvitationAccept,
)
from user_notifications import notify_file_download

router = APIRouter(prefix="/organizations", tags=["Organizations"])
FRONTEND_BASE_URL = os.getenv("FRONTEND_BASE_URL", "http://localhost:3000").rstrip("/")


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _notify_download(
    db: Session,
    db_file: FileModel,
    downloader: User,
    background_tasks: BackgroundTasks | None,
) -> None:
    if background_tasks is None:
        return
    owner = downloader if db_file.owner_id == downloader.id else db.query(User).filter(
        User.id == db_file.owner_id,
        User.is_active.is_(True),
    ).first()
    notify_file_download(
        file_id=db_file.id,
        filename=db_file.filename,
        owner_user_id=db_file.owner_id,
        owner_email=owner.email if owner is not None else None,
        downloader_user_id=downloader.id,
        downloader_email=downloader.email,
        background_tasks=background_tasks,
    )


def _organization(db: Session, organization_id: int) -> Organization:
    organization = db.query(Organization).filter(
        Organization.id == organization_id
    ).first()
    if organization is None:
        raise HTTPException(status_code=404, detail="Organization not found")
    return organization


def _can_manage_org(db: Session, organization: Organization, user: User) -> bool:
    if user.role == "admin":
        return False
    if organization.owner_id == user.id:
        return True
    member = db.query(OrganizationMember).filter(
        OrganizationMember.organization_id == organization.id,
        OrganizationMember.user_id == user.id,
        OrganizationMember.role == "admin",
    ).first()
    return member is not None


def _require_org_member(db: Session, organization: Organization, user: User):
    if user.role == "admin":
        raise HTTPException(status_code=403, detail="Administrators cannot access organization resources")
    if organization.owner_id == user.id:
        return
    if db.query(OrganizationMember).filter(
        OrganizationMember.organization_id == organization.id,
        OrganizationMember.user_id == user.id,
    ).first() is None:
        raise HTTPException(status_code=404, detail="Organization not found")


def _team(db: Session, organization_id: int, team_id: int) -> Team:
    team = db.query(Team).filter(
        Team.id == team_id,
        Team.organization_id == organization_id,
    ).first()
    if team is None:
        raise HTTPException(status_code=404, detail="Team not found")
    return team


def _can_manage_team(db: Session, organization: Organization, team: Team, user: User) -> bool:
    if user.role == "admin":
        return False
    if _can_manage_org(db, organization, user):
        return True
    member = db.query(TeamMember).filter(
        TeamMember.team_id == team.id,
        TeamMember.user_id == user.id,
        TeamMember.role == "lead",
    ).first()
    return member is not None


def _folder_permissions(db: Session, folder_id: int, user_id: int) -> set[str]:
    permissions = db.query(OrganizationFolderTeam.permission).join(
        TeamMember,
        TeamMember.team_id == OrganizationFolderTeam.team_id,
    ).filter(
        OrganizationFolderTeam.folder_id == folder_id,
        TeamMember.user_id == user_id,
    ).all()
    return {permission[0] for permission in permissions}


def _record_org_activity(
    action: str,
    organization: Organization,
    user: User,
    details: dict | None = None,
) -> None:
    record_audit_event(
        action,
        user_id=user.id,
        user_email=user.email,
        details={"organization_id": organization.id, **(details or {})},
    )


@router.post("", status_code=status.HTTP_201_CREATED)
def create_profile(
    profile: OrganizationCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    request: Request = None,
):
    if current_user.role != "organization":
        raise HTTPException(status_code=403, detail="Organization role required")
    if not profile.name.strip():
        raise HTTPException(status_code=400, detail="Organization name cannot be blank")
    existing = db.query(Organization).filter(
        Organization.owner_id == current_user.id
    ).first()
    if existing:
        raise HTTPException(status_code=409, detail="Organization profile already exists")
    organization = Organization(
        name=profile.name.strip(),
        description=profile.description,
        contact_email=str(profile.contact_email) if profile.contact_email else None,
        contact_phone=profile.contact_phone,
        address=profile.address,
        owner_id=current_user.id,
    )
    db.add(organization)
    db.commit()
    db.refresh(organization)
    record_audit_event(
        "ORGANIZATION_PROFILE_CREATED",
        user_id=current_user.id,
        user_email=current_user.email,
        details={"organization_id": organization.id, "organization_name": organization.name},
        request=request,
    )
    return {
        "id": organization.id,
        "name": organization.name,
        "description": organization.description,
        "contact_email": organization.contact_email,
        "contact_phone": organization.contact_phone,
        "address": organization.address,
    }


@router.get("/me")
def get_my_profile(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if current_user.role != "organization":
        raise HTTPException(status_code=403, detail="Organization role required")
    organization = db.query(Organization).filter(
        Organization.owner_id == current_user.id
    ).first()
    if organization is None:
        raise HTTPException(status_code=404, detail="Organization profile not found")
    return {
        "id": organization.id,
        "name": organization.name,
        "description": organization.description,
        "owner_id": organization.owner_id,
        "contact_email": organization.contact_email,
        "contact_phone": organization.contact_phone,
        "address": organization.address,
    }


@router.get("/memberships")
def list_my_organization_memberships(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if current_user.role == "admin":
        raise HTTPException(status_code=403, detail="Administrators cannot access organization resources")
    rows = db.query(Organization, OrganizationMember).outerjoin(
        OrganizationMember,
        OrganizationMember.organization_id == Organization.id,
    ).filter(
        or_(
            Organization.owner_id == current_user.id,
            OrganizationMember.user_id == current_user.id,
        )
    ).order_by(Organization.name).all()
    return [
        {
            "id": organization.id,
            "name": organization.name,
            "description": organization.description,
            "owner_id": organization.owner_id,
            "contact_email": organization.contact_email,
            "contact_phone": organization.contact_phone,
            "address": organization.address,
            "membership_role": (
                "owner" if organization.owner_id == current_user.id
                else membership.role
            ),
        }
        for organization, membership in rows
    ]


@router.post("/invitations/accept")
def accept_organization_invitation(
    invitation_data: OrganizationInvitationAccept,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    token_hash = hashlib.sha256(invitation_data.token.encode("utf-8")).hexdigest()
    invitation = db.query(OrganizationInvitation).filter(
        OrganizationInvitation.token_hash == token_hash,
        OrganizationInvitation.accepted_at.is_(None),
        OrganizationInvitation.revoked_at.is_(None),
    ).first()
    if invitation is None or is_expired(invitation.expires_at):
        raise HTTPException(status_code=404, detail="Invitation is invalid or expired")
    if invitation.email.lower() != current_user.email.lower():
        raise HTTPException(status_code=403, detail="Invitation was sent to another account")
    existing = db.query(OrganizationMember).filter(
        OrganizationMember.organization_id == invitation.organization_id,
        OrganizationMember.user_id == current_user.id,
    ).first()
    if existing is None:
        db.add(OrganizationMember(
            organization_id=invitation.organization_id,
            user_id=current_user.id,
            role=invitation.role,
        ))
    else:
        existing.role = invitation.role
    invitation.accepted_at = utc_now()
    db.commit()
    organization = _organization(db, invitation.organization_id)
    _record_org_activity(
        "ORGANIZATION_INVITATION_ACCEPTED",
        organization,
        current_user,
        {"invitation_id": invitation.id},
    )
    return {"organization_id": organization.id, "organization_name": organization.name}


@router.get("/{organization_id}")
def get_profile(
    organization_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    organization = _organization(db, organization_id)
    _require_org_member(db, organization, current_user)
    return {
        "id": organization.id,
        "name": organization.name,
        "description": organization.description,
        "owner_id": organization.owner_id,
        "contact_email": organization.contact_email,
        "contact_phone": organization.contact_phone,
        "address": organization.address,
    }


@router.patch("/{organization_id}")
def update_profile(
    organization_id: int,
    profile: OrganizationCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    organization = _organization(db, organization_id)
    if not _can_manage_org(db, organization, current_user):
        raise HTTPException(status_code=403, detail="Organization management permission required")
    if not profile.name.strip():
        raise HTTPException(status_code=400, detail="Organization name cannot be blank")
    organization.name = profile.name.strip()
    organization.description = profile.description
    organization.contact_email = str(profile.contact_email) if profile.contact_email else None
    organization.contact_phone = profile.contact_phone
    organization.address = profile.address
    db.commit()
    db.refresh(organization)
    _record_org_activity("ORGANIZATION_PROFILE_UPDATED", organization, current_user, {"organization_name": organization.name})
    return {
        "id": organization.id,
        "name": organization.name,
        "description": organization.description,
        "contact_email": organization.contact_email,
        "contact_phone": organization.contact_phone,
        "address": organization.address,
        "owner_id": organization.owner_id,
    }


@router.get("/{organization_id}/members")
def list_members(
    organization_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    organization = _organization(db, organization_id)
    _require_org_member(db, organization, current_user)
    rows = db.query(OrganizationMember, User).join(
        User, User.id == OrganizationMember.user_id
    ).filter(OrganizationMember.organization_id == organization_id).all()
    return [
        {"id": member.user_id, "email": user.email, "role": member.role, "is_active": user.is_active}
        for member, user in rows
    ]


@router.get("/{organization_id}/invitations")
def list_organization_invitations(
    organization_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    organization = _organization(db, organization_id)
    if not _can_manage_org(db, organization, current_user):
        raise HTTPException(status_code=403, detail="Organization management permission required")
    now = utc_now()
    invitations = db.query(OrganizationInvitation).filter(
        OrganizationInvitation.organization_id == organization_id,
        OrganizationInvitation.accepted_at.is_(None),
        OrganizationInvitation.revoked_at.is_(None),
        OrganizationInvitation.expires_at > now,
    ).order_by(OrganizationInvitation.created_at.desc()).all()
    return [
        {
            "id": invitation.id,
            "email": invitation.email,
            "role": invitation.role,
            "expires_at": invitation.expires_at,
            "created_at": invitation.created_at,
        }
        for invitation in invitations
    ]


@router.delete(
    "/{organization_id}/invitations/{invitation_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def revoke_organization_invitation(
    organization_id: int,
    invitation_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    organization = _organization(db, organization_id)
    if not _can_manage_org(db, organization, current_user):
        raise HTTPException(status_code=403, detail="Organization management permission required")
    invitation = db.query(OrganizationInvitation).filter(
        OrganizationInvitation.id == invitation_id,
        OrganizationInvitation.organization_id == organization_id,
        OrganizationInvitation.accepted_at.is_(None),
        OrganizationInvitation.revoked_at.is_(None),
    ).first()
    if invitation is None:
        raise HTTPException(status_code=404, detail="Organization invitation not found")
    invitation.revoked_at = utc_now()
    db.commit()
    _record_org_activity(
        "ORGANIZATION_INVITATION_REVOKED",
        organization,
        current_user,
        {"invitation_id": invitation.id, "invited_email": invitation.email},
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{organization_id}/members", status_code=status.HTTP_201_CREATED)
def add_member(
    organization_id: int,
    member_data: OrganizationMemberCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    organization = _organization(db, organization_id)
    if not _can_manage_org(db, organization, current_user):
        raise HTTPException(status_code=403, detail="Organization management permission required")
    email = str(member_data.email).lower()
    user = db.query(User).filter(func.lower(User.email) == email).first()
    if user is None:
        raw_token = secrets.token_urlsafe(32)
        db.query(OrganizationInvitation).filter(
            OrganizationInvitation.organization_id == organization_id,
            OrganizationInvitation.email == email,
            OrganizationInvitation.accepted_at.is_(None),
            OrganizationInvitation.revoked_at.is_(None),
        ).update(
            {OrganizationInvitation.revoked_at: utc_now()},
            synchronize_session=False,
        )
        invitation = OrganizationInvitation(
            organization_id=organization_id,
            email=email,
            role=member_data.role,
            token_hash=hashlib.sha256(raw_token.encode("utf-8")).hexdigest(),
            invited_by_id=current_user.id,
            expires_at=utc_now() + timedelta(days=7),
        )
        db.add(invitation)
        try:
            send_email(
                str(member_data.email),
                f"Invitation to join {organization.name}",
                (
                    f"{current_user.email} invited you to join {organization.name} "
                    f"on TrustShare. Sign in or create an account within 7 days, "
                    f"then accept this invitation: "
                    f"{FRONTEND_BASE_URL}/user/login?invitation_token={raw_token}"
                ),
            )
            db.commit()
            db.refresh(invitation)
        except EmailDeliveryError as exc:
            db.rollback()
            raise HTTPException(status_code=503, detail="Organization invitation email could not be sent") from exc
        except SQLAlchemyError as exc:
            db.rollback()
            raise HTTPException(status_code=500, detail="Could not create organization invitation") from exc
        _record_org_activity(
            "ORGANIZATION_INVITATION_SENT",
            organization,
            current_user,
            {"invitation_id": invitation.id, "invited_email": invitation.email, "role": invitation.role},
        )
        return {"invitation_sent": True, "email": invitation.email, "expires_at": invitation.expires_at}
    if not user.is_active:
        raise HTTPException(status_code=409, detail="This account is suspended and cannot accept invitations")
    existing = db.query(OrganizationMember).filter(
        OrganizationMember.organization_id == organization_id,
        OrganizationMember.user_id == user.id,
    ).first()
    if existing:
        existing.role = member_data.role
    else:
        db.add(OrganizationMember(organization_id=organization_id, user_id=user.id, role=member_data.role))
    db.commit()
    _record_org_activity("ORGANIZATION_MEMBER_ADDED", organization, current_user, {"member_id": user.id, "member_email": user.email, "role": member_data.role})
    return {"id": user.id, "email": user.email, "role": member_data.role}


@router.patch("/{organization_id}/members/{user_id}")
def update_member_role(
    organization_id: int,
    user_id: int,
    role_data: OrganizationMemberUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    organization = _organization(db, organization_id)
    if not _can_manage_org(db, organization, current_user):
        raise HTTPException(status_code=403, detail="Organization management permission required")
    if organization.owner_id == user_id:
        raise HTTPException(status_code=400, detail="Organization owner role cannot be changed")
    member = db.query(OrganizationMember).filter(
        OrganizationMember.organization_id == organization_id,
        OrganizationMember.user_id == user_id,
    ).first()
    if member is None:
        raise HTTPException(status_code=404, detail="Organization member not found")
    member.role = role_data.role
    db.commit()
    db.refresh(member)
    _record_org_activity("ORGANIZATION_MEMBER_ROLE_UPDATED", organization, current_user, {"member_id": user_id, "role": member.role})
    return {"id": member.user_id, "role": member.role}


@router.delete("/{organization_id}/members/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_member(
    organization_id: int,
    user_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    organization = _organization(db, organization_id)
    if not _can_manage_org(db, organization, current_user):
        raise HTTPException(status_code=403, detail="Organization management permission required")
    if organization.owner_id == user_id:
        raise HTTPException(status_code=400, detail="Organization owner cannot be removed")
    db.query(OrganizationMember).filter(
        OrganizationMember.organization_id == organization_id,
        OrganizationMember.user_id == user_id,
    ).delete(synchronize_session=False)
    organization_team_ids = db.query(Team.id).filter(
        Team.organization_id == organization_id
    )
    db.query(TeamMember).filter(
        TeamMember.team_id.in_(organization_team_ids),
        TeamMember.user_id == user_id,
    ).delete(synchronize_session=False)
    db.commit()
    _record_org_activity("ORGANIZATION_MEMBER_REMOVED", organization, current_user, {"member_id": user_id})
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{organization_id}/teams")
def list_teams(
    organization_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    organization = _organization(db, organization_id)
    _require_org_member(db, organization, current_user)
    teams_query = db.query(Team).filter(Team.organization_id == organization_id)
    if not _can_manage_org(db, organization, current_user):
        teams_query = teams_query.join(
            TeamMember,
            TeamMember.team_id == Team.id,
        ).filter(TeamMember.user_id == current_user.id)
    teams = teams_query.order_by(Team.created_at.desc()).all()
    return [{"id": team.id, "name": team.name, "description": team.description, "created_at": team.created_at} for team in teams]


@router.post("/{organization_id}/teams", status_code=status.HTTP_201_CREATED)
def create_team(
    organization_id: int,
    team_data: TeamCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    organization = _organization(db, organization_id)
    if not _can_manage_org(db, organization, current_user):
        raise HTTPException(status_code=403, detail="Organization management permission required")
    existing = db.query(Team).filter(Team.organization_id == organization_id, Team.name == team_data.name.strip()).first()
    if existing:
        raise HTTPException(status_code=409, detail="Team already exists")
    team = Team(organization_id=organization_id, name=team_data.name.strip(), description=team_data.description)
    db.add(team)
    db.commit()
    db.refresh(team)
    _record_org_activity("ORGANIZATION_TEAM_CREATED", organization, current_user, {"team_id": team.id, "team_name": team.name})
    return {"id": team.id, "name": team.name, "description": team.description}


@router.patch("/{organization_id}/teams/{team_id}")
def update_team(
    organization_id: int,
    team_id: int,
    team_data: TeamCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    organization = _organization(db, organization_id)
    if not _can_manage_org(db, organization, current_user):
        raise HTTPException(status_code=403, detail="Organization management permission required")
    team = _team(db, organization_id, team_id)
    duplicate = db.query(Team).filter(
        Team.organization_id == organization_id,
        Team.name == team_data.name.strip(),
        Team.id != team_id,
    ).first()
    if duplicate:
        raise HTTPException(status_code=409, detail="Team already exists")
    team.name = team_data.name.strip()
    team.description = team_data.description
    db.commit()
    _record_org_activity(
        "ORGANIZATION_TEAM_UPDATED",
        organization,
        current_user,
        {"team_id": team.id, "team_name": team.name},
    )
    return {"id": team.id, "name": team.name, "description": team.description}


@router.delete("/{organization_id}/teams/{team_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_team(
    organization_id: int,
    team_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    organization = _organization(db, organization_id)
    if not _can_manage_org(db, organization, current_user):
        raise HTTPException(status_code=403, detail="Organization management permission required")
    team = _team(db, organization_id, team_id)
    team_name = team.name
    db.query(TeamFileShare).filter(TeamFileShare.team_id == team_id).delete(synchronize_session=False)
    db.query(TeamMember).filter(TeamMember.team_id == team_id).delete(synchronize_session=False)
    db.query(OrganizationFolderTeam).filter(OrganizationFolderTeam.team_id == team_id).delete(synchronize_session=False)
    db.delete(team)
    db.commit()
    _record_org_activity(
        "ORGANIZATION_TEAM_DELETED",
        organization,
        current_user,
        {"team_id": team_id, "team_name": team_name},
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{organization_id}/teams/{team_id}/members")
def list_team_members(
    organization_id: int,
    team_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    organization = _organization(db, organization_id)
    _require_org_member(db, organization, current_user)
    team = _team(db, organization_id, team_id)
    _require_team_member(db, team, current_user)
    rows = db.query(TeamMember, User).join(User, User.id == TeamMember.user_id).filter(TeamMember.team_id == team.id).all()
    return [{"id": member.user_id, "email": user.email, "role": member.role} for member, user in rows]


@router.post("/{organization_id}/teams/{team_id}/members", status_code=status.HTTP_201_CREATED)
def add_team_member(
    organization_id: int,
    team_id: int,
    member_data: TeamMemberCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    organization = _organization(db, organization_id)
    team = _team(db, organization_id, team_id)
    _require_org_member(db, organization, current_user)
    can_manage_org = _can_manage_org(db, organization, current_user)
    if not can_manage_org and not _can_manage_team(db, organization, team, current_user):
        raise HTTPException(status_code=403, detail="Team management permission required")
    if not can_manage_org and member_data.role != "member":
        raise HTTPException(status_code=403, detail="Only organization managers can assign team leads")
    user = db.query(User).filter(User.email == str(member_data.email).lower(), User.is_active.is_(True)).first()
    if user is None:
        raise HTTPException(status_code=404, detail="Active member not found")
    if db.query(OrganizationMember).filter(OrganizationMember.organization_id == organization_id, OrganizationMember.user_id == user.id).first() is None and organization.owner_id != user.id:
        raise HTTPException(status_code=400, detail="User is not an organization member")
    existing = db.query(TeamMember).filter(TeamMember.team_id == team.id, TeamMember.user_id == user.id).first()
    if existing:
        if not can_manage_org:
            raise HTTPException(status_code=409, detail="Team member already exists")
        existing.role = member_data.role
    else:
        db.add(TeamMember(team_id=team.id, user_id=user.id, role=member_data.role))
    db.commit()
    _record_org_activity("ORGANIZATION_TEAM_MEMBER_ASSIGNED", organization, current_user, {"team_id": team.id, "member_id": user.id, "role": member_data.role})
    return {"id": user.id, "email": user.email, "role": member_data.role}


@router.delete("/{organization_id}/teams/{team_id}/members/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_team_member(
    organization_id: int,
    team_id: int,
    user_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    organization = _organization(db, organization_id)
    team = _team(db, organization_id, team_id)
    _require_org_member(db, organization, current_user)
    can_manage_org = _can_manage_org(db, organization, current_user)
    if not can_manage_org and not _can_manage_team(db, organization, team, current_user):
        raise HTTPException(status_code=403, detail="Team management permission required")
    target_membership = db.query(TeamMember).filter(
        TeamMember.team_id == team.id,
        TeamMember.user_id == user_id,
    ).first()
    if not can_manage_org and target_membership is not None and target_membership.role != "member":
        raise HTTPException(status_code=403, detail="Only organization managers can remove team leads")
    db.query(TeamMember).filter(TeamMember.team_id == team.id, TeamMember.user_id == user_id).delete(synchronize_session=False)
    db.commit()
    _record_org_activity("ORGANIZATION_TEAM_MEMBER_REMOVED", organization, current_user, {"team_id": team.id, "member_id": user_id})
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def _require_team_member(db: Session, team: Team, user: User):
    organization = db.query(Organization).filter(Organization.id == team.organization_id).first()
    if organization and _can_manage_org(db, organization, user):
        return
    if db.query(TeamMember).filter(TeamMember.team_id == team.id, TeamMember.user_id == user.id).first() is None:
        raise HTTPException(status_code=404, detail="Team not found")


@router.post("/{organization_id}/teams/{team_id}/files/{file_id}", status_code=status.HTTP_201_CREATED)
def share_file_with_team(
    organization_id: int,
    team_id: int,
    file_id: int,
    share_data: TeamShareCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    organization = _organization(db, organization_id)
    team = _team(db, organization_id, team_id)
    _require_org_member(db, organization, current_user)
    if not _can_manage_team(db, organization, team, current_user):
        raise HTTPException(status_code=403, detail="Team management permission required")
    db_file = db.query(FileModel).filter(FileModel.id == file_id).first()
    if db_file is None:
        raise HTTPException(status_code=404, detail="File not found")
    if db_file.owner_id != current_user.id:
        raise HTTPException(status_code=404, detail="File not found")
    now = utc_now()
    share = db.query(TeamFileShare).filter(TeamFileShare.team_id == team.id, TeamFileShare.file_id == file_id).first()
    expires_at = now + timedelta(hours=share_data.expires_in_hours)
    if share:
        share.permission = share_data.permission
        share.expires_at = expires_at
        share.revoked_at = None
    else:
        share = TeamFileShare(team_id=team.id, file_id=file_id, shared_by_id=current_user.id, permission=share_data.permission, expires_at=expires_at)
        db.add(share)
    db.commit()
    db.refresh(share)
    record_audit_event("ORGANIZATION_TEAM_FILE_SHARED", user_id=current_user.id, user_email=current_user.email, details={"organization_id": organization_id, "team_id": team_id, "file_id": file_id, "permission": share.permission}, request=None)
    return {"id": share.id, "team_id": team.id, "file_id": file_id, "permission": share.permission, "expires_at": share.expires_at}


@router.delete(
    "/{organization_id}/teams/{team_id}/files/{file_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def revoke_team_file_share(
    organization_id: int,
    team_id: int,
    file_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    organization = _organization(db, organization_id)
    team = _team(db, organization_id, team_id)
    _require_org_member(db, organization, current_user)
    if not _can_manage_team(db, organization, team, current_user):
        raise HTTPException(status_code=403, detail="Team management permission required")
    share = db.query(TeamFileShare).filter(
        TeamFileShare.team_id == team_id,
        TeamFileShare.file_id == file_id,
        TeamFileShare.revoked_at.is_(None),
    ).first()
    if share is None:
        raise HTTPException(status_code=404, detail="Team file share not found")
    share.revoked_at = utc_now()
    db.commit()
    _record_org_activity(
        "ORGANIZATION_TEAM_FILE_SHARE_REVOKED",
        organization,
        current_user,
        {"team_id": team_id, "file_id": file_id},
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.patch("/{organization_id}/teams/{team_id}/files/{file_id}")
def update_team_file_permission(
    organization_id: int,
    team_id: int,
    file_id: int,
    permission_data: TeamSharePermissionUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    organization = _organization(db, organization_id)
    team = _team(db, organization_id, team_id)
    _require_org_member(db, organization, current_user)
    if not _can_manage_team(db, organization, team, current_user):
        raise HTTPException(status_code=403, detail="Team management permission required")
    share = db.query(TeamFileShare).filter(
        TeamFileShare.team_id == team_id,
        TeamFileShare.file_id == file_id,
        TeamFileShare.revoked_at.is_(None),
    ).first()
    if share is None or is_expired(share.expires_at):
        raise HTTPException(status_code=404, detail="Team file share not found")
    if share.shared_by_id != current_user.id and not _can_manage_org(db, organization, current_user):
        raise HTTPException(status_code=403, detail="Only the share owner or organization manager can change permission")
    share.permission = permission_data.permission
    db.commit()
    _record_org_activity(
        "ORGANIZATION_TEAM_FILE_PERMISSION_UPDATED",
        organization,
        current_user,
        {"team_id": team_id, "file_id": file_id, "permission": share.permission},
    )
    return {
        "team_id": team_id,
        "file_id": file_id,
        "permission": share.permission,
        "expires_at": share.expires_at,
    }


@router.get("/{organization_id}/teams/{team_id}/files")
def list_team_files(
    organization_id: int,
    team_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    organization = _organization(db, organization_id)
    _require_org_member(db, organization, current_user)
    team = _team(db, organization_id, team_id)
    _require_team_member(db, team, current_user)
    rows = db.query(TeamFileShare, FileModel).join(FileModel, FileModel.id == TeamFileShare.file_id).filter(
        TeamFileShare.team_id == team.id,
        TeamFileShare.revoked_at.is_(None),
    ).all()
    now = utc_now()
    return [
        {
            "file_id": db_file.id,
            "filename": db_file.filename,
            "owner_id": db_file.owner_id,
            "permission": share.permission,
            "expires_at": share.expires_at,
        }
        for share, db_file in rows
        if not is_expired(share.expires_at)
    ]


@router.get("/{organization_id}/teams/{team_id}/files/{file_id}/download")
def download_team_file(
    organization_id: int,
    team_id: int,
    file_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    request: Request = None,
    background_tasks: BackgroundTasks = None,
):
    organization = _organization(db, organization_id)
    _require_org_member(db, organization, current_user)
    team = _team(db, organization_id, team_id)
    _require_team_member(db, team, current_user)
    share = db.query(TeamFileShare).filter(
        TeamFileShare.team_id == team.id,
        TeamFileShare.file_id == file_id,
        TeamFileShare.revoked_at.is_(None),
    ).first()
    if share is None or is_expired(share.expires_at):
        raise HTTPException(status_code=404, detail="Shared file not found")
    if share.permission != "download":
        raise HTTPException(status_code=403, detail="This team share does not permit downloading")
    db_file = db.query(FileModel).filter(FileModel.id == file_id).first()
    if db_file is None:
        raise HTTPException(status_code=404, detail="Shared file not found")
    response = download_db_file(db_file)
    record_audit_event("ORGANIZATION_TEAM_FILE_DOWNLOADED", user_id=current_user.id, user_email=current_user.email, details={"organization_id": organization_id, "team_id": team_id, "file_id": file_id}, request=request)
    _notify_download(db, db_file, current_user, background_tasks)
    return response


@router.get("/{organization_id}/teams/{team_id}/files/{file_id}/view")
def view_team_file(
    organization_id: int,
    team_id: int,
    file_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    organization = _organization(db, organization_id)
    _require_org_member(db, organization, current_user)
    team = _team(db, organization_id, team_id)
    _require_team_member(db, team, current_user)
    share = db.query(TeamFileShare).filter(
        TeamFileShare.team_id == team.id,
        TeamFileShare.file_id == file_id,
        TeamFileShare.revoked_at.is_(None),
    ).first()
    if share is None or share.permission != "view" or is_expired(share.expires_at):
        raise HTTPException(status_code=404, detail="View permission not found")
    db_file = db.query(FileModel).filter(FileModel.id == file_id).first()
    if db_file is None:
        raise HTTPException(status_code=404, detail="Shared file not found")
    response = inline_preview_response(db_file)
    _record_org_activity("ORGANIZATION_TEAM_FILE_VIEWED", organization, current_user, {"team_id": team.id, "file_id": file_id})
    return response


@router.get("/{organization_id}/folders")
def list_shared_folders(
    organization_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    organization = _organization(db, organization_id)
    _require_org_member(db, organization, current_user)
    if _can_manage_org(db, organization, current_user):
        rows = [
            (folder, {"manage"})
            for folder in db.query(OrganizationFolder).filter(
                OrganizationFolder.organization_id == organization_id
            ).order_by(OrganizationFolder.created_at.desc()).all()
        ]
    else:
        rows = db.query(
            OrganizationFolder,
            OrganizationFolderTeam.permission,
        ).join(
            OrganizationFolderTeam,
            OrganizationFolderTeam.folder_id == OrganizationFolder.id,
        ).join(
            TeamMember,
            TeamMember.team_id == OrganizationFolderTeam.team_id,
        ).filter(
            OrganizationFolder.organization_id == organization_id,
            TeamMember.user_id == current_user.id,
        ).order_by(OrganizationFolder.created_at.desc()).all()
        unique_folders = {}
        for folder, permission in rows:
            if folder.id not in unique_folders:
                unique_folders[folder.id] = (folder, set())
            unique_folders[folder.id][1].add(permission)
        rows = list(unique_folders.values())
    return [
        {
            "id": folder.id,
            "name": folder.name,
            "created_at": folder.created_at,
            "permission": "manage" if "manage" in permissions else ", ".join(sorted(permissions)),
            "can_view": bool(permissions.intersection({"view", "manage"})),
            "can_download": bool(permissions.intersection({"download", "manage"})),
            "can_upload": bool(permissions.intersection({"upload", "manage"})),
            "can_manage": "manage" in permissions,
        }
        for folder, permissions in rows
    ]


@router.post("/{organization_id}/folders", status_code=status.HTTP_201_CREATED)
def create_shared_folder(
    organization_id: int,
    folder: TeamCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    organization = _organization(db, organization_id)
    _require_org_member(db, organization, current_user)
    if not _can_manage_org(db, organization, current_user):
        raise HTTPException(status_code=403, detail="Organization management permission required")
    existing = db.query(OrganizationFolder).filter(
        OrganizationFolder.organization_id == organization_id,
        OrganizationFolder.name == folder.name.strip(),
    ).first()
    if existing:
        raise HTTPException(status_code=409, detail="Shared folder already exists")
    db_folder = OrganizationFolder(
        organization_id=organization_id,
        name=folder.name.strip(),
        created_by_id=current_user.id,
    )
    db.add(db_folder)
    db.commit()
    db.refresh(db_folder)
    _record_org_activity("ORGANIZATION_SHARED_FOLDER_CREATED", organization, current_user, {"folder_id": db_folder.id, "folder_name": db_folder.name})
    return {"id": db_folder.id, "name": db_folder.name, "created_at": db_folder.created_at}


@router.delete(
    "/{organization_id}/folders/{folder_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_shared_folder(
    organization_id: int,
    folder_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    organization = _organization(db, organization_id)
    _require_org_member(db, organization, current_user)
    if not _can_manage_org(db, organization, current_user):
        raise HTTPException(status_code=403, detail="Organization management permission required")
    folder = db.query(OrganizationFolder).filter(
        OrganizationFolder.id == folder_id,
        OrganizationFolder.organization_id == organization_id,
    ).first()
    if folder is None:
        raise HTTPException(status_code=404, detail="Shared folder not found")
    folder_name = folder.name
    db.query(OrganizationFolderFile).filter(
        OrganizationFolderFile.folder_id == folder_id,
    ).delete(synchronize_session=False)
    db.query(OrganizationFolderTeam).filter(
        OrganizationFolderTeam.folder_id == folder_id,
    ).delete(synchronize_session=False)
    db.delete(folder)
    db.commit()
    _record_org_activity(
        "ORGANIZATION_SHARED_FOLDER_DELETED",
        organization,
        current_user,
        {"folder_id": folder_id, "folder_name": folder_name},
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{organization_id}/folders/{folder_id}/files/{file_id}", status_code=status.HTTP_201_CREATED)
def add_file_to_shared_folder(
    organization_id: int,
    folder_id: int,
    file_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    organization = _organization(db, organization_id)
    _require_org_member(db, organization, current_user)
    if not _can_manage_org(db, organization, current_user):
        permission = db.query(OrganizationFolderTeam.permission).join(
            TeamMember,
            TeamMember.team_id == OrganizationFolderTeam.team_id,
        ).filter(
            OrganizationFolderTeam.folder_id == folder_id,
            TeamMember.user_id == current_user.id,
            OrganizationFolderTeam.permission.in_(("upload", "manage")),
        ).first()
        if permission is None:
            raise HTTPException(status_code=403, detail="Shared folder upload permission required")
    folder = db.query(OrganizationFolder).filter(
        OrganizationFolder.id == folder_id,
        OrganizationFolder.organization_id == organization_id,
    ).first()
    if folder is None:
        raise HTTPException(status_code=404, detail="Shared folder not found")
    db_file = db.query(FileModel).filter(
        FileModel.id == file_id,
        FileModel.owner_id == current_user.id,
    ).first()
    if db_file is None:
        raise HTTPException(status_code=404, detail="File not found")
    existing = db.query(OrganizationFolderFile).filter(
        OrganizationFolderFile.folder_id == folder_id,
        OrganizationFolderFile.file_id == file_id,
    ).first()
    if existing:
        raise HTTPException(status_code=409, detail="File is already in this shared folder")
    db.add(OrganizationFolderFile(folder_id=folder_id, file_id=file_id, added_by_id=current_user.id))
    db.commit()
    _record_org_activity("ORGANIZATION_SHARED_FOLDER_FILE_ADDED", organization, current_user, {"folder_id": folder_id, "file_id": file_id})
    return {"folder_id": folder_id, "file_id": file_id}


@router.put("/{organization_id}/folders/{folder_id}/permissions")
def set_folder_team_permission(
    organization_id: int,
    folder_id: int,
    permission_data: FolderTeamPermissionCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    organization = _organization(db, organization_id)
    _require_org_member(db, organization, current_user)
    if not _can_manage_org(db, organization, current_user):
        raise HTTPException(status_code=403, detail="Organization management permission required")
    folder = db.query(OrganizationFolder).filter(
        OrganizationFolder.id == folder_id,
        OrganizationFolder.organization_id == organization_id,
    ).first()
    if folder is None:
        raise HTTPException(status_code=404, detail="Shared folder not found")
    team = _team(db, organization_id, permission_data.team_id)
    grant = db.query(OrganizationFolderTeam).filter(
        OrganizationFolderTeam.folder_id == folder_id,
        OrganizationFolderTeam.team_id == team.id,
    ).first()
    if grant is None:
        grant = OrganizationFolderTeam(
            folder_id=folder_id,
            team_id=team.id,
            permission=permission_data.permission,
            granted_by_id=current_user.id,
        )
        db.add(grant)
    else:
        grant.permission = permission_data.permission
        grant.granted_by_id = current_user.id
    db.commit()
    db.refresh(grant)
    _record_org_activity("ORGANIZATION_FOLDER_PERMISSION_UPDATED", organization, current_user, {"folder_id": folder_id, "team_id": team.id, "permission": grant.permission})
    return {"folder_id": folder_id, "team_id": team.id, "permission": grant.permission}


@router.get("/{organization_id}/folders/{folder_id}/permissions")
def list_folder_team_permissions(
    organization_id: int,
    folder_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    organization = _organization(db, organization_id)
    _require_org_member(db, organization, current_user)
    if not _can_manage_org(db, organization, current_user):
        raise HTTPException(status_code=403, detail="Organization management permission required")
    folder = db.query(OrganizationFolder).filter(
        OrganizationFolder.id == folder_id,
        OrganizationFolder.organization_id == organization_id,
    ).first()
    if folder is None:
        raise HTTPException(status_code=404, detail="Shared folder not found")
    rows = db.query(OrganizationFolderTeam, Team).join(
        Team, Team.id == OrganizationFolderTeam.team_id
    ).filter(OrganizationFolderTeam.folder_id == folder_id).all()
    return [
        {"team_id": team.id, "team_name": team.name, "permission": grant.permission}
        for grant, team in rows
    ]


@router.delete(
    "/{organization_id}/folders/{folder_id}/permissions/{team_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def revoke_folder_team_permission(
    organization_id: int,
    folder_id: int,
    team_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    organization = _organization(db, organization_id)
    _require_org_member(db, organization, current_user)
    if not _can_manage_org(db, organization, current_user):
        raise HTTPException(status_code=403, detail="Organization management permission required")
    folder = db.query(OrganizationFolder).filter(
        OrganizationFolder.id == folder_id,
        OrganizationFolder.organization_id == organization_id,
    ).first()
    if folder is None:
        raise HTTPException(status_code=404, detail="Shared folder not found")
    grant = db.query(OrganizationFolderTeam).filter(
        OrganizationFolderTeam.folder_id == folder_id,
        OrganizationFolderTeam.team_id == team_id,
    ).first()
    if grant is None:
        raise HTTPException(status_code=404, detail="Folder permission not found")
    db.delete(grant)
    db.commit()
    _record_org_activity(
        "ORGANIZATION_FOLDER_PERMISSION_REVOKED",
        organization,
        current_user,
        {"folder_id": folder_id, "team_id": team_id},
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{organization_id}/folders/{folder_id}/files")
def list_shared_folder_files(
    organization_id: int,
    folder_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    organization = _organization(db, organization_id)
    _require_org_member(db, organization, current_user)
    folder = db.query(OrganizationFolder).filter(
        OrganizationFolder.id == folder_id,
        OrganizationFolder.organization_id == organization_id,
    ).first()
    if folder is None:
        raise HTTPException(status_code=404, detail="Shared folder not found")
    organization_manager = _can_manage_org(db, organization, current_user)
    permissions = {"manage"} if organization_manager else _folder_permissions(db, folder_id, current_user.id)
    can_view = organization_manager or bool(permissions.intersection({"view", "manage"}))
    can_download = organization_manager or bool(permissions.intersection({"download", "manage"}))
    can_manage = organization_manager or "manage" in permissions
    if not can_view and not can_download:
        raise HTTPException(status_code=404, detail="Shared folder not found")
    rows = db.query(OrganizationFolderFile, FileModel).join(
        FileModel, FileModel.id == OrganizationFolderFile.file_id
    ).filter(OrganizationFolderFile.folder_id == folder_id).all()
    return [
        {
            "file_id": db_file.id,
            "filename": db_file.filename,
            "size_bytes": db_file.size_bytes,
            "permission": "manage" if organization_manager else ", ".join(sorted(permissions)),
            "can_view": can_view,
            "can_download": can_download,
            "can_manage": can_manage,
        }
        for _, db_file in rows
    ]


def _shared_folder_file(
    db: Session,
    organization_id: int,
    folder_id: int,
    file_id: int,
) -> FileModel:
    db_file = db.query(FileModel).join(
        OrganizationFolderFile,
        OrganizationFolderFile.file_id == FileModel.id,
    ).join(
        OrganizationFolder,
        OrganizationFolder.id == OrganizationFolderFile.folder_id,
    ).filter(
        OrganizationFolder.organization_id == organization_id,
        OrganizationFolder.id == folder_id,
        FileModel.id == file_id,
    ).first()
    if db_file is None:
        raise HTTPException(status_code=404, detail="Shared folder file not found")
    return db_file


@router.get("/{organization_id}/folders/{folder_id}/files/{file_id}/download")
def download_shared_folder_file(
    organization_id: int,
    folder_id: int,
    file_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    background_tasks: BackgroundTasks = None,
):
    organization = _organization(db, organization_id)
    _require_org_member(db, organization, current_user)
    db_file = _shared_folder_file(db, organization_id, folder_id, file_id)
    folder_permissions = _folder_permissions(db, folder_id, current_user.id)
    if not _can_manage_org(db, organization, current_user) and not folder_permissions.intersection({"download", "manage"}):
        raise HTTPException(status_code=403, detail="Shared folder download permission required")
    response = download_db_file(db_file)
    _record_org_activity("ORGANIZATION_SHARED_FOLDER_FILE_DOWNLOADED", organization, current_user, {"folder_id": folder_id, "file_id": file_id})
    _notify_download(db, db_file, current_user, background_tasks)
    return response


@router.get("/{organization_id}/folders/{folder_id}/files/{file_id}/view")
def view_shared_folder_file(
    organization_id: int,
    folder_id: int,
    file_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    organization = _organization(db, organization_id)
    _require_org_member(db, organization, current_user)
    db_file = _shared_folder_file(db, organization_id, folder_id, file_id)
    folder_permissions = _folder_permissions(db, folder_id, current_user.id)
    if not _can_manage_org(db, organization, current_user) and not folder_permissions.intersection({"view", "manage"}):
        raise HTTPException(status_code=403, detail="Shared folder view permission required")
    _record_org_activity("ORGANIZATION_SHARED_FOLDER_FILE_VIEWED", organization, current_user, {"folder_id": folder_id, "file_id": file_id})
    return inline_preview_response(db_file)


@router.delete("/{organization_id}/folders/{folder_id}/files/{file_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_file_from_shared_folder(
    organization_id: int,
    folder_id: int,
    file_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    organization = _organization(db, organization_id)
    _require_org_member(db, organization, current_user)
    folder = db.query(OrganizationFolder).filter(
        OrganizationFolder.id == folder_id,
        OrganizationFolder.organization_id == organization_id,
    ).first()
    if folder is None:
        raise HTTPException(status_code=404, detail="Shared folder not found")
    if not _can_manage_org(db, organization, current_user):
        permission = db.query(OrganizationFolderTeam.permission).join(
            TeamMember,
            TeamMember.team_id == OrganizationFolderTeam.team_id,
        ).filter(
            OrganizationFolderTeam.folder_id == folder_id,
            TeamMember.user_id == current_user.id,
            OrganizationFolderTeam.permission == "manage",
        ).first()
        if permission is None:
            raise HTTPException(status_code=403, detail="Shared folder manage permission required")
    db.query(OrganizationFolderFile).filter(
        OrganizationFolderFile.folder_id == folder_id,
        OrganizationFolderFile.file_id == file_id,
    ).delete(synchronize_session=False)
    db.commit()
    _record_org_activity("ORGANIZATION_SHARED_FOLDER_FILE_REMOVED", organization, current_user, {"folder_id": folder_id, "file_id": file_id})
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{organization_id}/activity")
def organization_activity(
    organization_id: int,
    limit: int = Query(default=100, ge=1, le=1000),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    organization = _organization(db, organization_id)
    if not _can_manage_org(db, organization, current_user):
        raise HTTPException(status_code=403, detail="Organization manager permission required")
    query = {"details.organization_id": organization_id}
    try:
        cursor = audit_collection.find(
            query
        ).sort("timestamp", -1).limit(limit)
        items = []
        for item in cursor:
            item["_id"] = str(item["_id"])
            if hasattr(item.get("timestamp"), "isoformat"):
                item["timestamp"] = item["timestamp"].isoformat()
            items.append(item)
        total = audit_collection.count_documents(query)
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Organization activity is unavailable") from exc
    return {"total": total, "items": items}
