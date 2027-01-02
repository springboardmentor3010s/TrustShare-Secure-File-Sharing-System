"use client";

import { FormEvent, useCallback, useEffect, useState } from "react";

const API_URL = process.env.NEXT_PUBLIC_API_URL
  ?? (typeof window !== "undefined"
    ? `${window.location.protocol}//${window.location.hostname}:8000`
    : "http://localhost:8000");

type ShareGrant = {
  grant_id: number;
  recipient_email: string;
  permission: "view" | "download" | "download_and_reshare";
  expires_at: string;
};

type ShareLink = {
  link_id: number;
  expires_at: string;
  created_by_id: number;
  max_downloads: number | null;
  download_count: number;
  permission: "view" | "download";
};

type ShareList = {
  grants: ShareGrant[];
  links: ShareLink[];
};

class ShareRequestError extends Error {
  constructor(message: string, readonly status: number) {
    super(message);
    this.name = "ShareRequestError";
  }
}

async function request<T>(
  path: string,
  token: string,
  options: RequestInit = {},
): Promise<T> {
  const response = await fetch(`${API_URL}${path}`, {
    ...options,
    signal: options.signal ?? AbortSignal.timeout(15_000),
    headers: {
      ...(options.body ? { "Content-Type": "application/json" } : {}),
      ...options.headers,
      Authorization: `Bearer ${token}`,
    },
  });

  if (!response.ok) {
    const body = await response.json().catch(() => null);
    throw new ShareRequestError(
      typeof body?.detail === "string" ? body.detail : "The sharing request failed.",
      response.status,
    );
  }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

function expiryLabel(value: string) {
  return new Intl.DateTimeFormat("en", {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(new Date(value));
}

export default function ShareFileDialog({
  fileId,
  filename,
  token,
  loginPath,
  isOwner,
  canReshare,
  onClose,
}: {
  fileId: number;
  filename: string;
  token: string;
  loginPath: string;
  isOwner: boolean;
  canReshare: boolean;
  onClose: () => void;
}) {
  const [shares, setShares] = useState<ShareList>({ grants: [], links: [] });
  const [email, setEmail] = useState("");
  const [permission, setPermission] = useState<ShareGrant["permission"]>("download");
  const [grantExpiresInHours, setGrantExpiresInHours] = useState(168);
  const [linkExpiresInHours, setLinkExpiresInHours] = useState(168);
  const [linkPermission, setLinkPermission] = useState<"view" | "download">("download");
  const [linkMaxDownloads, setLinkMaxDownloads] = useState("");
  const [generatedLink, setGeneratedLink] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const reportError = useCallback((cause: unknown) => {
    if (cause instanceof ShareRequestError && cause.status === 401) {
      window.sessionStorage.removeItem("trustshare-token");
      window.sessionStorage.setItem(
        "trustshare-auth-message",
        "Your session is no longer valid. Please sign in again.",
      );
      window.location.assign(loginPath);
      return;
    }
    setError(cause instanceof Error ? cause.message : "The sharing request failed.");
  }, [loginPath]);

  async function refreshShares() {
    const updated = await request<ShareList>(`/files/${fileId}/shares`, token);
    setShares(updated);
  }

  useEffect(() => {
    let active = true;
    async function loadShares() {
      try {
        const loaded = await request<ShareList>(`/files/${fileId}/shares`, token);
        if (active) setShares(loaded);
      } catch (cause) {
        if (active) reportError(cause);
      } finally {
        if (active) setLoading(false);
      }
    }
    void loadShares();
    return () => {
      active = false;
    };
  }, [fileId, reportError, token]);

  async function grantAccess(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await request(`/files/${fileId}/shares/users`, token, {
        method: "POST",
        body: JSON.stringify({
          email,
          permission,
          expires_in_hours: grantExpiresInHours,
        }),
      });
      setEmail("");
      await refreshShares();
      setNotice("File access granted.");
    } catch (cause) {
      reportError(cause);
    } finally {
      setBusy(false);
    }
  }

  async function createLink() {
    setBusy(true);
    setError("");
    setNotice("");
    setGeneratedLink("");
    try {
      const created = await request<{ token: string; expires_at: string }>(
        `/files/${fileId}/shares/links`,
        token,
        {
          method: "POST",
          body: JSON.stringify({
            expires_in_hours: linkExpiresInHours,
            permission: linkPermission,
            ...(linkMaxDownloads
              ? { max_downloads: Number(linkMaxDownloads) }
              : {}),
          }),
        },
      );
      setGeneratedLink(`${window.location.origin}/share#${created.token}`);
      setNotice(`Link expires ${expiryLabel(created.expires_at)}.`);
      await refreshShares();
    } catch (cause) {
      reportError(cause);
    } finally {
      setBusy(false);
    }
  }

  async function revokeGrant(grantId: number) {
    setBusy(true);
    setError("");
    try {
      await request(`/files/${fileId}/shares/users/${grantId}`, token, {
        method: "DELETE",
      });
      await refreshShares();
      setNotice("User access and its re-shared links were revoked.");
    } catch (cause) {
      reportError(cause);
    } finally {
      setBusy(false);
    }
  }

  async function revokeLink(linkId: number) {
    setBusy(true);
    setError("");
    try {
      await request(`/files/${fileId}/shares/links/${linkId}`, token, {
        method: "DELETE",
      });
      await refreshShares();
      setNotice("Share link revoked.");
    } catch (cause) {
      reportError(cause);
    } finally {
      setBusy(false);
    }
  }

  async function copyLink() {
    try {
      await navigator.clipboard.writeText(generatedLink);
      setNotice("Share link copied.");
    } catch {
      setError("Could not copy the link. Select and copy it manually.");
    }
  }

  return (
    <div
      className="modal-backdrop"
      role="presentation"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget && !busy) onClose();
      }}
    >
      <section
        className="modal share-modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="share-modal-title"
      >
        <button
          className="modal-close"
          aria-label="Close dialog"
          onClick={onClose}
          disabled={busy}
        >
          ×
        </button>
        <span className="modal-icon">↗</span>
        <h2 id="share-modal-title">Share {filename}</h2>
        <p>Choose view-only or download access. Access expires after 7 days by default and can last up to 30 days.</p>

        {isOwner && (
          <form onSubmit={grantAccess} className="share-form">
            <label htmlFor="share-email">TrustShare recipient email</label>
            <input
              id="share-email"
              type="email"
              value={email}
              onChange={(event) => setEmail(event.target.value)}
              placeholder="person@example.com"
              required
            />
            <label htmlFor="share-permission">Permission</label>
            <select
              id="share-permission"
              value={permission}
              onChange={(event) => {
                if (
                  event.target.value === "view"
                  || event.target.value === "download"
                  || event.target.value === "download_and_reshare"
                ) {
                  setPermission(event.target.value);
                }
              }}
            >
              <option value="view">View only</option>
              <option value="download">Download</option>
              <option value="download_and_reshare">Download and create share links</option>
            </select>
            <label htmlFor="grant-expiry">Access lifetime</label>
            <select
              id="grant-expiry"
              value={grantExpiresInHours}
              onChange={(event) => setGrantExpiresInHours(Number(event.target.value))}
            >
              <option value={24}>1 day</option>
              <option value={168}>7 days</option>
              <option value={720}>30 days</option>
            </select>
            <button className="button button-secondary" disabled={busy}>
              {busy ? "Working..." : "Grant user access"}
            </button>
          </form>
        )}

        {canReshare && (
          <div className="share-link-create">
            <label htmlFor="share-link-permission">Link permission</label>
            <select
              id="share-link-permission"
              value={linkPermission}
              onChange={(event) => setLinkPermission(event.target.value === "view" ? "view" : "download")}
            >
              <option value="download">View and download</option>
              <option value="view">View only</option>
            </select>
            <label htmlFor="share-expiry">Link lifetime</label>
            <select
              id="share-expiry"
              value={linkExpiresInHours}
              onChange={(event) => setLinkExpiresInHours(Number(event.target.value))}
            >
              <option value={24}>1 day</option>
              <option value={168}>7 days</option>
              <option value={720}>30 days</option>
            </select>
            <label htmlFor="share-link-max-downloads">Download limit</label>
            <input
              id="share-link-max-downloads"
              type="number"
              min="1"
              max="10000"
              value={linkMaxDownloads}
              onChange={(event) => setLinkMaxDownloads(event.target.value)}
              placeholder="Unlimited"
            />
            <button
              className="button button-primary"
              type="button"
              onClick={() => void createLink()}
              disabled={busy}
            >
              {busy ? "Working..." : "Create expiring link"}
            </button>
            <small>The link grants only its selected permission until it expires or is revoked.</small>
            {generatedLink && (
              <div className="generated-share-link">
                <input aria-label="Generated share link" readOnly value={generatedLink} />
                <button className="button button-secondary" type="button" onClick={() => void copyLink()}>
                  Copy link
                </button>
              </div>
            )}
          </div>
        )}

        {(error || notice) && (
          <p className={error ? "form-error" : "form-success"} role={error ? "alert" : "status"}>
            {error || notice}
          </p>
        )}

        <div className="active-shares">
          <h3>Active access</h3>
          {loading ? (
            <p>Loading access...</p>
          ) : shares.grants.length === 0 && shares.links.length === 0 ? (
            <p>No active shares.</p>
          ) : (
            <ul>
              {shares.grants.map((grant) => (
                <li key={`grant-${grant.grant_id}`}>
                  <span>
                    <strong>{grant.recipient_email}</strong>
                    <small>{grant.permission === "view" ? "View only" : grant.permission === "download_and_reshare" ? "Download and re-share" : "Download"} · Expires {expiryLabel(grant.expires_at)}</small>
                  </span>
                  {isOwner && (
                    <button
                      className="text-button"
                      type="button"
                      disabled={busy}
                      onClick={() => void revokeGrant(grant.grant_id)}
                    >
                      Revoke
                    </button>
                  )}
                </li>
              ))}
              {shares.links.map((link) => (
                <li key={`link-${link.link_id}`}>
                  <span>
                    <strong>Expiring download link</strong>
                    <small>
                      {link.permission === "view" ? "View only" : "Download allowed"} · Expires {expiryLabel(link.expires_at)}
                      {link.max_downloads === null
                        ? " · Unlimited downloads"
                        : ` · ${link.download_count}/${link.max_downloads} downloads`}
                    </small>
                  </span>
                  <button
                    className="text-button"
                    type="button"
                    disabled={busy}
                    onClick={() => void revokeLink(link.link_id)}
                  >
                    Revoke
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
      </section>
    </div>
  );
}
