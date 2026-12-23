import getpass
import sys

from pydantic import BaseModel, EmailStr, ValidationError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

import auth


class AdminSetupError(Exception):
    pass


class AdminIdentity(BaseModel):
    name: str
    email: EmailStr


def create_first_admin(name: str, email: str, password: str) -> None:
    name = name.strip()
    if not name:
        raise AdminSetupError("Admin name is required.")

    try:
        identity = AdminIdentity(name=name, email=email.strip())
    except ValidationError as exc:
        raise AdminSetupError("Enter a valid email address.") from exc

    if len(password) < 12:
        raise AdminSetupError("Admin password must contain at least 12 characters.")

    password_digest = auth.password_hash.hash(password)

    with auth.engine.begin() as connection:
        connection.execute(
            text("LOCK TABLE users IN SHARE ROW EXCLUSIVE MODE")
        )

        admin_count = connection.execute(
            text("SELECT COUNT(*) FROM users WHERE role = 'admin'")
        ).scalar_one()
        if admin_count:
            raise AdminSetupError(
                "An Admin already exists; first-Admin setup is disabled."
            )

        existing_user = connection.execute(
            text("""
                SELECT id
                FROM users
                WHERE LOWER(email) = LOWER(:email)
                LIMIT 1
            """),
            {"email": str(identity.email)}
        ).first()
        if existing_user:
            raise AdminSetupError(
                "That email is already registered; no account was created."
            )

        connection.execute(
            text("""
                INSERT INTO users (name, email, password_hash, role)
                VALUES (:name, :email, :password_hash, 'admin')
            """),
            {
                "name": identity.name,
                "email": str(identity.email),
                "password_hash": password_digest
            }
        )


def main() -> int:
    try:
        name = input("Admin name: ").strip()
        email = input("Admin email: ").strip()
        password = getpass.getpass("Admin password (minimum 12 characters): ")
        confirmation = getpass.getpass("Confirm Admin password: ")

        if password != confirmation:
            raise AdminSetupError("The passwords do not match.")

        create_first_admin(name, email, password)
    except AdminSetupError as exc:
        print(f"Admin setup failed: {exc}", file=sys.stderr)
        return 1
    except SQLAlchemyError as exc:
        original_error = getattr(exc, "orig", None)
        error_type = type(original_error or exc).__name__
        print(
            f"Admin setup failed: database operation error ({error_type}).",
            file=sys.stderr
        )
        return 1

    print("Admin account created successfully.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
