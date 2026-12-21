from app.core.constants import FileStatus, PermissionLevel, RoleName
from app.core.security import hash_password
from app.models.file import File
from app.models.permission import FilePermission
from app.models.role import Role
from app.models.user import User
from app.services.permission_service import PermissionService


def test_permission_hierarchy_and_admin_confidentiality(db_session) -> None:
    emp_role = db_session.query(Role).filter_by(name=RoleName.EMPLOYEE.value).one()
    admin_role = db_session.query(Role).filter_by(name=RoleName.ORGANIZATION_ADMIN.value).one()

    owner = User(
        full_name="Alice Owner",
        email="alice@perm.test",
        password_hash=hash_password("Pass#12345"),
        role_id=emp_role.id,
    )
    viewer = User(
        full_name="Bob Viewer",
        email="bob@perm.test",
        password_hash=hash_password("Pass#12345"),
        role_id=emp_role.id,
    )
    downloader = User(
        full_name="Carol Downloader",
        email="carol@perm.test",
        password_hash=hash_password("Pass#12345"),
        role_id=emp_role.id,
    )
    org_admin = User(
        full_name="Dave Admin",
        email="dave@perm.test",
        password_hash=hash_password("Pass#12345"),
        role_id=admin_role.id,
    )
    db_session.add_all([owner, viewer, downloader, org_admin])
    db_session.flush()

    f = File(
        owner_id=owner.id,
        original_filename="secret.pdf",
        stored_filename="uuid.enc",
        content_type="application/pdf",
        file_size=1024,
        category="Document",
        storage_provider="local",
        storage_object_key="tenants/1/files/1/v1/uuid.enc",
        status=FileStatus.AVAILABLE.value,
    )
    db_session.add(f)
    db_session.flush()

    db_session.add(
        FilePermission(
            file_id=f.id,
            user_id=viewer.id,
            permission_level=PermissionLevel.VIEWER.value,
            granted_by=owner.id,
        )
    )
    db_session.add(
        FilePermission(
            file_id=f.id,
            user_id=downloader.id,
            permission_level=PermissionLevel.DOWNLOADER.value,
            granted_by=owner.id,
        )
    )
    db_session.commit()

    perm_svc = PermissionService(db_session)

    # Owner has full control
    assert perm_svc.can_view_file(f, owner) is True
    assert perm_svc.can_download_file(f, owner) is True
    assert perm_svc.can_share_file(f, owner) is True
    assert perm_svc.can_delete_file(f, owner) is True

    # Viewer can view metadata, cannot download/share/delete
    assert perm_svc.can_view_file(f, viewer) is True
    assert perm_svc.can_download_file(f, viewer) is False
    assert perm_svc.can_share_file(f, viewer) is False

    # Downloader can view and download, cannot share/delete
    assert perm_svc.can_view_file(f, downloader) is True
    assert perm_svc.can_download_file(f, downloader) is True
    assert perm_svc.can_delete_file(f, downloader) is False

    # Organization Admin does NOT bypass file-level confidentiality
    assert perm_svc.can_view_file(f, org_admin) is False
    assert perm_svc.can_download_file(f, org_admin) is False
