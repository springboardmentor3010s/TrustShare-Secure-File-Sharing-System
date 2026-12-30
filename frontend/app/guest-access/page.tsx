"use client";

import { useEffect, useState } from "react";

const API =
  process.env.NEXT_PUBLIC_API_URL?.trim().replace(/\/+$/, "") ||
  (
    typeof window !== "undefined" &&
  !(["localhost", "127.0.0.1"].includes(window.location.hostname) &&
    window.location.port === "3000")
    ? window.location.origin
    : "http://127.0.0.1:8000"
  );

type GuestFileInfo = {
  file_name: string;
  content_type: string;
  file_size: number;
  permission: string;
};

function formatSize(bytes: number) {
  if (!bytes || bytes <= 0) return "0 KB";

  return bytes < 1024 * 1024
    ? `${(bytes / 1024).toFixed(1)} KB`
    : `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

function getFilename(response: Response, fallback: string) {
  const disposition =
    response.headers.get("content-disposition") || "";

  const utf8Match = disposition.match(/filename\*=UTF-8''([^;]+)/i);
  const normalMatch = disposition.match(/filename="?([^";]+)"?/i);

  if (utf8Match?.[1]) {
    try {
      return decodeURIComponent(utf8Match[1]);
    } catch {
      return utf8Match[1];
    }
  }

  return normalMatch?.[1] || fallback;
}

export default function GuestAccessPage() {
  const [token, setToken] = useState("");
  const [fileInfo, setFileInfo] = useState<GuestFileInfo | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [showDetails, setShowDetails] = useState(false);

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    setToken(params.get("token") || "");
  }, []);

  // VERIFY LINK AND RETRIEVE METADATA ONLY.
  // Opening the page must never download the file.
  useEffect(() => {
    if (!token) {
      setError("This share link is missing its access token.");
      setLoading(false);
      return;
    }

    let cancelled = false;

    async function verifyLink() {
      try {
        setLoading(true);
        setError("");
        setMessage("Verifying your secure share link...");

        const response = await fetch(
          `${API}/api/sharing/access/${encodeURIComponent(token)}`
        );

        const result = await response.json();

        if (!response.ok) {
          throw new Error(
            result.detail ||
              result.message ||
              "This share link is invalid, expired or revoked."
          );
        }

        if (cancelled) return;

        setFileInfo({
          file_name: result.file_name,
          content_type: result.content_type,
          file_size: result.file_size,
          permission: result.permission,
        });

        setMessage("Your share link has been verified successfully.");
      } catch (err) {
        if (cancelled) return;

        setError(
          err instanceof Error
            ? err.message
            : "Unable to verify this share link."
        );
        setMessage("");
      } finally {
        if (!cancelled) setLoading(false);
      }
    }

    verifyLink();

    return () => {
      cancelled = true;
    };
  }, [token]);

  // PREVIEW FILE WITHOUT DOWNLOADING.
  async function previewFile() {
    if (!token || !fileInfo || busy) return;

    // Open a blank tab immediately to avoid browser popup blocking.
    const previewWindow = window.open("about:blank", "_blank");

    if (!previewWindow) {
      setMessage("Please allow pop-ups to preview this file.");
      return;
    }

    setBusy(true);
    setMessage("Preparing secure file preview...");

    try {
      const response = await fetch(
        `${API}/api/sharing/access/${encodeURIComponent(token)}/preview`
      );

      if (!response.ok) {
        const result = await response.json().catch(() => ({}));

        throw new Error(
          result.detail || "Unable to preview this file."
        );
      }

      const blob = await response.blob();

      const supportedTypes = [
        "application/pdf",
        "image/png",
        "image/jpeg",
        "image/gif",
        "image/webp",
        "text/plain",
      ];

      if (
        !supportedTypes.includes(
          blob.type || fileInfo.content_type
        )
      ) {
        previewWindow.close();

        throw new Error(
          "Your browser cannot preview this file format. Please contact the owner."
        );
      }

      const objectUrl = window.URL.createObjectURL(blob);

      previewWindow.location.href = objectUrl;

      // Keep the preview URL alive while the browser opens the document.
      window.setTimeout(() => {
        window.URL.revokeObjectURL(objectUrl);
      }, 60000);

      setMessage("File preview opened successfully.");
    } catch (err) {
      previewWindow.close();

      setMessage(
        err instanceof Error
          ? err.message
          : "Unable to preview this file."
      );
    } finally {
      setBusy(false);
    }
  }

  // DOWNLOAD ONLY WHEN THE OWNER GRANTS DOWNLOAD PERMISSION.
  async function downloadFile() {
    if (!token || !fileInfo || busy) return;

    if (fileInfo.permission.toLowerCase() !== "download") {
      setMessage(
        "The owner has granted view-only access. Download is not permitted."
      );
      return;
    }

    setBusy(true);
    setMessage("Retrieving and decrypting your file...");

    try {
      const response = await fetch(
        `${API}/api/sharing/access/${encodeURIComponent(token)}/download`
      );

      if (!response.ok) {
        const result = await response.json().catch(() => ({}));

        throw new Error(
          result.detail || "Unable to download this file."
        );
      }

      const blob = await response.blob();

      const filename = getFilename(
        response,
        fileInfo.file_name || "shared-file"
      );

      const objectUrl = window.URL.createObjectURL(blob);
      const anchor = document.createElement("a");

      anchor.href = objectUrl;
      anchor.download = filename;

      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();

      window.setTimeout(() => {
        window.URL.revokeObjectURL(objectUrl);
      }, 2000);

      setMessage("File downloaded successfully.");
    } catch (err) {
      setMessage(
        err instanceof Error
          ? err.message
          : "Unable to download this file."
      );
    } finally {
      setBusy(false);
    }
  }

  const canDownload =
    fileInfo?.permission?.toLowerCase() === "download";

  return (
    <main className="guest-page min-h-screen bg-gradient-to-br from-[#eaf7f1] via-[#f4faf7] to-[#eaf4f5] px-4 py-10 text-slate-800">
      <div className="guest-container mx-auto max-w-2xl">

        {/* HEADER */}
        <header className="mb-8 flex items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-gradient-to-br from-[#5145cd] to-[#78834a] text-xl font-bold text-white shadow-sm">
              T
            </div>

            <div>
              <h1 className="text-xl font-bold text-slate-900">
                TrustShare
              </h1>
              <p className="text-xs text-slate-500">
                Secure Guest Access
              </p>
            </div>
          </div>

          <a
            href="/"
            className="rounded-xl border border-[#dcebe3] bg-white px-4 py-2 text-sm font-semibold text-[#5145cd] hover:bg-[#f3f2ff]"
          >
            Home
          </a>
        </header>

        {/* MAIN CARD */}
        <section className="guest-card overflow-hidden rounded-3xl border border-[#dcebe3] bg-white shadow-lg">

          <div className="guest-hero bg-gradient-to-r from-[#5145cd] to-[#78834a] px-7 py-8 text-white">
            <h2 className="mt-2 text-2xl font-bold">
              Shared File Access
            </h2>

            <p className="mt-2 text-sm leading-6 text-white/90">
              Access files securely using the permission granted by the file owner.
            </p>
          </div>

          <div className="p-7">

            {/* LOADING */}
            {loading && (
              <div className="py-10 text-center">
                <div className="mx-auto h-11 w-11 animate-spin rounded-full border-4 border-[#deddf8] border-t-[#5145cd]" />

                <p className="mt-4 text-sm text-slate-600">
                  {message}
                </p>
              </div>
            )}

            {/* ERROR */}
            {!loading && error && (
              <div className="rounded-2xl border border-red-200 bg-red-50 p-5">
                <h3 className="font-bold text-red-800">
                  Unable to access shared file
                </h3>

                <p className="mt-2 text-sm leading-6 text-red-700">
                  {error}
                </p>

                <p className="mt-3 text-xs text-red-600">
                  The link may be invalid, expired or revoked.
                  Contact the file owner if you need access.
                </p>
              </div>
            )}

            {/* VERIFIED FILE */}
            {!loading && !error && fileInfo && (
              <>
                <div className="guest-file rounded-2xl border border-[#dcebe3] bg-[#f4faf7] p-5">

                  <div className="flex items-center gap-3">
                    <div className="flex h-12 w-12 items-center justify-center rounded-xl bg-[#eeeefe] text-2xl">
                      📄
                    </div>

                    <div className="min-w-0">
                      <p className="text-xs font-semibold uppercase tracking-wide text-[#78834a]">
                        Shared document
                      </p>

                      <h3 className="mt-1 break-all font-bold text-slate-900">
                        {fileInfo.file_name}
                      </h3>
                    </div>
                  </div>

                  <div className="mt-4 flex flex-wrap items-center gap-2">
                    <span className="rounded-full bg-[#e8e6ff] px-3 py-1 text-xs font-semibold text-[#5145cd]">
                      {canDownload ? "Download permission" : "View-only permission"}
                    </span>

                    <span className="rounded-full bg-[#e9f2df] px-3 py-1 text-xs font-semibold text-[#68743e]">
                      Link verified
                    </span>
                  </div>

                  {/* THREE ACTIONS */}
                  <div className="mt-6 grid grid-cols-1 gap-3 sm:grid-cols-3">

                    <button
                      type="button"
                      onClick={() => setShowDetails(!showDetails)}
                      className="rounded-xl border border-[#dcebe3] bg-white px-4 py-3 text-sm font-semibold text-slate-700 transition hover:bg-[#f4faf7]"
                    >
                      {showDetails ? "Hide Details" : "View Details"}
                    </button>

                    <button
                      type="button"
                      onClick={previewFile}
                      disabled={busy}
                      className="rounded-xl bg-[#78834a] px-4 py-3 text-sm font-semibold text-white transition hover:bg-[#68743e] disabled:cursor-not-allowed disabled:opacity-50"
                    >
                      Preview
                    </button>

                    <button
                      type="button"
                      onClick={downloadFile}
                      disabled={busy || !canDownload}
                      className="rounded-xl bg-[#5145cd] px-4 py-3 text-sm font-semibold text-white transition hover:bg-[#4035b5] disabled:cursor-not-allowed disabled:opacity-40"
                    >
                      Download
                    </button>

                  </div>

                  {/* DETAILS */}
                  {showDetails && (
                    <div className="mt-5 grid grid-cols-1 gap-4 rounded-xl border border-[#dcebe3] bg-white p-5 sm:grid-cols-2">

                      <div>
                        <p className="text-xs text-slate-500">
                          File name
                        </p>
                        <p className="mt-1 break-all text-sm font-semibold">
                          {fileInfo.file_name}
                        </p>
                      </div>

                      <div>
                        <p className="text-xs text-slate-500">
                          File type
                        </p>
                        <p className="mt-1 break-all text-sm font-semibold">
                          {fileInfo.content_type}
                        </p>
                      </div>

                      <div>
                        <p className="text-xs text-slate-500">
                          File size
                        </p>
                        <p className="mt-1 text-sm font-semibold">
                          {formatSize(fileInfo.file_size)}
                        </p>
                      </div>

                      <div>
                        <p className="text-xs text-slate-500">
                          Permission
                        </p>
                        <p className="mt-1 text-sm font-semibold capitalize text-[#5145cd]">
                          {fileInfo.permission}
                        </p>
                      </div>

                    </div>
                  )}
                </div>

                {/* STATUS MESSAGE */}
                {message && (
                  <div className="mt-5 rounded-xl border border-[#dcebe3] bg-white px-4 py-3 text-sm text-slate-600">
                    {message}
                  </div>
                )}

                {!canDownload && (
                  <p className="mt-4 text-xs leading-5 text-slate-500">
                    Download is disabled because the owner has granted
                    view-only access. You can still view the details and
                    preview the file.
                  </p>
                )}
              </>
            )}

            {/* FOOTER LINKS */}
            <div className="mt-7 flex flex-col gap-3 sm:flex-row">
              <a
                href="/"
                className="flex-1 rounded-xl border border-slate-200 px-5 py-3 text-center text-sm font-semibold text-slate-600 hover:bg-slate-50"
              >
                Back to Home
              </a>

              <a
                href="/login"
                className="flex-1 rounded-xl bg-[#5145cd] px-5 py-3 text-center text-sm font-bold text-white hover:bg-[#4035b5]"
              >
                TrustShare Login
              </a>
            </div>

          </div>
        </section>

        <p className="mt-6 text-center text-xs text-slate-500">
          TrustShare · Secure access with encrypted cloud storage
        </p>

      </div>
    </main>
  );
}