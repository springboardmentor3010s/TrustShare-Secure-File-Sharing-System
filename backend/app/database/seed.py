from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.constants import ROLE_DESCRIPTIONS, RoleName
from app.models.role import Role


def seed_roles(db: Session) -> dict[str, Role]:
    """Idempotently seed all required RBAC roles into the relational database."""
    existing_roles = {r.name: r for r in db.scalars(select(Role)).all()}
    changed = False
    for role_enum in RoleName:
        if role_enum.value not in existing_roles:
            role = Role(
                name=role_enum.value,
                description=ROLE_DESCRIPTIONS[role_enum],
            )
            db.add(role)
            existing_roles[role_enum.value] = role
            changed = True
    if changed:
        db.commit()
        for role in existing_roles.values():
            db.refresh(role)
    return existing_roles
