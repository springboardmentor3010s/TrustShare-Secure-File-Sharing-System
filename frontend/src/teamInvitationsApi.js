function normalizeApiBase(apiBase) {
  return apiBase.replace(/\/+$/, "");
}

function invitationRequest(apiBase, token, path, invitationId, fetcher) {
  return fetcher(`${normalizeApiBase(apiBase)}${path}`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${token}`
    },
    body: JSON.stringify({ invitation_id: invitationId })
  });
}

export function createTeamInvitationRequest(
  apiBase,
  token,
  teamId,
  email,
  fetcher = fetch
) {
  return fetcher(
    `${normalizeApiBase(apiBase)}/teams/${teamId}/invite`,
    {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${token}`
      },
      body: JSON.stringify({ email: email.trim() })
    }
  );
}

export function getTeamInvitationsRequest(apiBase, token, fetcher = fetch) {
  return fetcher(`${normalizeApiBase(apiBase)}/teams/invitations`, {
    headers: { Authorization: `Bearer ${token}` }
  });
}

export function acceptTeamInvitationRequest(
  apiBase,
  token,
  invitationId,
  fetcher = fetch
) {
  return invitationRequest(
    apiBase,
    token,
    "/teams/accept-invitation",
    invitationId,
    fetcher
  );
}

export function rejectTeamInvitationRequest(
  apiBase,
  token,
  invitationId,
  fetcher = fetch
) {
  return invitationRequest(
    apiBase,
    token,
    "/teams/reject-invitation",
    invitationId,
    fetcher
  );
}
