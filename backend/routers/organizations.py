
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.orm import Session
from sqlalchemy import func

from database import get_db
from models import (
    User,
    Organization,
    OrganizationMembership
)
from dependencies import get_current_user


router = APIRouter(
    prefix="/api/organizations",
    tags=["Organizations"]
)


# --------------------------------------------------
# REQUEST SCHEMAS
# --------------------------------------------------

class AddOrganizationMemberRequest(BaseModel):
    email: EmailStr


class UpdateOrganizationMemberRoleRequest(BaseModel):
    role: Literal[
        "Organization Admin",
        "Organization Member"
    ]


# --------------------------------------------------
# ORGANIZATION ACCESS HELPERS
# --------------------------------------------------

def get_membership(
    db: Session,
    organization_id: int,
    user_id: int
):
    membership = db.query(
        OrganizationMembership
    ).filter(
        OrganizationMembership.organization_id == organization_id,
        OrganizationMembership.user_id == user_id,
        OrganizationMembership.status == "active"
    ).first()

    if not membership:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not an active member of this organization"
        )

    return membership


def require_organization_admin(
    db: Session,
    organization_id: int,
    user_id: int
):
    membership = get_membership(
        db,
        organization_id,
        user_id
    )

    if membership.role != "Organization Admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only organization administrators can perform this action"
        )

    return membership


def get_organization_or_404(
    db: Session,
    organization_id: int
):
    organization = db.query(Organization).filter(
        Organization.id == organization_id
    ).first()

    if not organization:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Organization not found"
        )

    return organization


# --------------------------------------------------
# MY ORGANIZATIONS
# --------------------------------------------------

@router.get("/my")
def get_my_organizations(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):

    memberships = db.query(
        OrganizationMembership
    ).filter(
        OrganizationMembership.user_id == current_user.id,
        OrganizationMembership.status == "active"
    ).all()

    result = []

    for membership in memberships:
        organization = db.query(Organization).filter(
            Organization.id == membership.organization_id
        ).first()

        if not organization:
            continue

        member_count = db.query(
            func.count(OrganizationMembership.user_id)
        ).filter(
            OrganizationMembership.organization_id == organization.id,
            OrganizationMembership.status == "active"
        ).scalar() or 0

        result.append({
            "organization_id": organization.id,
            "organization_name": organization.name,
            "organization_role": membership.role,
            "member_count": member_count,
            "created_at": organization.created_at
        })

    return {
        "organizations": result,
        "total": len(result)
    }


# --------------------------------------------------
# ORGANIZATION DETAILS
# --------------------------------------------------

@router.get("/{organization_id}")
def get_organization_details(
    organization_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):

    membership = get_membership(
        db,
        organization_id,
        current_user.id
    )

    organization = get_organization_or_404(
        db,
        organization_id
    )

    member_count = db.query(
        func.count(OrganizationMembership.user_id)
    ).filter(
        OrganizationMembership.organization_id == organization_id,
        OrganizationMembership.status == "active"
    ).scalar() or 0

    return {
        "organization_id": organization.id,
        "organization_name": organization.name,
        "created_by": organization.created_by,
        "created_at": organization.created_at,
        "your_role": membership.role,
        "member_count": member_count
    }


# --------------------------------------------------
# LIST ORGANIZATION MEMBERS
# --------------------------------------------------

@router.get("/{organization_id}/members")
def get_organization_members(
    organization_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):

    get_membership(
        db,
        organization_id,
        current_user.id
    )

    members = (
        db.query(
            OrganizationMembership,
            User
        )
        .join(
            User,
            User.id == OrganizationMembership.user_id
        )
        .filter(
            OrganizationMembership.organization_id == organization_id,
            OrganizationMembership.status == "active"
        )
        .order_by(User.name.asc())
        .all()
    )

    return {
        "members": [
            {
                "user_id": user.id,
                "name": user.name,
                "email": user.email,
                "role": membership.role,
                "joined_at": membership.joined_at,
                "is_active": user.is_active
            }
            for membership, user in members
        ],
        "total": len(members)
    }


# --------------------------------------------------
# ADD EXISTING TRUSTSHARE USER
# --------------------------------------------------

@router.post(
    "/{organization_id}/members",
    status_code=status.HTTP_201_CREATED
)
def add_organization_member(
    organization_id: int,
    data: AddOrganizationMemberRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):

    require_organization_admin(
        db,
        organization_id,
        current_user.id
    )

    organization = get_organization_or_404(
        db,
        organization_id
    )

    normalized_email = data.email.strip().lower()

    user = db.query(User).filter(
        func.lower(User.email) == normalized_email
    ).first()

    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=(
                "No TrustShare account exists with this email. "
                "The user must register before being added."
            )
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This user account is inactive"
        )

    existing_membership = db.query(
        OrganizationMembership
    ).filter(
        OrganizationMembership.organization_id == organization_id,
        OrganizationMembership.user_id == user.id
    ).first()

    if existing_membership:
        if existing_membership.status == "active":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This user is already an organization member"
            )

        # Reactivate an existing inactive membership.
        existing_membership.status = "active"
        existing_membership.role = "Organization Member"

        db.commit()

        return {
            "message": "Organization membership reactivated",
            "organization_id": organization.id,
            "user_id": user.id,
            "role": existing_membership.role
        }

    membership = OrganizationMembership(
        organization_id=organization_id,
        user_id=user.id,
        role="Organization Member",
        status="active"
    )

    try:
        db.add(membership)
        db.commit()
        db.refresh(membership)

    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to add organization member"
        )

    return {
        "message": "Member added successfully",
        "organization_id": organization.id,
        "organization_name": organization.name,
        "user_id": user.id,
        "name": user.name,
        "email": user.email,
        "role": membership.role
    }


# --------------------------------------------------
# CHANGE MEMBER ROLE
# --------------------------------------------------

@router.patch(
    "/{organization_id}/members/{user_id}/role"
)
def update_organization_member_role(
    organization_id: int,
    user_id: int,
    data: UpdateOrganizationMemberRoleRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):

    require_organization_admin(
        db,
        organization_id,
        current_user.id
    )

    membership = get_membership(
        db,
        organization_id,
        user_id
    )

    if membership.role == data.role:
        return {
            "message": "Member already has this role",
            "role": membership.role
        }

    # Do not allow the last administrator to be demoted.
    if membership.role == "Organization Admin":

        admin_count = db.query(
            func.count(OrganizationMembership.user_id)
        ).filter(
            OrganizationMembership.organization_id == organization_id,
            OrganizationMembership.role == "Organization Admin",
            OrganizationMembership.status == "active"
        ).scalar() or 0

        if admin_count <= 1:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    "The last organization administrator "
                    "cannot be demoted"
                )
            )

    membership.role = data.role

    db.commit()

    return {
        "message": "Organization member role updated successfully",
        "user_id": user_id,
        "role": membership.role
    }


# --------------------------------------------------
# REMOVE ORGANIZATION MEMBER
# --------------------------------------------------

@router.delete(
    "/{organization_id}/members/{user_id}"
)
def remove_organization_member(
    organization_id: int,
    user_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):

    require_organization_admin(
        db,
        organization_id,
        current_user.id
    )

    membership = get_membership(
        db,
        organization_id,
        user_id
    )

    if membership.role == "Organization Admin":

        admin_count = db.query(
            func.count(OrganizationMembership.user_id)
        ).filter(
            OrganizationMembership.organization_id == organization_id,
            OrganizationMembership.role == "Organization Admin",
            OrganizationMembership.status == "active"
        ).scalar() or 0

        if admin_count <= 1:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    "The last organization administrator "
                    "cannot be removed"
                )
            )

    # Preserve membership history by deactivating it
    # rather than permanently deleting the record.
    membership.status = "inactive"

    db.commit()

    return {
        "message": "Organization member removed successfully",
        "user_id": user_id
    }
