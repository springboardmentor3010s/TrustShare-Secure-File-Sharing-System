from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.models.permission import FilePermission


class PermissionRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_permission(self, file_id: str, user_id: str) -> FilePermission | None:
        stmt = select(FilePermission).where(
            FilePermission.file_id == file_id,
            FilePermission.user_id == user_id,
        )
        return self.db.scalar(stmt)

    def list_for_file(self, file_id: str) -> list[FilePermission]:
        stmt = (
            select(FilePermission)
            .options(joinedload(FilePermission.user))
            .where(FilePermission.file_id == file_id)
            .order_by(FilePermission.created_at.desc())
        )
        return list(self.db.scalars(stmt).all())

    def upsert_permission(
        self,
        file_id: str,
        user_id: str,
        permission_level: str,
        granted_by: str,
    ) -> FilePermission:
        existing = self.get_permission(file_id, user_id)
        if existing:
            existing.permission_level = permission_level
            existing.granted_by = granted_by
            self.db.flush()
            return existing
        perm = FilePermission(
            file_id=file_id,
            user_id=user_id,
            permission_level=permission_level,
            granted_by=granted_by,
        )
        self.db.add(perm)
        self.db.flush()
        return perm

    def delete_permission(self, file_id: str, user_id: str) -> None:
        existing = self.get_permission(file_id, user_id)
        if existing:
            self.db.delete(existing)
            self.db.flush()
