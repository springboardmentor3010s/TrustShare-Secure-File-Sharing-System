from collections.abc import Iterator

from fastapi import APIRouter, Depends, File as FastAPIFile, Form, Query, UploadFile, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.database.postgres import get_db
from app.models.user import User
from app.schemas.common import MessageResponse, PaginatedResponse
from app.schemas.file import (
    DashboardMetricsResponse,
    FileDetailResponse,
    FilePermissionItem,
    FilePermissionUpdateRequest,
    FileResponse,
)
from app.services.file_service import FileService
from app.utils.file_validation import build_safe_content_disposition

router = APIRouter(prefix="/files", tags=["Files & Encryption"])


def _stream_spooled_file(stream) -> Iterator[bytes]:
    try:
        while chunk := stream.read(256 * 1024):
            yield chunk
    finally:
        stream.close()


@router.get("/dashboard", response_model=DashboardMetricsResponse)
def get_dashboard_metrics(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DashboardMetricsResponse:
    return FileService(db).get_dashboard_metrics(current_user)


@router.post("/upload", response_model=FileResponse, status_code=status.HTTP_201_CREATED)
async def upload_file(
    file: UploadFile = FastAPIFile(...),
    folder_id: str | None = Form(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FileResponse:
    normalized_folder_id = folder_id.strip() if folder_id and folder_id.strip() else None
    return await FileService(db).upload_file(
        current_user=current_user,
        upload=file,
        folder_id=normalized_folder_id,
    )


@router.get("/", response_model=PaginatedResponse[FileResponse])
def list_files(
    folder_id: str | None = Query(default=None),
    filter_by_folder: bool = Query(default=False),
    search: str | None = Query(default=None, max_length=150),
    category: str | None = Query(default=None, max_length=50),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaginatedResponse[FileResponse]:
    return FileService(db).list_files(
        current_user=current_user,
        folder_id=folder_id,
        filter_by_folder=filter_by_folder or (folder_id is not None),
        search=search,
        category=category,
        page=page,
        page_size=page_size,
    )


@router.get("/{file_id}", response_model=FileDetailResponse)
def get_file_details(
    file_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FileDetailResponse:
    return FileService(db).get_file_details(current_user, file_id)


@router.post("/{file_id}/versions", response_model=FileDetailResponse, status_code=status.HTTP_201_CREATED)
async def upload_file_version(
    file_id: str,
    file: UploadFile = FastAPIFile(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FileDetailResponse:
    return await FileService(db).upload_new_version(
        current_user=current_user,
        file_id=file_id,
        upload=file,
    )


@router.get("/{file_id}/download")
def download_file(
    file_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    file_obj, decrypted_stream = FileService(db).decrypt_and_prepare_download(current_user, file_id)
    headers = {
        "Content-Disposition": build_safe_content_disposition(file_obj.original_filename),
        "Content-Length": str(file_obj.file_size),
        "Cache-Control": "no-store, no-cache, must-revalidate, private",
        "Pragma": "no-cache",
        "X-Content-Type-Options": "nosniff",
    }
    return StreamingResponse(
        _stream_spooled_file(decrypted_stream),
        media_type=file_obj.content_type,
        headers=headers,
    )


@router.get("/{file_id}/versions/{version_number}/download")
def download_file_version(
    file_id: str,
    version_number: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    file_obj, version, decrypted_stream = FileService(db).decrypt_and_prepare_version_download(
        current_user, file_id, version_number
    )
    headers = {
        "Content-Disposition": build_safe_content_disposition(
            f"v{version.version_number}_{file_obj.original_filename}"
        ),
        "Content-Length": str(version.file_size),
        "Cache-Control": "no-store, no-cache, must-revalidate, private",
        "Pragma": "no-cache",
        "X-Content-Type-Options": "nosniff",
    }
    return StreamingResponse(
        _stream_spooled_file(decrypted_stream),
        media_type=version.content_type,
        headers=headers,
    )


@router.delete("/{file_id}", response_model=MessageResponse)
def delete_file(
    file_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    FileService(db).delete_file(current_user, file_id)
    return MessageResponse(message="File deleted successfully.")


@router.put("/{file_id}/permissions/{user_id}", response_model=FilePermissionItem)
def update_file_permission(
    file_id: str,
    user_id: str,
    payload: FilePermissionUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FilePermissionItem:
    return FileService(db).update_user_permission(current_user, file_id, user_id, payload)
