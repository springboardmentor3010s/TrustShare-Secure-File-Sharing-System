from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.database.postgres import get_db
from app.models.user import User
from app.schemas.common import MessageResponse
from app.schemas.folder import FolderCreateRequest, FolderResponse
from app.services.folder_service import FolderService

router = APIRouter(prefix="/folders", tags=["Folders"])


@router.post("/", response_model=FolderResponse, status_code=status.HTTP_201_CREATED)
def create_folder(
    payload: FolderCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FolderResponse:
    return FolderService(db).create_folder(current_user, payload)


@router.get("/", response_model=list[FolderResponse])
def list_folders(
    parent_folder_id: str | None = Query(default=None),
    all_folders: bool = Query(default=False),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[FolderResponse]:
    return FolderService(db).list_folders(
        current_user=current_user,
        parent_folder_id=parent_folder_id,
        all_folders=all_folders,
    )


@router.delete("/{folder_id}", response_model=MessageResponse)
def delete_folder(
    folder_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    FolderService(db).delete_folder(current_user, folder_id)
    return MessageResponse(message="Folder deleted successfully.")
