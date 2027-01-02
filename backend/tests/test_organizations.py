import hashlib
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from fastapi import BackgroundTasks, HTTPException
from fastapi.responses import Response
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import routers.organizations as organization_routes
from database import Base
from models import (
    Organization,
    OrganizationFolder,
    OrganizationFolderTeam,
    OrganizationInvitation,
    FileModel,
    OrganizationMember,
    Team,
    TeamFileShare,
    TeamMember,
    User,
)
from schemas import (
    OrganizationInvitationAccept,
    TeamMemberCreate,
    TeamShareCreate,
    TeamSharePermissionUpdate,
)


class OrganizationAccessTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.db = sessionmaker(bind=self.engine)()

        self.owner = User(
            id=1,
            email="owner@example.com",
            hashed_password="unused",
            role="organization",
            is_active=True,
        )
        self.team_lead = User(
            id=2,
            email="lead@example.com",
            hashed_password="unused",
            role="user",
            is_active=True,
        )
        self.member = User(
            id=3,
            email="member@example.com",
            hashed_password="unused",
            role="user",
            is_active=True,
        )
        self.organization = Organization(
            id=10,
            name="Example Org",
            owner_id=self.owner.id,
        )
        self.team = Team(
            id=20,
            organization_id=self.organization.id,
            name="Engineering",
        )
        self.db.add_all([
            self.owner,
            self.team_lead,
            self.member,
            self.organization,
            self.team,
            OrganizationMember(
                organization_id=self.organization.id,
                user_id=self.team_lead.id,
                role="member",
            ),
            OrganizationMember(
                organization_id=self.organization.id,
                user_id=self.member.id,
                role="member",
            ),
            TeamMember(
                team_id=self.team.id,
                user_id=self.team_lead.id,
                role="lead",
            ),
        ])
        self.db.commit()

    def tearDown(self):
        self.db.close()
        Base.metadata.drop_all(self.engine)
        self.engine.dispose()

    def test_team_lead_cannot_assign_a_second_team_lead(self):
        with self.assertRaises(HTTPException) as error:
            organization_routes.add_team_member(
                self.organization.id,
                self.team.id,
                TeamMemberCreate(email=self.member.email, role="lead"),
                self.db,
                self.team_lead,
            )

        self.assertEqual(error.exception.status_code, 403)
        self.assertIsNone(
            self.db.query(TeamMember).filter(
                TeamMember.team_id == self.team.id,
                TeamMember.user_id == self.member.id,
            ).first()
        )

    def test_team_lead_can_add_a_regular_team_member(self):
        with patch.object(organization_routes, "_record_org_activity"):
            result = organization_routes.add_team_member(
                self.organization.id,
                self.team.id,
                TeamMemberCreate(email=self.member.email, role="member"),
                self.db,
                self.team_lead,
            )

        self.assertEqual(result["role"], "member")
        self.assertEqual(
            self.db.query(TeamMember).filter(
                TeamMember.team_id == self.team.id,
                TeamMember.user_id == self.member.id,
            ).one().role,
            "member",
        )

    def test_team_file_download_notifies_owner_and_downloader(self):
        file = FileModel(
            id=30,
            filename="team-report.pdf",
            file_path="encrypted/team-report.enc",
            owner_id=self.owner.id,
        )
        self.db.add_all([
            file,
            TeamFileShare(
                team_id=self.team.id,
                file_id=file.id,
                shared_by_id=self.owner.id,
                permission="download",
                expires_at=datetime.now(timezone.utc) + timedelta(days=1),
            ),
        ])
        self.db.commit()

        with patch.object(
            organization_routes,
            "download_db_file",
            return_value=Response(content=b"downloaded"),
        ), patch.object(
            organization_routes,
            "record_audit_event",
        ), patch.object(
            organization_routes,
            "notify_file_download",
        ) as notify_download:
            response = organization_routes.download_team_file(
                self.organization.id,
                self.team.id,
                file.id,
                self.db,
                self.team_lead,
                background_tasks=BackgroundTasks(),
            )

        self.assertEqual(response.body, b"downloaded")
        notify_download.assert_called_once()
        self.assertEqual(
            notify_download.call_args.kwargs["owner_email"],
            self.owner.email,
        )
        self.assertEqual(
            notify_download.call_args.kwargs["downloader_email"],
            self.team_lead.email,
        )

    def test_organization_manager_can_manage_any_team(self):
        manager = User(
            id=5,
            email="manager@example.com",
            hashed_password="unused",
            role="user",
            is_active=True,
        )
        self.db.add(manager)
        self.db.add(OrganizationMember(
            organization_id=self.organization.id,
            user_id=manager.id,
            role="admin",
        ))
        self.db.commit()

        members = organization_routes.list_team_members(
            self.organization.id,
            self.team.id,
            self.db,
            manager,
        )

        self.assertEqual([member["email"] for member in members], [self.team_lead.email])

    def test_regular_organization_member_cannot_read_activity_report(self):
        with self.assertRaises(HTTPException) as error:
            organization_routes.organization_activity(
                self.organization.id,
                100,
                self.db,
                self.member,
            )

        self.assertEqual(error.exception.status_code, 403)

    def test_member_workspace_lists_only_assigned_teams_and_folders(self):
        private_team = Team(
            id=21,
            organization_id=self.organization.id,
            name="Finance",
        )
        shared_folder = OrganizationFolder(
            id=30,
            organization_id=self.organization.id,
            name="Member uploads",
            created_by_id=self.owner.id,
        )
        self.db.add_all([
            private_team,
            shared_folder,
            TeamMember(
                team_id=private_team.id,
                user_id=self.member.id,
                role="member",
            ),
            OrganizationFolderTeam(
                folder_id=shared_folder.id,
                team_id=private_team.id,
                permission="upload",
                granted_by_id=self.owner.id,
            ),
        ])
        self.db.commit()

        memberships = organization_routes.list_my_organization_memberships(
            self.db,
            self.member,
        )
        teams = organization_routes.list_teams(
            self.organization.id,
            self.db,
            self.member,
        )
        folders = organization_routes.list_shared_folders(
            self.organization.id,
            self.db,
            self.member,
        )

        self.assertEqual(
            [(item["id"], item["membership_role"]) for item in memberships],
            [(self.organization.id, "member")],
        )
        self.assertEqual([team["id"] for team in teams], [private_team.id])
        self.assertEqual(
            [(folder["id"], folder["permission"], folder["can_upload"]) for folder in folders],
            [(shared_folder.id, "upload", True)],
        )

    def test_folder_permissions_from_multiple_teams_are_unioned(self):
        second_team = Team(
            id=22,
            organization_id=self.organization.id,
            name="Operations",
        )
        self.db.add_all([
            second_team,
            TeamMember(team_id=self.team.id, user_id=self.member.id, role="member"),
            TeamMember(team_id=second_team.id, user_id=self.member.id, role="member"),
            OrganizationFolderTeam(
                folder_id=31,
                team_id=self.team.id,
                permission="view",
                granted_by_id=self.owner.id,
            ),
            OrganizationFolderTeam(
                folder_id=31,
                team_id=second_team.id,
                permission="download",
                granted_by_id=self.owner.id,
            ),
            OrganizationFolder(
                id=31,
                organization_id=self.organization.id,
                name="Reports",
                created_by_id=self.owner.id,
            ),
        ])
        self.db.commit()

        permissions = organization_routes._folder_permissions(
            self.db,
            31,
            self.member.id,
        )

        self.assertEqual(permissions, {"view", "download"})

    def test_admin_role_cannot_use_stale_team_lead_assignment(self):
        admin = User(
            id=4,
            email="admin@example.com",
            hashed_password="unused",
            role="admin",
            is_active=True,
        )
        self.db.add(admin)
        self.db.add(TeamMember(
            team_id=self.team.id,
            user_id=admin.id,
            role="lead",
        ))
        self.db.commit()

        self.assertFalse(organization_routes._can_manage_team(
            self.db,
            self.organization,
            self.team,
            admin,
        ))

    def test_invitation_acceptance_requires_matching_email_and_adds_member(self):
        invitation_token = "test-invitation-token-which-is-long-enough"
        invitation = OrganizationInvitation(
            organization_id=self.organization.id,
            email=self.member.email,
            role="member",
            token_hash=hashlib.sha256(invitation_token.encode("utf-8")).hexdigest(),
            invited_by_id=self.owner.id,
            expires_at=datetime.now(timezone.utc) + timedelta(days=1),
        )
        self.db.add(invitation)
        self.db.commit()

        with self.assertRaises(HTTPException) as error:
            organization_routes.accept_organization_invitation(
                OrganizationInvitationAccept(token=invitation_token),
                self.db,
                self.team_lead,
            )
        self.assertEqual(error.exception.status_code, 403)

        with patch.object(organization_routes, "_record_org_activity"):
            result = organization_routes.accept_organization_invitation(
                OrganizationInvitationAccept(token=invitation_token),
                self.db,
                self.member,
            )

        self.assertEqual(result["organization_id"], self.organization.id)
        self.assertIsNotNone(self.db.query(OrganizationMember).filter(
            OrganizationMember.organization_id == self.organization.id,
            OrganizationMember.user_id == self.member.id,
        ).first())

    def test_owner_can_review_and_revoke_pending_invitations(self):
        invitation = OrganizationInvitation(
            organization_id=self.organization.id,
            email="invitee@example.com",
            role="member",
            token_hash=hashlib.sha256(b"another-invitation-token").hexdigest(),
            invited_by_id=self.owner.id,
            expires_at=datetime.now(timezone.utc) + timedelta(days=1),
        )
        self.db.add(invitation)
        self.db.commit()

        pending = organization_routes.list_organization_invitations(
            self.organization.id,
            self.db,
            self.owner,
        )

        self.assertEqual([item["email"] for item in pending], ["invitee@example.com"])
        with self.assertRaises(HTTPException) as error:
            organization_routes.list_organization_invitations(
                self.organization.id,
                self.db,
                self.member,
            )
        self.assertEqual(error.exception.status_code, 403)

        with patch.object(organization_routes, "_record_org_activity"):
            response = organization_routes.revoke_organization_invitation(
                self.organization.id,
                invitation.id,
                self.db,
                self.owner,
            )

        self.assertEqual(response.status_code, 204)
        self.assertIsNotNone(self.db.query(OrganizationInvitation).filter(
            OrganizationInvitation.id == invitation.id,
        ).one().revoked_at)

    def test_team_file_share_permission_can_be_updated_and_revoked(self):
        file = FileModel(
            id=40,
            filename="team.txt",
            file_path="private/team.txt",
            owner_id=self.team_lead.id,
            size_bytes=5,
        )
        self.db.add(file)
        self.db.commit()

        with patch.object(organization_routes, "record_audit_event"), patch.object(
            organization_routes, "_record_org_activity"
        ):
            created = organization_routes.share_file_with_team(
                self.organization.id,
                self.team.id,
                file.id,
                TeamShareCreate(permission="view", expires_in_hours=24),
                self.db,
                self.team_lead,
            )
            updated = organization_routes.update_team_file_permission(
                self.organization.id,
                self.team.id,
                file.id,
                TeamSharePermissionUpdate(permission="download"),
                self.db,
                self.team_lead,
            )
            response = organization_routes.revoke_team_file_share(
                self.organization.id,
                self.team.id,
                file.id,
                self.db,
                self.team_lead,
            )

        self.assertEqual(created["permission"], "view")
        self.assertEqual(updated["permission"], "download")
        self.assertEqual(response.status_code, 204)
        self.assertIsNotNone(self.db.query(TeamFileShare).filter(
            TeamFileShare.id == created["id"],
        ).one().revoked_at)


if __name__ == "__main__":
    unittest.main()
