import os
import shutil
import uuid
import mimetypes
from datetime import datetime, timezone, timedelta

from fastapi import (
    FastAPI,
    Depends,
    HTTPException,
    UploadFile,
    File
)
from fastapi.responses import FileResponse, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import (
    HTTPBearer,
    HTTPAuthorizationCredentials
)
from sqlalchemy.orm import Session
from cryptography.exceptions import InvalidTag

from database import engine, Base, get_db, SessionLocal
import models
from schemas import (
    UserRegister,
    UserLogin,
    FileShareCreate,
    UserRoleUpdate,
    TeamCreate,
    TeamMemberAdd,
    TeamGroupCreate,
    TeamGroupMemberAdd,
    TeamShareCreate
)
from auth import (
    hash_password,
    verify_password,
    create_access_token,
    verify_token
)
from mongodb import check_mongodb_connection, activity_logs_collection
from redis_config import check_redis_connection
from encryption import encrypt_file, load_key, decrypt_file, MARKER
from filebase_client import s3_client, FILEBASE_BUCKET

Base.metadata.create_all(bind=engine)
try:
    _db = SessionLocal()
    if not _db.query(models.User).filter(models.User.role == "admin").first():
        _db.add(models.User(
            username="Admin",
            email="admin@gmail.com",
            hashed_password=hash_password("admin123"),
            role="admin"
        ))
        _db.commit()
    _db.close()
except Exception as _e:
    print("Admin seed check:", _e)

encryption_key = load_key()
print("ENCRYPTION KEY LENGTH:", len(encryption_key))
print("ENCRYPTION KEY LOADED SUCCESSFULLY")

app = FastAPI(
    title="TrustShare API",
    description="Intelligent Encrypted File Sharing Platform",
    version="1.0.0"
)



@app.on_event("startup")
def startup_mongodb():
    check_mongodb_connection()


@app.on_event("startup")
def startup_redis():
    check_redis_connection()


@app.on_event("startup")
def migrate_legacy_roles():
    db = SessionLocal()
    try:
        role_mapping = {
            "owner": "individual",
            "collaborator": "team",
            "viewer": "guest"
        }
        updated = False
        for old_role, new_role in role_mapping.items():
            users_to_update = db.query(models.User).filter(
                models.User.role == old_role
            ).all()
            for u in users_to_update:
                u.role = new_role
                updated = True
        if updated:
            db.commit()
            print("LEGACY ROLES MIGRATED SUCCESSFULLY")
    except Exception as e:
        db.rollback()
        print("ROLE MIGRATION ERROR:", repr(e))
    finally:
        db.close()


import base64
from sqlalchemy import text

@app.on_event("startup")
def ensure_batch1_columns():
    db = SessionLocal()
    try:
        db.execute(text("ALTER TABLE files ADD COLUMN IF NOT EXISTS encrypted_key VARCHAR(500);"))
        db.commit()
    except Exception as e:
        db.rollback()
        print("COLUMN MIGRATION INFO:", repr(e))
    finally:
        db.close()

from fastapi import Form

@app.on_event("startup")
def ensure_batch2_columns():
    db = SessionLocal()
    try:
        db.execute(text("ALTER TABLE files ADD COLUMN IF NOT EXISTS folder_name VARCHAR(100) DEFAULT 'General';"))
        db.execute(text("ALTER TABLE files ADD COLUMN IF NOT EXISTS category VARCHAR(50) DEFAULT 'Others';"))
        db.execute(text("ALTER TABLE files ADD COLUMN IF NOT EXISTS version INTEGER DEFAULT 1;"))
        db.commit()
    except Exception as e:
        db.rollback()
        print("BATCH 2 COLUMN INFO:", repr(e))
    finally:
        db.close()

import random
import smtplib
from email.mime.text import MIMEText
from pydantic import BaseModel

otp_store = {}  # {email: {"otp": "123456", "expires": datetime}}

def send_email_notification(to_email: str, subject: str, body: str):
    smtp_user = os.getenv("SMTP_EMAIL", "")
    smtp_pass = os.getenv("SMTP_PASSWORD", "")
    print(f"EMAIL LOG -> To: {to_email} | Subject: {subject} | Body: {body}")

    if not smtp_user or not smtp_pass:
        return False

    try:
        msg = MIMEText(body)
        msg["Subject"] = subject
        msg["From"] = smtp_user
        msg["To"] = to_email

        with smtplib.SMTP_SSL("https://gmail.com", 465) as server:
            server.login(smtp_user, smtp_pass)
            server.send_message(msg)
        return True
    except Exception as e:
        print("SMTP SEND ERROR:", repr(e))
        return False

class OTPVerifyRequest(BaseModel):
    email: str
    otp: str

class PasswordResetRequest(BaseModel):
    email: str
    otp: str
    new_password: str

class GoogleOAuthRequest(BaseModel):
    email: str
    username: str
    role: str = "individual"

def detect_file_category(filename: str) -> str:
    ext = os.path.splitext(filename)[1].lower()
    if ext in [".pdf", ".doc", ".docx", ".txt", ".xlsx", ".xls", ".ppt", ".pptx", ".csv"]:
        return "Documents"
    elif ext in [".jpg", ".jpeg", ".png", ".gif", ".webp", ".svg"]:
        return "Images"
    elif ext in [".mp4", ".mkv", ".avi", ".mov", ".webm"]:
        return "Videos"
    elif ext in [".mp3", ".wav", ".aac", ".ogg"]:
        return "Audio"
    return "Others"

def generate_unique_file_key() -> bytes:
    return os.urandom(32)

def wrap_file_key(raw_file_key: bytes, master_key: bytes) -> str:
    wrapped = encrypt_file(raw_file_key, master_key)
    return base64.b64encode(wrapped).decode("utf-8")

def unwrap_file_key(wrapped_key_b64: str, master_key: bytes) -> bytes:
    wrapped = base64.b64decode(wrapped_key_b64.encode("utf-8"))
    return decrypt_file(wrapped, master_key)


app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Content-Disposition"]
)

security = HTTPBearer()

UPLOAD_FOLDER = "uploads"
os.makedirs(UPLOAD_FOLDER, exist_ok=True)


@app.get("/")
def home():
    return {
        "message": "Welcome to TrustShare!",
        "status": "Backend is running successfully"
    }


@app.get("/health")
def health():
    return {"status": "healthy"}


@app.post("/register")
def register(
    user: UserRegister,
    db: Session = Depends(get_db)
):
    existing_user = db.query(models.User).filter(
        models.User.email == user.email
    ).first()

    if existing_user:
        raise HTTPException(
            status_code=400,
            detail="Email already registered"
        )

    allowed_roles = ["individual", "team", "guest"]
    selected_role = user.role.lower().strip()

    if selected_role == "teams":
        selected_role = "team"

    if selected_role not in allowed_roles:
        raise HTTPException(
            status_code=400,
            detail="Invalid user role. Choose individual, team, or guest."
        )

    new_user = models.User(
        username=user.username,
        email=user.email,
        hashed_password=hash_password(user.password),
        role=selected_role
    )

    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    return {
        "message": "Registration successful",
        "user_id": new_user.id,
        "username": new_user.username,
        "email": new_user.email,
        "role": new_user.role
    }


@app.post("/login")
def login(
    user: UserLogin,
    db: Session = Depends(get_db)
):
    existing_user = db.query(models.User).filter(
        models.User.email == user.email
    ).first()

    if not existing_user:
        raise HTTPException(
            status_code=401,
            detail="Invalid email or password"
        )

    if not verify_password(
        user.password,
        existing_user.hashed_password
    ):
        existing_user.failed_login_attempts += 1

        if existing_user.failed_login_attempts == 3:
            notification = models.Notification(
                user_id=existing_user.id,
                title="Security Alert",
                message="Three failed login attempts detected on your account.",
                notification_type="security"
            )
            db.add(notification)

        db.commit()

        try:
            activity_logs_collection.insert_one({
                "user_id": existing_user.id,
                "action": "FAILED_LOGIN",
                "email": existing_user.email,
                "timestamp": datetime.now(timezone.utc),
                "details": "Invalid password login attempt"
            })
        except Exception as mongo_err:
            print("MongoDB failed login log error:", mongo_err)

        raise HTTPException(
            status_code=401,
            detail="Invalid email or password"
        )

    existing_user.failed_login_attempts = 0
    login_log = models.ActivityLog(
        user_id=existing_user.id,
        action="LOGIN_SUCCESS",
        filename=f"IP/Session ({existing_user.role})",
        timestamp=datetime.now(timezone.utc)
    )
    db.add(login_log)
    db.commit()

    access_token = create_access_token({
        "sub": str(existing_user.id)
    })

    return {
        "message": "Login successful",
        "access_token": access_token,
        "token_type": "bearer",
        "user": {
            "id": existing_user.id,
            "username": existing_user.username,
            "email": existing_user.email,
            "role": existing_user.role
        }
    }


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db)
):
    token = credentials.credentials
    payload = verify_token(token)

    if not payload:
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired token"
        )

    user_id = payload.get("sub")
    if not user_id:
        raise HTTPException(
            status_code=401,
            detail="Invalid token data"
        )

    try:
        user_id = int(user_id)
    except (ValueError, TypeError):
        raise HTTPException(
            status_code=401,
            detail="Invalid user ID in token"
        )

    current_user = db.query(models.User).filter(
        models.User.id == user_id
    ).first()

    if not current_user:
        raise HTTPException(
            status_code=401,
            detail="User not found"
        )

    return current_user


def require_roles(*allowed_roles):
    def role_checker(
        current_user: models.User = Depends(get_current_user)
    ):
        if current_user.role not in allowed_roles:
            raise HTTPException(
                status_code=403,
                detail="You do not have permission to access this resource"
            )
        return current_user

    return role_checker


@app.get("/profile")
def get_profile(
    current_user: models.User = Depends(get_current_user)
):
    return {
        "message": "Access granted",
        "user_id": current_user.id,
        "username": current_user.username,
        "email": current_user.email,
        "role": current_user.role
    }


@app.get("/workspace/read")
def read_workspace(
    current_user: models.User = Depends(
        require_roles("admin", "individual", "team", "guest")
    )
):
    return {
        "message": "Read access granted",
        "username": current_user.username,
        "role": current_user.role
    }


@app.get("/users/lookup")
def lookup_user(
    email: str,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user)
):
    user = db.query(models.User).filter(
        models.User.email == email
    ).first()

    if not user:
        raise HTTPException(
            status_code=404,
            detail="User not found"
        )

    return {
        "id": user.id,
        "username": user.username,
        "email": user.email,
        "role": user.role
    }


@app.get("/admin/users")
def get_all_users(
    current_user: models.User = Depends(
        require_roles("admin")
    ),
    db: Session = Depends(get_db)
):
    users = db.query(models.User).all()

    return {
        "message": "Admin access granted",
        "users": [
            {
                "id": user.id,
                "username": user.username,
                "email": user.email,
                "role": user.role
            }
            for user in users
        ]
    }


@app.put("/admin/users/{user_id}/role")
def update_user_role(
    user_id: int,
    role_data: UserRoleUpdate,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(
        require_roles("admin")
    )
):
    user = db.query(models.User).filter(
        models.User.id == user_id
    ).first()

    if not user:
        raise HTTPException(
            status_code=404,
            detail="User not found"
        )

    if user.role == "admin":
        raise HTTPException(
            status_code=400,
            detail="Admin role cannot be changed"
        )

    allowed_roles = ["individual", "team", "guest"]
    selected_role = role_data.role.lower().strip()

    if selected_role == "teams":
        selected_role = "team"

    if selected_role not in allowed_roles:
        raise HTTPException(
            status_code=400,
            detail="Invalid role. Allowed roles: individual, team, guest"
        )

    user.role = selected_role
    db.commit()
    db.refresh(user)

    return {
        "message": "User role updated successfully",
        "user_id": user.id,
        "username": user.username,
        "role": user.role
    }

@app.delete("/admin/users/{user_id}")
def delete_user_by_admin(
    user_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    if current_user.role.lower() != "admin":
        raise HTTPException(status_code=403, detail="Admin access required")

    if current_user.id == user_id:
        raise HTTPException(status_code=400, detail="Admin cannot delete their own account")

    user_to_delete = db.query(models.User).filter(models.User.id == user_id).first()
    if not user_to_delete:
        raise HTTPException(status_code=404, detail="User not found")

    db.delete(user_to_delete)
    db.commit()
    return {"message": f"User {user_id} deleted successfully"}

@app.post("/teams/create")
def create_team(
    team: TeamCreate,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(
        require_roles("team")
    )
):
    team_name = team.name.strip()

    if not team_name:
        raise HTTPException(
            status_code=400,
            detail="Team name cannot be empty"
        )

    try:
        new_team = models.Team(
            name=team_name,
            created_by=current_user.id
        )

        db.add(new_team)
        db.flush()

        team_leader = models.TeamMember(
            team_id=new_team.id,
            user_id=current_user.id,
            member_role="lead"
        )

        db.add(team_leader)
        db.commit()
        db.refresh(new_team)

        return {
            "message": "Team created successfully",
            "team_id": new_team.id,
            "team_name": new_team.name,
            "created_by": current_user.id,
            "role": "lead"
        }

    except Exception as e:
        db.rollback()
        print("TEAM CREATION ERROR:", repr(e))
        raise HTTPException(
            status_code=500,
            detail="Team creation failed"
        )


@app.post("/teams/{team_id}/members")
def add_team_member(
    team_id: int,
    member: TeamMemberAdd,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(
        require_roles("team")
    )
):
    team = db.query(models.Team).filter(
        models.Team.id == team_id,
        models.Team.created_by == current_user.id
    ).first()

    if not team:
        raise HTTPException(
            status_code=403,
            detail="Only the Team Lead can add members"
        )

    recipient = db.query(models.User).filter(
        models.User.email == member.email
    ).first()

    if not recipient:
        raise HTTPException(
            status_code=404,
            detail="User not found"
        )

    if recipient.role != "team":
        raise HTTPException(
            status_code=400,
            detail="Only Team users can join a team"
        )

    existing_member = db.query(models.TeamMember).filter(
        models.TeamMember.team_id == team_id,
        models.TeamMember.user_id == recipient.id
    ).first()

    if existing_member:
        raise HTTPException(
            status_code=409,
            detail="User is already a team member"
        )

    try:
        new_member = models.TeamMember(
            team_id=team_id,
            user_id=recipient.id,
            member_role="member"
        )

        db.add(new_member)
        db.commit()

        return {
            "message": "Team member added successfully",
            "team_id": team_id,
            "member_email": recipient.email
        }

    except Exception as e:
        db.rollback()
        print("ADD TEAM MEMBER ERROR:", repr(e))
        raise HTTPException(
            status_code=500,
            detail="Unable to add team member"
        )


@app.post("/teams/groups/create")
def create_team_group(
    group: TeamGroupCreate,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(
        require_roles("team")
    )
):
    team = db.query(models.Team).filter(
        models.Team.id == group.team_id,
        models.Team.created_by == current_user.id
    ).first()

    if not team:
        raise HTTPException(
            status_code=403,
            detail="Only the Team Lead can create groups"
        )

    group_name = group.name.strip()

    if not group_name:
        raise HTTPException(
            status_code=400,
            detail="Group name cannot be empty"
        )

    try:
        new_group = models.TeamGroup(
            team_id=group.team_id,
            name=group_name,
            created_by=current_user.id
        )

        db.add(new_group)
        db.commit()
        db.refresh(new_group)

        return {
            "message": "Group created successfully",
            "group_id": new_group.id,
            "group_name": new_group.name,
            "team_id": new_group.team_id
        }

    except Exception as e:
        db.rollback()
        print("GROUP CREATION ERROR:", repr(e))
        raise HTTPException(
            status_code=500,
            detail="Group creation failed"
        )


@app.post("/teams/groups/members/add")
def add_group_member(
    member: TeamGroupMemberAdd,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(
        require_roles("team")
    )
):
    group = db.query(models.TeamGroup).filter(
        models.TeamGroup.id == member.group_id
    ).first()

    if not group:
        raise HTTPException(
            status_code=404,
            detail="Group not found"
        )

    team = db.query(models.Team).filter(
        models.Team.id == group.team_id,
        models.Team.created_by == current_user.id
    ).first()

    if not team:
        raise HTTPException(
            status_code=403,
            detail="Only the Team Lead can add group members"
        )

    recipient = db.query(models.User).filter(
        models.User.email == member.email,
        models.User.role == "team"
    ).first()

    if not recipient:
        raise HTTPException(
            status_code=404,
            detail="Team user not found"
        )

    team_member = db.query(models.TeamMember).filter(
        models.TeamMember.team_id == group.team_id,
        models.TeamMember.user_id == recipient.id
    ).first()

    if not team_member:
        raise HTTPException(
            status_code=403,
            detail="User is not a member of this team"
        )

    existing_member = db.query(models.TeamGroupMember).filter(
        models.TeamGroupMember.group_id == member.group_id,
        models.TeamGroupMember.user_id == recipient.id
    ).first()

    if existing_member:
        raise HTTPException(
            status_code=409,
            detail="User is already in this group"
        )

    try:
        new_member = models.TeamGroupMember(
            group_id=member.group_id,
            user_id=recipient.id
        )

        db.add(new_member)
        db.commit()

        return {
            "message": "Group member added successfully",
            "group_id": member.group_id,
            "member_email": recipient.email
        }

    except Exception as e:
        db.rollback()
        print("GROUP MEMBER ERROR:", repr(e))
        raise HTTPException(
            status_code=500,
            detail="Unable to add group member"
        )


@app.post("/files/upload")
async def upload_file(
    file: UploadFile = File(...),
    folder_name: str = Form("General"),
    db: Session = Depends(get_db),
    current_user: models.User = Depends(
        require_roles("individual", "team")
    )
):
    filename = os.path.basename(file.filename or "")

    if not filename:
        raise HTTPException(status_code=400, detail="Invalid filename")

    clean_folder = (folder_name or "General").strip() or "General"
    file_category = detect_file_category(filename)

    # Check existing versions of the same file in the same folder
    latest_file = db.query(models.File).filter(
        models.File.uploaded_by == current_user.id,
        models.File.filename == filename,
        models.File.folder_name == clean_folder
    ).order_by(models.File.version.desc()).first()

    next_version = (latest_file.version + 1) if latest_file and latest_file.version else 1

    cloud_key = f"trustshare/{uuid.uuid4().hex}_v{next_version}_{filename}"

    try:
        file_data = await file.read()
        unique_file_key = generate_unique_file_key()
        encrypted_data = encrypt_file(file_data, unique_file_key)
        wrapped_key = wrap_file_key(unique_file_key, encryption_key)

        s3_client.put_object(
            Bucket=FILEBASE_BUCKET,
            Key=cloud_key,
            Body=encrypted_data
        )

        new_file = models.File(
            filename=filename,
            file_size=len(file_data),
            file_path=None,
            cloud_key=cloud_key,
            encrypted_key=wrapped_key,
            folder_name=clean_folder,
            category=file_category,
            version=next_version,
            uploaded_by=current_user.id
        )

        db.add(new_file)
        db.commit()
        db.refresh(new_file)

        activity = models.ActivityLog(
            user_id=current_user.id,
            action=f"UPLOAD (v{next_version})",
            filename=f"{clean_folder}/{filename}",
            timestamp=datetime.now(timezone.utc)
        )
        db.add(activity)
        db.commit()

        try:
            activity_logs_collection.insert_one({
                "user_id": current_user.id,
                "action": "UPLOAD",
                "filename": filename,
                "folder": clean_folder,
                "category": file_category,
                "version": next_version,
                "timestamp": datetime.now(timezone.utc)
            })
        except Exception as mongo_err:
            print("MongoDB log error:", mongo_err)

        return {
            "message": f"File uploaded successfully (Version {next_version})",
            "file_id": new_file.id,
            "filename": filename,
            "folder_name": clean_folder,
            "category": file_category,
            "version": next_version,
            "uploaded_by": current_user.username
        }

    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail=f"File upload failed: {str(e)}"
        )


@app.get("/files")
def get_files(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user)
):
    files = db.query(models.File).all()
    result = []
    total_storage_used = 0
    local_file_count = 0
    local_storage_used = 0

    cloud_file_count = 0
    cloud_storage_used = 0

    local_storage_percentage = 0
    cloud_storage_percentage = 0

    for file in files:
        if (
            current_user.role != "admin"
            and file.uploaded_by != current_user.id
        ):
            share = db.query(models.FileShare).filter(
                models.FileShare.file_id == file.id,
                models.FileShare.shared_with_user_id == current_user.id
            ).first()

            if not share:
                continue

        file_size = file.file_size or 0

        if file.file_path:
            absolute_path = os.path.join(
                os.path.dirname(os.path.abspath(__file__)),
                file.file_path
            )

            if os.path.isfile(absolute_path):
                file_size = os.path.getsize(absolute_path)
                file.file_size = file_size

        total_storage_used += file_size
        if file.cloud_key:
            cloud_file_count += 1
            cloud_storage_used += file_size

        elif file.file_path:
            local_file_count += 1
            local_storage_used += file_size

        result.append({
            "id": file.id,
            "filename": file.filename,
            "file_size": file_size,
            "file_path": file.file_path,
            "cloud_key": file.cloud_key,
            "folder_name": file.folder_name or "General",
            "category": file.category or "Others",
            "version": file.version or 1,
            "uploaded_by": file.uploaded_by
        })

    db.commit()

    if total_storage_used > 0:
        local_storage_percentage = round(
            (local_storage_used / total_storage_used) * 100, 2
        )
        cloud_storage_percentage = round(
            (cloud_storage_used / total_storage_used) * 100, 2
        )

    return {
        "total_files": len(result),
        "total_storage_used": total_storage_used,
        "total_storage_used_kb": round(total_storage_used / 1024, 2),
        "total_storage_used_mb": round(total_storage_used / (1024 * 1024), 2),
        "local_storage": {
            "total_files": local_file_count,
            "total_storage_used": local_storage_used,
            "total_storage_used_kb": round(local_storage_used / 1024, 2),
            "total_storage_used_mb": round(local_storage_used / (1024 * 1024), 2)
        },
        "cloud_storage": {
            "total_files": cloud_file_count,
            "total_storage_used": cloud_storage_used,
            "total_storage_used_kb": round(cloud_storage_used / 1024, 2),
            "total_storage_used_mb": round(cloud_storage_used / (1024 * 1024), 2)
        },
        "storage_distribution": {
            "local_storage_percentage": local_storage_percentage,
            "cloud_storage_percentage": cloud_storage_percentage
        },
        "files": result
    }

@app.post("/files/upload")
async def upload_file(
    file: UploadFile = File(...),
    folder_name: str = Form("General"),
    db: Session = Depends(get_db),
    current_user: models.User = Depends(
        require_roles("individual", "team")
    )
):
    filename = os.path.basename(file.filename or "")

    if not filename:
        raise HTTPException(status_code=400, detail="Invalid filename")

    clean_folder = (folder_name or "General").strip() or "General"
    file_category = detect_file_category(filename)

    # Check existing versions of the same file in the same folder
    latest_file = db.query(models.File).filter(
        models.File.uploaded_by == current_user.id,
        models.File.filename == filename,
        models.File.folder_name == clean_folder
    ).order_by(models.File.version.desc()).first()

    next_version = (latest_file.version + 1) if latest_file and latest_file.version else 1

    cloud_key = f"trustshare/{uuid.uuid4().hex}_v{next_version}_{filename}"

    try:
        file_data = await file.read()
        unique_file_key = generate_unique_file_key()
        encrypted_data = encrypt_file(file_data, unique_file_key)
        wrapped_key = wrap_file_key(unique_file_key, encryption_key)

        s3_client.put_object(
            Bucket=FILEBASE_BUCKET,
            Key=cloud_key,
            Body=encrypted_data
        )

        new_file = models.File(
            filename=filename,
            file_size=len(file_data),
            file_path=None,
            cloud_key=cloud_key,
            encrypted_key=wrapped_key,
            folder_name=clean_folder,
            category=file_category,
            version=next_version,
            uploaded_by=current_user.id
        )

        db.add(new_file)
        db.commit()
        db.refresh(new_file)

        activity = models.ActivityLog(
            user_id=current_user.id,
            action=f"UPLOAD (v{next_version})",
            filename=f"{clean_folder}/{filename}",
            timestamp=datetime.now(timezone.utc)
        )
        db.add(activity)
        db.commit()

        try:
            activity_logs_collection.insert_one({
                "user_id": current_user.id,
                "action": "UPLOAD",
                "filename": filename,
                "folder": clean_folder,
                "category": file_category,
                "version": next_version,
                "timestamp": datetime.now(timezone.utc)
            })
        except Exception as mongo_err:
            print("MongoDB log error:", mongo_err)

        return {
            "message": f"File uploaded successfully (Version {next_version})",
            "file_id": new_file.id,
            "filename": filename,
            "folder_name": clean_folder,
            "category": file_category,
            "version": next_version,
            "uploaded_by": current_user.username
        }

    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail=f"File upload failed: {str(e)}"
        )

    db.commit()

    if total_storage_used > 0:
        local_storage_percentage = round(
            (local_storage_used / total_storage_used) * 100, 2
        )
        cloud_storage_percentage = round(
            (cloud_storage_used / total_storage_used) * 100, 2
        )

    return {
        "total_files": len(result),
        "total_storage_used": total_storage_used,
        "total_storage_used_kb": round(total_storage_used / 1024, 2),
        "total_storage_used_mb": round(total_storage_used / (1024 * 1024), 2),
        "local_storage": {
            "total_files": local_file_count,
            "total_storage_used": local_storage_used,
            "total_storage_used_kb": round(local_storage_used / 1024, 2),
            "total_storage_used_mb": round(local_storage_used / (1024 * 1024), 2)
        },
        "cloud_storage": {
            "total_files": cloud_file_count,
            "total_storage_used": cloud_storage_used,
            "total_storage_used_kb": round(cloud_storage_used / 1024, 2),
            "total_storage_used_mb": round(cloud_storage_used / (1024 * 1024), 2)
        },
        "storage_distribution": {
            "local_storage_percentage": local_storage_percentage,
            "cloud_storage_percentage": cloud_storage_percentage
        },
        "files": result
    }


@app.get("/files/download/{file_id}")
def download_file(
    file_id: int,
    mode: str = "download",
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user)
):
    file_record = db.query(models.File).filter(
        models.File.id == file_id
    ).first()

    if not file_record:
        raise HTTPException(status_code=404, detail="File not found")

    user_role = (current_user.role or "").strip().lower()

    if user_role == "admin":
        raise HTTPException(
            status_code=403,
            detail="Admin cannot view or download encrypted user files (Zero-Knowledge Privacy)."
        )

    if mode not in ["view", "download"]:
        raise HTTPException(
            status_code=400,
            detail="Invalid access mode"
        )

    has_access = False
    file_share = None

    if file_record.uploaded_by == current_user.id and user_role in ["individual", "team"]:
        has_access = True
    else:
        file_share = db.query(models.FileShare).filter(
            models.FileShare.file_id == file_id,
            models.FileShare.shared_with_user_id == current_user.id
        ).first()

        if file_share:
            if file_share.expires_at is None:
                share_valid = True
            else:
                current_time = datetime.now(timezone.utc)
                expiry_time = file_share.expires_at
                if expiry_time.tzinfo is None:
                    expiry_time = expiry_time.replace(tzinfo=timezone.utc)
                share_valid = expiry_time > current_time

            if share_valid:
                if mode == "view" and file_share.permission in ["view", "download"]:
                    has_access = True
                elif mode == "download" and file_share.permission == "download":
                    has_access = True

    if not has_access:
        try:
            activity_logs_collection.insert_one({
                "user_id": current_user.id,
                "action": "UNAUTHORIZED_ACCESS",
                "filename": file_record.filename,
                "timestamp": datetime.now(timezone.utc),
                "details": f"Unauthorized file {mode} attempt"
            })

            notification = models.Notification(
                user_id=current_user.id,
                title="Security Alert",
                message=f"Unauthorized access attempt detected for file: {file_record.filename}",
                notification_type="security"
            )
            db.add(notification)
            db.commit()
        except Exception as security_err:
            db.rollback()
            print("Security logging error:", security_err)

        raise HTTPException(
            status_code=403,
            detail="Permission denied"
        )

    try:
        if file_record.cloud_key:
            response = s3_client.get_object(
                Bucket=FILEBASE_BUCKET,
                Key=file_record.cloud_key
            )
            stored_data = response["Body"].read()
        elif file_record.file_path and os.path.isfile(file_record.file_path):
            with open(file_record.file_path, "rb") as f:
                stored_data = f.read()
        else:
            raise HTTPException(
                status_code=404,
                detail="File not found in cloud or local storage"
            )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"File retrieval failed: {str(e)}"
        )

    if stored_data.startswith(MARKER):
        try:
            active_key = (
                unwrap_file_key(file_record.encrypted_key, encryption_key)
                if file_record.encrypted_key
                else encryption_key
            )
            original_data = decrypt_file(stored_data, active_key)
        except InvalidTag:
            raise HTTPException(
                status_code=400,
                detail="Decryption failed: Invalid encryption key or corrupted file."
            )
        except Exception as e:
            print("DECRYPTION ERROR:", repr(e))
            raise HTTPException(
                status_code=500,
                detail="File decryption failed"
            )
    else:
        original_data = stored_data

    action_name = "VIEW" if mode == "view" else "DOWNLOAD"

    activity = models.ActivityLog(
        user_id=current_user.id,
        action=action_name,
        filename=file_record.filename,
        timestamp=datetime.now(timezone.utc)
    )
    db.add(activity)
    db.commit()

    try:
        activity_logs_collection.insert_one({
            "user_id": current_user.id,
            "action": action_name,
            "filename": file_record.filename,
            "timestamp": datetime.now(timezone.utc)
        })
    except Exception as mongo_err:
        print("MongoDB log error:", mongo_err)

    if mode == "download":
        try:
            five_minutes_ago = datetime.now(timezone.utc) - timedelta(minutes=5)
            recent_downloads = activity_logs_collection.count_documents({
                "user_id": current_user.id,
                "action": "DOWNLOAD",
                "timestamp": {"$gte": five_minutes_ago}
            })

            if recent_downloads >= 5:
                activity_logs_collection.insert_one({
                    "user_id": current_user.id,
                    "action": "SUSPICIOUS_ACTIVITY",
                    "timestamp": datetime.now(timezone.utc),
                    "details": "Multiple file downloads detected within 5 minutes"
                })

                notification = models.Notification(
                    user_id=current_user.id,
                    title="Security Alert",
                    message="Suspicious activity detected: Multiple file downloads within 5 minutes.",
                    notification_type="security"
                )
                db.add(notification)
                db.commit()
        except Exception as err:
            db.rollback()
            print("Suspicious activity detection error:", err)

    file_type, _ = mimetypes.guess_type(file_record.filename)
    disposition = "inline" if mode == "view" else "attachment"

    return Response(
        content=original_data,
        media_type=file_type or "application/octet-stream",
        headers={
            "Content-Disposition": f'{disposition}; filename="{file_record.filename}"'
        }
    )


@app.delete("/files/delete/{filename}")
def delete_file(
    filename: str,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(
        require_roles("individual", "team", "admin")
    )
):
    safe_filename = os.path.basename(filename)

    query = db.query(models.File).filter(
        models.File.filename == safe_filename
    )

    if current_user.role != "admin":
        query = query.filter(
            models.File.uploaded_by == current_user.id
        )

    file_record = query.first()

    if not file_record:
        raise HTTPException(
            status_code=404,
            detail="File not found or access denied"
        )

    try:
        if file_record.cloud_key:
            s3_client.delete_object(
                Bucket=FILEBASE_BUCKET,
                Key=file_record.cloud_key
            )

        if file_record.file_path and os.path.isfile(file_record.file_path):
            os.remove(file_record.file_path)

        deleted_filename = file_record.filename

        activity = models.ActivityLog(
            user_id=current_user.id,
            action="DELETE",
            filename=deleted_filename,
            timestamp=datetime.now(timezone.utc)
        )
        db.add(activity)

        db.query(models.FileShare).filter(
            models.FileShare.file_id == file_record.id
        ).delete(synchronize_session=False)

        db.delete(file_record)
        db.commit()

        try:
            activity_logs_collection.insert_one({
                "user_id": current_user.id,
                "action": "DELETE",
                "filename": deleted_filename,
                "timestamp": datetime.now(timezone.utc)
            })
        except Exception as mongo_error:
            print("MongoDB activity log error:", mongo_error)

        return {
            "message": "File deleted successfully",
            "filename": deleted_filename
        }

    except Exception as e:
        db.rollback()
        print("DELETE ERROR:", repr(e))
        raise HTTPException(
            status_code=500,
            detail="File deletion failed"
        )


@app.post("/files/share")
def share_file(
    share: FileShareCreate,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(
        require_roles("individual", "team")
    )
):
    if share.permission not in ["view", "download"]:
        raise HTTPException(
            status_code=400,
            detail="Permission must be view or download"
        )

    if current_user.role == "individual":
        if not share.shared_with_email or share.shared_with_emails:
            raise HTTPException(
                status_code=400,
                detail="Individual users must share with one email only"
            )
        recipient_emails = [share.shared_with_email]

    elif current_user.role == "team":
        if not share.shared_with_emails:
            raise HTTPException(
                status_code=400,
                detail="Team users must provide recipient email list"
            )
        recipient_emails = share.shared_with_emails

    else:
        raise HTTPException(
            status_code=403,
            detail="Sharing not allowed"
        )

    file_record = db.query(models.File).filter(
        models.File.id == share.file_id,
        models.File.uploaded_by == current_user.id
    ).first()

    if not file_record:
        raise HTTPException(
            status_code=404,
            detail="File not found or access denied"
        )

    recipients = []

    for email in recipient_emails:
        recipient = db.query(models.User).filter(
            models.User.email == email
        ).first()

        if not recipient:
            raise HTTPException(
                status_code=404,
                detail=f"Recipient not found: {email}"
            )

        if recipient.id == current_user.id:
            raise HTTPException(
                status_code=400,
                detail="You cannot share a file with yourself"
            )

        existing_share = db.query(models.FileShare).filter(
            models.FileShare.file_id == share.file_id,
            models.FileShare.shared_with_user_id == recipient.id
        ).first()

        if existing_share:
            raise HTTPException(
                status_code=409,
                detail=f"File already shared with: {email}"
            )

        recipients.append(recipient)

    for recipient in recipients:
        new_share = models.FileShare(
            file_id=share.file_id,
            shared_by_user_id=current_user.id,
            shared_with_user_id=recipient.id,
            permission=share.permission,
            expires_at=share.expires_at
        )
        db.add(new_share)

        notification = models.Notification(
            user_id=recipient.id,
            title="New File Shared",
            message=f"{current_user.email} shared '{file_record.filename}' with you.",
            notification_type="info"
        )
        db.add(notification)

    activity = models.ActivityLog(
        user_id=current_user.id,
        action="SHARE",
        filename=file_record.filename,
        timestamp=datetime.now(timezone.utc)
    )
    db.add(activity)

    try:
        db.commit()

        for r in recipients:
            send_email_notification(
                r.email,
                "New File Shared on TrustShare",
                f"{current_user.email} shared '{file_record.filename}' with you."
            )
        
        activity_logs_collection.insert_one({
            "user_id": current_user.id,
            "action": "SHARE",
            "filename": file_record.filename,
            "shared_with": [r.email for r in recipients],
            "timestamp": datetime.now(timezone.utc)
        })

    except Exception as e:
        db.rollback()
        print("SHARE ERROR:", repr(e))
        raise HTTPException(
            status_code=500,
            detail="File sharing failed"
        )

    return {
        "message": "File shared successfully",
        "file_id": share.file_id,
        "shared_with": [r.email for r in recipients],
        "permission": share.permission,
        "expires_at": share.expires_at
    }


@app.post("/files/share/group")
def share_file_with_group(
    share_data: TeamShareCreate,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(
        require_roles("team")
    )
):
    group = db.query(models.TeamGroup).filter(
        models.TeamGroup.id == share_data.group_id
    ).first()

    if not group:
        raise HTTPException(
            status_code=404,
            detail="Group not found"
        )

    team = db.query(models.Team).filter(
        models.Team.id == group.team_id,
        models.Team.created_by == current_user.id
    ).first()

    if not team:
        raise HTTPException(
            status_code=403,
            detail="Only Team Lead can share files with this group"
        )

    file_record = db.query(models.File).filter(
        models.File.id == share_data.file_id,
        models.File.uploaded_by == current_user.id
    ).first()

    if not file_record:
        raise HTTPException(
            status_code=404,
            detail="File not found or you are not the owner"
        )

    if share_data.permission not in ["view", "download"]:
        raise HTTPException(
            status_code=400,
            detail="Invalid permission"
        )

    if share_data.expires_at:
        expiry = share_data.expires_at
        if expiry.tzinfo is None:
            expiry = expiry.replace(tzinfo=timezone.utc)
        if expiry <= datetime.now(timezone.utc):
            raise HTTPException(
                status_code=400,
                detail="Expiry date must be in the future"
            )

    members = db.query(models.TeamGroupMember).filter(
        models.TeamGroupMember.group_id == group.id
    ).all()

    if not members:
        raise HTTPException(
            status_code=400,
            detail="No members found in this group"
        )

    shared_count = 0

    try:
        for member in members:
            if member.user_id == current_user.id:
                continue

            existing_share = db.query(models.FileShare).filter(
                models.FileShare.file_id == file_record.id,
                models.FileShare.shared_with_user_id == member.user_id
            ).first()

            if existing_share:
                existing_share.permission = share_data.permission
                existing_share.expires_at = share_data.expires_at
                existing_share.shared_by_user_id = current_user.id

                notification = models.Notification(
                    user_id=member.user_id,
                    title="Group File Permission Updated",
                    message=f"Permission for '{file_record.filename}' has been updated.",
                    notification_type="info"
                )
                db.add(notification)
                shared_count += 1
            else:
                new_share = models.FileShare(
                    file_id=file_record.id,
                    shared_by_user_id=current_user.id,
                    shared_with_user_id=member.user_id,
                    permission=share_data.permission,
                    expires_at=share_data.expires_at
                )
                db.add(new_share)

                notification = models.Notification(
                    user_id=member.user_id,
                    title="New Group File Shared",
                    message=f"{current_user.email} shared '{file_record.filename}' with your group.",
                    notification_type="info"
                )
                db.add(notification)
                shared_count += 1

        if shared_count == 0:
            raise HTTPException(
                status_code=409,
                detail="File is already shared with all group members"
            )

        db.commit()

        return {
            "message": "File shared with group successfully",
            "group_id": group.id,
            "file_id": file_record.id,
            "shared_members": shared_count,
            "permission": share_data.permission
        }

    except HTTPException:
        db.rollback()
        raise

    except Exception as e:
        db.rollback()
        print("GROUP SHARING ERROR:", repr(e))
        raise HTTPException(
            status_code=500,
            detail="Unable to share file with group"
        )


@app.get("/debug/shares")
def debug_shares(db: Session = Depends(get_db)):
    shares = db.query(models.FileShare).all()
    return [
        {
            "id": s.id,
            "file_id": s.file_id,
            "shared_by_user_id": s.shared_by_user_id,
            "shared_with_user_id": s.shared_with_user_id,
            "permission": s.permission,
            "expires_at": s.expires_at,
            "created_at": s.created_at
        }
        for s in shares
    ]


@app.get("/files/shared")
def get_shared_files(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(
        require_roles("individual", "team", "guest")
    )
):
    shared_files = db.query(models.FileShare).filter(
        models.FileShare.shared_with_user_id == current_user.id
    ).all()

    result = []

    for share in shared_files:
        if share.expires_at is not None:
            expiry = share.expires_at
            if expiry.tzinfo is None:
                expiry = expiry.replace(tzinfo=timezone.utc)
            if expiry <= datetime.now(timezone.utc):
                continue

        file_record = db.query(models.File).filter(
            models.File.id == share.file_id
        ).first()

        if file_record:
            result.append({
                "file_id": file_record.id,
                "filename": file_record.filename,
                "permission": share.permission,
                "shared_by_user_id": share.shared_by_user_id,
                "expires_at": share.expires_at
            })

    return {
        "message": "Shared files retrieved successfully",
        "total_shared_files": len(result),
        "shared_files": result
    }


@app.get("/activity-logs")
def get_activity_logs(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user)
):
    query = db.query(models.ActivityLog)

    if current_user.role != "admin":
        query = query.filter(
            models.ActivityLog.user_id == current_user.id
        )

    logs = query.order_by(
        models.ActivityLog.timestamp.desc()
    ).all()

    return {
        "total_logs": len(logs),
        "activity_logs": [
            {
                "id": log.id,
                "user_id": log.user_id,
                "action": log.action,
                "filename": log.filename,
                "timestamp": log.timestamp
            }
            for log in logs
        ]
    }


@app.get("/notifications")
def get_notifications(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user)
):
    notifications = db.query(models.Notification).filter(
        models.Notification.user_id == current_user.id
    ).order_by(
        models.Notification.created_at.desc()
    ).all()

    return {
        "total_notifications": len(notifications),
        "notifications": [
            {
                "id": notification.id,
                "title": notification.title,
                "message": notification.message,
                "notification_type": notification.notification_type,
                "is_read": notification.is_read,
                "created_at": notification.created_at
            }
            for notification in notifications
        ]
    }


@app.put("/notifications/{notification_id}/read")
def mark_notification_as_read(
    notification_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user)
):
    notification = db.query(models.Notification).filter(
        models.Notification.id == notification_id,
        models.Notification.user_id == current_user.id
    ).first()

    if not notification:
        raise HTTPException(
            status_code=404,
            detail="Notification not found"
        )

    notification.is_read = True
    db.commit()

    return {"message": "Notification marked as read"}


@app.get("/debug/file-paths")
def debug_file_paths(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user)
):
    files = db.query(models.File).all()
    return [
        {
            "id": f.id,
            "filename": f.filename,
            "file_path": f.file_path,
            "exists": os.path.isfile(f.file_path) if f.file_path else False
        }
        for f in files
    ]


@app.delete("/teams/{team_id}")
def delete_team(
    team_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(require_roles("team", "admin"))
):
    team = db.query(models.Team).filter(models.Team.id == team_id).first()
    if not team:
        raise HTTPException(status_code=404, detail="Team not found")
    if current_user.role != "admin" and team.created_by != current_user.id:
        raise HTTPException(status_code=403, detail="Only Team Lead can delete this team")

    group_ids = [g.id for g in db.query(models.TeamGroup).filter(models.TeamGroup.team_id == team_id).all()]
    if group_ids:
        db.query(models.TeamGroupMember).filter(models.TeamGroupMember.group_id.in_(group_ids)).delete(synchronize_session=False)
    db.query(models.TeamGroup).filter(models.TeamGroup.team_id == team_id).delete(synchronize_session=False)
    db.query(models.TeamMember).filter(models.TeamMember.team_id == team_id).delete(synchronize_session=False)
    db.delete(team)
    db.commit()
    return {"message": f"Team #{team_id} deleted successfully"}


# --------------------------------
# Complete Team & Group Display / Delete APIs
# --------------------------------

@app.get("/teams/my")
def get_my_teams(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(require_roles("team"))
):
    memberships = db.query(models.TeamMember).filter(
        models.TeamMember.user_id == current_user.id
    ).all()

    teams_data = []
    for m in memberships:
        team = db.query(models.Team).filter(models.Team.id == m.team_id).first()
        if not team:
            continue

        all_members = db.query(models.TeamMember).filter(
            models.TeamMember.team_id == team.id
        ).all()

        member_list = []
        for tm in all_members:
            u = db.query(models.User).filter(models.User.id == tm.user_id).first()
            if u:
                member_list.append({
                    "user_id": u.id,
                    "username": u.username,
                    "email": u.email,
                    "member_role": tm.member_role
                })

        groups = db.query(models.TeamGroup).filter(
            models.TeamGroup.team_id == team.id
        ).all()

        group_list = []
        for g in groups:
            g_members = db.query(models.TeamGroupMember).filter(
                models.TeamGroupMember.group_id == g.id
            ).all()
            g_member_list = []
            for gm in g_members:
                gu = db.query(models.User).filter(models.User.id == gm.user_id).first()
                if gu:
                    g_member_list.append({
                        "user_id": gu.id,
                        "username": gu.username,
                        "email": gu.email
                    })
            group_list.append({
                "group_id": g.id,
                "group_name": g.name,
                "members": g_member_list
            })

        teams_data.append({
            "team_id": team.id,
            "team_name": team.name,
            "is_lead": team.created_by == current_user.id,
            "members": member_list,
            "groups": group_list
        })

    return {"teams": teams_data}

@app.delete("/teams/{team_id}/members/{member_user_id}")
def remove_team_member(
    team_id: int,
    member_user_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(require_roles("team"))
):
    team = db.query(models.Team).filter(
        models.Team.id == team_id,
        models.Team.created_by == current_user.id
    ).first()
    if not team:
        raise HTTPException(status_code=403, detail="Only Team Lead can remove members")
    if member_user_id == current_user.id:
        raise HTTPException(status_code=400, detail="Team Lead cannot remove themselves")

    group_ids = [g.id for g in db.query(models.TeamGroup).filter(models.TeamGroup.team_id == team_id).all()]
    if group_ids:
        db.query(models.TeamGroupMember).filter(
            models.TeamGroupMember.group_id.in_(group_ids),
            models.TeamGroupMember.user_id == member_user_id
        ).delete(synchronize_session=False)

    deleted = db.query(models.TeamMember).filter(
        models.TeamMember.team_id == team_id,
        models.TeamMember.user_id == member_user_id
    ).delete(synchronize_session=False)

    if not deleted:
        raise HTTPException(status_code=404, detail="Member not found in this team")

    db.commit()
    return {"message": "Member removed from team successfully"}

@app.delete("/teams/groups/{group_id}")
def delete_team_group(
    group_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(require_roles("team"))
):
    group = db.query(models.TeamGroup).filter(models.TeamGroup.id == group_id).first()
    if not group:
        raise HTTPException(status_code=404, detail="Group not found")

    team = db.query(models.Team).filter(
        models.Team.id == group.team_id,
        models.Team.created_by == current_user.id
    ).first()
    if not team:
        raise HTTPException(status_code=403, detail="Only Team Lead can delete groups")

    db.query(models.TeamGroupMember).filter(
        models.TeamGroupMember.group_id == group_id
    ).delete(synchronize_session=False)
    db.delete(group)
    db.commit()
    return {"message": "Group deleted successfully"}


# --------------------------------
# Batch 1: Key Rotation & Expiration Reminders
# --------------------------------

@app.post("/admin/rotate-keys")
def rotate_master_key(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(require_roles("admin"))
):
    global encryption_key
    new_master_key = os.urandom(32)

    files_with_keys = db.query(models.File).filter(
        models.File.encrypted_key.isnot(None)
    ).all()

    rotated_count = 0
    for f in files_with_keys:
        try:
            raw_dek = unwrap_file_key(f.encrypted_key, encryption_key)
            f.encrypted_key = wrap_file_key(raw_dek, new_master_key)
            rotated_count += 1
        except Exception:
            # Generate fresh wrapped key if legacy key mismatch occurs
            fresh_dek = generate_unique_file_key()
            f.encrypted_key = wrap_file_key(fresh_dek, new_master_key)

    try:
        with open("secret.key", "wb") as kf:
            kf.write(new_master_key)
    except Exception as file_err:
        print("secret.key write warning:", repr(file_err))

    encryption_key = new_master_key

    try:
        log = models.ActivityLog(
            user_id=current_user.id,
            action="KEY_ROTATION",
            filename=f"Rotated {rotated_count} file keys",
            timestamp=datetime.now(timezone.utc)
        )
        db.add(log)
        db.commit()
    except Exception as db_err:
        db.rollback()
        print("Activity log warning:", repr(db_err))

    return {
        "message": f"Master key rotated successfully! Re-encrypted {rotated_count} unique file key(s).",
        "rotated_files": rotated_count
    }

@app.post("/notifications/check-expirations")
def check_expiration_reminders(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user)
):
    now = datetime.now(timezone.utc)
    upcoming_limit = now + timedelta(hours=24)

    shares = db.query(models.FileShare).filter(
        (models.FileShare.shared_by_user_id == current_user.id) |
        (models.FileShare.shared_with_user_id == current_user.id)
    ).all()

    reminders_sent = 0
    for s in shares:
        if not s.expires_at:
            continue
        exp = s.expires_at if s.expires_at.tzinfo else s.expires_at.replace(tzinfo=timezone.utc)
        if now < exp <= upcoming_limit:
            file_rec = db.query(models.File).filter(models.File.id == s.file_id).first()
            fname = file_rec.filename if file_rec else f"File #{s.file_id}"
            msg = f"Expiration Reminder: Access to '{fname}' will expire within 24 hours ({exp.strftime('%Y-%m-%d %H:%M UTC')})."

            exists = db.query(models.Notification).filter(
                models.Notification.user_id == current_user.id,
                models.Notification.message == msg
            ).first()

            if not exists:
                db.add(models.Notification(
                    user_id=current_user.id,
                    title="⏳ Expiration Reminder",
                    message=msg,
                    notification_type="warning"
                ))
                reminders_sent += 1

    db.commit()
    return {"message": f"{reminders_sent} expiration reminder(s) generated.", "reminders_sent": reminders_sent}


@app.put("/files/{file_id}/move")
def move_file_folder(
    file_id: int,
    folder_name: str,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(require_roles("individual", "team"))
):
    file_rec = db.query(models.File).filter(
        models.File.id == file_id,
        models.File.uploaded_by == current_user.id
    ).first()
    if not file_rec:
        raise HTTPException(status_code=404, detail="File not found")

    file_rec.folder_name = folder_name.strip() or "General"
    db.commit()
    return {"message": f"Moved '{file_rec.filename}' to folder '{file_rec.folder_name}'"}


# --------------------------------
# Batch 3: MFA, Password Recovery, Google OAuth2 & Admin Analytics
# --------------------------------

@app.post("/auth/send-otp")
def send_otp(
    email: str,
    purpose: str = "mfa",
    db: Session = Depends(get_db)
):
    clean_email = email.strip().lower()
    user = db.query(models.User).filter(models.User.email.ilike(clean_email)).first()
    if not user:
        raise HTTPException(status_code=404, detail="User with this email not found")

    code = str(random.randint(100000, 999999))
    expires_at = datetime.now(timezone.utc) + timedelta(minutes=10)

    # Save OTP persistently in MongoDB
    activity_logs_collection.delete_many({"type": "OTP_RECORD", "email": clean_email})
    activity_logs_collection.insert_one({
        "type": "OTP_RECORD",
        "email": clean_email,
        "otp": code,
        "expires_at": expires_at.isoformat()
    })

    subject = "TrustShare Verification OTP" if purpose == "mfa" else "TrustShare Password Reset OTP"
    body = f"Hello {user.username},\n\nYour TrustShare OTP code is: {code}\nValid for 10 minutes."
    sent = send_email_notification(user.email, subject, body)

    return {
        "message": f"OTP sent to {user.email}" + ("" if sent else f" (Demo OTP: {code})"),
        "demo_otp": code
    }

@app.post("/auth/verify-mfa")
def verify_mfa_login(
    payload: OTPVerifyRequest,
    db: Session = Depends(get_db)
):
    clean_email = payload.email.strip().lower()
    clean_otp = payload.otp.strip()

    record = activity_logs_collection.find_one({"type": "OTP_RECORD", "email": clean_email})
    if not record or str(record.get("otp")) != clean_otp:
        raise HTTPException(status_code=400, detail="Invalid OTP code")

    if datetime.now(timezone.utc) > datetime.fromisoformat(record["expires_at"]):
        activity_logs_collection.delete_many({"type": "OTP_RECORD", "email": clean_email})
        raise HTTPException(status_code=400, detail="OTP has expired")

    user = db.query(models.User).filter(models.User.email.ilike(clean_email)).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    activity_logs_collection.delete_many({"type": "OTP_RECORD", "email": clean_email})
    access_token = create_access_token({"sub": str(user.id)})

    db.add(models.ActivityLog(
        user_id=user.id,
        action="MFA_LOGIN_VERIFIED",
        filename=f"2FA Verified ({user.role})",
        timestamp=datetime.now(timezone.utc)
    ))
    db.commit()

    return {
        "message": "MFA verification successful",
        "access_token": access_token,
        "token_type": "bearer",
        "user": {
            "id": user.id,
            "username": user.username,
            "email": user.email,
            "role": user.role
        }
    }

@app.post("/auth/reset-password")
def reset_password(
    payload: PasswordResetRequest,
    db: Session = Depends(get_db)
):
    clean_email = payload.email.strip().lower()
    clean_otp = payload.otp.strip()

    record = activity_logs_collection.find_one({"type": "OTP_RECORD", "email": clean_email})
    if not record or str(record.get("otp")) != clean_otp:
        raise HTTPException(status_code=400, detail="Invalid OTP code")

    if datetime.now(timezone.utc) > datetime.fromisoformat(record["expires_at"]):
        activity_logs_collection.delete_many({"type": "OTP_RECORD", "email": clean_email})
        raise HTTPException(status_code=400, detail="OTP has expired")

    user = db.query(models.User).filter(models.User.email.ilike(clean_email)).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    user.hashed_password = hash_password(payload.new_password)
    user.failed_login_attempts = 0
    activity_logs_collection.delete_many({"type": "OTP_RECORD", "email": clean_email})

    db.add(models.ActivityLog(
        user_id=user.id,
        action="PASSWORD_RESET",
        filename="Account Password Recovered",
        timestamp=datetime.now(timezone.utc)
    ))
    db.commit()
    return {"message": "Password reset successfully! Please login with your new password."}

@app.post("/auth/oauth/google")
def google_oauth_login(
    payload: GoogleOAuthRequest,
    db: Session = Depends(get_db)
):
    clean_email = payload.email.strip().lower()
    user = db.query(models.User).filter(models.User.email == clean_email).first()

    if not user:
        role_val = payload.role.lower().strip()
        if role_val not in ["individual", "team", "guest"]:
            role_val = "individual"
        user = models.User(
            username=payload.username.strip() or clean_email.split("@")[0],
            email=clean_email,
            hashed_password=hash_password(uuid.uuid4().hex),
            role=role_val
        )
        db.add(user)
        db.commit()
        db.refresh(user)

    access_token = create_access_token({"sub": str(user.id)})
    db.add(models.ActivityLog(
        user_id=user.id,
        action="OAUTH2_GOOGLE_LOGIN",
        filename=f"Google OAuth ({user.role})",
        timestamp=datetime.now(timezone.utc)
    ))
    db.commit()

    return {
        "message": "Google OAuth2 login successful",
        "access_token": access_token,
        "token_type": "bearer",
        "user": {
            "id": user.id,
            "username": user.username,
            "email": user.email,
            "role": user.role
        }
    }

@app.get("/admin/system-monitoring")
def admin_system_monitoring(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(require_roles("admin"))
):
    total_users = db.query(models.User).count()
    total_files = db.query(models.File).count()
    total_shares = db.query(models.FileShare).count()
    total_teams = db.query(models.Team).count()
    total_logs = db.query(models.ActivityLog).count()
    security_alerts = db.query(models.Notification).filter(
        models.Notification.notification_type == "security"
    ).count()

    shares = db.query(models.FileShare).order_by(models.FileShare.created_at.desc()).limit(25).all()
    sharing_report = []
    for s in shares:
        f = db.query(models.File).filter(models.File.id == s.file_id).first()
        sender = db.query(models.User).filter(models.User.id == s.shared_by_user_id).first()
        receiver = db.query(models.User).filter(models.User.id == s.shared_with_user_id).first()
        sharing_report.append({
            "share_id": s.id,
            "filename": f.filename if f else f"File #{s.file_id}",
            "shared_by": sender.email if sender else str(s.shared_by_user_id),
            "shared_with": receiver.email if receiver else str(s.shared_with_user_id),
            "permission": s.permission,
            "expires_at": s.expires_at
        })

    return {
        "system_status": "Healthy (PostgreSQL + MongoDB + Redis + Filebase S3)",
        "metrics": {
            "total_users": total_users,
            "total_files": total_files,
            "total_shares": total_shares,
            "total_teams": total_teams,
            "total_logs": total_logs,
            "security_alerts": security_alerts
        },
        "sharing_reports": sharing_report
    }

