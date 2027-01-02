
from typing import Literal
from pydantic import BaseModel, EmailStr, Field


class UserCreate(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class UserResponse(BaseModel):
    id: int
    email: EmailStr
    role: str
    is_active: bool

    class Config:
        from_attributes = True


class Token(BaseModel):
    access_token: str
    token_type: str


class TokenData(BaseModel):
    email: str | None = None
    role: str | None = None


class UserFileShareCreate(BaseModel):
    email: EmailStr
    permission: Literal["view", "download", "download_and_reshare"] = "download"
    expires_in_hours: int = Field(default=168, ge=1, le=720)


class FileShareLinkCreate(BaseModel):
    permission: Literal["view", "download"] = "download"
    expires_in_hours: int = Field(default=168, ge=1, le=720)
    max_downloads: int | None = Field(default=None, ge=1, le=10000)


class MFACode(BaseModel):
    code: str = Field(pattern=r"^\d{6}$")


class MFALoginVerification(BaseModel):
    challenge_token: str
    code: str = Field(pattern=r"^\d{6}$")


class PasswordResetRequest(BaseModel):
    email: EmailStr


class PasswordResetCompletion(BaseModel):
    token: str = Field(min_length=32, max_length=128)
    password: str = Field(min_length=8, max_length=128)


class OrganizationCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=1000)
    contact_email: EmailStr | None = None
    contact_phone: str | None = Field(default=None, max_length=50)
    address: str | None = Field(default=None, max_length=500)


class OrganizationMemberCreate(BaseModel):
    email: EmailStr
    role: Literal["admin", "member"] = "member"


class OrganizationMemberUpdate(BaseModel):
    role: Literal["admin", "member"]


class OrganizationInvitationAccept(BaseModel):
    token: str = Field(min_length=32, max_length=128)


class TeamCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=1000)


class TeamMemberCreate(BaseModel):
    email: EmailStr
    role: Literal["lead", "member"] = "member"


class TeamShareCreate(BaseModel):
    permission: Literal["download", "view"] = "download"
    expires_in_hours: int = Field(default=168, ge=1, le=720)


class TeamSharePermissionUpdate(BaseModel):
    permission: Literal["download", "view"]


class FolderTeamPermissionCreate(BaseModel):
    team_id: int = Field(gt=0)
    permission: Literal["view", "download", "upload", "manage"] = "view"


class UserAccountUpdate(BaseModel):
    role: Literal["user", "organization"] | None = None
    is_active: bool | None = None
