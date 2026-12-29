
import uuid
from pathlib import Path

from fastapi import (
    APIRouter,
    Depends,
    UploadFile,
    File as FastAPIFile,
    HTTPException
)
from fastapi.responses import FileResponse, Response
from sqlalchemy.orm import Session
from sqlalchemy import desc
from pydantic import BaseModel

from database import get_db
from models import (
    File as FileModel,
    Folder as FolderModel,
    ActivityLog
)
from dependencies import get_current_user, detect_suspicious_downloads
from encryption import encrypt_file, decrypt_file
from cloud_storage import (
    upload_to_cloud,
    download_from_cloud,
    delete_from_cloud
)


router = APIRouter(prefix="/api/files", tags=["File Management"])

UPLOAD_DIR = Path(__file__).resolve().parent.parent / "uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

MAX_FILE_SIZE = 10 * 1024 * 1024

ALLOWED_TYPES = {
    "application/pdf": [".pdf"],
    "image/png": [".png"],
    "image/jpeg": [".jpg", ".jpeg"],
    "text/plain": [".txt"]
}


# Request models

class FolderCreate(BaseModel):
    name: str


class FileRename(BaseModel):
    new_name: str


class FileMove(BaseModel):
    folder_id: int | None = None


# Activity logging helper

def log_activity(
    db: Session,
    user_id: int,
    action: str,
    description: str,
    file_id: int | None = None,
    folder_id: int | None = None
):
    activity = ActivityLog(
        user_id=user_id,
        action=action,
        description=description,
        file_id=file_id,
        folder_id=folder_id
    )

    db.add(activity)


# Create folder

@router.post("/folders")
def create_folder(
    folder: FolderCreate,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    folder_name = folder.name.strip()

    if not folder_name:
        raise HTTPException(
            status_code=400,
            detail="Folder name cannot be empty"
        )

    new_folder = FolderModel(
        user_id=current_user.id,
        name=folder_name
    )

    db.add(new_folder)
    db.flush()

    log_activity(
        db,
        current_user.id,
        "create_folder",
        f"Created folder: {folder_name}",
        folder_id=new_folder.id
    )

    db.commit()
    db.refresh(new_folder)

    return {
        "message": "Folder created successfully",
        "folder_id": new_folder.id,
        "name": new_folder.name
    }


# List folders

@router.get("/folders")
def list_folders(
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    folders = db.query(FolderModel).filter(
        FolderModel.user_id == current_user.id
    ).order_by(FolderModel.created_at.desc()).all()

    return [
        {
            "id": folder.id,
            "name": folder.name,
            "created_at": folder.created_at
        }
        for folder in folders
    ]


# Delete folder

@router.delete("/folders/{folder_id}")
def delete_folder(
    folder_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    folder = db.query(FolderModel).filter(
        FolderModel.id == folder_id,
        FolderModel.user_id == current_user.id
    ).first()

    if not folder:
        raise HTTPException(
            status_code=404,
            detail="Folder not found"
        )

    has_files = db.query(FileModel).filter(
        FileModel.folder_id == folder_id
    ).first()

    has_subfolders = db.query(FolderModel).filter(
        FolderModel.parent_folder_id == folder_id
    ).first()

    if has_files or has_subfolders:
        raise HTTPException(
            status_code=400,
            detail="Folder is not empty. Move its contents before deleting."
        )

    folder_name = folder.name

    log_activity(
        db,
        current_user.id,
        "delete_folder",
        f"Deleted folder: {folder_name}",
        folder_id=folder.id
    )

    db.delete(folder)
    db.commit()

    return {"message": "Folder deleted successfully"}


# Rename file

@router.patch("/{file_id}/rename")
def rename_file(
    file_id: int,
    data: FileRename,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    new_name = data.new_name.strip()

    if not new_name or len(new_name) > 255:
        raise HTTPException(
            status_code=400,
            detail="Filename must contain 1–255 characters"
        )

    if "/" in new_name or "\\" in new_name:
        raise HTTPException(
            status_code=400,
            detail="Invalid filename"
        )

    file = db.query(FileModel).filter(
        FileModel.id == file_id,
        FileModel.user_id == current_user.id
    ).first()

    if not file:
        raise HTTPException(
            status_code=404,
            detail="File not found"
        )

    old_name = file.original_filename
    file.original_filename = new_name

    log_activity(
        db,
        current_user.id,
        "rename",
        f"Renamed file from {old_name} to {new_name}",
        file_id=file.id,
        folder_id=file.folder_id
    )

    db.commit()
    db.refresh(file)

    return {
        "message": "File renamed successfully",
        "file_id": file.id,
        "new_name": file.original_filename
    }


# Move file

@router.patch("/{file_id}/move")
def move_file(
    file_id: int,
    data: FileMove,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    file = db.query(FileModel).filter(
        FileModel.id == file_id,
        FileModel.user_id == current_user.id
    ).first()

    if not file:
        raise HTTPException(
            status_code=404,
            detail="File not found"
        )

    old_folder = None

    if file.folder_id is not None:
        old_folder = db.query(FolderModel).filter(
            FolderModel.id == file.folder_id
        ).first()

    if data.folder_id is not None:
        new_folder = db.query(FolderModel).filter(
            FolderModel.id == data.folder_id,
            FolderModel.user_id == current_user.id
        ).first()

        if not new_folder:
            raise HTTPException(
                status_code=404,
                detail="Folder not found"
            )

        new_folder_name = new_folder.name
    else:
        new_folder_name = "Root"

    old_folder_name = old_folder.name if old_folder else "Root"

    file.folder_id = data.folder_id

    log_activity(
        db,
        current_user.id,
        "move",
        f"Moved {file.original_filename} from {old_folder_name} to {new_folder_name}",
        file_id=file.id,
        folder_id=data.folder_id
    )

    db.commit()
    db.refresh(file)

    return {
        "message": "File moved successfully",
        "file_id": file.id,
        "folder_id": file.folder_id
    }


# Delete file from cloud and database

@router.delete("/{file_id}")
def delete_file(
    file_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    file = db.query(FileModel).filter(
        FileModel.id == file_id,
        FileModel.user_id == current_user.id
    ).first()

    if not file:
        raise HTTPException(
            status_code=404,
            detail="File not found"
        )

    filename = file.original_filename
    storage_key = file.storage_key
    file_path = UPLOAD_DIR / storage_key

    # Delete the cloud object first.
    # If this fails, keep the database record intact.
    try:
        delete_from_cloud(storage_key)
    except Exception:
        raise HTTPException(
            status_code=502,
            detail="Could not delete the file from cloud storage. Please try again."
        )

    log_activity(
        db,
        current_user.id,
        "delete",
        f"Deleted file: {filename}",
        file_id=file.id,
        folder_id=file.folder_id
    )

    db.delete(file)

    try:
        db.commit()
    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Cloud file deleted, but database deletion failed. Please contact the administrator."
        )

    # Remove the temporary local encrypted backup.
    if file_path.exists():
        file_path.unlink()

    return {"message": "File deleted successfully"}


# Upload file with AES encryption and Tigris cloud storage

@router.post("/upload")
async def upload_file(
    uploaded_file: UploadFile = FastAPIFile(...),
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    storage_key = str(uuid.uuid4())
    file_path = UPLOAD_DIR / storage_key
    cloud_uploaded = False

    try:
        if not uploaded_file.filename:
            raise HTTPException(
                status_code=400,
                detail="Filename is required"
            )

        filename = Path(uploaded_file.filename).name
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

        # Validate file signature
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

        # Read original file
        file_data = await uploaded_file.read()
        file_size = len(file_data)

        if file_size > MAX_FILE_SIZE:
            raise HTTPException(
                status_code=413,
                detail="File exceeds the 10 MB limit"
            )

        if file_size == 0:
            raise HTTPException(
                status_code=400,
                detail="Empty files are not allowed"
            )

        # Encrypt file using AES-256-GCM
        encrypted_data = encrypt_file(file_data)

        # Keep a temporary encrypted local backup
        with open(file_path, "wb") as destination:
            destination.write(encrypted_data)

        # Upload encrypted bytes to Tigris
        upload_to_cloud(storage_key, encrypted_data)
        cloud_uploaded = True

        # Save file metadata in database
        new_file = FileModel(
            user_id=current_user.id,
            original_filename=filename,
            storage_key=storage_key,
            content_type=content_type,
            file_size=file_size
        )

        db.add(new_file)
        db.flush()

        log_activity(
            db,
            current_user.id,
            "upload",
            f"Uploaded file: {filename}",
            file_id=new_file.id
        )

        db.commit()
        db.refresh(new_file)

        return {
            "message": "File encrypted and uploaded successfully",
            "file_id": new_file.id,
            "filename": new_file.original_filename,
            "file_size": new_file.file_size
        }

    except HTTPException:
        db.rollback()

        if file_path.exists():
            file_path.unlink()

        if cloud_uploaded:
            try:
                delete_from_cloud(storage_key)
            except Exception:
                pass

        raise

    except Exception:
        db.rollback()

        if file_path.exists():
            file_path.unlink()

        if cloud_uploaded:
            try:
                delete_from_cloud(storage_key)
            except Exception:
                pass

        raise HTTPException(
            status_code=500,
            detail="File upload failed. Please try again."
        )

    finally:
        await uploaded_file.close()


# List files

@router.get("/")
def list_files(
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    files = db.query(FileModel).filter(
        FileModel.user_id == current_user.id
    ).order_by(FileModel.created_at.desc()).all()

    return [
        {
            "id": item.id,
            "filename": item.original_filename,
            "file_size": item.file_size,
            "content_type": item.content_type,
            "created_at": item.created_at,
            "folder_id": item.folder_id
        }
        for item in files
    ]


# Retrieve encrypted file directly from Tigris cloud storage

@router.get("/retrieve-encrypted/{file_id}")
def retrieve_encrypted_file(
    file_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    file_record = db.query(FileModel).filter(
        FileModel.id == file_id,
        FileModel.user_id == current_user.id
    ).first()

    if not file_record:
        raise HTTPException(
            status_code=404,
            detail="File not found"
        )

    try:
        # Retrieve the encrypted bytes from Tigris.
        encrypted_data = download_from_cloud(file_record.storage_key)

        if not encrypted_data:
            raise HTTPException(
                status_code=404,
                detail="Encrypted file is empty or unavailable"
            )

    except HTTPException:
        raise
    except Exception:
        raise HTTPException(
            status_code=502,
            detail="Could not retrieve encrypted file from cloud storage"
        )

    log_activity(
        db,
        current_user.id,
        "encrypted_retrieval",
        f"Retrieved encrypted file: {file_record.original_filename}",
        file_id=file_record.id,
        folder_id=file_record.folder_id
    )

    try:
        db.commit()
    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="File was retrieved, but activity logging failed"
        )

    encrypted_filename = Path(file_record.original_filename).name.replace('"', "") + ".enc"

    return Response(
        content=encrypted_data,
        media_type="application/octet-stream",
        headers={
            "Content-Disposition": f'attachment; filename="{encrypted_filename}"'
        }
    )


# Download original file from Tigris and decrypt it securely

@router.get("/download/{file_id}")
def download_file(
    file_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    file_record = db.query(FileModel).filter(
        FileModel.id == file_id,
        FileModel.user_id == current_user.id
    ).first()

    if not file_record:
        raise HTTPException(
            status_code=404,
            detail="File not found"
        )

    # Retrieve the encrypted object from private cloud storage.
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
            detail="Stored file is empty or unavailable"
        )

    # Decrypt only after confirming that the current user owns the file.
    try:
        original_data = decrypt_file(encrypted_data)
    except Exception:
        raise HTTPException(
            status_code=500,
            detail=(
                "Could not decrypt file. The encryption key may be incorrect "
                "or the stored file may be corrupted."
            )
        )

    log_activity(
        db,
        current_user.id,
        "download",
        f"Downloaded file: {file_record.original_filename}",
        file_id=file_record.id,
        folder_id=file_record.folder_id
    )

    try:
        db.commit()
        detect_suspicious_downloads(
    db=db,
    user_id=current_user.id,
    file_id=file_record.id
)
    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="File was decrypted, but download activity could not be recorded"
        )

    # Return the original filename and original content type.
    safe_filename = (
        Path(file_record.original_filename).name
        .replace('"', "")
        .replace("\\r", "")
        .replace("\\n", "")
    )

    return Response(
        content=original_data,
        media_type=file_record.content_type or "application/octet-stream",
        headers={
            "Content-Disposition": f'attachment; filename="{safe_filename}"'
        }
    )


# Get recent activity

@router.get("/activity")
def get_activity(
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    activities = db.query(ActivityLog).filter(
        ActivityLog.user_id == current_user.id
    ).order_by(
        desc(ActivityLog.created_at)
    ).limit(50).all()

    return [
        {
            "id": item.id,
            "action": item.action,
            "description": item.description,
            "file_id": item.file_id,
            "folder_id": item.folder_id,
            "created_at": item.created_at
        }
        for item in activities
    ]
