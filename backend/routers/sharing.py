import hashlib
import secrets
from datetime import datetime, timezone
from html import escape
from pathlib import Path
from os import getenv
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response
from pydantic import BaseModel, field_validator
from sqlalchemy.orm import Session
from sqlalchemy import desc

from database import get_db
from models import (
    File,
    Share,
    ShareAccess,
    User,
    Notification,
    OrganizationMembership
)
from dependencies import get_current_user
from cloud_storage import download_from_cloud
from encryption import decrypt_file
from email_service import send_share_email


router = APIRouter(
    prefix="/api/sharing",
    tags=["Secure File Sharing"]
)


# ==================================================
# REQUEST SCHEMAS
# ==================================================

class CreateShareRequest(BaseModel):
    permission: str = "download"
    expires_at: datetime | None = None

    @field_validator("permission")
    @classmethod
    def validate_permission(cls, value):
        value = value.lower()

        if value not in ["view", "download"]:
            raise ValueError("Permission must be view or download")

        return value


class DirectShareRequest(CreateShareRequest):
    recipient_email: str


class EmailShareRequest(CreateShareRequest):
    recipient_email: str


# ==================================================
# HELPERS
# ==================================================

def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def normalize_expiry(value: datetime) -> datetime:
    if value.tzinfo is None:
        value = value.replace(tzinfo=ZoneInfo("Asia/Kolkata"))

    return value.astimezone(timezone.utc).replace(tzinfo=None)


def get_expiry(value):
    if not value:
        return None

    expiry = normalize_expiry(value)

    if expiry <= datetime.now(timezone.utc).replace(tzinfo=None):
        raise HTTPException(
            status_code=400,
            detail="Expiry time must be in the future"
        )

    return expiry


def check_share_status(share: Share):
    if share.is_revoked:
        raise HTTPException(
            status_code=403,
            detail="This share has been revoked"
        )

    now_utc = datetime.now(timezone.utc).replace(tzinfo=None)

    if share.expires_at and share.expires_at <= now_utc:
        raise HTTPException(
            status_code=403,
            detail="This share has expired"
        )


def get_shareable_file(
    db: Session,
    file_id: int,
    current_user: User
):
    file_record = db.query(File).filter(
        File.id == file_id
    ).first()

    if not file_record:
        raise HTTPException(
            status_code=404,
            detail="File not found"
        )

    # Personal files can only be shared by their owner.
    if file_record.organization_id is None:
        if file_record.user_id != current_user.id:
            raise HTTPException(
                status_code=403,
                detail="You cannot share this file"
            )

        return file_record

    # Organization files require active membership.
    membership = db.query(OrganizationMembership).filter(
        OrganizationMembership.organization_id == file_record.organization_id,
        OrganizationMembership.user_id == current_user.id,
        OrganizationMembership.status == "active"
    ).first()

    if not membership:
        raise HTTPException(
            status_code=403,
            detail="You are not an active organization member"
        )

    # Organization admins can share all organization files.
    # Members can share only files uploaded by themselves.
    if (
        membership.role != "Organization Admin"
        and file_record.user_id != current_user.id
    ):
        raise HTTPException(
            status_code=403,
            detail="You can only share files uploaded by you"
        )

    return file_record


def get_file_content(file_record: File):
    try:
        encrypted_data = download_from_cloud(file_record.storage_key)
    except Exception:
        raise HTTPException(
            status_code=502,
            detail="Could not retrieve file from cloud storage"
        )

    if not encrypted_data:
        raise HTTPException(
            status_code=404,
            detail="File data is empty"
        )

    try:
        return decrypt_file(encrypted_data)
    except Exception:
        raise HTTPException(
            status_code=500,
            detail="Could not decrypt file"
        )


def log_share_access(
    db: Session,
    share: Share,
    request: Request,
    action: str
):
    access = ShareAccess(
        share_id=share.id,
        action=action,
        ip_address=request.client.host if request.client else None
    )

    db.add(access)


def file_response(file_record: File, content: bytes, inline: bool = False):
    filename = Path(file_record.original_filename).name
    disposition = "inline" if inline else "attachment"

    return Response(
        content=content,
        media_type=file_record.content_type or "application/octet-stream",
        headers={
            "Content-Disposition": f'{disposition}; filename="{filename}"',
            "X-Content-Type-Options": "nosniff"
        }
    )


# ==================================================
# CREATE A COPYABLE SHARE LINK
# ==================================================

@router.post("/create/{file_id}")
def create_share(
    file_id: int,
    data: CreateShareRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    file_record = get_shareable_file(db, file_id, current_user)

    raw_token = secrets.token_urlsafe(32)

    share = Share(
        file_id=file_record.id,
        owner_id=current_user.id,
        recipient_user_id=None,
        token_hash=hash_token(raw_token),
        permission=data.permission,
        expires_at=get_expiry(data.expires_at),
        is_revoked=False
    )

    try:
        db.add(share)
        db.commit()
        db.refresh(share)
    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Could not create share link"
        )

    return {
        "message": "Share link created successfully",
        "share_id": share.id,
        "file_name": file_record.original_filename,
        "permission": share.permission,
        "expires_at": share.expires_at,
        "share_token": raw_token,
        "access_endpoint": f"/api/sharing/access/{raw_token}"
    }


# ==================================================
# SHARE WITH A REGISTERED TRUSTSHARE USER
# ==================================================

@router.post("/direct/{file_id}")
def share_directly(
    file_id: int,
    data: DirectShareRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    file_record = get_shareable_file(db, file_id, current_user)

    recipient_email = data.recipient_email.strip().lower()

    if not recipient_email or "@" not in recipient_email:
        raise HTTPException(
            status_code=400,
            detail="Enter a valid recipient email"
        )

    if recipient_email == current_user.email.lower():
        raise HTTPException(
            status_code=400,
            detail="You cannot share a file with yourself"
        )

    recipient = db.query(User).filter(
        User.email == recipient_email,
        User.is_active == True
    ).first()

    if not recipient:
        raise HTTPException(
            status_code=404,
            detail=(
                "No active TrustShare account found with this email. "
                "Use an external email invitation or a sharing link instead."
            )
        )

    expiry = get_expiry(data.expires_at)

    share = Share(
        file_id=file_record.id,
        owner_id=current_user.id,
        recipient_user_id=recipient.id,
        token_hash=hash_token(secrets.token_urlsafe(32)),
        permission=data.permission,
        expires_at=expiry,
        is_revoked=False
    )

    try:
        db.add(share)
        db.flush()

        notification = Notification(
            user_id=recipient.id,
            title="New file shared with you",
            message=(
                f"{current_user.name} shared "
                f"{file_record.original_filename} with you. "
                f"Permission: {data.permission}."
            ),
            notification_type="file_shared",
            is_read=False,
            reference_type="share",
            reference_id=share.id,
            dedupe_key=f"direct-share-{share.id}-{recipient.id}"
        )

        db.add(notification)
        db.commit()
        db.refresh(share)

    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Could not share file with recipient"
        )

    return {
        "message": "File shared successfully",
        "share_id": share.id,
        "file_name": file_record.original_filename,
        "recipient": recipient.email,
        "permission": share.permission,
        "expires_at": share.expires_at
    }


# ==================================================
# EXTERNAL EMAIL INVITATION ONLY
# ==================================================

@router.post("/email/{file_id}")
def email_share(
    file_id: int,
    data: EmailShareRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    file_record = get_shareable_file(db, file_id, current_user)

    recipient_email = data.recipient_email.strip().lower()

    if not recipient_email or "@" not in recipient_email:
        raise HTTPException(
            status_code=400,
            detail="Enter a valid recipient email"
        )

    if recipient_email == current_user.email.lower():
        raise HTTPException(
            status_code=400,
            detail="You cannot share a file with yourself"
        )

    # Registered TrustShare accounts must use direct sharing.
    registered_user = db.query(User).filter(
        User.email == recipient_email,
        User.is_active == True
    ).first()

    if registered_user:
        raise HTTPException(
            status_code=400,
            detail=(
                "This email belongs to an existing TrustShare user. "
                "Use Share Within TrustShare instead."
            )
        )

    expiry = get_expiry(data.expires_at)
    raw_token = secrets.token_urlsafe(32)

    share = Share(
        file_id=file_record.id,
        owner_id=current_user.id,
        recipient_user_id=None,
        token_hash=hash_token(raw_token),
        permission=data.permission,
        expires_at=expiry,
        is_revoked=False
    )

    try:
        db.add(share)
        db.commit()
        db.refresh(share)
    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Could not create the guest email invitation"
        )

    base_url = getenv(
        "APP_BASE_URL",
        "http://localhost:3000"
    ).rstrip("/")

    share_url = f"{base_url}/guest-access?token={raw_token}"

    expiry_text = (
        expiry.isoformat() + " UTC"
        if expiry else "No expiry set"
    )

    access_note = (
        "Open the secure link to view the file information. "
        "You can preview the file, and download it only if the "
        "owner granted download permission."
    )

    subject = (
        f"{current_user.name} shared a file with you on TrustShare"
    )

    text_body = (
        f"{current_user.name} shared "
        f"'{file_record.original_filename}' with you.\n\n"
        f"Permission: {data.permission}\n"
        f"Expiry: {expiry_text}\n\n"
        f"{access_note}\n\n"
        f"Open the invitation: {share_url}\n\n"
        "If you believe this email was sent by mistake, "
        "you can ignore it."
    )

    safe_sender = escape(current_user.name)
    safe_filename = escape(file_record.original_filename)
    safe_permission = escape(data.permission)
    safe_expiry = escape(expiry_text)
    safe_note = escape(access_note)
    safe_url = escape(share_url, quote=True)

    html_body = f"""
    <div style="
        font-family:Arial,sans-serif;
        max-width:560px;
        margin:auto;
        color:#263238;
    ">
      <div style="
          background:#eaf7f1;
          padding:24px;
          border-radius:14px;
      ">
        <h2 style="color:#5145cd;margin-top:0">TrustShare</h2>

        <p>
          <strong>{safe_sender}</strong> shared a file with you.
        </p>

        <div style="
            background:#ffffff;
            padding:16px;
            border-radius:10px;
        ">
          <p><strong>File:</strong> {safe_filename}</p>
          <p><strong>Permission:</strong> {safe_permission}</p>
          <p><strong>Expires:</strong> {safe_expiry}</p>
        </div>

        <p>{safe_note}</p>

        <table role="presentation"
               border="0"
               cellspacing="0"
               cellpadding="0"
               style="margin:20px 0;">
          <tr>
            <td align="center"
                bgcolor="#5145cd"
                style="border-radius:8px;">
              <a href="{safe_url}"
                 style="display:inline-block;
                        background-color:#5145cd;
                        border:1px solid #5145cd;
                        border-radius:8px;
                        padding:12px 24px;
                        color:#ffffff;
                        font-family:Arial,sans-serif;
                        font-size:14px;
                        font-weight:bold;
                        text-decoration:none;
                        line-height:20px;">
                Open shared file
              </a>
            </td>
          </tr>
        </table>

        <p style="font-size:12px;color:#667085">
          If you were not expecting this email, you can ignore it.
        </p>
      </div>
    </div>
    """

    try:
        send_share_email(
            recipient_email=recipient_email,
            subject=subject,
            text_body=text_body,
            html_body=html_body
        )

    except Exception:
        try:
            share.is_revoked = True
            db.commit()
        except Exception:
            db.rollback()

        raise HTTPException(
            status_code=502,
            detail=(
                "Email could not be sent. The invitation was revoked. "
                "Check SMTP_EMAIL, SMTP_PASSWORD, and Gmail App Password settings."
            )
        )

    return {
        "message": "Guest email invitation sent successfully",
        "share_id": share.id,
        "file_name": file_record.original_filename,
        "recipient": recipient_email,
        "recipient_type": "guest",
        "permission": share.permission,
        "expires_at": share.expires_at,
        "share_url": share_url
    }


# ==================================================
# LIST FILES SHARED BY ME
# ==================================================

@router.get("/my-shares")
def get_my_shares(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    shares = db.query(Share).filter(
        Share.owner_id == current_user.id
    ).order_by(desc(Share.created_at)).all()

    results = []
    now_utc = datetime.now(timezone.utc).replace(tzinfo=None)

    for share in shares:
        file_record = db.query(File).filter(
            File.id == share.file_id
        ).first()

        recipient = None

        if share.recipient_user_id:
            recipient = db.query(User).filter(
                User.id == share.recipient_user_id
            ).first()

        is_expired = bool(
            share.expires_at and share.expires_at <= now_utc
        )

        is_active = not share.is_revoked and not is_expired

        if share.is_revoked:
            status = "Revoked"
        elif is_expired:
            status = "Expired"
        else:
            status = "Active"

        results.append({
            "share_id": share.id,
            "file_id": share.file_id,
            "file_name": (
                file_record.original_filename
                if file_record else None
            ),
            "recipient_user_id": share.recipient_user_id,
            "recipient_email": (
                recipient.email if recipient else None
            ),
            "share_type": (
                "direct" if share.recipient_user_id else "link"
            ),
            "permission": share.permission,
            "expires_at": share.expires_at,
            "is_revoked": share.is_revoked,
            "is_expired": is_expired,
            "is_active": is_active,
            "status": status,
            "created_at": share.created_at
        })

    return results


# ==================================================
# LIST FILES SHARED WITH ME
# ==================================================

@router.get("/shared-with-me")
def get_shared_with_me(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    shares = db.query(Share).filter(
        Share.recipient_user_id == current_user.id
    ).order_by(desc(Share.created_at)).all()

    results = []
    now_utc = datetime.now(timezone.utc).replace(tzinfo=None)

    for share in shares:
        file_record = db.query(File).filter(
            File.id == share.file_id
        ).first()

        owner = db.query(User).filter(
            User.id == share.owner_id
        ).first()

        is_expired = bool(
            share.expires_at and share.expires_at <= now_utc
        )

        active = not share.is_revoked and not is_expired

        results.append({
            "share_id": share.id,
            "file_id": share.file_id,
            "file_name": (
                file_record.original_filename
                if file_record else None
            ),
            "content_type": (
                file_record.content_type if file_record else None
            ),
            "file_size": (
                file_record.file_size if file_record else None
            ),
            "shared_by": owner.name if owner else "Unknown",
            "shared_by_email": owner.email if owner else None,
            "permission": share.permission,
            "expires_at": share.expires_at,
            "is_revoked": share.is_revoked,
            "is_expired": is_expired,
            "is_active": active,
            "created_at": share.created_at
        })

    return {
        "total": len(results),
        "shared_files": results
    }


# ==================================================
# ACCESS A DIRECTLY SHARED FILE
# ==================================================

@router.get("/received/{share_id}")
def access_received_file_details(
    share_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    share = db.query(Share).filter(
        Share.id == share_id,
        Share.recipient_user_id == current_user.id
    ).first()

    if not share:
        raise HTTPException(
            status_code=404,
            detail="Shared file not found"
        )

    check_share_status(share)

    file_record = db.query(File).filter(
        File.id == share.file_id
    ).first()

    if not file_record:
        raise HTTPException(
            status_code=404,
            detail="Shared file no longer exists"
        )

    return {
        "message": "Shared file information",
        "file_name": file_record.original_filename,
        "content_type": file_record.content_type,
        "file_size": file_record.file_size,
        "permission": share.permission
    }


@router.get("/received/{share_id}/preview")
def preview_received_file(
    share_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    share = db.query(Share).filter(
        Share.id == share_id,
        Share.recipient_user_id == current_user.id
    ).first()

    if not share:
        raise HTTPException(
            status_code=404,
            detail="Shared file not found"
        )

    check_share_status(share)

    file_record = db.query(File).filter(
        File.id == share.file_id
    ).first()

    if not file_record:
        raise HTTPException(
            status_code=404,
            detail="Shared file no longer exists"
        )

    content = get_file_content(file_record)
    log_share_access(db, share, request, "preview")
    db.commit()

    return file_response(file_record, content, inline=True)


@router.get("/received/{share_id}/download")
def download_received_file(
    share_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    share = db.query(Share).filter(
        Share.id == share_id,
        Share.recipient_user_id == current_user.id
    ).first()

    if not share:
        raise HTTPException(
            status_code=404,
            detail="Shared file not found"
        )

    check_share_status(share)

    if share.permission != "download":
        raise HTTPException(
            status_code=403,
            detail="The owner has not granted download permission"
        )

    file_record = db.query(File).filter(
        File.id == share.file_id
    ).first()

    if not file_record:
        raise HTTPException(
            status_code=404,
            detail="Shared file no longer exists"
        )

    content = get_file_content(file_record)
    log_share_access(db, share, request, "download")
    db.commit()

    return file_response(file_record, content)


# ==================================================
# REVOKE A SHARE
# ==================================================

@router.delete("/{share_id}")
def revoke_share(
    share_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    share = db.query(Share).filter(
        Share.id == share_id,
        Share.owner_id == current_user.id
    ).first()

    if not share:
        raise HTTPException(
            status_code=404,
            detail="Share not found"
        )

    share.is_revoked = True

    try:
        db.commit()
    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Could not revoke share"
        )

    return {
        "message": "Share revoked successfully",
        "share_id": share.id
    }


# ==================================================
# GUEST ACCESS HELPERS
# ==================================================

def get_guest_share(token: str, db: Session):
    share = db.query(Share).filter(
        Share.token_hash == hash_token(token),
        Share.recipient_user_id == None
    ).first()

    if not share:
        raise HTTPException(
            status_code=404,
            detail="Invalid share link"
        )

    check_share_status(share)

    file_record = db.query(File).filter(
        File.id == share.file_id
    ).first()

    if not file_record:
        raise HTTPException(
            status_code=404,
            detail="Shared file no longer exists"
        )

    return share, file_record


def guest_file_response(
    file_record: File,
    content: bytes,
    inline: bool
):
    filename = Path(file_record.original_filename).name
    disposition = "inline" if inline else "attachment"

    return Response(
        content=content,
        media_type=file_record.content_type or "application/octet-stream",
        headers={
            "Content-Disposition": f'{disposition}; filename="{filename}"',
            "X-Content-Type-Options": "nosniff"
        }
    )


# ==================================================
# GUEST: VERIFY LINK AND RETURN METADATA ONLY
# ==================================================

@router.get("/access/{token}")
def access_shared_file(
    token: str,
    db: Session = Depends(get_db)
):
    # This endpoint never returns file bytes.
    share, file_record = get_guest_share(token, db)

    return {
        "message": "Share link verified successfully",
        "file_name": file_record.original_filename,
        "content_type": file_record.content_type,
        "file_size": file_record.file_size,
        "permission": share.permission
    }


# ==================================================
# GUEST: PREVIEW FILE
# ==================================================

@router.get("/access/{token}/preview")
def preview_guest_file(
    token: str,
    request: Request,
    db: Session = Depends(get_db)
):
    share, file_record = get_guest_share(token, db)

    content = get_file_content(file_record)

    log_share_access(db, share, request, "view")
    db.commit()

    return guest_file_response(
        file_record,
        content,
        inline=True
    )


# ==================================================
# GUEST: DOWNLOAD FILE
# ==================================================

@router.get("/access/{token}/download")
def download_guest_file(
    token: str,
    request: Request,
    db: Session = Depends(get_db)
):
    share, file_record = get_guest_share(token, db)

    if share.permission != "download":
        raise HTTPException(
            status_code=403,
            detail=(
                "The owner has granted view-only access. "
                "Download is not permitted."
            )
        )

    content = get_file_content(file_record)

    log_share_access(db, share, request, "download")
    db.commit()

    return guest_file_response(
        file_record,
        content,
        inline=False
    )