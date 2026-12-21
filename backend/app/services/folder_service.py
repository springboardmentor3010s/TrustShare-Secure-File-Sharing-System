from sqlalchemy.orm import Session

from app.core.exceptions import AuthorizationError, ConflictError, ResourceNotFoundError
from app.models.folder import Folder
from app.models.user import User
from app.repositories.folder_repository import FolderRepository
from app.schemas.folder import FolderCreateRequest, FolderResponse
from app.utils.file_validation import sanitize_folder_name


class FolderService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.folder_repo = FolderRepository(db)

    def _to_response(self, folder: Folder) -> FolderResponse:
        return FolderResponse(
            id=folder.id,
            name=folder.name,
            owner_id=folder.owner_id,
            parent_folder_id=folder.parent_folder_id,
            created_at=folder.created_at,
            file_count=self.folder_repo.count_files_in_folder(folder.id),
        )

    def create_folder(self, current_user: User, payload: FolderCreateRequest) -> FolderResponse:
        clean_name = sanitize_folder_name(payload.name)

        if payload.parent_folder_id:
            parent = self.folder_repo.get_by_id(payload.parent_folder_id)
            if not parent:
                raise ResourceNotFoundError("Parent folder not found.")
            if parent.owner_id != current_user.id:
                raise AuthorizationError("You do not have permission to create subfolders here.")

        existing = self.folder_repo.get_by_name_and_parent(
            owner_id=current_user.id,
            parent_folder_id=payload.parent_folder_id,
            name=clean_name,
        )
        if existing:
            raise ConflictError(f"A folder named '{clean_name}' already exists in this location.")

        folder = Folder(
            name=clean_name,
            owner_id=current_user.id,
            parent_folder_id=payload.parent_folder_id,
        )
        self.folder_repo.create(folder)
        self.db.commit()
        return self._to_response(folder)

    def list_folders(
        self,
        current_user: User,
        parent_folder_id: str | None = None,
        all_folders: bool = False,
    ) -> list[FolderResponse]:
        folders = self.folder_repo.list_by_owner(
            owner_id=current_user.id,
            parent_folder_id=parent_folder_id,
            all_folders=all_folders,
        )
        return [self._to_response(f) for f in folders]

    def delete_folder(self, current_user: User, folder_id: str) -> None:
        folder = self.folder_repo.get_by_id(folder_id)
        if not folder:
            raise ResourceNotFoundError("Folder not found.")
        if folder.owner_id != current_user.id:
            raise AuthorizationError("You do not have permission to delete this folder.")
        if self.folder_repo.count_files_in_folder(folder.id) > 0:
            raise ConflictError("Folder contains active files. Move or delete files before deleting the folder.")
        self.folder_repo.delete(folder)
        self.db.commit()
