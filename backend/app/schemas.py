# write here the pydantic schemas which need to validate the apis and response to users

from pydantic import BaseModel,EmailStr,Field,ConfigDict
from typing import Optional, List
from datetime import datetime
from uuid import UUID


class UserCreate(BaseModel):
    username: str = Field(
        min_length=3,
        max_length=100
    )
    email: EmailStr
    role: str = "user"
    password: str = Field(
        min_length=8,
        max_length=128
    )
    mfa : Optional[bool] = False
    oauth : Optional[bool] = False

class UserVerify(UserCreate):
    otp: str

class UserResponse(BaseModel):

    id: int
    username: str
    email: EmailStr

    mfa : bool
    oauth : bool
    model_config = {
        'from_attributes': True
    }



class LoginResponse(BaseModel):

    access_token: Optional[str] = None
    token_type: str = "bearer"

    mfa_required: bool = False

    user: Optional[UserResponse] = None

    mfa_challenge_token: Optional[str] = None

class Login(BaseModel):

    email: EmailStr

    password: str = Field(
        min_length=8,
        max_length=128
    )





class RefreshTokenRequest(BaseModel):
    refresh_token : str




# File creation metadata
class FileCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    type: str = Field(min_length=1, max_length=100)


# File response
class FileResponse(BaseModel):
    id: int
    name: str
    type: str
    size: int
    storage_path: str
    user_id: int
    created_at: datetime

    model_config = {"from_attributes": True}


# File deletion response
class FileDeleteResponse(BaseModel):
    message: str
    file_id: int

class FileUpdate(BaseModel):
    name: str