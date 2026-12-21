from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.models.file import File
from app.models.role import Role
from app.models.user import User


class UserRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_id(self, user_id: str) -> User | None:
        stmt = select(User).options(joinedload(User.role)).where(User.id == user_id)
        return self.db.scalar(stmt)

    def get_by_email(self, email: str) -> User | None:
        stmt = select(User).options(joinedload(User.role)).where(func.lower(User.email) == email.lower())
        return self.db.scalar(stmt)

    def get_role_by_name(self, name: str) -> Role | None:
        return self.db.scalar(select(Role).where(Role.name == name))

    def get_role_by_id(self, role_id: str) -> Role | None:
        return self.db.scalar(select(Role).where(Role.id == role_id))

    def list_roles(self) -> list[Role]:
        return list(self.db.scalars(select(Role).order_by(Role.name.asc())).all())

    def count_users(self) -> int:
        return int(self.db.scalar(select(func.count(User.id))) or 0)

    def list_users(self, search: str | None = None, skip: int = 0, limit: int = 50) -> tuple[list[User], int]:
        base = select(User).options(joinedload(User.role))
        count_stmt = select(func.count(User.id))
        if search:
            term = f"%{search.strip()}%"
            cond = User.full_name.ilike(term) | User.email.ilike(term)
            base = base.where(cond)
            count_stmt = count_stmt.where(cond)
        total = int(self.db.scalar(count_stmt) or 0)
        items = list(self.db.scalars(base.order_by(User.created_at.desc()).offset(skip).limit(limit)).all())
        return items, total

    def search_collaborators(self, query: str, exclude_user_id: str, limit: int = 10) -> list[User]:
        stmt = (
            select(User)
            .options(joinedload(User.role))
            .where(User.id != exclude_user_id, User.is_active.is_(True))
        )
        if query.strip():
            term = f"%{query.strip()}%"
            stmt = stmt.where(User.full_name.ilike(term) | User.email.ilike(term))
        return list(self.db.scalars(stmt.order_by(User.full_name.asc()).limit(limit)).all())

    def create(self, user: User) -> User:
        self.db.add(user)
        self.db.flush()
        self.db.refresh(user)
        return user

    def get_storage_used(self, user_id: str) -> int:
        stmt = select(func.coalesce(func.sum(File.file_size), 0)).where(
            File.owner_id == user_id,
            File.status == "AVAILABLE",
        )
        return int(self.db.scalar(stmt) or 0)
