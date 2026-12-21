from collections.abc import Iterator

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user, rate_limit
from app.database.postgres import get_db
from app.models.user import User
from app.schemas.common import MessageResponse
from app.schemas.share import (
    ShareAccessInfoResponse,
    ShareCreatedResponse,
    ShareCreateRequest,
    ShareResponse,
    ShareUpdateRequest,
    ShareValidateRequest,
)
from app.services.sharing_service import SharingService
from app.utils.file_validation import build_safe_content_disposition

router = APIRouter(prefix="/shares", tags=["Secure Sharing"])


def _stream_spooled_file(stream) -> Iterator[bytes]:
    try:
        while chunk := stream.read(256 * 1024):
            yield chunk
    finally:
        stream.close()


@router.post("/", response_model=ShareCreatedResponse, status_code=status.HTTP_201_CREATED)
def create_share(
    payload: ShareCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ShareCreatedResponse:
    return SharingService(db).create_share(current_user, payload)


@router.get("/")
def list_shares(
    scope: str = Query(default="all", pattern="^(all|by_me|with_me)$"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, list[ShareResponse]]:
    return SharingService(db).list_shares(current_user, scope=scope)


@router.post(
    "/access/validate",
    response_model=ShareAccessInfoResponse,
    dependencies=[Depends(rate_limit("share_validate", limit=60, window_seconds=60))],
)
def validate_share_link(
    payload: ShareValidateRequest,
    db: Session = Depends(get_db),
) -> ShareAccessInfoResponse:
    return SharingService(db).validate_link_token(payload.token)


@router.get(
    "/access/{token}/download",
    dependencies=[Depends(rate_limit("share_download", limit=40, window_seconds=60))],
)
def download_via_share_link(
    token: str,
    db: Session = Depends(get_db),
) -> StreamingResponse:
    file_obj, decrypted_stream = SharingService(db).download_via_link_token(token)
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


@router.get("/{share_id}", response_model=ShareResponse)
def get_share(
    share_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ShareResponse:
    return SharingService(db).get_share(current_user, share_id)


@router.patch("/{share_id}", response_model=ShareResponse)
def update_share(
    share_id: str,
    payload: ShareUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ShareResponse:
    return SharingService(db).update_share(current_user, share_id, payload)


@router.delete("/{share_id}", response_model=MessageResponse)
def revoke_share(
    share_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    SharingService(db).revoke_share(current_user, share_id)
    return MessageResponse(message="Share access revoked successfully.")
