function normalizeApiBase(apiBase) {
  return apiBase.replace(/\/+$/, "");
}

export function buildSharePayload(
  {
    fileId,
    recipientEmail,
    permission,
    expiresAt,
    shareWithTeam = false
  },
  now = new Date()
) {
  if (!["view", "download"].includes(permission)) {
    throw new Error("Choose a valid permission.");
  }

  let expiresAtIso = null;
  if (expiresAt) {
    const expiry = new Date(expiresAt);
    if (Number.isNaN(expiry.getTime())) {
      throw new Error("Enter a valid expiry date and time.");
    }
    if (expiry <= now) {
      throw new Error("Expiry date must be in the future.");
    }
    expiresAtIso = expiry.toISOString();
  }

  const payload = {
    file_id: fileId,
    permission,
    expires_at: expiresAtIso
  };

  if (shareWithTeam) {
    return { ...payload, share_with_team: true };
  }

  const normalizedEmail = recipientEmail.trim();
  if (!normalizedEmail) {
    throw new Error("Please enter recipient email.");
  }

  return {
    ...payload,
    recipient_email: normalizedEmail
  };
}

export function createShareRequest(apiBase, token, payload, fetcher = fetch) {
  return fetcher(`${normalizeApiBase(apiBase)}/shares`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${token}`
    },
    body: JSON.stringify(payload)
  });
}

export function getOwnedSharesRequest(apiBase, token, fetcher = fetch) {
  return fetcher(`${normalizeApiBase(apiBase)}/shares/mine`, {
    headers: { Authorization: `Bearer ${token}` }
  });
}

export function revokeShareRequest(apiBase, token, shareId, fetcher = fetch) {
  return fetcher(`${normalizeApiBase(apiBase)}/shares/${shareId}`, {
    method: "DELETE",
    headers: { Authorization: `Bearer ${token}` }
  });
}
