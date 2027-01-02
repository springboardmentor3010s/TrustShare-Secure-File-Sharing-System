import asyncio
from io import BytesIO
import json
import unittest
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from fastapi import BackgroundTasks, HTTPException, UploadFile
from fastapi.responses import Response
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from main import app
import routers.files as file_routes
import routers.sharing as sharing_routes
from access_control import as_utc, utc_now
from database import Base
from encryption import current_encryption_version, encrypt_file
from models import (
    FileModel,
    FileShareGrant,
    FileShareLink,
    FileVersion,
    ShareLinkDownloadLimit,
    User,
)
from schemas import FileShareLinkCreate, UserFileShareCreate


class FileSharingTests(unittest.TestCase):
    def setUp(self):
        self.upload_dir = TemporaryDirectory()
        self.previous_upload_dir = file_routes.UPLOAD_DIR
        file_routes.UPLOAD_DIR = self.upload_dir.name

        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool
        )
        Base.metadata.create_all(self.engine)
        self.session_factory = sessionmaker(bind=self.engine)
        self.db = self.session_factory()

        self.owner = User(
            id=1,
            email="owner@example.com",
            hashed_password="unused",
            role="user"
        )
        self.recipient = User(
            id=2,
            email="recipient@example.com",
            hashed_password="unused",
            role="user"
        )
        self.stranger = User(
            id=3,
            email="stranger@example.com",
            hashed_password="unused",
            role="user"
        )
        self.db.add_all([self.owner, self.recipient, self.stranger])

        self.file_id = 401
        self.plaintext = b"authorized shared download"
        self.encrypted_contents, wrapped_key = encrypt_file(
            self.plaintext,
            self.file_id,
            self.owner.id
        )
        self.path = Path(self.upload_dir.name) / "shared-file.enc"
        self.path.write_bytes(self.encrypted_contents)
        self.db.add(FileModel(
            id=self.file_id,
            filename="shared-file.txt",
            file_path=str(self.path),
            owner_id=self.owner.id,
            wrapped_key=wrapped_key,
            encryption_version=current_encryption_version()
        ))
        self.db.commit()
        self.db.refresh(self.owner)
        self.db.refresh(self.recipient)
        self.db.refresh(self.stranger)

    def tearDown(self):
        self.db.close()
        Base.metadata.drop_all(self.engine)
        self.engine.dispose()
        file_routes.UPLOAD_DIR = self.previous_upload_dir
        self.upload_dir.cleanup()

    def test_s3_backed_file_download_uses_encrypted_storage(self):
        db_file = self.db.query(FileModel).filter_by(id=self.file_id).one()
        db_file.file_path = f"users/{self.owner.id}/files/shared-file.enc"

        with patch.object(
            file_routes,
            "download_encrypted_file",
            return_value=self.encrypted_contents
        ) as download, patch.object(
            file_routes,
            "encrypted_file_exists",
            return_value=True
        ) as exists:
            response = file_routes.download_db_file(db_file)

        self.assertEqual(response.body, self.plaintext)
        download.assert_called_once_with(db_file.file_path)
        exists.assert_called_once_with(db_file.file_path)

    def test_s3_file_availability_and_startup_validation(self):
        db_file = self.db.query(FileModel).filter_by(id=self.file_id).one()
        db_file.file_path = f"users/{self.owner.id}/files/shared-file.enc"
        self.path.unlink()

        with patch.object(
            file_routes,
            "encrypted_file_exists",
            return_value=True
        ) as exists:
            self.assertTrue(file_routes.is_stored_file_available(db_file.file_path))
            file_routes.migrate_legacy_files(self.db)

        self.assertEqual(exists.call_count, 2)

    def test_public_download_route_does_not_require_authentication(self):
        async def make_request():
            messages = []

            async def receive():
                return {
                    "type": "http.request",
                    "body": b"",
                    "more_body": False
                }

            async def send(message):
                messages.append(message)

            await app(
                {
                    "type": "http",
                    "asgi": {"version": "3.0", "spec_version": "2.3"},
                    "http_version": "1.1",
                    "method": "GET",
                    "scheme": "http",
                    "path": "/files/shared/download",
                    "raw_path": b"/files/shared/download",
                    "query_string": b"",
                    "headers": [],
                    "server": ("testserver", 80),
                    "client": ("testclient", 123),
                    "root_path": "",
                    "state": {},
                },
                receive,
                send
            )
            return next(
                message["status"]
                for message in messages
                if message["type"] == "http.response.start"
            )

        self.assertEqual(asyncio.run(make_request()), 404)

    def test_user_grants_and_expiring_links_control_decryption(self):
        created_grant = sharing_routes.create_user_share(
            self.file_id,
            UserFileShareCreate(
                email=self.recipient.email,
                permission="download_and_reshare",
                expires_in_hours=24
            ),
            self.db,
            self.owner
        )
        grant = self.db.query(FileShareGrant).filter_by(
            id=created_grant["grant_id"]
        ).one()

        self.assertTrue(file_routes.get_my_files(self.db, self.recipient)[0]["can_reshare"])
        self.assertEqual(
            file_routes.download_file(self.file_id, self.db, self.recipient).body,
            self.plaintext
        )
        with self.assertRaises(HTTPException) as unauthorized:
            file_routes.download_file(self.file_id, self.db, self.stranger)
        self.assertEqual(unauthorized.exception.status_code, 404)

        sharing_routes.create_user_share(
            self.file_id,
            UserFileShareCreate(
                email=self.stranger.email,
                permission="download",
                expires_in_hours=24
            ),
            self.db,
            self.owner
        )
        with self.assertRaises(HTTPException) as no_reshare:
            sharing_routes.create_share_link(
                self.file_id,
                FileShareLinkCreate(expires_in_hours=24),
                self.db,
                self.stranger
            )
        self.assertEqual(no_reshare.exception.status_code, 404)

        created_link = sharing_routes.create_share_link(
            self.file_id,
            FileShareLinkCreate(expires_in_hours=720),
            self.db,
            self.recipient
        )
        link = self.db.query(FileShareLink).filter_by(
            id=created_link["link_id"]
        ).one()
        self.assertLessEqual(
            as_utc(link.expires_at),
            as_utc(grant.expires_at)
        )
        self.assertNotEqual(link.token_hash, created_link["token"])
        self.assertEqual(
            json.loads(
                sharing_routes.get_shared_link_details(
                    self.db,
                    created_link["token"]
                ).body
            )["filename"],
            "shared-file.txt"
        )
        self.assertEqual(
            sharing_routes.download_shared_file(
                self.db,
                created_link["token"]
            ).body,
            self.plaintext
        )

        sharing_routes.revoke_user_share(
            self.file_id,
            grant.id,
            self.db,
            self.owner
        )
        with self.assertRaises(HTTPException) as revoked:
            sharing_routes.get_shared_link_details(self.db, created_link["token"])
        self.assertEqual(revoked.exception.status_code, 404)
        with self.assertRaises(HTTPException) as revoked_grant:
            file_routes.download_file(self.file_id, self.db, self.recipient)
        self.assertEqual(revoked_grant.exception.status_code, 404)

    def test_owner_can_revoke_direct_links_and_expired_links_are_rejected(self):
        created_link = sharing_routes.create_share_link(
            self.file_id,
            FileShareLinkCreate(expires_in_hours=24),
            self.db,
            self.owner
        )
        sharing_routes.revoke_share_link(
            self.file_id,
            created_link["link_id"],
            self.db,
            self.owner
        )
        with self.assertRaises(HTTPException) as revoked:
            sharing_routes.get_shared_link_details(self.db, created_link["token"])
        self.assertEqual(revoked.exception.status_code, 404)

        expired_link = sharing_routes.create_share_link(
            self.file_id,
            FileShareLinkCreate(expires_in_hours=24),
            self.db,
            self.owner
        )
        link = self.db.query(FileShareLink).filter_by(
            id=expired_link["link_id"]
        ).one()
        link.expires_at = utc_now() - timedelta(seconds=1)
        self.db.commit()
        with self.assertRaises(HTTPException) as expired:
            sharing_routes.get_shared_link_details(self.db, expired_link["token"])
        self.assertEqual(expired.exception.status_code, 410)

    def test_authenticated_shared_download_sends_notification_event(self):
        self.db.add(FileShareGrant(
            file_id=self.file_id,
            owner_id=self.owner.id,
            recipient_id=self.recipient.id,
            permission="download",
            expires_at=utc_now() + timedelta(days=1),
        ))
        self.db.commit()

        with patch.object(
            file_routes,
            "download_db_file",
            return_value=Response(content=self.plaintext),
        ), patch.object(file_routes, "record_audit_event"), patch.object(
            file_routes,
            "notify_file_download",
        ) as notify_download:
            response = file_routes.download_file(
                self.file_id,
                self.db,
                self.recipient,
                background_tasks=BackgroundTasks(),
            )

        self.assertEqual(response.body, self.plaintext)
        notify_download.assert_called_once()
        self.assertEqual(notify_download.call_args.kwargs["owner_email"], self.owner.email)
        self.assertEqual(
            notify_download.call_args.kwargs["downloader_email"],
            self.recipient.email,
        )

    def test_share_link_download_limit_is_enforced(self):
        created_link = sharing_routes.create_share_link(
            self.file_id,
            FileShareLinkCreate(expires_in_hours=24, max_downloads=1),
            self.db,
            self.owner,
        )
        with patch.object(
            sharing_routes,
            "download_db_file",
            return_value=Response(content=b"downloaded"),
        ), patch.object(sharing_routes, "notify_user"), patch.object(
            sharing_routes, "record_audit_event"
        ):
            response = sharing_routes.download_shared_file(
                self.db,
                created_link["token"],
            )
            self.assertEqual(response.body, b"downloaded")
            with self.assertRaises(HTTPException) as limited:
                sharing_routes.download_shared_file(
                    self.db,
                    created_link["token"],
                )

        self.assertEqual(limited.exception.status_code, 410)

    def test_file_versions_can_be_uploaded_and_restored(self):
        upload = UploadFile(
            filename="updated.txt",
            file=BytesIO(b"new encrypted version"),
        )
        with patch.object(file_routes, "is_stored_file_available", return_value=True), patch.object(
            file_routes,
            "encrypt_file",
            return_value=(b"encrypted-new", b"wrapped-new"),
        ), patch.object(
            file_routes,
            "current_encryption_version",
            return_value="aes-256-gcm-v1:test",
        ), patch.object(
            file_routes,
            "generate_s3_object_key",
            return_value="users/1/files/version-2.enc",
        ), patch.object(file_routes, "upload_encrypted_file"), patch.object(
            file_routes, "record_audit_event"
        ):
            result = file_routes.upload_file_version(
                self.file_id,
                upload,
                self.db,
                self.owner,
            )

        self.assertEqual(result["version_number"], 2)
        history = self.db.query(FileVersion).filter_by(file_id=self.file_id).one()
        self.assertEqual(history.version_number, 1)

        with patch.object(file_routes, "is_stored_file_available", return_value=True), patch.object(
            file_routes, "record_audit_event"
        ):
            restored = file_routes.restore_file_version(
                self.file_id,
                1,
                self.db,
                self.owner,
            )

        current_file = self.db.query(FileModel).filter_by(id=self.file_id).one()
        self.assertEqual(restored["current_version"], 3)
        self.assertEqual(current_file.file_path, str(self.path))
        self.assertEqual(
            len(self.db.query(FileVersion).filter_by(file_id=self.file_id).all()),
            2,
        )

    def test_owner_can_delete_file_and_all_related_storage_and_shares(self):
        created_grant = sharing_routes.create_user_share(
            self.file_id,
            UserFileShareCreate(
                email=self.recipient.email,
                permission="download",
                expires_in_hours=24,
            ),
            self.db,
            self.owner,
        )
        created_link = sharing_routes.create_share_link(
            self.file_id,
            FileShareLinkCreate(expires_in_hours=24, max_downloads=2),
            self.db,
            self.owner,
        )
        previous_version_path = Path(self.upload_dir.name) / "previous-version.enc"
        previous_version_path.write_bytes(b"previous encrypted version")
        self.db.add(FileVersion(
            file_id=self.file_id,
            version_number=1,
            file_path=str(previous_version_path),
            wrapped_key=b"wrapped-key",
            encryption_version="aes-256-gcm-v1:test",
            size_bytes=10,
        ))
        self.db.commit()

        with patch.object(file_routes, "record_audit_event"):
            response = file_routes.delete_file(
                self.file_id,
                self.db,
                self.owner,
            )

        self.assertEqual(response.status_code, 204)
        self.assertFalse(self.path.exists())
        self.assertFalse(previous_version_path.exists())
        self.assertIsNone(self.db.query(FileModel).filter_by(id=self.file_id).first())
        self.assertIsNone(
            self.db.query(FileShareGrant).filter_by(
                id=created_grant["grant_id"]
            ).first()
        )
        self.assertIsNone(
            self.db.query(FileShareLink).filter_by(
                id=created_link["link_id"]
            ).first()
        )
        self.assertIsNone(
            self.db.query(ShareLinkDownloadLimit).filter_by(
                link_id=created_link["link_id"]
            ).first()
        )
        self.assertEqual(
            self.db.query(FileVersion).filter_by(file_id=self.file_id).count(),
            0,
        )

    def test_only_file_owner_can_delete_file(self):
        with self.assertRaises(HTTPException) as unauthorized:
            file_routes.delete_file(
                self.file_id,
                self.db,
                self.stranger,
            )

        self.assertEqual(unauthorized.exception.status_code, 404)
        self.assertTrue(self.path.exists())
        self.assertIsNotNone(
            self.db.query(FileModel).filter_by(id=self.file_id).first()
        )

    def test_share_creation_rejects_files_outside_managed_storage(self):
        file_record = self.db.query(FileModel).filter_by(id=self.file_id).one()
        with TemporaryDirectory() as outside_dir:
            outside_file = Path(outside_dir) / "outside.enc"
            outside_file.write_bytes(b"encrypted file outside managed storage")
            file_record.file_path = str(outside_file)
            self.db.commit()

            with self.assertRaises(HTTPException) as unavailable:
                sharing_routes.create_share_link(
                    self.file_id,
                    FileShareLinkCreate(expires_in_hours=24),
                    self.db,
                    self.owner
                )
            self.assertEqual(unavailable.exception.status_code, 409)


if __name__ == "__main__":
    unittest.main()
