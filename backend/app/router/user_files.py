import os
import base64
import logging
import uuid
import secrets
import io
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote

import cloudinary
import cloudinary.uploader
import cloudinary.utils
import requests
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from pydantic import BaseModel, Field
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from dotenv import load_dotenv

from app.database import get_db
from app.models import ActivityLog, FilePermission, Files, ShareLink, Users
from app.dependency import get_current_user
from app.router.auth import create_token, decode_token

load_dotenv(Path(__file__).parents[1] / '.env')
router = APIRouter(prefix='/files', tags=['Files'])
STORAGE_DIR = Path(__file__).parents[1].parent / 'secure_storage'
STORAGE_DIR.mkdir(parents=True, exist_ok=True)
MAX_FILE_SIZE = 20 * 1024 * 1024
logger = logging.getLogger(__name__)
CLOUDINARY_CLOUD_NAME = os.getenv('CLOUDINARY_CLOUD_NAME')
CLOUDINARY_API_KEY = os.getenv('CLOUDINARY_API_KEY')
CLOUDINARY_API_SECRET = os.getenv('CLOUDINARY_API_SECRET')
cloudinary.config(
    cloud_name=CLOUDINARY_CLOUD_NAME,
    api_key=CLOUDINARY_API_KEY,
    api_secret=CLOUDINARY_API_SECRET,
    secure=True,
)
AES_256_KEY_SIZE = 32
AES_GCM_NONCE_SIZE = 12
AES_GCM_TAG_SIZE = 16
FILE_FORMAT_MAGIC = b'TSF1'

key_value = os.getenv('FILE_ENCRYPTION_KEY')
if not key_value:
    raise RuntimeError('FILE_ENCRYPTION_KEY is missing')
try:
    ENCRYPTION_KEY = base64.b64decode(key_value, validate=True)
except Exception as exc:
    raise RuntimeError('FILE_ENCRYPTION_KEY must be valid base64') from exc
if len(ENCRYPTION_KEY) != AES_256_KEY_SIZE:
    raise RuntimeError('FILE_ENCRYPTION_KEY must decode to exactly 32 bytes for AES-256')

def generate_data_key() -> bytes:
    return secrets.token_bytes(AES_256_KEY_SIZE)


def wrap_data_key(data_key: bytes) -> str:
    nonce = os.urandom(AES_GCM_NONCE_SIZE)
    ciphertext = AESGCM(ENCRYPTION_KEY).encrypt(nonce, data_key, None)
    return base64.b64encode(nonce + ciphertext).decode('ascii')


def unwrap_data_key(wrapped_key: str) -> bytes:
    try:
        payload = base64.b64decode(wrapped_key, validate=True)
        if len(payload) < AES_GCM_NONCE_SIZE + AES_GCM_TAG_SIZE:
            raise ValueError('invalid wrapped key')
        data_key = AESGCM(ENCRYPTION_KEY).decrypt(
            payload[:AES_GCM_NONCE_SIZE], payload[AES_GCM_NONCE_SIZE:], None
        )
        if len(data_key) != AES_256_KEY_SIZE:
            raise ValueError('invalid data key length')
        return data_key
    except Exception as exc:
        raise HTTPException(status_code=500, detail='Encryption key could not be opened') from exc


def encrypt_file(contents: bytes, data_key: bytes = None) -> bytes:
    key = data_key or ENCRYPTION_KEY
    nonce = os.urandom(AES_GCM_NONCE_SIZE)
    ciphertext = AESGCM(key).encrypt(nonce, contents, None)
    return FILE_FORMAT_MAGIC + nonce + ciphertext


def is_cloudinary_location(storage_location: str) -> bool:
    return storage_location.startswith('cloudinary://')


def cloudinary_public_id(storage_location: str) -> str:
    prefix = 'cloudinary://'
    if not storage_location.startswith(prefix):
        raise HTTPException(status_code=500, detail='Invalid Cloudinary object reference')
    return storage_location[len(prefix):]


def store_encrypted(storage_location: str, encrypted_contents: bytes) -> None:
    if not all((CLOUDINARY_CLOUD_NAME, CLOUDINARY_API_KEY, CLOUDINARY_API_SECRET)):
        raise HTTPException(status_code=503, detail='Cloudinary credentials are not configured on the backend')
    public_id = cloudinary_public_id(storage_location)
    try:
        cloudinary.uploader.upload(
            io.BytesIO(encrypted_contents),
            public_id=public_id,
            resource_type='raw',
            type='authenticated',
            overwrite=True,
            invalidate=True,
        )
    except Exception as exc:
        logger.exception('Could not upload encrypted file to Cloudinary')
        raise HTTPException(status_code=502, detail='Encrypted file could not be stored in Cloudinary') from exc


def load_encrypted(storage_location: str) -> bytes:
    if not is_cloudinary_location(storage_location):
        try:
            return Path(storage_location).read_bytes()
        except OSError as exc:
            raise HTTPException(status_code=500, detail='Stored file is unavailable') from exc

    if not all((CLOUDINARY_CLOUD_NAME, CLOUDINARY_API_KEY, CLOUDINARY_API_SECRET)):
        raise HTTPException(status_code=503, detail='Cloudinary credentials are not configured on the backend')
    public_id = cloudinary_public_id(storage_location)
    try:
        signed_url, _ = cloudinary.utils.cloudinary_url(
            public_id,
            resource_type='raw',
            type='authenticated',
            secure=True,
            sign_url=True,
        )
        response = requests.get(signed_url, timeout=30)
        if response.status_code == 404:
            raise HTTPException(status_code=404, detail='Stored file is unavailable')
        response.raise_for_status()
        return response.content
    except HTTPException:
        raise
    except requests.RequestException as exc:
        logger.exception('Could not download encrypted file from Cloudinary')
        raise HTTPException(status_code=502, detail='Encrypted file could not be retrieved from Cloudinary') from exc


def delete_stored_file(storage_location: str) -> None:
    if not is_cloudinary_location(storage_location):
        Path(storage_location).unlink(missing_ok=True)
        return
    if not all((CLOUDINARY_CLOUD_NAME, CLOUDINARY_API_KEY, CLOUDINARY_API_SECRET)):
        raise HTTPException(status_code=503, detail='Cloudinary credentials are not configured on the backend')
    try:
        cloudinary.uploader.destroy(
            cloudinary_public_id(storage_location),
            resource_type='raw',
            type='authenticated',
            invalidate=True,
        )
    except Exception as exc:
        logger.exception('Could not delete encrypted file from Cloudinary')
        raise HTTPException(status_code=502, detail='Encrypted file could not be deleted from Cloudinary') from exc


def decrypt_file(data: bytes, data_key: bytes = None) -> bytes:
    if data.startswith(FILE_FORMAT_MAGIC):
        data = data[len(FILE_FORMAT_MAGIC):]
    # Files encrypted before the versioned format stored nonce + ciphertext.
    if len(data) < AES_GCM_NONCE_SIZE + AES_GCM_TAG_SIZE:
        raise HTTPException(status_code=500, detail='Stored file is damaged')
    nonce = data[:AES_GCM_NONCE_SIZE]
    ciphertext = data[AES_GCM_NONCE_SIZE:]
    try:
        return AESGCM(data_key or ENCRYPTION_KEY).decrypt(nonce, ciphertext, None)
    except Exception as exc:
        raise HTTPException(status_code=500, detail='Stored file cannot be decrypted') from exc


class ShareLinkRequest(BaseModel):
    expires_minutes: int = Field(default=60, ge=1, le=10080)


class FilePermissionRequest(BaseModel):
    user_id: int = Field(gt=0)


def file_data_key(record: Files) -> bytes:
    if record.encrypted_key:
        return unwrap_data_key(record.encrypted_key)
    return ENCRYPTION_KEY


def can_access_file(db: Session, record: Files, user) -> bool:
    if user.role == 1 or record.user_id == user.id:
        return True
    return db.query(FilePermission.id).filter(
        FilePermission.file_id == record.id,
        FilePermission.user_id == user.id,
        FilePermission.permission == 'read',
    ).first() is not None


@router.post('/add/file')
def add_file(file: UploadFile = File(...), db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    if not file.filename or len(file.filename) > 255:
        raise HTTPException(status_code=400, detail='Filename must be between 1 and 255 characters')

    contents = file.file.read(MAX_FILE_SIZE + 1)
    if len(contents) > MAX_FILE_SIZE:
        raise HTTPException(status_code=413, detail='File exceeds 20 MB limit')

    object_key = f'users/{current_user.id}/{uuid.uuid4().hex}.enc'
    storage_location = f'cloudinary://{object_key}'
    data_key = generate_data_key()
    record = Files(
        name=Path(file.filename).name,
        type=file.content_type or 'application/octet-stream',
        size=len(contents),
        storage_path=storage_location,
        encrypted_key=wrap_data_key(data_key),
        encryption_key_id=uuid.uuid4().hex,
        user_id=current_user.id,
    )
    stored = False
    try:
        store_encrypted(storage_location, encrypt_file(contents, data_key))
        stored = True
        db.add(record)
        db.add(ActivityLog(
            user_id=current_user.id,
            action='file_uploaded',
            details=f'File: {record.name} ({record.size} bytes)',
        ))
        db.commit()
        db.refresh(record)
    except Exception:
        db.rollback()
        if stored:
            delete_stored_file(storage_location)
        raise

    return {
        'id': record.id,
        'name': record.name,
        'type': record.type,
        'size': record.size,
        'user_id': record.user_id,
        'created_at': record.created_at,
    }


@router.get('/my-files')
def list_my_files(db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    records = (
        db.query(Files)
        .filter(Files.user_id == current_user.id)
        .order_by(Files.created_at.desc())
        .all()
    )
    return [
        {
            'id': record.id,
            'name': record.name,
            'type': record.type,
            'size': record.size,
            'user_id': record.user_id,
            'created_at': record.created_at,
        }
        for record in records
    ]


@router.get('/download/{file_id}')
def download_file(
    file_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    record = db.query(Files).filter(Files.id == file_id).first()
    if not record:
        raise HTTPException(status_code=404, detail='File not found')
    if not can_access_file(db, record, current_user):
        raise HTTPException(status_code=403, detail='Access denied')

    contents = decrypt_file(load_encrypted(record.storage_path), file_data_key(record))
    db.add(ActivityLog(
        user_id=current_user.id,
        action='file_downloaded',
        details=f'File: {record.name} (ID {record.id})',
    ))
    db.commit()
    return StreamingResponse(
        iter([contents]),
        media_type=record.type,
        headers={
            'Content-Disposition': f"attachment; filename*=UTF-8''{quote(record.name)}",
            'Content-Length': str(len(contents)),
        },
    )


@router.delete('/delete/file/{file_id}')
def delete_file(file_id: int, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    record = db.query(Files).filter(Files.id == file_id).first()
    if not record:
        raise HTTPException(status_code=404, detail='File not found')
    if current_user.role != 1 and record.user_id != current_user.id:
        raise HTTPException(status_code=403, detail='Access denied')
    storage_location = record.storage_path
    db.add(ActivityLog(user_id=current_user.id, action='file_deleted', details=f'File: {record.name} (ID {record.id})'))
    db.delete(record)
    db.commit()
    delete_stored_file(storage_location)
    return {'message': 'deleted the file', 'file_id': file_id}


@router.post('/create/link/{file_id}')
def create_link(
    file_id: int,
    request: ShareLinkRequest = ShareLinkRequest(),
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    record = db.query(Files).filter(Files.id == file_id).first()
    if not record:
        raise HTTPException(status_code=404, detail='File not found')
    if current_user.role != 1 and record.user_id != current_user.id:
        raise HTTPException(status_code=403, detail='Only the owner or an administrator can create a share link')

    link_id = uuid.uuid4().hex
    expires_at = datetime.now(timezone.utc) + timedelta(minutes=request.expires_minutes)
    db.add(ShareLink(id=link_id, file_id=record.id, owner_id=current_user.id, expires_at=expires_at))
    token = create_token({'sub': str(record.id), 'jti': link_id, 'owner': str(current_user.id)}, 'share', timedelta(minutes=request.expires_minutes))
    db.add(ActivityLog(user_id=current_user.id, action='file_share_link_created', details=f'File: {record.name} (ID {record.id}); expires in {request.expires_minutes} minutes'))
    db.commit()
    return {'download_url': f'/files/download-link/{token}', 'link_id': link_id, 'expires_in_minutes': request.expires_minutes, 'expires_at': expires_at.isoformat()}


@router.get('/download-link/{token}')
def download_link(token: str, db: Session = Depends(get_db)):
    payload = decode_token(token)
    if not payload or payload.get('type') != 'share':
        raise HTTPException(status_code=401, detail='Invalid or expired share link')
    try:
        file_id = int(payload['sub'])
    except (KeyError, TypeError, ValueError):
        raise HTTPException(status_code=401, detail='Invalid share link')
    record = db.query(Files).filter(Files.id == file_id).first()
    if not record:
        raise HTTPException(status_code=404, detail='File not found')

    link_id = payload.get('jti')
    share_link = db.query(ShareLink).filter(ShareLink.id == link_id, ShareLink.file_id == record.id).first()
    now = datetime.now(timezone.utc)
    expires_at = share_link.expires_at if share_link else None
    if expires_at is not None and expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if not share_link or share_link.revoked_at is not None or expires_at is None or expires_at <= now:
        raise HTTPException(status_code=410, detail='Share link has expired or been revoked')

    contents = decrypt_file(load_encrypted(record.storage_path), file_data_key(record))
    db.add(ActivityLog(
        user_id=record.user_id,
        action='file_shared_downloaded',
        details=f'File: {record.name} (ID {record.id})',
    ))
    db.commit()
    return StreamingResponse(
        iter([contents]),
        media_type=record.type,
        headers={
            'Content-Disposition': f"attachment; filename*=UTF-8''{quote(record.name)}",
            'Content-Length': str(len(contents)),
        },
    )


@router.post('/permissions/{file_id}')
def grant_permission(
    file_id: int,
    request: FilePermissionRequest,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    record = db.query(Files).filter(Files.id == file_id).first()
    if not record:
        raise HTTPException(status_code=404, detail='File not found')
    if current_user.role != 1 and record.user_id != current_user.id:
        raise HTTPException(status_code=403, detail='Only the owner or an administrator can grant access')
    target = db.query(Users).filter(Users.id == request.user_id).first()
    if not target:
        raise HTTPException(status_code=404, detail='Target user not found')
    if target.id == record.user_id:
        raise HTTPException(status_code=400, detail='The owner already has full access')

    permission = db.query(FilePermission).filter(FilePermission.file_id == file_id, FilePermission.user_id == target.id).first()
    if permission:
        permission.permission = 'read'
    else:
        permission = FilePermission(file_id=file_id, user_id=target.id, permission='read')
        db.add(permission)
    db.add(ActivityLog(user_id=current_user.id, action='file_permission_granted', details=f'File: {record.name} (ID {record.id}) granted to user {target.id}'))
    db.commit()
    db.refresh(permission)
    return {'file_id': file_id, 'user_id': target.id, 'permission': permission.permission}


@router.delete('/permissions/{file_id}/{user_id}')
def revoke_permission(file_id: int, user_id: int, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    record = db.query(Files).filter(Files.id == file_id).first()
    if not record:
        raise HTTPException(status_code=404, detail='File not found')
    if current_user.role != 1 and record.user_id != current_user.id:
        raise HTTPException(status_code=403, detail='Only the owner or an administrator can revoke access')
    permission = db.query(FilePermission).filter(FilePermission.file_id == file_id, FilePermission.user_id == user_id).first()
    if not permission:
        raise HTTPException(status_code=404, detail='Permission not found')
    db.delete(permission)
    db.add(ActivityLog(user_id=current_user.id, action='file_permission_revoked', details=f'File: {record.name} (ID {record.id}) revoked for user {user_id}'))
    db.commit()
    return {'message': 'permission revoked', 'file_id': file_id, 'user_id': user_id}


@router.get('/permissions/{file_id}')
def list_permissions(file_id: int, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    record = db.query(Files).filter(Files.id == file_id).first()
    if not record:
        raise HTTPException(status_code=404, detail='File not found')
    if current_user.role != 1 and record.user_id != current_user.id:
        raise HTTPException(status_code=403, detail='Only the owner or an administrator can view permissions')
    permissions = db.query(FilePermission, Users).join(Users, Users.id == FilePermission.user_id).filter(FilePermission.file_id == file_id).all()
    return [{'user_id': user.id, 'username': user.username, 'email': user.email, 'permission': permission.permission} for permission, user in permissions]


@router.get('/shared-with-me')
def list_shared_with_me(db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    records = db.query(Files).join(FilePermission, FilePermission.file_id == Files.id).filter(
        FilePermission.user_id == current_user.id,
        FilePermission.permission == 'read',
    ).order_by(Files.created_at.desc()).all()
    return [{'id': r.id, 'name': r.name, 'type': r.type, 'size': r.size, 'user_id': r.user_id, 'created_at': r.created_at} for r in records]


@router.delete('/links/{link_id}')
def revoke_link(link_id: str, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    link = db.query(ShareLink).filter(ShareLink.id == link_id).first()
    if not link:
        raise HTTPException(status_code=404, detail='Share link not found')
    if current_user.role != 1 and link.owner_id != current_user.id:
        raise HTTPException(status_code=403, detail='Access denied')
    link.revoked_at = datetime.now(timezone.utc)
    db.add(ActivityLog(user_id=current_user.id, action='file_share_link_revoked', details=f'Share link {link_id} revoked'))
    db.commit()
    return {'message': 'share link revoked', 'link_id': link_id}


@router.post('/rotate-key/{file_id}')
def rotate_file_key(file_id: int, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    record = db.query(Files).filter(Files.id == file_id).first()
    if not record:
        raise HTTPException(status_code=404, detail='File not found')
    if current_user.role != 1 and record.user_id != current_user.id:
        raise HTTPException(status_code=403, detail='Only the owner or an administrator can rotate encryption keys')

    old_key = file_data_key(record)
    plaintext = decrypt_file(load_encrypted(record.storage_path), old_key)
    new_key = generate_data_key()
    reencrypted = encrypt_file(plaintext, new_key)
    store_encrypted(record.storage_path, reencrypted)

    record.encrypted_key = wrap_data_key(new_key)
    record.encryption_key_id = uuid.uuid4().hex
    db.add(ActivityLog(user_id=current_user.id, action='file_encryption_key_rotated', details=f'File: {record.name} (ID {record.id}); new key ID {record.encryption_key_id}'))
    db.commit()
    db.refresh(record)
    return {'file_id': record.id, 'encryption_key_id': record.encryption_key_id, 'message': 'File encryption key rotated'}
