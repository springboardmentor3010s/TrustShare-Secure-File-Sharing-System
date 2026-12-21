import math
import uuid
from tempfile import SpooledTemporaryFile

from fastapi import UploadFile
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.constants import FileStatus, PermissionLevel, RoleName
from app.core.exceptions import (
    AuthorizationError,
    QuotaExceededError,
    ResourceNotFoundError,
    ValidationError,
)
from app.models.encryption import EncryptionMetadata
from app.models.file import File
from app.models.file_version import FileVersion
from app.models.user import User
from app.repositories.file_repository import FileRepository
from app.repositories.folder_repository import FolderRepository
from app.repositories.permission_repository import PermissionRepository
from app.repositories.share_repository import ShareRepository
from app.repositories.user_repository import UserRepository
from app.schemas.common import PaginatedMeta, PaginatedResponse
from app.schemas.file import (
    DashboardMetricsResponse,
    EncryptionSummaryResponse,
    FileDetailResponse,
    FilePermissionItem,
    FilePermissionUpdateRequest,
    FileResponse,
    FileVersionResponse,
)
from app.services.audit_service import AuditService
from app.services.encryption_service import EncryptionService
from app.services.permission_service import PermissionService
from app.services.storage_service import StorageService
from app.utils.file_validation import validate_file_metadata_and_signature

SPOOLED_MEM_LIMIT = 4 * 1024 * 1024


class FileService:
    def __init__(
        self,
        db: Session,
        encryption_service: EncryptionService | None = None,
        storage_service: StorageService | None = None,
        audit_service: AuditService | None = None,
    ) -> None:
        self.db = db
        self.settings = get_settings()
        self.file_repo = FileRepository(db)
        self.folder_repo = FolderRepository(db)
        self.user_repo = UserRepository(db)
        self.perm_repo = PermissionRepository(db)
        self.share_repo = ShareRepository(db)
        self.permission_service = PermissionService(db)
        self.encryption_service = encryption_service or EncryptionService()
        self.storage_service = storage_service or StorageService()
        self.audit = audit_service or AuditService()

    def _to_file_response(self, file_obj: File, effective_perm: PermissionLevel) -> FileResponse:
        latest_enc = file_obj.encryption_metadata[0] if file_obj.encryption_metadata else None
        enc_summary = (
            EncryptionSummaryResponse(
                algorithm=latest_enc.algorithm,
                key_version=latest_enc.key_version,
                format_version=latest_enc.format_version,
                total_chunks=latest_enc.total_chunks,
                plaintext_sha256=latest_enc.plaintext_sha256,
                created_at=latest_enc.created_at,
            )
            if latest_enc
            else None
        )
        return FileResponse(
            id=file_obj.id,
            owner_id=file_obj.owner_id,
            owner_name=file_obj.owner.full_name if file_obj.owner else None,
            owner_email=file_obj.owner.email if file_obj.owner else None,
            folder_id=file_obj.folder_id,
            folder_name=file_obj.folder.name if file_obj.folder else None,
            original_filename=file_obj.original_filename,
            content_type=file_obj.content_type,
            file_size=file_obj.file_size,
            category=file_obj.category,
            storage_provider=file_obj.storage_provider,
            status=file_obj.status,
            current_version=file_obj.current_version,
            effective_permission=effective_perm.value,
            encryption=enc_summary,
            created_at=file_obj.created_at,
            updated_at=file_obj.updated_at,
        )

    async def _read_and_validate_upload(
        self, upload: UploadFile
    ) -> tuple[SpooledTemporaryFile, str, str, object, int]:
        temp_plain = SpooledTemporaryFile(max_size=SPOOLED_MEM_LIMIT, mode="w+b")
        total_size = 0
        header_bytes = b""
        try:
            while chunk := await upload.read(1024 * 1024):
                total_size += len(chunk)
                if total_size > self.settings.MAX_UPLOAD_SIZE_BYTES:
                    max_mb = self.settings.MAX_UPLOAD_SIZE_BYTES // (1024 * 1024)
                    raise ValidationError(f"File exceeds maximum allowed size of {max_mb} MB.")
                if len(header_bytes) < 64:
                    header_bytes += chunk[: 64 - len(header_bytes)]
                temp_plain.write(chunk)

            temp_plain.seek(0)
            safe_filename, resolved_mime, category = validate_file_metadata_and_signature(
                filename=upload.filename or "",
                content_type=upload.content_type,
                header_bytes=header_bytes,
                total_size=total_size,
                max_upload_bytes=self.settings.MAX_UPLOAD_SIZE_BYTES,
            )
            return temp_plain, safe_filename, resolved_mime, category, total_size
        except Exception:
            temp_plain.close()
            raise

    def _persist_encrypted_version(
        self,
        file_id: str,
        version_number: int,
        object_key: str,
        resolved_mime: str,
        uploaded_by: str,
        artifact,
    ) -> EncryptionMetadata:
        enc_meta = EncryptionMetadata(
            file_id=file_id,
            version_number=version_number,
            algorithm=artifact.algorithm,
            nonce=artifact.base_nonce,
            wrapped_encryption_key=artifact.wrapped_dek,
            key_version=artifact.key_version,
            format_version=artifact.format_version,
            chunk_size=artifact.chunk_size,
            total_chunks=artifact.total_chunks,
            authentication_tag=artifact.last_chunk_tag,
            plaintext_sha256=artifact.plaintext_sha256,
        )
        self.file_repo.create_encryption_metadata(enc_meta)

        file_version = FileVersion(
            file_id=file_id,
            version_number=version_number,
            storage_object_key=object_key,
            file_size=artifact.plaintext_size,
            content_type=resolved_mime,
            encryption_metadata_id=enc_meta.id,
            uploaded_by=uploaded_by,
        )
        self.file_repo.create_file_version(file_version)
        return enc_meta

    async def upload_file(
        self,
        current_user: User,
        upload: UploadFile,
        folder_id: str | None = None,
    ) -> FileResponse:
        # Guest role cannot upload new root assets
        if current_user.role.name == RoleName.GUEST.value:
            raise AuthorizationError("Guest accounts do not have permission to upload files.")

        if folder_id:
            folder = self.folder_repo.get_by_id(folder_id)
            if not folder:
                raise ResourceNotFoundError("Target folder not found.")
            if folder.owner_id != current_user.id:
                raise AuthorizationError("You cannot upload files into another user's folder.")

        temp_plain, safe_filename, resolved_mime, category, total_size = (
            await self._read_and_validate_upload(upload)
        )
        object_key: str | None = None

        try:
            # Enforce per-user storage quota
            used_bytes = self.user_repo.get_storage_used(current_user.id)
            if used_bytes + total_size > current_user.storage_quota_bytes:
                raise QuotaExceededError("Upload exceeds your available storage quota.")

            file_id = str(uuid.uuid4())
            stored_filename = f"{uuid.uuid4().hex}.enc"
            object_key = f"tenants/{current_user.id}/files/{file_id}/v1/{stored_filename}"

            # Server-side AES-256-GCM envelope encryption (bounded memory)
            artifact = self.encryption_service.encrypt_file(
                plaintext_stream=temp_plain,
                file_id=file_id,
                chunk_size=self.settings.ENCRYPTION_CHUNK_SIZE_BYTES,
            )
            try:
                # Upload ONLY ciphertext to private cloud/object storage
                self.storage_service.upload_encrypted_file(
                    object_key=object_key,
                    data_stream=artifact.ciphertext_stream,
                    content_length=artifact.ciphertext_size,
                )
            finally:
                artifact.ciphertext_stream.close()

            # Transactionally persist file, encryption metadata, and initial version
            file_record = File(
                id=file_id,
                owner_id=current_user.id,
                folder_id=folder_id,
                original_filename=safe_filename,
                stored_filename=stored_filename,
                content_type=resolved_mime,
                file_size=artifact.plaintext_size,
                category=category.value,
                storage_provider=self.storage_service.provider_name,
                storage_object_key=object_key,
                status=FileStatus.AVAILABLE.value,
                current_version=1,
            )
            self.file_repo.create_file(file_record)
            self._persist_encrypted_version(
                file_id=file_id,
                version_number=1,
                object_key=object_key,
                resolved_mime=resolved_mime,
                uploaded_by=current_user.id,
                artifact=artifact,
            )

            self.db.commit()
            loaded = self.file_repo.get_by_id(file_id) or file_record

            self.audit.log_event(
                action="FILE_UPLOADED",
                actor_id=current_user.id,
                actor_email=current_user.email,
                resource_type="file",
                resource_id=file_id,
                details={
                    "filename": safe_filename,
                    "size_bytes": artifact.plaintext_size,
                    "algorithm": artifact.algorithm,
                    "storage_provider": self.storage_service.provider_name,
                },
            )
            return self._to_file_response(loaded, PermissionLevel.OWNER)
        except Exception:
            self.db.rollback()
            # Clean up orphaned cloud object if DB persistence failed
            if object_key:
                try:
                    self.storage_service.delete_file(object_key)
                except Exception:
                    pass
            raise
        finally:
            temp_plain.close()

    async def upload_new_version(
        self,
        current_user: User,
        file_id: str,
        upload: UploadFile,
    ) -> FileDetailResponse:
        file_obj = self.file_repo.get_by_id(file_id)
        if not file_obj:
            raise ResourceNotFoundError("File not found.")
        if not self.permission_service.can_edit_file(file_obj, current_user):
            self.audit.log_event(
                action="ACCESS_DENIED",
                actor_id=current_user.id,
                actor_email=current_user.email,
                resource_type="file",
                resource_id=file_id,
                outcome="FAILURE",
                details={"operation": "upload_version"},
            )
            raise AuthorizationError("You do not have permission to upload a new version of this file.")

        temp_plain, safe_filename, resolved_mime, category, total_size = (
            await self._read_and_validate_upload(upload)
        )
        object_key: str | None = None

        try:
            owner = file_obj.owner or self.user_repo.get_by_id(file_obj.owner_id)
            if owner:
                used_bytes = self.user_repo.get_storage_used(owner.id)
                delta = max(0, total_size - file_obj.file_size)
                if used_bytes + delta > owner.storage_quota_bytes:
                    raise QuotaExceededError("New version exceeds the owner's available storage quota.")

            next_version = file_obj.current_version + 1
            stored_filename = f"{uuid.uuid4().hex}.enc"
            object_key = f"tenants/{file_obj.owner_id}/files/{file_obj.id}/v{next_version}/{stored_filename}"

            artifact = self.encryption_service.encrypt_file(
                plaintext_stream=temp_plain,
                file_id=file_obj.id,
                chunk_size=self.settings.ENCRYPTION_CHUNK_SIZE_BYTES,
            )
            try:
                self.storage_service.upload_encrypted_file(
                    object_key=object_key,
                    data_stream=artifact.ciphertext_stream,
                    content_length=artifact.ciphertext_size,
                )
            finally:
                artifact.ciphertext_stream.close()

            file_obj.current_version = next_version
            file_obj.stored_filename = stored_filename
            file_obj.content_type = resolved_mime
            file_obj.file_size = artifact.plaintext_size
            file_obj.category = category.value
            file_obj.storage_provider = self.storage_service.provider_name
            file_obj.storage_object_key = object_key

            self._persist_encrypted_version(
                file_id=file_obj.id,
                version_number=next_version,
                object_key=object_key,
                resolved_mime=resolved_mime,
                uploaded_by=current_user.id,
                artifact=artifact,
            )

            self.db.commit()
            self.db.expire_all()

            self.audit.log_event(
                action="FILE_VERSION_UPLOADED",
                actor_id=current_user.id,
                actor_email=current_user.email,
                resource_type="file",
                resource_id=file_obj.id,
                details={
                    "filename": safe_filename,
                    "version_number": next_version,
                    "size_bytes": artifact.plaintext_size,
                    "storage_provider": self.storage_service.provider_name,
                },
            )
            return self.get_file_details(current_user, file_obj.id)
        except Exception:
            self.db.rollback()
            if object_key:
                try:
                    self.storage_service.delete_file(object_key)
                except Exception:
                    pass
            raise
        finally:
            temp_plain.close()

    def list_files(
        self,
        current_user: User,
        folder_id: str | None = None,
        filter_by_folder: bool = False,
        search: str | None = None,
        category: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> PaginatedResponse[FileResponse]:
        skip = (page - 1) * page_size
        files, total = self.file_repo.list_user_files(
            owner_id=current_user.id,
            folder_id=folder_id,
            filter_by_folder=filter_by_folder,
            search=search,
            category=category,
            skip=skip,
            limit=page_size,
        )
        items = [self._to_file_response(f, PermissionLevel.OWNER) for f in files]
        total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1
        return PaginatedResponse[FileResponse](
            items=items,
            meta=PaginatedMeta(page=page, page_size=page_size, total=total, total_pages=total_pages),
        )

    def get_file_details(self, current_user: User, file_id: str) -> FileDetailResponse:
        file_obj = self.file_repo.get_by_id(file_id)
        if not file_obj:
            raise ResourceNotFoundError("File not found.")
        effective = self.permission_service.get_effective_permission(file_obj, current_user)
        if effective is None:
            self.audit.log_event(
                action="ACCESS_DENIED",
                actor_id=current_user.id,
                actor_email=current_user.email,
                resource_type="file",
                resource_id=file_id,
                outcome="FAILURE",
                details={"operation": "view_details"},
            )
            raise AuthorizationError("You do not have permission to view this file.")

        base = self._to_file_response(file_obj, effective)
        versions = [FileVersionResponse.model_validate(v) for v in file_obj.versions]
        permissions: list[FilePermissionItem] = []
        if effective == PermissionLevel.OWNER:
            for perm in self.perm_repo.list_for_file(file_obj.id):
                permissions.append(
                    FilePermissionItem(
                        id=perm.id,
                        file_id=perm.file_id,
                        user_id=perm.user_id,
                        user_name=perm.user.full_name,
                        user_email=perm.user.email,
                        permission_level=perm.permission_level,
                        granted_by=perm.granted_by,
                        created_at=perm.created_at,
                        updated_at=perm.updated_at,
                    )
                )

        return FileDetailResponse(
            **base.model_dump(),
            versions=versions,
            permissions=permissions,
        )

    def _authorize_and_consume_download(self, current_user: User, file_obj: File) -> None:
        if not self.permission_service.can_download_file(file_obj, current_user):
            self.audit.log_event(
                action="ACCESS_DENIED",
                actor_id=current_user.id,
                actor_email=current_user.email,
                resource_type="file",
                resource_id=file_obj.id,
                outcome="FAILURE",
                details={"operation": "download"},
            )
            raise AuthorizationError("You do not have permission to download this file.")

        # If accessing via a user-to-user share with max_downloads, enforce atomically
        if not self.permission_service.check_file_ownership(file_obj, current_user):
            user_share = self.share_repo.get_active_user_share(file_obj.id, current_user.id)
            if user_share and user_share.max_downloads is not None:
                if not self.share_repo.atomic_increment_download(user_share.id):
                    raise AuthorizationError("Maximum download limit reached for this share.")
                self.db.commit()

    def decrypt_and_prepare_download(
        self, current_user: User, file_id: str
    ) -> tuple[File, SpooledTemporaryFile]:
        file_obj = self.file_repo.get_by_id(file_id)
        if not file_obj:
            raise ResourceNotFoundError("File not found.")

        self._authorize_and_consume_download(current_user, file_obj)
        decrypted_stream = self.decrypt_file_content(file_obj)
        self.audit.log_event(
            action="FILE_DOWNLOADED",
            actor_id=current_user.id,
            actor_email=current_user.email,
            resource_type="file",
            resource_id=file_obj.id,
            details={"filename": file_obj.original_filename, "version_number": file_obj.current_version},
        )
        return file_obj, decrypted_stream

    def decrypt_and_prepare_version_download(
        self, current_user: User, file_id: str, version_number: int
    ) -> tuple[File, FileVersion, SpooledTemporaryFile]:
        file_obj = self.file_repo.get_by_id(file_id)
        if not file_obj:
            raise ResourceNotFoundError("File not found.")

        self._authorize_and_consume_download(current_user, file_obj)
        version = self.file_repo.get_file_version(file_obj.id, version_number)
        if not version:
            raise ResourceNotFoundError(f"File version {version_number} not found.")

        decrypted_stream = self.decrypt_file_content(file_obj, version_number=version_number)
        self.audit.log_event(
            action="FILE_DOWNLOADED",
            actor_id=current_user.id,
            actor_email=current_user.email,
            resource_type="file",
            resource_id=file_obj.id,
            details={"filename": file_obj.original_filename, "version_number": version_number},
        )
        return file_obj, version, decrypted_stream

    def decrypt_file_content(
        self, file_obj: File, version_number: int | None = None
    ) -> SpooledTemporaryFile:
        target_version = version_number if version_number is not None else file_obj.current_version
        enc_meta = self.file_repo.get_encryption_metadata(file_obj.id, target_version)
        if not enc_meta:
            raise ResourceNotFoundError("Encryption metadata missing for this file.")

        object_key = file_obj.storage_object_key
        if version_number is not None:
            ver = self.file_repo.get_file_version(file_obj.id, target_version)
            if not ver:
                raise ResourceNotFoundError(f"File version {target_version} not found.")
            object_key = ver.storage_object_key

        encrypted_stream = self.storage_service.download_encrypted_file(object_key)
        try:
            return self.encryption_service.decrypt_file(
                encrypted_stream=encrypted_stream,
                file_id=file_obj.id,
                wrapped_dek=enc_meta.wrapped_encryption_key,
                base_nonce=enc_meta.nonce,
                key_version=enc_meta.key_version,
                expected_total_chunks=enc_meta.total_chunks,
                expected_plaintext_sha256=enc_meta.plaintext_sha256,
            )
        finally:
            encrypted_stream.close()

    def delete_file(self, current_user: User, file_id: str) -> None:
        file_obj = self.file_repo.get_by_id(file_id)
        if not file_obj:
            raise ResourceNotFoundError("File not found.")
        if not self.permission_service.can_delete_file(file_obj, current_user):
            raise AuthorizationError("Only the file owner can delete this file.")

        object_keys = {file_obj.storage_object_key} | {v.storage_object_key for v in file_obj.versions}
        file_obj.status = FileStatus.DELETED.value

        # Revoke all active shares associated with this file
        for share in file_obj.shares:
            share.is_revoked = True

        self.db.commit()

        for key in object_keys:
            try:
                self.storage_service.delete_file(key)
            except Exception:
                pass

        self.audit.log_event(
            action="FILE_DELETED",
            actor_id=current_user.id,
            actor_email=current_user.email,
            resource_type="file",
            resource_id=file_obj.id,
            details={"filename": file_obj.original_filename},
        )

    def update_user_permission(
        self,
        current_user: User,
        file_id: str,
        target_user_id: str,
        payload: FilePermissionUpdateRequest,
    ) -> FilePermissionItem:
        if payload.permission_level == PermissionLevel.OWNER:
            raise ValidationError("Ownership cannot be transferred via permissions.")

        file_obj = self.file_repo.get_by_id(file_id)
        if not file_obj:
            raise ResourceNotFoundError("File not found.")
        if not self.permission_service.can_update_permission(file_obj, current_user):
            raise AuthorizationError("Only the file owner can modify file permissions.")
        if target_user_id == file_obj.owner_id:
            raise ValidationError("Cannot override owner permissions.")

        target_user = self.user_repo.get_by_id(target_user_id)
        if not target_user:
            raise ResourceNotFoundError("Target user not found.")

        perm = self.perm_repo.upsert_permission(
            file_id=file_obj.id,
            user_id=target_user.id,
            permission_level=payload.permission_level.value,
            granted_by=current_user.id,
        )
        self.db.commit()
        return FilePermissionItem(
            id=perm.id,
            file_id=perm.file_id,
            user_id=perm.user_id,
            user_name=target_user.full_name,
            user_email=target_user.email,
            permission_level=perm.permission_level,
            granted_by=perm.granted_by,
            created_at=perm.created_at,
            updated_at=perm.updated_at,
        )

    def get_dashboard_metrics(self, current_user: User) -> DashboardMetricsResponse:
        total_files = self.file_repo.count_available_by_owner(current_user.id)
        total_folders = self.folder_repo.count_by_owner(current_user.id)
        storage_used = self.user_repo.get_storage_used(current_user.id)
        quota = current_user.storage_quota_bytes
        available = max(0, quota - storage_used)

        recent, _ = self.file_repo.list_user_files(owner_id=current_user.id, skip=0, limit=5)
        recent_responses = [self._to_file_response(f, PermissionLevel.OWNER) for f in recent]
        recent_activity = self.audit.get_user_recent_activity(actor_id=current_user.id, limit=8)

        return DashboardMetricsResponse(
            total_files=total_files,
            total_folders=total_folders,
            storage_used_bytes=storage_used,
            storage_quota_bytes=quota,
            available_quota_bytes=available,
            shared_by_me_count=self.share_repo.count_shared_by_user(current_user.id),
            shared_with_me_count=self.share_repo.count_shared_with_user(current_user.id),
            encrypted_files_count=total_files,
            recent_files=recent_responses,
            recent_activity=recent_activity,
        )
