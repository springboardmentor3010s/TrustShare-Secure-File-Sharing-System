from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.constants import FileStatus
from app.models.file import File
from app.models.folder import Folder


class FolderRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_id(self, folder_id: str) -> Folder | None:
        return self.db.scalar(select(Folder).where(Folder.id == folder_id))

    def get_by_name_and_parent(
        self, owner_id: str, parent_folder_id: str | None, name: str
    ) -> Folder | None:
        stmt = select(Folder).where(
            Folder.owner_id == owner_id,
            Folder.parent_folder_id == parent_folder_id,
            func.lower(Folder.name) == name.lower(),
        )
        return self.db.scalar(stmt)

    def list_by_owner(self, owner_id: str, parent_folder_id: str | None = None, all_folders: bool = False) -> list[Folder]:
        stmt = select(Folder).where(Folder.owner_id == owner_id)
        if not all_folders:
            stmt = stmt.where(Folder.parent_folder_id == parent_folder_id)
        return list(self.db.scalars(stmt.order_by(Folder.name.asc())).all())

    def count_by_owner(self, owner_id: str) -> int:
        return int(self.db.scalar(select(func.count(Folder.id)).where(Folder.owner_id == owner_id)) or 0)

    def count_files_in_folder(self, folder_id: str) -> int:
        stmt = select(func.count(File.id)).where(
            File.folder_id == folder_id,
            File.status == FileStatus.AVAILABLE.value,
        )
        return int(self.db.scalar(stmt) or 0)

    def create(self, folder: Folder) -> Folder:
        self.db.add(folder)
        self.db.flush()
        self.db.refresh(folder)
        return folder

    def delete(self, folder: Folder) -> None:
        self.db.delete(folder)
        self.db.flush()
