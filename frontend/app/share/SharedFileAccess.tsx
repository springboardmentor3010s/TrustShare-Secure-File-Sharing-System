"use client";

import { FormEvent, useEffect, useState } from "react";
import Link from "next/link";

const API_URL = process.env.NEXT_PUBLIC_API_URL
  ?? (typeof window !== "undefined"
    ? `${window.location.protocol}//${window.location.hostname}:8000`
    : "http://localhost:8000");

type SharedFile = {
  filename: string;
  expires_at: string;
  permission: "view" | "download";
};

function responseMessage(body: { detail?: unknown } | null, fallback: string) {
  if (typeof body?.detail === "string") return body.detail;
  if (
    body?.detail
    && typeof body.detail === "object"
    && "message" in body.detail
    && typeof body.detail.message === "string"
  ) {
    return body.detail.message;
  }
  return fallback;
}

export default function SharedFileAccess() {
  const [shareToken, setShareToken] = useState("");
  const [tokenInput, setTokenInput] = useState("");
  const [sharedFile, setSharedFile] = useState<SharedFile | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [downloading, setDownloading] = useState(false);
  const [viewUrl, setViewUrl] = useState("");

  useEffect(() => () => {
    if (viewUrl) URL.revokeObjectURL(viewUrl);
  }, [viewUrl]);

  useEffect(() => {
    const fragmentToken = window.location.hash.slice(1).trim();
    const token = fragmentToken || new URL(window.location.href).searchParams.get("token")?.trim() || "";
    window.history.replaceState(
      window.history.state,
      "",
      window.location.pathname,
    );
    if (!token) {
      queueMicrotask(() => {
        setError("This share link is invalid or incomplete.");
        setLoading(false);
      });
      return;
    }
    queueMicrotask(() => setShareToken(token));
  }, []);

  useEffect(() => {
    if (!shareToken) return;
    let active = true;
    async function loadSharedFile() {
      try {
        const response = await fetch(`${API_URL}/files/shared`, {
          headers: { "X-Share-Token": shareToken },
          signal: AbortSignal.timeout(15_000),
          cache: "no-store",
        });
        if (!response.ok) {
          const body = await response.json().catch(() => null);
          throw new Error(responseMessage(body, "This share link is unavailable."));
        }
        const details = await response.json() as SharedFile;
        if (active) setSharedFile(details);
      } catch (cause) {
        if (active) {
          setError(cause instanceof Error ? cause.message : "This share link is unavailable.");
        }
      } finally {
        if (active) setLoading(false);
      }
    }
    void loadSharedFile();
    return () => {
      active = false;
    };
  }, [shareToken]);

  async function downloadSharedFile() {
    if (!shareToken) return;
    setDownloading(true);
    setError("");
    try {
      const response = await fetch(`${API_URL}/files/shared/download`, {
        headers: { "X-Share-Token": shareToken },
        signal: AbortSignal.timeout(60_000),
        cache: "no-store",
      });
      if (!response.ok) {
        const body = await response.json().catch(() => null);
        throw new Error(responseMessage(body, "The file could not be downloaded."));
      }
      const blobUrl = URL.createObjectURL(await response.blob());
      const link = document.createElement("a");
      link.href = blobUrl;
      link.download = sharedFile?.filename ?? "shared-file";
      link.click();
      window.setTimeout(() => URL.revokeObjectURL(blobUrl), 1000);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "The file could not be downloaded.");
    } finally {
      setDownloading(false);
    }
  }

  async function viewSharedFile() {
    if (!shareToken) return;
    setDownloading(true);
    setError("");
    try {
      const response = await fetch(`${API_URL}/files/shared/view`, {
        headers: { "X-Share-Token": shareToken },
        signal: AbortSignal.timeout(60_000),
        cache: "no-store",
      });
      if (!response.ok) {
        const body = await response.json().catch(() => null);
        throw new Error(responseMessage(body, "The file could not be opened."));
      }
      const blobUrl = URL.createObjectURL(await response.blob());
      setViewUrl(blobUrl);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "The file could not be opened.");
    } finally {
      setDownloading(false);
    }
  }

  function useEnteredLink(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const entered = tokenInput.trim();
    if (!entered) {
      setError("Paste the complete shared link or its access token.");
      return;
    }

    let token = entered;
    try {
      const url = new URL(entered);
      token = url.hash.slice(1) || url.searchParams.get("token")?.trim() || "";
    } catch {
      token = entered;
    }

    if (!token) {
      setError("The shared link does not contain an access token.");
      return;
    }
    setError("");
    setLoading(true);
    setSharedFile(null);
    setShareToken(token);
  }

  return (
    <main className="auth-page">
      <section className="auth-card shared-file-card">
        <Link className="brand auth-brand" href="/">
          <span className="brand-mark" aria-hidden="true">T</span>
          <span>trust<span className="brand-accent">share</span></span>
        </Link>
        <div className="auth-intro">
          <div className="eyebrow"><span className="status-dot" /> SECURE FILE ACCESS</div>
          <h1>{loading ? "Checking your link." : sharedFile?.filename ?? "Shared file unavailable."}</h1>
          <p>
            {loading
              ? "Verifying access and expiration."
              : sharedFile
                ? `This private link expires ${new Intl.DateTimeFormat("en", {
                    dateStyle: "medium",
                    timeStyle: "short",
                  }).format(new Date(sharedFile.expires_at))}.`
                : "The link may have expired, been revoked, or be invalid."}
          </p>
        </div>
        {error && <p className="form-error" role="alert">{error}</p>}
        {!loading && !sharedFile && (
          <form className="auth-form" onSubmit={useEnteredLink}>
            <label htmlFor="shared-link-token">Shared link or access token</label>
            <input
              id="shared-link-token"
              type="text"
              value={tokenInput}
              onChange={(event) => setTokenInput(event.target.value)}
              placeholder="Paste http://.../share#TOKEN"
              autoComplete="off"
              required
            />
            <button className="button button-primary auth-submit" type="submit">
              Open shared file
              <span aria-hidden="true">→</span>
            </button>
          </form>
        )}
        {sharedFile && !loading && (
          <>
            <p className="share-link-warning">
              {sharedFile.permission === "view"
                ? "Anyone with this link can view the file until it expires or is revoked."
                : "Anyone with this link can download the file until it expires or is revoked."}
            </p>
            {sharedFile.permission === "view" && (
              <button
                className="button button-secondary auth-submit"
                type="button"
                onClick={() => void viewSharedFile()}
                disabled={downloading}
              >
                {downloading ? "Opening..." : "View file"}
              </button>
            )}
            {viewUrl && (
              <iframe
                title={sharedFile.filename}
                src={viewUrl}
                style={{ width: "100%", height: "420px", marginTop: "16px", border: "1px solid #ddd" }}
              />
            )}
            {sharedFile.permission === "download" && (
              <button
                className="button button-primary auth-submit"
                type="button"
                onClick={() => void downloadSharedFile()}
                disabled={downloading}
              >
                {downloading ? "Decrypting and downloading..." : "Download decrypted file"}
              </button>
            )}
          </>
        )}
        <div className="auth-footnote">File contents are decrypted only after the share permission and expiration are verified.</div>
      </section>
    </main>
  );
}
