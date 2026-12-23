
import uuid
from pathlib import Path
from urllib.parse import quote

from fastapi import APIRouter, UploadFile, File, Depends, HTTPException
from fastapi.responses import Response, FileResponse
from sqlalchemy import text
from cryptography.exceptions import InvalidTag

from audit_logs import create_audit_log
from auth import engine, get_current_user, log_activity
from aws_s3 import upload_to_s3, download_from_s3, delete_from_s3
from encryption import encrypt_file, decrypt_file

router = APIRouter()

UPLOAD_DIR = Path(__file__).resolve().parent / "uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

MAX_FILE_SIZE = 5 * 1024 * 1024

ALLOWED_TYPES = {
    ".pdf": ("application/pdf", b"%PDF"),
    ".png": ("image/png", b"\x89PNG\r\n\x1a\n"),
    ".jpg": ("image/jpeg", b"\xff\xd8\xff"),
    ".jpeg": ("image/jpeg", b"\xff\xd8\xff"),
}


# ACTIVITY AND AUDIT LOGGING
def record_activity(
    user_id,
    action,
    details,
    status="success",
    file_id=None
):
    try:
        log_activity(
            user_id=user_id,
            action=action,
            details=details,
            status=status
        )
    except Exception as e:
        print(f"Activity logging failed: {e}")

    try:
        with engine.begin() as conn:
            create_audit_log(
                conn=conn,
                user_id=user_id,
                action=action,
                details=f"{details} | Status: {status}",
                file_id=file_id
            )
    except Exception as e:
        print(f"Audit logging failed: {e}")


# UPLOAD AND ENCRYPT FILE
@router.post("/upload")
async def upload_file(
    file: UploadFile = File(...),
    user=Depends(get_current_user)
):

    # Only Individual and Team can upload
    if user["role"] not in ["individual", "team"]:

        record_activity(
            user_id=user["id"],
            action="FILE_UPLOAD",
            details="Unauthorized upload attempt",
            status="failed"
        )

        raise HTTPException(
            status_code=403,
            detail="Only Individual and Team users can upload files"
        )

    original_name = (
        file.filename or "uploaded_file"
    ).replace("\\", "/").split("/")[-1]

    extension = Path(original_name).suffix.lower()

    if extension not in ALLOWED_TYPES:
        raise HTTPException(
            400, "Only PDF, PNG and JPG files are allowed"
        )

    expected_type, signature = ALLOWED_TYPES[extension]

    if file.content_type != expected_type:
        raise HTTPException(400, "Invalid file type")

    stored_name = f"{uuid.uuid4().hex}.enc"
    uploaded_to_s3 = False
    file_id = None

    try:

        file_data = await file.read(MAX_FILE_SIZE + 1)

        if not file_data:
            raise HTTPException(400, "Empty files are not allowed")

        if len(file_data) > MAX_FILE_SIZE:
            raise HTTPException(413, "File size must be under 5 MB")

        if not file_data.startswith(signature):
            raise HTTPException(
                400, "File content does not match its extension"
            )

        # AES-256-GCM ENCRYPTION
        result = encrypt_file(file_data)

        encrypted_data = result["encrypted_data"]
        nonce = result["nonce"]
        key_version = result["key_version"]

        # UPLOAD ENCRYPTED FILE TO AWS S3
        if not upload_to_s3(encrypted_data, stored_name):
            raise HTTPException(
                500, "Failed to upload encrypted file to AWS S3"
            )

        uploaded_to_s3 = True

        # SAVE FILE DETAILS IN DATABASE
        with engine.begin() as conn:

            db_result = conn.execute(
                text("""
                    INSERT INTO file_records (
                        owner_id,
                        original_filename,
                        stored_filename,
                        content_type,
                        file_size,
                        encryption_nonce,
                        encryption_key_version
                    )
                    VALUES (
                        :owner_id,
                        :original_name,
                        :stored_name,
                        :content_type,
                        :file_size,
                        :nonce,
                        :key_version
                    )
                    RETURNING id
                """),
                {
                    "owner_id": user["id"],
                    "original_name": original_name,
                    "stored_name": stored_name,
                    "content_type": expected_type,
                    "file_size": len(file_data),
                    "nonce": nonce,
                    "key_version": key_version
                }
            )

            file_id = db_result.scalar_one()

        record_activity(
            user_id=user["id"],
            action="FILE_UPLOAD",
            details=f"Uploaded file: {original_name}, File ID: {file_id}",
            status="success",
            file_id=file_id
        )

        return {
            "message": "File uploaded and encrypted successfully",
            "file_id": file_id,
            "filename": original_name,
            "size": len(file_data),
            "encryption": "AES-256-GCM",
            "key_version": key_version,
            "encrypted": True,
            "storage": "AWS S3"
        }

    except HTTPException:

        if uploaded_to_s3:
            delete_from_s3(stored_name)

        record_activity(
            user_id=user["id"],
            action="FILE_UPLOAD",
            details=f"File upload failed: {original_name}",
            status="failed",
            file_id=file_id
        )

        raise

    except Exception as e:

        if uploaded_to_s3:
            delete_from_s3(stored_name)

        print(f"File upload error: {e}")

        record_activity(
            user_id=user["id"],
            action="FILE_UPLOAD",
            details=f"File upload failed: {original_name}",
            status="failed",
            file_id=file_id
        )

        raise HTTPException(
            500, "File upload or encryption failed"
        )

    finally:
        await file.close()


# LIST USER FILES
@router.get("/files")
def list_files(user=Depends(get_current_user)):

    # Only Individual and Team can view personal files
    if user["role"] not in ["individual", "team"]:

        record_activity(
            user_id=user["id"],
            action="FILE_LIST",
            details="Unauthorized attempt to view personal files",
            status="failed"
        )

        raise HTTPException(
            status_code=403,
            detail="Only Individual and Team users can view personal files"
        )

    with engine.connect() as conn:

        files = conn.execute(
            text("""
                SELECT id, original_filename, content_type,
                       file_size, uploaded_at
                FROM file_records
                WHERE owner_id = :owner_id
                ORDER BY uploaded_at DESC
            """),
            {"owner_id": user["id"]}
        ).mappings().all()

    return [dict(file) for file in files]


# ADMIN - VIEW ALL USERS FILES
@router.get("/admin/files")
def admin_view_all_files(user=Depends(get_current_user)):

    if user["role"] != "admin":
        raise HTTPException(
            status_code=403,
            detail="Only admin can view all files"
        )

    with engine.connect() as conn:

        files = conn.execute(
            text("""
                SELECT
                    f.id,
                    f.original_filename,
                    f.content_type,
                    f.file_size,
                    f.uploaded_at,
                    f.owner_id,
                    u.name AS owner_name,
                    u.email AS owner_email,
                    u.role AS owner_role
                FROM file_records f
                JOIN users u ON f.owner_id = u.id
                ORDER BY f.uploaded_at DESC
            """)
        ).mappings().all()

    return {
        "total_files": len(files),
        "files": [dict(file) for file in files]
    }


# DOWNLOAD AND DECRYPT FILE
@router.get("/files/{file_id}/download")
def download_file(
    file_id: int,
    user=Depends(get_current_user)
):

    # Only Individual and Team can download their own files
    if user["role"] not in ["individual", "team"]:

        record_activity(
            user_id=user["id"],
            action="FILE_DOWNLOAD",
            details=f"Unauthorized download attempt. File ID: {file_id}",
            status="failed",
            file_id=file_id
        )

        raise HTTPException(
            status_code=403,
            detail="Only Individual and Team users can download personal files"
        )

    with engine.connect() as conn:

        file = conn.execute(
            text("""
                SELECT original_filename,
                       stored_filename,
                       content_type,
                       encryption_nonce,
                       encryption_key_version
                FROM file_records
                WHERE id = :file_id
                AND owner_id = :owner_id
            """),
            {
                "file_id": file_id,
                "owner_id": user["id"]
            }
        ).mappings().first()

    if not file:
        record_activity(
            user_id=user["id"],
            action="FILE_DOWNLOAD",
            details=f"File access denied or file not found. File ID: {file_id}",
            status="failed",
            file_id=file_id
        )

        raise HTTPException(404, "File not found")

    file_path = UPLOAD_DIR / file["stored_filename"]

    # SUPPORT OLDER LOCAL FILES
    if not file["encryption_nonce"]:

        if file_path.is_file():

            record_activity(
                user_id=user["id"],
                action="FILE_DOWNLOAD",
                details=f"Downloaded file: {file['original_filename']}, File ID: {file_id}",
                status="success",
                file_id=file_id
            )

            return FileResponse(
                path=file_path,
                filename=file["original_filename"],
                media_type=file["content_type"]
            )

        record_activity(
            user_id=user["id"],
            action="FILE_DOWNLOAD",
            details=f"Stored file not found. File ID: {file_id}",
            status="failed",
            file_id=file_id
        )

        raise HTTPException(404, "Stored file not found")

    try:

        encrypted_data = download_from_s3(
            file["stored_filename"]
        )

        if encrypted_data is None:
            record_activity(
                user_id=user["id"],
                action="FILE_DOWNLOAD",
                details=f"File not found in AWS S3. File ID: {file_id}",
                status="failed",
                file_id=file_id
            )

            raise HTTPException(
                404, "File not found in AWS S3"
            )

        decrypted_data = decrypt_file(
            encrypted_data,
            file["encryption_nonce"],
            file["encryption_key_version"] or 1
        )

        safe_filename = file["original_filename"].replace('"', "")
        encoded_filename = quote(safe_filename)

        record_activity(
            user_id=user["id"],
            action="FILE_DOWNLOAD",
            details=f"Downloaded file: {safe_filename}, File ID: {file_id}",
            status="success",
            file_id=file_id
        )

        return Response(
            content=decrypted_data,
            media_type=file["content_type"],
            headers={
                "Content-Disposition":
                    f"attachment; filename*=UTF-8''{encoded_filename}",
                "Cache-Control": "no-store",
                "X-Content-Type-Options": "nosniff"
            }
        )

    except (InvalidTag, ValueError):

        record_activity(
            user_id=user["id"],
            action="FILE_DOWNLOAD",
            details=f"File decryption failed. File ID: {file_id}",
            status="failed",
            file_id=file_id
        )

        raise HTTPException(
            500,
            "File integrity verification failed or decryption failed"
        )

    except HTTPException:
        raise


# DELETE FILE
@router.delete("/files/{file_id}")
def delete_file(
    file_id: int,
    user=Depends(get_current_user)
):

    # Only Individual and Team can delete their own files
    if user["role"] not in ["individual", "team"]:

        record_activity(
            user_id=user["id"],
            action="FILE_DELETE",
            details=f"Unauthorized delete attempt. File ID: {file_id}",
            status="failed",
            file_id=file_id
        )

        raise HTTPException(
            status_code=403,
            detail="Only Individual and Team users can delete files"
        )

    with engine.connect() as conn:

        file = conn.execute(
            text("""
                SELECT original_filename, stored_filename
                FROM file_records
                WHERE id = :file_id
                AND owner_id = :owner_id
            """),
            {
                "file_id": file_id,
                "owner_id": user["id"]
            }
        ).mappings().first()

    if not file:
        record_activity(
            user_id=user["id"],
            action="FILE_DELETE",
            details=f"File not found. File ID: {file_id}",
            status="failed",
            file_id=file_id
        )

        raise HTTPException(404, "File not found")

    # DELETE FILE FROM AWS S3
    if not delete_from_s3(file["stored_filename"]):
        record_activity(
            user_id=user["id"],
            action="FILE_DELETE",
            details=f"Failed to delete file from AWS S3. File ID: {file_id}",
            status="failed",
            file_id=file_id
        )

        raise HTTPException(
            500, "Failed to delete file from AWS S3"
        )

    # DELETE DATABASE RECORD
    with engine.begin() as conn:

        conn.execute(
            text("""
                DELETE FROM file_records
                WHERE id = :file_id
                AND owner_id = :owner_id
            """),
            {
                "file_id": file_id,
                "owner_id": user["id"]
            }
        )

    record_activity(
        user_id=user["id"],
        action="FILE_DELETE",
        details=f"Deleted file: {file['original_filename']}, File ID: {file_id}",
        status="success",
        file_id=file_id
    )

    return {
        "message": "File deleted successfully",
        "storage": "AWS S3"
    }
