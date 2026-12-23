
from audit_logs import create_audit_log
from datetime import datetime, timezone
from typing import Literal
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, EmailStr
from sqlalchemy import text
from cryptography.exceptions import InvalidTag

from auth import engine, get_current_user
from aws_s3 import download_from_s3
from encryption import decrypt_file
from notifications import create_notification


router = APIRouter()


# ROLE DEFINITIONS

SHARING_ROLES = ("individual", "team")
ACCESS_ROLES = ("individual", "team", "guest")


# ACTIVITY AND AUDIT LOGGING HELPER

def record_activity(
    user_id,
    action,
    file_id=None,
    details=None,
    status="success"
):
    try:
        with engine.begin() as conn:

            conn.execute(
                text("""
                    INSERT INTO activity_logs
                    (user_id, action, file_id, details, status)
                    VALUES
                    (:user_id, :action, :file_id, :details, :status)
                """),
                {
                    "user_id": user_id,
                    "action": action,
                    "file_id": file_id,
                    "details": details,
                    "status": status
                }
            )

            create_audit_log(
                conn=conn,
                user_id=user_id,
                action=action,
                details=f"{details} | Status: {status}",
                file_id=file_id
            )

    except Exception as e:
        print("Activity/Audit logging error:", e)


# ROLE CHECK HELPER

def check_sharing_permission(user, allowed_roles):

    if user["role"] not in allowed_roles:

        record_activity(
            user_id=user["id"],
            action="UNAUTHORIZED_SHARING_ACCESS",
            details=(
                f"Role {user['role']} attempted "
                "an unauthorized sharing operation"
            ),
            status="failed"
        )

        raise HTTPException(
            403,
            "Your role does not have permission for this operation"
        )


# SUSPICIOUS FILE SHARING DETECTION

def detect_suspicious_sharing(user_id):

    with engine.connect() as conn:

        share_count = conn.execute(
            text("""
                SELECT COUNT(*)
                FROM audit_logs
                WHERE user_id = :user_id
                AND action IN ('FILE_SHARE', 'FILE_SHARE_WITH_TEAM')
                AND created_at >=
                    CURRENT_TIMESTAMP - INTERVAL '5 minutes'
            """),
            {"user_id": user_id}
        ).scalar() or 0

        existing_alert = conn.execute(
            text("""
                SELECT COUNT(*)
                FROM audit_logs
                WHERE user_id = :user_id
                AND action = 'SUSPICIOUS_FILE_SHARING'
                AND created_at >=
                    CURRENT_TIMESTAMP - INTERVAL '5 minutes'
            """),
            {"user_id": user_id}
        ).scalar() or 0

    if share_count >= 5 and existing_alert == 0:

        with engine.begin() as conn:

            create_audit_log(
                conn=conn,
                user_id=user_id,
                action="SUSPICIOUS_FILE_SHARING",
                details=(
                    "Alert: 5 or more file shares "
                    "within 5 minutes"
                ),
                file_id=None
            )

            create_notification(
                conn=conn,
                user_id=user_id,
                message=(
                    "SECURITY ALERT: Multiple file sharing "
                    "activities detected. 5 or more files "
                    "were shared within 5 minutes. "
                    "Please review your account activity."
                ),
                notification_type="security_alert"
            )

        print(
            "SECURITY ALERT: "
            "Suspicious file sharing detected!"
        )


# SHARE REQUEST MODEL

class ShareRequest(BaseModel):
    file_id: int
    recipient_email: EmailStr | None = None
    permission: Literal["view", "download"]
    expires_at: datetime | None = None
    share_with_team: bool = False


def share_file_with_team(data, user):
    if user["role"] != "team":
        raise HTTPException(
            403,
            "Only Team accounts can share files with an entire team"
        )

    with engine.begin() as conn:
        file = conn.execute(
            text("""
                SELECT id FROM file_records
                WHERE id = :file_id
                AND owner_id = :owner_id
                FOR UPDATE
            """),
            {
                "file_id": data.file_id,
                "owner_id": user["id"]
            }
        ).first()

        if not file:
            raise HTTPException(
                404,
                "File not found or you are not the owner"
            )

        team = conn.execute(
            text("""
                SELECT id, name
                FROM teams
                WHERE owner_id = :owner_id
            """),
            {"owner_id": user["id"]}
        ).mappings().first()

        if not team:
            raise HTTPException(
                403,
                "Only an organization owner can share with the entire team"
            )

        members = conn.execute(
            text("""
                SELECT DISTINCT tm.user_id, u.role
                FROM team_members tm
                JOIN users u ON u.id = tm.user_id
                WHERE tm.team_id = :team_id
            """),
            {"team_id": team["id"]}
        ).mappings().all()

        recipient_ids = {
            member["user_id"]
            for member in members
            if member["user_id"] != user["id"]
            and member["role"] != "admin"
        }

        active_shares = conn.execute(
            text("""
                SELECT recipient_id, permission, expires_at
                FROM file_shares
                WHERE file_id = :file_id
                AND owner_id = :owner_id
                AND revoked_at IS NULL
                AND (
                    expires_at IS NULL
                    OR expires_at > CURRENT_TIMESTAMP
                )
                FOR UPDATE
            """),
            {
                "file_id": data.file_id,
                "owner_id": user["id"]
            }
        ).mappings().all()
        existing_recipient_ids = {
            share["recipient_id"] for share in active_shares
        }
        already_shared_count = len(recipient_ids & existing_recipient_ids)
        updated_recipient_ids = set()
        new_recipient_ids = set()

        shares_by_recipient = {}
        for share in active_shares:
            shares_by_recipient.setdefault(share["recipient_id"], []).append(
                share
            )

        for recipient_id in sorted(recipient_ids):
            existing_shares = shares_by_recipient.get(recipient_id, [])
            if existing_shares:
                if any(
                    share["permission"] != data.permission
                    or share["expires_at"] != data.expires_at
                    for share in existing_shares
                ):
                    conn.execute(
                        text("""
                            UPDATE file_shares
                            SET permission = :permission,
                                expires_at = :expires_at
                            WHERE file_id = :file_id
                            AND owner_id = :owner_id
                            AND recipient_id = :recipient_id
                            AND revoked_at IS NULL
                        """),
                        {
                            "file_id": data.file_id,
                            "owner_id": user["id"],
                            "recipient_id": recipient_id,
                            "permission": data.permission,
                            "expires_at": data.expires_at
                        }
                    )
                    updated_recipient_ids.add(recipient_id)
                continue

            conn.execute(
                text("""
                    INSERT INTO file_shares (
                        file_id,
                        owner_id,
                        recipient_id,
                        permission,
                        expires_at
                    )
                    VALUES (
                        :file_id,
                        :owner_id,
                        :recipient_id,
                        :permission,
                        :expires_at
                    )
                """),
                {
                    "file_id": data.file_id,
                    "owner_id": user["id"],
                    "recipient_id": recipient_id,
                    "permission": data.permission,
                    "expires_at": data.expires_at
                }
            )

            create_notification(
                conn=conn,
                user_id=recipient_id,
                actor_id=user["id"],
                file_id=data.file_id,
                message=(
                    f'{user["name"]} shared a file with '
                    f'"{team["name"]}". Permission: {data.permission}'
                ),
                notification_type="file_shared"
            )
            new_recipient_ids.add(recipient_id)

    shared_count = len(new_recipient_ids)
    updated_count = len(updated_recipient_ids)
    record_activity(
        user_id=user["id"],
        action="FILE_SHARE_WITH_TEAM",
        file_id=data.file_id,
        details=(
            f"Shared with team {team['id']}; "
            f"New recipients: {shared_count}; "
            f"Already had access: {already_shared_count}; "
            f"Access updated: {updated_count}; "
            f"Permission: {data.permission}; "
            f"Expires at: {data.expires_at or 'never'}"
        )
    )
    detect_suspicious_sharing(user["id"])

    return {
        "message": (
            f"File shared with {shared_count} team members"
            if shared_count
            else "No new team members received access"
        ),
        "file_id": data.file_id,
        "team_id": team["id"],
        "team_member_count": len(recipient_ids),
        "shared_count": shared_count,
        "already_shared_count": already_shared_count,
        "updated_count": updated_count,
        "permission": data.permission,
        "expires_at": data.expires_at
    }


# SHARE FILE API
# Only Individual and Team users can share.
# Admin and Guest users cannot share.

@router.post("/shares")
def share_file(
    data: ShareRequest,
    user=Depends(get_current_user)
):

    check_sharing_permission(user, SHARING_ROLES)

    if data.expires_at is not None:

        if data.expires_at.tzinfo is None:
            raise HTTPException(
                400,
                "Expiry date must include timezone"
            )

        if data.expires_at <= datetime.now(timezone.utc):
            raise HTTPException(
                400,
                "Expiry date must be in the future"
            )

    if data.share_with_team:
        return share_file_with_team(data, user)

    if not data.recipient_email:
        raise HTTPException(
            400,
            "Recipient email is required for an individual share"
        )

    with engine.begin() as conn:

        # CHECK FILE OWNERSHIP

        file = conn.execute(
            text("""
                SELECT id FROM file_records
                WHERE id = :file_id
                AND owner_id = :owner_id
                FOR UPDATE
            """),
            {
                "file_id": data.file_id,
                "owner_id": user["id"]
            }
        ).first()

        if not file:
            raise HTTPException(
                404,
                "File not found or you are not the owner"
            )

        # FIND RECIPIENT

        recipient = conn.execute(
            text("""
                SELECT id, name, role
                FROM users
                WHERE email = :email
            """),
            {"email": data.recipient_email}
        ).mappings().first()

        if not recipient:
            raise HTTPException(
                404,
                "Recipient user not found"
            )

        # PREVENT SHARING WITH SELF

        if recipient["id"] == user["id"]:
            raise HTTPException(
                400,
                "You cannot share a file with yourself"
            )

        # ADMIN CANNOT BE A SHARE RECIPIENT

        if recipient["role"] == "admin":
            raise HTTPException(
                403,
                "Files cannot be shared with admin accounts"
            )

        # CHECK EXISTING SHARE

        existing = conn.execute(
            text("""
                SELECT id FROM file_shares
                WHERE file_id = :file_id
                AND recipient_id = :recipient_id
                AND revoked_at IS NULL
                AND (
                    expires_at IS NULL
                    OR expires_at > CURRENT_TIMESTAMP
                )
                FOR UPDATE
            """),
            {
                "file_id": data.file_id,
                "recipient_id": recipient["id"]
            }
        ).first()

        if existing:
            raise HTTPException(
                409,
                "File is already shared with this user"
            )

        # INSERT FILE SHARE

        result = conn.execute(
            text("""
                INSERT INTO file_shares (
                    file_id,
                    owner_id,
                    recipient_id,
                    permission,
                    expires_at
                )
                VALUES (
                    :file_id,
                    :owner_id,
                    :recipient_id,
                    :permission,
                    :expires_at
                )
                RETURNING id
            """),
            {
                "file_id": data.file_id,
                "owner_id": user["id"],
                "recipient_id": recipient["id"],
                "permission": data.permission,
                "expires_at": data.expires_at
            }
        )

        share_id = result.scalar_one()

        # NOTIFY RECIPIENT

        create_notification(
            conn=conn,
            user_id=recipient["id"],
            actor_id=user["id"],
            file_id=data.file_id,
            message=(
                f"{user['name']} shared a file with you. "
                f"Permission: {data.permission}"
            ),
            notification_type="file_shared"
        )

    # RECORD ACTIVITY

    record_activity(
        user_id=user["id"],
        action="FILE_SHARE",
        file_id=data.file_id,
        details=(
            f"Shared with {data.recipient_email}; "
            f"Permission: {data.permission}; "
            f"Share ID: {share_id}"
        )
    )

    # CHECK SUSPICIOUS SHARING

    detect_suspicious_sharing(user["id"])

    return {
        "message": "File shared successfully",
        "share_id": share_id,
        "file_id": data.file_id,
        "recipient": data.recipient_email,
        "permission": data.permission,
        "notification": "Notification sent successfully"
    }


# LIST SHARES CREATED BY THE CURRENT USER
@router.get("/shares/mine")
def get_my_shares(user=Depends(get_current_user)):

    check_sharing_permission(user, SHARING_ROLES)

    with engine.connect() as conn:
        shares = conn.execute(
            text("""
                SELECT
                    fs.id AS share_id,
                    fs.file_id,
                    fr.original_filename,
                    recipient.name AS recipient_name,
                    recipient.email AS recipient_email,
                    fs.permission,
                    fs.created_at,
                    fs.expires_at,
                    fs.revoked_at,
                    CASE
                        WHEN fs.revoked_at IS NOT NULL THEN 'revoked'
                        WHEN fs.expires_at IS NOT NULL
                            AND fs.expires_at <= CURRENT_TIMESTAMP
                            THEN 'expired'
                        ELSE 'active'
                    END AS status
                FROM file_shares fs
                JOIN file_records fr ON fr.id = fs.file_id
                JOIN users recipient ON recipient.id = fs.recipient_id
                WHERE fs.owner_id = :user_id
                ORDER BY fs.created_at DESC, fs.id DESC
            """),
            {"user_id": user["id"]}
        ).mappings().all()

    return [dict(share) for share in shares]


# GET FILES SHARED WITH ME
# Individual, Team and Guest users can access their shared list.

@router.get("/shared-with-me")
def get_shared_files(user=Depends(get_current_user)):

    check_sharing_permission(user, ACCESS_ROLES)

    with engine.connect() as conn:

        shares = conn.execute(
            text("""
                SELECT
                    fs.id AS share_id,
                    fs.file_id,
                    fr.original_filename,
                    fr.content_type,
                    fr.file_size,
                    fs.permission,
                    fs.expires_at,
                    u.name AS shared_by
                FROM file_shares fs
                JOIN file_records fr
                    ON fs.file_id = fr.id
                JOIN users u
                    ON fs.owner_id = u.id
                WHERE fs.recipient_id = :user_id
                AND fs.revoked_at IS NULL
                AND (
                    fs.expires_at IS NULL
                    OR fs.expires_at > CURRENT_TIMESTAMP
                )
                ORDER BY fs.created_at DESC
            """),
            {"user_id": user["id"]}
        ).mappings().all()

    return [dict(share) for share in shares]


# ACCESS SHARED FILE API
# Guest users can access only files shared with them.
# Admin cannot access files through this recipient endpoint.

@router.get("/shares/{share_id}/access")
def access_shared_file(
    share_id: int,
    user=Depends(get_current_user)
):

    check_sharing_permission(user, ACCESS_ROLES)

    with engine.connect() as conn:

        share = conn.execute(
            text("""
                SELECT
                    fs.permission,
                    fs.file_id,
                    fr.original_filename,
                    fr.stored_filename,
                    fr.content_type,
                    fr.encryption_nonce,
                    fr.encryption_key_version
                FROM file_shares fs
                JOIN file_records fr
                    ON fs.file_id = fr.id
                WHERE fs.id = :share_id
                AND fs.recipient_id = :user_id
                AND fs.revoked_at IS NULL
                AND (
                    fs.expires_at IS NULL
                    OR fs.expires_at > CURRENT_TIMESTAMP
                )
            """),
            {
                "share_id": share_id,
                "user_id": user["id"]
            }
        ).mappings().first()

    if not share:

        record_activity(
            user_id=user["id"],
            action="SHARED_FILE_ACCESS",
            details=f"Share ID: {share_id}; Access denied or expired",
            status="failed"
        )

        raise HTTPException(
            404,
            "Shared file not found or access expired"
        )

    if not share["encryption_nonce"]:

        record_activity(
            user_id=user["id"],
            action="SHARED_FILE_ACCESS",
            file_id=share["file_id"],
            details="Encryption information unavailable",
            status="failed"
        )

        raise HTTPException(
            500,
            "Encryption information unavailable"
        )

    try:

        encrypted_data = download_from_s3(
            share["stored_filename"]
        )

        if encrypted_data is None:
            raise HTTPException(
                404,
                "File not found in AWS S3"
            )

        decrypted_data = decrypt_file(
            encrypted_data,
            share["encryption_nonce"],
            share["encryption_key_version"] or 1
        )

        disposition = (
            "inline"
            if share["permission"] == "view"
            else "attachment"
        )

        safe_filename = share["original_filename"].replace('"', "")
        encoded_filename = quote(safe_filename)

        record_activity(
            user_id=user["id"],
            action="SHARED_FILE_ACCESS",
            file_id=share["file_id"],
            details=(
                f"Share ID: {share_id}; "
                f"Permission: {share['permission']}"
            )
        )

        return Response(
            content=decrypted_data,
            media_type=share["content_type"],
            headers={
                "Content-Disposition":
                    f"{disposition}; filename*=UTF-8''{encoded_filename}",
                "X-Content-Type-Options": "nosniff",
                "Cache-Control": "no-store"
            }
        )

    except (InvalidTag, ValueError):

        record_activity(
            user_id=user["id"],
            action="SHARED_FILE_ACCESS",
            file_id=share["file_id"],
            details=(
                f"Share ID: {share_id}; "
                "Integrity verification failed"
            ),
            status="failed"
        )

        raise HTTPException(
            500,
            "File integrity verification failed"
        )

    except HTTPException:
        raise

    except Exception as e:

        print("Shared file access error:", e)

        record_activity(
            user_id=user["id"],
            action="SHARED_FILE_ACCESS",
            file_id=share["file_id"],
            details=(
                f"Share ID: {share_id}; "
                "Unable to access file"
            ),
            status="failed"
        )

        raise HTTPException(
            500,
            "Unable to access shared file"
        )


# ADMIN: VIEW ALL SHARING RECORDS
# Admin can monitor sharing but cannot create shares.

@router.get("/admin/shares")
def admin_view_shares(user=Depends(get_current_user)):

    if user["role"] != "admin":

        record_activity(
            user_id=user["id"],
            action="UNAUTHORIZED_ADMIN_SHARING_VIEW",
            details="Non-admin attempted to view all sharing records",
            status="failed"
        )

        raise HTTPException(
            403,
            "Admin access required"
        )

    with engine.connect() as conn:

        shares = conn.execute(
            text("""
                SELECT
                    fs.id AS share_id,
                    fs.file_id,
                    fr.original_filename,
                    owner.name AS owner_name,
                    owner.email AS owner_email,
                    recipient.name AS recipient_name,
                    recipient.email AS recipient_email,
                    recipient.role AS recipient_role,
                    fs.permission,
                    fs.created_at,
                    fs.expires_at,
                    fs.revoked_at
                FROM file_shares fs
                JOIN file_records fr
                    ON fs.file_id = fr.id
                JOIN users owner
                    ON fs.owner_id = owner.id
                JOIN users recipient
                    ON fs.recipient_id = recipient.id
                ORDER BY fs.created_at DESC
            """)
        ).mappings().all()

    return [dict(share) for share in shares]


# REVOKE SHARED FILE ACCESS
# Individual/Team: revoke own shares.
# Admin: revoke any share.
# Guest: cannot revoke shares.

@router.delete("/shares/{share_id}")
def revoke_share(
    share_id: int,
    user=Depends(get_current_user)
):

    if user["role"] not in ("individual", "team", "admin"):

        record_activity(
            user_id=user["id"],
            action="UNAUTHORIZED_SHARE_REVOCATION",
            details=f"Role {user['role']} attempted to revoke a share",
            status="failed"
        )

        raise HTTPException(
            403,
            "You do not have permission to revoke sharing"
        )

    with engine.begin() as conn:

        if user["role"] == "admin":

            result = conn.execute(
                text("""
                    UPDATE file_shares
                    SET revoked_at = CURRENT_TIMESTAMP
                    WHERE id = :share_id
                    AND revoked_at IS NULL
                    RETURNING id, file_id, owner_id
                """),
                {"share_id": share_id}
            ).mappings().first()

        else:

            result = conn.execute(
                text("""
                    UPDATE file_shares
                    SET revoked_at = CURRENT_TIMESTAMP
                    WHERE id = :share_id
                    AND owner_id = :owner_id
                    AND revoked_at IS NULL
                    RETURNING id, file_id, owner_id
                """),
                {
                    "share_id": share_id,
                    "owner_id": user["id"]
                }
            ).mappings().first()

    if not result:
        raise HTTPException(
            404,
            "Share not found or already revoked"
        )

    record_activity(
        user_id=user["id"],
        action="SHARE_REVOKE",
        file_id=result["file_id"],
        details=(
            f"Sharing revoked; Share ID: {share_id}; "
            f"Performed by role: {user['role']}"
        )
    )

    return {
        "message": "File sharing revoked successfully",
        "share_id": share_id,
        "access": "Revoked",
        "performed_by": user["role"]
    }
