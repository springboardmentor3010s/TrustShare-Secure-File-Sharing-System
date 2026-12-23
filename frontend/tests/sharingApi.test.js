import assert from "node:assert/strict";
import test from "node:test";

import {
  buildSharePayload,
  createShareRequest,
  getOwnedSharesRequest,
  revokeShareRequest
} from "../src/sharingApi.js";

test("buildSharePayload trims email and converts optional expiry to UTC", () => {
  const payload = buildSharePayload(
    {
      fileId: 12,
      recipientEmail: " recipient@example.test ",
      permission: "download",
      expiresAt: "2030-05-10T12:30"
    },
    new Date("2030-01-01T00:00:00Z")
  );

  assert.deepEqual(payload, {
    file_id: 12,
    recipient_email: "recipient@example.test",
    permission: "download",
    expires_at: new Date("2030-05-10T12:30").toISOString()
  });
  assert.match(payload.expires_at, /Z$/);
});

test("buildSharePayload uses no expiry when the field is blank", () => {
  const payload = buildSharePayload(
    {
      fileId: 5,
      recipientEmail: "person@example.test",
      permission: "view",
      expiresAt: ""
    },
    new Date("2030-01-01T00:00:00Z")
  );

  assert.equal(payload.expires_at, null);
});

test("buildSharePayload creates a team-wide request without a recipient email", () => {
  const payload = buildSharePayload(
    {
      fileId: 8,
      permission: "download",
      expiresAt: "",
      shareWithTeam: true
    },
    new Date("2030-01-01T00:00:00Z")
  );

  assert.deepEqual(payload, {
    file_id: 8,
    permission: "download",
    expires_at: null,
    share_with_team: true
  });
});

test("buildSharePayload converts a team-wide expiry to UTC", () => {
  const payload = buildSharePayload(
    {
      fileId: 8,
      permission: "view",
      expiresAt: "2030-05-10T12:30",
      shareWithTeam: true
    },
    new Date("2030-01-01T00:00:00Z")
  );

  assert.match(payload.expires_at, /Z$/);
  assert.equal(payload.share_with_team, true);
});

test("buildSharePayload rejects invalid and past expiry values", () => {
  const input = {
    fileId: 5,
    recipientEmail: "person@example.test",
    permission: "view",
    expiresAt: "not-a-date"
  };

  assert.throws(
    () => buildSharePayload(input),
    /valid expiry date/
  );
  assert.throws(
    () => buildSharePayload(
      { ...input, expiresAt: "2020-01-01T00:00" },
      new Date("2030-01-01T00:00:00Z")
    ),
    /must be in the future/
  );
});

test("createShareRequest posts the backend payload with bearer auth", async () => {
  let request;
  const fetcher = async (url, options) => {
    request = { url, options };
    return { ok: true };
  };
  const payload = {
    file_id: 12,
    recipient_email: "person@example.test",
    permission: "view",
    expires_at: null
  };

  await createShareRequest("https://api.example.test/", "secret-token", payload, fetcher);

  assert.equal(request.url, "https://api.example.test/shares");
  assert.equal(request.options.method, "POST");
  assert.equal(request.options.headers.Authorization, "Bearer secret-token");
  assert.equal(request.options.headers["Content-Type"], "application/json");
  assert.deepEqual(JSON.parse(request.options.body), payload);
});

test("team-wide sharing reuses POST /shares with its team flag", async () => {
  let request;
  const payload = buildSharePayload({
    fileId: 50,
    permission: "download",
    expiresAt: "",
    shareWithTeam: true
  });

  await createShareRequest(
    "https://api.example.test",
    "session-token",
    payload,
    async (url, options) => {
      request = { url, options };
      return { ok: true };
    }
  );

  assert.equal(request.url, "https://api.example.test/shares");
  assert.deepEqual(JSON.parse(request.options.body), payload);
});

test("owned-share listing and revocation use the existing backend routes", async () => {
  const requests = [];
  const fetcher = async (url, options) => {
    requests.push({ url, options });
    return { ok: true };
  };

  await getOwnedSharesRequest("https://api.example.test", "token", fetcher);
  await revokeShareRequest("https://api.example.test", "token", 17, fetcher);

  assert.equal(requests[0].url, "https://api.example.test/shares/mine");
  assert.equal(requests[0].options.headers.Authorization, "Bearer token");
  assert.equal(requests[1].url, "https://api.example.test/shares/17");
  assert.equal(requests[1].options.method, "DELETE");
});
