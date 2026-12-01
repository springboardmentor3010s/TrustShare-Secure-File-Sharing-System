import os
import logging
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, APIRouter
from app.database import get_db
from fastapi import Depends
from sqlalchemy.orm import Session
from app.models import ActivityLog, Users
from app.schemas import UserVerify,UserCreate,UserResponse,Login
from app.router.auth import change_to_hash, verify_password, create_token
from datetime import timedelta
from app.dependency import get_current_user
from fastapi.security import OAuth2PasswordRequestForm
from app.mailer import simple_send
from sqlalchemy import desc
import secrets, string
from fastapi import Request
from redis.asyncio import Redis

router = APIRouter()
logger = logging.getLogger(__name__)
load_dotenv(Path(__file__).parents[1] / ".env")
ADMIN_EMAILS = {
    email.strip().lower()
    for email in os.getenv("ADMIN_EMAILS", "").split(",")
    if email.strip()
}


async def store_otp(redis, email: str, otp: str):
    key =  f"email_otp:{email.lower()}"
    await redis.set(key, otp, ex=300)
    return

def generate_otp():
    otp = ''.join(secrets.choice(string.digits) for _ in range(6))
    return otp

@router.post('/create')
async def create_user( user:UserCreate, request: Request, db: Session = Depends(get_db)):
    existing_user = db.query(Users).filter(
        (Users.username == user.username) |
        (Users.email == user.email)
    ).first()

    if existing_user:
        raise HTTPException(status_code=400, detail="User already exists")
    try:
        otp = generate_otp()
        res = await simple_send(user.email, otp)
        if not res:
            raise HTTPException(status_code=502, detail='Verification email could not be sent')
        redis = request.app.state.redis
        await store_otp(redis, user.email, otp)
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("Could not start email verification")
        raise HTTPException(
            status_code=503,
            detail="Email verification is temporarily unavailable. Please try again.",
        ) from e
    
    return {
        "message": "OTP sent successfully",
        "email": user.email
    }

@router.post('/verify', response_model=UserResponse)
async def verify_otp(data: UserVerify, request: Request, db: Session = Depends(get_db)):
    redis = request.app.state.redis
    key = f"email_otp:{data.email.lower()}"
    if not data.otp:
        raise HTTPException(status_code=400, detail="otp required")

    stored_otp = await redis.get(key)
    if stored_otp is None:
        raise HTTPException(status_code=400, detail="OTP expired or not found")
    if isinstance(stored_otp, bytes):
        stored_otp = stored_otp.decode()
    if stored_otp != data.otp:
        raise HTTPException(status_code=400, detail="Invalid OTP")

    # Check user again before inserting
    existing_user = db.query(Users).filter(
        (Users.username == data.username) |
        (Users.email == data.email)
        ).first()

    if existing_user:
        raise HTTPException(
            status_code=400,
            detail="User already exists"
        )

    try:
        hashed_password = change_to_hash(data.password)

        new_user = Users(
            username=data.username,
            email=data.email,
            password=hashed_password,
            role=1 if data.email.lower() in ADMIN_EMAILS else 0,
            mfa=data.mfa,
            oauth=data.oauth
        )

        db.add(new_user)
        db.commit()
        db.refresh(new_user)
        db.add(ActivityLog(user_id=new_user.id, action="account_created", details="Account verified"))
        db.commit()

        # Delete OTP after successful database insertion
        await redis.delete(key)

        return new_user

    except Exception as e:
            db.rollback()
            print(e)
            raise HTTPException(
            status_code=500,
            detail="User creation failed"
            )
    
    

@router.get('/get_all', response_model=list[UserResponse])
def get_users(db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    if current_user.role != 1:
        raise HTTPException(status_code=403, detail='Admin access required')
    users = db.query(Users).all()
    return users

@router.get('/by/{id}', response_model=UserResponse)
def get_user_by_id(id: int, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    if current_user.role != 1 and current_user.id != id:
        raise HTTPException(status_code=403, detail='Access denied')
    user = db.query(Users).filter(Users.id == id).first()
    if not user:
        raise HTTPException(status_code=404, detail='user not found')
    return user

@router.get('/myprofile', response_model=UserResponse)
def myprofile(
    current_user = Depends(get_current_user),
    db : Session = Depends(get_db)
):
    return current_user


@router.get('/myactivity')
def my_activity(
    limit: int = 50,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    if limit < 1 or limit > 100:
        raise HTTPException(status_code=422, detail='limit must be between 1 and 100')
    records = (
        db.query(ActivityLog)
        .filter(ActivityLog.user_id == current_user.id)
        .order_by(desc(ActivityLog.created_at), desc(ActivityLog.id))
        .limit(limit)
        .all()
    )
    return [
        {
            'id': record.id,
            'action': record.action,
            'details': record.details,
            'created_at': record.created_at,
        }
        for record in records
    ]

@router.post('/login')
def login(
    user: OAuth2PasswordRequestForm = Depends(),      
    db:Session = Depends(get_db)
):
    try:
        u = db.query(Users).filter(Users.email == user.username).first()
        if not u:
            raise HTTPException(status_code=401, detail='wrong credintials')
        if not verify_password( user.password, u.password):
            raise HTTPException(status_code=400, detail='password wrong')
        if u.email.lower() in ADMIN_EMAILS and u.role != 1:
            u.role = 1
            db.add(ActivityLog(user_id=u.id, action="admin_role_granted", details="Email is in configured ADMIN_EMAILS allowlist"))
        db.add(ActivityLog(user_id=u.id, action="login", details="Successful login"))
        db.commit()
        token = create_token({
            'sub': str(u.id),
            'username' : u.username,
            'role' : u.role
        },
        token_type='access')
        refresh_token = create_token({
            'sub': str(u.id),
            'username' : u.username,
            'role' : u.role
        },
        token_type='refresh',
        expiry= timedelta(days=1))
        return {
            'access_token' : token,
            'token_type' : 'bearer',
            'refresh_token' : refresh_token,
            'role': u.role,
        }
    
    except HTTPException as e:
        raise e
    except Exception as e:
        raise e

@router.delete('/delete/user')
def delete_user(id: int,
                current_user=Depends(get_current_user),
                db:Session = Depends(get_db)
):
    if current_user.role != 1 and current_user.id != id:
        raise HTTPException(status_code=403, detail='Access denied')
    user = db.query(Users).filter(Users.id == id).first()
    if not user:
        raise HTTPException(status_code=404, detail='no user found')
    db.delete(user)
    db.commit()
    return {'message' : 'deleted the user'}
