import hashlib
import os
import unittest
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

os.environ["PYTHON_DOTENV_DISABLED"] = "1"
os.environ["DATABASE_URL"] = "sqlite://"
os.environ["JWT_SECRET_KEY"] = "unit-test-only"

from fastapi import HTTPException

import teams
import notifications


class Result:
    def __init__(self, rows=None):
        self.rows = rows or []

    def mappings(self):
        return self

    def first(self):
        return self.rows[0] if self.rows else None

    def all(self):
        return self.rows


class MemoryConnection:
    def __init__(self, database):
        self.database = database

    def execute(self, statement, params=None):
        query = " ".join(str(statement).split()).lower()
        params = params or {}
        database = self.database

        if query.startswith("select id, name from teams"):
            team = database["teams"].get(params["team_id"])
            if team and team["owner_id"] == params["owner_id"]:
                return Result([dict(team)])
            return Result()

        if query.startswith("select id, email, role from users"):
            email = params["email"].lower()
            matches = [
                dict(user)
                for user in database["users"].values()
                if user["email"].lower() == email
            ]
            return Result(matches[:1])

        if query.startswith("select id from team_members where user_id"):
            rows = [
                {"id": membership["id"]}
                for membership in database["memberships"]
                if membership["user_id"] == params["user_id"]
            ]
            return Result(rows[:1])

        if query.startswith("select id from team_invitations"):
            rows = [
                {"id": invitation["id"]}
                for invitation in database["invitations"]
                if invitation["email"].lower() == params["email"].lower()
                and not invitation["accepted"]
                and invitation["expires_at"] > params["now_utc"]
            ]
            return Result(rows[:1])

        if query.startswith("insert into team_invitations"):
            invitation = {
                "id": database["next_invitation_id"],
                "team_id": params["team_id"],
                "email": params["email"],
                "token": params["token"],
                "expires_at": params["expires_at"],
                "accepted": False
            }
            database["next_invitation_id"] += 1
            database["invitations"].append(invitation)
            return Result()

        if query.startswith("insert into notifications"):
            database["notifications"].append({
                "id": len(database["notifications"]) + 1,
                **params,
                "is_read": False,
                "created_at": datetime.now(timezone.utc)
            })
            return Result()

        if query.startswith("select id, actor_id, file_id, message"):
            rows = [
                {
                    key: notification[key]
                    for key in (
                        "id",
                        "actor_id",
                        "file_id",
                        "message",
                        "notification_type",
                        "is_read",
                        "created_at"
                    )
                }
                for notification in database["notifications"]
                if notification["user_id"] == params["user_id"]
            ]
            return Result(rows)

        if query.startswith("select ti.id as invitation_id"):
            invitations = []
            for invitation in database["invitations"]:
                team = database["teams"][invitation["team_id"]]
                if (
                    invitation["email"].lower() == params["email"].lower()
                    and not invitation["accepted"]
                    and invitation["expires_at"] > params["now_utc"]
                    and not any(
                        membership["user_id"] == params["user_id"]
                        for membership in database["memberships"]
                    )
                ):
                    invitations.append({
                        "invitation_id": invitation["id"],
                        "team_id": invitation["team_id"],
                        "team_name": team["name"],
                        "expires_at": invitation["expires_at"]
                    })
            return Result(invitations)

        if query.startswith("select ti.id, ti.team_id, ti.email"):
            if "where ti.id = :invitation_id" in query:
                invitation = next(
                    (
                        item for item in database["invitations"]
                        if item["id"] == params["invitation_id"]
                        and item["email"].lower() == params["email"].lower()
                    ),
                    None
                )
            else:
                accepted_token = params.get("token_hash")
                legacy_token = params.get("legacy_token")
                invitation = next(
                    (
                        item for item in database["invitations"]
                        if item["token"] in (accepted_token, legacy_token)
                    ),
                    None
                )

            if not invitation:
                return Result()

            team = database["teams"][invitation["team_id"]]
            return Result([{
                **invitation,
                "team_name": team["name"],
                "owner_id": team["owner_id"]
            }])

        if query.startswith("insert into team_members"):
            database["memberships"].append({
                "id": database["next_membership_id"],
                "team_id": params["team_id"],
                "user_id": params["user_id"]
            })
            database["next_membership_id"] += 1
            return Result()

        if query.startswith("update team_invitations"):
            invitation = next(
                item for item in database["invitations"]
                if item["id"] == params["id"]
            )
            invitation["accepted"] = True
            return Result()

        if query.startswith("delete from team_invitations"):
            database["invitations"] = [
                item for item in database["invitations"]
                if item["id"] != params["invitation_id"]
            ]
            return Result()

        raise AssertionError(f"Unexpected test query: {query}")


class MemoryEngine:
    def __init__(self, database):
        self.connection = MemoryConnection(database)

    @contextmanager
    def connect(self):
        yield self.connection

    @contextmanager
    def begin(self):
        yield self.connection


class TeamInvitationTests(unittest.TestCase):
    def setUp(self):
        self.database = {
            "users": {
                1: {
                    "id": 1,
                    "name": "Team Owner",
                    "email": "owner@example.com",
                    "role": "team"
                },
                2: {
                    "id": 2,
                    "name": "Individual User",
                    "email": "member@example.com",
                    "role": "individual"
                },
                3: {
                    "id": 3,
                    "name": "Other User",
                    "email": "other@example.com",
                    "role": "individual"
                }
            },
            "teams": {
                7: {"id": 7, "name": "Example Org", "owner_id": 1}
            },
            "memberships": [
                {"id": 1, "team_id": 7, "user_id": 1}
            ],
            "invitations": [],
            "notifications": [],
            "next_invitation_id": 10,
            "next_membership_id": 2
        }
        self.previous_engine = teams.engine
        self.previous_notifications_engine = notifications.engine
        self.previous_send_email = teams.send_invitation_email
        teams.engine = MemoryEngine(self.database)
        notifications.engine = teams.engine
        teams.send_invitation_email = lambda email, team_name: False
        self.owner = self.database["users"][1]
        self.recipient = self.database["users"][2]

    def tearDown(self):
        teams.engine = self.previous_engine
        notifications.engine = self.previous_notifications_engine
        teams.send_invitation_email = self.previous_send_email

    def create_invitation(self):
        return teams.invite_member(
            team_id=7,
            data=teams.InvitationRequest(email="MEMBER@example.com"),
            user=self.owner
        )

    def test_individual_recipient_gets_invitation_and_notification_without_token(self):
        raw_token = "test-only-raw-invitation-token"
        with patch("teams.secrets.token_urlsafe", return_value=raw_token):
            response = self.create_invitation()

        self.assertFalse(response["email_sent"])
        self.assertNotIn("token", response)
        self.assertNotIn("invitation_link_for_testing", response)
        self.assertEqual(self.database["invitations"][0]["email"], "MEMBER@example.com")
        self.assertEqual(
            self.database["invitations"][0]["token"],
            hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
        )
        self.assertNotEqual(self.database["invitations"][0]["token"], raw_token)
        self.assertEqual(
            self.database["notifications"][0]["user_id"],
            self.recipient["id"]
        )
        self.assertEqual(
            self.database["notifications"][0]["notification_type"],
            "team_invitation"
        )

        invitations = teams.get_my_invitations(user=self.recipient)
        self.assertEqual(len(invitations), 1)
        self.assertEqual(invitations[0]["invitation_id"], 10)
        self.assertEqual(invitations[0]["team_name"], "Example Org")
        self.assertNotIn("token", invitations[0])

        recipient_notifications = notifications.get_notifications(
            user=self.recipient
        )
        other_notifications = notifications.get_notifications(
            user=self.database["users"][3]
        )
        self.assertEqual(len(recipient_notifications), 1)
        self.assertEqual(
            recipient_notifications[0]["notification_type"],
            "team_invitation"
        )
        self.assertEqual(other_notifications, [])

    def test_intended_individual_can_accept_and_join_without_role_escalation(self):
        self.create_invitation()

        result = teams.accept_invitation(
            data=teams.InvitationAccept(invitation_id=10),
            user=self.recipient
        )

        self.assertEqual(result["message"], "You successfully joined the organization")
        self.assertIn(
            {"id": 2, "team_id": 7, "user_id": self.recipient["id"]},
            self.database["memberships"]
        )
        self.assertEqual(self.recipient["role"], "individual")
        self.assertTrue(self.database["invitations"][0]["accepted"])
        self.assertEqual(
            self.database["notifications"][-1]["notification_type"],
            "team_invitation_accepted"
        )

    def test_only_invited_email_can_view_or_accept_invitation(self):
        self.create_invitation()

        self.assertEqual(
            teams.get_my_invitations(user=self.database["users"][3]),
            []
        )
        with self.assertRaises(HTTPException) as error:
            teams.accept_invitation(
                data=teams.InvitationAccept(invitation_id=10),
                user=self.database["users"][3]
            )

        self.assertEqual(error.exception.status_code, 404)
        self.assertEqual(len(self.database["memberships"]), 1)

    def test_recipient_can_decline_invitation_and_owner_is_notified(self):
        self.create_invitation()

        result = teams.reject_invitation(
            data=teams.InvitationReject(invitation_id=10),
            user=self.recipient
        )

        self.assertEqual(result["message"], "Invitation declined")
        self.assertEqual(self.database["invitations"], [])
        self.assertEqual(
            self.database["notifications"][-1]["user_id"],
            self.owner["id"]
        )
        self.assertEqual(
            self.database["notifications"][-1]["notification_type"],
            "team_invitation_rejected"
        )

    def test_expired_invitations_are_hidden_and_cannot_be_accepted_or_declined(self):
        self.create_invitation()
        self.database["invitations"][0]["expires_at"] = (
            datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(seconds=1)
        )

        self.assertEqual(teams.get_my_invitations(user=self.recipient), [])
        for action, payload in (
            (teams.accept_invitation, teams.InvitationAccept(invitation_id=10)),
            (teams.reject_invitation, teams.InvitationReject(invitation_id=10))
        ):
            with self.subTest(action=action.__name__):
                with self.assertRaises(HTTPException) as error:
                    action(data=payload, user=self.recipient)
                self.assertEqual(error.exception.status_code, 400)

        self.assertEqual(len(self.database["invitations"]), 1)
        self.assertEqual(len(self.database["memberships"]), 1)

    def test_legacy_token_acceptance_remains_bound_to_recipient_email(self):
        self.database["invitations"].append({
            "id": 10,
            "team_id": 7,
            "email": self.recipient["email"],
            "token": "legacy-raw-token",
            "expires_at": datetime.now(timezone.utc).replace(tzinfo=None)
            + timedelta(hours=1),
            "accepted": False
        })

        with self.assertRaises(HTTPException) as error:
            teams.accept_invitation(
                data=teams.InvitationAccept(token="legacy-raw-token"),
                user=self.database["users"][3]
            )

        self.assertEqual(error.exception.status_code, 403)
        self.assertEqual(len(self.database["memberships"]), 1)


if __name__ == "__main__":
    unittest.main()
