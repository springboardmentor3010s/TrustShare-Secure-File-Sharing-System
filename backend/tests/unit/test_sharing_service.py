from datetime import datetime, timedelta, timezone

import pytest

from app.core.constants import FileStatus, PermissionLevel, RoleName
from app.core.exceptions import AuthorizationError
from app.core.security import generate_secure_share_token, hash_password, hash_token, verify_token_hash
from app.models.file import File
from app.models.role import Role
from app.models.share import Share
from app.models.user import User
from app.services.permission_service import PermissionService


def test_share_token_hashing_and_validation() -> None:
    token, digest = generate_secure_share_token()
    assert token != digest
    assert len(digest) == 64
    assert hash_token(token) == digest
    assert verify_token_hash(token, digest) is True
    assert verify_token_hash(token + "x", digest) is False


def test_share_expiration_revocation_and_download_limits(db_session) -> None:
    emp_role = db_session.query(Role).filter_by(name=RoleName.EMPLOYEE.value).one()
    owner = User(
        full_name="Alice",
        email="alice@shareunit.test",
        password_hash=hash_password("Pass#12345"),
        role_id=emp_role.id,
    )
    db_session.add(owner)
    db_session.flush()

    f = File(
        owner_id=owner.id,
        original_filename="plan.pdf",
        stored_filename="uuid-plan.enc",
        content_type="application/pdf",
        file_size=500,
        category="Document",
        storage_provider="local",
        storage_object_key="tenants/1/files/2/v1/uuid-plan.enc",
        status=FileStatus.AVAILABLE.value,
    )
    db_session.add(f)
    db_session.flush()

    perm_svc = PermissionService(db_session)

    expired_share = Share(
        file_id=f.id,
        creator_id=owner.id,
        token_hash=hash_token("expired-token-123"),
        permission_level=PermissionLevel.DOWNLOADER.value,
        expires_at=datetime.now(timezone.utc) - timedelta(minutes=5),
    )
    db_session.add(expired_share)
    db_session.flush()
    db_session.refresh(expired_share)
    with pytest.raises(AuthorizationError):
        perm_svc.validate_share_access(expired_share, require_download=True)

    revoked_share = Share(
        file_id=f.id,
        creator_id=owner.id,
        token_hash=hash_token("revoked-token-123"),
        permission_level=PermissionLevel.DOWNLOADER.value,
        is_revoked=True,
    )
    db_session.add(revoked_share)
    db_session.flush()
    db_session.refresh(revoked_share)
    with pytest.raises(AuthorizationError):
        perm_svc.validate_share_access(revoked_share, require_download=False)

    limited_share = Share(
        file_id=f.id,
        creator_id=owner.id,
        token_hash=hash_token("limited-token-123"),
        permission_level=PermissionLevel.DOWNLOADER.value,
        max_downloads=2,
        download_count=2,
    )
    db_session.add(limited_share)
    db_session.flush()
    db_session.refresh(limited_share)
    with pytest.raises(AuthorizationError):
        perm_svc.validate_share_access(limited_share, require_download=True)
