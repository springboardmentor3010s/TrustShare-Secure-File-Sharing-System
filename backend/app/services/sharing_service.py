from datetime import datetime, timedelta, timezone
from tempfile import SpooledTemporaryFile

from sqlalchemy.orm import Session

from app.core.constants import PermissionLevel
from app.core.exceptions import AuthorizationError, ConflictError, ResourceNotFoundError, ValidationError
from app.core.security import generate_secure_share_token, hash_token
from app.models.file import File
from app.models.share import Share
from app.models.user import User
from app.repositories.file_repository import FileRepository
from app.repositories.permission_repository import PermissionRepository
from app.repositories.share_repository import ShareRepository
from app.repositories.user_repository import UserRepository
from app.schemas.share import (
    ShareAccessInfoResponse,
    ShareCreatedResponse,
    ShareCreateRequest,
    ShareResponse,
    ShareUpdateRequest,
)
from app.services.audit_service import AuditService
from app.services.file_service import FileService
from app.services.permission_service import PermissionService


class SharingService:
    def __init__(
        self,
        db: Session,
        file_service: FileService | None = None,
        audit_service: AuditService | None = None,
    ) -> None:
        self.db = db
        self.file_repo = FileRepository(db)
        self.user_repo = UserRepository(db)
        self.share_repo = ShareRepository(db)
        self.perm_repo = PermissionRepository(db)
        self.permission_service = PermissionService(db)
        self.file_service = file_service or FileService(db)
        self.audit = audit_service or AuditService()

    def _to_share_response(self, share: Share) -> ShareResponse:
        return ShareResponse(
            id=share.id,
            file_id=share.file_id,
            file_name=share.file.original_filename,
            file_size=share.file.file_size,
            file_content_type=share.file.content_type,
            file_category=share.file.category,
            creator_id=share.creator_id,
            creator_name=share.creator.full_name,
            creator_email=share.creator.email,
            recipient_id=share.recipient_id,
            recipient_name=share.recipient.full_name if share.recipient else None,
            recipient_email=share.recipient.email if share.recipient else None,
            is_link_share=share.token_hash is not None,
            permission_level=share.permission_level,
            expires_at=share.expires_at,
            max_downloads=share.max_downloads,
            download_count=share.download_count,
            is_revoked=share.is_revoked,
            revoked_at=share.revoked_at,
            created_at=share.created_at,
        )

    def create_share(self, current_user: User, payload: ShareCreateRequest) -> ShareCreatedResponse:
        file_obj = self.file_repo.get_by_id(payload.file_id)
        if not file_obj:
            raise ResourceNotFoundError("File not found.")
        if not self.permission_service.can_share_file(file_obj, current_user):
            raise AuthorizationError("Only the file owner can share this file.")

        expires_at = payload.expires_at
        if expires_at is not None:
            if expires_at.tzinfo is None:
                expires_at = expires_at.replace(tzinfo=timezone.utc)
            if expires_at <= datetime.now(timezone.utc):
                raise ValidationError("Expiration timestamp must be in the future.")
        elif payload.expires_in_hours is not None:
            expires_at = datetime.now(timezone.utc) + timedelta(hours=payload.expires_in_hours)

        recipient_id: str | None = None
        plaintext_token: str | None = None
        token_hash: str | None = None

        if payload.is_link_share:
            plaintext_token, token_hash = generate_secure_share_token()
        else:
            recipient = self.user_repo.get_by_email(str(payload.recipient_email).strip().lower())
            if not recipient:
                raise ResourceNotFoundError("Recipient user account not found.")
            if not recipient.is_active:
                raise ValidationError("Cannot share with an inactive user account.")
            if recipient.id == current_user.id:
                raise ConflictError("You already own this file.")
            recipient_id = recipient.id

            # Synchronize explicit FilePermission entry for recipient
            self.perm_repo.upsert_permission(
                file_id=file_obj.id,
                user_id=recipient.id,
                permission_level=payload.permission_level.value,
                granted_by=current_user.id,
            )

        share = Share(
            file_id=file_obj.id,
            creator_id=current_user.id,
            recipient_id=recipient_id,
            token_hash=token_hash,
            permission_level=payload.permission_level.value,
            expires_at=expires_at,
            max_downloads=payload.max_downloads,
        )
        self.share_repo.create(share)
        self.db.commit()

        loaded = self.share_repo.get_by_id(share.id) or share
        self.audit.log_event(
            action="SHARE_CREATED",
            actor_id=current_user.id,
            actor_email=current_user.email,
            resource_type="share",
            resource_id=loaded.id,
            details={
                "file_id": file_obj.id,
                "is_link_share": payload.is_link_share,
                "permission_level": payload.permission_level.value,
                "recipient_id": recipient_id,
            },
        )
        base = self._to_share_response(loaded)
        return ShareCreatedResponse(**base.model_dump(), share_token=plaintext_token)

    def list_shares(self, current_user: User, scope: str = "all") -> dict[str, list[ShareResponse]]:
        shared_by_me: list[ShareResponse] = []
        shared_with_me: list[ShareResponse] = []
        if scope in {"all", "by_me"}:
            shared_by_me = [
                self._to_share_response(s) for s in self.share_repo.list_shared_by_user(current_user.id)
            ]
        if scope in {"all", "with_me"}:
            shared_with_me = [
                self._to_share_response(s) for s in self.share_repo.list_shared_with_user(current_user.id)
            ]
        return {"shared_by_me": shared_by_me, "shared_with_me": shared_with_me}

    def get_share(self, current_user: User, share_id: str) -> ShareResponse:
        share = self.share_repo.get_by_id(share_id)
        if not share:
            raise ResourceNotFoundError("Share record not found.")
        if share.creator_id != current_user.id and share.recipient_id != current_user.id:
            raise AuthorizationError("You do not have permission to view this share.")
        return self._to_share_response(share)

    def update_share(self, current_user: User, share_id: str, payload: ShareUpdateRequest) -> ShareResponse:
        share = self.share_repo.get_by_id(share_id)
        if not share:
            raise ResourceNotFoundError("Share record not found.")
        if share.creator_id != current_user.id:
            raise AuthorizationError("Only the share creator can modify this share.")

        if payload.permission_level is not None:
            if payload.permission_level == PermissionLevel.OWNER:
                raise ValidationError("Cannot grant OWNER permission via share.")
            share.permission_level = payload.permission_level.value
            if share.recipient_id and not share.is_revoked:
                self.perm_repo.upsert_permission(
                    file_id=share.file_id,
                    user_id=share.recipient_id,
                    permission_level=payload.permission_level.value,
                    granted_by=current_user.id,
                )

        if payload.expires_at is not None:
            exp = payload.expires_at
            if exp.tzinfo is None:
                exp = exp.replace(tzinfo=timezone.utc)
            if exp <= datetime.now(timezone.utc):
                raise ValidationError("Expiration timestamp must be in the future.")
            share.expires_at = exp

        if payload.max_downloads is not None:
            share.max_downloads = payload.max_downloads

        if payload.is_revoked is not None:
            share.is_revoked = payload.is_revoked
            share.revoked_at = datetime.now(timezone.utc) if payload.is_revoked else None
            if payload.is_revoked and share.recipient_id:
                self.perm_repo.delete_permission(share.file_id, share.recipient_id)

        self.db.commit()
        refreshed = self.share_repo.get_by_id(share.id) or share
        return self._to_share_response(refreshed)

    def revoke_share(self, current_user: User, share_id: str) -> None:
        share = self.share_repo.get_by_id(share_id)
        if not share:
            raise ResourceNotFoundError("Share record not found.")
        if share.creator_id != current_user.id:
            raise AuthorizationError("Only the share creator can revoke this share.")

        share.is_revoked = True
        share.revoked_at = datetime.now(timezone.utc)
        if share.recipient_id:
            self.perm_repo.delete_permission(share.file_id, share.recipient_id)
        self.db.commit()

        self.audit.log_event(
            action="SHARE_REVOKED",
            actor_id=current_user.id,
            actor_email=current_user.email,
            resource_type="share",
            resource_id=share.id,
            details={"file_id": share.file_id},
        )

    def validate_link_token(self, token: str) -> ShareAccessInfoResponse:
        token_digest = hash_token(token)
        share = self.share_repo.get_by_token_hash(token_digest)
        if not share:
            raise ResourceNotFoundError("Invalid share link token.")
        self.permission_service.validate_share_access(share, require_download=False)

        remaining = (
            max(0, share.max_downloads - share.download_count)
            if share.max_downloads is not None
            else None
        )
        can_dl = (
            share.permission_level in {PermissionLevel.DOWNLOADER.value, PermissionLevel.EDITOR.value}
            and (remaining is None or remaining > 0)
        )
        return ShareAccessInfoResponse(
            share_id=share.id,
            file_id=share.file_id,
            file_name=share.file.original_filename,
            file_size=share.file.file_size,
            content_type=share.file.content_type,
            category=share.file.category,
            creator_name=share.creator.full_name,
            permission_level=share.permission_level,
            expires_at=share.expires_at,
            max_downloads=share.max_downloads,
            download_count=share.download_count,
            remaining_downloads=remaining,
            can_download=can_dl,
        )

    def download_via_link_token(self, token: str) -> tuple[File, SpooledTemporaryFile]:
        token_digest = hash_token(token)
        share = self.share_repo.get_by_token_hash(token_digest)
        if not share:
            raise ResourceNotFoundError("Invalid share link token.")

        self.permission_service.validate_share_access(share, require_download=True)

        # Atomic conditional increment guarantees concurrent requests cannot bypass max_downloads
        updated = self.share_repo.atomic_increment_download(share.id)
        if not updated:
            raise AuthorizationError("Share link has expired, been revoked, or reached its download limit.")
        self.db.commit()

        decrypted_stream = self.file_service.decrypt_file_content(share.file)
        self.audit.log_event(
            action="SHARE_LINK_DOWNLOADED",
            resource_type="share",
            resource_id=share.id,
            details={"file_id": share.file_id, "filename": share.file.original_filename},
        )
        return share.file, decrypted_stream
