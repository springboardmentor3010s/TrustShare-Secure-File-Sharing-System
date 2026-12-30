import uuid
from pathlib import Path

from fastapi import (
    APIRouter,
    Depends,
    UploadFile,
    File as FastAPIFile,
    HTTPException,
    Form,
    Query
)
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy.orm import Session
from sqlalchemy import desc

from database import get_db
from models import (
    File as FileModel,
    Folder as FolderModel,
    Organization,
    OrganizationMembership,
    ActivityLog
)
from dependencies import (
    get_current_user,
    detect_suspicious_downloads
)
from encryption import encrypt_file, decrypt_file
from cloud_storage import (
    upload_to_cloud,
    download_from_cloud,
    delete_from_cloud
)


router = APIRouter(
    prefix="/api/organization-files",
    tags=["Organization File Management"]
)

MAX_FILE_SIZE = 10 * 1024 * 1024

ALLOWED_TYPES = {
    "application/pdf": [".pdf"],
    "image/png": [".png"],
    "image/jpeg": [".jpg", ".jpeg"],
    "text/plain": [".txt"]
}


class FolderCreate(BaseModel):
    name: str
    parent_folder_id: int | None = None


class FileRename(BaseModel):
    new_name: str


class FileMove(BaseModel):
    folder_id: int | None


# --------------------------------------------------
# Organization membership and authorization
# --------------------------------------------------

def get_membership(db, organization_id, user_id):
    organization = db.query(Organization).filter(
        Organization.id == organization_id
    ).first()

    if not organization:
        raise HTTPException(
            status_code=404,
            detail="Organization not found"
        )

    membership = db.query(OrganizationMembership).filter(
        OrganizationMembership.organization_id == organization_id,
        OrganizationMembership.user_id == user_id,
        OrganizationMembership.status == "active"
    ).first()

    if not membership:
        raise HTTPException(
            status_code=403,
            detail="You are not an active member of this organization"
        )

    return membership


def require_org_admin(membership):
    if membership.role != "Organization Admin":
        raise HTTPException(
            status_code=403,
            detail="Only organization administrators can perform this action"
        )


def get_org_file(db, organization_id, file_id):
    file_record = db.query(FileModel).filter(
        FileModel.id == file_id,
        FileModel.organization_id == organization_id
    ).first()

    if not file_record:
        raise HTTPException(
            status_code=404,
            detail="Organization file not found"
        )

    return file_record


def get_org_folder(db, organization_id, folder_id):
    folder = db.query(FolderModel).filter(
        FolderModel.id == folder_id,
        FolderModel.organization_id == organization_id
    ).first()

    if not folder:
        raise HTTPException(
            status_code=404,
            detail="Organization folder not found"
        )

    return folder


def can_manage_file(file_record, membership, current_user):
    return (
        membership.role == "Organization Admin"
        or file_record.user_id == current_user.id
    )


def log_org_activity(
    db,
    user_id,
    action,
    description,
    file_id=None,
    folder_id=None
):
    db.add(ActivityLog(
        user_id=user_id,
        action=action,
        description=description,
        file_id=file_id,
        folder_id=folder_id
    ))


def safe_filename(filename):
    return (
        Path(filename).name
        .replace('"', "")
        .replace("\r", "")
        .replace("\n", "")
    )


# --------------------------------------------------
# Organization folders
# --------------------------------------------------

@router.post("/{organization_id}/folders")
def create_org_folder(
    organization_id: int,
    data: FolderCreate,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    get_membership(db, organization_id, current_user.id)

    folder_name = data.name.strip()

    if not folder_name or len(folder_name) > 255:
        raise HTTPException(
            status_code=400,
            detail="Folder name must contain 1â€“255 characters"
        )

    if data.parent_folder_id is not None:
        get_org_folder(
            db,
            organization_id,
            data.parent_folder_id
        )

    folder = FolderModel(
        user_id=current_user.id,
        organization_id=organization_id,
        parent_folder_id=data.parent_folder_id,
        name=folder_name
    )

    db.add(folder)
    db.flush()

    log_org_activity(
        db,
        current_user.id,
        "organization_create_folder",
        f"Created organization folder: {folder_name}",
        folder_id=folder.id
    )

    db.commit()
    db.refresh(folder)

    return {
        "message": "Organization folder created successfully",
        "folder_id": folder.id,
        "name": folder.name,
        "organization_id": organization_id
    }


@router.get("/{organization_id}/folders")
def list_org_folders(
    organization_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    get_membership(db, organization_id, current_user.id)

    folders = db.query(FolderModel).filter(
        FolderModel.organization_id == organization_id
    ).order_by(
        desc(FolderModel.created_at)
    ).all()

    return [
        {
            "id": folder.id,
            "name": folder.name,
            "parent_folder_id": folder.parent_folder_id,
            "created_at": folder.created_at
        }
        for folder in folders
    ]


@router.delete("/{organization_id}/folders/{folder_id}")
def delete_org_folder(
    organization_id: int,
    folder_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    membership = get_membership(
        db, organization_id, current_user.id
    )

    folder = get_org_folder(
        db, organization_id, folder_id
    )

    if (
        membership.role != "Organization Admin"
        and folder.user_id != current_user.id
    ):
        raise HTTPException(
            status_code=403,
            detail="You cannot delete this folder"
        )

    has_files = db.query(FileModel).filter(
        FileModel.organization_id == organization_id,
        FileModel.folder_id == folder_id
    ).first()

    has_subfolders = db.query(FolderModel).filter(
        FolderModel.organization_id == organization_id,
        FolderModel.parent_folder_id == folder_id
    ).first()

    if has_files or has_subfolders:
        raise HTTPException(
            status_code=400,
            detail="Folder is not empty. Move its contents before deleting."
        )

    log_org_activity(
        db,
        current_user.id,
        "organization_delete_folder",
        f"Deleted organization folder: {folder.name}",
        folder_id=folder.id
    )

    db.delete(folder)
    db.commit()

    return {"message": "Organization folder deleted successfully"}


# --------------------------------------------------
# Organization file upload
# --------------------------------------------------

@router.post("/{organization_id}/upload")
async def upload_org_file(
    organization_id: int,
    uploaded_file: UploadFile = FastAPIFile(...),
    folder_id: int | None = Form(None),
    folder_id_query: int | None = Query(None, alias="folder_id"),
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    get_membership(db, organization_id, current_user.id)

    if (
        folder_id is not None
        and folder_id_query is not None
        and folder_id != folder_id_query
    ):
        raise HTTPException(
            status_code=400,
            detail="Conflicting destination folders"
        )

    if folder_id is None:
        folder_id = folder_id_query

    storage_key = str(uuid.uuid4())
    cloud_uploaded = False

    try:
        if not uploaded_file.filename:
            raise HTTPException(
                status_code=400,
                detail="Filename is required"
            )

        filename = safe_filename(uploaded_file.filename)
        extension = Path(filename).suffix.lower()
        content_type = uploaded_file.content_type

        if content_type not in ALLOWED_TYPES:
            raise HTTPException(
                status_code=400,
                detail="File type not allowed"
            )

        if extension not in ALLOWED_TYPES[content_type]:
            raise HTTPException(
                status_code=400,
                detail="File extension not allowed"
            )

        if folder_id is not None:
            get_org_folder(db, organization_id, folder_id)

        header = await uploaded_file.read(8)
        await uploaded_file.seek(0)

        signatures = {
            ".pdf": b"%PDF-",
            ".png": b"\x89PNG\r\n\x1a\n",
            ".jpg": b"\xff\xd8\xff",
            ".jpeg": b"\xff\xd8\xff"
        }

        if extension in signatures:
            if not header.startswith(signatures[extension]):
                raise HTTPException(
                    status_code=400,
                    detail="File content does not match its extension"
                )

        elif extension == ".txt":
            sample = await uploaded_file.read(4096)
            await uploaded_file.seek(0)

            try:
                sample.decode("utf-8")
            except UnicodeDecodeError:
                raise HTTPException(
                    status_code=400,
                    detail="Invalid text file content"
                )

        file_data = await uploaded_file.read()
        file_size = len(file_data)

        if file_size == 0:
            raise HTTPException(
                status_code=400,
                detail="Empty files are not allowed"
            )

        if file_size > MAX_FILE_SIZE:
            raise HTTPException(
                status_code=413,
                detail="File exceeds the 10 MB limit"
            )

        encrypted_data = encrypt_file(file_data)

        upload_to_cloud(storage_key, encrypted_data)
        cloud_uploaded = True

        new_file = FileModel(
            user_id=current_user.id,
            organization_id=organization_id,
            folder_id=folder_id,
            original_filename=filename,
            storage_key=storage_key,
            content_type=content_type,
            file_size=file_size
        )

        db.add(new_file)
        db.flush()

        log_org_activity(
            db,
            current_user.id,
            "organization_upload",
            f"Uploaded organization file: {filename}",
            file_id=new_file.id,
            folder_id=folder_id
        )

        db.commit()
        db.refresh(new_file)

        return {
            "message": "Organization file encrypted and uploaded successfully",
            "file_id": new_file.id,
            "filename": new_file.original_filename,
            "file_size": new_file.file_size,
            "organization_id": organization_id,
            "folder_id": new_file.folder_id
        }

    except HTTPException:
        db.rollback()

        if cloud_uploaded:
            try:
                delete_from_cloud(storage_key)
            except Exception:
                pass

        raise

    except Exception:
        db.rollback()

        if cloud_uploaded:
            try:
                delete_from_cloud(storage_key)
            except Exception:
                pass

        raise HTTPException(
            status_code=500,
            detail="Organization file upload failed"
        )

    finally:
        await uploaded_file.close()


# --------------------------------------------------
# List organization files
# --------------------------------------------------

@router.get("/{organization_id}/files")
def list_org_files(
    organization_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    get_membership(db, organization_id, current_user.id)

    files = db.query(FileModel).filter(
        FileModel.organization_id == organization_id
    ).order_by(
        desc(FileModel.created_at)
    ).all()

    return [
        {
            "id": item.id,
            "filename": item.original_filename,
            "file_size": item.file_size,
            "content_type": item.content_type,
            "created_at": item.created_at,
            "folder_id": item.folder_id,
            "uploaded_by": item.user_id
        }
        for item in files
    ]


# --------------------------------------------------
# Rename organization file
# --------------------------------------------------

@router.patch("/{organization_id}/files/{file_id}/rename")
def rename_org_file(
    organization_id: int,
    file_id: int,
    data: FileRename,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    membership = get_membership(
        db, organization_id, current_user.id
    )

    file_record = get_org_file(
        db, organization_id, file_id
    )

    if not can_manage_file(file_record, membership, current_user):
        raise HTTPException(
            status_code=403,
            detail="You cannot rename this file"
        )

    new_name = data.new_name.strip()

    if (
        not new_name
        or len(new_name) > 255
        or "/" in new_name
        or "\\" in new_name
    ):
        raise HTTPException(
            status_code=400,
            detail="Invalid filename"
        )

    old_name = file_record.original_filename
    file_record.original_filename = new_name

    log_org_activity(
        db,
        current_user.id,
        "organization_rename",
        f"Renamed {old_name} to {new_name}",
        file_id=file_record.id,
        folder_id=file_record.folder_id
    )

    db.commit()

    return {
        "message": "Organization file renamed successfully",
        "file_id": file_id,
        "new_name": new_name
    }


# --------------------------------------------------
# Move organization file
# --------------------------------------------------

@router.patch("/{organization_id}/files/{file_id}/move")
def move_org_file(
    organization_id: int,
    file_id: int,
    data: FileMove,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    membership = get_membership(
        db, organization_id, current_user.id
    )

    file_record = get_org_file(
        db, organization_id, file_id
    )

    if not can_manage_file(file_record, membership, current_user):
        raise HTTPException(
            status_code=403,
            detail="You cannot move this file"
        )

    if data.folder_id is not None:
        new_folder = get_org_folder(
            db, organization_id, data.folder_id
        )
        new_folder_name = new_folder.name
    else:
        new_folder_name = "Root"

    old_folder = None

    if file_record.folder_id is not None:
        old_folder = db.query(FolderModel).filter(
            FolderModel.id == file_record.folder_id,
            FolderModel.organization_id == organization_id
        ).first()

    old_folder_name = old_folder.name if old_folder else "Root"

    file_record.folder_id = data.folder_id

    log_org_activity(
        db,
        current_user.id,
        "organization_move",
        f"Moved {file_record.original_filename} from {old_folder_name} to {new_folder_name}",
        file_id=file_record.id,
        folder_id=data.folder_id
    )

    db.commit()

    return {
        "message": "Organization file moved successfully",
        "file_id": file_id,
        "folder_id": data.folder_id
    }


# --------------------------------------------------
# Download and decrypt organization file
# --------------------------------------------------

@router.get("/{organization_id}/files/{file_id}/download")
def download_org_file(
    organization_id: int,
    file_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    get_membership(db, organization_id, current_user.id)

    file_record = get_org_file(
        db, organization_id, file_id
    )

    try:
        encrypted_data = download_from_cloud(
            file_record.storage_key
        )
    except Exception:
        raise HTTPException(
            status_code=502,
            detail="Could not retrieve file from cloud storage"
        )

    if not encrypted_data:
        raise HTTPException(
            status_code=404,
            detail="Stored file is empty or unavailable"
        )

    try:
        original_data = decrypt_file(encrypted_data)
    except Exception:
        raise HTTPException(
            status_code=500,
            detail="Could not decrypt organization file"
        )

    log_org_activity(
        db,
        current_user.id,
        "organization_download",
        f"Downloaded organization file: {file_record.original_filename}",
        file_id=file_record.id,
        folder_id=file_record.folder_id
    )

    db.commit()

    detect_suspicious_downloads(
        db=db,
        user_id=current_user.id,
        file_id=file_record.id
    )

    return Response(
        content=original_data,
        media_type=file_record.content_type or "application/octet-stream",
        headers={
            "Content-Disposition": (
                f'attachment; filename="{safe_filename(file_record.original_filename)}"'
            )
        }
    )


# --------------------------------------------------
# Delete organization file
# --------------------------------------------------

@router.delete("/{organization_id}/files/{file_id}")
def delete_org_file(
    organization_id: int,
    file_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    membership = get_membership(
        db, organization_id, current_user.id
    )

    file_record = get_org_file(
        db, organization_id, file_id
    )

    if not can_manage_file(file_record, membership, current_user):
        raise HTTPException(
            status_code=403,
            detail="You cannot delete this file"
        )

    filename = file_record.original_filename
    storage_key = file_record.storage_key

    try:
        delete_from_cloud(storage_key)
    except Exception:
        raise HTTPException(
            status_code=502,
            detail="Could not delete the file from cloud storage"
        )

    log_org_activity(
        db,
        current_user.id,
        "organization_delete",
        f"Deleted organization file: {filename}",
        file_id=file_record.id,
        folder_id=file_record.folder_id
    )

    db.delete(file_record)

    try:
        db.commit()
    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Cloud file deleted, but database deletion failed"
        )

    return {"message": "Organization file deleted successfully"}