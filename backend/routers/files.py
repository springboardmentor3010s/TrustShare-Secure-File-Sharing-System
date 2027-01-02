from storage import (
    upload_encrypted_file,
    download_encrypted_file,
    delete_encrypted_file,
    encrypted_file_exists,
    StorageError
)

from fastapi import (
    APIRouter, BackgroundTasks, Depends, UploadFile, File, Request,
    HTTPException, status
)
from fastapi.responses import Response
from datetime import datetime, timezone
from sqlalchemy import func
from sqlalchemy.orm import Session
from sqlalchemy.exc import SQLAlchemyError
from pymongo.errors import PyMongoError
from redis.exceptions import RedisError
import logging
import mimetypes
import os
import tempfile
import uuid
import json
from pathlib import Path
from urllib.parse import quote

from database import SessionLocal, redis_client
from database import audit_collection
from encryption import (
    EncryptionConfigurationError,
    FileEncryptionError,
    active_encryption_key_id,
    configured_encryption_key_ids,
    current_encryption_version,
    decrypt_file,
    encrypt_file,
    rewrap_file_key,
    validate_encryption_version
)
from models import (
    FileShareGrant,
    FileShareLink,
    FileVersion,
    Folder,
    ShareLinkDownloadLimit,
    User,
    FileModel,
    Organization,
    Team,
    TeamFileShare,
    TeamMember,
)
from routers.auth import get_current_user, require_role
from access_control import active_file_grant, is_expired
from audit import record_audit_event
from user_notifications import notify_file_download, notify_user

router = APIRouter(prefix="/files", tags=["File Management"])
logger = logging.getLogger(__name__)

UPLOAD_DIR = os.path.abspath("uploaded_files")
MAX_FILE_SIZE = 25 * 1024 * 1024

os.makedirs(UPLOAD_DIR, exist_ok=True)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _organization_details(db: Session, owner_id: int) -> dict[str, int]:
    organization = db.query(Organization.id).filter(
        Organization.owner_id == owner_id
    ).first()
    return {"organization_id": organization[0]} if organization else {}


def inline_preview_response(db_file: FileModel) -> Response:
    media_type, _ = mimetypes.guess_type(db_file.filename)
    safe_preview_types = {
        "application/pdf",
        "image/jpeg",
        "image/png",
        "image/gif",
        "image/webp",
        "text/plain",
    }
    if media_type not in safe_preview_types:
        raise HTTPException(status_code=415, detail="This file type cannot be previewed safely")
    response = download_db_file(db_file)
    response.media_type = media_type
    response.headers["Content-Type"] = media_type
    response.headers["Content-Disposition"] = "inline"
    response.headers["Cache-Control"] = "private, no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Content-Security-Policy"] = "sandbox"
    return response


def _write_encrypted_file(file_path: str, encrypted_contents: bytes) -> None:
    temporary_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb",
            dir=UPLOAD_DIR,
            prefix=".trustshare-",
            delete=False
        ) as temporary_file:
            temporary_path = temporary_file.name
            temporary_file.write(encrypted_contents)
            temporary_file.flush()
            os.fsync(temporary_file.fileno())

        os.replace(temporary_path, file_path)
    except OSError:
        if temporary_path and os.path.exists(temporary_path):
            os.remove(temporary_path)
        raise


def _resolve_stored_path(file_path: str) -> Path:
    stored_path = Path(file_path).resolve()
    upload_root = Path(UPLOAD_DIR).resolve()
    try:
        common_path = os.path.commonpath((str(upload_root), str(stored_path)))
    except ValueError as exc:
        raise OSError("Stored file is outside the configured upload directory") from exc
    if os.path.normcase(common_path) != os.path.normcase(str(upload_root)):
        raise OSError("Stored file is outside the configured upload directory")
    return stored_path


def is_stored_file_available(file_path: str) -> bool:
    try:
        if is_s3_object_key(file_path):
            return encrypted_file_exists(file_path)

        return _resolve_stored_path(file_path).is_file()
    except (OSError, StorageError):
        logger.exception("File availability check failed")
        return False


def migrate_legacy_files(db: Session) -> None:
    legacy_files = db.query(FileModel).filter(
        FileModel.wrapped_key.is_(None)
    ).all()

    for db_file in legacy_files:
        old_path = Path(db_file.file_path).resolve()
        upload_root = Path(UPLOAD_DIR).resolve()
        try:
            common_path = os.path.commonpath((str(upload_root), str(old_path)))
            if os.path.normcase(common_path) != os.path.normcase(str(upload_root)):
                raise RuntimeError(
                    f"Legacy file {db_file.id} is outside the configured upload directory"
                )
        except ValueError as exc:
            raise RuntimeError(
                f"Legacy file {db_file.id} is outside the configured upload directory"
            ) from exc

        if not old_path.is_file():
            raise RuntimeError(
                f"Legacy file {db_file.id} is missing; restore it before starting the API"
            )
        if old_path.stat().st_size > MAX_FILE_SIZE:
            raise RuntimeError(
                f"Legacy file {db_file.id} exceeds the 25 MB migration limit"
            )

        with old_path.open("rb") as legacy_file:
            plaintext = legacy_file.read(MAX_FILE_SIZE + 1)
        if len(plaintext) > MAX_FILE_SIZE:
            raise RuntimeError(
                f"Legacy file {db_file.id} exceeds the 25 MB migration limit"
            )
        encrypted_path = os.path.join(UPLOAD_DIR, f"{uuid.uuid4().hex}.enc")
        try:
            encrypted_contents, wrapped_key = encrypt_file(
                plaintext,
                db_file.id,
                db_file.owner_id
            )
            _write_encrypted_file(encrypted_path, encrypted_contents)
            db_file.file_path = encrypted_path
            db_file.wrapped_key = wrapped_key
            db_file.encryption_version = current_encryption_version()
            db_file.size_bytes = total_size
            db.commit()
        except Exception:
            db.rollback()
            if os.path.exists(encrypted_path):
                os.remove(encrypted_path)
            raise

        old_path.unlink()

    managed_paths = set()
    upload_root = Path(UPLOAD_DIR).resolve()
    for item in db.query(FileModel).all():
        if not item.wrapped_key or not item.encryption_version:
            raise RuntimeError(
                f"File {item.id} has missing or unsupported encryption metadata"
            )
        try:
            validate_encryption_version(item.encryption_version)
        except (EncryptionConfigurationError, FileEncryptionError) as exc:
            raise RuntimeError(
                f"File {item.id} has missing or unsupported encryption metadata"
            ) from exc

        if is_s3_object_key(item.file_path):
            try:
                available = encrypted_file_exists(item.file_path)
            except StorageError as exc:
                raise RuntimeError(
                    f"Could not validate encrypted file {item.id} in S3"
                ) from exc
            if not available:
                raise RuntimeError(
                    f"Encrypted file {item.id} is missing from S3"
                )
            continue

        stored_path = Path(item.file_path).resolve()
        try:
            common_path = os.path.commonpath((str(upload_root), str(stored_path)))
        except ValueError as exc:
            raise RuntimeError(
                f"File {item.id} is outside the configured upload directory"
            ) from exc
        if os.path.normcase(common_path) != os.path.normcase(str(upload_root)):
            raise RuntimeError(
                f"File {item.id} is outside the configured upload directory"
            )
        if not stored_path.is_file():
            raise RuntimeError(f"Encrypted file {item.id} is missing from storage")
        managed_paths.add(os.path.normcase(str(stored_path)))

    unmanaged_files = [
        entry.name
        for entry in os.scandir(UPLOAD_DIR)
        if entry.is_file()
        and not entry.name.startswith(".trustshare-")
        and os.path.normcase(str(Path(entry.path).resolve())) not in managed_paths
    ]
    if unmanaged_files:
        raise RuntimeError(
            "Unmanaged files remain in the upload directory; move or securely "
            "migrate them before starting the API: " + ", ".join(unmanaged_files)
        )


# ---------------------------------
# CREATE FOLDER
# ---------------------------------

@router.post("/folders", status_code=status.HTTP_201_CREATED)
def create_folder(
    name: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    request: Request = None,
):
    if current_user.role == "admin":
        raise HTTPException(status_code=403, detail="Administrators cannot manage user files")
    name = name.strip()

    if not name or len(name) > 100:
        raise HTTPException(
            status_code=400,
            detail="Folder name must contain 1 to 100 characters"
        )

    existing_folder = db.query(Folder).filter(
        Folder.name == name,
        Folder.owner_id == current_user.id
    ).first()

    if existing_folder:
        raise HTTPException(
            status_code=409,
            detail="Folder already exists"
        )

    folder = Folder(
        name=name,
        owner_id=current_user.id
    )

    try:
        db.add(folder)
        db.commit()
        db.refresh(folder)
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Could not create folder"
        )
    record_audit_event(
        "FOLDER_CREATED",
        user_id=current_user.id,
        user_email=current_user.email,
        details={"folder_id": folder.id, "name": folder.name},
        request=request,
    )

    return {
        "message": "Folder created successfully",
        "folder_id": folder.id,
        "name": folder.name
    }


# ---------------------------------
# GET USER FOLDERS
# ---------------------------------

@router.get("/folders")
def get_my_folders(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    if current_user.role == "admin":
        raise HTTPException(status_code=403, detail="Administrators cannot access user folders")
    folders = db.query(Folder).filter(
        Folder.owner_id == current_user.id
    ).order_by(Folder.created_at.desc()).all()

    return [
        {
            "folder_id": folder.id,
            "name": folder.name,
            "created_at": folder.created_at
        }
        for folder in folders
    ]


# # ---------------------------------
# # UPLOAD FILE
# # ---------------------------------

# @router.post("/upload", status_code=status.HTTP_201_CREATED)
# def upload_file(
#     file: UploadFile = File(...),
#     db: Session = Depends(get_db),
#     current_user: User = Depends(get_current_user)
# ):
#     if not file.filename:
#         raise HTTPException(
#             status_code=400,
#             detail="Filename is required"
#         )

#     original_filename = os.path.basename(
#         file.filename.replace("\\", "/")
#     )

#     if not original_filename or original_filename in (".", ".."):
#         raise HTTPException(
#             status_code=400,
#             detail="Invalid filename"
#         )

#     plaintext = b""
#     encrypted_path = os.path.join(UPLOAD_DIR, f"{uuid.uuid4().hex}.enc")

#     try:
#         plaintext = file.file.read(MAX_FILE_SIZE + 1)
#         total_size = len(plaintext)

#         if total_size > MAX_FILE_SIZE:
#             raise HTTPException(
#                 status_code=413,
#                 detail="File size exceeds the 25 MB limit"
#             )

#         if not plaintext:
#             raise HTTPException(
#                 status_code=400,
#                 detail="Empty files are not allowed"
#             )

#         db_file = FileModel(
#             filename=original_filename,
#             file_path=encrypted_path,
#             owner_id=current_user.id,
#             folder_id=None
#         )

#         db.add(db_file)
#         db.flush()

#         encrypted_contents, wrapped_key = encrypt_file(
#             plaintext,
#             db_file.id,
#             current_user.id
#         )
#         db_file.wrapped_key = wrapped_key
#         db_file.encryption_version = current_encryption_version()
#         _write_encrypted_file(encrypted_path, encrypted_contents)
#         db.commit()
#         db.refresh(db_file)

#     except HTTPException:
#         db.rollback()
#         if os.path.exists(encrypted_path):
#             os.remove(encrypted_path)
#         raise

#     except EncryptionConfigurationError as exc:
#         db.rollback()
#         if os.path.exists(encrypted_path):
#             os.remove(encrypted_path)
#         raise HTTPException(
#             status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
#             detail=str(exc)
#         ) from exc

#     except (OSError, SQLAlchemyError, FileEncryptionError):
#         db.rollback()
#         if os.path.exists(encrypted_path):
#             os.remove(encrypted_path)

#         raise HTTPException(
#             status_code=500,
#             detail="File upload failed"
#         )

#     finally:
#         file.file.close()
#         del plaintext

#     try:
#         audit_collection.insert_one({
#             "user_email": current_user.email,
#             "action": "FILE_UPLOAD",
#             "file_id": db_file.id,
#             "filename": original_filename,
#             "timestamp": datetime.utcnow()
#         })
#     except Exception:
#         pass

#     return {
#         "message": "File uploaded successfully",
#         "file_id": db_file.id,
#         "filename": db_file.filename,
#         "size_bytes": total_size,
#         "owner_id": current_user.id,
#         "folder_id": db_file.folder_id
#     }


# @router.post("/{file_id}/restore")
# def restore_file(
#     file_id: int,
#     file: UploadFile = File(...),
#     db: Session = Depends(get_db),
#     current_user: User = Depends(get_current_user)
# ):
#     db_file = db.query(FileModel).filter(
#         FileModel.id == file_id,
#         FileModel.owner_id == current_user.id
#     ).with_for_update().first()

#     if not db_file:
#         raise HTTPException(status_code=404, detail="File not found")

#     try:
#         stored_path = _resolve_stored_path(db_file.file_path)
#     except OSError as exc:
#         raise HTTPException(
#             status_code=500,
#             detail="Stored file could not be accessed"
#         ) from exc

#     if stored_path.exists():
#         raise HTTPException(
#             status_code=409,
#             detail="File is already present in storage"
#         )

#     plaintext = b""
#     total_size = 0
#     encrypted_file_written = False
#     try:
#         plaintext = file.file.read(MAX_FILE_SIZE + 1)
#         total_size = len(plaintext)
#         if total_size > MAX_FILE_SIZE:
#             raise HTTPException(
#                 status_code=413,
#                 detail="File size exceeds the 25 MB limit"
#             )
#         if not plaintext:
#             raise HTTPException(
#                 status_code=400,
#                 detail="Empty files are not allowed"
#             )

#         encrypted_contents, wrapped_key = encrypt_file(
#             plaintext,
#             db_file.id,
#             db_file.owner_id
#         )
#         _write_encrypted_file(str(stored_path), encrypted_contents)
#         encrypted_file_written = True
#         db_file.wrapped_key = wrapped_key
#         db_file.encryption_version = current_encryption_version()
#         db.commit()
#     except HTTPException:
#         db.rollback()
#         if encrypted_file_written and stored_path.exists():
#             try:
#                 stored_path.unlink()
#             except OSError:
#                 logger.exception("Could not clean up failed restore for file %s", file_id)
#         raise
#     except EncryptionConfigurationError as exc:
#         db.rollback()
#         if encrypted_file_written and stored_path.exists():
#             try:
#                 stored_path.unlink()
#             except OSError:
#                 logger.exception("Could not clean up failed restore for file %s", file_id)
#         raise HTTPException(
#             status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
#             detail=str(exc)
#         ) from exc
#     except (OSError, SQLAlchemyError, FileEncryptionError) as exc:
#         db.rollback()
#         if encrypted_file_written and stored_path.exists():
#             try:
#                 stored_path.unlink()
#             except OSError:
#                 logger.exception("Could not clean up failed restore for file %s", file_id)
#         raise HTTPException(
#             status_code=500,
#             detail="File restore failed"
#         ) from exc
#     finally:
#         file.file.close()
#         del plaintext

#     try:
#         audit_collection.insert_one({
#             "user_email": current_user.email,
#             "action": "FILE_RESTORED",
#             "file_id": db_file.id,
#             "filename": db_file.filename,
#             "timestamp": datetime.utcnow()
#         })
#     except Exception:
#         pass

#     return {
#         "message": "File restored successfully",
#         "file_id": db_file.id,
#         "filename": db_file.filename,
#         "size_bytes": total_size
#     }


# @router.get("/{file_id}/download")
# def download_file(
#     file_id: int,
#     db: Session = Depends(get_db),
#     current_user: User = Depends(get_current_user)
# ):
#     db_file = db.query(FileModel).filter(
#         FileModel.id == file_id
#     ).first()

#     if not db_file:
#         raise HTTPException(status_code=404, detail="File not found")

#     if db_file.owner_id != current_user.id:
#         grant = active_file_grant(db, db_file.id, current_user.id)
#         if (
#             grant is None
#             or grant.owner_id != db_file.owner_id
#             or grant.permission not in ("download", "download_and_reshare")
#         ):
#             raise HTTPException(status_code=404, detail="File not found")

#     return download_db_file(db_file)


# def download_db_file(db_file: FileModel) -> Response:
#     if (
#         not db_file.wrapped_key
#         or not db_file.encryption_version
#     ):
#         raise HTTPException(
#             status_code=500,
#             detail="File encryption metadata is missing or unsupported"
#         )

#     try:
#         stored_path = _resolve_stored_path(db_file.file_path)
#     except OSError as exc:
#         raise HTTPException(
#             status_code=500,
#             detail="Stored file could not be accessed"
#         ) from exc

#     if not stored_path.is_file():
#         raise HTTPException(
#             status_code=500,
#             detail={
#                 "code": "encrypted_file_missing",
#                 "message": (
#                     "Encrypted file is missing from storage. Restore it using "
#                     "the original file."
#                 )
#             }
#         )

#     try:
#         encrypted_contents = stored_path.read_bytes()
#     except OSError as exc:
#         raise HTTPException(
#             status_code=500,
#             detail="Stored file could not be read"
#         ) from exc

#     try:
#         plaintext = decrypt_file(
#             encrypted_contents,
#             db_file.wrapped_key,
#             db_file.id,
#             db_file.owner_id,
#             db_file.encryption_version
#         )
#     except EncryptionConfigurationError as exc:
#         raise HTTPException(
#             status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
#             detail=str(exc)
#         ) from exc
#     except FileEncryptionError as exc:
#         raise HTTPException(
#             status_code=500,
#             detail="File could not be decrypted"
#         ) from exc

#     return Response(
#         content=plaintext,
#         media_type="application/octet-stream",
#         headers={
#             "Content-Disposition": (
#                 f"attachment; filename*=UTF-8''{quote(db_file.filename, safe='')}"
#             ),
#             "Cache-Control": "private, no-store"
#         }
#     )


# ---------------------------------
# RESTORE FILE - AWS S3
# ---------------------------------

@router.post("/{file_id}/restore")
def restore_file(
    file_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    request: Request = None,
):
    if current_user.role == "admin":
        raise HTTPException(status_code=403, detail="Administrators cannot restore user files")
    db_file = db.query(FileModel).filter(
        FileModel.id == file_id,
        FileModel.owner_id == current_user.id
    ).with_for_update().first()

    if not db_file:
        raise HTTPException(
            status_code=404,
            detail="File not found"
        )

    # Determine the S3 object key
    if is_s3_object_key(db_file.file_path):
        s3_object_key = db_file.file_path

        try:
            if encrypted_file_exists(s3_object_key):
                raise HTTPException(
                    status_code=409,
                    detail="File is already present in storage"
                )
        except StorageError as exc:
            raise HTTPException(
                status_code=503,
                detail="Could not check AWS S3 storage"
            ) from exc

    else:
        # Support legacy local storage records
        try:
            stored_path = _resolve_stored_path(db_file.file_path)
        except OSError as exc:
            raise HTTPException(
                status_code=500,
                detail="Stored file could not be accessed"
            ) from exc

        if stored_path.exists():
            raise HTTPException(
                status_code=409,
                detail="File is already present in storage"
            )

        # Move restored legacy files to S3
        s3_object_key = generate_s3_object_key(
            db_file.owner_id
        )

    plaintext = b""
    total_size = 0
    s3_upload_completed = False

    try:
        # Read and validate original file
        plaintext = file.file.read(MAX_FILE_SIZE + 1)
        total_size = len(plaintext)

        if total_size > MAX_FILE_SIZE:
            raise HTTPException(
                status_code=413,
                detail="File size exceeds the 25 MB limit"
            )

        if not plaintext:
            raise HTTPException(
                status_code=400,
                detail="Empty files are not allowed"
            )

        # Encrypt using existing AES-256-GCM encryption
        encrypted_contents, wrapped_key = encrypt_file(
            plaintext,
            db_file.id,
            db_file.owner_id
        )

        # Upload encrypted contents to AWS S3
        upload_encrypted_file(
            s3_object_key,
            encrypted_contents
        )

        s3_upload_completed = True

        # Update PostgreSQL metadata
        db_file.file_path = s3_object_key
        db_file.wrapped_key = wrapped_key
        db_file.encryption_version = current_encryption_version()
        db_file.size_bytes = total_size

        db.commit()
        db.refresh(db_file)

    except HTTPException:
        db.rollback()

        if s3_upload_completed:
            try:
                delete_encrypted_file(s3_object_key)
            except StorageError:
                logger.exception(
                    "S3 cleanup failed during restore for file %s",
                    file_id
                )

        raise

    except EncryptionConfigurationError as exc:
        db.rollback()

        if s3_upload_completed:
            try:
                delete_encrypted_file(s3_object_key)
            except StorageError:
                logger.exception(
                    "S3 cleanup failed during restore for file %s",
                    file_id
                )

        raise HTTPException(
            status_code=503,
            detail=str(exc)
        ) from exc

    except StorageError as exc:
        db.rollback()

        if s3_upload_completed:
            try:
                delete_encrypted_file(s3_object_key)
            except StorageError:
                logger.exception(
                    "S3 cleanup failed during restore for file %s",
                    file_id
                )

        raise HTTPException(
            status_code=503,
            detail="AWS S3 restore operation failed"
        ) from exc

    except (OSError, SQLAlchemyError, FileEncryptionError) as exc:
        db.rollback()

        if s3_upload_completed:
            try:
                delete_encrypted_file(s3_object_key)
            except StorageError:
                logger.exception(
                    "S3 cleanup failed during restore for file %s",
                    file_id
                )

        raise HTTPException(
            status_code=500,
            detail="File restore failed"
        ) from exc

    finally:
        file.file.close()
        del plaintext

    # MongoDB audit logging
    try:
        record_audit_event(
            "FILE_RESTORED",
            user_id=current_user.id,
            user_email=current_user.email,
            details={"file_id": db_file.id, "filename": db_file.filename},
            request=request,
        )
    except Exception:
        logger.exception("File restore audit logging failed")

    return {
        "message": "File restored successfully",
        "file_id": db_file.id,
        "filename": db_file.filename,
        "size_bytes": total_size
    }


# ---------------------------------
# UPLOAD FILE
# ---------------------------------

@router.post("/upload", status_code=status.HTTP_201_CREATED)
def upload_file(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    request: Request = None,
):
    if current_user.role == "admin":
        raise HTTPException(status_code=403, detail="Administrators cannot upload or manage files")
    if not file.filename:
        raise HTTPException(
            status_code=400,
            detail="Filename is required"
        )

    original_filename = os.path.basename(
        file.filename.replace("\\", "/")
    )

    if not original_filename or original_filename in (".", ".."):
        raise HTTPException(
            status_code=400,
            detail="Invalid filename"
        )

    plaintext = b""
    s3_object_key = None
    s3_upload_completed = False
    total_size = 0

    try:
        plaintext = file.file.read(MAX_FILE_SIZE + 1)
        total_size = len(plaintext)

        if total_size > MAX_FILE_SIZE:
            raise HTTPException(
                status_code=413,
                detail="File size exceeds the 25 MB limit"
            )

        if not plaintext:
            raise HTTPException(
                status_code=400,
                detail="Empty files are not allowed"
            )

        # Create database record first to obtain file ID
        db_file = FileModel(
            filename=original_filename,
            file_path="",
            owner_id=current_user.id,
            folder_id=None
        )

        db.add(db_file)
        db.flush()

        # Generate a unique private S3 object key
        s3_object_key = generate_s3_object_key(
            current_user.id
        )

        # Encrypt file using existing AES-256-GCM encryption
        encrypted_contents, wrapped_key = encrypt_file(
            plaintext,
            db_file.id,
            current_user.id
        )

        db_file.wrapped_key = wrapped_key
        db_file.encryption_version = current_encryption_version()

        # Save S3 object key in PostgreSQL
        db_file.file_path = s3_object_key

        # Upload encrypted bytes to AWS S3
        upload_encrypted_file(
            s3_object_key,
            encrypted_contents
        )

        s3_upload_completed = True

        # Commit database transaction
        db.commit()

    except HTTPException:
        db.rollback()

        if s3_upload_completed:
            try:
                delete_encrypted_file(s3_object_key)
            except StorageError:
                logger.exception(
                    "S3 cleanup failed after upload error"
                )

        raise

    except EncryptionConfigurationError as exc:
        db.rollback()

        if s3_upload_completed:
            try:
                delete_encrypted_file(s3_object_key)
            except StorageError:
                logger.exception(
                    "S3 cleanup failed after encryption error"
                )

        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc)
        ) from exc

    except StorageError as exc:
        db.rollback()

        if s3_upload_completed:
            try:
                delete_encrypted_file(s3_object_key)
            except StorageError:
                logger.exception(
                    "S3 cleanup failed after storage error"
                )

        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="AWS S3 storage operation failed"
        ) from exc

    except (OSError, SQLAlchemyError, FileEncryptionError) as exc:
        db.rollback()

        if s3_upload_completed:
            try:
                delete_encrypted_file(s3_object_key)
            except StorageError:
                logger.exception(
                    "S3 cleanup failed after upload error"
                )

        raise HTTPException(
            status_code=500,
            detail="File upload failed"
        ) from exc

    finally:
        file.file.close()
        del plaintext

    try:
        db.refresh(db_file)
    except SQLAlchemyError:
        logger.exception(
            "Could not refresh uploaded file record %s",
            db_file.id
        )

    record_audit_event(
        "FILE_UPLOAD",
        user_id=current_user.id,
        user_email=current_user.email,
        details={
            "file_id": db_file.id,
            "filename": original_filename,
            "size_bytes": total_size,
            **_organization_details(db, current_user.id),
        },
        request=request,
    )

    return {
        "message": "File uploaded successfully",
        "file_id": db_file.id,
        "filename": db_file.filename,
        "category": db_file.category,
        "size_bytes": total_size,
        "owner_id": current_user.id,
        "folder_id": db_file.folder_id
    }


@router.patch("/{file_id}/rename")
def rename_file(
    file_id: int,
    name: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    request: Request = None,
):
    if current_user.role == "admin":
        raise HTTPException(status_code=403, detail="Administrators cannot manage user files")
    db_file = db.query(FileModel).filter(
        FileModel.id == file_id,
        FileModel.owner_id == current_user.id,
    ).first()
    if db_file is None:
        raise HTTPException(status_code=404, detail="File not found")
    name = name.strip()
    if not name or len(name) > 255:
        raise HTTPException(status_code=400, detail="File name must contain 1 to 255 characters")
    db_file.filename = name
    try:
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(status_code=500, detail="Could not rename file") from exc
    record_audit_event(
        "FILE_RENAMED",
        user_id=current_user.id,
        user_email=current_user.email,
        details={
            "file_id": db_file.id,
            "filename": db_file.filename,
            **_organization_details(db, current_user.id),
        },
        request=request,
    )
    return {"file_id": db_file.id, "filename": db_file.filename}


@router.patch("/{file_id}/category")
def categorize_file(
    file_id: int,
    category: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    request: Request = None,
):
    if current_user.role == "admin":
        raise HTTPException(status_code=403, detail="Administrators cannot manage user files")
    db_file = db.query(FileModel).filter(
        FileModel.id == file_id,
        FileModel.owner_id == current_user.id,
    ).first()
    if db_file is None:
        raise HTTPException(status_code=404, detail="File not found")
    category = category.strip()
    if not category or len(category) > 100:
        raise HTTPException(status_code=400, detail="Category must contain 1 to 100 characters")
    db_file.category = category
    try:
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(status_code=500, detail="Could not categorize file") from exc
    record_audit_event(
        "FILE_CATEGORIZED",
        user_id=current_user.id,
        user_email=current_user.email,
        details={
            "file_id": db_file.id,
            "category": category,
            **_organization_details(db, current_user.id),
        },
        request=request,
    )
    return {"file_id": db_file.id, "category": db_file.category}


@router.get("/{file_id}/download")
def download_file(
    file_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    request: Request = None,
    background_tasks: BackgroundTasks = None,
):
    if current_user.role == "admin":
        raise HTTPException(status_code=403, detail="Administrators cannot access user file contents")
    db_file = db.query(FileModel).filter(
        FileModel.id == file_id
    ).first()

    if db_file is None:
        raise HTTPException(status_code=404, detail="File not found")

    if db_file.owner_id != current_user.id:
        grant = active_file_grant(db, db_file.id, current_user.id)
        if (
            grant is None
            or grant.owner_id != db_file.owner_id
            or grant.permission not in ("download", "download_and_reshare")
        ):
            raise HTTPException(status_code=404, detail="File not found")
    response = download_db_file(db_file)
    record_audit_event(
        "FILE_DOWNLOAD",
        user_id=current_user.id,
        user_email=current_user.email,
        details={
            "file_id": db_file.id,
            "filename": db_file.filename,
            **_organization_details(db, db_file.owner_id),
        },
        request=request,
    )
    if background_tasks is not None:
        owner = current_user if db_file.owner_id == current_user.id else db.query(User).filter(
            User.id == db_file.owner_id,
            User.is_active.is_(True),
        ).first()
        notify_file_download(
            file_id=db_file.id,
            filename=db_file.filename,
            owner_user_id=db_file.owner_id,
            owner_email=owner.email if owner is not None else None,
            downloader_user_id=current_user.id,
            downloader_email=current_user.email,
            background_tasks=background_tasks,
        )
    return response


@router.get("/{file_id}/view")
def view_file(
    file_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    request: Request = None,
):
    if current_user.role == "admin":
        raise HTTPException(status_code=403, detail="Administrators cannot access user file contents")
    db_file = db.query(FileModel).filter(FileModel.id == file_id).first()
    if db_file is None:
        raise HTTPException(status_code=404, detail="File not found")
    if db_file.owner_id != current_user.id:
        grant = active_file_grant(db, db_file.id, current_user.id)
        if (
            grant is None
            or grant.owner_id != db_file.owner_id
            or grant.permission != "view"
        ):
            raise HTTPException(status_code=404, detail="File not found")
    response = inline_preview_response(db_file)
    record_audit_event(
        "FILE_VIEW",
        user_id=current_user.id,
        user_email=current_user.email,
        details={
            "file_id": db_file.id,
            "filename": db_file.filename,
            **_organization_details(db, db_file.owner_id),
        },
        request=request,
    )
    return response


# def download_db_file(db_file: FileModel) -> Response:
#     if not db_file.wrapped_key or not db_file.encryption_version:
#         raise HTTPException(
#             status_code=500,
#             detail="File encryption metadata is missing or unsupported"
#         )

#     if is_s3_object_key(db_file.file_path):
#         try:
#             encrypted_contents = download_encrypted_file(db_file.file_path)
#         except StorageError as exc:
#             raise HTTPException(
#                 status_code=500,
#                 detail="Stored file could not be read"
#             ) from exc
#     else:
#         try:
#             stored_path = _resolve_stored_path(db_file.file_path)
#         except OSError as exc:
#             raise HTTPException(
#                 status_code=500,
#                 detail="Stored file could not be accessed"
#             ) from exc

#         if not stored_path.is_file():
#             raise HTTPException(
#                 status_code=500,
#                 detail={
#                     "code": "encrypted_file_missing",
#                     "message": (
#                         "Encrypted file is missing from storage. Restore it using "
#                         "the original file."
#                     )
#                 }
#             )

#         try:
#             encrypted_contents = stored_path.read_bytes()
#         except OSError as exc:
#             raise HTTPException(
#                 status_code=500,
#                 detail="Stored file could not be read"
#             ) from exc

#     try:
#         plaintext = decrypt_file(
#             encrypted_contents,
#             db_file.wrapped_key,
#             db_file.id,
#             db_file.owner_id,
#             db_file.encryption_version
#         )
#     except EncryptionConfigurationError as exc:
#         raise HTTPException(
#             status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
#             detail=str(exc)
#         ) from exc
#     except FileEncryptionError as exc:
#         raise HTTPException(
#             status_code=500,
#             detail="File could not be decrypted"
#         ) from exc

#     return Response(
#         content=plaintext,
#         media_type="application/octet-stream",
#         headers={
#             "Content-Disposition": (
#                 f"attachment; filename*=UTF-8''{quote(db_file.filename, safe='')}"
#             ),
#             "Cache-Control": "private, no-store"
#         }
#     )


def download_db_file(db_file: FileModel) -> Response:
    if (
        not db_file.wrapped_key
        or not db_file.encryption_version
    ):
        raise HTTPException(
            status_code=500,
            detail="File encryption metadata is missing or unsupported"
        )

    try:
        # Retrieve encrypted contents from S3 or legacy local storage
        if is_s3_object_key(db_file.file_path):

            if not encrypted_file_exists(db_file.file_path):
                raise HTTPException(
                    status_code=500,
                    detail={
                        "code": "encrypted_file_missing",
                        "message": "Encrypted file is missing from AWS S3."
                    }
                )

            encrypted_contents = download_encrypted_file(
                db_file.file_path
            )

        else:
            stored_path = _resolve_stored_path(db_file.file_path)

            if not stored_path.is_file():
                raise HTTPException(
                    status_code=500,
                    detail={
                        "code": "encrypted_file_missing",
                        "message": (
                            "Encrypted file is missing from storage. "
                            "Restore it using the original file."
                        )
                    }
                )

            encrypted_contents = stored_path.read_bytes()

    except HTTPException:
        raise

    except StorageError as exc:
        logger.exception(
            "Could not retrieve encrypted file %s",
            db_file.id
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Could not retrieve file from storage"
        ) from exc

    except OSError as exc:
        raise HTTPException(
            status_code=500,
            detail="Stored file could not be read"
        ) from exc

    # Decrypt using existing AES-256-GCM encryption
    try:
        plaintext = decrypt_file(
            encrypted_contents,
            db_file.wrapped_key,
            db_file.id,
            db_file.owner_id,
            db_file.encryption_version
        )

    except EncryptionConfigurationError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc)
        ) from exc

    except FileEncryptionError as exc:
        raise HTTPException(
            status_code=500,
            detail="File could not be decrypted"
        ) from exc

    return Response(
        content=plaintext,
        media_type="application/octet-stream",
        headers={
            "Content-Disposition": (
                f"attachment; filename*=UTF-8''{quote(db_file.filename, safe='')}"
            ),
            "Cache-Control": "private, no-store"
        }
    )


@router.get("/{file_id}/versions")
def list_file_versions(
    file_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if current_user.role == "admin":
        raise HTTPException(status_code=403, detail="Administrators cannot access user file versions")
    db_file = db.query(FileModel).filter(
        FileModel.id == file_id,
        FileModel.owner_id == current_user.id,
    ).first()
    if db_file is None:
        raise HTTPException(status_code=404, detail="File not found")

    previous_versions = db.query(FileVersion).filter(
        FileVersion.file_id == file_id
    ).order_by(FileVersion.version_number.desc()).all()
    items = [{
        "version_number": db_file.current_version,
        "current": True,
        "size_bytes": db_file.size_bytes,
        "created_at": db_file.current_version_created_at,
    }]
    items.extend({
        "version_number": version.version_number,
        "current": False,
        "size_bytes": version.size_bytes,
        "created_at": version.created_at,
    } for version in previous_versions)
    return {"file_id": file_id, "items": items}


@router.post("/{file_id}/versions", status_code=status.HTTP_201_CREATED)
def upload_file_version(
    file_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    request: Request = None,
):
    if current_user.role == "admin":
        raise HTTPException(status_code=403, detail="Administrators cannot manage user file versions")
    db_file = db.query(FileModel).filter(
        FileModel.id == file_id,
        FileModel.owner_id == current_user.id,
    ).with_for_update().first()
    if db_file is None:
        raise HTTPException(status_code=404, detail="File not found")
    if not db_file.wrapped_key or not db_file.encryption_version:
        raise HTTPException(
            status_code=409,
            detail="This file must be restored with its original before versioning",
        )
    if not is_stored_file_available(db_file.file_path):
        raise HTTPException(
            status_code=409,
            detail="Restore the current file before uploading another version",
        )

    plaintext = b""
    object_key = None
    uploaded = False
    try:
        plaintext = file.file.read(MAX_FILE_SIZE + 1)
        if not plaintext:
            raise HTTPException(status_code=400, detail="Empty files are not allowed")
        if len(plaintext) > MAX_FILE_SIZE:
            raise HTTPException(status_code=413, detail="File size exceeds the 25 MB limit")

        encrypted_contents, wrapped_key = encrypt_file(
            plaintext,
            db_file.id,
            db_file.owner_id,
        )
        object_key = generate_s3_object_key(db_file.owner_id)
        upload_encrypted_file(object_key, encrypted_contents)
        uploaded = True

        db.add(FileVersion(
            file_id=db_file.id,
            version_number=db_file.current_version,
            file_path=db_file.file_path,
            wrapped_key=db_file.wrapped_key,
            encryption_version=db_file.encryption_version,
            size_bytes=db_file.size_bytes,
            created_at=db_file.current_version_created_at,
        ))
        db_file.file_path = object_key
        db_file.wrapped_key = wrapped_key
        db_file.encryption_version = current_encryption_version()
        db_file.size_bytes = len(plaintext)
        db_file.current_version += 1
        db_file.current_version_created_at = datetime.now(timezone.utc)
        db.commit()
    except HTTPException:
        db.rollback()
        if uploaded and object_key:
            try:
                delete_encrypted_file(object_key)
            except StorageError:
                logger.exception("Could not remove incomplete file version for %s", file_id)
        raise
    except (EncryptionConfigurationError, StorageError, OSError, SQLAlchemyError, FileEncryptionError) as exc:
        db.rollback()
        if uploaded and object_key:
            try:
                delete_encrypted_file(object_key)
            except StorageError:
                logger.exception("Could not remove incomplete file version for %s", file_id)
        logger.exception("File version upload failed for %s", file_id)
        raise HTTPException(
            status_code=503 if isinstance(exc, (EncryptionConfigurationError, StorageError)) else 500,
            detail="File version could not be uploaded",
        ) from exc
    finally:
        file.file.close()
        del plaintext

    record_audit_event(
        "FILE_VERSION_UPLOADED",
        user_id=current_user.id,
        user_email=current_user.email,
        details={
            "file_id": db_file.id,
            "filename": db_file.filename,
            "version_number": db_file.current_version,
            "size_bytes": db_file.size_bytes,
        },
        request=request,
    )
    return {
        "message": "File version uploaded",
        "file_id": db_file.id,
        "version_number": db_file.current_version,
        "size_bytes": db_file.size_bytes,
    }


@router.post("/{file_id}/versions/{version_number}/restore")
def restore_file_version(
    file_id: int,
    version_number: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    request: Request = None,
):
    if current_user.role == "admin":
        raise HTTPException(status_code=403, detail="Administrators cannot manage user file versions")
    db_file = db.query(FileModel).filter(
        FileModel.id == file_id,
        FileModel.owner_id == current_user.id,
    ).with_for_update().first()
    if db_file is None:
        raise HTTPException(status_code=404, detail="File not found")
    if version_number == db_file.current_version:
        raise HTTPException(status_code=400, detail="That version is already current")

    version = db.query(FileVersion).filter(
        FileVersion.file_id == file_id,
        FileVersion.version_number == version_number,
    ).first()
    if version is None:
        raise HTTPException(status_code=404, detail="File version not found")
    if not is_stored_file_available(version.file_path):
        raise HTTPException(status_code=409, detail="File version is missing from storage")

    db.add(FileVersion(
        file_id=db_file.id,
        version_number=db_file.current_version,
        file_path=db_file.file_path,
        wrapped_key=db_file.wrapped_key,
        encryption_version=db_file.encryption_version,
        size_bytes=db_file.size_bytes,
        created_at=db_file.current_version_created_at,
    ))
    db_file.file_path = version.file_path
    db_file.wrapped_key = version.wrapped_key
    db_file.encryption_version = version.encryption_version
    db_file.size_bytes = version.size_bytes
    db_file.current_version += 1
    db_file.current_version_created_at = datetime.now(timezone.utc)
    try:
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(status_code=500, detail="Could not restore file version") from exc

    record_audit_event(
        "FILE_VERSION_RESTORED",
        user_id=current_user.id,
        user_email=current_user.email,
        details={
            "file_id": db_file.id,
            "filename": db_file.filename,
            "restored_version": version_number,
            "current_version": db_file.current_version,
        },
        request=request,
    )
    return {
        "message": "File version restored",
        "file_id": db_file.id,
        "current_version": db_file.current_version,
    }


# ---------------------------------
# GET USER FILES
# ---------------------------------

@router.get("/my-files")
def get_my_files(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    limit: int = 500,
    offset: int = 0,
):
    if current_user.role == "admin":
        raise HTTPException(status_code=403, detail="Administrators cannot access user file workspaces")
    limit = min(max(limit, 1), 1000)
    offset = max(offset, 0)
    owned_files = db.query(FileModel).filter(
        FileModel.owner_id == current_user.id
    ).all()

    result = {
        item.id: {
            "file_id": item.id,
            "filename": item.filename,
            "category": item.category,
            "owner_id": item.owner_id,
            "folder_id": item.folder_id,
            "storage_available": is_stored_file_available(item.file_path),
            "permission": "owner",
            "can_download": True,
            "can_view": True,
            "can_reshare": True,
            "size_bytes": item.size_bytes,
            "created_at": item.created_at,
            "current_version": item.current_version,
        }
        for item in owned_files
    }

    shared_files = db.query(FileModel, FileShareGrant).join(
        FileShareGrant,
        FileShareGrant.file_id == FileModel.id
    ).filter(
        FileShareGrant.recipient_id == current_user.id,
        FileShareGrant.revoked_at.is_(None)
    ).all()

    for item, grant in shared_files:
        if (
            item.id in result
            or grant.owner_id != item.owner_id
            or grant.permission not in ("view", "download", "download_and_reshare")
            or is_expired(grant.expires_at)
        ):
            continue
        result[item.id] = {
            "file_id": item.id,
            "filename": item.filename,
            "category": item.category,
            "owner_id": item.owner_id,
            "folder_id": item.folder_id,
            "storage_available": is_stored_file_available(item.file_path),
            "permission": grant.permission,
            "can_download": grant.permission in ("download", "download_and_reshare"),
            "can_view": grant.permission == "view",
            "can_reshare": grant.permission == "download_and_reshare",
            "size_bytes": item.size_bytes,
            "created_at": item.created_at,
            "current_version": item.current_version,
        }

    team_files = db.query(TeamFileShare, FileModel, Team).join(
        FileModel,
        FileModel.id == TeamFileShare.file_id,
    ).join(
        Team,
        Team.id == TeamFileShare.team_id,
    ).join(
        TeamMember,
        TeamMember.team_id == Team.id,
    ).filter(
        TeamMember.user_id == current_user.id,
        TeamFileShare.revoked_at.is_(None),
    ).all()
    for share, item, team in team_files:
        if (
            item.id in result
            or is_expired(share.expires_at)
            or share.permission not in ("view", "download")
        ):
            continue
        result[item.id] = {
            "file_id": item.id,
            "filename": item.filename,
            "category": item.category,
            "owner_id": item.owner_id,
            "folder_id": None,
            "storage_available": is_stored_file_available(item.file_path),
            "permission": share.permission,
            "can_download": share.permission == "download",
            "can_view": share.permission == "view",
            "can_reshare": False,
            "team_id": team.id,
            "organization_id": team.organization_id,
            "size_bytes": item.size_bytes,
            "created_at": share.created_at,
            "current_version": item.current_version,
        }

    items = sorted(result.values(), key=lambda item: item["created_at"], reverse=True)
    return items[offset:offset + limit]


@router.get("/summary")
def get_my_file_summary(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if current_user.role == "admin":
        raise HTTPException(status_code=403, detail="Administrators cannot access user file workspaces")
    cache_key = f"trustshare:file-summary:{current_user.id}"
    try:
        cached = redis_client.get(cache_key)
        if cached:
            return json.loads(cached)
    except (RedisError, json.JSONDecodeError):
        logger.warning("File summary cache read skipped")
    owned_files = db.query(FileModel).filter(FileModel.owner_id == current_user.id).all()
    storage_bytes = sum(item.size_bytes or 0 for item in owned_files)
    try:
        recent_activity = list(
            audit_collection.find({
                "$or": [
                    {"user_id": current_user.id},
                    {"details.owner_id": current_user.id},
                ]
            })
            .sort("timestamp", -1)
            .limit(10)
        )
        for item in recent_activity:
            item["_id"] = str(item["_id"])
            if isinstance(item.get("timestamp"), datetime):
                item["timestamp"] = item["timestamp"].isoformat()
    except PyMongoError as exc:
        raise HTTPException(status_code=503, detail="File activity is unavailable") from exc
    summary = {
        "file_count": len(owned_files),
        "storage_bytes": storage_bytes,
        "recent_activity": recent_activity,
    }
    try:
        redis_client.setex(cache_key, 15, json.dumps(summary))
    except RedisError:
        logger.warning("File summary cache write skipped")
    return summary


@router.post("/admin/rotate-encryption-keys")
def rotate_encryption_keys(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role("admin")),
    request: Request = None,
):
    try:
        active_key_id = active_encryption_key_id()
    except EncryptionConfigurationError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc)
        ) from exc

    encrypted_files = db.query(FileModel).with_for_update().all()
    rewrapped_count = 0

    try:
        for db_file in encrypted_files:
            if not db_file.wrapped_key or not db_file.encryption_version:
                raise FileEncryptionError(
                    f"File {db_file.id} has missing encryption metadata"
                )
            try:
                wrapped_key, encryption_version = rewrap_file_key(
                    db_file.wrapped_key,
                    db_file.id,
                    db_file.owner_id,
                    db_file.encryption_version
                )
            except (EncryptionConfigurationError, FileEncryptionError):
                logger.exception(
                    "Could not re-wrap encryption key for file ID %s",
                    db_file.id
                )
                raise
            if wrapped_key != db_file.wrapped_key:
                db_file.wrapped_key = wrapped_key
                db_file.encryption_version = encryption_version
                rewrapped_count += 1
        db.commit()
    except EncryptionConfigurationError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc)
        ) from exc
    except (FileEncryptionError, SQLAlchemyError) as exc:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Encryption key rotation failed; no file keys were changed"
        ) from exc
    record_audit_event(
        "ENCRYPTION_KEY_ROTATION",
        user_id=current_user.id,
        user_email=current_user.email,
        details={
            "active_key_id": active_key_id,
            "files_rewrapped": rewrapped_count,
        },
        request=request,
    )

    return {
        "message": "Encryption key rotation completed",
        "active_key_id": active_key_id,
        "files_rewrapped": rewrapped_count
    }


@router.get("/admin/encryption-key-status")
def get_encryption_key_status(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role("admin"))
):
    try:
        active_key_id = active_encryption_key_id()
        configured_key_ids = configured_encryption_key_ids()
    except EncryptionConfigurationError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc)
        ) from exc

    versions = db.query(
        FileModel.encryption_version,
        func.count(FileModel.id)
    ).group_by(FileModel.encryption_version).all()

    return {
        "active_key_id": active_key_id,
        "configured_key_ids": configured_key_ids,
        "file_versions": [
            {"encryption_version": version, "file_count": count}
            for version, count in versions
        ]
    }


@router.get("/admin/all-files")
def get_all_files_admin(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role("admin"))
):
    raise HTTPException(
        status_code=403,
        detail="Use platform analytics and audit reports for file monitoring",
    )


# ---------------------------------
# MOVE FILE INTO FOLDER
# ---------------------------------

@router.patch("/{file_id}/move/{folder_id}")
def move_file(
    file_id: int,
    folder_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    request: Request = None,
):
    if current_user.role == "admin":
        raise HTTPException(status_code=403, detail="Administrators cannot manage user files")
    db_file = db.query(FileModel).filter(
        FileModel.id == file_id,
        FileModel.owner_id == current_user.id
    ).first()

    if not db_file:
        raise HTTPException(
            status_code=404,
            detail="File not found"
        )

    folder = db.query(Folder).filter(
        Folder.id == folder_id,
        Folder.owner_id == current_user.id
    ).first()

    if not folder:
        raise HTTPException(
            status_code=404,
            detail="Folder not found"
        )

    db_file.folder_id = folder.id

    try:
        db.commit()
        db.refresh(db_file)
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Could not move file"
        )

    record_audit_event(
        "FILE_MOVED",
        user_id=current_user.id,
        user_email=current_user.email,
        details={
            "file_id": db_file.id,
            "filename": db_file.filename,
            "folder_id": folder.id,
            **_organization_details(db, current_user.id),
        },
        request=request,
    )

    return {
        "message": "File moved successfully",
        "file_id": db_file.id,
        "folder_id": folder.id
    }


# ---------------------------------
# VIEW FILES INSIDE A FOLDER
# ---------------------------------

@router.get("/folders/{folder_id}/files")
def get_folder_files(
    folder_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    if current_user.role == "admin":
        raise HTTPException(status_code=403, detail="Administrators cannot access user folders")
    folder = db.query(Folder).filter(
        Folder.id == folder_id,
        Folder.owner_id == current_user.id
    ).first()

    if not folder:
        raise HTTPException(
            status_code=404,
            detail="Folder not found"
        )

    files = db.query(FileModel).filter(
        FileModel.folder_id == folder_id,
        FileModel.owner_id == current_user.id
    ).all()

    return [
        {
            "file_id": item.id,
            "filename": item.filename,
            "folder_id": item.folder_id,
            "storage_available": is_stored_file_available(item.file_path),
            "created_at": item.created_at
        }
        for item in files
    ]


def _delete_stored_file(file_path: str) -> None:
    if not file_path:
        return
    if is_s3_object_key(file_path):
        delete_encrypted_file(file_path)
        return

    try:
        _resolve_stored_path(file_path).unlink()
    except FileNotFoundError:
        pass


@router.delete("/{file_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_file(
    file_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    request: Request = None,
):
    if current_user.role == "admin":
        raise HTTPException(status_code=403, detail="Administrators cannot manage user files")
    db_file = db.query(FileModel).filter(
        FileModel.id == file_id,
        FileModel.owner_id == current_user.id,
    ).with_for_update().first()
    if db_file is None:
        raise HTTPException(status_code=404, detail="File not found")

    filename = db_file.filename
    versions = db.query(FileVersion).filter(
        FileVersion.file_id == file_id
    ).all()
    version_paths = {
        version.file_path for version in versions if version.file_path
    }
    current_path = db_file.file_path
    version_paths.discard(current_path)

    try:
        for stored_path in version_paths:
            _delete_stored_file(stored_path)
        _delete_stored_file(current_path)
    except (OSError, StorageError) as exc:
        logger.exception("Could not remove stored data for file %s", file_id)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="File storage could not be cleaned up; file record was retained",
        ) from exc

    try:
        db.query(ShareLinkDownloadLimit).filter(
            ShareLinkDownloadLimit.link_id.in_(
                db.query(FileShareLink.id).filter(
                    FileShareLink.file_id == file_id
                )
            )
        ).delete(synchronize_session=False)
        db.query(FileShareLink).filter(
            FileShareLink.file_id == file_id
        ).delete(synchronize_session=False)
        db.query(FileShareGrant).filter(
            FileShareGrant.file_id == file_id
        ).delete(synchronize_session=False)
        db.query(FileVersion).filter(
            FileVersion.file_id == file_id
        ).delete(synchronize_session=False)
        db.delete(db_file)
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Could not remove database records for file %s", file_id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="File storage was removed, but its database record could not be deleted",
        ) from exc

    record_audit_event(
        "FILE_DELETED",
        user_id=current_user.id,
        user_email=current_user.email,
        details={
            "file_id": file_id,
            "filename": filename,
            **_organization_details(db, current_user.id),
        },
        request=request,
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def generate_s3_object_key(owner_id: int) -> str:
    """Generate a unique private S3 object key."""
    return f"users/{owner_id}/files/{uuid.uuid4().hex}.enc"


def is_s3_object_key(file_path: str) -> bool:
    """Identify TrustShare S3 object keys."""
    return file_path.startswith("users/")