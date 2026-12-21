from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.core.constants import PermissionLevel


class EncryptionSummaryResponse(BaseModel):
    """Publicly safe cryptographic posture metadata (never exposes keys or raw nonces)."""

    model_config = ConfigDict(from_attributes=True)

    algorithm: str
    key_version: str
    format_version: str
    total_chunks: int
    plaintext_sha256: str
    created_at: datetime


class FileVersionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    version_number: int
    file_size: int
    content_type: str
    uploaded_by: str | None
    created_at: datetime


class FileResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    owner_id: str
    owner_name: str | None = None
    owner_email: str | None = None
    folder_id: str | None
    folder_name: str | None = None
    original_filename: str
    content_type: str
    file_size: int
    category: str
    storage_provider: str
    status: str
    current_version: int
    effective_permission: str = PermissionLevel.OWNER.value
    encryption: EncryptionSummaryResponse | None = None
    created_at: datetime
    updated_at: datetime


class FileDetailResponse(FileResponse):
    versions: list[FileVersionResponse] = []
    permissions: list["FilePermissionItem"] = []


class FilePermissionItem(BaseModel):
    id: str
    file_id: str
    user_id: str
    user_name: str
    user_email: str
    permission_level: str
    granted_by: str | None
    created_at: datetime
    updated_at: datetime


class FilePermissionUpdateRequest(BaseModel):
    permission_level: PermissionLevel = Field(
        ...,
        description="Permission level to grant or update (VIEWER, DOWNLOADER, EDITOR).",
    )


class DashboardMetricsResponse(BaseModel):
    total_files: int
    total_folders: int
    storage_used_bytes: int
    storage_quota_bytes: int
    available_quota_bytes: int
    shared_by_me_count: int
    shared_with_me_count: int
    encrypted_files_count: int
    recent_files: list[FileResponse]
    recent_activity: list[dict]
