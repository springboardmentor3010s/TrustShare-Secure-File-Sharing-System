import assert from "node:assert/strict";
import test from "node:test";

import {
  acceptTeamInvitationRequest,
  createTeamInvitationRequest,
  getTeamInvitationsRequest,
  rejectTeamInvitationRequest
} from "../src/teamInvitationsApi.js";

test("team invitation requests use authenticated routes without exposing tokens", async () => {
  const requests = [];
  const fetcher = async (url, options) => {
    requests.push({ url, options });
    return { ok: true };
  };

  await createTeamInvitationRequest(
    "https://api.example.com/",
    "session-token",
    12,
    " member@example.com ",
    fetcher
  );
  await getTeamInvitationsRequest(
    "https://api.example.com",
    "session-token",
    fetcher
  );
  await acceptTeamInvitationRequest(
    "https://api.example.com",
    "session-token",
    44,
    fetcher
  );
  await rejectTeamInvitationRequest(
    "https://api.example.com",
    "session-token",
    44,
    fetcher
  );

  assert.equal(requests[0].url, "https://api.example.com/teams/12/invite");
  assert.equal(requests[0].options.headers.Authorization, "Bearer session-token");
  assert.deepEqual(JSON.parse(requests[0].options.body), {
    email: "member@example.com"
  });

  assert.equal(requests[1].url, "https://api.example.com/teams/invitations");
  assert.equal(requests[1].options.headers.Authorization, "Bearer session-token");
  assert.equal(requests[1].options.body, undefined);

  assert.equal(
    requests[2].url,
    "https://api.example.com/teams/accept-invitation"
  );
  assert.deepEqual(JSON.parse(requests[2].options.body), {
    invitation_id: 44
  });

  assert.equal(
    requests[3].url,
    "https://api.example.com/teams/reject-invitation"
  );
  assert.deepEqual(JSON.parse(requests[3].options.body), {
    invitation_id: 44
  });
  assert.equal(
    Object.prototype.hasOwnProperty.call(
      JSON.parse(requests[0].options.body),
      "token"
    ),
    false
  );
});
