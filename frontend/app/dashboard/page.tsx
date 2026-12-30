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

function getISTDateTimeLocal() {
  const parts = new Intl.DateTimeFormat("en-CA", {
    timeZone: "Asia/Kolkata",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
  }).formatToParts(new Date());

  const values = Object.fromEntries(
    parts.map((part) => [part.type, part.value])
  );

  return `${values.year}-${values.month}-${values.day}T${values.hour}:${values.minute}`;
}

function convertISTToISO(value: string) {
  const [date, time] = value.split("T");
  const [year, month, day] = date.split("-").map(Number);
  const [hour, minute] = time.split(":").map(Number);

  const utcMilliseconds =
    Date.UTC(year, month - 1, day, hour, minute) -
    330 * 60 * 1000;

  return new Date(utcMilliseconds).toISOString();
}

function formatIST(value: string) {
  const normalized = /Z$|[+-]\d{2}:\d{2}$/.test(value)
    ? value
    : `${value}Z`;

  return (
    new Date(normalized).toLocaleString("en-IN", {
      timeZone: "Asia/Kolkata",
      day: "2-digit",
      month: "short",
      year: "numeric",
      hour: "2-digit",
      minute: "2-digit",
      hour12: true,
    }) + " IST"
  );
}

async function readShareResponse(response: Response, fallback: string) {
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    if (response.status === 401) {
      throw new Error("Your session has expired. Please log in again.");
    }
    const detail = data.detail;
    const validation = Array.isArray(detail)
      ? detail.map((item) => item.msg || "Invalid input").join("; ")
      : "";
    throw new Error(
      typeof detail === "string" ? detail : validation || data.message || fallback
    );
  }
  return data;
}

type StoredFile = {
  id: number;
  filename: string;
  file_size: number;
  content_type: string;
  created_at: string;
  folder_id: number | null;
};

type StoredFolder = {
  id: number;
  name: string;
  created_at: string;
};

type Activity = {
  id: number;
  action: string;
  description: string;
  file_id: number | null;
  folder_id: number | null;
  created_at: string;
};

type ShareRecord = {
  share_id: number;
  file_id: number;
  file_name: string | null;
  recipient_user_id?: number | null;
  recipient_email?: string | null;
  share_type?: string;
  permission: string;
  expires_at: string | null;
  is_revoked: boolean;
  is_expired: boolean;
  is_active: boolean;
  status: string;
  created_at: string;
};

type ReceivedShare = {
  share_id: number;
  file_id: number;
  file_name: string;
  content_type: string;
  file_size: number;
  shared_by: string;
  shared_by_email: string;
  permission: string;
  expires_at: string | null;
  is_revoked: boolean;
  is_active: boolean;
  created_at: string;
};

type NotificationRecord = {
  id: number;
  title: string;
  message: string;
  notification_type: string;
  is_read: boolean;
  reference_type: string | null;
  reference_id: number | null;
  created_at: string;
};

export default function Dashboard() {
  const [files, setFiles] = useState<StoredFile[]>([]);
  const [folders, setFolders] = useState<StoredFolder[]>([]);
  const [activities, setActivities] = useState<Activity[]>([]);
  const [shares, setShares] = useState<ShareRecord[]>([]);
  const [receivedShares, setReceivedShares] = useState<ReceivedShare[]>([]);
  const [notifications, setNotifications] = useState<NotificationRecord[]>([]);
  const [unreadNotificationCount, setUnreadNotificationCount] = useState(0);
  const [notificationOpen, setNotificationOpen] = useState(false);
  const [notificationLoading, setNotificationLoading] = useState(false);

  const [menuOpen, setMenuOpen] = useState(false);
  const [activeSection, setActiveSection] = useState("overview");

  const [search, setSearch] = useState("");
  const [folderName, setFolderName] = useState("");
  const [message, setMessage] = useState("");
  const [loading, setLoading] = useState(true);
  const [receivedLoading, setReceivedLoading] = useState(true);

  const [selectedShareFile, setSelectedShareFile] =
    useState<StoredFile | null>(null);

  const [sharePermission, setSharePermission] = useState("download");
  const [shareExpiry, setShareExpiry] = useState("");
  const [recipientEmail, setRecipientEmail] = useState("");

  const [emailSharing, setEmailSharing] = useState(false);
  const [directSharing, setDirectSharing] = useState(false);
  const [generatedShareLink, setGeneratedShareLink] = useState("");
  const [creatingShare, setCreatingShare] = useState(false);
  const [shareFeedback, setShareFeedback] = useState<{
    text: string;
    error: boolean;
  } | null>(null);

  const token =
    typeof window !== "undefined"
      ? sessionStorage.getItem("access_token")
      : null;

  // LOGOUT
  function handleLogout() {
    sessionStorage.removeItem("access_token");
    window.location.replace("/login");
  }

  // LOAD NOTIFICATIONS
  async function loadNotifications(showLoader = false) {
    if (!token) return;

    if (showLoader) setNotificationLoading(true);

    try {
      const response = await fetch(`${API}/api/notifications/`, {
        headers: { Authorization: `Bearer ${token}` },
        cache: "no-store",
      });

      if (!response.ok) {
        throw new Error("Unable to load notifications.");
      }

      const data = await response.json();
      const notificationList = Array.isArray(data)
        ? data
        : data.notifications || [];

      setNotifications(notificationList);
      setUnreadNotificationCount(
        typeof data.unread_count === "number"
          ? data.unread_count
          : notificationList.filter(
              (item: NotificationRecord) => !item.is_read
            ).length
      );
    } catch (error) {
      console.error("Error loading notifications:", error);
    } finally {
      if (showLoader) setNotificationLoading(false);
    }
  }

  // MARK ONE NOTIFICATION AS READ
  async function markNotificationRead(notificationId: number) {
    if (!token) return;

    try {
      const response = await fetch(
        `${API}/api/notifications/${notificationId}/read`,
        {
          method: "PATCH",
          headers: { Authorization: `Bearer ${token}` },
        }
      );

      if (!response.ok) {
        throw new Error("Unable to update notification.");
      }

      setNotifications((current) =>
        current.map((item) =>
          item.id === notificationId ? { ...item, is_read: true } : item
        )
      );

      setUnreadNotificationCount((current) => Math.max(0, current - 1));
    } catch (error) {
      console.error("Error marking notification as read:", error);
    }
  }

  // MARK ALL NOTIFICATIONS AS READ
  async function markAllNotificationsRead() {
    if (!token || unreadNotificationCount === 0) return;

    try {
      const response = await fetch(`${API}/api/notifications/read-all`, {
        method: "PATCH",
        headers: { Authorization: `Bearer ${token}` },
      });

      if (!response.ok) {
        throw new Error("Unable to mark all notifications as read.");
      }

      setNotifications((current) =>
        current.map((item) => ({ ...item, is_read: true }))
      );

      setUnreadNotificationCount(0);
    } catch (error) {
      console.error("Error marking all notifications as read:", error);
    }
  }

  // LOAD MY FILES
  async function loadFiles() {
    if (!token) return;

    try {
      const response = await fetch(`${API}/api/files/`, {
        headers: { Authorization: `Bearer ${token}` },
      });

      if (!response.ok) {
        throw new Error("Unable to load files.");
      }

      const data = await response.json();

      setFiles(
        data.map((file: any) => ({
          ...file,
          filename: file.filename ?? file.original_filename,
          folder_id: file.folder_id ?? null,
        }))
      );
    } catch {
      setMessage("Could not load files.");
    } finally {
      setLoading(false);
    }
  }

  // LOAD FOLDERS
  async function loadFolders() {
    if (!token) return;

    try {
      const response = await fetch(`${API}/api/files/folders`, {
        headers: { Authorization: `Bearer ${token}` },
      });

      if (!response.ok) {
        throw new Error("Unable to load folders.");
      }

      setFolders(await response.json());
    } catch {
      setMessage("Could not load folders.");
    }
  }

  // LOAD ACTIVITY
  async function loadActivity() {
    if (!token) return;

    try {
      const response = await fetch(`${API}/api/files/activity`, {
        headers: { Authorization: `Bearer ${token}` },
      });

      if (!response.ok) {
        throw new Error("Unable to load activity.");
      }

      setActivities(await response.json());
    } catch (error) {
      console.error("Error loading activity:", error);
    }
  }

  // LOAD FILES SHARED BY ME
  async function loadShares() {
    if (!token) return;

    try {
      const response = await fetch(`${API}/api/sharing/my-shares`, {
        headers: { Authorization: `Bearer ${token}` },
      });

      if (!response.ok) {
        throw new Error("Unable to load shared files.");
      }

      const data = await response.json();

      setShares(Array.isArray(data) ? data : data.shares || []);
    } catch {
      setMessage("Could not load shared files.");
    }
  }

  // LOAD FILES SHARED WITH ME
  async function loadReceivedShares() {
    if (!token) return;

    try {
      setReceivedLoading(true);

      const response = await fetch(
        `${API}/api/sharing/shared-with-me`,
        {
          headers: { Authorization: `Bearer ${token}` },
        }
      );

      if (!response.ok) {
        throw new Error("Unable to load files shared with you.");
      }

      const data = await response.json();

      setReceivedShares(
        Array.isArray(data)
          ? data
          : data.shared_files || []
      );
    } catch (error) {
      console.error("Error loading received shares:", error);
      setMessage("Could not load files shared with you.");
    } finally {
      setReceivedLoading(false);
    }
  }

  // INITIAL LOAD
  useEffect(() => {
    if (!token) {
      window.location.replace("/login");
      return;
    }

    loadFiles();
    loadFolders();
    loadActivity();
    loadShares();
    loadReceivedShares();
    loadNotifications(true);
  }, []);

  // Recheck authentication when returning from the browser back/forward cache.
  useEffect(() => {
    function checkSession() {
      if (!sessionStorage.getItem("access_token")) {
        window.location.replace("/login");
      }
    }

    window.addEventListener("pageshow", checkSession);
    return () => window.removeEventListener("pageshow", checkSession);
  }, []);

  // Refresh newly received shares whenever this section is opened.
  useEffect(() => {
    if (token && activeSection === "received") {
      void loadReceivedShares();
    }
  }, [activeSection]);

  // REFRESH NOTIFICATIONS PERIODICALLY
  useEffect(() => {
    if (!token) return;

    const interval = window.setInterval(() => {
      loadNotifications();
    }, 30000);

    return () => window.clearInterval(interval);
  }, []);

  // UPLOAD FILE
  async function uploadFile(event: React.ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    if (!file || !token) return;

    const allowedTypes = [
      "application/pdf",
      "image/png",
      "image/jpeg",
      "text/plain",
    ];

    if (!allowedTypes.includes(file.type)) {
      setMessage("Only PDF, PNG, JPG and TXT files are supported.");
      event.target.value = "";
      return;
    }

    if (file.size > 10 * 1024 * 1024) {
      setMessage("File size must not exceed 10 MB.");
      event.target.value = "";
      return;
    }

    const formData = new FormData();
    formData.append("uploaded_file", file);

    setMessage("Uploading and encrypting file...");

    try {
      const response = await fetch(`${API}/api/files/upload`, {
        method: "POST",
        headers: { Authorization: `Bearer ${token}` },
        body: formData,
      });

      const result = await response.json();

      if (!response.ok) {
        throw new Error(result.detail || "Upload failed.");
      }

      setMessage("File uploaded and encrypted successfully.");
      await Promise.all([loadFiles(), loadActivity()]);
    } catch (error) {
      setMessage(
        error instanceof Error ? error.message : "Upload failed."
      );
    } finally {
      event.target.value = "";
    }
  }

  // CREATE FOLDER
  async function createFolder(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();

    if (!folderName.trim() || !token) return;

    try {
      const response = await fetch(`${API}/api/files/folders`, {
        method: "POST",
        headers: {
          Authorization: `Bearer ${token}`,
          "Content-Type": "application/json",
        },
        body: JSON.stringify({ name: folderName.trim() }),
      });

      const result = await response.json();

      if (!response.ok) {
        throw new Error(result.detail || "Could not create folder.");
      }

      setFolderName("");
      setMessage("Folder created successfully.");
      await Promise.all([loadFolders(), loadActivity()]);
    } catch (error) {
      setMessage(
        error instanceof Error ? error.message : "Could not create folder."
      );
    }
  }

  // DELETE FOLDER
  async function deleteFolder(folderId: number) {
    if (!token || !window.confirm("Delete this folder?")) return;

    try {
      const response = await fetch(`${API}/api/files/folders/${folderId}`, {
        method: "DELETE",
        headers: { Authorization: `Bearer ${token}` },
      });

      const result = await response.json();

      if (!response.ok) {
        throw new Error(result.detail || "Could not delete folder.");
      }

      setMessage("Folder deleted successfully.");
      await Promise.all([loadFolders(), loadFiles(), loadActivity()]);
    } catch (error) {
      setMessage(
        error instanceof Error ? error.message : "Could not delete folder."
      );
    }
  }

  // RENAME FILE
  async function renameFile(fileId: number, currentName: string) {
    if (!token) return;

    const nextName = window.prompt("Enter the new file name:", currentName);

    if (!nextName || !nextName.trim() || nextName === currentName) return;

    try {
      const response = await fetch(`${API}/api/files/${fileId}/rename`, {
        method: "PATCH",
        headers: {
          Authorization: `Bearer ${token}`,
          "Content-Type": "application/json",
        },
        body: JSON.stringify({ new_name: nextName.trim() }),
      });

      const result = await response.json();

      if (!response.ok) {
        throw new Error(result.detail || "Could not rename file.");
      }

      setMessage("File renamed successfully.");
      await Promise.all([loadFiles(), loadActivity()]);
    } catch (error) {
      setMessage(
        error instanceof Error ? error.message : "Could not rename file."
      );
    }
  }

  // DELETE FILE
  async function deleteFile(fileId: number) {
    if (!token || !window.confirm("Are you sure you want to delete this file?")) {
      return;
    }

    try {
      const response = await fetch(`${API}/api/files/${fileId}`, {
        method: "DELETE",
        headers: { Authorization: `Bearer ${token}` },
      });

      const result = await response.json();

      if (!response.ok) {
        throw new Error(result.detail || "Could not delete file.");
      }

      setMessage("File deleted successfully.");
      await Promise.all([loadFiles(), loadShares(), loadActivity()]);
    } catch (error) {
      setMessage(
        error instanceof Error ? error.message : "Could not delete file."
      );
    }
  }

  // DOWNLOAD FILE
  async function downloadFile(fileId: number, filename: string) {
    if (!token) {
      setMessage("Please log in again.");
      return;
    }

    try {
      const response = await fetch(`${API}/api/files/download/${fileId}`, {
        headers: { Authorization: `Bearer ${token}` },
      });

      if (!response.ok) {
        const result = await response.json().catch(() => ({}));
        throw new Error(result.detail || "Download failed.");
      }

      const blob = await response.blob();
      const url = window.URL.createObjectURL(blob);
      const link = document.createElement("a");

      link.href = url;
      link.download = filename;
      document.body.appendChild(link);
      link.click();
      link.remove();

      window.setTimeout(() => {
        window.URL.revokeObjectURL(url);
      }, 1000);

      setMessage("File downloaded successfully.");
      loadActivity();
    } catch (error) {
      setMessage(
        error instanceof Error ? error.message : "Download failed."
      );
    }
  }

  // PREVIEW FILE
  async function previewFile(
    fileId: number,
    filename: string,
    contentType: string
  ) {
    if (!token) {
      setMessage("Please log in again.");
      return;
    }

    // Open the tab immediately to avoid popup blockers.
    const previewWindow = window.open("", "_blank");

    if (!previewWindow) {
      setMessage("Please allow pop-ups to preview this file.");
      return;
    }

    try {
      previewWindow.document.title = `Loading ${filename}...`;
      previewWindow.document.body.innerHTML =
        "<p style='font-family:Arial;padding:24px'>Loading secure preview...</p>";

      const response = await fetch(`${API}/api/files/download/${fileId}`, {
        headers: { Authorization: `Bearer ${token}` },
      });

      if (!response.ok) {
        const result = await response.json().catch(() => ({}));
        throw new Error(result.detail || "Preview failed.");
      }

      const blob = await response.blob();
      const previewBlob = new Blob([blob], {
        type: contentType || blob.type || "application/octet-stream",
      });
      const previewUrl = window.URL.createObjectURL(previewBlob);

      previewWindow.location.href = previewUrl;

      window.setTimeout(() => {
        window.URL.revokeObjectURL(previewUrl);
      }, 60000);

      loadActivity();
    } catch (error) {
      previewWindow.close();
      setMessage(
        error instanceof Error ? error.message : "Preview failed."
      );
    }
  }

  // Received files must use the share ID, not the owner's file ID.
  async function openReceivedFile(
    share: ReceivedShare,
    mode: "preview" | "download"
  ) {
    if (!token) {
      setMessage("Please log in again.");
      return;
    }
    if (!share.is_active || share.is_revoked) {
      setMessage("This share is no longer active.");
      return;
    }
    if (mode === "download" && share.permission !== "download") {
      setMessage("The owner has not granted download permission.");
      return;
    }

    const previewWindow = mode === "preview" ? window.open("", "_blank") : null;
    if (mode === "preview" && !previewWindow) {
      setMessage("Please allow pop-ups to preview this file.");
      return;
    }

    try {
      if (previewWindow) {
        previewWindow.opener = null;
        previewWindow.document.title = "Loading secure preview...";
        previewWindow.document.body.textContent = "Loading secure preview...";
      }

      const response = await fetch(
        `${API}/api/sharing/received/${share.share_id}/${mode}`,
        { headers: { Authorization: `Bearer ${token}` }, cache: "no-store" }
      );

      if (!response.ok) {
        await readShareResponse(response, "Could not access the shared file.");
      }

      const blob = await response.blob();
      // Trust only supported preview media types, never execute active HTML.
      const media = (blob.type || share.content_type || "").split(";")[0].toLowerCase();
      if (mode === "preview" && !["application/pdf", "image/png", "image/jpeg", "text/plain"].includes(media)) {
        throw new Error("This file type cannot be previewed in the browser.");
      }
      const url = window.URL.createObjectURL(
        mode === "preview" ? new Blob([blob], { type: media }) : blob
      );

      if (previewWindow) {
        previewWindow.location.replace(url);
      } else {
        const link = document.createElement("a");
        link.href = url;
        link.download = share.file_name || "shared-file";
        document.body.appendChild(link);
        link.click();
        link.remove();
        setMessage("Shared file downloaded successfully.");
      }
      window.setTimeout(() => window.URL.revokeObjectURL(url), 60000);
    } catch (error) {
      previewWindow?.close();
      setMessage(error instanceof Error ? error.message : "Could not access the shared file.");
      void loadReceivedShares();
    }
  }

  // MOVE FILE TO FOLDER
  async function moveFile(fileId: number, folderId: number | null) {
    if (!token) return;

    try {
      const response = await fetch(`${API}/api/files/${fileId}/move`, {
        method: "PATCH",
        headers: {
          Authorization: `Bearer ${token}`,
          "Content-Type": "application/json",
        },
        body: JSON.stringify({ folder_id: folderId }),
      });

      const result = await response.json();

      if (!response.ok) {
        throw new Error(result.detail || "Could not move file.");
      }

      setMessage("File moved successfully.");
      await Promise.all([loadFiles(), loadActivity()]);
    } catch (error) {
      setMessage(
        error instanceof Error ? error.message : "Could not move file."
      );
    }
  }

  // OPEN SHARE FORM
  function openShareForm(file: StoredFile) {
    setSelectedShareFile(file);
    setShareFeedback(null);
    setSharePermission("download");
    setShareExpiry("");
    setRecipientEmail("");
    setGeneratedShareLink("");
  }

  // CLOSE SHARE FORM
  function closeShareForm() {
    if (creatingShare || directSharing || emailSharing) return;
    setSelectedShareFile(null);
    setShareFeedback(null);
    setRecipientEmail("");
    setShareExpiry("");
    setGeneratedShareLink("");
  }

  // CREATE SHARE LINK
  async function createShareLink() {
    if (!selectedShareFile || !token) return;

    setCreatingShare(true);
    setShareFeedback(null);
    setGeneratedShareLink("");
    setMessage("");

    try {
      const response = await fetch(
        `${API}/api/sharing/create/${selectedShareFile.id}`,
        {
          method: "POST",
          headers: {
            Authorization: `Bearer ${token}`,
            "Content-Type": "application/json",
          },
          body: JSON.stringify({
            permission: sharePermission,
            expires_at: shareExpiry ? convertISTToISO(shareExpiry) : null,
          }),
        }
      );

      const result = await readShareResponse(response, "Could not create share link.");
      const shareToken = result.share_token;
      if (typeof shareToken !== "string" || !shareToken.trim()) {
        throw new Error("The server did not return a valid share token.");
      }
      const link = new URL("/guest-access", window.location.origin);
      link.searchParams.set("token", shareToken);
      setGeneratedShareLink(link.toString());
      setShareFeedback({ text: "Share link created successfully.", error: false });
      setMessage("Share link created successfully.");

      await Promise.all([loadShares(), loadActivity()]);
    } catch (error) {
      setShareFeedback({
        text: error instanceof Error ? error.message : "Could not create share link.",
        error: true,
      });
    } finally {
      setCreatingShare(false);
    }
  }

  // SHARE WITH TRUSTSHARE USER
  async function shareWithTrustShareUser() {
    if (!selectedShareFile || !token || !recipientEmail.trim()) return;

    setDirectSharing(true);
    setShareFeedback(null);
    setMessage("");

    try {
      const response = await fetch(
        `${API}/api/sharing/direct/${selectedShareFile.id}`,
        {
          method: "POST",
          headers: {
            Authorization: `Bearer ${token}`,
            "Content-Type": "application/json",
          },
          body: JSON.stringify({
            recipient_email: recipientEmail.trim(),
            permission: sharePermission,
            expires_at: shareExpiry ? convertISTToISO(shareExpiry) : null,
          }),
        }
      );

      await readShareResponse(response, "Could not share with user.");

      setShareFeedback({ text: "File shared with the TrustShare user successfully.", error: false });
      setMessage("File shared with the TrustShare user successfully.");
      setRecipientEmail("");

      await Promise.all([
        loadShares(),
        loadActivity(),
        loadReceivedShares(),
      ]);
    } catch (error) {
      setShareFeedback({
        text: error instanceof Error ? error.message : "Could not share with user.",
        error: true,
      });
    } finally {
      setDirectSharing(false);
    }
  }

  // SEND EXTERNAL EMAIL INVITATION
  async function sendShareEmail() {
    if (!selectedShareFile || !token || !recipientEmail.trim()) return;

    setEmailSharing(true);
    setShareFeedback(null);
    setMessage("");

    try {
      const response = await fetch(
        `${API}/api/sharing/email/${selectedShareFile.id}`,
        {
          method: "POST",
          headers: {
            Authorization: `Bearer ${token}`,
            "Content-Type": "application/json",
          },
          body: JSON.stringify({
            recipient_email: recipientEmail.trim(),
            permission: sharePermission,
            expires_at: shareExpiry ? convertISTToISO(shareExpiry) : null,
          }),
        }
      );

      await readShareResponse(response, "Could not send email invitation.");

      setShareFeedback({ text: "External email invitation sent successfully.", error: false });
      setMessage("External email invitation sent successfully.");
      setRecipientEmail("");
      await Promise.all([loadShares(), loadActivity()]);
    } catch (error) {
      setShareFeedback({
        text: error instanceof Error ? error.message : "Could not send email invitation.",
        error: true,
      });
    } finally {
      setEmailSharing(false);
    }
  }

  // REVOKE SHARE
  async function revokeShare(shareId: number) {
    if (!token || !window.confirm("Revoke this share link?")) return;

    try {
      const response = await fetch(`${API}/api/sharing/${shareId}`, {
        method: "DELETE",
        headers: { Authorization: `Bearer ${token}` },
      });

      const result = await response.json();

      if (!response.ok) {
        throw new Error(result.detail || "Could not revoke share.");
      }

      setMessage("Share revoked successfully.");
      await Promise.all([loadShares(), loadActivity()]);
    } catch (error) {
      setMessage(
        error instanceof Error ? error.message : "Could not revoke share."
      );
    }
  }

  // COPY SHARE LINK
  async function copyShareLink() {
    if (!generatedShareLink) return;

    try {
      await navigator.clipboard.writeText(generatedShareLink);
      setShareFeedback({ text: "Share link copied to clipboard.", error: false });
      setMessage("Share link copied to clipboard.");
    } catch {
      const field = document.getElementById("generated-share-link") as HTMLInputElement | null;
      field?.focus();
      field?.select();
      setShareFeedback({ text: "Clipboard access is unavailable. Press Ctrl+C to copy the selected link.", error: true });
    }
  }

  // FORMAT FILE SIZE
  function formatSize(bytes: number) {
    if (!Number.isFinite(bytes) || bytes <= 0) return "0 KB";

    return bytes < 1024 * 1024
      ? `${(bytes / 1024).toFixed(1)} KB`
      : `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
  }

  // CALCULATE TOTAL STORAGE USED
  const totalStorage = files.reduce(
    (total, file) => total + (Number(file.file_size) || 0),
    0
  );

  const activeShares = shares.filter(
    (share) => share.is_active
  ).length;

  const activeReceivedShares = receivedShares.filter(
    (share) => share.is_active && !share.is_revoked
  ).length;

  return (
    <main className="dashboard">
      {/* HEADER */}
      <header className="dashboard-header">
        <div>
          <h1>TrustShare</h1>
          <p>Secure File-Sharing Dashboard</p>
        </div>

        <div
          className="header-actions"
          style={{
            display: "flex",
            alignItems: "center",
            gap: "14px",
            position: "relative",
          }}
        >
          <div style={{ position: "relative" }}>
            <button
              type="button"
              onClick={() => {
                const nextOpen = !notificationOpen;
                setNotificationOpen(nextOpen);
                if (nextOpen) loadNotifications(true);
              }}
              aria-label={`Notifications${
                unreadNotificationCount > 0
                  ? `, ${unreadNotificationCount} unread`
                  : ""
              }`}
              aria-expanded={notificationOpen}
              style={{
                position: "relative",
                width: "44px",
                height: "44px",
                display: "inline-flex",
                alignItems: "center",
                justifyContent: "center",
                border: "1px solid rgba(120, 131, 74, 0.28)",
                borderRadius: "12px",
                background: "#f0f8f4",
                color: "#5145cd",
                cursor: "pointer",
                fontSize: "22px",
                padding: 0,
              }}
            >
              <span aria-hidden="true">🔔</span>

              <span
                aria-hidden="true"
                style={{
                  position: "absolute",
                  top: "8px",
                  right: "9px",
                  width: "7px",
                  height: "7px",
                  borderRadius: "50%",
                  background:
                    unreadNotificationCount > 0 ? "#e05252" : "transparent",
                }}
              />

              {unreadNotificationCount > 0 && (
                <span
                  style={{
                    position: "absolute",
                    top: "-7px",
                    right: "-7px",
                    minWidth: "19px",
                    height: "19px",
                    padding: "0 4px",
                    borderRadius: "999px",
                    background: "#e05252",
                    color: "#ffffff",
                    fontSize: "11px",
                    fontWeight: 700,
                    lineHeight: "19px",
                    textAlign: "center",
                    boxSizing: "border-box",
                  }}
                >
                  {unreadNotificationCount > 99
                    ? "99+"
                    : unreadNotificationCount}
                </span>
              )}
            </button>

            {notificationOpen && (
              <div
                role="dialog"
                aria-label="Notifications"
                style={{
                  position: "absolute",
                  top: "54px",
                  right: 0,
                  width: "min(380px, calc(100vw - 32px))",
                  maxHeight: "min(520px, 75vh)",
                  overflowY: "auto",
                  zIndex: 1200,
                  background: "#ffffff",
                  color: "#24352f",
                  border: "1px solid #dcebe3",
                  borderRadius: "14px",
                  boxShadow: "0 16px 40px rgba(27, 55, 43, 0.18)",
                }}
              >
                <div
                  style={{
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "space-between",
                    gap: "12px",
                    padding: "16px",
                    borderBottom: "1px solid #e8f0eb",
                  }}
                >
                  <div>
                    <h3
                      style={{
                        margin: 0,
                        color: "#5145cd",
                        fontSize: "16px",
                      }}
                    >
                      Notifications
                    </h3>

                    <p
                      style={{
                        margin: "4px 0 0",
                        color: "#718078",
                        fontSize: "12px",
                      }}
                    >
                      {unreadNotificationCount} unread
                    </p>
                  </div>

                  <button
                    type="button"
                    onClick={markAllNotificationsRead}
                    disabled={unreadNotificationCount === 0}
                  >
                    Mark all as read
                  </button>
                </div>

                {notificationLoading && notifications.length === 0 ? (
                  <p
                    style={{
                      padding: "20px",
                      margin: 0,
                      color: "#718078",
                      textAlign: "center",
                    }}
                  >
                    Loading notifications...
                  </p>
                ) : notifications.length === 0 ? (
                  <div
                    style={{
                      padding: "28px 18px",
                      textAlign: "center",
                    }}
                  >
                    <div style={{ fontSize: "28px", marginBottom: "8px" }}>
                      🔔
                    </div>

                    <p
                      style={{
                        margin: 0,
                        color: "#52645a",
                        fontWeight: 600,
                      }}
                    >
                      You’re all caught up
                    </p>

                    <p
                      style={{
                        margin: "5px 0 0",
                        color: "#8a9890",
                        fontSize: "12px",
                      }}
                    >
                      New notifications will appear here.
                    </p>
                  </div>
                ) : (
                  <div>
                    {notifications.map((notification) => (
                      <div
                        key={notification.id}
                        style={{
                          display: "flex",
                          alignItems: "flex-start",
                          gap: "10px",
                          padding: "13px 15px",
                          borderBottom: "1px solid #eef3ef",
                          background: notification.is_read
                            ? "#ffffff"
                            : "#f3faf6",
                        }}
                      >
                        <span
                          aria-hidden="true"
                          style={{
                            width: "9px",
                            height: "9px",
                            marginTop: "6px",
                            flexShrink: 0,
                            borderRadius: "50%",
                            background: notification.is_read
                              ? "#d7e1db"
                              : "#78834a",
                          }}
                        />

                        <div style={{ flex: 1, minWidth: 0 }}>
                          <p
                            style={{
                              margin: 0,
                              color: "#263b30",
                              fontWeight: 650,
                              fontSize: "13px",
                            }}
                          >
                            {notification.title}
                          </p>

                          <p
                            style={{
                              margin: "5px 0 7px",
                              color: "#617168",
                              fontSize: "12px",
                              lineHeight: 1.5,
                              overflowWrap: "anywhere",
                            }}
                          >
                            {notification.message}
                          </p>

                          <p
                            style={{
                              margin: 0,
                              color: "#929e97",
                              fontSize: "10px",
                            }}
                          >
                            {formatIST(notification.created_at)}
                          </p>

                          {!notification.is_read && (
                            <button
                              type="button"
                              onClick={() =>
                                markNotificationRead(notification.id)
                              }
                              style={{
                                marginTop: "7px",
                                padding: 0,
                                border: 0,
                                background: "transparent",
                                color: "#5145cd",
                                fontSize: "11px",
                                fontWeight: 600,
                                cursor: "pointer",
                              }}
                            >
                              Mark as read
                            </button>
                          )}
                        </div>
                      </div>
                    ))}
                  </div>
                )}

                <div
                  style={{
                    padding: "10px 15px",
                    textAlign: "center",
                    background: "#fbfdfb",
                  }}
                >
                  <button
                    type="button"
                    onClick={() => loadNotifications(true)}
                  >
                    Refresh notifications
                  </button>
                </div>
              </div>
            )}
          </div>

          <button
  type="button"
  className="home-button"
  onClick={() => {
    setActiveSection("overview");
    setMenuOpen(false);
    window.scrollTo({ top: 0, behavior: "smooth" });
  }}
>
  Home
</button>
          <button
            type="button"
            className="logout-button"
            onClick={handleLogout}
            aria-label="Log out of TrustShare"
          >
            Logout
          </button>
        </div>
      </header>

      {/* WELCOME */}
      <section className="welcome">
        <h2>My Dashboard</h2>
        <p>Manage your files securely in one place.</p>
      </section>

      {/* CLICK-TO-OPEN DASHBOARD MENU */}
      <div className="dashboard-menu-wrap">
        <button
          type="button"
          className="menu-toggle"
          aria-expanded={menuOpen}
          aria-controls="dashboard-menu"
          onClick={() => setMenuOpen((open) => !open)}
        >
          <span className="menu-toggle-icon">
            {menuOpen ? "✕" : "☰"}
          </span>

          <span>
            {menuOpen ? "Close menu" : "Explore dashboard"}
          </span>

          <span className="menu-chevron">
            {menuOpen ? "▲" : "▼"}
          </span>
        </button>

        {menuOpen && (
          <nav
            id="dashboard-menu"
            className="dashboard-menu"
            aria-label="Dashboard sections"
          >
            {[
              ["overview", "Overview", "🏡", "violet"],
              ["upload", "Upload file", "⬆️", "blue"],
              ["folders", "My folders", "📁", "green"],
              ["files", "My files", "📄", "orange"],
              ["received", "Shared with me", "📥", "pink"],
              ["shares", "My shared files", "🔗", "teal"],
              ["activity", "Recent activity", "🕘", "gold"],
            ].map(([section, label, symbol, colour]) => (
              <button
                key={section}
                type="button"
                className={`menu-item menu-${colour} ${
                  activeSection === section ? "selected" : ""
                }`}
                onClick={() => {
                  setActiveSection(section);
                  setMenuOpen(false);
                }}
              >
                <span className="menu-item-icon">{symbol}</span>
                <span>{label}</span>

                {activeSection === section && (
                  <span className="menu-item-check">✓</span>
                )}
              </button>
            ))}
          </nav>
        )}
      </div>

      {message && <p className="message" role="status" aria-live="polite">{message}</p>}

      {/* OVERVIEW */}
      {activeSection === "overview" && (
        <>
          <section className="overview-banner">
            <div>
              <span className="eyebrow">YOUR SECURE WORKSPACE</span>
              <h2>Everything important, at a glance.</h2>
              <p>
                Your files are protected, organised and ready to share
                securely.
              </p>
            </div>

            <div className="overview-art" aria-hidden="true">
              🔐
            </div>
          </section>

          <section className="stats">
            <div className="stat-card">
              <h3>Total Files</h3>
              <p>{files.length}</p>
            </div>

            <div className="stat-card">
              <h3>Storage Used</h3>
              <p>{formatSize(totalStorage)}</p>
            </div>

            <div className="stat-card">
              <h3>File Limit</h3>
              <p>10 MB / file</p>
            </div>

            <div className="stat-card">
              <h3>Active Share Links</h3>
              <p>{activeShares}</p>
            </div>

            <div className="stat-card">
              <h3>Shared With Me</h3>
              <p>{activeReceivedShares}</p>
            </div>
          </section>
          <section className="overview-actions" aria-label="Quick actions">
            <div className="overview-actions-heading">
              <div>
                <span className="eyebrow-small">GET THINGS DONE</span>
                <h3>Quick actions</h3>
                <p>Jump straight to the things you do most.</p>
              </div>
            </div>
            <div className="quick-action-grid">
              <button type="button" className="quick-action quick-upload" onClick={() => { setActiveSection("upload"); setMenuOpen(false); }}>
                <span className="quick-action-icon" aria-hidden="true">↥</span>
                <span><strong>Upload a file</strong><small>Add a document securely</small></span>
                <span className="quick-action-arrow" aria-hidden="true">→</span>
              </button>
              <button type="button" className="quick-action quick-files" onClick={() => { setActiveSection("files"); setMenuOpen(false); }}>
                <span className="quick-action-icon" aria-hidden="true">▤</span>
                <span><strong>Browse my files</strong><small>Find, preview and manage files</small></span>
                <span className="quick-action-arrow" aria-hidden="true">→</span>
              </button>
              <button type="button" className="quick-action quick-shares" onClick={() => { setActiveSection("shares"); setMenuOpen(false); }}>
                <span className="quick-action-icon" aria-hidden="true">↗</span>
                <span><strong>Manage sharing</strong><small>Review links and permissions</small></span>
                <span className="quick-action-arrow" aria-hidden="true">→</span>
              </button>
            </div>
          </section>
        </>
      )}

      {/* UPLOAD FILE */}
      {activeSection === "upload" && (
        <section id="section-upload" className="upload-section">
          <h2>Upload a File</h2>

          <p>
            Supported formats: PDF, PNG, JPG and TXT. Maximum 10 MB.
            Files are encrypted before cloud storage.
          </p>

          <label className="upload-button">
            <span>⬆️ Choose a file to upload</span>
            <input
              type="file"
              accept=".pdf,.png,.jpg,.jpeg,.txt"
              onChange={uploadFile}
            />
          </label>
        </section>
      )}

      {/* MY FOLDERS */}
      {activeSection === "folders" && (
        <section id="section-folders" className="files-section">
          <h2>My Folders</h2>

          <form onSubmit={createFolder}>
            <input
              type="text"
              placeholder="Enter folder name..."
              value={folderName}
              onChange={(event) => setFolderName(event.target.value)}
            />

            <button type="submit">Create Folder</button>
          </form>

          {folders.length === 0 ? (
            <p>No folders created yet.</p>
          ) : (
            <div className="table-wrapper">
              <table>
                <thead>
                  <tr>
                    <th>Folder Name</th>
                    <th>Created (IST)</th>
                    <th>Action</th>
                  </tr>
                </thead>

                <tbody>
                  {folders.map((folder) => (
                    <tr key={folder.id}>
                      <td>{folder.name}</td>
                      <td>{formatIST(folder.created_at)}</td>
                      <td>
                        <button
                          type="button"
                          onClick={() => deleteFolder(folder.id)}
                        >
                          Delete
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}

      {/* MY FILES */}
      {activeSection === "files" && (
        <section id="section-files" className="files-section">
          <div className="files-heading">
            <h2>My Files</h2>

            <input
              type="text"
              placeholder="Search files..."
              value={search}
              onChange={(event) => setSearch(event.target.value)}
            />
          </div>

          {loading ? (
            <p>Loading files...</p>
          ) : files.length === 0 ? (
            <p>No files uploaded yet.</p>
          ) : (
            <div className="table-wrapper">
              <table>
                <thead>
                  <tr>
                    <th>File Name</th>
                    <th>Size</th>
                    <th>Uploaded (IST)</th>
                    <th>Folder</th>
                    <th>Actions</th>
                  </tr>
                </thead>

                <tbody>
                  {files
                    .filter((file) =>
                      file.filename.toLowerCase().includes(search.toLowerCase())
                    )
                    .map((file) => (
                      <tr key={file.id}>
                        <td>{file.filename}</td>
                        <td>{formatSize(file.file_size)}</td>
                        <td>{formatIST(file.created_at)}</td>

                        <td>
                          <select
                            value={file.folder_id ?? ""}
                            onChange={(event) =>
                              moveFile(
                                file.id,
                                event.target.value
                                  ? Number(event.target.value)
                                  : null
                              )
                            }
                          >
                            <option value="">No folder</option>

                            {folders.map((folder) => (
                              <option key={folder.id} value={folder.id}>
                                {folder.name}
                              </option>
                            ))}
                          </select>
                        </td>

                        <td>
                          <div className="file-actions">
                            <button
                              type="button"
                              onClick={() =>
                                previewFile(
                                  file.id,
                                  file.filename,
                                  file.content_type
                                )
                              }
                            >
                              Preview
                            </button>

                            <button
                              type="button"
                              onClick={() =>
                                downloadFile(file.id, file.filename)
                              }
                            >
                              Download
                            </button>

                            <button
                              type="button"
                              onClick={() => renameFile(file.id, file.filename)}
                            >
                              Rename
                            </button>

                            <button
                              type="button"
                              onClick={() => openShareForm(file)}
                            >
                              Share
                            </button>

                            <button
                              type="button"
                              onClick={() => deleteFile(file.id)}
                            >
                              Delete
                            </button>
                          </div>
                        </td>
                      </tr>
                    ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}

      {/* SHARED WITH ME */}
      {activeSection === "received" && (
        <section id="section-received" className="files-section">
          <div className="files-heading">
            <h2>Shared with Me</h2>
            <span>{activeReceivedShares} active files</span>
          </div>

          <p>
            Files that other registered TrustShare users have shared directly
            with your account appear here.
          </p>

          {receivedLoading ? (
            <p>Loading files shared with you...</p>
          ) : receivedShares.length === 0 ? (
            <p>No one has shared files with you yet.</p>
          ) : (
            <div className="table-wrapper">
              <table>
                <thead>
                  <tr>
                    <th>File Name</th>
                    <th>Shared By</th>
                    <th>Permission</th>
                    <th>File Size</th>
                    <th>Shared On (IST)</th>
                    <th>Expires (IST)</th>
                    <th>Status</th>
                    <th>Action</th>
                  </tr>
                </thead>

                <tbody>
                  {receivedShares.map((share) => (
                    <tr key={share.share_id}>
                      <td>{share.file_name}</td>

                      <td>
                        {share.shared_by}
                        <br />
                        <small>{share.shared_by_email}</small>
                      </td>

                      <td>{share.permission.toUpperCase()}</td>
                      <td>{formatSize(share.file_size)}</td>
                      <td>{formatIST(share.created_at)}</td>

                      <td>
                        {share.expires_at
                          ? formatIST(share.expires_at)
                          : "Never"}
                      </td>

                      <td>
                        {share.is_revoked
                          ? "Revoked"
                          : share.is_active
                            ? "Active"
                            : "Expired"}
                      </td>

                      <td>
                        {share.is_active && !share.is_revoked && (
                          <div className="file-actions">
                            <button
                              type="button"
                              onClick={() =>
                                openReceivedFile(share, "preview")
                              }
                            >
                              Preview
                            </button>

                            {share.permission === "download" && (
                              <button
                                type="button"
                                onClick={() =>
                                  openReceivedFile(share, "download")
                                }
                              >
                                Download
                              </button>
                            )}
                          </div>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}

      {/* SHARE FILE MODAL */}
      {selectedShareFile && (
        <div
          role="presentation"
          onClick={(event) => {
            if (event.target === event.currentTarget) closeShareForm();
          }}
          style={{
            position: "fixed",
            inset: 0,
            zIndex: 1000,
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            padding: "18px",
            background: "rgba(20, 35, 28, 0.55)",
            overflowY: "auto",
          }}
        >
          <div
            role="dialog"
            aria-modal="true"
            aria-labelledby="share-dialog-title"
            style={{
              width: "100%",
              maxWidth: "520px",
              maxHeight: "90vh",
              overflowY: "auto",
              padding: "26px",
              borderRadius: "16px",
              background: "#ffffff",
              boxShadow: "0 20px 60px rgba(0,0,0,0.2)",
            }}
          >
            <h2
              id="share-dialog-title"
              style={{ color: "#5145cd", marginTop: 0 }}
            >
              Share File
            </h2>

            <p style={{ color: "#64748b", fontSize: "13px" }}>
              Selected file: <strong>{selectedShareFile.filename}</strong>
            </p>

            <div style={{ marginTop: "20px" }}>
              <label
                style={{
                  display: "block",
                  fontWeight: 600,
                  fontSize: "14px",
                  marginBottom: "8px",
                }}
              >
                Recipient email
              </label>

              <input
                type="email"
                placeholder="Enter recipient email address"
                value={recipientEmail}
                onChange={(event) => setRecipientEmail(event.target.value)}
                style={{
                  width: "100%",
                  boxSizing: "border-box",
                  padding: "12px",
                  border: "1px solid #cbd5e1",
                  borderRadius: "8px",
                  color: "#1e293b",
                  background: "#ffffff",
                  marginBottom: "20px",
                  fontSize: "14px",
                }}
              />

              <label
                style={{
                  display: "block",
                  fontWeight: 600,
                  fontSize: "14px",
                  marginBottom: "8px",
                }}
              >
                Access permission
              </label>

              <select
                value={sharePermission}
                onChange={(event) => setSharePermission(event.target.value)}
                style={{
                  width: "100%",
                  padding: "12px",
                  border: "1px solid #cbd5e1",
                  borderRadius: "8px",
                  background: "#ffffff",
                  color: "#1e293b",
                  marginBottom: "20px",
                  fontSize: "14px",
                }}
              >
                <option value="download">Allow preview and download</option>
                <option value="view">View only — no download</option>
              </select>

              <label
                style={{
                  display: "block",
                  fontWeight: 600,
                  fontSize: "14px",
                  marginBottom: "8px",
                }}
              >
                Link expiry (IST)
                <span style={{ color: "#64748b", fontWeight: 400 }}>
                  {" "}– Optional
                </span>
              </label>

              <input
                type="datetime-local"
                value={shareExpiry}
                min={getISTDateTimeLocal()}
                onChange={(event) => setShareExpiry(event.target.value)}
                style={{
                  width: "100%",
                  boxSizing: "border-box",
                  padding: "12px",
                  border: "1px solid #cbd5e1",
                  borderRadius: "8px",
                  color: "#1e293b",
                  background: "#ffffff",
                  marginBottom: "8px",
                  fontSize: "14px",
                }}
              />

              <p
                style={{
                  color: "#64748b",
                  fontSize: "12px",
                  margin: "0 0 20px",
                }}
              >
                Leave empty if the share should not have an expiry date.
              </p>

              <button
                type="button"
                onClick={shareWithTrustShareUser}
                disabled={
                  directSharing ||
                  emailSharing ||
                  creatingShare ||
                  !recipientEmail.trim()
                }
                style={{
                  width: "100%",
                  padding: "13px",
                  border: "none",
                  borderRadius: "8px",
                  background: directSharing ? "#94a3b8" : "#5145cd",
                  color: "#ffffff",
                  fontWeight: 600,
                  cursor: directSharing ? "not-allowed" : "pointer",
                  fontSize: "14px",
                  marginBottom: "10px",
                }}
              >
                {directSharing
                  ? "Sharing within TrustShare..."
                  : "Share Within TrustShare"}
              </button>

              <button
                type="button"
                onClick={sendShareEmail}
                disabled={
                  emailSharing ||
                  directSharing ||
                  creatingShare ||
                  !recipientEmail.trim()
                }
                style={{
                  width: "100%",
                  padding: "13px",
                  border: "none",
                  borderRadius: "8px",
                  background: emailSharing ? "#94a3b8" : "#78834a",
                  color: "#ffffff",
                  fontWeight: 600,
                  cursor: emailSharing ? "not-allowed" : "pointer",
                  fontSize: "14px",
                  marginBottom: "10px",
                }}
              >
                {emailSharing
                  ? "Sending external invitation..."
                  : "Send External Email Invitation"}
              </button>

              <button
                type="button"
                onClick={createShareLink}
                disabled={
                  creatingShare ||
                  directSharing ||
                  emailSharing
                }
                style={{
                  width: "100%",
                  padding: "13px",
                  border: "none",
                  borderRadius: "8px",
                  background: creatingShare ? "#94a3b8" : "#5145cd",
                  color: "#ffffff",
                  fontWeight: 600,
                  cursor: creatingShare ? "not-allowed" : "pointer",
                  fontSize: "14px",
                }}
              >
                {creatingShare
                  ? "Creating link..."
                  : "Create Share Link"}
              </button>
            </div>

            {shareFeedback && (
              <p
                role="status"
                aria-live="polite"
                style={{
                  marginTop: "12px",
                  padding: "12px",
                  borderRadius: "8px",
                  background: shareFeedback.error ? "#fef2f2" : "#e9f7ef",
                  color: shareFeedback.error ? "#991b1b" : "#286447",
                  fontSize: "13px",
                }}
              >
                {shareFeedback.text}
              </p>
            )}

            {generatedShareLink && (
              <div
                style={{
                  marginTop: "22px",
                  padding: "16px",
                  borderRadius: "10px",
                  border: "1px solid #d8d5fa",
                  background: "#f5f3ff",
                }}
              >
                <p
                  style={{
                    color: "#5145cd",
                    fontWeight: 600,
                    margin: "0 0 6px",
                    fontSize: "15px",
                  }}
                >
                  Share link created!
                </p>

                <p
                  style={{
                    color: "#475569",
                    fontSize: "13px",
                    margin: "0 0 12px",
                  }}
                >
                  Copy this link and send it to the recipient.
                </p>

                <input
                  type="text"
                  id="generated-share-link"
                  readOnly
                  value={generatedShareLink}
                  onFocus={(event) => event.target.select()}
                  style={{
                    width: "100%",
                    boxSizing: "border-box",
                    padding: "10px",
                    border: "1px solid #cbd5e1",
                    borderRadius: "7px",
                    background: "#ffffff",
                    color: "#334155",
                    fontSize: "12px",
                    marginBottom: "10px",
                  }}
                />

                <button
                  type="button"
                  onClick={copyShareLink}
                  style={{
                    width: "100%",
                    padding: "11px",
                    border: "none",
                    borderRadius: "7px",
                    background: "#78834a",
                    color: "#ffffff",
                    fontWeight: 600,
                    cursor: "pointer",
                  }}
                >
                  Copy Share Link
                </button>
              </div>
            )}

            <button
              type="button"
              onClick={closeShareForm}
              disabled={creatingShare || directSharing || emailSharing}
              style={{
                width: "100%",
                marginTop: "14px",
                padding: "11px",
                border: "1px solid #cbd5e1",
                borderRadius: "8px",
                background: "#ffffff",
                color: "#475569",
                cursor: "pointer",
                fontWeight: 500,
              }}
            >
              Close
            </button>
          </div>
        </div>
      )}

      {/* MY SHARED FILES */}
      {activeSection === "shares" && (
        <section id="section-shares" className="files-section">
          <h2>My Shared Files</h2>

          {shares.length === 0 ? (
            <p>You have not shared any files yet.</p>
          ) : (
            <div className="table-wrapper">
              <table>
                <thead>
                  <tr>
                    <th>File Name</th>
                    <th>Permission</th>
                    <th>Created (IST)</th>
                    <th>Expires (IST)</th>
                    <th>Status</th>
                    <th>Action</th>
                  </tr>
                </thead>

                <tbody>
                  {shares.map((share) => (
                    <tr key={share.share_id}>
                      <td>{share.file_name || "File unavailable"}</td>
                      <td>{share.permission.toUpperCase()}</td>
                      <td>{formatIST(share.created_at)}</td>

                      <td>
                        {share.expires_at
                          ? formatIST(share.expires_at)
                          : "Never"}
                      </td>

                      <td>
                        {share.status ||
                          (share.is_revoked
                            ? "Revoked"
                            : share.is_expired
                              ? "Expired"
                              : "Active")}
                      </td>

                      <td>
                        {share.is_active && (
                          <button
                            type="button"
                            onClick={() => revokeShare(share.share_id)}
                          >
                            Revoke
                          </button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}

      {/* RECENT ACTIVITY */}
      {activeSection === "activity" && (
        <section id="section-activity" className="files-section">
          <h2>Recent Activity</h2>

          {activities.length === 0 ? (
            <p>No recent activity yet.</p>
          ) : (
            <div className="table-wrapper">
              <table>
                <thead>
                  <tr>
                    <th>Action</th>
                    <th>Description</th>
                    <th>Date &amp; Time (IST)</th>
                  </tr>
                </thead>

                <tbody>
                  {activities.map((activity) => (
                    <tr key={activity.id}>
                      <td>
                        {activity.action.replaceAll("_", " ").toUpperCase()}
                      </td>

                      <td>{activity.description}</td>
                      <td>{formatIST(activity.created_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}

      <style jsx global>{`
        :root {
          --ts-ink: #263b33;
          --ts-muted: #718078;
          --ts-purple: #5945c7;
          --ts-purple-dark: #4633aa;
          --ts-purple-soft: #f0edff;
          --ts-teal: #168b83;
          --ts-teal-soft: #e7f6f1;
          --ts-green: #4d805c;
          --ts-olive: #78834a;
          --ts-border: #dcebe3;
          --ts-card: rgba(255, 255, 255, 0.92);
          --ts-shadow: 0 12px 32px rgba(40, 76, 59, 0.075);
        }

        * { box-sizing: border-box; }

        .dashboard {
          min-height: 100vh;
          padding: 28px clamp(16px, 4vw, 56px) 60px;
          color: var(--ts-ink);
          background:
            radial-gradient(circle at 8% 4%, rgba(190, 230, 211, 0.42), transparent 27rem),
            radial-gradient(circle at 94% 13%, rgba(204, 235, 229, 0.48), transparent 29rem),
            linear-gradient(135deg, #eaf7f1 0%, #f4faf7 52%, #eaf4f5 100%);
        }

        .dashboard-header {
  position: relative;
  z-index: 100;
  overflow: visible;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 18px;
  padding: 17px 22px;
  border: 1px solid rgba(255,255,255,.9);
  border-radius: 20px;
  background: rgba(255,255,255,.86);
  box-shadow: 0 10px 30px rgba(35,76,56,.08);
  backdrop-filter: blur(14px);
}
        .dashboard-header h1 {
          margin: 0;
          color: var(--ts-purple);
          font-size: clamp(25px, 3vw, 32px);
          font-weight: 850;
          letter-spacing: -1px;
        }
        .dashboard-header p { margin: 4px 0 0; color: var(--ts-muted); font-size: 12px; }
        .dashboard-header .home-button {
          display: inline-flex;
          align-items: center;
          justify-content: center;
          min-height: 42px;
          padding: 10px 17px;
          border-radius: 12px;
          color: #fff;
          font-size: 12px;
          font-weight: 800;
          background: linear-gradient(135deg, #5945c7, #7664d8);
          box-shadow: 0 6px 15px rgba(89,69,199,.2);
        }
        .dashboard-header .home-button:hover { transform: translateY(-1px); filter: brightness(1.04); }

        .welcome { padding: 27px 3px 9px; }
        .welcome h2 { margin: 0; color: #29483b; font-size: clamp(25px, 3vw, 34px); font-weight: 850; letter-spacing: -.7px; }
        .welcome p { margin: 7px 0 0; color: var(--ts-muted); font-size: 14px; }

        .dashboard-menu-wrap { position: relative; z-index: 80; margin: 17px 0 22px; }
        .menu-toggle {
          display: inline-flex;
          align-items: center;
          gap: 12px;
          min-height: 46px;
          padding: 12px 18px;
          border: 0;
          border-radius: 13px;
          color: #fff;
          font-size: 13px;
          font-weight: 800;
          cursor: pointer;
          background: linear-gradient(110deg, #5945c7, #7664d8 72%, #168b83);
          box-shadow: 0 8px 20px rgba(89,69,199,.2);
          transition: transform .18s ease, box-shadow .18s ease;
        }
        .menu-toggle:hover { transform: translateY(-2px); box-shadow: 0 12px 24px rgba(89,69,199,.25); }
        .menu-toggle-icon { font-size: 17px; line-height: 1; }
        .menu-chevron { margin-left: 5px; font-size: 10px; opacity: .85; }
        .dashboard-menu {
          position: absolute;
          top: calc(100% + 10px);
          left: 0;
          display: grid;
          grid-template-columns: repeat(2, minmax(190px, 1fr));
          gap: 8px;
          width: min(470px, calc(100vw - 36px));
          padding: 12px;
          border: 1px solid #e1eee7;
          border-radius: 18px;
          background: rgba(255,255,255,.98);
          box-shadow: 0 20px 48px rgba(35,76,56,.18);
          backdrop-filter: blur(16px);
        }
        .menu-item {
          display: flex;
          align-items: center;
          gap: 10px;
          min-height: 47px;
          padding: 9px 11px;
          border: 1px solid transparent;
          border-radius: 12px;
          text-align: left;
          color: #344b40;
          font-size: 12px;
          font-weight: 750;
          cursor: pointer;
          transition: transform .16s ease, border-color .16s ease, background .16s ease;
        }
        .menu-item:hover { transform: translateY(-1px); border-color: #d8e9df; }
        .menu-item.selected { outline: 2px solid rgba(89,69,199,.2); box-shadow: 0 4px 12px rgba(67,62,128,.08); }
        .menu-item-icon { display: grid; place-items: center; width: 29px; height: 29px; flex: 0 0 29px; border-radius: 9px; background: rgba(255,255,255,.78); font-size: 15px; }
        .menu-item-check { margin-left: auto; font-weight: 900; }
        .menu-violet { background: #f0edff; color: #5945c7; }
        .menu-blue { background: #eaf4fb; color: #356b91; }
        .menu-green { background: #eaf5e9; color: #477b50; }
        .menu-orange { background: #fbf1e5; color: #9a672e; }
        .menu-pink { background: #f8edf1; color: #9b5c78; }
        .menu-teal { background: #e6f5f2; color: #168078; }
        .menu-gold { background: #f5f3e6; color: #78834a; }

        .overview-banner {
          position: relative;
          display: flex;
          align-items: center;
          justify-content: space-between;
          gap: 20px;
          overflow: hidden;
          padding: clamp(24px, 4vw, 39px);
          margin: 17px 0 20px;
          border: 1px solid rgba(255,255,255,.25);
          border-radius: 22px;
          color: #fff;
          background: linear-gradient(112deg, #5140b9 0%, #6655c9 48%, #168b83 100%);
          box-shadow: 0 14px 30px rgba(75,72,155,.17);
        }
        .overview-banner:after { content: ""; position: absolute; width: 230px; height: 230px; right: 70px; top: -155px; border: 1px solid rgba(255,255,255,.16); border-radius: 50%; box-shadow: 0 0 0 28px rgba(255,255,255,.035), 0 0 0 58px rgba(255,255,255,.025); }
        .overview-banner > div:first-child { position: relative; z-index: 1; }
        .overview-banner .eyebrow { display: inline-block; margin-bottom: 10px; color: #e5e2ff; font-size: 10px; font-weight: 900; letter-spacing: 1.7px; }
        .overview-banner h2 { margin: 0; color: #fff; font-size: clamp(22px, 3vw, 32px); font-weight: 850; letter-spacing: -.5px; }
        .overview-banner p { margin: 9px 0 0; color: rgba(255,255,255,.87); font-size: 13px; line-height: 1.6; }
        .overview-art { display: grid; place-items: center; flex: 0 0 88px; width: 88px; height: 88px; border: 1px solid rgba(255,255,255,.3); border-radius: 25px; background: rgba(255,255,255,.15); font-size: 43px; transform: rotate(6deg); }

        .stats { display: grid; grid-template-columns: repeat(auto-fit, minmax(155px, 1fr)); gap: 13px; margin: 18px 0 25px; }
        .stat-card { position: relative; overflow: hidden; padding: 19px 18px; border: 1px solid #e0eee6; border-radius: 17px; background: var(--ts-card); box-shadow: 0 7px 20px rgba(40,76,59,.055); transition: transform .18s ease, box-shadow .18s ease; }
        .stat-card:hover { transform: translateY(-3px); box-shadow: 0 12px 25px rgba(40,76,59,.09); }
        .stat-card:nth-child(1) { border-top: 4px solid #6654cc; }
        .stat-card:nth-child(2) { border-top: 4px solid #168b83; }
        .stat-card:nth-child(3) { border-top: 4px solid #c49a4c; }
        .stat-card:nth-child(4) { border-top: 4px solid #78834a; }
        .stat-card:nth-child(5) { border-top: 4px solid #a76b91; }
        .stat-card h3 { margin: 0; color: #718078; font-size: 11px; font-weight: 800; letter-spacing: .15px; }
        .stat-card p { margin: 11px 0 0; color: #29483b; font-size: clamp(22px, 3vw, 29px); font-weight: 900; letter-spacing: -.5px; }

        .overview-actions { margin: 22px 0 25px; padding: 22px; border: 1px solid #deece4; border-radius: 20px; background: rgba(255,255,255,.76); box-shadow: 0 8px 22px rgba(40,76,59,.045); }
        .overview-actions-heading { display: flex; justify-content: space-between; align-items: center; margin-bottom: 15px; }
        .eyebrow-small { color: var(--ts-olive); font-size: 9px; font-weight: 900; letter-spacing: 1.5px; }
        .overview-actions h3 { margin: 4px 0 0; color: #30483c; font-size: 18px; }
        .overview-actions p { margin: 4px 0 0; color: var(--ts-muted); font-size: 12px; }
        .quick-action-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 11px; }
        .dashboard .quick-action { display: flex; align-items: center; gap: 11px; min-width: 0; padding: 14px; border: 1px solid #e1ebe5; border-radius: 14px; color: #30483c; text-align: left; background: #fff; box-shadow: none; }
        .dashboard .quick-action:hover { transform: translateY(-2px); border-color: #c9dccc; background: #fbfefc; box-shadow: 0 8px 18px rgba(40,76,59,.07); }
        .quick-action-icon { display: grid; place-items: center; width: 38px; height: 38px; flex: 0 0 38px; border-radius: 12px; color: #5945c7; background: #f0edff; font-size: 21px; font-weight: 800; }
        .quick-files .quick-action-icon { color: #168078; background: #e6f5f2; }
        .quick-shares .quick-action-icon { color: #78834a; background: #f1f3e5; }
        .quick-action strong, .quick-action small { display: block; }
        .quick-action strong { font-size: 12px; }
        .quick-action small { margin-top: 4px; color: var(--ts-muted); font-size: 10px; font-weight: 500; line-height: 1.4; }
        .quick-action-arrow { margin-left: auto; color: #8a9b90; font-size: 17px; }

        .upload-section, .files-section { margin: 18px 0 24px; padding: clamp(18px, 3vw, 27px); border: 1px solid #dfede5; border-radius: 20px; background: var(--ts-card); box-shadow: var(--ts-shadow); }
        .upload-section { border-top: 4px solid #168b83; }
        .files-section h2, .upload-section h2 { margin: 0 0 16px; color: var(--ts-purple); font-size: 20px; font-weight: 850; letter-spacing: -.25px; }
        .upload-section p, .files-section p { color: var(--ts-muted); font-size: 13px; line-height: 1.65; }
        .upload-button { display: inline-flex; align-items: center; justify-content: center; margin-top: 15px; padding: 13px 20px; border: 0; border-radius: 12px; color: #fff; font-size: 12px; font-weight: 850; cursor: pointer; background: linear-gradient(115deg, #168b83, #48a783); box-shadow: 0 7px 16px rgba(22,139,131,.18); transition: transform .18s ease; }
        .upload-button:hover { transform: translateY(-2px); filter: brightness(1.04); }
        .upload-button input[type="file"] { display: none; }
        .files-heading { display: flex; justify-content: space-between; align-items: center; gap: 15px; flex-wrap: wrap; }
        .files-heading input, .files-section input:not([type="file"]), .files-section select, .files-section form input { min-height: 40px; padding: 10px 12px; border: 1px solid #d6e5dc; border-radius: 10px; background: #fbfefc; color: #29483b; outline: none; font-size: 12px; }
        .files-heading input:focus, .files-section input:focus, .files-section select:focus { border-color: #8d7cdb; box-shadow: 0 0 0 3px rgba(89,69,199,.11); }
        .files-section form { display: flex; gap: 10px; flex-wrap: wrap; margin-bottom: 16px; }
        .files-section form input { flex: 1; min-width: 200px; }
        .table-wrapper { width: 100%; overflow-x: auto; border: 1px solid #e1ece5; border-radius: 14px; }
        .table-wrapper table { width: 100%; border-collapse: separate; border-spacing: 0; background: #fff; }
        .table-wrapper th { padding: 13px 14px; color: #fff; background: #5945c7; text-align: left; font-size: 10px; font-weight: 800; letter-spacing: .35px; white-space: nowrap; }
        .table-wrapper th:first-child { border-top-left-radius: 11px; }
        .table-wrapper th:last-child { border-top-right-radius: 11px; }
        .table-wrapper td { padding: 12px 14px; border-bottom: 1px solid #edf3ef; color: #40564b; font-size: 11px; vertical-align: middle; }
        .table-wrapper tbody tr:nth-child(even) { background: #f8fcf9; }
        .table-wrapper tbody tr:hover { background: #edf8f2; }
        .table-wrapper tbody tr:last-child td { border-bottom: 0; }
        .file-actions { display: flex; flex-wrap: wrap; gap: 6px; min-width: 180px; }
        .dashboard button:not(.menu-toggle):not(.menu-item):not(.quick-action) { border: 0; border-radius: 9px; padding: 9px 12px; color: #fff; font-size: 10px; font-weight: 800; cursor: pointer; background: linear-gradient(120deg, #5945c7, #7664d8); box-shadow: 0 3px 9px rgba(89,69,199,.12); transition: transform .16s ease, filter .16s ease, box-shadow .16s ease; }
        .dashboard button:not(.menu-toggle):not(.menu-item):not(.quick-action):hover { transform: translateY(-1px); filter: brightness(1.05); box-shadow: 0 5px 12px rgba(89,69,199,.17); }
        .dashboard button:disabled { opacity: .55; cursor: not-allowed !important; transform: none !important; }
        .file-actions button:nth-child(1) { background: linear-gradient(120deg, #168b83, #36a69a) !important; }
        .file-actions button:nth-child(2) { background: linear-gradient(120deg, #5945c7, #7664d8) !important; }
        .file-actions button:nth-child(3) { background: linear-gradient(120deg, #a47a35, #c49a4c) !important; }
        .file-actions button:nth-child(4) { background: linear-gradient(120deg, #4d805c, #6b9b70) !important; }
        .file-actions button:nth-child(5) { background: linear-gradient(120deg, #b85b70, #d47b8c) !important; }
        .message { padding: 12px 15px; border: 1px solid #b9dfca; border-radius: 11px; color: #286447; background: #e9f7ef; font-size: 12px; font-weight: 700; box-shadow: 0 5px 14px rgba(40,100,71,.05); }

        .dashboard .dashboard-header .header-actions button.logout-button {
          min-height: 42px;
          padding: 10px 17px;
          white-space: nowrap;
          border: 1px solid #d6d2ee;
          border-radius: 12px;
          background: #fff;
          color: #5145cd;
          font-size: 12px;
          font-weight: 800;
          box-shadow: 0 4px 12px rgba(89,69,199,.10);
        }
        .dashboard .dashboard-header .header-actions button.logout-button:hover {
          background: #f0edff;
        }
        .dashboard button:focus-visible, .dashboard input:focus-visible, .dashboard select:focus-visible, .dashboard label:focus-within { outline: 3px solid rgba(89,69,199,.28); outline-offset: 2px; }
        @media (prefers-reduced-motion: reduce) { .dashboard *, .dashboard *:before, .dashboard *:after { scroll-behavior: auto !important; transition-duration: .01ms !important; animation-duration: .01ms !important; } }
        @media (max-width: 760px) { .quick-action-grid { grid-template-columns: 1fr; } }
        @media (max-width: 650px) {
          .dashboard { padding: 14px 12px 35px; }
          .dashboard-header { padding: 13px; border-radius: 16px; flex-wrap: wrap; }
          .dashboard-header .header-actions { max-width: 100%; flex-wrap: wrap; }
          .dashboard .dashboard-header .header-actions button.logout-button { padding: 9px 12px; }
          .dashboard-header > div:last-child { gap: 8px !important; }
          .dashboard-header .home-button { padding: 9px 12px; }
          .dashboard-menu { grid-template-columns: 1fr; width: min(360px, calc(100vw - 28px)); }
          .overview-art { flex-basis: 62px; width: 62px; height: 62px; border-radius: 18px; font-size: 30px; }
          .overview-banner { border-radius: 18px; }
          .stats { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 9px; }
          .stat-card { padding: 14px; }
          .overview-actions { padding: 16px; }
          .files-heading { align-items: stretch; }
          .files-heading input { width: 100%; }
          .table-wrapper th, .table-wrapper td { padding: 10px; }
        }
        @media (max-width: 390px) { .dashboard-header h1 { font-size: 23px; } .dashboard-header p { font-size: 10px; } .dashboard-header .home-button { padding: 8px 9px; font-size: 11px; } .overview-banner { align-items: flex-start; } .overview-art { flex-basis: 52px; width: 52px; height: 52px; font-size: 25px; } }
      
        /* Alignment only: retain the existing dashboard design and controls. */
        .dashboard { font-family: Arial, Helvetica, sans-serif; }
        .dashboard .dashboard-header { margin-bottom: 20px; }
        .dashboard .welcome { padding: 8px 3px 4px; margin-bottom: 12px; }
        .dashboard .dashboard-menu-wrap { margin: 14px 0 18px; }
        .dashboard .stats { grid-template-columns: repeat(5,minmax(0,1fr)); gap: 13px; align-items: stretch; }
        .dashboard .stats .stat-card { min-width:0; display:flex; flex-direction:column; justify-content:space-between; min-height:110px; }
        .dashboard .stats .stat-card p { overflow-wrap:anywhere; }
        .dashboard .quick-action-grid { align-items: stretch; }
        .dashboard .quick-action { min-height:80px; }
        .dashboard .quick-action > span:nth-child(2) { min-width:0; }
        .dashboard .dashboard-header .header-actions { flex-shrink:0; }
        .dashboard .files-heading { align-items:center; }
        .dashboard .file-actions { align-items:center; }
        .dashboard .file-actions button { margin:0; min-height:34px; }
        .dashboard .table-wrapper { max-width:100%; }
        @media (max-width:1050px) {
          .dashboard .stats { grid-template-columns:repeat(3,minmax(0,1fr)); }
        }
        @media (max-width:650px) {
          .dashboard .dashboard-header { gap:12px; }
          .dashboard .dashboard-header .header-actions { width:100%; justify-content:flex-end; position:static !important; }
          .dashboard .dashboard-header .header-actions > div:first-child { position:static !important; }
          .dashboard .dashboard-header [role="dialog"][aria-label="Notifications"] {
            top:calc(100% + 8px) !important; right:0 !important; left:auto !important;
            width:min(380px,calc(100vw - 26px)) !important;
          }
          .dashboard .stats { grid-template-columns:repeat(2,minmax(0,1fr)); gap:9px; }
          .dashboard .stats .stat-card { min-height:98px; }
          .dashboard .stats .stat-card:last-child { grid-column:1/-1; }
          .dashboard .files-heading { align-items:stretch; }
        }
      `}</style>
    </main>
  );
}