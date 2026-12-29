
"""Organization groups and secure organization-scoped sharing for TrustShare."""

import hashlib
import secrets
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import text, desc
from sqlalchemy.orm import Session

from database import get_db
from models import (
    File,
    Share,
    ShareAccess,
    User,
    Notification,
    OrganizationMembership,
)
from dependencies import get_current_user
from cloud_storage import download_from_cloud
from encryption import decrypt_file


router = APIRouter(
    prefix="/api/organization-sharing",
    tags=["Organization Groups & Sharing"],
)


# ---------------------------------------------------------
# Helpers
# ---------------------------------------------------------

def now_utc_naive():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def normalize_expiry(value):
    if value is None:
        return None

    if value.tzinfo is None:
        value = value.replace(tzinfo=ZoneInfo("Asia/Kolkata"))

    result = value.astimezone(timezone.utc).replace(tzinfo=None)

    if result <= now_utc_naive():
        raise HTTPException(
            status_code=400,
            detail="Expiry must be in the future",
        )

    return result


def membership_or_403(db, organization_id, user_id):
    membership = db.query(OrganizationMembership).filter(
        OrganizationMembership.organization_id == organization_id,
        OrganizationMembership.user_id == user_id,
        OrganizationMembership.status == "active",
    ).first()

    if not membership:
        raise HTTPException(
            status_code=403,
            detail="You are not an active member of this organization",
        )

    return membership


def admin_only(membership):
    if membership.role != "Organization Admin":
        raise HTTPException(
            status_code=403,
            detail="Only organization administrators can manage groups or organization-wide shares",
        )


def get_org_file(db, organization_id, file_id, user_id, role):
    file_record = db.query(File).filter(
        File.id == file_id,
        File.organization_id == organization_id,
    ).first()

    if not file_record:
        raise HTTPException(
            status_code=404,
            detail="Organization file not found",
        )

    if role != "Organization Admin" and file_record.user_id != user_id:
        raise HTTPException(
            status_code=403,
            detail="Members can share only files they uploaded",
        )

    return file_record


def notify_users(db, user_ids, title, message, share_id):
    for user_id in set(user_ids):
        db.add(
            Notification(
                user_id=user_id,
                title=title,
                message=message,
                notification_type="organization_share",
                reference_type="organization_share",
                reference_id=share_id,
            )
        )


def target_user_ids(db, share_id, user_id, organization_id):
    rows = db.execute(
        text("""
            SELECT DISTINCT target_user_id AS user_id
            FROM organization_share_targets
            WHERE share_id = :sid
              AND target_type = 'user'
              AND target_user_id IS NOT NULL

            UNION

            SELECT DISTINCT gm.user_id
            FROM organization_share_targets t
            JOIN organization_group_members gm
              ON gm.group_id = t.group_id
             AND gm.organization_id = t.organization_id
            JOIN organization_memberships om
              ON om.organization_id = gm.organization_id
             AND om.user_id = gm.user_id
             AND om.status = 'active'
            WHERE t.share_id = :sid
              AND t.target_type = 'group'

            UNION

            SELECT om.user_id
            FROM organization_share_targets t
            JOIN organization_memberships om
              ON om.organization_id = t.organization_id
             AND om.status = 'active'
            WHERE t.share_id = :sid
              AND t.target_type = 'all'
        """),
        {"sid": share_id},
    ).mappings().all()

    return {
        int(row["user_id"])
        for row in rows
        if int(row["user_id"]) != int(user_id)
    }


def user_can_access_share(db, share_id, user_id, organization_id):
    result = db.execute(
        text("""
            SELECT 1
            FROM organization_share_targets t
            JOIN organization_memberships om
              ON om.organization_id = t.organization_id
             AND om.user_id = :uid
             AND om.status = 'active'
            WHERE t.share_id = :sid
              AND t.organization_id = :oid
              AND (
                    (t.target_type = 'user'
                     AND t.target_user_id = :uid)

                    OR t.target_type = 'all'

                    OR (
                        t.target_type = 'group'
                        AND EXISTS (
                            SELECT 1
                            FROM organization_group_members gm
                            WHERE gm.group_id = t.group_id
                              AND gm.organization_id = t.organization_id
                              AND gm.user_id = :uid
                        )
                    )
              )
            LIMIT 1
        """),
        {
            "sid": share_id,
            "uid": user_id,
            "oid": organization_id,
        },
    ).first()

    return result is not None


# ---------------------------------------------------------
# Request models
# ---------------------------------------------------------

class GroupCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)


class GroupUpdate(BaseModel):
    name: str = Field(min_length=1, max_length=100)


class GroupMembersUpdate(BaseModel):
    user_ids: list[int] = Field(default_factory=list)


class OrganizationShareCreate(BaseModel):
    file_id: int
    scope: str
    group_ids: list[int] = Field(default_factory=list)
    user_ids: list[int] = Field(default_factory=list)
    permission: str = "download"
    expires_at: datetime | None = None

    @field_validator("scope")
    @classmethod
    def validate_scope(cls, value):
        value = value.lower()

        if value not in {"all", "groups", "users"}:
            raise ValueError("Scope must be all, groups, or users")

        return value

    @field_validator("permission")
    @classmethod
    def validate_permission(cls, value):
        value = value.lower()

        if value not in {"view", "download"}:
            raise ValueError("Permission must be view or download")

        return value


class OrganizationShareUpdate(BaseModel):
    permission: str | None = None
    expires_at: datetime | None = None
    clear_expiry: bool = False

    @field_validator("permission")
    @classmethod
    def validate_permission(cls, value):
        if value is None:
            return value

        value = value.lower()

        if value not in {"view", "download"}:
            raise ValueError("Permission must be view or download")

        return value


# ---------------------------------------------------------
# GROUP MANAGEMENT
# ---------------------------------------------------------

@router.get("/{organization_id}/groups")
def list_groups(
    organization_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    membership = membership_or_403(
        db, organization_id, current_user.id
    )

    rows = db.execute(
        text("""
            SELECT
                g.id,
                g.name,
                g.created_at,
                g.created_by,
                COUNT(gm.user_id) AS member_count
            FROM organization_groups g
            LEFT JOIN organization_group_members gm
              ON gm.group_id = g.id
             AND gm.organization_id = g.organization_id
            WHERE g.organization_id = :oid
            GROUP BY g.id
            ORDER BY lower(g.name)
        """),
        {"oid": organization_id},
    ).mappings().all()

    result = []

    for row in rows:
        people = db.execute(
            text("""
                SELECT
                    u.id AS user_id,
                    u.name,
                    u.email
                FROM organization_group_members gm
                JOIN users u ON u.id = gm.user_id
                JOIN organization_memberships om
                  ON om.organization_id = gm.organization_id
                 AND om.user_id = gm.user_id
                 AND om.status = 'active'
                WHERE gm.group_id = :gid
                  AND gm.organization_id = :oid
                ORDER BY lower(u.name)
            """),
            {
                "gid": row["id"],
                "oid": organization_id,
            },
        ).mappings().all()

        result.append({
            **dict(row),
            "members": [dict(person) for person in people],
        })

    return {
        "groups": result,
        "can_manage": membership.role == "Organization Admin",
    }


@router.post("/{organization_id}/groups")
def create_group(
    organization_id: int,
    data: GroupCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    membership = membership_or_403(
        db, organization_id, current_user.id
    )
    admin_only(membership)

    name = data.name.strip()

    if not name:
        raise HTTPException(
            status_code=400,
            detail="Group name is required",
        )

    exists = db.execute(
        text("""
            SELECT 1
            FROM organization_groups
            WHERE organization_id = :oid
              AND lower(name) = lower(:name)
        """),
        {
            "oid": organization_id,
            "name": name,
        },
    ).first()

    if exists:
        raise HTTPException(
            status_code=409,
            detail="A group with this name already exists",
        )

    row = db.execute(
        text("""
            INSERT INTO organization_groups
                (organization_id, name, created_by)
            VALUES
                (:oid, :name, :uid)
            RETURNING id, name, created_at
        """),
        {
            "oid": organization_id,
            "name": name,
            "uid": current_user.id,
        },
    ).mappings().first()

    db.commit()

    return {
        "message": "Group created",
        **dict(row),
    }


@router.patch("/{organization_id}/groups/{group_id}")
def rename_group(
    organization_id: int,
    group_id: int,
    data: GroupUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    membership = membership_or_403(
        db, organization_id, current_user.id
    )
    admin_only(membership)

    name = data.name.strip()

    if not name:
        raise HTTPException(
            status_code=400,
            detail="Group name is required",
        )

    duplicate = db.execute(
        text("""
            SELECT 1
            FROM organization_groups
            WHERE organization_id = :oid
              AND lower(name) = lower(:name)
              AND id <> :gid
        """),
        {
            "oid": organization_id,
            "name": name,
            "gid": group_id,
        },
    ).first()

    if duplicate:
        raise HTTPException(
            status_code=409,
            detail="A group with this name already exists",
        )

    row = db.execute(
        text("""
            UPDATE organization_groups
            SET name = :name
            WHERE id = :gid
              AND organization_id = :oid
            RETURNING id, name
        """),
        {
            "name": name,
            "gid": group_id,
            "oid": organization_id,
        },
    ).mappings().first()

    if not row:
        raise HTTPException(
            status_code=404,
            detail="Group not found",
        )

    db.commit()

    return {
        "message": "Group renamed",
        **dict(row),
    }


@router.put("/{organization_id}/groups/{group_id}/members")
def set_group_members(
    organization_id: int,
    group_id: int,
    data: GroupMembersUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    membership = membership_or_403(
        db, organization_id, current_user.id
    )
    admin_only(membership)

    group = db.execute(
        text("""
            SELECT id
            FROM organization_groups
            WHERE id = :gid
              AND organization_id = :oid
        """),
        {
            "gid": group_id,
            "oid": organization_id,
        },
    ).first()

    if not group:
        raise HTTPException(
            status_code=404,
            detail="Group not found",
        )

    ids = list(dict.fromkeys(data.user_ids))

    if ids:
        valid = db.query(
            OrganizationMembership.user_id
        ).filter(
            OrganizationMembership.organization_id == organization_id,
            OrganizationMembership.status == "active",
            OrganizationMembership.user_id.in_(ids),
        ).all()

        if {int(row[0]) for row in valid} != set(map(int, ids)):
            raise HTTPException(
                status_code=400,
                detail="Every selected user must be an active member of this organization",
            )

    db.execute(
        text("""
            DELETE FROM organization_group_members
            WHERE organization_id = :oid
              AND group_id = :gid
        """),
        {
            "oid": organization_id,
            "gid": group_id,
        },
    )

    for user_id in ids:
        db.execute(
            text("""
                INSERT INTO organization_group_members
                    (organization_id, group_id, user_id)
                VALUES
                    (:oid, :gid, :uid)
                ON CONFLICT DO NOTHING
            """),
            {
                "oid": organization_id,
                "gid": group_id,
                "uid": user_id,
            },
        )

    db.commit()

    return {
        "message": "Group membership updated",
        "member_count": len(ids),
    }


@router.delete("/{organization_id}/groups/{group_id}")
def delete_group(
    organization_id: int,
    group_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    membership = membership_or_403(
        db, organization_id, current_user.id
    )
    admin_only(membership)

    result = db.execute(
        text("""
            DELETE FROM organization_groups
            WHERE id = :gid
              AND organization_id = :oid
        """),
        {
            "gid": group_id,
            "oid": organization_id,
        },
    )

    if result.rowcount == 0:
        raise HTTPException(
            status_code=404,
            detail="Group not found",
        )

    db.commit()

    return {"message": "Group deleted"}


# ---------------------------------------------------------
# ORGANIZATION FILE SHARING
# ---------------------------------------------------------

@router.post("/{organization_id}/shares")
def create_organization_share(
    organization_id: int,
    data: OrganizationShareCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    membership = membership_or_403(
        db, organization_id, current_user.id
    )

    file_record = get_org_file(
        db,
        organization_id,
        data.file_id,
        current_user.id,
        membership.role,
    )

    if data.scope == "all" and membership.role != "Organization Admin":
        raise HTTPException(
            status_code=403,
            detail="Only organization administrators can share with everyone",
        )

    if data.scope == "groups" and not data.group_ids:
        raise HTTPException(
            status_code=400,
            detail="Select at least one group",
        )

    if data.scope == "users" and not data.user_ids:
        raise HTTPException(
            status_code=400,
            detail="Select at least one organization member",
        )

    group_ids = list(dict.fromkeys(data.group_ids))
    user_ids = list(dict.fromkeys(data.user_ids))

    if data.scope == "groups":
        valid = db.execute(
            text("""
                SELECT id
                FROM organization_groups
                WHERE organization_id = :oid
                  AND id = ANY(:ids)
            """),
            {
                "oid": organization_id,
                "ids": group_ids,
            },
        ).scalars().all()

        if set(map(int, valid)) != set(map(int, group_ids)):
            raise HTTPException(
                status_code=400,
                detail="One or more groups do not belong to this organization",
            )

    if data.scope == "users":
        valid = db.query(
            OrganizationMembership.user_id
        ).filter(
            OrganizationMembership.organization_id == organization_id,
            OrganizationMembership.status == "active",
            OrganizationMembership.user_id.in_(user_ids),
        ).all()

        if {int(row[0]) for row in valid} != set(map(int, user_ids)):
            raise HTTPException(
                status_code=400,
                detail="Recipients must be active members of this organization",
            )

        user_ids = [
            uid for uid in user_ids
            if int(uid) != int(current_user.id)
        ]

        if not user_ids:
            raise HTTPException(
                status_code=400,
                detail="Choose at least one other member",
            )

    expiry = normalize_expiry(data.expires_at)

    token_hash = hashlib.sha256(
        secrets.token_urlsafe(48).encode()
    ).hexdigest()

    share = Share(
        file_id=file_record.id,
        owner_id=current_user.id,
        token_hash=token_hash,
        permission=data.permission,
        expires_at=expiry,
        is_revoked=False,
    )

    db.add(share)
    db.flush()

    if data.scope == "all":
        db.execute(
            text("""
                INSERT INTO organization_share_targets
                    (organization_id, share_id, target_type)
                VALUES
                    (:oid, :sid, 'all')
            """),
            {
                "oid": organization_id,
                "sid": share.id,
            },
        )

    elif data.scope == "groups":
        for group_id in group_ids:
            db.execute(
                text("""
                    INSERT INTO organization_share_targets
                        (organization_id, share_id, target_type, group_id)
                    VALUES
                        (:oid, :sid, 'group', :gid)
                """),
                {
                    "oid": organization_id,
                    "sid": share.id,
                    "gid": group_id,
                },
            )

    else:
        for user_id in user_ids:
            db.execute(
                text("""
                    INSERT INTO organization_share_targets
                        (organization_id, share_id, target_type, target_user_id)
                    VALUES
                        (:oid, :sid, 'user', :uid)
                """),
                {
                    "oid": organization_id,
                    "sid": share.id,
                    "uid": user_id,
                },
            )

    recipients = target_user_ids(
        db,
        share.id,
        current_user.id,
        organization_id,
    )

    notify_users(
        db,
        recipients,
        "A file was shared with you",
        f"{file_record.original_filename} was shared with you with {data.permission} permission.",
        share.id,
    )

    db.commit()

    return {
        "message": "Organization file shared successfully",
        "share_id": share.id,
        "file_id": file_record.id,
        "file_name": file_record.original_filename,
        "permission": share.permission,
        "scope": data.scope,
        "expires_at": share.expires_at,
        "recipient_count": len(recipients),
    }


@router.get("/{organization_id}/shares")
def list_organization_shares(
    organization_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    membership = membership_or_403(
        db, organization_id, current_user.id
    )

    query = (
        db.query(Share, File)
        .join(File, File.id == Share.file_id)
        .filter(File.organization_id == organization_id)
    )

    if membership.role != "Organization Admin":
        query = query.filter(Share.owner_id == current_user.id)

    rows = query.order_by(desc(Share.created_at)).all()

    output = []

    for share, file_record in rows:
        targets = db.execute(
            text("""
                SELECT target_type, target_user_id, group_id
                FROM organization_share_targets
                WHERE share_id = :sid
                  AND organization_id = :oid
            """),
            {
                "sid": share.id,
                "oid": organization_id,
            },
        ).mappings().all()

        output.append({
            "share_id": share.id,
            "file_id": file_record.id,
            "file_name": file_record.original_filename,
            "owner_id": share.owner_id,
            "owner_name": db.query(User.name).filter(
                User.id == share.owner_id
            ).scalar(),
            "permission": share.permission,
            "expires_at": share.expires_at,
            "is_revoked": bool(share.is_revoked),
            "created_at": share.created_at,
            "targets": [dict(target) for target in targets],
        })

    return {
        "shares": output,
        "can_manage_all": membership.role == "Organization Admin",
    }


@router.patch("/{organization_id}/shares/{share_id}")
def update_organization_share(
    organization_id: int,
    share_id: int,
    data: OrganizationShareUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    membership = membership_or_403(
        db, organization_id, current_user.id
    )

    share = db.query(Share).join(
        File, File.id == Share.file_id
    ).filter(
        Share.id == share_id,
        File.organization_id == organization_id,
    ).first()

    if not share:
        raise HTTPException(
            status_code=404,
            detail="Share not found",
        )

    if membership.role != "Organization Admin" and share.owner_id != current_user.id:
        raise HTTPException(
            status_code=403,
            detail="You can manage only your own shares",
        )

    if data.permission is not None:
        share.permission = data.permission

    if data.clear_expiry:
        share.expires_at = None
    elif data.expires_at is not None:
        share.expires_at = normalize_expiry(data.expires_at)

    db.commit()

    return {
        "message": "Share updated",
        "share_id": share.id,
        "permission": share.permission,
        "expires_at": share.expires_at,
    }


@router.delete("/{organization_id}/shares/{share_id}")
def revoke_organization_share(
    organization_id: int,
    share_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    membership = membership_or_403(
        db, organization_id, current_user.id
    )

    share = db.query(Share).join(
        File, File.id == Share.file_id
    ).filter(
        Share.id == share_id,
        File.organization_id == organization_id,
    ).first()

    if not share:
        raise HTTPException(
            status_code=404,
            detail="Share not found",
        )

    if membership.role != "Organization Admin" and share.owner_id != current_user.id:
        raise HTTPException(
            status_code=403,
            detail="You can revoke only your own shares",
        )

    share.is_revoked = True
    db.commit()

    return {
        "message": "Share revoked",
        "share_id": share.id,
    }


# ---------------------------------------------------------
# RECEIVED ORGANIZATION SHARES
# ---------------------------------------------------------

@router.get("/{organization_id}/received")
def list_received_shares(
    organization_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    membership_or_403(
        db, organization_id, current_user.id
    )

    rows = db.execute(
        text("""
            SELECT DISTINCT
                s.id AS share_id,
                s.permission,
                s.expires_at,
                s.created_at,
                s.is_revoked,
                f.id AS file_id,
                f.original_filename AS file_name,
                f.content_type,
                u.name AS shared_by
            FROM organization_share_targets t
            JOIN shares s ON s.id = t.share_id
            JOIN files f
              ON f.id = s.file_id
             AND f.organization_id = t.organization_id
            JOIN users u ON u.id = s.owner_id
            JOIN organization_memberships om
              ON om.organization_id = t.organization_id
             AND om.user_id = :uid
             AND om.status = 'active'
            WHERE t.organization_id = :oid
              AND s.is_revoked = FALSE
              AND (
                    s.expires_at IS NULL
                    OR s.expires_at > :now
              )
              AND (
                    t.target_type = 'all'

                    OR (
                        t.target_type = 'user'
                        AND t.target_user_id = :uid
                    )

                    OR (
                        t.target_type = 'group'
                        AND EXISTS (
                            SELECT 1
                            FROM organization_group_members gm
                            WHERE gm.group_id = t.group_id
                              AND gm.organization_id = t.organization_id
                              AND gm.user_id = :uid
                        )
                    )
              )
            ORDER BY s.created_at DESC
        """),
        {
            "oid": organization_id,
            "uid": current_user.id,
            "now": now_utc_naive(),
        },
    ).mappings().all()

    return {
        "shares": [dict(row) for row in rows]
    }


def get_accessible_share(
    db,
    organization_id,
    share_id,
    current_user,
):
    membership_or_403(
        db, organization_id, current_user.id
    )

    share = db.query(Share).join(
        File, File.id == Share.file_id
    ).filter(
        Share.id == share_id,
        File.organization_id == organization_id,
    ).first()

    if not share:
        raise HTTPException(
            status_code=404,
            detail="Shared file not found",
        )

    if share.is_revoked:
        raise HTTPException(
            status_code=403,
            detail="This share has been revoked",
        )

    if share.expires_at and share.expires_at <= now_utc_naive():
        raise HTTPException(
            status_code=403,
            detail="This share has expired",
        )

    if not user_can_access_share(
        db,
        share_id,
        current_user.id,
        organization_id,
    ):
        raise HTTPException(
            status_code=403,
            detail="You do not have access to this shared file",
        )

    file_record = db.query(File).filter(
        File.id == share.file_id
    ).first()

    return share, file_record


def shared_file_response(
    db,
    organization_id,
    share_id,
    current_user,
    inline,
):
    share, file_record = get_accessible_share(
        db,
        organization_id,
        share_id,
        current_user,
    )

    if not inline and share.permission != "download":
        raise HTTPException(
            status_code=403,
            detail="This share allows viewing only; download is disabled",
        )

    try:
        encrypted = download_from_cloud(
            file_record.storage_key
        )
        content = decrypt_file(encrypted)

    except Exception:
        raise HTTPException(
            status_code=502,
            detail="Unable to retrieve or decrypt the shared file",
        )

    db.add(
        ShareAccess(
            share_id=share.id,
            action="preview" if inline else "download",
            ip_address=None,
        )
    )

    db.commit()

    safe_name = (
        file_record.original_filename
        .replace('"', "")
        .replace("\r", "")
        .replace("\n", "")
    )

    disposition = "inline" if inline else "attachment"

    return Response(
        content=content,
        media_type=file_record.content_type or "application/octet-stream",
        headers={
            "Content-Disposition": f'{disposition}; filename="{safe_name}"'
        },
    )


@router.get("/{organization_id}/received/{share_id}/preview")
def preview_received_share(
    organization_id: int,
    share_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return shared_file_response(
        db,
        organization_id,
        share_id,
        current_user,
        True,
    )


@router.get("/{organization_id}/received/{share_id}/download")
def download_received_share(
    organization_id: int,
    share_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return shared_file_response(
        db,
        organization_id,
        share_id,
        current_user,
        False,
    )
