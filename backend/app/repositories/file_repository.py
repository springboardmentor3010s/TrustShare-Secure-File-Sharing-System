from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.core.constants import FileStatus
from app.models.encryption import EncryptionMetadata
from app.models.file import File
from app.models.file_version import FileVersion


class FileRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_id(self, file_id: str, include_deleted: bool = False) -> File | None:
        stmt = (
            select(File)
            .options(
                joinedload(File.owner),
                joinedload(File.folder),
                joinedload(File.encryption_metadata),
                joinedload(File.versions),
            )
            .where(File.id == file_id)
        )
        if not include_deleted:
            stmt = stmt.where(File.status != FileStatus.DELETED.value)
        return self.db.scalar(stmt)

    def list_user_files(
        self,
        owner_id: str,
        folder_id: str | None = None,
        filter_by_folder: bool = False,
        search: str | None = None,
        category: str | None = None,
        skip: int = 0,
        limit: int = 20,
    ) -> tuple[list[File], int]:
        stmt = (
            select(File)
            .options(
                joinedload(File.owner),
                joinedload(File.folder),
                joinedload(File.encryption_metadata),
            )
            .where(File.owner_id == owner_id, File.status == FileStatus.AVAILABLE.value)
        )
        count_stmt = select(func.count(File.id)).where(
            File.owner_id == owner_id,
            File.status == FileStatus.AVAILABLE.value,
        )

        if filter_by_folder:
            stmt = stmt.where(File.folder_id == folder_id)
            count_stmt = count_stmt.where(File.folder_id == folder_id)

        if search and search.strip():
            term = f"%{search.strip()}%"
            stmt = stmt.where(File.original_filename.ilike(term))
            count_stmt = count_stmt.where(File.original_filename.ilike(term))

        if category and category.strip() and category.lower() != "all":
            stmt = stmt.where(File.category == category)
            count_stmt = count_stmt.where(File.category == category)

        total = int(self.db.scalar(count_stmt) or 0)
        items = list(
            self.db.scalars(stmt.order_by(File.created_at.desc()).offset(skip).limit(limit)).unique().all()
        )
        return items, total

    def count_available_by_owner(self, owner_id: str) -> int:
        stmt = select(func.count(File.id)).where(
            File.owner_id == owner_id,
            File.status == FileStatus.AVAILABLE.value,
        )
        return int(self.db.scalar(stmt) or 0)

    def create_file(self, file_obj: File) -> File:
        self.db.add(file_obj)
        self.db.flush()
        return file_obj

    def create_encryption_metadata(self, meta: EncryptionMetadata) -> EncryptionMetadata:
        self.db.add(meta)
        self.db.flush()
        return meta

    def create_file_version(self, version: FileVersion) -> FileVersion:
        self.db.add(version)
        self.db.flush()
        return version

    def get_encryption_metadata(self, file_id: str, version_number: int) -> EncryptionMetadata | None:
        stmt = select(EncryptionMetadata).where(
            EncryptionMetadata.file_id == file_id,
            EncryptionMetadata.version_number == version_number,
        )
        return self.db.scalar(stmt)

    def get_file_version(self, file_id: str, version_number: int) -> FileVersion | None:
        stmt = select(FileVersion).where(
            FileVersion.file_id == file_id,
            FileVersion.version_number == version_number,
        )
        return self.db.scalar(stmt)
