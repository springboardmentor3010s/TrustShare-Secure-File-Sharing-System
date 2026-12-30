"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";

const API =
  process.env.NEXT_PUBLIC_API_URL?.trim().replace(/\/+$/, "") ||
  (
    typeof window !== "undefined" &&
  !(["localhost", "127.0.0.1"].includes(window.location.hostname) &&
    window.location.port === "3000")
    ? window.location.origin
    : "http://127.0.0.1:8000"
  );

function convertISTToISO(value: string) {
  const [date, time] = value.split("T");
  const [year, month, day] = date.split("-").map(Number);
  const [hour, minute] = time.split(":").map(Number);

  return new Date(
    Date.UTC(year, month - 1, day, hour, minute) - 330 * 60 * 1000
  ).toISOString();
}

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

  const get = (type: string) =>
    parts.find((part) => part.type === type)?.value || "";

  return `${get("year")}-${get("month")}-${get("day")}T${get("hour")}:${get("minute")}`;
}

type Organization = {
  organization_id: number;
  organization_name: string;
  organization_role: string;
  member_count: number;
  created_at?: string;
};

type Member = {
  user_id: number;
  name: string;
  email: string;
  role: string;
  joined_at?: string;
  is_active: boolean;
};

type OrgFolder = {
  id: number;
  name: string;
  parent_folder_id: number | null;
  created_at?: string;
};

type OrgFile = {
  id: number;
  filename: string;
  file_size: number;
  content_type?: string;
  created_at?: string;
  folder_id: number | null;
  uploaded_by?: number;
};

type GroupMember = {
  user_id: number;
  name: string;
  email: string;
};

type OrganizationGroup = {
  id: number;
  name: string;
  created_at?: string;
  created_by?: number;
  member_count: number;
  members: GroupMember[];
};

type OrganizationShare = {
  share_id: number;
  file_id: number;
  file_name: string;
  owner_id?: number;
  owner_name?: string;
  permission: string;
  expires_at?: string | null;
  is_revoked: boolean;
  created_at?: string;
  targets?: any[];
};

type ReceivedShare = {
  share_id: number;
  permission: string;
  expires_at?: string | null;
  created_at?: string;
  is_revoked: boolean;
  file_id: number;
  file_name: string;
  content_type?: string;
  shared_by?: string;
};

type Section =
  | "overview"
  | "files"
  | "members"
  | "groups"
  | "shares"
  | "received";

type NotificationRecord = {
  id: number;
  title: string;
  message: string;
  notification_type?: string;
  is_read: boolean;
  reference_type?: string | null;
  reference_id?: number | null;
  created_at?: string;
};

type ShareScope = "all" | "groups" | "users";

export default function OrganizationDashboard() {
  const router = useRouter();

  const [organizations, setOrganizations] = useState<Organization[]>([]);
  const [selectedOrganization, setSelectedOrganization] =
    useState<Organization | null>(null);

  const [members, setMembers] = useState<Member[]>([]);
  const [folders, setFolders] = useState<OrgFolder[]>([]);
  const [files, setFiles] = useState<OrgFile[]>([]);

  const [groups, setGroups] = useState<OrganizationGroup[]>([]);
  const [organizationShares, setOrganizationShares] = useState<OrganizationShare[]>([]);
  const [receivedShares, setReceivedShares] = useState<ReceivedShare[]>([]);
  const [canManageGroups, setCanManageGroups] = useState(false);
  const [canManageAllShares, setCanManageAllShares] = useState(false);

  const [loading, setLoading] = useState(true);
  const [membersLoading, setMembersLoading] = useState(false);
  const [filesLoading, setFilesLoading] = useState(false);
  const [collaborationLoading, setCollaborationLoading] = useState(false);
  const [actionLoading, setActionLoading] = useState(false);

  const [email, setEmail] = useState("");
  const [message, setMessage] = useState("");
  const [messageType, setMessageType] =
    useState<"success" | "error">("success");

  const [memberSearch, setMemberSearch] = useState("");
  const [fileSearch, setFileSearch] = useState("");
  const [currentSection, setCurrentSection] = useState<Section>("overview");

  const [folderName, setFolderName] = useState("");
  const [uploadFolderId, setUploadFolderId] = useState("");
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [activeFolder, setActiveFolder] = useState<number | null>(null);

  // Organization group management
  const [groupName, setGroupName] = useState("");
  const [editingGroupId, setEditingGroupId] = useState<number | null>(null);
  const [editingGroupName, setEditingGroupName] = useState("");
  const [expandedGroupId, setExpandedGroupId] = useState<number | null>(null);
  const [groupMemberSelections, setGroupMemberSelections] = useState<
    Record<number, number[]>
  >({});

  // Organization sharing
  const [shareFile, setShareFile] = useState<OrgFile | null>(null);
  const [shareScope, setShareScope] = useState<ShareScope>("groups");
  const [shareGroupIds, setShareGroupIds] = useState<number[]>([]);
  const [shareUserIds, setShareUserIds] = useState<number[]>([]);
  const [sharePermission, setSharePermission] = useState("download");
  const [shareExpiry, setShareExpiry] = useState("");
  const [shareLoading, setShareLoading] = useState(false);

  const [token, setToken] = useState<string | null>(null);

  const [notifications, setNotifications] = useState<NotificationRecord[]>([]);
  const [unreadNotificationCount, setUnreadNotificationCount] = useState(0);
  const [notificationOpen, setNotificationOpen] = useState(false);
  const [notificationLoading, setNotificationLoading] = useState(false);

  const showMessage = (
    text: string,
    type: "success" | "error" = "success"
  ) => {
    setMessage(text);
    setMessageType(type);
  };

  useEffect(() => {
    const accessToken = sessionStorage.getItem("access_token");
    setToken(accessToken);

    if (!accessToken) {
      router.replace("/login");
    }
  }, [router]);

  const apiRequest = useCallback(
    async (endpoint: string, options: RequestInit = {}) => {
      const accessToken = sessionStorage.getItem("access_token");

      if (!accessToken) {
        router.replace("/login");
        throw new Error("Your session has expired. Please log in again.");
      }

      const headers = new Headers(options.headers || {});
      headers.set("Authorization", `Bearer ${accessToken}`);

      if (
        options.body &&
        !(options.body instanceof FormData) &&
        !headers.has("Content-Type")
      ) {
        headers.set("Content-Type", "application/json");
      }

      const response = await fetch(`${API}${endpoint}`, {
        ...options,
        headers,
      });

      const contentType = response.headers.get("content-type") || "";
      const data = contentType.includes("application/json")
        ? await response.json().catch(() => ({}))
        : {};

      if (response.status === 401) {
        sessionStorage.removeItem("access_token");
        router.replace("/login");
        throw new Error("Session expired. Please log in again.");
      }

      if (!response.ok) {
        throw new Error(
          data.detail || data.message || "Something went wrong."
        );
      }

      return data;
    },
    [router]
  );

  const loadNotifications = useCallback(
    async (showLoader = false) => {
      try {
        if (showLoader) setNotificationLoading(true);

        const data = await apiRequest("/api/notifications/");
        const list: NotificationRecord[] = Array.isArray(data)
          ? data
          : Array.isArray(data.notifications)
            ? data.notifications
            : [];

        setNotifications(list);
        setUnreadNotificationCount(
          typeof data.unread_count === "number"
            ? data.unread_count
            : list.filter((notification) => !notification.is_read).length
        );
      } catch (error) {
        console.error("Unable to load notifications:", error);
      } finally {
        if (showLoader) setNotificationLoading(false);
      }
    },
    [apiRequest]
  );

  const markNotificationRead = async (notificationId: number) => {
    try {
      await apiRequest(`/api/notifications/${notificationId}/read`, {
        method: "PATCH",
      });

      setNotifications((previous) =>
        previous.map((notification) =>
          notification.id === notificationId
            ? { ...notification, is_read: true }
            : notification
        )
      );

      setUnreadNotificationCount((previous) => Math.max(0, previous - 1));
    } catch (error) {
      showMessage(
        error instanceof Error ? error.message : "Unable to update notification.",
        "error"
      );
    }
  };

  const markAllNotificationsRead = async () => {
    try {
      await apiRequest("/api/notifications/read-all", {
        method: "PATCH",
      });

      setNotifications((previous) =>
        previous.map((notification) => ({ ...notification, is_read: true }))
      );

      setUnreadNotificationCount(0);
    } catch (error) {
      showMessage(
        error instanceof Error ? error.message : "Unable to update notifications.",
        "error"
      );
    }
  };

  useEffect(() => {
    if (!token) return;

    loadNotifications(true);

    const interval = window.setInterval(() => {
      loadNotifications(false);
    }, 30000);

    return () => window.clearInterval(interval);
  }, [token, loadNotifications]);

  const formatNotificationDate = (value?: string) => {
    if (!value) return "";

    const date = new Date(value);
    if (Number.isNaN(date.getTime())) return "";

    return date.toLocaleString("en-IN", {
      timeZone: "Asia/Kolkata",
      day: "2-digit",
      month: "short",
      hour: "2-digit",
      minute: "2-digit",
      hour12: true,
    });
  };

  const loadOrganizations = useCallback(async () => {
    try {
      setLoading(true);

      const data = await apiRequest("/api/organizations/my");
      const list: Organization[] = data.organizations || [];

      setOrganizations(list);

      if (list.length > 0) {
        setSelectedOrganization((previous) => {
          if (previous) {
            const existing = list.find(
              (org) => org.organization_id === previous.organization_id
            );

            if (existing) return existing;
          }

          return list[0];
        });
      } else {
        setSelectedOrganization(null);
      }
    } catch (error) {
      showMessage(
        error instanceof Error ? error.message : "Unable to load organizations.",
        "error"
      );
    } finally {
      setLoading(false);
    }
  }, [apiRequest]);

  const loadMembers = useCallback(
    async (organizationId: number) => {
      try {
        setMembersLoading(true);

        const data = await apiRequest(
          `/api/organizations/${organizationId}/members`
        );

        setMembers(data.members || []);
      } catch (error) {
        showMessage(
          error instanceof Error ? error.message : "Unable to load members.",
          "error"
        );

        setMembers([]);
      } finally {
        setMembersLoading(false);
      }
    },
    [apiRequest]
  );

  const loadOrganizationFiles = useCallback(
    async (organizationId: number) => {
      try {
        setFilesLoading(true);

        const [folderData, fileData] = await Promise.all([
          apiRequest(`/api/organization-files/${organizationId}/folders`),
          apiRequest(`/api/organization-files/${organizationId}/files`),
        ]);

        setFolders(
          Array.isArray(folderData) ? folderData : folderData.folders || []
        );

        setFiles(
          Array.isArray(fileData) ? fileData : fileData.files || []
        );
      } catch (error) {
        showMessage(
          error instanceof Error
            ? error.message
            : "Unable to load organization files.",
          "error"
        );
      } finally {
        setFilesLoading(false);
      }
    },
    [apiRequest]
  );

  const loadCollaborationData = useCallback(
    async (organizationId: number) => {
      try {
        setCollaborationLoading(true);

        const [groupData, shareData, receivedData] = await Promise.all([
          apiRequest(`/api/organization-sharing/${organizationId}/groups`),
          apiRequest(`/api/organization-sharing/${organizationId}/shares`),
          apiRequest(`/api/organization-sharing/${organizationId}/received`),
        ]);

        const loadedGroups: OrganizationGroup[] = groupData.groups || [];

        setGroups(loadedGroups);
        setCanManageGroups(Boolean(groupData.can_manage));

        setOrganizationShares(shareData.shares || []);
        setCanManageAllShares(Boolean(shareData.can_manage_all));

        setReceivedShares(receivedData.shares || []);

        setGroupMemberSelections((previous) => {
          const next = { ...previous };

          loadedGroups.forEach((group) => {
            next[group.id] = group.members.map((member) => member.user_id);
          });

          return next;
        });
      } catch (error) {
        console.error("Unable to load organization sharing:", error);
        showMessage(
          error instanceof Error
            ? error.message
            : "Unable to load organization sharing.",
          "error"
        );
      } finally {
        setCollaborationLoading(false);
      }
    },
    [apiRequest]
  );

  useEffect(() => {
    if (token) {
      loadOrganizations();
    }
  }, [token, loadOrganizations]);

  useEffect(() => {
    if (selectedOrganization) {
      const organizationId = selectedOrganization.organization_id;

      loadMembers(organizationId);
      loadOrganizationFiles(organizationId);
      loadCollaborationData(organizationId);

      setActiveFolder(null);
      setUploadFolderId("");
      setCurrentSection("overview");
    } else {
      setMembers([]);
      setFolders([]);
      setFiles([]);
      setGroups([]);
      setOrganizationShares([]);
      setReceivedShares([]);
    }
  }, [
    selectedOrganization,
    loadMembers,
    loadOrganizationFiles,
    loadCollaborationData,
  ]);

  const refreshData = async () => {
    if (!selectedOrganization) return;

    const organizationId = selectedOrganization.organization_id;

    await Promise.all([
      loadOrganizations(),
      loadMembers(organizationId),
      loadOrganizationFiles(organizationId),
      loadCollaborationData(organizationId),
      loadNotifications(false),
    ]);
  };

  const addMember = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();

    if (!selectedOrganization || !email.trim()) return;

    try {
      setActionLoading(true);
      setMessage("");

      await apiRequest(
        `/api/organizations/${selectedOrganization.organization_id}/members`,
        {
          method: "POST",
          body: JSON.stringify({ email: email.trim() }),
        }
      );

      setEmail("");
      showMessage("Member added successfully.");

      await loadOrganizations();
      await loadMembers(selectedOrganization.organization_id);
      await loadCollaborationData(selectedOrganization.organization_id);
    } catch (error) {
      showMessage(
        error instanceof Error ? error.message : "Unable to add member.",
        "error"
      );
    } finally {
      setActionLoading(false);
    }
  };

  const updateMemberRole = async (userId: number, role: string) => {
    if (!selectedOrganization) return;

    try {
      setActionLoading(true);
      setMessage("");

      await apiRequest(
        `/api/organizations/${selectedOrganization.organization_id}/members/${userId}/role`,
        {
          method: "PATCH",
          body: JSON.stringify({ role }),
        }
      );

      showMessage("Member role updated successfully.");

      await loadOrganizations();
      await loadMembers(selectedOrganization.organization_id);
    } catch (error) {
      showMessage(
        error instanceof Error ? error.message : "Unable to update role.",
        "error"
      );

      await loadMembers(selectedOrganization.organization_id);
    } finally {
      setActionLoading(false);
    }
  };

  const removeMember = async (member: Member) => {
    if (!selectedOrganization) return;

    if (
      !window.confirm(
        `Are you sure you want to remove ${member.name} from this organization?`
      )
    ) {
      return;
    }

    try {
      setActionLoading(true);

      await apiRequest(
        `/api/organizations/${selectedOrganization.organization_id}/members/${member.user_id}`,
        { method: "DELETE" }
      );

      showMessage("Member removed from the organization.");

      await loadOrganizations();
      await loadMembers(selectedOrganization.organization_id);
      await loadCollaborationData(selectedOrganization.organization_id);
    } catch (error) {
      showMessage(
        error instanceof Error ? error.message : "Unable to remove member.",
        "error"
      );
    } finally {
      setActionLoading(false);
    }
  };

  const createFolder = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();

    if (!selectedOrganization || !folderName.trim()) return;

    try {
      setActionLoading(true);

      await apiRequest(
        `/api/organization-files/${selectedOrganization.organization_id}/folders`,
        {
          method: "POST",
          body: JSON.stringify({
            name: folderName.trim(),
            parent_folder_id: null,
          }),
        }
      );

      setFolderName("");
      showMessage("Organization folder created successfully.");

      await loadOrganizationFiles(selectedOrganization.organization_id);
    } catch (error) {
      showMessage(
        error instanceof Error ? error.message : "Unable to create folder.",
        "error"
      );
    } finally {
      setActionLoading(false);
    }
  };

  const deleteFolder = async (folder: OrgFolder) => {
    if (!selectedOrganization) return;

    if (
      !window.confirm(
        `Delete the folder "${folder.name}"? Only empty folders can be deleted.`
      )
    ) {
      return;
    }

    try {
      setActionLoading(true);

      await apiRequest(
        `/api/organization-files/${selectedOrganization.organization_id}/folders/${folder.id}`,
        { method: "DELETE" }
      );

      if (activeFolder === folder.id) setActiveFolder(null);

      showMessage("Folder deleted successfully.");

      await loadOrganizationFiles(selectedOrganization.organization_id);
    } catch (error) {
      showMessage(
        error instanceof Error ? error.message : "Unable to delete folder.",
        "error"
      );
    } finally {
      setActionLoading(false);
    }
  };

  const uploadOrganizationFile = async (
    event: React.FormEvent<HTMLFormElement>
  ) => {
    event.preventDefault();

    if (!selectedOrganization || !selectedFile) {
      showMessage("Please select a file to upload.", "error");
      return;
    }

    try {
      setActionLoading(true);

      const formData = new FormData();
      formData.append("uploaded_file", selectedFile);

      if (uploadFolderId) {
        formData.append("folder_id", uploadFolderId);
      }

      await apiRequest(
        `/api/organization-files/${selectedOrganization.organization_id}/upload`,
        {
          method: "POST",
          body: formData,
        }
      );

      setSelectedFile(null);
      setUploadFolderId("");

      const input = document.getElementById(
        "organization-file-input"
      ) as HTMLInputElement | null;

      if (input) input.value = "";

      showMessage("File uploaded and securely encrypted successfully.");

      await loadOrganizationFiles(selectedOrganization.organization_id);
    } catch (error) {
      showMessage(
        error instanceof Error ? error.message : "Unable to upload file.",
        "error"
      );
    } finally {
      setActionLoading(false);
    }
  };

  const renameFile = async (file: OrgFile) => {
    if (!selectedOrganization) return;

    const newName = window.prompt("Enter the new file name:", file.filename);

    if (!newName || !newName.trim() || newName.trim() === file.filename) {
      return;
    }

    try {
      setActionLoading(true);

      await apiRequest(
        `/api/organization-files/${selectedOrganization.organization_id}/files/${file.id}/rename`,
        {
          method: "PATCH",
          body: JSON.stringify({ new_name: newName.trim() }),
        }
      );

      showMessage("File renamed successfully.");

      await loadOrganizationFiles(selectedOrganization.organization_id);
    } catch (error) {
      showMessage(
        error instanceof Error ? error.message : "Unable to rename file.",
        "error"
      );
    } finally {
      setActionLoading(false);
    }
  };

  const moveFile = async (file: OrgFile) => {
    if (!selectedOrganization) return;

    const options = ["Root folder", ...folders.map((folder) => folder.name)];

    const choice = window.prompt(
      `Move file to:\n${options
        .map((name, index) => `${index}: ${name}`)
        .join("\n")}\n\nEnter the number:`,
      "0"
    );

    if (choice === null) return;

    const index = Number(choice);

    if (!Number.isInteger(index) || index < 0 || index >= options.length) {
      showMessage("Invalid folder selection.", "error");
      return;
    }

    const folderId = index === 0 ? null : folders[index - 1].id;

    try {
      setActionLoading(true);

      await apiRequest(
        `/api/organization-files/${selectedOrganization.organization_id}/files/${file.id}/move`,
        {
          method: "PATCH",
          body: JSON.stringify({ folder_id: folderId }),
        }
      );

      showMessage("File moved successfully.");

      await loadOrganizationFiles(selectedOrganization.organization_id);
    } catch (error) {
      showMessage(
        error instanceof Error ? error.message : "Unable to move file.",
        "error"
      );
    } finally {
      setActionLoading(false);
    }
  };

  const downloadFile = async (file: OrgFile) => {
    if (!selectedOrganization) return;

    try {
      setActionLoading(true);

      const accessToken = sessionStorage.getItem("access_token");

      const response = await fetch(
        `${API}/api/organization-files/${selectedOrganization.organization_id}/files/${file.id}/download`,
        {
          headers: { Authorization: `Bearer ${accessToken}` },
        }
      );

      if (response.status === 401) {
        sessionStorage.removeItem("access_token");
        router.replace("/login");
        throw new Error("Session expired. Please log in again.");
      }

      if (!response.ok) {
        let detail = "Unable to download file.";

        try {
          const data = await response.json();
          detail = data.detail || data.message || detail;
        } catch {
          // Keep default error.
        }

        throw new Error(detail);
      }

      const blob = await response.blob();
      const url = window.URL.createObjectURL(blob);
      const anchor = document.createElement("a");

      anchor.href = url;
      anchor.download = file.filename;
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();

      window.URL.revokeObjectURL(url);

      showMessage("File downloaded successfully.");
    } catch (error) {
      showMessage(
        error instanceof Error ? error.message : "Unable to download file.",
        "error"
      );
    } finally {
      setActionLoading(false);
    }
  };

  const deleteFile = async (file: OrgFile) => {
    if (!selectedOrganization) return;

    if (
      !window.confirm(
        `Are you sure you want to permanently delete "${file.filename}"?`
      )
    ) {
      return;
    }

    try {
      setActionLoading(true);

      await apiRequest(
        `/api/organization-files/${selectedOrganization.organization_id}/files/${file.id}`,
        { method: "DELETE" }
      );

      showMessage("File deleted successfully.");

      await loadOrganizationFiles(selectedOrganization.organization_id);
    } catch (error) {
      showMessage(
        error instanceof Error ? error.message : "Unable to delete file.",
        "error"
      );
    } finally {
      setActionLoading(false);
    }
  };

  // GROUP MANAGEMENT

  const createGroup = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();

    if (!selectedOrganization || !groupName.trim()) return;

    try {
      setActionLoading(true);

      await apiRequest(
        `/api/organization-sharing/${selectedOrganization.organization_id}/groups`,
        {
          method: "POST",
          body: JSON.stringify({ name: groupName.trim() }),
        }
      );

      setGroupName("");
      showMessage("Organization group created successfully.");

      await loadCollaborationData(selectedOrganization.organization_id);
    } catch (error) {
      showMessage(
        error instanceof Error ? error.message : "Unable to create group.",
        "error"
      );
    } finally {
      setActionLoading(false);
    }
  };

  const renameGroup = async (group: OrganizationGroup) => {
    if (!selectedOrganization) return;

    const name = window.prompt("Enter the new group name:", group.name);

    if (!name || !name.trim() || name.trim() === group.name) return;

    try {
      setActionLoading(true);

      await apiRequest(
        `/api/organization-sharing/${selectedOrganization.organization_id}/groups/${group.id}`,
        {
          method: "PATCH",
          body: JSON.stringify({ name: name.trim() }),
        }
      );

      showMessage("Group renamed successfully.");

      await loadCollaborationData(selectedOrganization.organization_id);
    } catch (error) {
      showMessage(
        error instanceof Error ? error.message : "Unable to rename group.",
        "error"
      );
    } finally {
      setActionLoading(false);
    }
  };

  const saveGroupMembers = async (group: OrganizationGroup) => {
    if (!selectedOrganization) return;

    try {
      setActionLoading(true);

      await apiRequest(
        `/api/organization-sharing/${selectedOrganization.organization_id}/groups/${group.id}/members`,
        {
          method: "PUT",
          body: JSON.stringify({
            user_ids: groupMemberSelections[group.id] || [],
          }),
        }
      );

      showMessage(`Members updated for ${group.name}.`);

      await loadCollaborationData(selectedOrganization.organization_id);
    } catch (error) {
      showMessage(
        error instanceof Error ? error.message : "Unable to update group members.",
        "error"
      );
    } finally {
      setActionLoading(false);
    }
  };

  const deleteGroup = async (group: OrganizationGroup) => {
    if (!selectedOrganization) return;

    if (!window.confirm(`Delete the group "${group.name}"?`)) return;

    try {
      setActionLoading(true);

      await apiRequest(
        `/api/organization-sharing/${selectedOrganization.organization_id}/groups/${group.id}`,
        { method: "DELETE" }
      );

      showMessage("Group deleted successfully.");

      await loadCollaborationData(selectedOrganization.organization_id);
    } catch (error) {
      showMessage(
        error instanceof Error ? error.message : "Unable to delete group.",
        "error"
      );
    } finally {
      setActionLoading(false);
    }
  };

  // ORGANIZATION SHARING

  const openShareDialog = (file: OrgFile) => {
    setShareFile(file);
    setShareScope("groups");
    setShareGroupIds([]);
    setShareUserIds([]);
    setSharePermission("download");
    setShareExpiry("");
  };

  const closeShareDialog = () => {
    setShareFile(null);
    setShareGroupIds([]);
    setShareUserIds([]);
    setShareExpiry("");
    setShareLoading(false);
  };

  const toggleNumberInList = (
    values: number[],
    value: number,
    setter: (values: number[]) => void
  ) => {
    setter(
      values.includes(value)
        ? values.filter((item) => item !== value)
        : [...values, value]
    );
  };

  const createOrganizationShare = async (
    event: React.FormEvent<HTMLFormElement>
  ) => {
    event.preventDefault();

    if (!selectedOrganization || !shareFile) return;

    if (shareScope === "groups" && shareGroupIds.length === 0) {
      showMessage("Select at least one group to share with.", "error");
      return;
    }

    if (shareScope === "users" && shareUserIds.length === 0) {
      showMessage("Select at least one member to share with.", "error");
      return;
    }

    try {
      setShareLoading(true);

      let expiryISO: string | null = null;

      if (shareExpiry) {
        expiryISO = convertISTToISO(shareExpiry);

        if (new Date(expiryISO) <= new Date()) {
          throw new Error("Expiry date must be in the future.");
        }
      }

      const payload = {
        file_id: shareFile.id,
        scope: shareScope,
        group_ids: shareScope === "groups" ? shareGroupIds : [],
        user_ids: shareScope === "users" ? shareUserIds : [],
        permission: sharePermission,
        expires_at: expiryISO,
      };

      await apiRequest(
        `/api/organization-sharing/${selectedOrganization.organization_id}/shares`,
        {
          method: "POST",
          body: JSON.stringify(payload),
        }
      );

      showMessage("Organization file shared successfully.");
      closeShareDialog();

      await loadCollaborationData(selectedOrganization.organization_id);
      await loadNotifications(false);
    } catch (error) {
      showMessage(
        error instanceof Error ? error.message : "Unable to share organization file.",
        "error"
      );
    } finally {
      setShareLoading(false);
    }
  };

  const revokeOrganizationShare = async (share: OrganizationShare) => {
    if (!selectedOrganization) return;

    if (!window.confirm(`Revoke access to "${share.file_name}"?`)) return;

    try {
      setActionLoading(true);

      await apiRequest(
        `/api/organization-sharing/${selectedOrganization.organization_id}/shares/${share.share_id}`,
        { method: "DELETE" }
      );

      showMessage("Share access revoked successfully.");

      await loadCollaborationData(selectedOrganization.organization_id);
    } catch (error) {
      showMessage(
        error instanceof Error ? error.message : "Unable to revoke share.",
        "error"
      );
    } finally {
      setActionLoading(false);
    }
  };

  const updateOrganizationShare = async (share: OrganizationShare) => {
    if (!selectedOrganization) return;

    const permission = window.prompt(
      'Enter permission: "view" or "download"',
      share.permission
    );

    if (permission === null) return;

    if (!["view", "download"].includes(permission.trim().toLowerCase())) {
      showMessage('Permission must be either "view" or "download".', "error");
      return;
    }

    const expiryInput = window.prompt(
      "Enter new expiry in ISO format, or leave empty for no expiry:",
      share.expires_at || ""
    );

    if (expiryInput === null) return;

    try {
      setActionLoading(true);

      const payload: {
        permission: string;
        expires_at?: string | null;
        clear_expiry?: boolean;
      } = {
        permission: permission.trim().toLowerCase(),
      };

      if (!expiryInput.trim()) {
        payload.clear_expiry = true;
      } else {
        const parsed = new Date(expiryInput);

        if (Number.isNaN(parsed.getTime())) {
          throw new Error("Please enter a valid expiry date.");
        }

        if (parsed <= new Date()) {
          throw new Error("Expiry date must be in the future.");
        }

        payload.expires_at = parsed.toISOString();
      }

      await apiRequest(
        `/api/organization-sharing/${selectedOrganization.organization_id}/shares/${share.share_id}`,
        {
          method: "PATCH",
          body: JSON.stringify(payload),
        }
      );

      showMessage("Share settings updated successfully.");

      await loadCollaborationData(selectedOrganization.organization_id);
    } catch (error) {
      showMessage(
        error instanceof Error ? error.message : "Unable to update share.",
        "error"
      );
    } finally {
      setActionLoading(false);
    }
  };

  const openReceivedFile = async (
    share: ReceivedShare,
    mode: "preview" | "download"
  ) => {
    if (!selectedOrganization) return;

    try {
      setActionLoading(true);

      const accessToken = sessionStorage.getItem("access_token");

      const endpoint =
        mode === "preview"
          ? `/api/organization-sharing/${selectedOrganization.organization_id}/received/${share.share_id}/preview`
          : `/api/organization-sharing/${selectedOrganization.organization_id}/received/${share.share_id}/download`;

      const response = await fetch(`${API}${endpoint}`, {
        headers: {
          Authorization: `Bearer ${accessToken}`,
        },
      });

      if (response.status === 401) {
        sessionStorage.removeItem("access_token");
        router.replace("/login");
        throw new Error("Session expired. Please log in again.");
      }

      if (!response.ok) {
        let detail = "Unable to access shared file.";

        try {
          const data = await response.json();
          detail = data.detail || data.message || detail;
        } catch {
          // Keep default error.
        }

        throw new Error(detail);
      }

      const blob = await response.blob();
      const url = window.URL.createObjectURL(blob);

      if (mode === "preview") {
        const anchor = document.createElement("a");
        anchor.href = url;
        anchor.target = "_blank";
        anchor.rel = "noopener noreferrer";
        document.body.appendChild(anchor);
        anchor.click();
        anchor.remove();
      } else {
        const anchor = document.createElement("a");
        anchor.href = url;
        anchor.download = share.file_name;
        document.body.appendChild(anchor);
        anchor.click();
        anchor.remove();

        showMessage("Shared file downloaded successfully.");
      }

      window.setTimeout(() => window.URL.revokeObjectURL(url), 60000);
    } catch (error) {
      showMessage(
        error instanceof Error ? error.message : "Unable to access shared file.",
        "error"
      );
    } finally {
      setActionLoading(false);
    }
  };

  const filteredMembers = useMemo(() => {
    const query = memberSearch.toLowerCase().trim();

    if (!query) return members;

    return members.filter(
      (member) =>
        member.name.toLowerCase().includes(query) ||
        member.email.toLowerCase().includes(query) ||
        member.role.toLowerCase().includes(query)
    );
  }, [members, memberSearch]);

  const filteredFiles = useMemo(() => {
    const query = fileSearch.toLowerCase().trim();

    return files.filter((file) => {
      const matchesSearch = file.filename.toLowerCase().includes(query);
      const matchesFolder =
        activeFolder === null || file.folder_id === activeFolder;

      return matchesSearch && matchesFolder;
    });
  }, [files, fileSearch, activeFolder]);

  const isAdmin =
    selectedOrganization?.organization_role === "Organization Admin";

  const activeMembers = members.filter((member) => member.is_active);

  const formatDate = (value?: string | null) => {
    if (!value) return "—";

    const date = new Date(value);
    if (Number.isNaN(date.getTime())) return "—";

    return date.toLocaleDateString("en-IN", {
      day: "2-digit",
      month: "short",
      year: "numeric",
    });
  };

  const formatDateTime = (value?: string | null) => {
    if (!value) return "No expiry";

    const date = new Date(value);
    if (Number.isNaN(date.getTime())) return "—";

    return date.toLocaleString("en-IN", {
      timeZone: "Asia/Kolkata",
      day: "2-digit",
      month: "short",
      year: "numeric",
      hour: "2-digit",
      minute: "2-digit",
    });
  };

  const formatSize = (bytes: number) => {
    if (!bytes) return "0 Bytes";

    const units = ["Bytes", "KB", "MB", "GB"];
    const index = Math.min(
      Math.floor(Math.log(bytes) / Math.log(1024)),
      units.length - 1
    );

    return `${(bytes / Math.pow(1024, index)).toFixed(
      index === 0 ? 0 : 2
    )} ${units[index]}`;
  };

  const folderNameFor = (folderId: number | null) => {
    if (!folderId) return "Root folder";

    return folders.find((folder) => folder.id === folderId)?.name || "Folder";
  };

  const navButton = (section: Section, label: string, icon: string) => (
    <button
      key={section}
      type="button"
      onClick={() => setCurrentSection(section)}
      className={`org-nav-item ${currentSection === section ? "active" : ""}`}
    >
      <span className="text-lg">{icon}</span>
      {label}
    </button>
  );

  const sectionTab = (section: Section, label: string) => (
    <button
      key={section}
      type="button"
      onClick={() => setCurrentSection(section)}
      className={`org-section-tab ${currentSection === section ? "active" : ""}`}
    >
      {label}
    </button>
  );

  if (loading || !token) {
    return (
      <main className="min-h-screen bg-gradient-to-br from-[#eaf7f1] via-[#f4faf7] to-[#eaf4f5] flex items-center justify-center">
        <div className="text-center">
          <div className="h-11 w-11 border-4 border-[#d8d8fa] border-t-[#5145cd] rounded-full animate-spin mx-auto" />
          <p className="mt-4 text-slate-600">
            Loading organization workspace...
          </p>
        </div>
      </main>
    );
  }

  return (
    <main className="organization-dashboard-shell min-h-screen bg-gradient-to-br from-[#eaf7f1] via-[#f4faf7] to-[#eaf4f5] text-slate-800">
      <style jsx global>{`
        .organization-dashboard-shell {
          --ts-purple: #5145cd;
          --ts-purple-dark: #4035b5;
          --ts-mint: #edf7f2;
          --ts-olive: #78834a;
          background-attachment: fixed;
        }
        .organization-dashboard-shell button,
        .organization-dashboard-shell input,
        .organization-dashboard-shell select {
          transition: background-color .18s ease, border-color .18s ease,
            box-shadow .18s ease, transform .18s ease;
        }
        .organization-dashboard-shell button:focus-visible,
        .organization-dashboard-shell input:focus-visible,
        .organization-dashboard-shell select:focus-visible {
          outline: 3px solid rgba(81,69,205,.22);
          outline-offset: 2px;
        }
        .organization-dashboard-shell aside {
          box-shadow: 8px 0 28px rgba(42,72,58,.035);
        }
        .organization-dashboard-shell header {
          position: sticky;
          top: 0;
          z-index: 40;
        }
        .organization-dashboard-shell .rounded-2xl.border,
        .organization-dashboard-shell .rounded-2xl.bg-white {
          box-shadow: 0 8px 28px rgba(42,72,58,.045);
        }
        .organization-dashboard-shell table thead {
          background: linear-gradient(90deg, #f0efff 0%, #eff8f3 100%);
        }
        .organization-dashboard-shell tbody tr {
          transition: background-color .16s ease;
        }
        .organization-dashboard-shell input:not([type=file]),
        .organization-dashboard-shell select {
          border-color: #dce8e1;
        }
        .organization-dashboard-shell input:not([type=file]):focus,
        .organization-dashboard-shell select:focus {
          border-color: #8178df;
          box-shadow: 0 0 0 4px rgba(81,69,205,.09);
        }
        .organization-dashboard-shell button:disabled {
          cursor: not-allowed;
        }
        @media (max-width: 767px) {
          .organization-dashboard-shell header {
            position: relative;
          }
          .organization-dashboard-shell main {
            overflow-x: hidden;
          }
        }
        @media (prefers-reduced-motion: reduce) {
          .organization-dashboard-shell *,
          .organization-dashboard-shell *::before,
          .organization-dashboard-shell *::after {
            scroll-behavior: auto !important;
            transition-duration: .01ms !important;
            animation-duration: .01ms !important;
          }
        }

        /* TrustShare organization workspace — refined visual system */
        .organization-dashboard-shell {
          --org-ink: #25243b;
          --org-muted: #74758b;
          --org-accent: #6755c8;
          --org-accent-dark: #5141ad;
          --org-accent-soft: #f0edff;
          --org-line: #e7e6f0;
          --org-surface: rgba(255,255,255,.92);
          background:
            radial-gradient(circle at 8% 3%, rgba(226,220,255,.58), transparent 28rem),
            radial-gradient(circle at 96% 8%, rgba(220,241,233,.56), transparent 25rem),
            linear-gradient(135deg,#f4f5fb 0%,#f8f9fc 54%,#f1f6f5 100%) !important;
          color: var(--org-ink) !important;
        }
        .organization-dashboard-shell > .flex { min-height: 100vh; }
        .organization-dashboard-shell .org-sidebar {
          position: sticky; top: 0; height: 100vh; min-height: 100vh;
          width: 272px; flex: 0 0 272px; padding: 27px 18px 20px;
          background: linear-gradient(165deg,#24233f 0%,#302b50 58%,#39345c 100%) !important;
          border-right: 1px solid rgba(255,255,255,.08);
          box-shadow: 14px 0 40px rgba(37,35,65,.10);
        }
        .organization-dashboard-shell .org-brand-mark {
          background: linear-gradient(145deg,#8a79e4,#6552c7) !important;
          border: 1px solid rgba(255,255,255,.24);
          box-shadow: 0 9px 22px rgba(15,12,40,.28);
        }
        .organization-dashboard-shell .org-sidebar-label {
          color: #b8b0e9 !important; letter-spacing: .16em;
          font-size: 10px; margin: 3px 0 12px;
        }
        .organization-dashboard-shell .org-nav-item {
          display:flex; align-items:center; gap:12px; width:100%;
          min-height:47px; margin:0 0 7px; padding:11px 13px;
          border:1px solid transparent; border-radius:13px;
          color:#d7d5e8; background:transparent; text-align:left;
          font-size:12px; font-weight:700; cursor:pointer;
          transition:all .18s ease;
        }
        .organization-dashboard-shell .org-nav-item:hover {
          color:#fff; background:rgba(255,255,255,.085); transform:translateX(2px);
        }
        .organization-dashboard-shell .org-nav-item.active {
          color:#fff; background:linear-gradient(110deg,#7160d1,#8474df);
          border-color:rgba(255,255,255,.16);
          box-shadow:0 9px 20px rgba(13,10,40,.22);
        }
        .organization-dashboard-shell .org-sidebar-bottom {
          border-top:1px solid rgba(255,255,255,.14);
          margin-top:auto; padding-top:16px;
        }
        .organization-dashboard-shell .org-personal-link {
          color:#e0def0; background:rgba(255,255,255,.055);
        }
        .organization-dashboard-shell .org-personal-link:hover { background:rgba(255,255,255,.12); color:#fff; }
        .organization-dashboard-shell .org-signout-link {
          color:#f1c4cf; background:rgba(213,91,119,.09);
        }
        .organization-dashboard-shell .org-signout-link:hover { color:#fff; background:rgba(213,91,119,.2); }
        .organization-dashboard-shell section.flex-1 { background:transparent; }
        .organization-dashboard-shell header {
          background:rgba(255,255,255,.84) !important;
          border-color:rgba(226,226,239,.9) !important;
          box-shadow:0 5px 22px rgba(42,39,76,.035);
          backdrop-filter:blur(18px);
        }
        .organization-dashboard-shell header h2 { color:var(--org-ink) !important; letter-spacing:-.02em; }
        .organization-dashboard-shell header button {
          border-radius:12px !important;
        }
        .organization-dashboard-shell .max-w-7xl { max-width:1440px; }
        .organization-dashboard-shell .org-stat-card {
          position:relative; overflow:hidden; min-height:142px;
          background:var(--org-surface) !important; color:var(--org-ink) !important;
          border-color:var(--org-line) !important;
          box-shadow:0 10px 28px rgba(41,38,75,.055) !important;
          transition:transform .2s ease,box-shadow .2s ease;
        }
        .organization-dashboard-shell .org-stat-card:hover {
          transform:translateY(-3px); box-shadow:0 16px 32px rgba(41,38,75,.09) !important;
        }
        .organization-dashboard-shell .org-stat-card:before {
          content:""; position:absolute; left:0; top:0; bottom:0; width:4px;
          background:linear-gradient(180deg,#8c7ce2,#6654c7);
        }
        .organization-dashboard-shell .org-stat-card p { color:#77768d !important; }
        .organization-dashboard-shell .org-stat-card h3 { color:#292740 !important; }
        .organization-dashboard-shell .org-section-tabs {
          gap:8px !important; padding:5px 5px 0;
          border-color:#e4e2ef !important;
        }
        .organization-dashboard-shell .org-section-tab {
          padding:11px 14px 13px; border:0; border-bottom:2px solid transparent;
          color:#77768c; font-size:12px; font-weight:750; background:transparent;
          white-space:nowrap; transition:all .18s ease;
        }
        .organization-dashboard-shell .org-section-tab:hover { color:var(--org-accent); background:#f2f0ff; border-radius:10px 10px 0 0; }
        .organization-dashboard-shell .org-section-tab.active { color:var(--org-accent); border-bottom-color:var(--org-accent); }
        .organization-dashboard-shell .org-welcome-banner {
          position:relative; overflow:hidden;
          background:linear-gradient(115deg,#292743 0%,#46406e 66%,#5c5391 100%) !important;
          border-color:rgba(255,255,255,.24) !important;
          box-shadow:0 18px 38px rgba(42,38,83,.14) !important;
        }
        .organization-dashboard-shell .org-welcome-banner:after {
          content:""; position:absolute; width:260px; height:260px; right:9%; top:-190px;
          border:1px solid rgba(255,255,255,.16); border-radius:50%;
          box-shadow:0 0 0 28px rgba(255,255,255,.035),0 0 0 58px rgba(255,255,255,.025);
          pointer-events:none;
        }
        .organization-dashboard-shell .org-welcome-banner button { border-radius:12px !important; }
        /* Welcome banner contrast: keep all hero copy readable on the dark background. */
        .organization-dashboard-shell .org-welcome-banner > div:first-child > div:first-child > p:first-child {
          color:#d9d2ff !important; font-weight:800 !important;
        }
        .organization-dashboard-shell .org-welcome-banner > div:first-child > div:first-child > h2 {
          color:#ffffff !important; font-weight:850 !important;
          text-shadow:0 2px 12px rgba(0,0,0,.15);
        }
        .organization-dashboard-shell .org-welcome-banner > div:first-child > div:first-child > p:last-child {
          color:#e5e2f5 !important; font-weight:500 !important;
        }
        .organization-dashboard-shell .rounded-2xl.border,
        .organization-dashboard-shell .rounded-2xl.bg-white,
        .organization-dashboard-shell .rounded-3xl.border {
          border-color:var(--org-line) !important;
          box-shadow:0 9px 26px rgba(41,38,75,.055) !important;
        }
        .organization-dashboard-shell h1,.organization-dashboard-shell h2,
        .organization-dashboard-shell h3 { letter-spacing:-.025em; }
        .organization-dashboard-shell input:not([type=file]),
        .organization-dashboard-shell select,
        .organization-dashboard-shell textarea {
          border-color:#deddea !important; border-radius:11px !important;
          background:#fff !important; color:#292740 !important;
        }
        .organization-dashboard-shell input:focus,
        .organization-dashboard-shell select:focus,
        .organization-dashboard-shell textarea:focus {
          border-color:#8b7ce0 !important; box-shadow:0 0 0 4px rgba(103,85,200,.11) !important;
          outline:none;
        }
        .organization-dashboard-shell table { border-collapse:separate; border-spacing:0; }
        .organization-dashboard-shell table thead { background:#f2f0fb !important; }
        .organization-dashboard-shell table th {
          color:#5a567b !important; font-size:10px; font-weight:800;
          letter-spacing:.07em; text-transform:uppercase;
        }
        .organization-dashboard-shell table td { color:#55556b; border-color:#eeedf4 !important; }
        .organization-dashboard-shell table tbody tr:hover { background:#f8f7ff !important; }
        .organization-dashboard-shell button:focus-visible,
        .organization-dashboard-shell input:focus-visible,
        .organization-dashboard-shell select:focus-visible {
          outline:3px solid rgba(103,85,200,.24); outline-offset:2px;
        }
        @media (max-width:767px) {
          .organization-dashboard-shell .org-sidebar { display:none !important; }
          .organization-dashboard-shell .org-section-tabs { gap:4px !important; }
          .organization-dashboard-shell .org-section-tab { padding:10px 9px 12px; }
          .organization-dashboard-shell .org-stat-card { min-height:125px; padding:17px !important; }
          .organization-dashboard-shell .org-welcome-banner { border-radius:20px !important; }
        }
      
        /* Alignment only: keep original colors, cards, sidebar and navigation. */
        .organization-dashboard-shell { font-family: Arial, Helvetica, sans-serif; }
        .organization-dashboard-shell .org-content { width:100%; min-width:0; }
        .organization-dashboard-shell .org-summary-grid { align-items:stretch; gap:16px; }
        .organization-dashboard-shell .org-summary-grid .org-stat-card {
          min-width:0; display:grid; grid-template-rows:auto 1fr auto; align-items:center; row-gap:9px;
        }
        .organization-dashboard-shell .org-summary-grid .org-stat-card > div,
        .organization-dashboard-shell .org-summary-grid .org-stat-card > h3 { margin-top:0; align-self:center; }
        .organization-dashboard-shell .org-summary-grid .org-stat-card > p:last-child { margin-top:0; align-self:end; }
        .organization-dashboard-shell .org-summary-grid .org-stat-card h3 { overflow-wrap:anywhere; }
        .organization-dashboard-shell .org-sidebar { overflow-y:auto; }
        .organization-dashboard-shell .org-section-tabs { align-items:center; gap:8px !important; }
        .organization-dashboard-shell .org-welcome-banner > div:first-child > div:last-child { align-items:stretch; }
        .organization-dashboard-shell .org-welcome-banner > div:first-child > div:last-child > button { min-height:44px; }
        .organization-dashboard-shell table th, .organization-dashboard-shell table td { vertical-align:middle; }
        @media (max-width:767px) {
          .organization-dashboard-shell .org-summary-grid { grid-template-columns:repeat(2,minmax(0,1fr)); gap:10px; margin-bottom:24px; }
          .organization-dashboard-shell .org-summary-grid .org-stat-card { min-height:125px; }
          .organization-dashboard-shell .org-content { padding:16px; }
          .organization-dashboard-shell header > div:last-child { width:100%; justify-content:flex-end; }
          .organization-dashboard-shell header > div:last-child > .relative { position:static !important; }
          .organization-dashboard-shell header [aria-label="Notification centre"] { top:calc(100% + 8px) !important; right:12px !important; left:auto !important; }
        }
        @media (max-width:350px) {
          .organization-dashboard-shell .org-summary-grid { grid-template-columns:1fr; }
        }
      `}</style>

      <div className="flex min-h-screen">
  {/* SIDEBAR */}
  <aside className="org-sidebar hidden md:flex w-64 shrink-0 flex-col p-6">
    {/* LOGO */}
    <div className="flex items-center gap-3 mb-10">
      <div className="org-brand-mark h-11 w-11 rounded-xl text-white flex items-center justify-center font-bold text-xl shadow-sm">
        T
      </div>
      <div>
        <h1 className="text-xl font-bold text-white">TrustShare</h1>
        <p className="text-xs text-[#b9d5ca]">Organization Workspace</p>
      </div>
    </div>

    <p className="org-sidebar-label text-xs font-bold uppercase tracking-wider mb-3">
      Workspace
    </p>

    {navButton("overview", "Overview", "◫")}
    {navButton("files", "Organization Files", "▤")}
    {navButton("members", "Members", "♙")}
    {navButton("groups", "Team Groups", "👥")}
    {navButton("shares", "Shared by Organization", "🔗")}
    {navButton("received", "Shared with Me", "📥")}

    <div className="org-sidebar-bottom mt-auto pt-5 space-y-2">
      <button
        onClick={() => router.push("/dashboard")}
        className="org-personal-link w-full text-left px-4 py-3 rounded-xl text-sm font-medium transition-colors"
      >
        Personal Dashboard
      </button>

      {/* KEEP YOUR EXISTING SIGN OUT BUTTON HERE */}

            <button
              onClick={() => {
                sessionStorage.removeItem("access_token");
                router.replace("/login");
              }}
              className="org-signout-link w-full text-left px-4 py-3 rounded-xl text-sm font-semibold"
            >
              Sign Out
            </button>
          </div>
        </aside>

        {/* MAIN CONTENT */}
        <section className="flex-1 min-w-0">
          {/* TOP BAR */}
          <header className="bg-white/90 backdrop-blur border-b border-[#dcebe3] px-5 md:px-9 py-4 flex flex-wrap items-center justify-between gap-3">
            <div>
              <p className="text-xs text-slate-500">
                TrustShare / Organization Workspace
              </p>
              <h2 className="text-lg font-bold text-slate-900">
                Organization Portal
              </h2>
            </div>

            <div className="flex items-center gap-3">
              <span className="hidden sm:inline-flex px-3 py-2 rounded-full bg-[#edf5e7] text-[#68743e] text-xs font-bold">
                Organization Account
              </span>

              {/* NOTIFICATION BELL */}
              <div className="relative">
                <button
                  type="button"
                  onClick={() => setNotificationOpen((open) => !open)}
                  aria-label={`Notifications${unreadNotificationCount > 0 ? `, ${unreadNotificationCount} unread` : ""}`}
                  aria-expanded={notificationOpen}
                  className="relative h-10 w-10 rounded-xl border border-[#dcebe3] bg-white text-[#5145cd] hover:bg-[#f3f2ff] flex items-center justify-center"
                >
                  <span className="text-xl" aria-hidden="true">🔔</span>
                  {unreadNotificationCount > 0 && (
                    <span className="absolute -right-1.5 -top-1.5 min-w-[20px] h-5 px-1 rounded-full bg-red-500 text-white text-[10px] font-bold flex items-center justify-center border-2 border-white">
                      {unreadNotificationCount > 99
                        ? "99+"
                        : unreadNotificationCount}
                    </span>
                  )}
                </button>

                {notificationOpen && (
                  <div
                    role="region"
                    aria-label="Notification centre"
                    className="absolute right-0 top-12 z-[90] w-[min(390px,calc(100vw-2rem))] sm:w-[390px] max-h-[min(70vh,560px)] overflow-hidden rounded-2xl border border-[#dcebe3] bg-white shadow-2xl"
                  >
                    <div className="flex items-center justify-between gap-3 border-b border-[#e8eee9] px-4 py-4">
                      <div>
                        <h3 className="font-bold text-slate-900">
                          Notifications
                        </h3>
                        <p className="mt-0.5 text-xs text-slate-500">
                          {unreadNotificationCount} unread notification
                          {unreadNotificationCount === 1 ? "" : "s"}
                        </p>
                      </div>

                      <div className="flex items-center gap-2">
                        {unreadNotificationCount > 0 && (
                          <button
                            type="button"
                            onClick={markAllNotificationsRead}
                            className="text-xs font-bold text-[#5145cd] hover:underline"
                          >
                            Mark all read
                          </button>
                        )}
                        <button
                          type="button"
                          onClick={() => loadNotifications(true)}
                          disabled={notificationLoading}
                          aria-label="Refresh notifications"
                          className="h-8 w-8 rounded-lg bg-[#f3f2ff] text-[#5145cd] hover:bg-[#e7e5ff] disabled:opacity-50"
                        >
                          ↻
                        </button>
                      </div>
                    </div>

                    <div className="max-h-[min(60vh,470px)] overflow-y-auto">
                      {notificationLoading && notifications.length === 0 ? (
                        <div className="px-5 py-10 text-center text-sm text-slate-500">
                          Loading notifications...
                        </div>
                      ) : notifications.length === 0 ? (
                        <div className="px-5 py-10 text-center">
                          <div className="mb-3 text-3xl">🔔</div>
                          <p className="font-semibold text-slate-800">
                            You’re all caught up
                          </p>
                          <p className="mt-1 text-xs text-slate-500">
                            New TrustShare updates will appear here.
                          </p>
                        </div>
                      ) : (
                        <div className="divide-y divide-slate-100">
                          {notifications.map((notification) => (
                            <div
                              key={notification.id}
                              className={`px-4 py-4 transition ${
                                notification.is_read
                                  ? "bg-white"
                                  : "bg-[#f4faf7]"
                              }`}
                            >
                              <div className="flex items-start gap-3">
                                <span
                                  className={`mt-1 h-2.5 w-2.5 shrink-0 rounded-full ${
                                    notification.is_read
                                      ? "bg-slate-200"
                                      : "bg-[#5145cd]"
                                  }`}
                                />
                                <div className="min-w-0 flex-1">
                                  <div className="flex items-start justify-between gap-2">
                                    <p className="text-sm font-bold text-slate-800">
                                      {notification.title}
                                    </p>
                                    {!notification.is_read && (
                                      <span className="shrink-0 rounded-full bg-[#eeeefe] px-2 py-0.5 text-[10px] font-bold text-[#5145cd]">
                                        NEW
                                      </span>
                                    )}
                                  </div>
                                  <p className="mt-1 whitespace-pre-wrap break-words text-xs leading-5 text-slate-600">
                                    {notification.message}
                                  </p>
                                  {notification.created_at && (
                                    <p className="mt-2 text-[10px] text-slate-400">
                                      {formatNotificationDate(
                                        notification.created_at
                                      )}
                                    </p>
                                  )}
                                  {!notification.is_read && (
                                    <button
                                      type="button"
                                      onClick={() =>
                                        markNotificationRead(notification.id)
                                      }
                                      className="mt-2 text-xs font-bold text-[#5145cd] hover:underline"
                                    >
                                      Mark as read
                                    </button>
                                  )}
                                </div>
                              </div>
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                  </div>
                )}
              </div>

              <button
                onClick={refreshData}
                disabled={actionLoading}
                className="px-4 py-2 rounded-xl border border-[#d9d9f4] text-[#5145cd] text-sm font-semibold hover:bg-[#f3f2ff] disabled:opacity-50"
              >
                ↻ Refresh
              </button>
            </div>
          </header>

          {/* MOBILE NAVIGATION */}
          <div className="md:hidden bg-white border-b border-[#dcebe3] px-4 py-3">
            <div className="flex gap-2 overflow-x-auto pb-1">
              {(
                [
                  ["overview", "Overview", "◫"],
                  ["files", "Files", "▤"],
                  ["members", "Members", "♙"],
                  ["groups", "Groups", "👥"],
                  ["shares", "Shared", "🔗"],
                  ["received", "Received", "📥"],
                ] as [Section, string, string][]
              ).map(([section, label, icon]) => (
                <button
                  key={section}
                  type="button"
                  onClick={() => setCurrentSection(section)}
                  className={`shrink-0 rounded-xl px-3 py-2 text-xs font-bold ${
                    currentSection === section
                      ? "bg-[#eeeefe] text-[#5145cd]"
                      : "bg-[#f4faf7] text-slate-600"
                  }`}
                >
                  {icon} {label}
                </button>
              ))}
            </div>
            <button
              type="button"
              onClick={() => router.push("/dashboard")}
              className="mt-2 rounded-xl bg-[#5145cd] px-3 py-2 text-xs font-bold text-white"
            >
              Personal Dashboard ↗
            </button>
            <button
              type="button"
              onClick={() => {
                sessionStorage.removeItem("access_token");
                router.replace("/login");
              }}
              className="mt-2 ml-2 rounded-xl border border-[#ded9e9] bg-white px-3 py-2 text-xs font-bold text-[#5145cd]"
            >
              Sign Out
            </button>
          </div>

          <div className="org-content p-5 md:p-9 max-w-7xl mx-auto">
            {/* ORGANIZATION SELECTOR */}
            <div className="flex flex-col lg:flex-row lg:items-end justify-between gap-5 mb-8">
              <div>
                <p className="text-sm text-[#78834a] font-bold mb-1">
                  ORGANIZATION WORKSPACE
                </p>
                <h1 className="text-3xl font-bold text-slate-900">
                  {selectedOrganization?.organization_name || "My Organization"}
                </h1>
                <p className="text-slate-500 mt-2">
                  Manage your organization, members, groups, files and access.
                </p>
              </div>

              {organizations.length > 1 && (
                <div className="w-full lg:w-72">
                  <label className="block text-sm font-semibold mb-2">
                    Switch organization
                  </label>
                  <select
                    value={selectedOrganization?.organization_id || ""}
                    onChange={(event) => {
                      const org = organizations.find(
                        (item) =>
                          item.organization_id === Number(event.target.value)
                      );
                      if (org) setSelectedOrganization(org);
                    }}
                    className="w-full bg-white border border-slate-200 rounded-xl px-4 py-3 outline-none"
                  >
                    {organizations.map((org) => (
                      <option
                        key={org.organization_id}
                        value={org.organization_id}
                      >
                        {org.organization_name}
                      </option>
                    ))}
                  </select>
                </div>
              )}
            </div>

            {/* FEEDBACK MESSAGE */}
            {message && (
              <div
                role="status"
                aria-live="polite"
                className={`mb-6 rounded-xl px-4 py-3 text-sm border ${
                  messageType === "success"
                    ? "bg-[#edf5e7] border-[#d8e5c8] text-[#536333]"
                    : "bg-red-50 border-red-200 text-red-700"
                }`}
              >
                {message}
                <button
                  type="button"
                  onClick={() => setMessage("")}
                  className="float-right font-bold"
                  aria-label="Dismiss message"
                >
                  ×
                </button>
              </div>
            )}

            {!selectedOrganization ? (
              <div className="bg-white rounded-2xl border border-slate-200 p-10 text-center shadow-sm">
                <div className="text-4xl mb-4">▣</div>
                <h3 className="text-xl font-bold text-slate-900">
                  No organization found
                </h3>
                <p className="text-slate-500 mt-2">
                  This account is not currently an active member of an
                  organization.
                </p>
              </div>
            ) : (
              <>
                {/* SUMMARY CARDS */}
                <div className="org-summary-grid grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-5 mb-8">
                  <div className="org-stat-card rounded-2xl p-6 border">
                    <p className="text-sm font-medium text-white/80">
                      Total Members
                    </p>
                    <div className="flex items-end justify-between mt-3">
                      <h3 className="text-3xl font-bold">
                        {selectedOrganization.member_count}
                      </h3>
                      <span className="text-2xl">♙</span>
                    </div>
                    <p className="text-xs text-white/70 mt-2">
                      Organization memberships
                    </p>
                  </div>

                  <div className="org-stat-card rounded-2xl p-6 border">
                    <p className="text-sm font-medium text-white/80">
                      Organization Files
                    </p>
                    <div className="flex items-end justify-between mt-3">
                      <h3 className="text-3xl font-bold">{files.length}</h3>
                      <span className="text-2xl">▤</span>
                    </div>
                    <p className="text-xs text-white/70 mt-2">
                      Securely stored files
                    </p>
                  </div>

                  <div className="org-stat-card rounded-2xl p-6 border">
                    <p className="text-sm font-medium text-white/80">
                      Your Organization Role
                    </p>
                    <h3 className="text-lg font-bold mt-4">
                      {selectedOrganization.organization_role}
                    </h3>
                    <p className="text-xs text-white/70 mt-2">
                      Your current access level
                    </p>
                  </div>

                  <div className="org-stat-card rounded-2xl p-6 border">
                    <p className="text-sm font-medium text-white/80">
                      Active Groups
                    </p>
                    <h3 className="text-3xl font-bold mt-3">{groups.length}</h3>
                    <p className="text-xs text-white/70 mt-2">
                      Organization teams
                    </p>
                  </div>
                </div>

                {/* SECTION TABS */}
                <div className="org-section-tabs flex flex-wrap gap-6 border-b mb-6 overflow-x-auto">
                  {sectionTab("overview", "Overview")}
                  {sectionTab("files", `Files (${files.length})`)}
                  {sectionTab("members", `Members (${members.length})`)}
                  {sectionTab("groups", `Groups (${groups.length})`)}
                  {sectionTab("shares", `Shared (${organizationShares.length})`)}
                  {sectionTab("received", `Received (${receivedShares.length})`)}
                </div>

                {/* OVERVIEW */}
                {currentSection === "overview" && (
                  <>
                    <div className="org-welcome-banner mb-6 rounded-3xl border p-5 md:p-6 shadow-sm">
                      <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-5">
                        <div>
                          <p className="text-xs font-extrabold tracking-[.16em] text-[#78834a]">
                            YOUR TEAM, IN ONE PLACE
                          </p>
                          <h2 className="mt-2 text-xl md:text-2xl font-extrabold tracking-tight text-slate-900">
                            Welcome to your organization workspace
                          </h2>
                          <p className="mt-2 max-w-2xl text-sm leading-6 text-slate-600">
                            Organize your team, manage groups, share documents
                            securely and control access from one place.
                          </p>
                        </div>
                        <div className="flex flex-wrap gap-2">
                          <button
                            type="button"
                            onClick={() => setCurrentSection("files")}
                            className="rounded-xl bg-[#5145cd] px-4 py-3 text-sm font-bold text-white shadow-md hover:bg-[#4035b5]"
                          >
                            Open files →
                          </button>
                          <button
                            type="button"
                            onClick={() => setCurrentSection("groups")}
                            className="rounded-xl border border-[#dce3d8] bg-white px-4 py-3 text-sm font-bold text-[#65713f] hover:bg-[#f4f8ee]"
                          >
                            Manage groups
                          </button>
                          <button
                            type="button"
                            onClick={() => setCurrentSection("received")}
                            className="rounded-xl border border-[#dedcf7] bg-white px-4 py-3 text-sm font-bold text-[#5145cd] hover:bg-[#f5f4ff]"
                          >
                            Received files
                          </button>
                        </div>
                      </div>

                      <div className="mt-5 grid grid-cols-1 sm:grid-cols-3 gap-3">
                        <div className="rounded-2xl border border-white bg-white/80 px-4 py-3">
                          <p className="text-xs font-semibold text-slate-500">
                            Workspace status
                          </p>
                          <p className="mt-1 flex items-center gap-2 text-sm font-bold text-[#61713d]">
                            <span className="h-2 w-2 rounded-full bg-[#78834a]" />
                            Active workspace
                          </p>
                        </div>
                        <div className="rounded-2xl border border-white bg-white/80 px-4 py-3">
                          <p className="text-xs font-semibold text-slate-500">
                            Access level
                          </p>
                          <p className="mt-1 text-sm font-bold text-[#5145cd]">
                            {selectedOrganization.organization_role}
                          </p>
                        </div>
                        <div className="rounded-2xl border border-white bg-white/80 px-4 py-3">
                          <p className="text-xs font-semibold text-slate-500">
                            File protection
                          </p>
                          <p className="mt-1 text-sm font-bold text-[#61713d]">
                            AES-256 encrypted storage
                          </p>
                        </div>
                      </div>
                    </div>

                    <div className="grid grid-cols-1 xl:grid-cols-3 gap-6">
                      <div className="xl:col-span-2 bg-white border border-[#dcebe3] rounded-2xl p-6 shadow-sm">
                        <h3 className="text-lg font-bold text-slate-900">
                          Organization Details
                        </h3>
                        <p className="text-sm text-slate-500 mt-1 mb-6">
                          Information about your current workspace.
                        </p>

                        <div className="space-y-5">
                          <div className="flex justify-between gap-4 border-b border-slate-100 pb-4">
                            <span className="text-sm text-slate-500">
                              Organization Name
                            </span>
                            <span className="text-sm font-semibold text-right">
                              {selectedOrganization.organization_name}
                            </span>
                          </div>
                          <div className="flex justify-between gap-4 border-b border-slate-100 pb-4">
                            <span className="text-sm text-slate-500">
                              Organization ID
                            </span>
                            <span className="text-sm font-semibold">
                              #{selectedOrganization.organization_id}
                            </span>
                          </div>
                          <div className="flex justify-between gap-4 border-b border-slate-100 pb-4">
                            <span className="text-sm text-slate-500">
                              Your Role
                            </span>
                            <span className="text-sm font-semibold text-[#5145cd]">
                              {selectedOrganization.organization_role}
                            </span>
                          </div>
                          <div className="flex justify-between gap-4">
                            <span className="text-sm text-slate-500">
                              Active Members
                            </span>
                            <span className="text-sm font-semibold">
                              {activeMembers.length}
                            </span>
                          </div>
                        </div>
                      </div>

                      <div className="bg-gradient-to-br from-[#5145cd] via-[#6259bb] to-[#78834a] rounded-2xl p-6 text-white shadow-sm">
                        <p className="text-white/80 text-sm font-semibold">
                          WORKSPACE ACCESS
                        </p>
                        <h3 className="text-2xl font-bold mt-4">
                          {isAdmin ? "Administrator Access" : "Member Access"}
                        </h3>
                        <p className="text-sm text-white/90 mt-3 leading-6">
                          {isAdmin
                            ? "Manage organization members, assign roles, create groups and share files with your organization."
                            : "Access organization information, participate in groups and securely share files with permitted members."}
                        </p>
                        <div className="flex flex-col gap-3 mt-7">
                          <button
                            onClick={() => setCurrentSection("files")}
                            className="px-4 py-3 rounded-xl bg-white text-[#5145cd] text-sm font-bold hover:bg-[#f3f2ff]"
                          >
                            Open Organization Files →
                          </button>
                          <button
                            onClick={() => setCurrentSection("groups")}
                            className="px-4 py-3 rounded-xl bg-white/15 border border-white/30 text-white text-sm font-semibold hover:bg-white/25"
                          >
                            View Team Groups
                          </button>
                        </div>
                      </div>
                    </div>
                  </>
                )}

                {/* ORGANIZATION FILES */}
                {currentSection === "files" && (
                  <div className="space-y-6">
                    <div className="bg-white border border-[#dcebe3] rounded-2xl p-6 shadow-sm">
                      <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4">
                        <div>
                          <h3 className="text-xl font-bold text-slate-900">
                            Organization File Manager
                          </h3>
                          <p className="text-sm text-slate-500 mt-1">
                            Upload, organize and securely access your team&apos;s
                            documents.
                          </p>
                        </div>
                        <span className="inline-flex w-fit items-center gap-2 rounded-full bg-[#edf5e7] px-3 py-2 text-xs font-bold text-[#68743e]">
                          <span className="h-2 w-2 rounded-full bg-[#78834a]" />
                          AES-256 encrypted storage
                        </span>
                      </div>
                    </div>

                    <div className="grid grid-cols-1 xl:grid-cols-2 gap-6">
                      {/* UPLOAD */}
                      <div className="bg-white border border-[#dcebe3] rounded-2xl p-6 shadow-sm">
                        <h3 className="text-lg font-bold text-slate-900">
                          Upload Organization File
                        </h3>
                        <p className="text-sm text-slate-500 mt-1 mb-5">
                          Supported: PDF, PNG, JPG and TXT. Maximum 10 MB.
                        </p>

                        <form
                          onSubmit={uploadOrganizationFile}
                          className="space-y-4"
                        >
                          <label className="block">
                            <span className="block text-sm font-semibold mb-2">
                              Select file
                            </span>
                            <input
                              id="organization-file-input"
                              type="file"
                              accept=".pdf,.png,.jpg,.jpeg,.txt"
                              required
                              onChange={(event) =>
                                setSelectedFile(
                                  event.target.files?.[0] || null
                                )
                              }
                              className="block w-full text-sm text-slate-600 file:mr-4 file:rounded-xl file:border-0 file:bg-[#eeeefe] file:px-4 file:py-3 file:text-sm file:font-bold file:text-[#5145cd] hover:file:bg-[#e3e2fc]"
                            />
                          </label>

                          <label className="block">
                            <span className="block text-sm font-semibold mb-2">
                              Destination folder
                            </span>
                            <select
                              value={uploadFolderId}
                              onChange={(event) =>
                                setUploadFolderId(event.target.value)
                              }
                              className="w-full border rounded-xl px-4 py-3 outline-none"
                            >
                              <option value="">Root folder</option>
                              {folders.map((folder) => (
                                <option key={folder.id} value={folder.id}>
                                  {folder.name}
                                </option>
                              ))}
                            </select>
                          </label>

                          {selectedFile && (
                            <div className="rounded-xl bg-[#edf7f2] border border-[#dcebe3] px-4 py-3 text-sm">
                              <p className="font-semibold text-slate-800">
                                {selectedFile.name}
                              </p>
                              <p className="text-xs text-slate-500 mt-1">
                                {formatSize(selectedFile.size)}
                              </p>
                            </div>
                          )}

                          <button
                            type="submit"
                            disabled={actionLoading || !selectedFile}
                            className="w-full rounded-xl bg-[#5145cd] px-5 py-3 text-sm font-bold text-white shadow-sm hover:bg-[#4035b5] disabled:opacity-50"
                          >
                            {actionLoading
                              ? "Please wait..."
                              : "↑ Upload and Encrypt File"}
                          </button>
                        </form>
                      </div>

                      {/* FOLDER CREATION */}
                      <div className="bg-white border border-[#dcebe3] rounded-2xl p-6 shadow-sm">
                        <h3 className="text-lg font-bold text-slate-900">
                          Create Folder
                        </h3>
                        <p className="text-sm text-slate-500 mt-1 mb-5">
                          Organize organization documents into folders.
                        </p>

                        <form onSubmit={createFolder} className="space-y-4">
                          <label className="block">
                            <span className="block text-sm font-semibold mb-2">
                              Folder name
                            </span>
                            <input
                              type="text"
                              required
                              maxLength={150}
                              value={folderName}
                              onChange={(event) =>
                                setFolderName(event.target.value)
                              }
                              placeholder="Enter folder name"
                              className="w-full border rounded-xl px-4 py-3 outline-none"
                            />
                          </label>
                          <button
                            type="submit"
                            disabled={actionLoading || !folderName.trim()}
                            className="w-full rounded-xl bg-[#78834a] px-5 py-3 text-sm font-bold text-white hover:bg-[#68743e] disabled:opacity-50"
                          >
                            + Create Organization Folder
                          </button>
                        </form>

                        <div className="mt-6 border-t border-slate-100 pt-4">
                          <div className="flex items-center justify-between mb-3">
                            <h4 className="text-sm font-bold text-slate-800">
                              Organization Folders
                            </h4>
                            <span className="text-xs text-slate-500">
                              {folders.length} folders
                            </span>
                          </div>

                          {folders.length === 0 ? (
                            <p className="text-sm text-slate-400">
                              No folders created yet.
                            </p>
                          ) : (
                            <div className="space-y-2">
                              {folders.map((folder) => (
                                <div
                                  key={folder.id}
                                  className="flex items-center justify-between gap-3 rounded-xl bg-[#f4faf7] border border-[#e4eee8] px-3 py-3"
                                >
                                  <button
                                    onClick={() =>
                                      setActiveFolder(
                                        activeFolder === folder.id
                                          ? null
                                          : folder.id
                                      )
                                    }
                                    className="min-w-0 flex-1 flex items-center gap-3 text-left"
                                  >
                                    <span className="text-xl">📁</span>
                                    <span className="truncate text-sm font-semibold text-slate-700">
                                      {folder.name}
                                    </span>
                                  </button>
                                  {isAdmin && (
                                    <button
                                      onClick={() => deleteFolder(folder)}
                                      disabled={actionLoading}
                                      className="shrink-0 text-xs font-bold text-red-600 hover:text-red-800 disabled:opacity-50"
                                    >
                                      Delete
                                    </button>
                                  )}
                                </div>
                              ))}
                            </div>
                          )}
                        </div>
                      </div>
                    </div>

                    {/* FILE LIST */}
                    <div className="bg-white border border-[#dcebe3] rounded-2xl shadow-sm overflow-hidden">
                      <div className="p-5 md:p-6 border-b border-[#e8eee9] flex flex-col lg:flex-row lg:items-center justify-between gap-4">
                        <div>
                          <h3 className="text-lg font-bold text-slate-900">
                            Organization Documents
                          </h3>
                          <p className="text-sm text-slate-500 mt-1">
                            Files belonging to this organization.
                          </p>
                        </div>

                        <div className="flex flex-col sm:flex-row gap-3">
                          <select
                            value={
                              activeFolder === null ? "" : String(activeFolder)
                            }
                            onChange={(event) =>
                              setActiveFolder(
                                event.target.value
                                  ? Number(event.target.value)
                                  : null
                              )
                            }
                            className="border rounded-xl px-3 py-2.5 text-sm outline-none"
                          >
                            <option value="">All folders</option>
                            {folders.map((folder) => (
                              <option key={folder.id} value={folder.id}>
                                {folder.name}
                              </option>
                            ))}
                          </select>

                          <input
                            type="search"
                            value={fileSearch}
                            onChange={(event) =>
                              setFileSearch(event.target.value)
                            }
                            placeholder="Search files..."
                            className="w-full sm:w-56 border rounded-xl px-4 py-2.5 text-sm outline-none"
                          />
                        </div>
                      </div>

                      {filesLoading ? (
                        <div className="p-12 text-center text-slate-500">
                          Loading organization files...
                        </div>
                      ) : filteredFiles.length === 0 ? (
                        <div className="p-12 text-center">
                          <div className="text-4xl mb-3">📂</div>
                          <h4 className="font-bold text-slate-800">
                            No files found
                          </h4>
                          <p className="text-sm text-slate-500 mt-2">
                            Upload a document or change your folder/search
                            filter.
                          </p>
                        </div>
                      ) : (
                        <div className="overflow-x-auto">
                          <table className="w-full text-left min-w-[900px]">
                            <thead className="text-xs uppercase tracking-wider text-slate-500">
                              <tr>
                                <th className="px-5 py-4 font-bold">File</th>
                                <th className="px-5 py-4 font-bold">Folder</th>
                                <th className="px-5 py-4 font-bold">Size</th>
                                <th className="px-5 py-4 font-bold">Uploaded</th>
                                <th className="px-5 py-4 font-bold">Security</th>
                                <th className="px-5 py-4 font-bold">Actions</th>
                              </tr>
                            </thead>
                            <tbody className="divide-y divide-slate-100">
                              {filteredFiles.map((file) => (
                                <tr
                                  key={file.id}
                                  className="hover:bg-[#fafaff]"
                                >
                                  <td className="px-5 py-4">
                                    <div className="flex items-center gap-3">
                                      <div className="h-10 w-10 rounded-xl bg-[#eeeefe] text-[#5145cd] flex items-center justify-center text-lg">
                                        📄
                                      </div>
                                      <div className="min-w-0">
                                        <p className="text-sm font-bold text-slate-800 break-all">
                                          {file.filename}
                                        </p>
                                        <p className="text-xs text-slate-400 mt-1">
                                          ID: {file.id}
                                        </p>
                                      </div>
                                    </div>
                                  </td>
                                  <td className="px-5 py-4 text-sm text-slate-600">
                                    {folderNameFor(file.folder_id)}
                                  </td>
                                  <td className="px-5 py-4 text-sm text-slate-600">
                                    {formatSize(file.file_size)}
                                  </td>
                                  <td className="px-5 py-4 text-sm text-slate-500">
                                    {formatDate(file.created_at)}
                                  </td>
                                  <td className="px-5 py-4">
                                    <span className="inline-flex items-center gap-1.5 rounded-full bg-[#edf5e7] px-3 py-1.5 text-xs font-bold text-[#68743e]">
                                      ✓ Encrypted
                                    </span>
                                  </td>
                                  <td className="px-5 py-4">
                                    <div className="flex flex-wrap gap-2">
                                      <button
                                        onClick={() => downloadFile(file)}
                                        disabled={actionLoading}
                                        className="rounded-lg bg-[#eeeefe] px-3 py-2 text-xs font-bold text-[#5145cd] hover:bg-[#e3e2fc] disabled:opacity-50"
                                      >
                                        ↓ Download
                                      </button>
                                      <button
                                        onClick={() => renameFile(file)}
                                        disabled={actionLoading}
                                        className="rounded-lg bg-[#edf7f2] px-3 py-2 text-xs font-bold text-[#526f5d] hover:bg-[#e2f0e8] disabled:opacity-50"
                                      >
                                        Rename
                                      </button>
                                      <button
                                        onClick={() => moveFile(file)}
                                        disabled={actionLoading}
                                        className="rounded-lg bg-[#edf5e7] px-3 py-2 text-xs font-bold text-[#68743e] hover:bg-[#e4edda] disabled:opacity-50"
                                      >
                                        Move
                                      </button>
                                      <button
                                        onClick={() => openShareDialog(file)}
                                        disabled={actionLoading}
                                        className="rounded-lg bg-[#f3f2ff] px-3 py-2 text-xs font-bold text-[#5145cd] hover:bg-[#e7e5ff] disabled:opacity-50"
                                      >
                                        🔗 Share
                                      </button>
                                      <button
                                        onClick={() => deleteFile(file)}
                                        disabled={actionLoading}
                                        className="rounded-lg bg-red-50 px-3 py-2 text-xs font-bold text-red-600 hover:bg-red-100 disabled:opacity-50"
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

                      <div className="px-5 py-4 border-t border-slate-100 flex flex-wrap justify-between gap-2 text-xs text-slate-500">
                        <span>
                          Showing {filteredFiles.length} of {files.length} files
                        </span>
                        <span>{folders.length} organization folders</span>
                      </div>
                    </div>

                    <div className="rounded-xl border border-[#dcebe3] bg-[#edf7f2] px-5 py-4">
                      <p className="text-sm font-bold text-[#526f5d]">
                        🔒 Organization file security
                      </p>
                      <p className="text-xs text-slate-600 mt-1 leading-5">
                        Files are encrypted by the backend before cloud storage.
                        Downloads are decrypted by the backend after access
                        authorization. Organization membership and file
                        permissions are checked by the API.
                      </p>
                    </div>
                  </div>
                )}

                {/* MEMBERS */}
                {currentSection === "members" && (
                  <div className="space-y-6">
                    {isAdmin && (
                      <div className="bg-white border border-[#dcebe3] rounded-2xl p-6 shadow-sm">
                        <div className="mb-5">
                          <h3 className="text-lg font-bold text-slate-900">
                            Add Organization Member
                          </h3>
                          <p className="text-sm text-slate-500 mt-1">
                            Add an existing TrustShare user using their
                            registered email address.
                          </p>
                        </div>

                        <form
                          onSubmit={addMember}
                          className="flex flex-col sm:flex-row gap-3"
                        >
                          <input
                            type="email"
                            required
                            value={email}
                            onChange={(event) => setEmail(event.target.value)}
                            placeholder="Enter registered email address"
                            className="flex-1 min-w-0 border rounded-xl px-4 py-3 outline-none"
                          />
                          <button
                            type="submit"
                            disabled={actionLoading}
                            className="px-6 py-3 rounded-xl bg-[#5145cd] text-white font-bold hover:bg-[#4035b5] disabled:opacity-50"
                          >
                            {actionLoading ? "Please wait..." : "+ Add Member"}
                          </button>
                        </form>
                      </div>
                    )}

                    <div className="bg-white border border-[#dcebe3] rounded-2xl shadow-sm overflow-hidden">
                      <div className="p-6 border-b border-slate-200 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
                        <div>
                          <h3 className="text-lg font-bold text-slate-900">
                            Organization Members
                          </h3>
                          <p className="text-sm text-slate-500 mt-1">
                            Manage and review your organization&apos;s members.
                          </p>
                        </div>
                        <input
                          type="search"
                          value={memberSearch}
                          onChange={(event) =>
                            setMemberSearch(event.target.value)
                          }
                          placeholder="Search members..."
                          className="w-full sm:w-64 border rounded-xl px-4 py-2.5 text-sm outline-none"
                        />
                      </div>

                      {membersLoading ? (
                        <div className="p-10 text-center text-slate-500">
                          Loading members...
                        </div>
                      ) : filteredMembers.length === 0 ? (
                        <div className="p-10 text-center">
                          <p className="font-semibold text-slate-700">
                            No members found
                          </p>
                          <p className="text-sm text-slate-500 mt-2">
                            Try another search or add a member to this
                            organization.
                          </p>
                        </div>
                      ) : (
                        <div className="overflow-x-auto">
                          <table className="w-full text-left min-w-[720px]">
                            <thead className="text-xs uppercase tracking-wider text-slate-500">
                              <tr>
                                <th className="px-6 py-4 font-bold">Member</th>
                                <th className="px-6 py-4 font-bold">Role</th>
                                <th className="px-6 py-4 font-bold">Joined</th>
                                <th className="px-6 py-4 font-bold">Status</th>
                                {isAdmin && (
                                  <th className="px-6 py-4 font-bold">
                                    Actions
                                  </th>
                                )}
                              </tr>
                            </thead>
                            <tbody className="divide-y divide-slate-100">
                              {filteredMembers.map((member) => (
                                <tr
                                  key={member.user_id}
                                  className="hover:bg-[#fafaff]"
                                >
                                  <td className="px-6 py-4">
                                    <div className="flex items-center gap-3">
                                      <div className="h-10 w-10 rounded-full bg-[#eeeefe] text-[#5145cd] flex items-center justify-center font-bold">
                                        {member.name?.charAt(0)?.toUpperCase() ||
                                          "U"}
                                      </div>
                                      <div>
                                        <p className="font-semibold text-sm text-slate-900">
                                          {member.name}
                                        </p>
                                        <p className="text-xs text-slate-500 mt-1">
                                          {member.email}
                                        </p>
                                      </div>
                                    </div>
                                  </td>
                                  <td className="px-6 py-4">
                                    {isAdmin ? (
                                      <select
                                        value={member.role}
                                        disabled={actionLoading}
                                        onChange={(event) =>
                                          updateMemberRole(
                                            member.user_id,
                                            event.target.value
                                          )
                                        }
                                        className="border bg-white rounded-lg px-3 py-2 text-xs font-semibold outline-none disabled:opacity-50"
                                      >
                                        <option value="Organization Admin">
                                          Organization Admin
                                        </option>
                                        <option value="Organization Member">
                                          Organization Member
                                        </option>
                                      </select>
                                    ) : (
                                      <span className="text-sm text-slate-700">
                                        {member.role}
                                      </span>
                                    )}
                                  </td>
                                  <td className="px-6 py-4 text-sm text-slate-500">
                                    {formatDate(member.joined_at)}
                                  </td>
                                  <td className="px-6 py-4">
                                    <span
                                      className={`px-3 py-1 rounded-full text-xs font-bold ${
                                        member.is_active
                                          ? "bg-[#edf5e7] text-[#68743e]"
                                          : "bg-slate-100 text-slate-500"
                                      }`}
                                    >
                                      {member.is_active ? "Active" : "Inactive"}
                                    </span>
                                  </td>
                                  {isAdmin && (
                                    <td className="px-6 py-4">
                                      <button
                                        onClick={() => removeMember(member)}
                                        disabled={actionLoading}
                                        className="text-sm font-bold text-red-600 hover:text-red-800 disabled:opacity-50"
                                      >
                                        Remove
                                      </button>
                                    </td>
                                  )}
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      )}

                      <div className="px-6 py-4 border-t border-slate-100 text-xs text-slate-500">
                        Showing {filteredMembers.length} of {members.length}{" "}
                        members
                      </div>
                    </div>
                  </div>
                )}

                {/* GROUPS */}
                {currentSection === "groups" && (
                  <div className="space-y-6">
                    <div className="rounded-2xl bg-gradient-to-r from-[#5145cd] to-[#78834a] p-6 text-white shadow-lg">
                      <p className="text-xs font-bold tracking-widest text-white/75">
                        ORGANIZE YOUR PEOPLE
                      </p>
                      <h2 className="mt-2 text-2xl font-bold">
                        Organization Team Groups
                      </h2>
                      <p className="mt-2 max-w-2xl text-sm leading-6 text-white/85">
                        Create teams such as Development, HR or Finance, assign
                        organization members and share files with entire groups.
                      </p>
                    </div>

                    {canManageGroups && (
                      <div className="rounded-2xl border border-[#dcebe3] bg-white p-6 shadow-sm">
                        <h3 className="text-lg font-bold text-slate-900">
                          Create a New Group
                        </h3>
                        <p className="mt-1 mb-5 text-sm text-slate-500">
                          Give your team a clear name to make file sharing
                          easier.
                        </p>
                        <form
                          onSubmit={createGroup}
                          className="flex flex-col sm:flex-row gap-3"
                        >
                          <input
                            value={groupName}
                            onChange={(event) =>
                              setGroupName(event.target.value)
                            }
                            placeholder="Example: Development Team"
                            maxLength={100}
                            required
                            className="min-w-0 flex-1 rounded-xl border px-4 py-3 outline-none"
                          />
                          <button
                            type="submit"
                            disabled={actionLoading || !groupName.trim()}
                            className="rounded-xl bg-[#5145cd] px-6 py-3 text-sm font-bold text-white hover:bg-[#4035b5] disabled:opacity-50"
                          >
                            + Create Group
                          </button>
                        </form>
                      </div>
                    )}

                    {collaborationLoading ? (
                      <div className="rounded-2xl bg-white p-12 text-center text-slate-500">
                        Loading organization groups...
                      </div>
                    ) : groups.length === 0 ? (
                      <div className="rounded-2xl border border-[#dcebe3] bg-white p-12 text-center">
                        <div className="text-4xl mb-3">👥</div>
                        <h3 className="font-bold text-slate-900">
                          No groups created yet
                        </h3>
                        <p className="mt-2 text-sm text-slate-500">
                          {canManageGroups
                            ? "Create your first team group above."
                            : "Your organization administrator has not created any groups yet."}
                        </p>
                      </div>
                    ) : (
                      <div className="grid grid-cols-1 xl:grid-cols-2 gap-5">
                        {groups.map((group) => {
                          const selectedIds =
                            groupMemberSelections[group.id] ||
                            group.members.map((member) => member.user_id);

                          return (
                            <div
                              key={group.id}
                              className="overflow-hidden rounded-2xl border border-[#dcebe3] bg-white shadow-sm"
                            >
                              <div className="bg-gradient-to-r from-[#f2f0ff] to-[#eff8f3] p-5">
                                <div className="flex items-start justify-between gap-3">
                                  <div className="flex min-w-0 items-center gap-3">
                                    <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-xl bg-white text-2xl shadow-sm">
                                      👥
                                    </div>
                                    <div className="min-w-0">
                                      <h3 className="break-words text-lg font-bold text-slate-900">
                                        {group.name}
                                      </h3>
                                      <p className="mt-1 text-xs text-slate-500">
                                        {group.member_count} member
                                        {group.member_count === 1 ? "" : "s"}
                                      </p>
                                    </div>
                                  </div>
                                  {canManageGroups && (
                                    <div className="flex shrink-0 gap-2">
                                      <button
                                        type="button"
                                        onClick={() => renameGroup(group)}
                                        disabled={actionLoading}
                                        className="rounded-lg bg-white px-3 py-2 text-xs font-bold text-[#5145cd] hover:bg-[#eeeefe] disabled:opacity-50"
                                      >
                                        Rename
                                      </button>
                                      <button
                                        type="button"
                                        onClick={() => deleteGroup(group)}
                                        disabled={actionLoading}
                                        className="rounded-lg bg-white px-3 py-2 text-xs font-bold text-red-600 hover:bg-red-50 disabled:opacity-50"
                                      >
                                        Delete
                                      </button>
                                    </div>
                                  )}
                                </div>
                              </div>

                              <div className="p-5">
                                <div className="mb-3 flex items-center justify-between gap-2">
                                  <h4 className="text-sm font-bold text-slate-800">
                                    Group Members
                                  </h4>
                                  {canManageGroups && (
                                    <button
                                      type="button"
                                      onClick={() =>
                                        setExpandedGroupId(
                                          expandedGroupId === group.id
                                            ? null
                                            : group.id
                                        )
                                      }
                                      className="text-xs font-bold text-[#5145cd] hover:underline"
                                    >
                                      {expandedGroupId === group.id
                                        ? "Close editor"
                                        : "Manage members"}
                                    </button>
                                  )}
                                </div>

                                {group.members.length === 0 ? (
                                  <p className="rounded-xl bg-[#f7faf8] px-4 py-4 text-sm text-slate-500">
                                    No members in this group yet.
                                  </p>
                                ) : (
                                  <div className="space-y-2">
                                    {group.members.map((member) => (
                                      <div
                                        key={member.user_id}
                                        className="flex items-center gap-3 rounded-xl bg-[#f7faf8] px-3 py-2.5"
                                      >
                                        <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-[#eeeefe] text-sm font-bold text-[#5145cd]">
                                          {member.name?.charAt(0)?.toUpperCase() ||
                                            "U"}
                                        </div>
                                        <div className="min-w-0">
                                          <p className="truncate text-sm font-semibold text-slate-800">
                                            {member.name}
                                          </p>
                                          <p className="truncate text-xs text-slate-500">
                                            {member.email}
                                          </p>
                                        </div>
                                      </div>
                                    ))}
                                  </div>
                                )}

                                {canManageGroups &&
                                  expandedGroupId === group.id && (
                                    <div className="mt-5 border-t border-slate-100 pt-4">
                                      <p className="mb-3 text-sm font-bold text-slate-800">
                                        Select members for this group
                                      </p>

                                      {activeMembers.length === 0 ? (
                                        <p className="text-sm text-slate-500">
                                          Add active organization members first.
                                        </p>
                                      ) : (
                                        <div className="max-h-64 space-y-2 overflow-y-auto rounded-xl border border-slate-100 p-3">
                                          {activeMembers.map((member) => (
                                            <label
                                              key={member.user_id}
                                              className="flex cursor-pointer items-center gap-3 rounded-lg px-2 py-2 hover:bg-[#f4faf7]"
                                            >
                                              <input
                                                type="checkbox"
                                                checked={selectedIds.includes(
                                                  member.user_id
                                                )}
                                                onChange={() =>
                                                  setGroupMemberSelections(
                                                    (previous) => ({
                                                      ...previous,
                                                      [group.id]: selectedIds.includes(
                                                        member.user_id
                                                      )
                                                        ? selectedIds.filter(
                                                            (id) =>
                                                              id !==
                                                              member.user_id
                                                          )
                                                        : [
                                                            ...selectedIds,
                                                            member.user_id,
                                                          ],
                                                    })
                                                  )
                                                }
                                                className="h-4 w-4 accent-[#5145cd]"
                                              />
                                              <span className="min-w-0">
                                                <span className="block text-sm font-semibold text-slate-800">
                                                  {member.name}
                                                </span>
                                                <span className="block truncate text-xs text-slate-500">
                                                  {member.email}
                                                </span>
                                              </span>
                                            </label>
                                          ))}
                                        </div>
                                      )}

                                      <button
                                        type="button"
                                        onClick={() => saveGroupMembers(group)}
                                        disabled={actionLoading}
                                        className="mt-4 w-full rounded-xl bg-[#5145cd] px-4 py-3 text-sm font-bold text-white hover:bg-[#4035b5] disabled:opacity-50"
                                      >
                                        Save Group Members
                                      </button>
                                    </div>
                                  )}
                              </div>
                            </div>
                          );
                        })}
                      </div>
                    )}
                  </div>
                )}

                {/* SHARES CREATED BY ORGANIZATION */}
                {currentSection === "shares" && (
                  <div className="space-y-6">
                    <div className="rounded-2xl bg-gradient-to-r from-[#5145cd] to-[#78834a] p-6 text-white shadow-lg">
                      <p className="text-xs font-bold tracking-widest text-white/75">
                        ACCESS CONTROL CENTRE
                      </p>
                      <h2 className="mt-2 text-2xl font-bold">
                        Shared by Organization
                      </h2>
                      <p className="mt-2 max-w-2xl text-sm leading-6 text-white/85">
                        Review organization file shares, manage permissions,
                        update expiry and revoke access when necessary.
                      </p>
                    </div>

                    {collaborationLoading ? (
                      <div className="rounded-2xl bg-white p-12 text-center text-slate-500">
                        Loading organization shares...
                      </div>
                    ) : organizationShares.length === 0 ? (
                      <div className="rounded-2xl border border-[#dcebe3] bg-white p-12 text-center">
                        <div className="text-4xl mb-3">🔗</div>
                        <h3 className="font-bold text-slate-900">
                          No organization shares yet
                        </h3>
                        <p className="mt-2 text-sm text-slate-500">
                          Open Organization Files and use the Share action on a
                          document to share it with a group or member.
                        </p>
                        <button
                          type="button"
                          onClick={() => setCurrentSection("files")}
                          className="mt-5 rounded-xl bg-[#5145cd] px-5 py-3 text-sm font-bold text-white hover:bg-[#4035b5]"
                        >
                          Go to Organization Files
                        </button>
                      </div>
                    ) : (
                      <div className="overflow-hidden rounded-2xl border border-[#dcebe3] bg-white shadow-sm">
                        <div className="flex flex-col gap-2 border-b border-slate-100 p-5 sm:flex-row sm:items-center sm:justify-between">
                          <div>
                            <h3 className="font-bold text-slate-900">
                              Organization Share Records
                            </h3>
                            <p className="mt-1 text-xs text-slate-500">
                              {organizationShares.length} share record
                              {organizationShares.length === 1 ? "" : "s"}
                            </p>
                          </div>
                          <button
                            type="button"
                            onClick={() =>
                              loadCollaborationData(
                                selectedOrganization.organization_id
                              )
                            }
                            disabled={collaborationLoading}
                            className="rounded-xl border border-[#dedcf7] px-4 py-2 text-sm font-bold text-[#5145cd] hover:bg-[#f5f4ff]"
                          >
                            ↻ Refresh shares
                          </button>
                        </div>

                        <div className="overflow-x-auto">
                          <table className="w-full min-w-[850px] text-left">
                            <thead className="text-xs uppercase tracking-wider text-slate-500">
                              <tr>
                                <th className="px-5 py-4">File</th>
                                <th className="px-5 py-4">Shared by</th>
                                <th className="px-5 py-4">Permission</th>
                                <th className="px-5 py-4">Expiry</th>
                                <th className="px-5 py-4">Status</th>
                                <th className="px-5 py-4">Actions</th>
                              </tr>
                            </thead>
                            <tbody className="divide-y divide-slate-100">
                              {organizationShares.map((share) => (
                                <tr
                                  key={share.share_id}
                                  className="hover:bg-[#fafaff]"
                                >
                                  <td className="px-5 py-4">
                                    <p className="break-all text-sm font-bold text-slate-800">
                                      {share.file_name}
                                    </p>
                                    <p className="mt-1 text-xs text-slate-400">
                                      File ID: {share.file_id} · Share ID:{" "}
                                      {share.share_id}
                                    </p>
                                  </td>
                                  <td className="px-5 py-4 text-sm text-slate-600">
                                    {share.owner_name || "Organization member"}
                                  </td>
                                  <td className="px-5 py-4">
                                    <span className="rounded-full bg-[#eeeefe] px-3 py-1.5 text-xs font-bold text-[#5145cd]">
                                      {share.permission === "download"
                                        ? "View + Download"
                                        : "View only"}
                                    </span>
                                  </td>
                                  <td className="px-5 py-4 text-xs text-slate-500">
                                    {formatDateTime(share.expires_at)}
                                  </td>
                                  <td className="px-5 py-4">
                                    <span
                                      className={`rounded-full px-3 py-1.5 text-xs font-bold ${
                                        share.is_revoked
                                          ? "bg-red-50 text-red-600"
                                          : "bg-[#edf5e7] text-[#68743e]"
                                      }`}
                                    >
                                      {share.is_revoked ? "Revoked" : "Active"}
                                    </span>
                                  </td>
                                  <td className="px-5 py-4">
                                    {!share.is_revoked && (
                                      <div className="flex flex-wrap gap-2">
                                        <button
                                          type="button"
                                          onClick={() =>
                                            updateOrganizationShare(share)
                                          }
                                          disabled={actionLoading}
                                          className="rounded-lg bg-[#eeeefe] px-3 py-2 text-xs font-bold text-[#5145cd] hover:bg-[#e3e2fc] disabled:opacity-50"
                                        >
                                          Edit
                                        </button>
                                        <button
                                          type="button"
                                          onClick={() =>
                                            revokeOrganizationShare(share)
                                          }
                                          disabled={actionLoading}
                                          className="rounded-lg bg-red-50 px-3 py-2 text-xs font-bold text-red-600 hover:bg-red-100 disabled:opacity-50"
                                        >
                                          Revoke
                                        </button>
                                      </div>
                                    )}
                                  </td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                        {!canManageAllShares && (
                          <p className="border-t border-slate-100 px-5 py-3 text-xs text-slate-500">
                            You can manage shares permitted by your organization
                            role. The server enforces ownership and access rules.
                          </p>
                        )}
                      </div>
                    )}
                  </div>
                )}

                {/* SHARED WITH ME */}
                {currentSection === "received" && (
                  <div className="space-y-6">
                    <div className="rounded-2xl bg-gradient-to-r from-[#78834a] to-[#5145cd] p-6 text-white shadow-lg">
                      <p className="text-xs font-bold tracking-widest text-white/75">
                        YOUR SHARED DOCUMENTS
                      </p>
                      <h2 className="mt-2 text-2xl font-bold">
                        Shared With Me
                      </h2>
                      <p className="mt-2 max-w-2xl text-sm leading-6 text-white/85">
                        Files shared with you by organization colleagues and
                        teams. Your available actions depend on the permission
                        granted by the sender.
                      </p>
                    </div>

                    {collaborationLoading ? (
                      <div className="rounded-2xl bg-white p-12 text-center text-slate-500">
                        Loading received files...
                      </div>
                    ) : receivedShares.length === 0 ? (
                      <div className="rounded-2xl border border-[#dcebe3] bg-white p-12 text-center">
                        <div className="text-4xl mb-3">📥</div>
                        <h3 className="font-bold text-slate-900">
                          No files shared with you yet
                        </h3>
                        <p className="mt-2 text-sm text-slate-500">
                          When an organization member shares a document with
                          you or one of your groups, it will appear here.
                        </p>
                      </div>
                    ) : (
                      <div className="grid grid-cols-1 xl:grid-cols-2 gap-5">
                        {receivedShares.map((share) => (
                          <div
                            key={share.share_id}
                            className="rounded-2xl border border-[#dcebe3] bg-white p-5 shadow-sm"
                          >
                            <div className="flex items-start gap-4">
                              <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-xl bg-[#eeeefe] text-2xl">
                                📄
                              </div>
                              <div className="min-w-0 flex-1">
                                <h3 className="break-all font-bold text-slate-900">
                                  {share.file_name}
                                </h3>
                                <p className="mt-1 text-xs text-slate-500">
                                  Shared by {share.shared_by || "Organization member"}
                                </p>
                                <p className="mt-1 text-xs text-slate-400">
                                  Received {formatDate(share.created_at)}
                                </p>
                              </div>
                            </div>

                            <div className="mt-5 flex flex-wrap gap-2">
                              <span className="rounded-full bg-[#eeeefe] px-3 py-1.5 text-xs font-bold text-[#5145cd]">
                                {share.permission === "download"
                                  ? "View + Download"
                                  : "View only"}
                              </span>
                              <span className="rounded-full bg-[#edf5e7] px-3 py-1.5 text-xs font-bold text-[#68743e]">
                                Expires: {formatDateTime(share.expires_at)}
                              </span>
                            </div>

                            <div className="mt-5 flex flex-wrap gap-2">
                              <button
                                type="button"
                                onClick={() => openReceivedFile(share, "preview")}
                                disabled={actionLoading || share.is_revoked}
                                className="flex-1 rounded-xl bg-[#eeeefe] px-4 py-3 text-sm font-bold text-[#5145cd] hover:bg-[#e3e2fc] disabled:opacity-50"
                              >
                                👁 Preview
                              </button>

                              {share.permission === "download" && (
                                <button
                                  type="button"
                                  onClick={() =>
                                    openReceivedFile(share, "download")
                                  }
                                  disabled={actionLoading || share.is_revoked}
                                  className="flex-1 rounded-xl bg-[#5145cd] px-4 py-3 text-sm font-bold text-white hover:bg-[#4035b5] disabled:opacity-50"
                                >
                                  ↓ Download
                                </button>
                              )}
                            </div>

                            {share.is_revoked && (
                              <p className="mt-3 text-xs font-semibold text-red-600">
                                This share has been revoked.
                              </p>
                            )}
                          </div>
                        ))}
                      </div>
                    )}

                    <div className="rounded-xl border border-[#dcebe3] bg-[#edf7f2] px-5 py-4">
                      <p className="text-sm font-bold text-[#526f5d]">
                        🔐 Permission-based access
                      </p>
                      <p className="mt-1 text-xs leading-5 text-slate-600">
                        View-only shares do not provide a download action.
                        Download permissions allow both preview and download.
                        Revoked or expired shares are rejected by the backend.
                      </p>
                    </div>
                  </div>
                )}
              </>
            )}
          </div>
        </section>
      </div>

      {/* ORGANIZATION SHARE DIALOG */}
      {shareFile && (
        <div
          className="fixed inset-0 z-[100] flex items-center justify-center bg-slate-900/55 backdrop-blur-sm p-4"
          onClick={closeShareDialog}
        >
          <div
            role="dialog"
            aria-modal="true"
            aria-labelledby="organization-share-title"
            onClick={(event) => event.stopPropagation()}
            className="max-h-[92vh] w-full max-w-2xl overflow-y-auto rounded-2xl bg-white p-6 shadow-2xl"
          >
            <div className="mb-5 flex items-start justify-between gap-4">
              <div>
                <p className="text-xs font-bold uppercase tracking-widest text-[#78834a]">
                  Secure organization sharing
                </p>
                <h2
                  id="organization-share-title"
                  className="mt-1 text-xl font-bold text-slate-900"
                >
                  Share Organization File
                </h2>
                <p className="mt-1 break-all text-sm text-slate-500">
                  {shareFile.filename}
                </p>
              </div>
              <button
                type="button"
                onClick={closeShareDialog}
                className="h-9 w-9 shrink-0 rounded-lg bg-slate-100 text-xl text-slate-600 hover:bg-slate-200"
                aria-label="Close"
              >
                ×
              </button>
            </div>

            <form onSubmit={createOrganizationShare} className="space-y-5">
              <div>
                <p className="mb-3 text-sm font-semibold text-slate-700">
                  Who should receive access?
                </p>

                <div className={`grid gap-3 ${isAdmin ? "grid-cols-1 sm:grid-cols-3" : "grid-cols-1 sm:grid-cols-2"}`}>
                  {isAdmin && (
                    <button
                      type="button"
                      onClick={() => setShareScope("all")}
                      className={`rounded-xl border p-4 text-left ${
                        shareScope === "all"
                          ? "border-[#5145cd] bg-[#f3f2ff] ring-2 ring-[#5145cd]/10"
                          : "border-slate-200 hover:bg-slate-50"
                      }`}
                    >
                      <span className="text-2xl">🌐</span>
                      <span className="mt-2 block text-sm font-bold text-slate-800">
                        Everyone
                      </span>
                      <span className="mt-1 block text-xs text-slate-500">
                        All organization members
                      </span>
                    </button>
                  )}

                  <button
                    type="button"
                    onClick={() => setShareScope("groups")}
                    className={`rounded-xl border p-4 text-left ${
                      shareScope === "groups"
                        ? "border-[#5145cd] bg-[#f3f2ff] ring-2 ring-[#5145cd]/10"
                        : "border-slate-200 hover:bg-slate-50"
                    }`}
                  >
                    <span className="text-2xl">👥</span>
                    <span className="mt-2 block text-sm font-bold text-slate-800">
                      Team Groups
                    </span>
                    <span className="mt-1 block text-xs text-slate-500">
                      Choose one or more groups
                    </span>
                  </button>

                  <button
                    type="button"
                    onClick={() => setShareScope("users")}
                    className={`rounded-xl border p-4 text-left ${
                      shareScope === "users"
                        ? "border-[#5145cd] bg-[#f3f2ff] ring-2 ring-[#5145cd]/10"
                        : "border-slate-200 hover:bg-slate-50"
                    }`}
                  >
                    <span className="text-2xl">👤</span>
                    <span className="mt-2 block text-sm font-bold text-slate-800">
                      Individual Members
                    </span>
                    <span className="mt-1 block text-xs text-slate-500">
                      Select specific people
                    </span>
                  </button>
                </div>
              </div>

              {shareScope === "groups" && (
                <div className="rounded-xl border border-[#dcebe3] bg-[#f7faf8] p-4">
                  <div className="mb-3 flex items-center justify-between">
                    <h3 className="text-sm font-bold text-slate-800">
                      Select Groups
                    </h3>
                    <span className="text-xs text-slate-500">
                      {shareGroupIds.length} selected
                    </span>
                  </div>

                  {groups.length === 0 ? (
                    <div className="rounded-lg bg-white p-4 text-sm text-slate-500">
                      No groups are available. Create a group first in Team
                      Groups.
                      <button
                        type="button"
                        onClick={() => {
                          closeShareDialog();
                          setCurrentSection("groups");
                        }}
                        className="ml-1 font-bold text-[#5145cd] hover:underline"
                      >
                        Go to Groups
                      </button>
                    </div>
                  ) : (
                    <div className="space-y-2">
                      {groups.map((group) => (
                        <label
                          key={group.id}
                          className="flex cursor-pointer items-center justify-between gap-3 rounded-lg bg-white px-3 py-3 hover:bg-[#eeeefe]"
                        >
                          <span className="flex min-w-0 items-center gap-3">
                            <input
                              type="checkbox"
                              checked={shareGroupIds.includes(group.id)}
                              onChange={() =>
                                toggleNumberInList(
                                  shareGroupIds,
                                  group.id,
                                  setShareGroupIds
                                )
                              }
                              className="h-4 w-4 accent-[#5145cd]"
                            />
                            <span className="min-w-0">
                              <span className="block text-sm font-semibold text-slate-800">
                                {group.name}
                              </span>
                              <span className="block text-xs text-slate-500">
                                {group.member_count} members
                              </span>
                            </span>
                          </span>
                          <span className="text-lg">👥</span>
                        </label>
                      ))}
                    </div>
                  )}
                </div>
              )}

              {shareScope === "users" && (
                <div className="rounded-xl border border-[#dcebe3] bg-[#f7faf8] p-4">
                  <div className="mb-3 flex items-center justify-between">
                    <h3 className="text-sm font-bold text-slate-800">
                      Select Organization Members
                    </h3>
                    <span className="text-xs text-slate-500">
                      {shareUserIds.length} selected
                    </span>
                  </div>

                  {activeMembers.length === 0 ? (
                    <p className="rounded-lg bg-white p-4 text-sm text-slate-500">
                      No active organization members are available.
                    </p>
                  ) : (
                    <div className="max-h-56 space-y-2 overflow-y-auto">
                      {activeMembers.map((member) => (
                        <label
                          key={member.user_id}
                          className="flex cursor-pointer items-center gap-3 rounded-lg bg-white px-3 py-3 hover:bg-[#eeeefe]"
                        >
                          <input
                            type="checkbox"
                            checked={shareUserIds.includes(member.user_id)}
                            onChange={() =>
                              toggleNumberInList(
                                shareUserIds,
                                member.user_id,
                                setShareUserIds
                              )
                            }
                            className="h-4 w-4 accent-[#5145cd]"
                          />
                          <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-[#eeeefe] text-sm font-bold text-[#5145cd]">
                            {member.name?.charAt(0)?.toUpperCase() || "U"}
                          </span>
                          <span className="min-w-0">
                            <span className="block text-sm font-semibold text-slate-800">
                              {member.name}
                            </span>
                            <span className="block truncate text-xs text-slate-500">
                              {member.email}
                            </span>
                          </span>
                        </label>
                      ))}
                    </div>
                  )}
                </div>
              )}

              {shareScope === "all" && isAdmin && (
                <div className="rounded-xl border border-[#dcebe3] bg-[#edf7f2] p-4 text-sm text-slate-600">
                  This file will be shared with all active members of this
                  organization. The backend will enforce organization
                  membership and file permissions.
                </div>
              )}

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <label className="block">
                  <span className="mb-2 block text-sm font-semibold text-slate-700">
                    Permission
                  </span>
                  <select
                    value={sharePermission}
                    onChange={(event) =>
                      setSharePermission(event.target.value)
                    }
                    className="w-full rounded-xl border bg-white px-4 py-3 outline-none"
                  >
                    <option value="download">View and Download</option>
                    <option value="view">View Only</option>
                  </select>
                  <span className="mt-1 block text-xs text-slate-500">
                    View-only recipients cannot download the file.
                  </span>
                </label>

                <label className="block">
                  <span className="mb-2 block text-sm font-semibold text-slate-700">
                    Link Expiry (IST)
                  </span>
                  <input
                    type="datetime-local"
                    value={shareExpiry}
                    min={getISTDateTimeLocal()}
                    onChange={(event) => setShareExpiry(event.target.value)}
                    className="w-full rounded-xl border px-4 py-3 outline-none"
                  />
                  <span className="mt-1 block text-xs text-slate-500">
                    Optional. Leave empty for no expiry.
                  </span>
                </label>
              </div>

              <div className="rounded-xl bg-[#f7faf8] px-4 py-3 text-xs leading-5 text-slate-600">
                🔒 Access is checked by the TrustShare backend. You can later
                change permissions or revoke this share from the Shared by
                Organization section.
              </div>

              <div className="flex flex-col-reverse gap-3 pt-1 sm:flex-row">
                <button
                  type="button"
                  onClick={closeShareDialog}
                  className="flex-1 rounded-xl border border-slate-200 px-4 py-3 text-sm font-semibold text-slate-600 hover:bg-slate-50"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={
                    shareLoading ||
                    (shareScope === "groups" && shareGroupIds.length === 0) ||
                    (shareScope === "users" && shareUserIds.length === 0) ||
                    (shareScope === "groups" && groups.length === 0)
                  }
                  className="flex-1 rounded-xl bg-[#5145cd] px-4 py-3 text-sm font-bold text-white hover:bg-[#4035b5] disabled:opacity-50"
                >
                  {shareLoading ? "Sharing..." : "🔗 Share Securely"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </main>
  );
}