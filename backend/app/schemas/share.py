from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, model_validator

from app.core.constants import PermissionLevel


class ShareCreateRequest(BaseModel):
    file_id: str
    recipient_email: EmailStr | None = None
    is_link_share: bool = False
    permission_level: PermissionLevel = PermissionLevel.DOWNLOADER
    expires_in_hours: int | None = Field(default=None, ge=1, le=8760)
    expires_at: datetime | None = None
    max_downloads: int | None = Field(default=None, ge=1, le=10000)

    @model_validator(mode="after")
    def validate_target(self) -> "ShareCreateRequest":
        if self.permission_level == PermissionLevel.OWNER:
            raise ValueError("Cannot grant OWNER permission via share.")
        if not self.is_link_share and not self.recipient_email:
            raise ValueError("Either recipient_email or is_link_share=true must be specified.")
        if self.is_link_share and self.recipient_email:
            raise ValueError("Link shares cannot also specify a recipient_email.")
        return self


class ShareUpdateRequest(BaseModel):
    permission_level: PermissionLevel | None = None
    expires_at: datetime | None = None
    max_downloads: int | None = Field(default=None, ge=1, le=10000)
    is_revoked: bool | None = None


class ShareResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    file_id: str
    file_name: str
    file_size: int
    file_content_type: str
    file_category: str
    creator_id: str
    creator_name: str
    creator_email: str
    recipient_id: str | None
    recipient_name: str | None = None
    recipient_email: str | None = None
    is_link_share: bool
    permission_level: str
    expires_at: datetime | None
    max_downloads: int | None
    download_count: int
    is_revoked: bool
    revoked_at: datetime | None
    created_at: datetime


class ShareCreatedResponse(ShareResponse):
    """Includes the plaintext share token ONCE upon creation for link-based shares."""

    share_token: str | None = None


class ShareValidateRequest(BaseModel):
    token: str = Field(..., min_length=16, max_length=256)


class ShareAccessInfoResponse(BaseModel):
    share_id: str
    file_id: str
    file_name: str
    file_size: int
    content_type: str
    category: str
    creator_name: str
    permission_level: str
    expires_at: datetime | None
    max_downloads: int | None
    download_count: int
    remaining_downloads: int | None
    can_download: bool
