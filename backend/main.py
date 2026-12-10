"""TrustShare backend - Milestones 1 and 2.
Milestone 1: login, roles, validated upload, file management.
Milestone 2: AES-256 encryption, cloud storage, encrypted retrieval,
             secure share links, permissions, link expiry, key management, secure decryption.
"""
import os
import secrets
import threading
import time
import uuid
from datetime import datetime, timedelta
from urllib.parse import quote

import bcrypt
import jwt
from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from pydantic import BaseModel
from sqlalchemy import or_, text
from sqlalchemy.orm import Session

from storage import (decrypt, delete_blob, encrypt, load_blob, save_blob,
                     storage_status, unwrap_key, wrap_key)
from database import (Base, Folder, SessionLocal, Share, StoredFile, User, engine,
                      get_db, mongo_db, redis_client)

SECRET_KEY = os.getenv("SECRET_KEY", "change-this-secret")
TOKEN_HOURS = 8
MAX_SIZE = 10 * 1024 * 1024  # 10 MB
ALLOWED_TYPES = {
    "image/png", "image/jpeg", "application/pdf", "text/plain",
    "application/msword",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}
ACCESS_LEVELS = {"anyone", "logged_in", "specific_user"}
ROTATION_DAYS = int(os.getenv("KEY_ROTATION_DAYS", "30"))                  # keys older than this are rotated
ROTATION_CHECK_MINUTES = int(os.getenv("KEY_ROTATION_CHECK_MINUTES", "60"))  # how often the check runs

Base.metadata.create_all(engine)          # create tables
with engine.begin() as conn:               # add the key-date column to an older files table
    conn.execute(text("ALTER TABLE files ADD COLUMN IF NOT EXISTS key_created_at TIMESTAMP"))

app = FastAPI(title="TrustShare")
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:3000"],
                   allow_methods=["*"], allow_headers=["*"])
oauth2 = OAuth2PasswordBearer(tokenUrl="login")
oauth2_optional = OAuth2PasswordBearer(tokenUrl="login", auto_error=False)  # login not required


# ---------------- Request bodies ----------------
class RegisterIn(BaseModel):
    email: str
    password: str


class FolderIn(BaseModel):
    name: str


class ShareIn(BaseModel):
    expires_in_hours: int = 24          # temporary access
    max_downloads: int | None = None    # download restriction
    access_level: str = "anyone"        # anyone / logged_in / specific_user
    shared_with: str | None = None      # email, for specific_user


# ---------------- Activity log (MongoDB) ----------------
def log_event(kind: str, user=None, file_id=None, share_id=None, ip=None, result="ok"):
    """Saves one activity record in MongoDB. Logging must never break the real work."""
    try:
        mongo_db["activity"].insert_one({"kind": kind, "user": user, "file_id": file_id,
                                         "share_id": share_id, "ip": ip, "result": result,
                                         "time": datetime.utcnow()})
    except Exception:
        pass


# ---------------- Authentication helpers ----------------
def create_token(user: User) -> str:
    payload = {"sub": str(user.id), "jti": str(uuid.uuid4()),
               "exp": datetime.utcnow() + timedelta(hours=TOKEN_HOURS)}
    return jwt.encode(payload, SECRET_KEY, algorithm="HS256")


def user_from_token(token: str, db: Session) -> User:
    try:
        data = jwt.decode(token, SECRET_KEY, algorithms=["HS256"])
    except jwt.PyJWTError:
        raise HTTPException(401, "Invalid or expired token")
    if redis_client.exists(f"blacklist:{data['jti']}"):   # logged-out token
        raise HTTPException(401, "Session ended, please log in again")
    user = db.get(User, int(data["sub"]))
    if not user:
        raise HTTPException(401, "User not found")
    return user


def current_user(token: str = Depends(oauth2), db: Session = Depends(get_db)) -> User:
    return user_from_token(token, db)


def optional_user(token: str | None = Depends(oauth2_optional), db: Session = Depends(get_db)):
    """Used by share links: returns the logged-in user, or None if nobody is logged in."""
    if not token:
        return None
    try:
        return user_from_token(token, db)
    except HTTPException:
        return None


def admin_only(user: User = Depends(current_user)) -> User:
    if user.role != "admin":
        raise HTTPException(403, "Admins only")
    return user


# ---------------- Auth routes ----------------
@app.post("/register")
def register(body: RegisterIn, db: Session = Depends(get_db)):
    if len(body.password) < 8:
        raise HTTPException(400, "Password must be at least 8 characters")
    if db.query(User).filter_by(email=body.email).first():
        raise HTTPException(400, "Email already registered")
    hashed = bcrypt.hashpw(body.password.encode(), bcrypt.gensalt()).decode()
    role = "admin" if db.query(User).count() == 0 else "user"  # first user is admin
    user = User(email=body.email, password_hash=hashed, role=role)
    db.add(user)
    db.commit()
    return {"message": "Registered", "role": role}


@app.post("/login")
def login(form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    user = db.query(User).filter_by(email=form.username).first()
    if not user or not bcrypt.checkpw(form.password.encode(), user.password_hash.encode()):
        raise HTTPException(401, "Wrong email or password")
    return {"access_token": create_token(user), "token_type": "bearer", "role": user.role}


@app.post("/logout")
def logout(token: str = Depends(oauth2), user: User = Depends(current_user)):
    data = jwt.decode(token, SECRET_KEY, algorithms=["HS256"])
    ttl = max(int(data["exp"] - datetime.utcnow().timestamp()), 1)
    redis_client.setex(f"blacklist:{data['jti']}", ttl, "1")  # session ends in Redis
    return {"message": "Logged out"}


@app.get("/me")
def me(user: User = Depends(current_user)):
    return {"id": user.id, "email": user.email, "role": user.role}


@app.get("/admin/users")
def list_users(db: Session = Depends(get_db), admin: User = Depends(admin_only)):
    return [{"id": u.id, "email": u.email, "role": u.role} for u in db.query(User).all()]


# ---------------- Folders ----------------
@app.post("/folders")
def create_folder(body: FolderIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    folder = Folder(name=body.name, owner_id=user.id)
    db.add(folder)
    db.commit()
    return {"id": folder.id, "name": folder.name}


@app.get("/folders")
def list_folders(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return [{"id": f.id, "name": f.name} for f in db.query(Folder).filter_by(owner_id=user.id)]


# ---------------- Files ----------------
def get_category(content_type: str) -> str:
    if content_type.startswith("image/"):
        return "image"
    if content_type == "text/plain" or "pdf" in content_type or "word" in content_type:
        return "document"
    return "other"


def file_to_dict(f: StoredFile) -> dict:
    return {"id": f.id, "name": f.name, "category": f.category, "size": f.size,
            "version": f.version, "folder_id": f.folder_id,
            "encrypted": f.file_key is not None,    # the key itself is never sent to anyone
            "key_created_at": (f.key_created_at or f.created_at).isoformat(),
            "created_at": f.created_at.isoformat()}


def get_allowed_file(file_id: int, user: User, db: Session) -> StoredFile:
    """Permission check: owner or admin only (role-based access control)."""
    f = db.get(StoredFile, file_id)
    if not f:
        raise HTTPException(404, "File not found")
    if f.owner_id != user.id and user.role != "admin":
        raise HTTPException(403, "You do not have access to this file")
    return f


@app.post("/files")
def upload_file(file: UploadFile = File(...), folder_id: int | None = Form(None),
                user: User = Depends(current_user), db: Session = Depends(get_db)):
    # 1. validate type, size and permissions
    if file.content_type not in ALLOWED_TYPES:
        raise HTTPException(400, "File type not allowed")
    content = file.file.read(MAX_SIZE + 1)
    if len(content) > MAX_SIZE:
        raise HTTPException(400, "File is larger than 10 MB")
    if folder_id and not db.query(Folder).filter_by(id=folder_id, owner_id=user.id).first():
        raise HTTPException(403, "Folder not found or not yours")

    # 2. same name in the same folder = new version
    last = (db.query(StoredFile)
            .filter_by(name=file.filename, folder_id=folder_id, owner_id=user.id)
            .order_by(StoredFile.version.desc()).first())
    version = last.version + 1 if last else 1

    # 3. encrypt with a new AES-256 key, then store ONLY the encrypted bytes
    key, encrypted = encrypt(content)
    stored_name = uuid.uuid4().hex          # random name, never the user's file name
    save_blob(stored_name, encrypted)       # AWS S3 (or local folder if S3 is not set)

    # 4. save metadata; the file key is locked with the master key first
    record = StoredFile(name=file.filename, stored_name=stored_name,
                        content_type=file.content_type,
                        category=get_category(file.content_type), size=len(content),
                        version=version, folder_id=folder_id, owner_id=user.id,
                        file_key=wrap_key(key), key_created_at=datetime.utcnow())
    db.add(record)
    db.commit()
    log_event("file_uploaded", user.email, record.id)
    return file_to_dict(record)


@app.get("/files")
def list_files(q: str = "", category: str = "", folder_id: int | None = None,
               user: User = Depends(current_user), db: Session = Depends(get_db)):
    query = db.query(StoredFile)
    if user.role != "admin":                       # normal users see only their files
        query = query.filter_by(owner_id=user.id)
    if q:
        query = query.filter(StoredFile.name.ilike(f"%{q}%"))   # search
    if category:
        query = query.filter_by(category=category)              # filter
    if folder_id:
        query = query.filter_by(folder_id=folder_id)
    return [file_to_dict(f) for f in query.order_by(StoredFile.created_at.desc())]


# ---------------- Secure decryption workflow (used by every download) ----------------
def read_decrypted(f: StoredFile) -> bytes:
    """1. fetch the encrypted file  2. unlock its key with the master key
    3. decrypt in memory only. Fails if the key is wrong or the stored file was changed."""
    try:
        stored = load_blob(f.stored_name)
        if not f.file_key:               # saved before encryption existed: not encrypted yet
            return stored
        return decrypt(unwrap_key(f.file_key), stored)
    except Exception:
        raise HTTPException(500, "File could not be decrypted (wrong key or the file was changed)")


def file_response(f: StoredFile, data: bytes) -> Response:
    """Send the decrypted file safely: forced download, nothing cached by the browser."""
    return Response(content=data, media_type=f.content_type, headers={
        "Content-Disposition": f"attachment; filename*=UTF-8''{quote(f.name)}",
        "Cache-Control": "no-store",
        "X-Content-Type-Options": "nosniff"})


@app.get("/files/{file_id}/download")
def download_file(file_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    f = get_allowed_file(file_id, user, db)          # permission check first
    data = read_decrypted(f)
    log_event("file_downloaded", user.email, f.id)
    return file_response(f, data)


@app.delete("/files/{file_id}")
def delete_file(file_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    f = get_allowed_file(file_id, user, db)
    db.query(Share).filter_by(file_id=f.id).delete()    # its share links go too
    delete_blob(f.stored_name)
    db.delete(f)
    db.commit()
    return {"message": "Deleted"}


# ---------------- Secure sharing: links, permissions, expiry ----------------
def share_status(s: Share) -> str:
    if s.revoked:
        return "revoked"
    if datetime.utcnow() > s.expires_at:
        return "expired"
    if s.max_downloads is not None and s.download_count >= s.max_downloads:
        return "limit reached"
    return "active"


def share_to_dict(s: Share) -> dict:
    return {"id": s.id, "token": s.token, "access_level": s.access_level,
            "shared_with": s.shared_with, "expires_at": s.expires_at.isoformat(),
            "max_downloads": s.max_downloads, "download_count": s.download_count,
            "status": share_status(s)}


def check_share_access(s: Share, user: User | None):
    """Permission rules of a share link."""
    status = share_status(s)
    if status != "active":
        raise HTTPException(410, f"This link is {status}")
    if s.access_level in ("logged_in", "specific_user") and user is None:
        raise HTTPException(401, "Please log in to open this link")
    if s.access_level == "specific_user" and user.email != s.shared_with:
        raise HTTPException(403, "This link was shared with a different user")


@app.post("/files/{file_id}/share")
def create_share(file_id: int, body: ShareIn, user: User = Depends(current_user),
                 db: Session = Depends(get_db)):
    f = get_allowed_file(file_id, user, db)              # only the owner or an admin can share
    if body.access_level not in ACCESS_LEVELS:
        raise HTTPException(400, "Access level must be anyone, logged_in or specific_user")
    if not 1 <= body.expires_in_hours <= 720:
        raise HTTPException(400, "Expiry must be between 1 hour and 30 days")
    if body.max_downloads is not None and body.max_downloads < 1:
        raise HTTPException(400, "Download limit must be at least 1")
    if body.access_level == "specific_user":
        if not body.shared_with or not db.query(User).filter_by(email=body.shared_with).first():
            raise HTTPException(400, "Enter the email of a registered user")
    share = Share(token=secrets.token_urlsafe(32), file_id=f.id, created_by=user.id,
                  access_level=body.access_level,
                  shared_with=body.shared_with if body.access_level == "specific_user" else None,
                  expires_at=datetime.utcnow() + timedelta(hours=body.expires_in_hours),
                  max_downloads=body.max_downloads)
    db.add(share)
    db.commit()
    log_event("share_created", user.email, f.id, share.id)
    return share_to_dict(share)


@app.get("/files/{file_id}/shares")
def list_shares(file_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    f = get_allowed_file(file_id, user, db)
    shares = db.query(Share).filter_by(file_id=f.id).order_by(Share.created_at.desc())
    return [share_to_dict(s) for s in shares]


@app.delete("/shares/{share_id}")
def revoke_share(share_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    s = db.get(Share, share_id)
    if not s:
        raise HTTPException(404, "Share not found")
    get_allowed_file(s.file_id, user, db)                # same owner/admin rule
    s.revoked = True
    db.commit()
    log_event("share_revoked", user.email, s.file_id, s.id)
    return {"message": "Link revoked"}


@app.get("/s/{token}/info")
def share_info(token: str, db: Session = Depends(get_db)):
    """Public details shown on the share page (no file data)."""
    s = db.query(Share).filter_by(token=token).first()
    if not s:
        raise HTTPException(404, "Link not found")
    f = db.get(StoredFile, s.file_id)
    left = None if s.max_downloads is None else max(s.max_downloads - s.download_count, 0)
    return {"file_name": f.name, "size": f.size, "status": share_status(s),
            "expires_at": s.expires_at.isoformat(), "access_level": s.access_level,
            "login_required": s.access_level != "anyone", "downloads_left": left}


@app.get("/s/{token}")
def open_share(token: str, request: Request, user: User | None = Depends(optional_user),
               db: Session = Depends(get_db)):
    s = db.query(Share).filter_by(token=token).first()
    if not s:
        raise HTTPException(404, "Link not found")
    who = user.email if user else "not logged in"
    ip = request.client.host if request.client else None
    try:
        check_share_access(s, user)                      # expiry, limit, who may open it
    except HTTPException as e:
        log_event("share_denied", who, s.file_id, s.id, ip, e.detail)
        raise
    f = db.get(StoredFile, s.file_id)
    if not f:
        raise HTTPException(404, "File no longer exists")
    data = read_decrypted(f)                             # decrypt only after every check passed
    claimed = (db.query(Share)                           # count this download in ONE step
               .filter(Share.id == s.id,
                       or_(Share.max_downloads.is_(None), Share.download_count < Share.max_downloads))
               .update({Share.download_count: Share.download_count + 1}, synchronize_session=False))
    db.commit()
    if not claimed:
        log_event("share_denied", who, f.id, s.id, ip, "limit reached")
        raise HTTPException(410, "This link has reached its download limit")
    log_event("share_opened", who, f.id, s.id, ip)
    return file_response(f, data)


@app.get("/shares/{share_id}/activity")
def share_activity(share_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Share activity monitoring: who opened or tried to open this link, and when."""
    s = db.get(Share, share_id)
    if not s:
        raise HTTPException(404, "Share not found")
    get_allowed_file(s.file_id, user, db)                # owner or admin only
    try:
        events = mongo_db["activity"].find({"share_id": share_id}).sort("time", -1).limit(20)
        return [{"kind": e["kind"], "user": e.get("user"), "ip": e.get("ip"),
                 "result": e.get("result"), "time": e["time"].isoformat()} for e in events]
    except Exception:
        return []


# ---------------- Key management: rotation ----------------
def rotate_file_key(f: StoredFile, db: Session, who: str):
    """Re-encrypt a file with a brand-new key. The new copy is saved first, so nothing is lost."""
    data = read_decrypted(f)
    new_key, encrypted = encrypt(data)
    new_name, old_name = uuid.uuid4().hex, f.stored_name
    save_blob(new_name, encrypted)
    f.stored_name, f.file_key = new_name, wrap_key(new_key)
    f.key_created_at = datetime.utcnow()
    db.commit()
    delete_blob(old_name)
    log_event("key_rotated", who, f.id)


def needs_rotation(f: StoredFile, limit: datetime) -> bool:
    """True if the file has no key yet, has an older unlocked key (64 characters),
    or its key is older than the limit."""
    if not f.file_key or len(f.file_key) == 64:
        return True
    return (f.key_created_at or f.created_at) <= limit


def rotate_old_keys(older_than_days: int, who: str) -> dict:
    """Periodic key rotation: rotate every file whose key is older than the given days."""
    db = SessionLocal()
    done, failed = 0, 0
    try:
        limit = datetime.utcnow() - timedelta(days=older_than_days)
        for f in db.query(StoredFile).all():
            if needs_rotation(f, limit):
                try:
                    rotate_file_key(f, db, who)
                    done += 1
                except Exception:
                    db.rollback()
                    failed += 1
    finally:
        db.close()
    return {"rotated": done, "failed": failed}


def rotation_loop():
    """Runs in the background: every few minutes, rotate keys that are too old."""
    time.sleep(10)
    while True:
        try:
            rotate_old_keys(ROTATION_DAYS, "system (automatic)")
        except Exception:
            pass
        time.sleep(ROTATION_CHECK_MINUTES * 60)


@app.on_event("startup")
def start_automatic_rotation():
    threading.Thread(target=rotation_loop, daemon=True).start()


@app.post("/files/{file_id}/rotate-key")
def rotate_one(file_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    f = get_allowed_file(file_id, user, db)
    rotate_file_key(f, db, user.email)
    return {"message": "Key rotated"}


@app.post("/admin/rotate-keys")
def rotate_all(admin: User = Depends(admin_only)):
    return rotate_old_keys(0, admin.email)               # 0 days = every file now


@app.get("/admin/key-events")
def key_events(admin: User = Depends(admin_only)):
    events = mongo_db["activity"].find({"kind": "key_rotated"}).sort("time", -1).limit(20)
    return [{"file_id": e["file_id"], "by": e.get("user"), "time": e["time"].isoformat()}
            for e in events]


@app.get("/admin/storage-status")
def get_storage_status(admin: User = Depends(admin_only)):
    return {**storage_status(), "key_rotation_days": ROTATION_DAYS}


# ---------------- Health check (confirms all 3 databases are connected) ----------------
@app.get("/health")
def health(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    mongo_db.command("ping")
    redis_client.ping()
    return {"postgres": "ok", "mongodb": "ok", "redis": "ok"}
