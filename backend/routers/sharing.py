import hashlib
import secrets
from uuid import uuid4
from datetime import timedelta

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    Header,
    HTTPException,
    Request,
    status,
)
from fastapi.responses import JSONResponse, Response
from sqlalchemy import func
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from access_control import active_file_grant, as_utc, is_expired, utc_now
from database import SessionLocal
from models import (
    FileModel,
    FileShareGrant,
    FileShareLink,
    ShareLinkDownloadLimit,
    Organization,
    User,
)
from routers.auth import get_current_user
from routers.files import download_db_file, inline_preview_response, is_stored_file_available
from schemas import FileShareLinkCreate, UserFileShareCreate
from audit import record_audit_event
from user_notifications import notify_user


router = APIRouter(prefix="/files", tags=["File Sharing"])


def _organization_details(db: Session, owner_id: int) -> dict[str, int]:
    organization = db.query(Organization.id).filter(
        Organization.owner_id == owner_id
    ).first()
    return {"organization_id": organization[0]} if organization else {}


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _owner_file(db: Session, file_id: int, owner_id: int) -> FileModel:
    db_file = db.query(FileModel).filter(FileModel.id == file_id).first()
    if db_file is None or db_file.owner_id != owner_id:
        raise HTTPException(status_code=404, detail="File not found")
    return db_file


def _active_share_link(
    db: Session,
    token: str | None
) -> tuple[FileShareLink, FileModel]:
    if not token or len(token) > 128:
        raise HTTPException(status_code=404, detail="Share link not found")

    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    share_link = db.query(FileShareLink).filter(
        FileShareLink.token_hash == token_hash
    ).first()
    if share_link is None or share_link.revoked_at is not None:
        raise HTTPException(status_code=404, detail="Share link not found")
    if is_expired(share_link.expires_at):
        raise HTTPException(
            status_code=status.HTTP_410_GONE,
            detail="This share link has expired"
        )

    db_file = db.query(FileModel).filter(
        FileModel.id == share_link.file_id
    ).first()
    if db_file is None:
        raise HTTPException(status_code=404, detail="Share link not found")
    owner = db.query(User).filter(
        User.id == db_file.owner_id,
        User.is_active.is_(True)
    ).first()
    if owner is None:
        raise HTTPException(status_code=404, detail="Share link not found")

    if share_link.parent_grant_id is not None:
        parent_grant = db.query(FileShareGrant).filter(
            FileShareGrant.id == share_link.parent_grant_id,
            FileShareGrant.file_id == share_link.file_id
        ).first()
        if (
            parent_grant is None
            or parent_grant.revoked_at is not None
            or parent_grant.permission != "download_and_reshare"
            or parent_grant.owner_id != db_file.owner_id
            or is_expired(parent_grant.expires_at)
        ):
            raise HTTPException(status_code=404, detail="Share link not found")

    return share_link, db_file


@router.post("/{file_id}/shares/users", status_code=status.HTTP_201_CREATED)
def create_user_share(
    file_id: int,
    share_data: UserFileShareCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    request: Request = None,
    background_tasks: BackgroundTasks = None,
):
    if current_user.role == "admin":
        raise HTTPException(status_code=403, detail="Administrators cannot share user files")
    db_file = _owner_file(db, file_id, current_user.id)
    if not is_stored_file_available(db_file.file_path):
        raise HTTPException(
            status_code=409,
            detail="File cannot be shared because encrypted data is missing"
        )
    recipient = db.query(User).filter(
        func.lower(User.email) == str(share_data.email).lower(),
        User.is_active.is_(True)
    ).first()
    if recipient is None:
        raise HTTPException(status_code=404, detail="Active recipient not found")
    if recipient.id == current_user.id:
        raise HTTPException(status_code=400, detail="You already own this file")

    now = utc_now()
    expires_at = now + timedelta(hours=share_data.expires_in_hours)
    grant = db.query(FileShareGrant).filter(
        FileShareGrant.file_id == db_file.id,
        FileShareGrant.recipient_id == recipient.id
    ).first()
    try:
        if grant is None:
            grant = FileShareGrant(
                file_id=db_file.id,
                owner_id=current_user.id,
                recipient_id=recipient.id,
                permission=share_data.permission,
                expires_at=expires_at
            )
            db.add(grant)
            db.flush()
        else:
            db.query(FileShareLink).filter(
                FileShareLink.parent_grant_id == grant.id,
                FileShareLink.revoked_at.is_(None)
            ).update(
                {FileShareLink.revoked_at: now},
                synchronize_session=False
            )
            grant.owner_id = current_user.id
            grant.permission = share_data.permission
            grant.expires_at = expires_at
            grant.revoked_at = None
        db.commit()
        db.refresh(grant)
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Could not grant file access"
        ) from exc
    record_audit_event(
        "FILE_SHARE_CREATED",
        user_id=current_user.id,
        user_email=current_user.email,
        details={
            "grant_id": grant.id,
            "file_id": db_file.id,
            "recipient_id": recipient.id,
            "recipient_email": recipient.email,
            "permission": grant.permission,
            **_organization_details(db, db_file.owner_id),
        },
        request=request,
    )
    if background_tasks is not None:
        notify_user(
            user_id=recipient.id,
            recipient_email=recipient.email,
            category="file_share",
            title="A file was shared with you",
            message=(
                f"{current_user.email} shared {db_file.filename} with you. "
                f"Access expires at {grant.expires_at.isoformat()}."
            ),
            dedupe_key=f"file-share:{grant.id}:{int(now.timestamp())}",
            evidence={
                "file_id": db_file.id,
                "filename": db_file.filename,
                "permission": grant.permission,
                "expires_at": grant.expires_at.isoformat(),
            },
            background_tasks=background_tasks,
        )

    return {
        "grant_id": grant.id,
        "file_id": db_file.id,
        "recipient_email": recipient.email,
        "permission": grant.permission,
        "expires_at": grant.expires_at
    }


@router.post("/{file_id}/shares/links", status_code=status.HTTP_201_CREATED)
def create_share_link(
    file_id: int,
    link_data: FileShareLinkCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    request: Request = None,
    background_tasks: BackgroundTasks = None,
):
    if current_user.role == "admin":
        raise HTTPException(status_code=403, detail="Administrators cannot share user files")
    db_file = db.query(FileModel).filter(FileModel.id == file_id).first()
    if db_file is None:
        raise HTTPException(status_code=404, detail="File not found")
    if not is_stored_file_available(db_file.file_path):
        raise HTTPException(
            status_code=409,
            detail="File cannot be shared because encrypted data is missing"
        )

    parent_grant = None
    if db_file.owner_id != current_user.id:
        parent_grant = active_file_grant(db, db_file.id, current_user.id)
        if (
            parent_grant is None
            or parent_grant.owner_id != db_file.owner_id
            or parent_grant.permission != "download_and_reshare"
        ):
            raise HTTPException(status_code=404, detail="File not found")

    now = utc_now()
    expires_at = now + timedelta(hours=link_data.expires_in_hours)
    if parent_grant is not None and as_utc(parent_grant.expires_at) < expires_at:
        expires_at = as_utc(parent_grant.expires_at)

    raw_token = secrets.token_urlsafe(32)
    share_link = FileShareLink(
        file_id=db_file.id,
        created_by_id=current_user.id,
        parent_grant_id=parent_grant.id if parent_grant else None,
        token_hash=hashlib.sha256(raw_token.encode("utf-8")).hexdigest(),
        permission=link_data.permission,
        expires_at=expires_at
    )
    try:
        db.add(share_link)
        db.flush()
        if link_data.max_downloads is not None:
            db.add(ShareLinkDownloadLimit(
                link_id=share_link.id,
                max_downloads=link_data.max_downloads,
                download_count=0,
            ))
        db.commit()
        db.refresh(share_link)
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Could not create share link"
        ) from exc
    record_audit_event(
        "FILE_SHARE_LINK_CREATED",
        user_id=current_user.id,
        user_email=current_user.email,
        details={
            "link_id": share_link.id,
            "file_id": db_file.id,
            **_organization_details(db, db_file.owner_id),
        },
        request=request,
    )

    return {
        "link_id": share_link.id,
        "file_id": db_file.id,
        "token": raw_token,
        "expires_at": share_link.expires_at,
        "permission": share_link.permission,
        "max_downloads": link_data.max_downloads,
    }


@router.get("/{file_id}/shares")
def get_file_shares(
    file_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    if current_user.role == "admin":
        raise HTTPException(status_code=403, detail="Administrators cannot manage user shares")
    db_file = db.query(FileModel).filter(FileModel.id == file_id).first()
    if db_file is None:
        raise HTTPException(status_code=404, detail="File not found")

    is_owner = db_file.owner_id == current_user.id
    grant = None if is_owner else active_file_grant(db, file_id, current_user.id)
    if not is_owner and (
        grant is None or grant.permission != "download_and_reshare"
    ):
        raise HTTPException(status_code=404, detail="File not found")

    grant_query = db.query(FileShareGrant, User.email).join(
        User,
        User.id == FileShareGrant.recipient_id
    ).filter(
        FileShareGrant.file_id == file_id,
        FileShareGrant.revoked_at.is_(None)
    )
    if not is_owner:
        grant_query = grant_query.filter(FileShareGrant.id == grant.id)
    grants = [
        {
            "grant_id": item.id,
            "recipient_email": recipient_email,
            "permission": item.permission,
            "expires_at": item.expires_at,
        }
        for item, recipient_email in grant_query.all()
        if not is_expired(item.expires_at)
    ]

    link_query = db.query(FileShareLink).filter(
        FileShareLink.file_id == file_id,
        FileShareLink.revoked_at.is_(None)
    )
    if not is_owner:
        link_query = link_query.filter(
            FileShareLink.created_by_id == current_user.id,
            FileShareLink.parent_grant_id == grant.id
        )
    active_links = [
        item for item in link_query.all() if not is_expired(item.expires_at)
    ]
    limits = {
        item.link_id: item
        for item in db.query(ShareLinkDownloadLimit).filter(
            ShareLinkDownloadLimit.link_id.in_(
                [item.id for item in active_links] or [-1]
            )
        ).all()
    }
    links = [{
        "link_id": item.id,
        "expires_at": item.expires_at,
        "created_by_id": item.created_by_id,
        "permission": item.permission,
        "max_downloads": (
            limits[item.id].max_downloads if item.id in limits else None
        ),
        "download_count": (
            limits[item.id].download_count if item.id in limits else 0
        ),
    } for item in active_links]

    return {"grants": grants if is_owner else [], "links": links}


@router.delete("/{file_id}/shares/users/{grant_id}", status_code=status.HTTP_204_NO_CONTENT)
def revoke_user_share(
    file_id: int,
    grant_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    request: Request = None,
):
    if current_user.role == "admin":
        raise HTTPException(status_code=403, detail="Administrators cannot manage user shares")
    _owner_file(db, file_id, current_user.id)
    grant = db.query(FileShareGrant).filter(
        FileShareGrant.id == grant_id,
        FileShareGrant.file_id == file_id
    ).first()
    if grant is None:
        raise HTTPException(status_code=404, detail="Share grant not found")
    if grant.revoked_at is None:
        now = utc_now()
        grant.revoked_at = now
        db.query(FileShareLink).filter(
            FileShareLink.parent_grant_id == grant.id,
            FileShareLink.revoked_at.is_(None)
        ).update(
            {FileShareLink.revoked_at: now},
            synchronize_session=False
        )
        try:
            db.commit()
        except SQLAlchemyError as exc:
            db.rollback()
            raise HTTPException(
                status_code=500,
                detail="Could not revoke file access"
            ) from exc
    record_audit_event(
        "FILE_SHARE_REVOKED",
        user_id=current_user.id,
        user_email=current_user.email,
        details={
            "grant_id": grant.id,
            "file_id": file_id,
            **_organization_details(db, current_user.id),
        },
        request=request,
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/{file_id}/shares/links/{link_id}", status_code=status.HTTP_204_NO_CONTENT)
def revoke_share_link(
    file_id: int,
    link_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    request: Request = None,
):
    if current_user.role == "admin":
        raise HTTPException(status_code=403, detail="Administrators cannot manage user shares")
    db_file = db.query(FileModel).filter(FileModel.id == file_id).first()
    share_link = db.query(FileShareLink).filter(
        FileShareLink.id == link_id,
        FileShareLink.file_id == file_id
    ).first()
    if db_file is None or share_link is None:
        raise HTTPException(status_code=404, detail="Share link not found")
    if db_file.owner_id != current_user.id and share_link.created_by_id != current_user.id:
        raise HTTPException(status_code=404, detail="Share link not found")
    if share_link.revoked_at is None:
        share_link.revoked_at = utc_now()
        try:
            db.commit()
        except SQLAlchemyError as exc:
            db.rollback()
            raise HTTPException(
                status_code=500,
                detail="Could not revoke share link"
            ) from exc
    record_audit_event(
        "FILE_SHARE_LINK_REVOKED",
        user_id=current_user.id,
        user_email=current_user.email,
        details={
            "link_id": link_id,
            "file_id": file_id,
            **_organization_details(db, db_file.owner_id),
        },
        request=request,
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/shared")
def get_shared_link_details(
    db: Session = Depends(get_db),
    share_token: str | None = Header(default=None, alias="X-Share-Token"),
    request: Request = None,
    background_tasks: BackgroundTasks = None,
):
    share_link, db_file = _active_share_link(db, share_token)
    record_audit_event(
        "FILE_SHARE_LINK_ACCESSED",
        details={
            "file_id": db_file.id,
            "link_id": share_link.id,
            "created_by_id": share_link.created_by_id,
            "owner_id": db_file.owner_id,
            **_organization_details(db, db_file.owner_id),
        },
        request=request,
    )
    owner = db.query(User).filter(User.id == db_file.owner_id).first()
    if owner is not None and background_tasks is not None:
        notify_user(
            user_id=owner.id,
            recipient_email=owner.email,
            category="share_access",
            title="A shared link was accessed",
            message=f"A shared link for {db_file.filename} was opened.",
            dedupe_key=f"share-access:{share_link.id}:{uuid4().hex}",
            evidence={"file_id": db_file.id, "link_id": share_link.id},
            background_tasks=background_tasks,
        )
    return JSONResponse(
        content={
            "filename": db_file.filename,
            "permission": share_link.permission,
            "expires_at": share_link.expires_at.isoformat()
        },
        headers={"Cache-Control": "no-store"}
    )


@router.get("/shared/download")
def download_shared_file(
    db: Session = Depends(get_db),
    share_token: str | None = Header(default=None, alias="X-Share-Token"),
    request: Request = None,
    background_tasks: BackgroundTasks = None,
):
    share_link, db_file = _active_share_link(db, share_token)
    if share_link.permission == "view":
        raise HTTPException(
            status_code=403,
            detail="This share link is view-only",
        )
    download_limit = db.query(ShareLinkDownloadLimit).filter(
        ShareLinkDownloadLimit.link_id == share_link.id
    ).with_for_update().first()
    if (
        download_limit is not None
        and download_limit.download_count >= download_limit.max_downloads
    ):
        raise HTTPException(
            status_code=410,
            detail="This share link has reached its download limit",
        )

    response = download_db_file(db_file)
    if download_limit is not None:
        download_limit.download_count += 1
        db.commit()
    record_audit_event(
        "FILE_SHARE_LINK_DOWNLOADED",
        status="success",
        details={
            "file_id": db_file.id,
            "filename": db_file.filename,
            "link_id": share_link.id,
            "owner_id": db_file.owner_id,
            "download_count": (
                download_limit.download_count if download_limit else None
            ),
            "max_downloads": (
                download_limit.max_downloads if download_limit else None
            ),
            **_organization_details(db, db_file.owner_id),
        },
        request=request,
    )
    owner = db.query(User).filter(User.id == db_file.owner_id).first()
    if owner is not None and background_tasks is not None:
        notify_user(
            user_id=owner.id,
            recipient_email=owner.email,
            category="file_download",
            title="A shared file was downloaded",
            message=f"{db_file.filename} was downloaded through a share link.",
            dedupe_key=f"share-download:{share_link.id}:{uuid4().hex}",
            evidence={"file_id": db_file.id, "link_id": share_link.id},
            background_tasks=background_tasks,
        )
    return response


@router.get("/shared/view")
def view_shared_file(
    db: Session = Depends(get_db),
    share_token: str | None = Header(default=None, alias="X-Share-Token"),
    request: Request = None,
):
    share_link, db_file = _active_share_link(db, share_token)
    if share_link.permission != "view":
        raise HTTPException(status_code=403, detail="This share link does not permit viewing")
    response = inline_preview_response(db_file)
    record_audit_event(
        "FILE_SHARE_LINK_VIEWED",
        status="success",
        details={
            "file_id": db_file.id,
            "filename": db_file.filename,
            "link_id": share_link.id,
            "owner_id": db_file.owner_id,
            **_organization_details(db, db_file.owner_id),
        },
        request=request,
    )
    return response
