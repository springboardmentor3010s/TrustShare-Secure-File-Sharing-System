"use client";

import { FormEvent, useCallback, useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { QRCodeSVG } from "qrcode.react";
import ShareFileDialog from "./ShareFileDialog";

const API_URL = process.env.NEXT_PUBLIC_API_URL
  ?? (typeof window !== "undefined"
    ? `${window.location.protocol}//${window.location.hostname}:8000`
    : "http://localhost:8000");

type User = {
  id: number;
  email: string;
  role: "admin" | "user" | "organization";
};

type FileItem = {
  file_id: number;
  filename: string;
  category?: string;
  size_bytes?: number | null;
  folder_id: number | null;
  storage_available: boolean;
  owner_id?: number;
  can_download?: boolean;
  can_view?: boolean;
  permission?: string;
  can_reshare?: boolean;
  team_id?: number;
  organization_id?: number;
  organization_folder_id?: number;
  created_at: string;
  current_version?: number;
};

type FileVersionRecord = {
  version_number: number;
  current: boolean;
  size_bytes: number | null;
  created_at: string;
};

type Folder = {
  folder_id: number;
  name: string;
  created_at: string;
};

type Member = {
  id: number;
  email: string;
  role: "admin" | "user" | "organization";
  is_active: boolean;
  created_at: string;
};

type EncryptionKeyStatus = {
  active_key_id: string;
  configured_key_ids: string[];
  file_versions: { encryption_version: string | null; file_count: number }[];
};

type StorageAnalytics = {
  file_count: number;
  storage_bytes: number;
  files_with_unknown_size: number;
  active_users: number;
  active_user_shares: number;
  active_share_links: number;
  activity_last_7_days: number;
  audit_last_7_days: number;
  unread_alerts: number;
  files_by_owner: {
    user_id: number;
    email: string;
    file_count: number;
    storage_bytes: number;
  }[];
};

type AuditEvent = {
  _id: string;
  action: string;
  status?: string;
  user_email?: string;
  timestamp: string;
  request?: { client_ip?: string; method?: string; path?: string };
  details?: {
    filename?: string;
    file_id?: number;
    status_code?: number;
    organization_id?: number;
    team_id?: number;
    member_id?: number;
  };
};

type ActivityEntry = {
  _id: string;
  method: string;
  path: string;
  status_code: number;
  user_email?: string;
  client_ip?: string;
  timestamp: string;
};

type FileWorkspaceSummary = {
  file_count: number;
  storage_bytes: number;
  recent_activity: AuditEvent[];
};

type UserNotification = {
  _id: string;
  category: string;
  title: string;
  message: string;
  timestamp: string;
  read: boolean;
};

type AuthSessionItem = {
  session_id: string;
  client_ip: string | null;
  user_agent: string | null;
  created_at: string;
  expires_at: string;
  current: boolean;
};

type SecurityNotification = {
  _id: string;
  title: string;
  message: string;
  severity: string;
  timestamp: string;
  read: boolean;
};

type FileActivityReport = {
  total: number;
  items: AuditEvent[];
};

type SecurityReport = {
  total_events: number;
  total_alerts: number;
  events_by_action: { action: string; count: number }[];
  events: AuditEvent[];
};

type AuditLog = {
  items: AuditEvent[];
};

type SystemStatus = {
  checked_at: string;
  services: Record<string, "available" | "unavailable">;
};

type PermissionReport = {
  generated_at: string;
  platform_roles: { user_id: number; email: string; role: string; is_active: boolean }[];
  organization_roles: { organization: string; email: string; role: string }[];
  team_roles: { organization: string; team: string; email: string; role: string }[];
  user_shares: {
    grant_id: number;
    file_id: number;
    owner_id: number;
    recipient_email: string;
    permission: string;
    expires_at: string;
  }[];
  team_shares: {
    organization: string;
    team: string;
    file_id: number;
    permission: string;
    expires_at: string;
  }[];
  folder_permissions: {
    organization: string;
    team: string;
    folder_id: number;
    permission: string;
  }[];
  active_share_links: number;
};

type OrganizationProfile = {
  id: number;
  name: string;
  description: string | null;
  contact_email?: string | null;
  contact_phone?: string | null;
  address?: string | null;
  owner_id: number;
  membership_role?: "owner" | "admin" | "member";
};

type OrganizationMember = {
  id: number;
  email: string;
  role: "admin" | "member";
  is_active: boolean;
};

type OrganizationInvitationItem = {
  id: number;
  email: string;
  role: "admin" | "member";
  expires_at: string;
  created_at: string;
};

type OrganizationTeam = {
  id: number;
  name: string;
  description: string | null;
};

type OrganizationTeamMember = {
  id: number;
  email: string;
  role: "lead" | "member";
};

type OrganizationTeamFileShare = {
  file_id: number;
  filename: string;
  owner_id: number;
  permission: "view" | "download";
  expires_at: string;
};

type OrganizationFolderTeamPermission = {
  team_id: number;
  team_name: string;
  permission: "view" | "download" | "upload" | "manage";
};

type OrganizationFolderInfo = {
  id: number;
  name: string;
  created_at: string;
  permission?: string;
  can_view?: boolean;
  can_download?: boolean;
  can_upload?: boolean;
  can_manage?: boolean;
};

type OrganizationFolderFileItem = {
  file_id: number;
  filename: string;
  size_bytes: number | null;
  permission: string;
  can_view: boolean;
  can_download: boolean;
  can_manage: boolean;
};

type OrganizationActivity = {
  total: number;
  items: AuditEvent[];
};

type Screen =
  | "user-login"
  | "user-register"
  | "organization-login"
  | "organization-register"
  | "organization-dashboard"
  | "admin-login"
  | "user-dashboard"
  | "admin-dashboard";

function readableError(cause: unknown, fallback: string) {
  if (cause instanceof Error && cause.name === "TimeoutError") {
    return "The API did not respond in time. Check that the backend is running.";
  }
  if (cause instanceof TypeError) {
    return `Could not connect to the API at ${API_URL}. Check that the backend is running.`;
  }
  return cause instanceof Error ? cause.message : fallback;
}

class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
    readonly code?: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

async function request<T>(
  path: string,
  token: string,
  options: RequestInit = {},
): Promise<T> {
  const response = await fetch(`${API_URL}${path}`, {
    ...options,
    signal: options.signal ?? AbortSignal.timeout(path === "/files/upload" ? 60_000 : 15_000),
    headers: {
      ...(options.body instanceof FormData
        ? {}
        : { "Content-Type": "application/json" }),
      ...options.headers,
      Authorization: `Bearer ${token}`,
    },
  });

  if (!response.ok) {
    const body = await response.json().catch(() => null);
    const detail = body?.detail;
    const message = typeof detail === "string"
      ? detail
      : typeof detail?.message === "string"
        ? detail.message
        : "The request failed.";
    const code = typeof detail?.code === "string" ? detail.code : undefined;
    throw new ApiError(message, response.status, code);
  }

  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

function Icon({
  name,
  size = 20,
}: {
  name: "grid" | "folder" | "upload" | "search" | "plus" | "download" | "logout" | "shield" | "file" | "share" | "trash";
  size?: number;
}) {
  const paths: Record<typeof name, React.ReactNode> = {
    grid: <><rect x="3" y="3" width="7" height="7" rx="1.5" /><rect x="14" y="3" width="7" height="7" rx="1.5" /><rect x="14" y="14" width="7" height="7" rx="1.5" /><rect x="3" y="14" width="7" height="7" rx="1.5" /></>,
    folder: <><path d="M3 7.5A2.5 2.5 0 0 1 5.5 5H10l2 2h6.5A2.5 2.5 0 0 1 21 9.5v8a2.5 2.5 0 0 1-2.5 2.5h-13A2.5 2.5 0 0 1 3 17.5z" /><path d="M3 10h18" /></>,
    upload: <><path d="M12 16V4m0 0L7 9m5-5 5 5" /><path d="M5 14v4a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2v-4" /></>,
    search: <><circle cx="10.8" cy="10.8" r="6.8" /><path d="m16 16 4.5 4.5" /></>,
    plus: <><path d="M12 5v14M5 12h14" /></>,
    download: <><path d="M12 4v11m0 0 4-4m-4 4-4-4" /><path d="M5 16v3a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1v-3" /></>,
    logout: <><path d="M10 17l5-5-5-5m5 5H3" /><path d="M12 3h6a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2h-6" /></>,
    shield: <><path d="M12 22s8-4 8-11V5l-8-3-8 3v6c0 7 8 11 8 11z" /><path d="m9 12 2 2 4-4" /></>,
    file: <><path d="M13 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V10z" /><path d="M13 3v7h7M8 15h8m-8 3h8" /></>,
    share: <><path d="M14 4h6v6" /><path d="m20 4-9 9" /><path d="M18 13v5a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h5" /></>,
    trash: <><path d="M3 6h18M8 6V4h8v2m3 0-1 14H6L5 6" /><path d="M10 11v5m4-5v5" /></>,
  };

  return (
    <svg
      aria-hidden="true"
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      {paths[name]}
    </svg>
  );
}

function formatDate(value: string) {
  return new Intl.DateTimeFormat("en", {
    month: "short",
    day: "numeric",
    year: "numeric",
  }).format(new Date(value));
}

function fileKind(filename: string) {
  const extension = filename.split(".").pop()?.toLowerCase();
  if (["pdf"].includes(extension ?? "")) return "pdf";
  if (["png", "jpg", "jpeg", "gif", "webp"].includes(extension ?? "")) return "image";
  if (["doc", "docx", "txt", "rtf"].includes(extension ?? "")) return "document";
  return "file";
}

function formatBytes(bytes: number) {
  if (bytes < 1024) return `${bytes} B`;
  const units = ["KB", "MB", "GB", "TB"];
  let value = bytes;
  let unitIndex = -1;
  do {
    value /= 1024;
    unitIndex += 1;
  } while (value >= 1024 && unitIndex < units.length - 1);
  return `${value.toFixed(1)} ${units[unitIndex]}`;
}

export default function TrustShareApp({ screen }: { screen: Screen }) {
  const router = useRouter();
  const userRoleRef = useRef<User["role"] | null>(null);
  const isDashboard = screen.endsWith("dashboard");
  const expectedRole = screen === "admin-dashboard"
    ? "admin"
    : screen === "organization-dashboard"
      ? "organization"
      : "user";
  const loginPath = expectedRole === "admin"
    ? "/admin/login"
    : expectedRole === "organization"
      ? "/organization/login"
      : "/user/login";
  const isRegister = screen === "user-register" || screen === "organization-register";
  const isOrganizationLogin = screen === "organization-login";
  const isOrganizationRegister = screen === "organization-register";
  const isAdminLogin = screen === "admin-login";
  const [token, setToken] = useState("");
  const [user, setUser] = useState<User | null>(null);
  const [files, setFiles] = useState<FileItem[]>([]);
  const [folders, setFolders] = useState<Folder[]>([]);
  const [members, setMembers] = useState<Member[]>([]);
  const [organization, setOrganization] = useState<OrganizationProfile | null>(null);
  const [organizationMemberships, setOrganizationMemberships] = useState<OrganizationProfile[]>([]);
  const [organizationMembers, setOrganizationMembers] = useState<OrganizationMember[]>([]);
  const [organizationInvitations, setOrganizationInvitations] = useState<OrganizationInvitationItem[]>([]);
  const [organizationTeams, setOrganizationTeams] = useState<OrganizationTeam[]>([]);
  const [organizationTeamMembers, setOrganizationTeamMembers] = useState<Record<number, OrganizationTeamMember[]>>({});
  const [organizationTeamFiles, setOrganizationTeamFiles] = useState<Record<number, OrganizationTeamFileShare[]>>({});
  const [organizationFolders, setOrganizationFolders] = useState<OrganizationFolderInfo[]>([]);
  const [organizationFolderPermissions, setOrganizationFolderPermissions] = useState<Record<number, OrganizationFolderTeamPermission[]>>({});
  const [organizationFolderFiles, setOrganizationFolderFiles] = useState<OrganizationFolderFileItem[]>([]);
  const [expandedOrganizationFolder, setExpandedOrganizationFolder] = useState<number | null>(null);
  const [organizationActivity, setOrganizationActivity] = useState<OrganizationActivity | null>(null);
  const [organizationMemberEmail, setOrganizationMemberEmail] = useState("");
  const [organizationTeamName, setOrganizationTeamName] = useState("");
  const [organizationTeamMemberRole, setOrganizationTeamMemberRole] = useState<"lead" | "member">("member");
  const [organizationTeamSharePermission, setOrganizationTeamSharePermission] = useState<"view" | "download">("download");
  const [organizationTeamShareExpiryHours, setOrganizationTeamShareExpiryHours] = useState(168);
  const [organizationFolderName, setOrganizationFolderName] = useState("");
  const [organizationName, setOrganizationName] = useState("");
  const [organizationDescription, setOrganizationDescription] = useState("");
  const [organizationContactEmail, setOrganizationContactEmail] = useState("");
  const [organizationContactPhone, setOrganizationContactPhone] = useState("");
  const [organizationAddress, setOrganizationAddress] = useState("");
  const [organizationSelectedTeamId, setOrganizationSelectedTeamId] = useState("");
  const [accountSearch, setAccountSearch] = useState("");
  const [keyStatus, setKeyStatus] = useState<EncryptionKeyStatus | null>(null);
  const [fileSummary, setFileSummary] = useState<FileWorkspaceSummary | null>(null);
  const [booting, setBooting] = useState(true);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [invitationToken, setInvitationToken] = useState("");
  const [mfaChallenge, setMfaChallenge] = useState("");
  const [mfaCode, setMfaCode] = useState("");
  const [resetToken, setResetToken] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [forgotPassword, setForgotPassword] = useState(false);
  const [resetRequestSent, setResetRequestSent] = useState(false);
  const [busy, setBusy] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [restoringFileId, setRestoringFileId] = useState<number | null>(null);
  const [deletingFileId, setDeletingFileId] = useState<number | null>(null);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [query, setQuery] = useState("");
  const [activeSection, setActiveSection] = useState<"overview" | "files" | "folders" | "organization" | "activity" | "notifications" | "sessions" | "accounts" | "monitoring">("overview");
  const [organizationTab, setOrganizationTab] = useState<"overview" | "profile" | "members" | "teams" | "folders">("overview");
  const [selectedFolder, setSelectedFolder] = useState<number | null>(null);
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [mobileSidebarOpen, setMobileSidebarOpen] = useState(false);
  const [theme, setTheme] = useState<"light" | "dark">("light");
  const [fileViewMode, setFileViewMode] = useState<"list" | "grid">("list");
  const [fileSort, setFileSort] = useState<"recent" | "name" | "category">("recent");
  const [categoryFilter, setCategoryFilter] = useState("all");
  const [filePage, setFilePage] = useState(1);
  const [uploadProgress, setUploadProgress] = useState(0);
  const [newFolderName, setNewFolderName] = useState("");
  const [showFolderForm, setShowFolderForm] = useState(false);
  const [selectedShareFile, setSelectedShareFile] = useState<FileItem | null>(null);
  const [selectedVersionFile, setSelectedVersionFile] = useState<FileItem | null>(null);
  const [previewFile, setPreviewFile] = useState<FileItem | null>(null);
  const [previewUrl, setPreviewUrl] = useState("");
  const [fileVersions, setFileVersions] = useState<FileVersionRecord[]>([]);
  const [loadingVersions, setLoadingVersions] = useState(false);
  const [mfaEnabled, setMfaEnabled] = useState(false);
  const [mfaSetupSecret, setMfaSetupSecret] = useState("");
  const [mfaSetupUri, setMfaSetupUri] = useState("");
  const [mfaSetupCode, setMfaSetupCode] = useState("");
  const [userNotifications, setUserNotifications] = useState<UserNotification[]>([]);
  const [refreshingNotifications, setRefreshingNotifications] = useState(false);
  const [authSessions, setAuthSessions] = useState<AuthSessionItem[]>([]);
  const [securitySettingsError, setSecuritySettingsError] = useState("");
  const [analytics, setAnalytics] = useState<StorageAnalytics | null>(null);
  const [securityAlerts, setSecurityAlerts] = useState<SecurityNotification[]>([]);
  const [activityEvents, setActivityEvents] = useState<ActivityEntry[]>([]);
  const [auditEvents, setAuditEvents] = useState<AuditEvent[]>([]);
  const [fileActivityReport, setFileActivityReport] = useState<FileActivityReport | null>(null);
  const [securityReport, setSecurityReport] = useState<SecurityReport | null>(null);
  const [systemStatus, setSystemStatus] = useState<SystemStatus | null>(null);
  const [permissionReport, setPermissionReport] = useState<PermissionReport | null>(null);
  const [monitoringError, setMonitoringError] = useState("");
  const [refreshingMonitoring, setRefreshingMonitoring] = useState(false);
  const canManageOrganization = Boolean(
    user
    && (
      (user.role === "organization" && !organization)
      || (organization && (organization.owner_id === user.id || organization.membership_role === "admin"))
    ),
  );
  const canManageOrganizationTeam = (teamId: number) => canManageOrganization
    || Boolean(user && organizationTeamMembers[teamId]?.some(
      (member) => member.id === user.id && member.role === "lead",
    ));

  useEffect(() => {
    const savedTheme = window.localStorage.getItem("trustshare-theme");
    if (savedTheme === "dark") {
      const updateFrame = window.requestAnimationFrame(() => setTheme("dark"));
      return () => window.cancelAnimationFrame(updateFrame);
    }
  }, []);

  useEffect(() => {
    if (isDashboard) return;
    const fallback = window.setTimeout(() => setBooting(false), 1000);
    return () => window.clearTimeout(fallback);
  }, [isDashboard]);

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    window.localStorage.setItem("trustshare-theme", theme);
  }, [theme]);

  useEffect(() => {
    const savedToken = window.sessionStorage.getItem("trustshare-token");
    if (isDashboard && savedToken) {
      queueMicrotask(() => setToken(savedToken));
    } else if (isDashboard) {
      router.replace(loginPath);
    } else {
      const currentUrl = new URL(window.location.href);
      const oauthResult = new URLSearchParams(currentUrl.hash.slice(1));
      const oauthToken = oauthResult.get("access_token");
      const challengeToken = oauthResult.get("challenge_token");
      if (oauthToken) {
        window.sessionStorage.setItem("trustshare-token", oauthToken);
        window.history.replaceState(null, "", currentUrl.pathname);
        router.replace(isOrganizationLogin || isOrganizationRegister ? "/organization/dashboard" : "/user/dashboard");
        return;
      }
      if (challengeToken && oauthResult.get("mfa_required") === "true") {
        queueMicrotask(() => setMfaChallenge(challengeToken));
        window.history.replaceState(null, "", currentUrl.pathname);
      }
      const pendingResetToken = currentUrl.searchParams.get("reset_token");
      const pendingInvitationToken = currentUrl.searchParams.get("invitation_token");
      if (pendingInvitationToken) {
        queueMicrotask(() => setInvitationToken(pendingInvitationToken));
      }
      if (pendingResetToken) {
        queueMicrotask(() => setResetToken(pendingResetToken));
      }
      if (pendingResetToken || pendingInvitationToken) {
        window.history.replaceState(null, "", currentUrl.pathname);
      }
      const authMessage = window.sessionStorage.getItem("trustshare-auth-message");
      if (authMessage) {
        window.sessionStorage.removeItem("trustshare-auth-message");
        queueMicrotask(() => setError(authMessage));
      }
      queueMicrotask(() => setBooting(false));
    }
  }, [isDashboard, isOrganizationLogin, isOrganizationRegister, loginPath, router]);

  const reportWorkspaceError = useCallback((cause: unknown, fallback: string) => {
    if (cause instanceof ApiError && cause.status === 401) {
      window.sessionStorage.removeItem("trustshare-token");
      window.sessionStorage.setItem(
        "trustshare-auth-message",
        "Your session is no longer valid. Please sign in again.",
      );
      setToken("");
      setUser(null);
      const expiredSessionLogin = expectedRole === "organization" && userRoleRef.current === "user"
        ? "/user/login"
        : loginPath;
      userRoleRef.current = null;
      router.replace(expiredSessionLogin);
      return;
    }
    setError(readableError(cause, fallback));
  }, [expectedRole, loginPath, router]);

  useEffect(() => {
    if (!token || !isDashboard) return;
    let active = true;
    async function loadWorkspace() {
      try {
        const profile = await request<User>("/auth/me", token);
        if (!active) return;
        const organizationMemberWorkspace = expectedRole === "organization" && profile.role === "user";
        if (profile.role !== expectedRole && !organizationMemberWorkspace) {
          router.replace(
            profile.role === "admin"
              ? "/admin/dashboard"
              : profile.role === "organization"
                ? "/organization/dashboard"
                : "/user/dashboard",
          );
          return;
        }
        const [userFiles, userFolders, adminMembers, encryptionStatus, workspaceSummary] = await Promise.all([
          expectedRole === "admin" ? Promise.resolve([] as FileItem[]) : request<FileItem[]>("/files/my-files", token),
          expectedRole === "admin" ? Promise.resolve([] as Folder[]) : request<Folder[]>("/files/folders", token),
          expectedRole === "admin" ? request<Member[]>("/auth/users", token) : Promise.resolve([]),
          expectedRole === "admin"
            ? request<EncryptionKeyStatus>("/files/admin/encryption-key-status", token)
            : Promise.resolve(null),
          expectedRole === "admin"
            ? Promise.resolve(null)
            : request<FileWorkspaceSummary>("/files/summary", token),
        ]);
        if (!active) return;
        userRoleRef.current = profile.role;
        setUser(profile);
        setFiles(userFiles);
        setFolders(userFolders);
        setMembers(adminMembers);
        setKeyStatus(encryptionStatus);
        setFileSummary(workspaceSummary);
        let userOrganizations: OrganizationProfile[] = [];
        if (profile.role === "user") {
          try {
            userOrganizations = await request<OrganizationProfile[]>("/organizations/memberships", token);
          } catch (cause) {
            if (expectedRole === "organization") throw cause;
            if (active) setError(readableError(cause, "Organization memberships could not be loaded."));
          }
        }
        if (!active) return;
        if (profile.role === "user") setOrganizationMemberships(userOrganizations);
        if (expectedRole === "organization") {
          try {
            const org = profile.role === "organization"
              ? await request<OrganizationProfile>("/organizations/me", token)
              : userOrganizations[0];
            if (!org) {
              router.replace("/user/dashboard");
              return;
            }
            if (!active) return;
            setOrganization(org);
            if (profile.role === "organization") setOrganizationMemberships([org]);
            setOrganizationName(org.name);
            setOrganizationDescription(org.description ?? "");
            setOrganizationContactEmail(org.contact_email ?? "");
            setOrganizationContactPhone(org.contact_phone ?? "");
            setOrganizationAddress(org.address ?? "");
            const canViewActivity = org.owner_id === profile.id || org.membership_role === "admin";
            const [orgMembers, orgTeams, orgFolders, orgActivity, orgInvitations] = await Promise.all([
              request<OrganizationMember[]>(`/organizations/${org.id}/members`, token),
              request<OrganizationTeam[]>(`/organizations/${org.id}/teams`, token),
              request<OrganizationFolderInfo[]>(`/organizations/${org.id}/folders`, token),
              canViewActivity
                ? request<OrganizationActivity>(`/organizations/${org.id}/activity?limit=100`, token)
                : Promise.resolve({ total: 0, items: [] }),
              canViewActivity
                ? request<OrganizationInvitationItem[]>(`/organizations/${org.id}/invitations`, token)
                : Promise.resolve([]),
            ]);
            if (!active) return;
            setOrganizationMembers(orgMembers);
            setOrganizationTeams(orgTeams);
            setOrganizationFolders(orgFolders);
            setOrganizationActivity(orgActivity);
            setOrganizationInvitations(orgInvitations);
            const teamData = await Promise.all(orgTeams.map(async (team) => {
              const [members, sharedFiles] = await Promise.all([
                request<OrganizationTeamMember[]>(`/organizations/${org.id}/teams/${team.id}/members`, token),
                request<OrganizationTeamFileShare[]>(`/organizations/${org.id}/teams/${team.id}/files`, token),
              ]);
              return [team.id, { members, sharedFiles }] as const;
            }));
            const folderPermissions = canViewActivity
              ? await Promise.all(orgFolders.map(async (folder) => [
                folder.id,
                await request<OrganizationFolderTeamPermission[]>(`/organizations/${org.id}/folders/${folder.id}/permissions`, token),
              ] as const))
              : [];
            if (!active) return;
            setOrganizationTeamMembers(Object.fromEntries(teamData.map(([id, data]) => [id, data.members])));
            setOrganizationTeamFiles(Object.fromEntries(teamData.map(([id, data]) => [id, data.sharedFiles])));
            setOrganizationFolderPermissions(Object.fromEntries(folderPermissions));
          } catch (cause) {
            if (cause instanceof ApiError && cause.status === 404) {
              setOrganization(null);
            } else if (!active) {
              return;
            } else {
              setError(readableError(cause, "Organization data could not be loaded."));
            }
          }
        }
        if (expectedRole === "admin") {
          try {
            const [usage, notifications, activity, fileReport, authReport, auditLog, status, permissions] = await Promise.all([
              request<StorageAnalytics>("/audit/analytics", token),
              request<{ items: SecurityNotification[] }>("/audit/notifications?limit=50", token),
              request<{ items: ActivityEntry[] }>("/audit/activity?limit=8", token),
              request<FileActivityReport>("/audit/reports/file-activity?limit=8", token),
              request<SecurityReport>("/audit/reports/security?limit=8", token),
              request<AuditLog>("/audit/logs?limit=8", token),
              request<SystemStatus>("/audit/system-status", token),
              request<PermissionReport>("/audit/permissions", token),
            ]);
            if (!active) return;
            setAnalytics(usage);
            setSecurityAlerts(notifications.items);
            setActivityEvents(activity.items);
            setAuditEvents(auditLog.items);
            setFileActivityReport(fileReport);
            setSecurityReport(authReport);
            setSystemStatus(status);
            setPermissionReport(permissions);
            setMonitoringError("");
          } catch (cause: unknown) {
            if (!active) return;
            if (cause instanceof ApiError && cause.status === 401) {
              reportWorkspaceError(cause, "Monitoring data could not be loaded.");
              return;
            }
            setMonitoringError(readableError(cause, "Monitoring data could not be loaded."));
          }
        }
        try {
          const [mfaStatus, notifications, sessions] = await Promise.all([
            request<{ enabled: boolean }>("/auth/mfa/status", token),
            request<{ items: UserNotification[] }>("/notifications?limit=50", token),
            request<{ items: AuthSessionItem[] }>("/auth/sessions", token),
          ]);
          if (!active) return;
          setMfaEnabled(mfaStatus.enabled);
          setUserNotifications(notifications.items);
          setAuthSessions(sessions.items);
          setSecuritySettingsError("");
        } catch (cause: unknown) {
          if (!active) return;
          if (cause instanceof ApiError && cause.status === 401) {
            reportWorkspaceError(cause, "Account security settings could not be loaded.");
            return;
          }
          setSecuritySettingsError(
            readableError(cause, "Account security settings could not be loaded."),
          );
        }
      } catch (cause: unknown) {
        if (!active) return;
        if (cause instanceof ApiError && cause.status === 401) {
          window.sessionStorage.removeItem("trustshare-token");
          window.sessionStorage.setItem(
            "trustshare-auth-message",
            "Your session is no longer valid. Please sign in again.",
          );
          const expiredSessionLogin = expectedRole === "organization" && userRoleRef.current === "user"
            ? "/user/login"
            : loginPath;
          userRoleRef.current = null;
          setToken("");
          setUser(null);
          router.replace(expiredSessionLogin);
          return;
        }
        setError(readableError(cause, "Could not load your workspace."));
        window.sessionStorage.removeItem("trustshare-token");
        setToken("");
        const workspaceLogin = expectedRole === "organization" && userRoleRef.current === "user"
          ? "/user/login"
          : loginPath;
        userRoleRef.current = null;
        setUser(null);
        router.replace(workspaceLogin);
      } finally {
        if (active) setBooting(false);
      }
    }
    void loadWorkspace();
    return () => {
      active = false;
    };
  }, [expectedRole, isDashboard, loginPath, reportWorkspaceError, router, token]);

  const visibleFiles = useMemo(() => {
    const normalizedQuery = query.trim().toLowerCase();
    const filtered = files.filter((item) => {
      const inFolder =
        activeSection !== "folders" &&
        (selectedFolder === null || item.folder_id === selectedFolder);
      const matchesQuery = item.filename.toLowerCase().includes(normalizedQuery);
      const matchesCategory =
        categoryFilter === "all" ||
        (item.category ?? "General").toLowerCase() === categoryFilter.toLowerCase();
      return inFolder && matchesQuery && matchesCategory;
    });
    return [...filtered].sort((a, b) => {
      if (fileSort === "name") return a.filename.localeCompare(b.filename);
      if (fileSort === "category") {
        return (a.category ?? "General").localeCompare(b.category ?? "General");
      }
      return new Date(b.created_at).getTime() - new Date(a.created_at).getTime();
    });
  }, [activeSection, categoryFilter, fileSort, files, query, selectedFolder]);

  const filePageSize = 10;
  const filePageCount = Math.max(1, Math.ceil(visibleFiles.length / filePageSize));
  const currentFilePage = Math.min(filePage, filePageCount);
  const paginatedFiles = visibleFiles.slice(
    (currentFilePage - 1) * filePageSize,
    currentFilePage * filePageSize,
  );

  async function handleAuth(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    const acceptedOrganizationInvitation = Boolean(invitationToken)
      && !isAdminLogin
      && !isOrganizationLogin
      && !isOrganizationRegister;
    try {
      if (mfaChallenge) {
        const response = await fetch(`${API_URL}/auth/mfa/verify`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          signal: AbortSignal.timeout(15_000),
          body: JSON.stringify({
            challenge_token: mfaChallenge,
            code: mfaCode,
          }),
        });
        const body = await response.json().catch(() => null);
        if (!response.ok || typeof body?.access_token !== "string") {
          throw new Error(body?.detail ?? "Unable to verify your authenticator code.");
        }
        window.sessionStorage.setItem("trustshare-token", body.access_token);
        if (invitationToken) {
          await request("/organizations/invitations/accept", body.access_token, {
            method: "POST",
            body: JSON.stringify({ token: invitationToken }),
          });
          setInvitationToken("");
        }
        router.replace(
          isAdminLogin
            ? "/admin/dashboard"
            : isOrganizationLogin || isOrganizationRegister
              ? "/organization/dashboard"
              : acceptedOrganizationInvitation
                ? "/organization/dashboard"
                : "/user/dashboard",
        );
        return;
      }

      if (isRegister) {
        await fetch(`${API_URL}${isOrganizationRegister ? "/auth/organization/register" : "/auth/register"}`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          signal: AbortSignal.timeout(15_000),
          body: JSON.stringify({ email, password }),
        }).then(async (response) => {
          if (!response.ok) {
            const body = await response.json().catch(() => null);
            throw new Error(body?.detail ?? "Could not create your account.");
          }
        });
      }

      const form = new URLSearchParams();
      form.set("username", email);
      form.set("password", password);
      const loginRole = isAdminLogin
        ? "admin"
        : isOrganizationLogin || isOrganizationRegister
          ? "organization"
          : "user";
      const response = await fetch(`${API_URL}/auth/${loginRole}/login`, {
        method: "POST",
        headers: { "Content-Type": "application/x-www-form-urlencoded" },
        signal: AbortSignal.timeout(15_000),
        body: form,
      });
      const body = await response.json().catch(() => null);
      if (response.ok && body?.mfa_required === true && typeof body?.challenge_token === "string") {
        setMfaChallenge(body.challenge_token);
        setMfaCode("");
        return;
      }
      if (!response.ok || typeof body?.access_token !== "string") {
        throw new Error(body?.detail ?? "Unable to sign in.");
      }
      window.sessionStorage.setItem("trustshare-token", body.access_token);
      if (invitationToken) {
        await request("/organizations/invitations/accept", body.access_token, {
          method: "POST",
          body: JSON.stringify({ token: invitationToken }),
        });
        setInvitationToken("");
      }
      router.replace(
        loginRole === "admin"
          ? "/admin/dashboard"
          : loginRole === "organization"
            ? "/organization/dashboard"
            : acceptedOrganizationInvitation
              ? "/organization/dashboard"
              : "/user/dashboard",
      );
    } catch (cause) {
      setError(readableError(cause, "Authentication failed."));
    } finally {
      setBusy(false);
    }
  }

  async function requestPasswordReset(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setResetRequestSent(false);
    try {
      const response = await fetch(`${API_URL}/auth/password/forgot`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        signal: AbortSignal.timeout(15_000),
        body: JSON.stringify({ email }),
      });
      const body = await response.json().catch(() => null);
      if (!response.ok) {
        throw new Error(body?.detail ?? "Could not request a password reset.");
      }
      setResetRequestSent(true);
    } catch (cause) {
      setError(readableError(cause, "Could not request a password reset."));
    } finally {
      setBusy(false);
    }
  }

  async function submitPasswordReset(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const response = await fetch(`${API_URL}/auth/password/reset`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        signal: AbortSignal.timeout(15_000),
        body: JSON.stringify({ token: resetToken, password: newPassword }),
      });
      const body = await response.json().catch(() => null);
      if (!response.ok) {
        throw new Error(body?.detail ?? "Could not reset your password.");
      }
      setResetToken("");
      setNewPassword("");
      setNotice("Password reset. You can now sign in with your new password.");
    } catch (cause) {
      setError(readableError(cause, "Could not reset your password."));
    } finally {
      setBusy(false);
    }
  }

  async function signOut() {
    const signedOutLoginPath = expectedRole === "organization" && user?.role === "user"
      ? "/user/login"
      : loginPath;
    if (token) {
      try {
        await request("/auth/logout", token, {
          method: "POST",
          signal: AbortSignal.timeout(3_000),
        });
      } catch {
        window.sessionStorage.setItem(
          "trustshare-auth-message",
          "Signed out locally, but the server session could not be revoked and may remain valid until expiry.",
        );
      }
    }
    window.sessionStorage.removeItem("trustshare-token");
    setToken("");
    userRoleRef.current = null;
    setUser(null);
    setFiles([]);
    setFolders([]);
    setMembers([]);
    setOrganization(null);
    setOrganizationMemberships([]);
    setOrganizationMembers([]);
    setOrganizationInvitations([]);
    setOrganizationTeams([]);
    setOrganizationTeamMembers({});
    setOrganizationFolders([]);
    setOrganizationFolderFiles([]);
    setExpandedOrganizationFolder(null);
    setActiveSection("overview");
    setSelectedFolder(null);
    setSelectedVersionFile(null);
    setFileVersions([]);
    setAnalytics(null);
    setSecurityAlerts([]);
    setActivityEvents([]);
    setAuditEvents([]);
    setAuthSessions([]);
    setUserNotifications([]);
    setFileActivityReport(null);
    setSecurityReport(null);
    setSystemStatus(null);
    setPermissionReport(null);
    router.replace(signedOutLoginPath);
  }

  async function uploadFile(file?: File) {
    if (!file || !token) return;
    if (file.size > 25 * 1024 * 1024) {
      setError("Files must be 25 MB or smaller.");
      return;
    }
    setUploading(true);
    setUploadProgress(0);
    setError("");
    try {
      const form = new FormData();
      form.append("file", file);
      const uploaded = await new Promise<{ file_id: number }>((resolve, reject) => {
        const xhr = new XMLHttpRequest();
        xhr.open("POST", `${API_URL}/files/upload`);
        xhr.setRequestHeader("Authorization", `Bearer ${token}`);
        xhr.upload.onprogress = (event) => {
          if (event.lengthComputable) {
            setUploadProgress(Math.round((event.loaded / event.total) * 100));
          }
        };
        xhr.onload = () => {
          if (xhr.status >= 200 && xhr.status < 300) {
            try {
              resolve(JSON.parse(xhr.responseText) as { file_id: number });
            } catch {
              reject(new Error("The upload response was invalid."));
            }
          } else {
            let message = "Upload failed.";
            try {
              const body = JSON.parse(xhr.responseText) as { detail?: unknown };
              if (typeof body.detail === "string") message = body.detail;
            } catch {}
            reject(new ApiError(message, xhr.status));
          }
        };
        xhr.onerror = () => reject(new Error("Could not connect to the upload API."));
        xhr.send(form);
      });
      if (selectedFolder !== null) {
        await request(`/files/${uploaded.file_id}/move/${selectedFolder}`, token, {
          method: "PATCH",
        });
      }
      const updatedFiles = await request<FileItem[]>("/files/my-files", token);
      setFiles(updatedFiles);
      setNotice(`${file.name} uploaded and encrypted successfully.`);
    } catch (cause) {
      reportWorkspaceError(cause, "Upload failed.");
    } finally {
      setUploading(false);
      window.setTimeout(() => setUploadProgress(0), 700);
    }
  }

  async function saveOrganizationProfile(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!token) return;
    setBusy(true);
    try {
      const body = {
        name: organizationName,
        description: organizationDescription || null,
        contact_email: organizationContactEmail || null,
        contact_phone: organizationContactPhone || null,
        address: organizationAddress || null,
      };
      const saved = organization
        ? await request<OrganizationProfile>(`/organizations/${organization.id}`, token, { method: "PATCH", body: JSON.stringify(body) })
        : await request<OrganizationProfile>("/organizations", token, { method: "POST", body: JSON.stringify(body) });
      setOrganization(saved);
      setNotice("Organization profile saved.");
      const updated = await request<OrganizationProfile>("/organizations/me", token);
      setOrganization(updated);
      setOrganizationMemberships([updated]);
    } catch (cause) {
      reportWorkspaceError(cause, "Could not save organization profile.");
    } finally {
      setBusy(false);
    }
  }

  async function addOrganizationMember(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!token || !organization) return;
    setBusy(true);
    try {
      const result = await request<{ invitation_sent?: boolean; email?: string }>(`/organizations/${organization.id}/members`, token, {
        method: "POST",
        body: JSON.stringify({ email: organizationMemberEmail, role: "member" }),
      });
      setOrganizationMemberEmail("");
      setOrganizationMembers(await request<OrganizationMember[]>(`/organizations/${organization.id}/members`, token));
      if (result.invitation_sent) {
        setOrganizationInvitations(await request<OrganizationInvitationItem[]>(`/organizations/${organization.id}/invitations`, token));
        setNotice(`Invitation sent to ${result.email ?? "the requested address"}.`);
      } else {
        setNotice("Organization member added.");
      }
    } catch (cause) {
      reportWorkspaceError(cause, "Could not add organization member.");
    } finally {
      setBusy(false);
    }
  }

  async function revokeOrganizationInvitation(invitation: OrganizationInvitationItem) {
    if (!token || !organization) return;
    try {
      await request(
        `/organizations/${organization.id}/invitations/${invitation.id}`,
        token,
        { method: "DELETE" },
      );
      setOrganizationInvitations((current) => current.filter((item) => item.id !== invitation.id));
      setNotice(`Invitation to ${invitation.email} revoked.`);
    } catch (cause) {
      reportWorkspaceError(cause, "Could not revoke organization invitation.");
    }
  }

  async function createOrganizationTeam(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!token || !organization) return;
    setBusy(true);
    try {
      await request(`/organizations/${organization.id}/teams`, token, {
        method: "POST",
        body: JSON.stringify({ name: organizationTeamName }),
      });
      setOrganizationTeamName("");
      setOrganizationTeams(await request<OrganizationTeam[]>(`/organizations/${organization.id}/teams`, token));
      setNotice("Team created.");
    } catch (cause) {
      reportWorkspaceError(cause, "Could not create team.");
    } finally {
      setBusy(false);
    }
  }

  async function createOrganizationFolder(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!token || !organization) return;
    setBusy(true);
    try {
      await request(`/organizations/${organization.id}/folders`, token, {
        method: "POST",
        body: JSON.stringify({ name: organizationFolderName }),
      });
      setOrganizationFolderName("");
      setOrganizationFolders(await request<OrganizationFolderInfo[]>(`/organizations/${organization.id}/folders`, token));
      setNotice("Shared folder created.");
    } catch (cause) {
      reportWorkspaceError(cause, "Could not create shared folder.");
    } finally {
      setBusy(false);
    }
  }

  async function renameOrganizationTeam(team: OrganizationTeam) {
    if (!token || !organization || !canManageOrganization) return;
    const name = window.prompt("Team name", team.name)?.trim();
    if (!name || name === team.name) return;
    try {
      await request(`/organizations/${organization.id}/teams/${team.id}`, token, {
        method: "PATCH",
        body: JSON.stringify({ name, description: team.description }),
      });
      setOrganizationTeams(await request<OrganizationTeam[]>(`/organizations/${organization.id}/teams`, token));
      setNotice("Team updated.");
    } catch (cause) {
      reportWorkspaceError(cause, "Could not update team.");
    }
  }

  async function deleteOrganizationTeam(team: OrganizationTeam) {
    if (!token || !organization || !canManageOrganization) return;
    if (!window.confirm(`Delete ${team.name} and revoke its team shares and folder permissions?`)) return;
    try {
      await request(`/organizations/${organization.id}/teams/${team.id}`, token, { method: "DELETE" });
      setOrganizationTeams((current) => current.filter((item) => item.id !== team.id));
      setOrganizationTeamMembers((current) => {
        const updated = { ...current };
        delete updated[team.id];
        return updated;
      });
      setOrganizationTeamFiles((current) => {
        const updated = { ...current };
        delete updated[team.id];
        return updated;
      });
      setOrganizationFolders(await request<OrganizationFolderInfo[]>(`/organizations/${organization.id}/folders`, token));
      setNotice(`Deleted ${team.name}.`);
    } catch (cause) {
      reportWorkspaceError(cause, "Could not delete team.");
    }
  }

  async function deleteOrganizationFolder(folder: OrganizationFolderInfo) {
    if (!token || !organization || !canManageOrganization) return;
    if (!window.confirm(`Delete shared folder "${folder.name}" and revoke team access?`)) return;
    try {
      await request(`/organizations/${organization.id}/folders/${folder.id}`, token, { method: "DELETE" });
      setOrganizationFolders((current) => current.filter((item) => item.id !== folder.id));
      setOrganizationFolderPermissions((current) => {
        const updated = { ...current };
        delete updated[folder.id];
        return updated;
      });
      if (expandedOrganizationFolder === folder.id) {
        setExpandedOrganizationFolder(null);
        setOrganizationFolderFiles([]);
      }
      setNotice(`Deleted ${folder.name}.`);
    } catch (cause) {
      reportWorkspaceError(cause, "Could not delete shared folder.");
    }
  }

  async function refreshOrganizationTeamMembers(teamId: number) {
    if (!token || !organization) return;
    const updatedMembers = await request<OrganizationTeamMember[]>(
      `/organizations/${organization.id}/teams/${teamId}/members`,
      token,
    );
    setOrganizationTeamMembers((current) => ({ ...current, [teamId]: updatedMembers }));
  }

  async function refreshOrganizationTeamFiles(teamId: number) {
    if (!token || !organization) return;
    const updatedFiles = await request<OrganizationTeamFileShare[]>(
      `/organizations/${organization.id}/teams/${teamId}/files`,
      token,
    );
    setOrganizationTeamFiles((current) => ({ ...current, [teamId]: updatedFiles }));
  }

  async function refreshOrganizationFolderPermissions(folderId: number) {
    if (!token || !organization) return;
    const permissions = await request<OrganizationFolderTeamPermission[]>(
      `/organizations/${organization.id}/folders/${folderId}/permissions`,
      token,
    );
    setOrganizationFolderPermissions((current) => ({ ...current, [folderId]: permissions }));
  }

  async function revokeOrganizationTeamFile(team: OrganizationTeam, fileId: number) {
    if (!token || !organization) return;
    try {
      await request(
        `/organizations/${organization.id}/teams/${team.id}/files/${fileId}`,
        token,
        { method: "DELETE" },
      );
      await refreshOrganizationTeamFiles(team.id);
      setNotice(`File sharing was revoked for ${team.name}.`);
    } catch (cause) {
      reportWorkspaceError(cause, "Could not revoke team file access.");
    }
  }

  async function updateOrganizationTeamFilePermission(
    team: OrganizationTeam,
    file: OrganizationTeamFileShare,
    permission: "view" | "download",
  ) {
    if (!token || !organization) return;
    try {
      await request(`/organizations/${organization.id}/teams/${team.id}/files/${file.file_id}`, token, {
        method: "PATCH",
        body: JSON.stringify({ permission }),
      });
      await refreshOrganizationTeamFiles(team.id);
      setNotice(`Updated access to ${file.filename}.`);
    } catch (cause) {
      reportWorkspaceError(cause, "Could not update team file permission.");
    }
  }

  async function revokeOrganizationFolderPermission(folder: OrganizationFolderInfo, teamId: number) {
    if (!token || !organization) return;
    try {
      await request(
        `/organizations/${organization.id}/folders/${folder.id}/permissions/${teamId}`,
        token,
        { method: "DELETE" },
      );
      await refreshOrganizationFolderPermissions(folder.id);
      const updatedFolders = await request<OrganizationFolderInfo[]>(`/organizations/${organization.id}/folders`, token);
      setOrganizationFolders(updatedFolders);
      setNotice(`Folder access was revoked for ${folder.name}.`);
    } catch (cause) {
      reportWorkspaceError(cause, "Could not revoke folder access.");
    }
  }

  async function switchOrganizationWorkspace(organizationId: number) {
    if (!token || !user) return;
    const selected = organizationMemberships.find((item) => item.id === organizationId);
    if (!selected) return;
    setOrganization(selected);
    setExpandedOrganizationFolder(null);
    setOrganizationFolderFiles([]);
    try {
      const [orgMembers, orgTeams, orgFolders] = await Promise.all([
        request<OrganizationMember[]>(`/organizations/${selected.id}/members`, token),
        request<OrganizationTeam[]>(`/organizations/${selected.id}/teams`, token),
        request<OrganizationFolderInfo[]>(`/organizations/${selected.id}/folders`, token),
      ]);
      const canViewActivity = selected.owner_id === user.id || selected.membership_role === "admin";
      const orgActivity = canViewActivity
        ? await request<OrganizationActivity>(`/organizations/${selected.id}/activity?limit=100`, token)
        : { total: 0, items: [] };
      const orgInvitations = canViewActivity
        ? await request<OrganizationInvitationItem[]>(`/organizations/${selected.id}/invitations`, token)
        : [];
      const teamData = await Promise.all(orgTeams.map(async (team) => {
        const [members, sharedFiles] = await Promise.all([
          request<OrganizationTeamMember[]>(`/organizations/${selected.id}/teams/${team.id}/members`, token),
          request<OrganizationTeamFileShare[]>(`/organizations/${selected.id}/teams/${team.id}/files`, token),
        ]);
        return [team.id, { members, sharedFiles }] as const;
      }));
      const folderPermissions = selected.owner_id === user.id || selected.membership_role === "admin"
        ? await Promise.all(orgFolders.map(async (folder) => [
          folder.id,
          await request<OrganizationFolderTeamPermission[]>(`/organizations/${selected.id}/folders/${folder.id}/permissions`, token),
        ] as const))
        : [];
      setOrganizationMembers(orgMembers);
      setOrganizationTeams(orgTeams);
      setOrganizationFolders(orgFolders);
      setOrganizationActivity(orgActivity);
      setOrganizationInvitations(orgInvitations);
      setOrganizationSelectedTeamId("");
      setOrganizationTeamMembers(Object.fromEntries(teamData.map(([id, data]) => [id, data.members])));
      setOrganizationTeamFiles(Object.fromEntries(teamData.map(([id, data]) => [id, data.sharedFiles])));
      setOrganizationFolderPermissions(Object.fromEntries(folderPermissions));
    } catch (cause) {
      reportWorkspaceError(cause, "Could not open this organization workspace.");
    }
  }

  async function toggleOrganizationFolder(folder: OrganizationFolderInfo) {
    if (!token || !organization) return;
    if (expandedOrganizationFolder === folder.id) {
      setExpandedOrganizationFolder(null);
      setOrganizationFolderFiles([]);
      return;
    }
    setExpandedOrganizationFolder(folder.id);
    setOrganizationFolderFiles([]);
    try {
      const items = await request<OrganizationFolderFileItem[]>(
        `/organizations/${organization.id}/folders/${folder.id}/files`,
        token,
      );
      setOrganizationFolderFiles(items);
    } catch (cause) {
      setExpandedOrganizationFolder(null);
      reportWorkspaceError(cause, "Could not load shared-folder files.");
    }
  }

  async function removeOrganizationTeamMember(team: OrganizationTeam, member: OrganizationTeamMember) {
    if (!token || !organization) return;
    try {
      await request(
        `/organizations/${organization.id}/teams/${team.id}/members/${member.id}`,
        token,
        { method: "DELETE" },
      );
      await refreshOrganizationTeamMembers(team.id);
      setNotice(`Removed ${member.email} from ${team.name}.`);
    } catch (cause) {
      reportWorkspaceError(cause, "Could not remove team member.");
    }
  }

  async function updateOrganizationTeamMemberRole(
    team: OrganizationTeam,
    member: OrganizationTeamMember,
    role: "lead" | "member",
  ) {
    if (!token || !organization) return;
    try {
      await request(`/organizations/${organization.id}/teams/${team.id}/members`, token, {
        method: "POST",
        body: JSON.stringify({ email: member.email, role }),
      });
      await refreshOrganizationTeamMembers(team.id);
      setNotice(`Updated ${member.email}'s role in ${team.name}.`);
    } catch (cause) {
      reportWorkspaceError(cause, "Could not update team member role.");
    }
  }

  function organizationFolderFileItem(
    folderId: number,
    item: OrganizationFolderFileItem,
  ): FileItem {
    return {
      file_id: item.file_id,
      filename: item.filename,
      folder_id: null,
      storage_available: true,
      can_view: item.can_view,
      can_download: item.can_download,
      permission: item.permission,
      organization_id: organization?.id,
      organization_folder_id: folderId,
      created_at: "",
    };
  }

  async function createFolder(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!token) return;
    setBusy(true);
    setError("");
    try {
      await request("/files/folders?name=" + encodeURIComponent(newFolderName), token, {
        method: "POST",
      });
      const updatedFolders = await request<Folder[]>("/files/folders", token);
      setFolders(updatedFolders);
      setNewFolderName("");
      setShowFolderForm(false);
      setNotice("Folder created.");
    } catch (cause) {
      reportWorkspaceError(cause, "Could not create folder.");
    } finally {
      setBusy(false);
    }
  }

  async function rotateEncryptionKeys() {
    if (
      !token
      || !window.confirm(
        "Re-wrap every stored file key using the active FILE_ENCRYPTION_ACTIVE_KEY_ID? Continue only after adding both old and new keys to the configured key ring."
      )
    ) {
      return;
    }

    setBusy(true);
    setError("");
    try {
      const result = await request<{ files_rewrapped: number; active_key_id: string }>(
        "/files/admin/rotate-encryption-keys",
        token,
        { method: "POST" },
      );
      const refreshedStatus = await request<EncryptionKeyStatus>(
        "/files/admin/encryption-key-status",
        token,
      );
      setKeyStatus(refreshedStatus);
      setNotice(
        `${result.files_rewrapped} file keys re-wrapped using key ID ${result.active_key_id}.`,
      );
    } catch (cause) {
      reportWorkspaceError(cause, "Encryption key rotation failed.");
    } finally {
      setBusy(false);
    }
  }

  async function refreshMonitoring() {
    if (!token || expectedRole !== "admin") return;
    setRefreshingMonitoring(true);
    setMonitoringError("");
    try {
      const [usage, notifications, activity, fileReport, authReport, auditLog, status, permissions] = await Promise.all([
        request<StorageAnalytics>("/audit/analytics", token),
        request<{ items: SecurityNotification[] }>("/audit/notifications?limit=50", token),
        request<{ items: ActivityEntry[] }>("/audit/activity?limit=8", token),
        request<FileActivityReport>("/audit/reports/file-activity?limit=8", token),
        request<SecurityReport>("/audit/reports/security?limit=8", token),
        request<AuditLog>("/audit/logs?limit=8", token),
        request<SystemStatus>("/audit/system-status", token),
        request<PermissionReport>("/audit/permissions", token),
      ]);
      setAnalytics(usage);
      setSecurityAlerts(notifications.items);
      setActivityEvents(activity.items);
      setAuditEvents(auditLog.items);
      setFileActivityReport(fileReport);
      setSecurityReport(authReport);
      setSystemStatus(status);
      setPermissionReport(permissions);
    } catch (cause: unknown) {
      if (cause instanceof ApiError && cause.status === 401) {
        reportWorkspaceError(cause, "Monitoring data could not be refreshed.");
        return;
      }
      setMonitoringError(readableError(cause, "Monitoring data could not be refreshed."));
    } finally {
      setRefreshingMonitoring(false);
    }
  }

  async function markAlertRead(alertId: string) {
    if (!token) return;
    try {
      await request(`/audit/notifications/${encodeURIComponent(alertId)}/read`, token, {
        method: "PATCH",
      });
      setSecurityAlerts((alerts) => alerts.map((alert) => (
        alert._id === alertId ? { ...alert, read: true } : alert
      )));
      setAnalytics((current) => current
        ? { ...current, unread_alerts: Math.max(0, current.unread_alerts - 1) }
        : current);
    } catch (cause: unknown) {
      if (cause instanceof ApiError && cause.status === 401) {
        reportWorkspaceError(cause, "Could not update this security alert.");
        return;
      }
      setMonitoringError(readableError(cause, "Could not update this security alert."));
    }
  }

  async function refreshUserNotifications() {
    if (!token) return;
    setRefreshingNotifications(true);
    try {
      const notifications = await request<{ items: UserNotification[] }>(
        "/notifications?limit=50",
        token,
      );
      setUserNotifications(notifications.items);
    } catch (cause) {
      reportWorkspaceError(cause, "Could not refresh notifications.");
    } finally {
      setRefreshingNotifications(false);
    }
  }

  async function markUserNotificationRead(notificationId: string) {
    if (!token) return;
    try {
      await request(`/notifications/${encodeURIComponent(notificationId)}/read`, token, {
        method: "PATCH",
      });
      setUserNotifications((items) => items.map((item) => (
        item._id === notificationId ? { ...item, read: true } : item
      )));
    } catch (cause) {
      reportWorkspaceError(cause, "Could not update this notification.");
    }
  }

  async function setupMfa() {
    if (!token) return;
    try {
      const setup = await request<{ secret: string; otpauth_uri: string }>(
        "/auth/mfa/setup",
        token,
        { method: "POST" },
      );
      setMfaSetupSecret(setup.secret);
      setMfaSetupUri(setup.otpauth_uri);
      setMfaSetupCode("");
      setNotice("Scan the QR code with Google Authenticator, then enter its six-digit code.");
    } catch (cause) {
      reportWorkspaceError(cause, "Could not start multi-factor authentication setup.");
    }
  }

  async function enableMfa() {
    if (!token) return;
    try {
      await request("/auth/mfa/enable", token, {
        method: "POST",
        body: JSON.stringify({ code: mfaSetupCode }),
      });
      setMfaEnabled(true);
      setMfaSetupSecret("");
      setMfaSetupUri("");
      setMfaSetupCode("");
      setNotice("Multi-factor authentication enabled.");
    } catch (cause) {
      reportWorkspaceError(cause, "Could not enable multi-factor authentication.");
    }
  }

  async function disableMfa() {
    if (!token || !window.confirm("Disable multi-factor authentication for this account?")) {
      return;
    }
    try {
      await request("/auth/mfa/disable", token, {
        method: "POST",
        body: JSON.stringify({ code: mfaSetupCode }),
      });
      setMfaEnabled(false);
      setMfaSetupCode("");
      setNotice("Multi-factor authentication disabled.");
    } catch (cause) {
      reportWorkspaceError(cause, "Could not disable multi-factor authentication.");
    }
  }

  async function revokeAuthSession(session: AuthSessionItem) {
    if (!token) return;
    try {
      await request(`/auth/sessions/${encodeURIComponent(session.session_id)}`, token, {
        method: "DELETE",
      });
      setAuthSessions((items) => items.filter((item) => item.session_id !== session.session_id));
    } catch (cause) {
      reportWorkspaceError(cause, "Could not revoke this session.");
    }
  }

  async function renameFile(item: FileItem) {
    const name = window.prompt("New file name", item.filename)?.trim();
    if (!name) return;
    try {
      const updated = await request<{ file_id: number; filename: string }>(
        `/files/${item.file_id}/rename?name=${encodeURIComponent(name)}`,
        token,
        { method: "PATCH" },
      );
      setFiles((current) => current.map((file) => file.file_id === item.file_id ? { ...file, filename: updated.filename } : file));
      setNotice("File renamed.");
    } catch (cause) {
      reportWorkspaceError(cause, "Could not rename file.");
    }
  }

  async function categorizeFile(item: FileItem) {
    const category = window.prompt("Category", item.category ?? "General")?.trim();
    if (!category) return;
    try {
      const updated = await request<{ file_id: number; category: string }>(
        `/files/${item.file_id}/category?category=${encodeURIComponent(category)}`,
        token,
        { method: "PATCH" },
      );
      setFiles((current) => current.map((file) => file.file_id === item.file_id ? { ...file, category: updated.category } : file));
      setNotice("File category updated.");
    } catch (cause) {
      reportWorkspaceError(cause, "Could not categorize file.");
    }
  }

  async function viewFile(item: FileItem) {
    try {
      const path = item.organization_folder_id && item.organization_id
        ? `/organizations/${item.organization_id}/folders/${item.organization_folder_id}/files/${item.file_id}/view`
        : item.team_id && item.organization_id
          ? `/organizations/${item.organization_id}/teams/${item.team_id}/files/${item.file_id}/view`
        : `/files/${item.file_id}/view`;
      const response = await fetch(`${API_URL}${path}`, {
        headers: { Authorization: `Bearer ${token}` },
        signal: AbortSignal.timeout(60_000),
        cache: "no-store",
      });
      if (!response.ok) {
        const body = await response.json().catch(() => null);
        throw new ApiError(typeof body?.detail === "string" ? body.detail : "The file could not be previewed.", response.status);
      }
      const blobUrl = URL.createObjectURL(await response.blob());
      setPreviewUrl((current) => {
        if (current) URL.revokeObjectURL(current);
        return blobUrl;
      });
      setPreviewFile(item);
    } catch (cause) {
      reportWorkspaceError(cause, "Could not preview file.");
    }
  }

  async function downloadFile(item: FileItem) {
    if (!token) return;
    setError("");
    try {
      const path = item.organization_folder_id && item.organization_id
        ? `/organizations/${item.organization_id}/folders/${item.organization_folder_id}/files/${item.file_id}/download`
        : item.team_id && item.organization_id
          ? `/organizations/${item.organization_id}/teams/${item.team_id}/files/${item.file_id}/download`
        : `/files/${item.file_id}/download`;
      const response = await fetch(`${API_URL}${path}`, {
        headers: { Authorization: `Bearer ${token}` },
        signal: AbortSignal.timeout(60_000),
      });
      if (!response.ok) {
        const body = await response.json().catch(() => null);
        const detail = body?.detail;
        const message = typeof detail === "string"
          ? detail
          : typeof detail?.message === "string"
            ? detail.message
            : "Could not download this file.";
        const code = typeof detail?.code === "string" ? detail.code : undefined;
        throw new ApiError(message, response.status, code);
      }
      const blobUrl = URL.createObjectURL(await response.blob());
      const link = document.createElement("a");
      link.href = blobUrl;
      link.download = item.filename;
      link.click();
      URL.revokeObjectURL(blobUrl);
      await refreshUserNotifications();
    } catch (cause) {
      if (cause instanceof ApiError && cause.code === "encrypted_file_missing") {
        setFiles((currentFiles) => currentFiles.map((file) => (
          file.file_id === item.file_id
            ? { ...file, storage_available: false }
            : file
        )));
        setError("The encrypted copy is missing. Choose Restore and select the original file.");
        return;
      }
      reportWorkspaceError(cause, "Download failed.");
    }
  }

  async function restoreFile(item: FileItem, file?: File) {
    if (!file || !token) return;
    if (file.size > 25 * 1024 * 1024) {
      setError("Files must be 25 MB or smaller.");
      return;
    }

    setRestoringFileId(item.file_id);
    setError("");
    try {
      const form = new FormData();
      form.append("file", file);
      await request(`/files/${item.file_id}/restore`, token, {
        method: "POST",
        body: form,
      });
      const updatedFiles = await request<FileItem[]>("/files/my-files", token);
      setFiles(updatedFiles);
      setNotice(`${item.filename} was restored and encrypted successfully.`);
    } catch (cause) {
      reportWorkspaceError(cause, "Could not restore this file.");
    } finally {
      setRestoringFileId(null);
    }
  }

  async function loadFileVersions(item: FileItem) {
    if (!token) return;
    setLoadingVersions(true);
    try {
      const result = await request<{ items: FileVersionRecord[] }>(
        `/files/${item.file_id}/versions`,
        token,
      );
      setFileVersions(result.items);
    } catch (cause) {
      reportWorkspaceError(cause, "Could not load file versions.");
    } finally {
      setLoadingVersions(false);
    }
  }

  async function openFileVersions(item: FileItem) {
    setSelectedVersionFile(item);
    setFileVersions([]);
    await loadFileVersions(item);
  }

  async function uploadFileVersion(file?: File) {
    if (!file || !token || !selectedVersionFile) return;
    if (file.size > 25 * 1024 * 1024) {
      setError("Files must be 25 MB or smaller.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      const body = new FormData();
      body.append("file", file);
      await request(`/files/${selectedVersionFile.file_id}/versions`, token, {
        method: "POST",
        body,
      });
      await loadFileVersions(selectedVersionFile);
      setNotice(`A new version of ${selectedVersionFile.filename} was uploaded.`);
    } catch (cause) {
      reportWorkspaceError(cause, "Could not upload a new file version.");
    } finally {
      setBusy(false);
    }
  }

  async function restoreFileVersion(versionNumber: number) {
    if (!token || !selectedVersionFile) return;
    setBusy(true);
    setError("");
    try {
      await request(
        `/files/${selectedVersionFile.file_id}/versions/${versionNumber}/restore`,
        token,
        { method: "POST" },
      );
      await loadFileVersions(selectedVersionFile);
      const updatedFiles = await request<FileItem[]>("/files/my-files", token);
      setFiles(updatedFiles);
      setNotice(`Version ${versionNumber} was restored.`);
    } catch (cause) {
      reportWorkspaceError(cause, "Could not restore this file version.");
    } finally {
      setBusy(false);
    }
  }

  async function moveFile(item: FileItem, folderId: string) {
    if (!token || !folderId || !user) return;
    setError("");
    try {
      await request(`/files/${item.file_id}/move/${folderId}`, token, {
        method: "PATCH",
      });
      const updatedFiles = await request<FileItem[]>("/files/my-files", token);
      setFiles(updatedFiles);
      setNotice(`Moved ${item.filename} to ${folders.find((folder) => folder.folder_id === Number(folderId))?.name ?? "folder"}.`);
    } catch (cause) {
      reportWorkspaceError(cause, "Could not move this file.");
    }
  }

  async function deleteFile(item: FileItem) {
    if (!token || !window.confirm(
      `Permanently delete "${item.filename}"? This also revokes its shares and removes all versions.`,
    )) {
      return;
    }

    setDeletingFileId(item.file_id);
    setError("");
    try {
      await request<void>(`/files/${item.file_id}`, token, { method: "DELETE" });
      setFiles((currentFiles) => currentFiles.filter(
        (file) => file.file_id !== item.file_id,
      ));
      if (selectedVersionFile?.file_id === item.file_id) {
        setSelectedVersionFile(null);
        setFileVersions([]);
      }
      setNotice(`Deleted ${item.filename}.`);
    } catch (cause) {
      reportWorkspaceError(cause, "Could not delete this file.");
    } finally {
      setDeletingFileId(null);
    }
  }

  if (booting) {
    return <main className="loading-screen"><span className="loader" />Opening your secure workspace</main>;
  }

  if (!isDashboard) {
    return (
      <main className="auth-page auth-workspace-page">
        <div className="auth-decoration decoration-one" />
        <div className="auth-decoration decoration-two" />
        <section className="auth-story" aria-label="TrustShare security">
          <Link className="brand auth-story-brand" href="/">
            <span className="brand-mark"><Icon name="shield" size={21} /></span>
            <span>trust<span className="brand-accent">share</span></span>
          </Link>
          <div className="auth-story-copy">
            <div className="eyebrow"><span className="status-dot" /> PRIVATE BY DESIGN</div>
            <h2>Secure files.<br />Clear control.</h2>
            <p>Keep important work organized and share it with confidence, backed by access controls and activity visibility.</p>
            <div className="auth-benefits">
              <div><span><Icon name="shield" size={18} /></span><div><strong>Encrypted storage</strong><small>Files are encrypted before storage.</small></div></div>
              <div><span><Icon name="share" size={18} /></span><div><strong>Access on your terms</strong><small>Manage permissions and link expiry.</small></div></div>
              <div><span><Icon name="grid" size={18} /></span><div><strong>Activity in context</strong><small>Review important file actions.</small></div></div>
            </div>
          </div>
          <div className="auth-story-footer"><span className="status-dot" /> A more thoughtful way to share files</div>
        </section>
        <section className="auth-card">
          <div className="auth-intro">
            <div className="eyebrow"><span className="status-dot" /> {isAdminLogin ? "ADMINISTRATOR ACCESS" : isOrganizationLogin || isOrganizationRegister ? "ORGANIZATION WORKSPACE" : "PRIVATE FILE WORKSPACE"}</div>
            <h1>{mfaChallenge ? "Verify your identity." : resetToken ? "Choose a new password." : forgotPassword ? "Reset your password." : isAdminLogin ? "Admin sign in." : isOrganizationRegister ? "Create your organization." : isOrganizationLogin ? "Organization sign in." : isRegister ? "Create your secure space." : "Your files, in safe hands."}</h1>
            <p>{mfaChallenge ? "Enter the current six-digit code from your authenticator app." : resetToken ? "Choose a new password for your account." : forgotPassword ? "We’ll email a one-time password reset link if the account is eligible." : isAdminLogin ? "Sign in with your administrator account." : isOrganizationRegister ? "Create an account for your organization." : isOrganizationLogin ? "Sign in to manage members, teams, folders, and file activity." : isRegister ? "Create an account to organize your files." : "Sign in to pick up where you left off."}</p>
          </div>
          <form
            className="auth-form"
            onSubmit={resetToken ? submitPasswordReset : forgotPassword ? requestPasswordReset : handleAuth}
          >
            {!mfaChallenge && !resetToken && (
              <>
                <label htmlFor="email">Email address</label>
                <input id="email" type="email" autoComplete="email" value={email} onChange={(event) => setEmail(event.target.value)} placeholder="you@company.com" required />
              </>
            )}
            {mfaChallenge ? (
              <>
                <label htmlFor="mfa-code">Authenticator code</label>
                <input id="mfa-code" type="text" inputMode="numeric" autoComplete="one-time-code" pattern="[0-9]{6}" maxLength={6} value={mfaCode} onChange={(event) => setMfaCode(event.target.value)} required />
              </>
            ) : resetToken ? (
              <>
                <label htmlFor="new-password">New password</label>
                <input id="new-password" type="password" autoComplete="new-password" minLength={8} maxLength={128} value={newPassword} onChange={(event) => setNewPassword(event.target.value)} required />
              </>
            ) : !forgotPassword ? (
              <>
                <div className="password-label">
                  <label htmlFor="password">Password</label>
                  {!isRegister && <span>Protected with encryption</span>}
                </div>
                <input id="password" type="password" autoComplete={isRegister ? "new-password" : "current-password"} value={password} onChange={(event) => setPassword(event.target.value)} placeholder="At least 8 characters" minLength={8} required />
              </>
            ) : null}
            {uploading && (
              <div className="upload-progress" aria-live="polite">
                <span style={{ width: `${uploadProgress}%` }} />
                <small>{uploadProgress}% uploaded</small>
              </div>
            )}
            {error && <p className="form-error" role="alert">{error}</p>}
            {!isDashboard && notice && <p className="form-success" role="status">{notice}</p>}
            {resetRequestSent && <p className="form-success" role="status">If an active account exists, reset instructions will be sent by email.</p>}
            {invitationToken && <p className="form-success" role="status">Sign in or create an account to accept your organization invitation.</p>}
            <button className="button button-primary auth-submit" disabled={busy}>
              {busy ? "Please wait..." : mfaChallenge ? "Verify code" : resetToken ? "Reset password" : forgotPassword ? "Send reset link" : isRegister ? "Create account" : "Sign in"}
              <span aria-hidden="true">→</span>
            </button>
          </form>
          {!isAdminLogin && !isRegister && !mfaChallenge && !resetToken && (
            <p className="auth-switch">
              {forgotPassword ? (
                <button className="text-button" type="button" onClick={() => { setForgotPassword(false); setResetRequestSent(false); setError(""); }}>Back to sign in</button>
              ) : (
                <button className="text-button" type="button" onClick={() => { setForgotPassword(true); setError(""); }}>Forgot password?</button>
              )}
            </p>
          )}
          {!isAdminLogin && !isRegister && !mfaChallenge && !resetToken && !forgotPassword && (
            <Link
              className="button button-secondary auth-submit"
              href={`${API_URL}/auth/google/start`}
            >
              Continue with Google
            </Link>
          )}
          {!isAdminLogin && !forgotPassword && !resetToken && !mfaChallenge && (
            <p className="auth-switch">
              {isRegister ? "Already have an account?" : "New to TrustShare?"}{" "}
              <Link href={`${isRegister
                ? (isOrganizationRegister ? "/organization/login" : "/user/login")
                : (isOrganizationLogin ? "/organization/register" : "/user/register")
              }${invitationToken ? `?invitation_token=${encodeURIComponent(invitationToken)}` : ""}`}>
                {isRegister ? "Sign in" : "Create an account"}
              </Link>
            </p>
          )}
          {isAdminLogin && <p className="auth-switch"><Link href="/user/login">Sign in as a user instead</Link></p>}
          {isOrganizationLogin && <p className="auth-switch"><Link href="/user/login">Organization member? Sign in as a member</Link></p>}
          <div className="auth-footnote"><Icon name="shield" size={15} /> Files are encrypted before they reach storage</div>
        </section>
      </main>
    );
  }

  if (!token || !user) {
    return <main className="loading-screen"><span className="loader" />Opening your secure workspace</main>;
  }

  const currentFolder = folders.find((folder) => folder.folder_id === selectedFolder);

  return (
    <main className={`app-shell ${sidebarCollapsed ? "sidebar-is-collapsed" : ""}`}>
      {mobileSidebarOpen && (
        <button
          className="mobile-sidebar-overlay"
          type="button"
          aria-label="Close navigation"
          onClick={() => setMobileSidebarOpen(false)}
        />
      )}
      <aside className={`sidebar ${sidebarCollapsed ? "is-collapsed" : ""} ${mobileSidebarOpen ? "is-mobile-open" : ""}`}>
        <button
          className="sidebar-collapse-button"
          type="button"
          aria-label={sidebarCollapsed ? "Expand sidebar" : "Collapse sidebar"}
          onClick={() => setSidebarCollapsed((collapsed) => !collapsed)}
        >
          {sidebarCollapsed ? "›" : "‹"}
        </button>
        <Link className="brand sidebar-brand" href="/">
          <span className="brand-mark"><Icon name="shield" size={21} /></span>
          <span>trust<span className="brand-accent">share</span></span>
        </Link>
        <div className="workspace-label">WORKSPACE</div>
        <nav className="main-nav" aria-label="Main navigation">
          <button className={activeSection === "overview" ? "nav-item active" : "nav-item"} onClick={() => { setActiveSection("overview"); setSelectedFolder(null); }}>
            <Icon name="grid" /> Overview
          </button>
          {expectedRole !== "admin" && (
            <button className={activeSection === "files" ? "nav-item active" : "nav-item"} onClick={() => { setActiveSection("files"); setSelectedFolder(null); }}>
              <Icon name="file" /> {expectedRole === "organization" ? "Organization files" : "My files"} <span className="nav-count">{files.length}</span>
            </button>
          )}
          {expectedRole !== "admin" && (
            <button className={activeSection === "folders" ? "nav-item active" : "nav-item"} onClick={() => setActiveSection("folders")}>
              <Icon name="folder" /> Folders
            </button>
          )}
          <button className={activeSection === "notifications" ? "nav-item active" : "nav-item"} onClick={() => { setActiveSection("notifications"); void refreshUserNotifications(); }}>
            <Icon name="grid" /> Notifications <span className="nav-count">{userNotifications.filter((item) => !item.read).length}</span>
          </button>
          <button className={activeSection === "activity" ? "nav-item active" : "nav-item"} onClick={() => setActiveSection("activity")}>
            <Icon name="shield" /> Activity
          </button>
          <button className={activeSection === "sessions" ? "nav-item active" : "nav-item"} onClick={() => setActiveSection("sessions")}>
            <Icon name="grid" /> Sessions
          </button>
          {expectedRole === "user" && organizationMemberships.length > 0 && (
            <Link className="nav-item" href="/organization/dashboard">
              <Icon name="grid" /> Organization workspace
            </Link>
          )}
          {expectedRole === "organization" && (
            <>
              <button className={activeSection === "organization" ? "nav-item active" : "nav-item"} onClick={() => setActiveSection("organization")}>
                <Icon name="grid" /> Organization
              </button>
            </>
          )}
          {expectedRole === "admin" && (
            <button className={activeSection === "accounts" ? "nav-item active" : "nav-item"} onClick={() => setActiveSection("accounts")}>
              <Icon name="grid" /> User accounts <span className="nav-count">{members.length}</span>
            </button>
          )}
          {expectedRole === "admin" && (
            <button className={activeSection === "monitoring" ? "nav-item active" : "nav-item"} onClick={() => { setActiveSection("monitoring"); setSelectedFolder(null); }}>
              <Icon name="shield" /> Monitoring <span className="nav-count">{analytics?.unread_alerts ?? 0}</span>
            </button>
          )}
        </nav>
        <div className="sidebar-bottom">
          <div className="storage-card">
            <div className="storage-icon"><Icon name="shield" size={18} /></div>
            <strong>Encrypted at rest</strong>
            <p>Your files are encrypted at rest.</p>
            <div className="storage-meter"><span /></div>
            <small>{files.length} {files.length === 1 ? "file" : "files"} in your workspace</small>
          </div>
          <button className="profile-button" onClick={signOut}>
            <span className="avatar">{user.email.slice(0, 1).toUpperCase()}</span>
            <span className="profile-copy"><strong>{user.email}</strong><small>{user.role === "admin" ? "Administrator" : user.role === "organization" ? "Organizer" : "Individual User"}</small></span>
            <Icon name="logout" size={18} />
          </button>
        </div>
      </aside>

      <section className="main-panel">
        <header className="topbar">
          <button
            className="mobile-menu-button"
            type="button"
            aria-label="Open navigation"
            onClick={() => setMobileSidebarOpen(true)}
          >
            ☰
          </button>
          <div className="breadcrumb"><span>{expectedRole === "admin" ? "Administration" : "Workspace"}</span><span className="breadcrumb-divider">/</span><strong>{currentFolder?.name ?? (activeSection === "notifications" ? "Notifications" : activeSection === "activity" ? "Activity" : activeSection === "sessions" ? "Sessions" : activeSection === "accounts" ? "User accounts" : activeSection === "organization" ? "Organization" : activeSection === "folders" ? "Folders" : activeSection === "files" ? (expectedRole === "admin" ? "All files" : "My files") : activeSection === "monitoring" ? "Monitoring" : "Overview")}</strong></div>
          <div className="topbar-right">
            <button
              className="theme-toggle"
              type="button"
              aria-label={`Switch to ${theme === "light" ? "dark" : "light"} mode`}
              onClick={() => setTheme((current) => current === "light" ? "dark" : "light")}
            >
              {theme === "light" ? "☾" : "☀"}
            </button>
            <div className="secure-pill"><span className="status-dot" /> Secure connection</div>
            <button className="avatar top-avatar" aria-label={`Signed in as ${user.email}`}>{user.email.slice(0, 1).toUpperCase()}</button>
          </div>
        </header>

        <div className="content">
          <div className={`page-heading ${["notifications", "activity", "sessions"].includes(activeSection) ? "page-heading-module" : ""}`}>
            <div>
              <div className="eyebrow">{expectedRole === "admin" ? "ADMINISTRATOR WORKSPACE" : "YOUR PRIVATE WORKSPACE"}</div>
              <h1>{activeSection === "notifications" ? "Notifications" : activeSection === "sessions" ? "Active sessions" : activeSection === "monitoring" ? "Security & usage monitoring" : activeSection === "accounts" ? "User account management" : activeSection === "organization" ? "Organization management" : activeSection === "activity" ? "Activity" : activeSection === "folders" ? "Your folders" : currentFolder ? currentFolder.name : activeSection === "files" ? (expectedRole === "organization" ? "Organization files" : "My files") : (expectedRole === "admin" ? "Admin Dashboard" : expectedRole === "organization" ? "Organization Dashboard" : "Overview")}</h1>
              <p>{activeSection === "notifications" ? "Sharing, access, download, expiration, and security updates." : activeSection === "sessions" ? "Review devices and revoke sessions you do not recognize." : activeSection === "organization" ? "Manage your profile, members, teams, and shared folders." : activeSection === "activity" ? "Review file, account, and platform activity." : activeSection === "monitoring" ? "Review audit activity, suspicious behavior, alerts, and storage usage." : activeSection === "folders" ? "Keep important files neatly organized." : expectedRole === "admin" ? "Review accounts and platform monitoring." : "A clear summary of your TrustShare workspace."}</p>
            </div>
            <div className="heading-actions">
              {activeSection === "notifications" ? (
                <section className="section-card notifications-page">
                  <div className="section-heading">
                    <div><h2>Notifications</h2><p>{userNotifications.filter((item) => !item.read).length} unread updates</p></div>
                    <div className="notification-actions">
                      <button className="button button-secondary" type="button" onClick={() => void refreshUserNotifications()} disabled={refreshingNotifications}>
                        {refreshingNotifications ? "Refreshing..." : "Refresh"}
                      </button>
                      {userNotifications.some((item) => !item.read) && (
                        <button className="button button-secondary" type="button" onClick={() => {
                          userNotifications.filter((item) => !item.read).forEach((item) => void markUserNotificationRead(item._id));
                        }}>Mark all read</button>
                      )}
                    </div>
                  </div>
                  {userNotifications.length ? (
                    <div className="notification-list">
                      {userNotifications.map((notification) => (
                        <article className={`notification-row ${notification.read ? "is-read" : "is-unread"}`} key={notification._id}>
                          <span className="notification-icon"><Icon name="grid" size={18} /></span>
                          <div className="notification-copy">
                            <strong>{notification.title}</strong>
                            <p>{notification.message}</p>
                            <small>{new Date(notification.timestamp).toLocaleString()}</small>
                          </div>
                          {!notification.read && (
                            <button className="text-button" type="button" onClick={() => void markUserNotificationRead(notification._id)}>Mark read</button>
                          )}
                        </article>
                      ))}
                    </div>
                  ) : <div className="empty-state"><strong>No notifications yet</strong><p>Sharing, access and security updates will appear here.</p></div>}
                </section>
              ) : activeSection === "sessions" ? (
                <section className="section-card sessions-page">
                  <div className="section-heading"><div><h2>Active sessions</h2><p>Sign-ins expire after 30 minutes and can be revoked here.</p></div></div>
                  {authSessions.length ? (
                    <div className="session-list">
                      {authSessions.map((session) => (
                        <article className="session-row" key={session.session_id}>
                          <span className="session-status-dot" />
                          <div className="session-copy">
                            <strong>{session.current ? "This device" : session.user_agent ?? "Other device"}</strong>
                            <p>{session.client_ip ?? "Unknown IP"} · Expires {new Date(session.expires_at).toLocaleString()}</p>
                          </div>
                          {session.current ? <span className="session-badge">Current</span> : (
                            <button className="button button-secondary" type="button" onClick={() => void revokeAuthSession(session)}>Revoke</button>
                          )}
                        </article>
                      ))}
                    </div>
                  ) : <div className="empty-state"><strong>No active sessions</strong><p>Your sign-in sessions will appear here.</p></div>}
                </section>
              ) : activeSection === "activity" ? (
                <section className="section-card activity-page">
                  <div className="section-heading">
                    <div><h2>Recent activity</h2><p>{expectedRole === "organization" ? `${organizationActivity?.total ?? 0} organization events` : `${fileSummary?.recent_activity.length ?? auditEvents.length} recent account events`}</p></div>
                  </div>
                  {expectedRole === "organization" ? (
                    organizationActivity?.items.length ? (
                      <div className="file-table-wrap"><table className="file-table">
                        <thead><tr><th>ACTION</th><th>ACCOUNT</th><th>TEAM</th><th>MEMBER</th><th>DATE</th></tr></thead>
                        <tbody>{organizationActivity.items.map((event) => <tr key={event._id}><td>{event.action.replace(/_/g, " ")}</td><td>{event.user_email ?? "System"}</td><td>{event.details?.team_id ? `Team ${event.details.team_id}` : "—"}</td><td>{event.details?.member_id ? `User ${event.details.member_id}` : "—"}</td><td>{new Date(event.timestamp).toLocaleString()}</td></tr>)}</tbody>
                      </table></div>
                    ) : <div className="empty-state"><strong>No organization activity</strong><p>Team, member and folder actions will appear here.</p></div>
                  ) : expectedRole === "admin" ? (
                    auditEvents.length ? (
                      <div className="file-table-wrap"><table className="file-table">
                        <thead><tr><th>ACTION</th><th>ACCOUNT</th><th>RESULT</th><th>DATE</th></tr></thead>
                        <tbody>{auditEvents.map((event) => <tr key={event._id}><td>{event.action.replace(/_/g, " ")}</td><td>{event.user_email ?? "Anonymous"}</td><td>{event.status ?? "success"}</td><td>{new Date(event.timestamp).toLocaleString()}</td></tr>)}</tbody>
                      </table></div>
                    ) : <div className="empty-state"><strong>No platform activity</strong><p>Audit events will appear here.</p></div>
                  ) : (
                    fileSummary?.recent_activity.length ? (
                      <div className="activity-list">
                        {fileSummary.recent_activity.map((event) => (
                          <article className="activity-row" key={event._id}>
                            <span className="activity-icon"><Icon name="file" size={18} /></span>
                            <div><strong>{event.action.replace(/_/g, " ")}</strong><p>{event.details?.filename ?? `File ${event.details?.file_id ?? ""}`}</p></div>
                            <time>{new Date(event.timestamp).toLocaleString()}</time>
                          </article>
                        ))}
                      </div>
                    ) : <div className="empty-state"><strong>No file activity yet</strong><p>Uploads, downloads, shares and folder actions will appear here.</p></div>
                  )}
                </section>
              ) : activeSection === "monitoring" ? (
                <button className="button button-secondary" onClick={() => void refreshMonitoring()} disabled={refreshingMonitoring}>
                  {refreshingMonitoring ? "Refreshing..." : "Refresh reports"}
                </button>
              ) : expectedRole !== "admin" && !["organization", "activity", "notifications", "sessions"].includes(activeSection) ? (
                <>
                  <button className="button button-secondary" onClick={() => setShowFolderForm(true)}><Icon name="plus" size={17} /> New folder</button>
                  <label className={`button button-primary upload-button ${uploading ? "is-disabled" : ""}`}>
                    <Icon name="upload" size={17} /> {uploading ? "Encrypting..." : "Upload files"}
                    <input type="file" onChange={(event) => { void uploadFile(event.target.files?.[0]); event.currentTarget.value = ""; }} disabled={uploading} />
                  </label>
                </>
              ) : null}
              {/*
              activeSection === "organization" ? (
                <div className="organization-content">
                  <section className="section-card">
                    <div className="section-heading"><div><h2>Organization profile</h2><p>{organization ? "Update your organization details." : "Create your organization profile."}</p></div></div>
                    <form className="share-form" onSubmit={saveOrganizationProfile}>
                      <label htmlFor="organization-name">Name</label>
                      <input id="organization-name" value={organizationName} onChange={(event) => setOrganizationName(event.target.value)} required maxLength={200} />
                      <label htmlFor="organization-description">Description</label>
                      <input id="organization-description" value={organizationDescription} onChange={(event) => setOrganizationDescription(event.target.value)} maxLength={1000} />
                      <label htmlFor="organization-contact-email">Contact email</label>
                      <input id="organization-contact-email" type="email" value={organizationContactEmail} onChange={(event) => setOrganizationContactEmail(event.target.value)} />
                      <label htmlFor="organization-contact-phone">Contact phone</label>
                      <input id="organization-contact-phone" value={organizationContactPhone} onChange={(event) => setOrganizationContactPhone(event.target.value)} maxLength={50} />
                      <label htmlFor="organization-address">Address</label>
                      <input id="organization-address" value={organizationAddress} onChange={(event) => setOrganizationAddress(event.target.value)} maxLength={500} />
                      <button className="button button-primary" disabled={busy}>{busy ? "Saving..." : "Save profile"}</button>
                    </form>
                  </section>
                  {organization && (
                    <>
                      <div className={`stats-grid organization-summary ${organizationTab !== "overview" ? "organization-panel-hidden" : ""}`}>
                        <article className="stat-card"><span className="stat-caption">MEMBERS</span><strong>{organizationMembers.length}</strong></article>
                        <article className="stat-card"><span className="stat-caption">TEAMS</span><strong>{organizationTeams.length}</strong></article>
                        <article className="stat-card"><span className="stat-caption">SHARED FOLDERS</span><strong>{organizationFolders.length}</strong></article>
                      </div>
                      <section className="section-card">
                        <div className="section-heading"><div><h2>Members</h2><p>Add existing TrustShare users and manage their organization role.</p></div></div>
                        <form className="share-form" onSubmit={addOrganizationMember}>
                          <label htmlFor="organization-member-email">Member email</label>
                          <input id="organization-member-email" type="email" value={organizationMemberEmail} onChange={(event) => setOrganizationMemberEmail(event.target.value)} required />
                          <button className="button button-secondary" disabled={busy}>Add member</button>
                        </form>
                        <div className="active-shares"><ul>{organizationMembers.map((member) => (
                          <li key={member.id}>
                            <span><strong>{member.email}</strong><small>{member.role} · {member.is_active ? "Active" : "Inactive"}</small></span>
                            <select aria-label={`Set role for ${member.email}`} value={member.role} onChange={(event) => {
                              const role = event.target.value === "admin" ? "admin" : "member";
                              void request(`/organizations/${organization.id}/members/${member.id}`, token, { method: "PATCH", body: JSON.stringify({ role }) })
                                .then(async () => setOrganizationMembers(await request<OrganizationMember[]>(`/organizations/${organization.id}/members`, token)))
                                .catch((cause) => reportWorkspaceError(cause, "Could not update member role."));
                            }}>
                              <option value="member">Member</option><option value="admin">Manager</option>
                            </select>
                            <button className="text-button" type="button" onClick={() => {
                              void request(`/organizations/${organization.id}/members/${member.id}`, token, { method: "DELETE" })
                                .then(async () => setOrganizationMembers(await request<OrganizationMember[]>(`/organizations/${organization.id}/members`, token)))
                                .catch((cause) => reportWorkspaceError(cause, "Could not remove member."));
                            }}>Remove</button>
                          </li>
                        ))}</ul></div>
                      </section>
                      <section className="section-card">
                        <div className="section-heading"><div><h2>Teams</h2><p>Create teams, assign members, and share files with team members.</p></div></div>
                        <form className="share-form" onSubmit={createOrganizationTeam}>
                          <label htmlFor="organization-team-name">Team name</label>
                          <input id="organization-team-name" value={organizationTeamName} onChange={(event) => setOrganizationTeamName(event.target.value)} required maxLength={200} />
                          <button className="button button-secondary" disabled={busy}>Create team</button>
                        </form>
                        <div className="active-shares"><ul>{organizationTeams.map((team) => (
                          <li key={team.id}>
                            <span><strong>{team.name}</strong><small>{team.description || "Team workspace"}</small></span>
                            {canManageOrganization && (
                              <>
                                <button className="text-button" type="button" onClick={() => void renameOrganizationTeam(team)}>Rename</button>
                                <button className="text-button" type="button" onClick={() => void deleteOrganizationTeam(team)}>Delete</button>
                              </>
                            )}
                            <select aria-label={`Add a member to ${team.name}`} defaultValue="" onChange={(event) => {
                              const emailToAdd = event.target.value;
                              if (!emailToAdd) return;
                              void request(`/organizations/${organization.id}/teams/${team.id}/members`, token, {
                                method: "POST",
                                body: JSON.stringify({ email: emailToAdd, role: "member" }),
                              }).then(() => setNotice(`Added ${emailToAdd} to ${team.name}.`))
                                .catch((cause) => reportWorkspaceError(cause, "Could not assign team member."));
                              event.currentTarget.value = "";
                            }}>
                              <option value="" disabled>Assign member</option>
                              {organizationMembers.map((member) => <option key={member.id} value={member.email}>{member.email}</option>)}
                            </select>
                            <select aria-label={`Share an owned file with ${team.name}`} defaultValue="" onChange={(event) => {
                              const fileId = event.target.value;
                              if (!fileId) return;
                              void request(`/organizations/${organization.id}/teams/${team.id}/files/${fileId}`, token, {
                                method: "POST",
                                body: JSON.stringify({ permission: "download", expires_in_hours: 168 }),
                              }).then(() => setNotice(`File shared with ${team.name}.`))
                                .catch((cause) => reportWorkspaceError(cause, "Could not share file with team."));
                              event.currentTarget.value = "";
                            }}>
                              <option value="" disabled>Share a file</option>
                              {files.filter((file) => file.owner_id === user.id).map((file) => <option key={file.file_id} value={file.file_id}>{file.filename}</option>)}
                            </select>
                          </li>
                        ))}</ul></div>
                      </section>
                      <section className="section-card">
                        <div className="section-heading"><div><h2>Shared folders</h2><p>Share folder access with teams using view, download, upload, or manage permissions.</p></div></div>
                        <form className="share-form" onSubmit={createOrganizationFolder}>
                          <label htmlFor="organization-folder-name">Folder name</label>
                          <input id="organization-folder-name" value={organizationFolderName} onChange={(event) => setOrganizationFolderName(event.target.value)} required maxLength={200} />
                          <button className="button button-secondary" disabled={busy}>Create shared folder</button>
                        </form>
                        <div className="active-shares"><ul>{organizationFolders.map((folder) => (
                          <li key={folder.id}>
                            <span><strong>{folder.name}</strong><small>Organization shared folder</small></span>
                            <select aria-label={`Assign team to ${folder.name}`} defaultValue="" onChange={(event) => {
                              const teamId = Number(event.target.value);
                              if (!teamId) return;
                              void request(`/organizations/${organization.id}/folders/${folder.id}/permissions`, token, {
                                method: "PUT",
                                body: JSON.stringify({ team_id: teamId, permission: "view" }),
                              }).then(() => setNotice(`Folder shared with team.`))
                                .catch((cause) => reportWorkspaceError(cause, "Could not assign folder permission."));
                              event.currentTarget.value = "";
                            }}>
                              <option value="" disabled>Assign team</option>
                              {organizationTeams.map((team) => <option key={team.id} value={team.id}>{team.name}</option>)}
                            </select>
                            <select aria-label={`Set folder permission for ${folder.name}`} defaultValue="view" onChange={(event) => {
                              const permission = event.target.value;
                              const teamId = organizationTeams[0]?.id;
                              if (!teamId) return;
                              void request(`/organizations/${organization.id}/folders/${folder.id}/permissions`, token, {
                                method: "PUT",
                                body: JSON.stringify({ team_id: teamId, permission }),
                              }).catch((cause) => reportWorkspaceError(cause, "Could not update folder permission."));
                            }}>
                              <option value="view">View</option><option value="download">Download</option><option value="upload">Upload</option><option value="manage">Manage</option>
                            </select>
                          </li>
                        ))}</ul></div>
                      </section>
                    </>
                  
                </div>
              ) : activeSection === "activity" ? (
                <section className="section-card monitoring-card">
                  <div className="section-heading"><div><h2>Organization activity</h2><p>{organizationActivity?.total ?? 0} events in the organization workspace.</p></div></div>
                  {organizationActivity?.items.length ? (
                    <div className="file-table-wrap"><table className="file-table">
                      <thead><tr><th>ACTION</th><th>ACCOUNT</th><th>TEAM</th><th>MEMBER</th><th>DATE</th></tr></thead>
                      <tbody>{organizationActivity.items.map((event) => <tr key={event._id}><td>{event.action.replace(/_/g, " ")}</td><td>{event.user_email ?? "System"}</td><td>{event.details?.team_id ? `Team ${event.details.team_id}` : "—"}</td><td>{event.details?.member_id ? `User ${event.details.member_id}` : "—"}</td><td>{new Date(event.timestamp).toLocaleString()}</td></tr>)}</tbody>
                    </table></div>
                  ) : <div className="monitoring-empty">No organization activity has been recorded.</div>}
                </section>
              ) : activeSection === "monitoring" ? (
                <button className="button button-secondary" onClick={() => void refreshMonitoring()} disabled={refreshingMonitoring}>
                  {refreshingMonitoring ? "Refreshing..." : "Refresh reports"}
                </button>
              ) : (
                expectedRole !== "admin" && activeSection !== "organization" && activeSection !== "activity" ? (
                  <>
                    <button className="button button-secondary" onClick={() => setShowFolderForm(true)}><Icon name="plus" size={17} /> New folder</button>
                    <label className={`button button-primary upload-button ${uploading ? "is-disabled" : ""}`}>
                      <Icon name="upload" size={17} /> {uploading ? "Encrypting..." : "Upload files"}
                      <input type="file" onChange={(event) => { void uploadFile(event.target.files?.[0]); event.currentTarget.value = ""; }} disabled={uploading} />
                    </label>
                  </>
                ) : null
              */}
            </div>
          </div>

          {(error || notice) && <div className={error ? "notice notice-error" : "notice notice-success"} role={error ? "alert" : "status"}>{error || notice}<button aria-label="Dismiss message" onClick={() => { setError(""); setNotice(""); }}>×</button></div>}
          {activeSection === "monitoring" && monitoringError && <div className="notice notice-error" role="alert">{monitoringError}<button aria-label="Dismiss monitoring error" onClick={() => setMonitoringError("")}>×</button></div>}

          {activeSection === "overview" && (
            <>
              <div className="stats-grid">
                <article className="stat-card">
                  <div className="stat-top"><span className="stat-icon blue"><Icon name="file" /></span><span className="stat-caption">{expectedRole === "admin" ? "SYSTEM FILES" : "YOUR FILES"}</span></div>
                  <strong>{expectedRole === "admin" ? analytics?.file_count ?? "—" : fileSummary?.file_count ?? files.length}</strong><span className="stat-description">{expectedRole === "admin" ? "Platform file records" : `${formatBytes(fileSummary?.storage_bytes ?? 0)} used in your workspace`}</span>
                </article>
                {expectedRole !== "admin" && <article className="stat-card">
                  <div className="stat-top"><span className="stat-icon lilac"><Icon name="folder" /></span><span className="stat-caption">FOLDERS</span></div>
                  <strong>{folders.length}</strong><span className="stat-description">Organized and ready to share</span>
                </article>}
                {expectedRole === "admin" ? (
                  <article className="stat-card accent-card">
                    <div className="stat-top"><span className="stat-icon green"><Icon name="shield" /></span><span className="stat-caption">USER ACCOUNTS</span></div>
                    <strong>{members.length}</strong><span className="stat-description">Registered TrustShare members</span>
                  </article>
                ) : (
                  <article className="stat-card accent-card">
                    <div className="stat-top"><span className="stat-icon green"><Icon name="shield" /></span><span className="stat-caption">SECURITY STATUS</span></div>
                    <strong>Protected</strong><span className="stat-description">AES-256 encrypted storage</span>
                  </article>
                )}
              </div>
              {expectedRole === "admin" && keyStatus && (
                <section className="section-card key-management-card">
                  <div className="section-heading">
                    <div>
                      <h2>Encryption key management</h2>
                      <p>Active key ID: <strong>{keyStatus.active_key_id}</strong></p>
                    </div>
                    <button
                      className="button button-secondary"
                      type="button"
                      onClick={() => void rotateEncryptionKeys()}
                      disabled={busy}
                    >
                      {busy ? "Working..." : "Re-wrap file keys"}
                    </button>
                  </div>
                  <p className="key-management-help">
                    Configured IDs: {keyStatus.configured_key_ids.join(", ")}. Rotation re-wraps file data keys; file contents remain encrypted in storage.
                  </p>
                  <ul className="key-version-list">
                    {keyStatus.file_versions.map((entry) => (
                      <li key={entry.encryption_version ?? "unknown"}>
                        {entry.encryption_version ?? "Unknown version"}: {entry.file_count} files
                      </li>
                    ))}
                  </ul>
                </section>
              )}
              {securitySettingsError && (
                <div className="notice notice-error" role="alert">{securitySettingsError}</div>
              )}
              <section className="section-card key-management-card">
                <div className="section-heading">
                  <div>
                    <h2>Multi-factor authentication</h2>
                    <p>{mfaEnabled ? "Authenticator verification is required at sign-in." : "Protect sign-in with a time-based authenticator code."}</p>
                  </div>
                  <strong>{mfaEnabled ? "Enabled" : "Disabled"}</strong>
                </div>
                {!mfaEnabled && !mfaSetupSecret && (
                  <button className="button button-secondary" type="button" onClick={() => void setupMfa()}>
                    Set up authenticator
                  </button>
                )}
                {mfaSetupSecret && (
                  <div className="share-link-create">
                    <p>In Google Authenticator, tap <strong>+</strong> and choose <strong>Scan a QR code</strong>.</p>
                    <div className="mfa-qr-code" role="img" aria-label="Authenticator setup QR code">
                      <QRCodeSVG value={mfaSetupUri} size={192} level="M" includeMargin />
                    </div>
                    <p>If you can’t scan it, enter this setup key manually: <code>{mfaSetupSecret}</code></p>
                    <label htmlFor="mfa-setup-code">Authenticator code</label>
                    <input
                      id="mfa-setup-code"
                      type="text"
                      inputMode="numeric"
                      autoComplete="one-time-code"
                      pattern="[0-9]{6}"
                      maxLength={6}
                      value={mfaSetupCode}
                      onChange={(event) => setMfaSetupCode(event.target.value)}
                    />
                    <button className="button button-primary" type="button" onClick={() => void enableMfa()} disabled={mfaSetupCode.length !== 6}>
                      Verify and enable
                    </button>
                  </div>
                )}
                {mfaEnabled && (
                  <div className="share-link-create">
                    <label htmlFor="mfa-disable-code">Authenticator code to disable</label>
                    <input
                      id="mfa-disable-code"
                      type="text"
                      inputMode="numeric"
                      autoComplete="one-time-code"
                      pattern="[0-9]{6}"
                      maxLength={6}
                      value={mfaSetupCode}
                      onChange={(event) => setMfaSetupCode(event.target.value)}
                    />
                    <button className="button button-secondary" type="button" onClick={() => void disableMfa()} disabled={mfaSetupCode.length !== 6}>
                      Disable MFA
                    </button>
                  </div>
                )}
              </section>
            </>
          )}

          {activeSection === "monitoring" ? (
            <div className="monitoring-content">
              <div className="stats-grid">
                <article className="stat-card">
                  <div className="stat-top"><span className="stat-icon blue"><Icon name="file" /></span><span className="stat-caption">STORAGE USED</span></div>
                  <strong>{analytics ? formatBytes(analytics.storage_bytes) : "—"}</strong>
                  <span className="stat-description">{analytics?.file_count ?? "—"} files tracked{analytics?.files_with_unknown_size ? ` · ${analytics.files_with_unknown_size} older files have unknown size` : ""}</span>
                </article>
                <article className="stat-card">
                  <div className="stat-top"><span className="stat-icon lilac"><Icon name="grid" /></span><span className="stat-caption">ACTIVITY (7 DAYS)</span></div>
                  <strong>{analytics?.activity_last_7_days ?? "—"}</strong>
                  <span className="stat-description">{analytics?.audit_last_7_days ?? 0} audited actions</span>
                </article>
                <article className="stat-card accent-card">
                  <div className="stat-top"><span className="stat-icon green"><Icon name="shield" /></span><span className="stat-caption">UNREAD SECURITY ALERTS</span></div>
                  <strong>{analytics?.unread_alerts ?? "—"}</strong>
                  <span className="stat-description">{analytics?.active_users ?? "—"} active accounts · {analytics?.active_user_shares ?? 0} user shares · {analytics?.active_share_links ?? 0} links</span>
                </article>
              </div>

              <section className="section-card monitoring-card">
                <div className="section-heading">
                  <div><h2>System status</h2><p>{systemStatus ? `Checked ${new Date(systemStatus.checked_at).toLocaleString()}` : "Service health is not available."}</p></div>
                </div>
                {systemStatus ? (
                  <div className="stats-grid">
                    {Object.entries(systemStatus.services).map(([service, status]) => (
                      <article className="stat-card" key={service}>
                        <span className="stat-caption">{service.toUpperCase()}</span>
                        <strong>{status === "available" ? "Available" : "Unavailable"}</strong>
                      </article>
                    ))}
                  </div>
                ) : <div className="monitoring-empty">Service status could not be loaded.</div>}
              </section>

              <section className="section-card monitoring-card">
                <div className="section-heading">
                  <div><h2>Role and permission overview</h2><p>Current platform, organization, team, and file-sharing assignments.</p></div>
                </div>
                {permissionReport ? (
                  <>
                    <div className="stats-grid">
                      <article className="stat-card"><span className="stat-caption">PLATFORM ACCOUNTS</span><strong>{permissionReport.platform_roles.length}</strong><span className="stat-description">{permissionReport.platform_roles.filter((account) => account.is_active).length} active accounts</span></article>
                      <article className="stat-card"><span className="stat-caption">ORGANIZATION MEMBERSHIPS</span><strong>{permissionReport.organization_roles.length}</strong><span className="stat-description">{permissionReport.team_roles.length} team memberships</span></article>
                      <article className="stat-card"><span className="stat-caption">ACTIVE SHARES</span><strong>{permissionReport.user_shares.length + permissionReport.team_shares.length + permissionReport.active_share_links}</strong><span className="stat-description">{permissionReport.folder_permissions.length} folder permission assignments</span></article>
                    </div>
                    <div className="file-table-wrap">
                      <table className="file-table">
                        <thead><tr><th>ACCOUNT</th><th>PLATFORM ROLE</th><th>STATUS</th><th>ORGANIZATION MEMBERSHIPS</th></tr></thead>
                        <tbody>{permissionReport.platform_roles.map((account) => {
                          const memberships = permissionReport.organization_roles.filter((membership) => membership.email === account.email);
                          return (
                            <tr key={account.user_id}>
                              <td>{account.email}</td>
                              <td>{account.role}</td>
                              <td>{account.is_active ? "Active" : "Inactive"}</td>
                              <td>{memberships.length ? memberships.map((membership) => `${membership.organization} (${membership.role})`).join(", ") : "—"}</td>
                            </tr>
                          );
                        })}</tbody>
                      </table>
                    </div>
                  </>
                ) : <div className="monitoring-empty">Permission assignments could not be loaded.</div>}
              </section>

              <section className="section-card monitoring-card">
                <div className="section-heading"><div><h2>Security alerts</h2><p>Generated when activity crosses a suspicious-behavior threshold.</p></div></div>
                {securityAlerts.length ? (
                  <div className="monitoring-list">
                    {securityAlerts.map((alert) => (
                      <article className={`monitoring-alert ${alert.read ? "is-read" : ""}`} key={alert._id}>
                        <span className={`alert-severity ${alert.severity}`}>{alert.severity}</span>
                        <div className="monitoring-alert-copy"><strong>{alert.title}</strong><p>{alert.message}</p><small>{new Date(alert.timestamp).toLocaleString()}</small></div>
                        {!alert.read && <button className="text-button" onClick={() => void markAlertRead(alert._id)}>Mark read</button>}
                      </article>
                    ))}
                  </div>
                ) : <div className="monitoring-empty">No suspicious activity alerts recorded.</div>}
              </section>

              <section className="section-card monitoring-card">
                <div className="section-heading"><div><h2>Recent API activity</h2><p>Authenticated requests and response outcomes.</p></div></div>
                {activityEvents.length ? (
                  <div className="file-table-wrap">
                    <table className="file-table">
                      <thead><tr><th>REQUEST</th><th>ACCOUNT</th><th>STATUS</th><th>SOURCE IP</th><th>DATE</th></tr></thead>
                      <tbody>{activityEvents.map((event) => (
                        <tr key={event._id}><td>{event.method} {event.path}</td><td>{event.user_email ?? "Anonymous"}</td><td>{event.status_code}</td><td>{event.client_ip ?? "—"}</td><td>{new Date(event.timestamp).toLocaleString()}</td></tr>
                      ))}</tbody>
                    </table>
                  </div>
                ) : <div className="monitoring-empty">No API activity recorded.</div>}
              </section>

              <section className="section-card monitoring-card">
                <div className="section-heading"><div><h2>Recent audit events</h2><p>Account, file, sharing, and failed-request actions.</p></div></div>
                {auditEvents.length ? (
                  <div className="file-table-wrap">
                    <table className="file-table">
                      <thead><tr><th>ACTION</th><th>ACCOUNT</th><th>RESULT</th><th>DATE</th></tr></thead>
                      <tbody>{auditEvents.map((event) => (
                        <tr key={event._id}>
                          <td>{event.action.replace(/_/g, " ")}</td>
                          <td>{event.user_email ?? "Anonymous"}</td>
                          <td>{event.status ?? (event.details?.status_code ? `HTTP ${event.details.status_code}` : "success")}</td>
                          <td>{new Date(event.timestamp).toLocaleString()}</td>
                        </tr>
                      ))}</tbody>
                    </table>
                  </div>
                ) : <div className="monitoring-empty">No audit events recorded.</div>}
              </section>

              <section className="section-card monitoring-card">
                <div className="section-heading"><div><h2>Storage usage by account</h2><p>Usage totals from known uploaded file sizes.</p></div></div>
                {analytics?.files_by_owner.length ? (
                  <div className="file-table-wrap">
                    <table className="file-table">
                      <thead><tr><th>ACCOUNT</th><th>FILES</th><th>KNOWN STORAGE</th></tr></thead>
                      <tbody>{analytics.files_by_owner.map((owner) => (
                        <tr key={owner.user_id}><td>{owner.email}</td><td>{owner.file_count}</td><td>{formatBytes(owner.storage_bytes)}</td></tr>
                      ))}</tbody>
                    </table>
                  </div>
                ) : <div className="monitoring-empty">No account usage data available.</div>}
              </section>

              <section className="section-card monitoring-card">
                <div className="section-heading"><div><h2>File activity report</h2><p>{fileActivityReport?.total ?? 0} file actions in the last 30 days.</p></div></div>
                {fileActivityReport?.items.length ? (
                  <div className="file-table-wrap">
                    <table className="file-table">
                      <thead><tr><th>ACTION</th><th>FILE</th><th>ACCOUNT</th><th>DATE</th></tr></thead>
                      <tbody>{fileActivityReport.items.map((event) => (
                        <tr key={event._id}><td>{event.action.replace(/_/g, " ")}</td><td>{event.details?.filename ?? `File ${event.details?.file_id ?? "—"}`}</td><td>{event.user_email ?? "Shared link"}</td><td>{new Date(event.timestamp).toLocaleString()}</td></tr>
                      ))}</tbody>
                    </table>
                  </div>
                ) : <div className="monitoring-empty">No file activity in this reporting period.</div>}
              </section>

              <section className="section-card monitoring-card">
                <div className="section-heading"><div><h2>Security report</h2><p>{securityReport?.total_events ?? 0} security-related events · {securityReport?.total_alerts ?? 0} generated alerts in the last 30 days.</p></div></div>
                {securityReport?.events.length ? (
                  <div className="file-table-wrap">
                    <table className="file-table">
                      <thead><tr><th>EVENT</th><th>ACCOUNT</th><th>RESULT</th><th>SOURCE IP</th><th>DATE</th></tr></thead>
                      <tbody>{securityReport.events.map((event) => (
                        <tr key={event._id}><td>{event.action.replace(/_/g, " ")}</td><td>{event.user_email ?? "Unknown"}</td><td>{event.status ?? (event.details?.status_code ? `HTTP ${event.details.status_code}` : "success")}</td><td>{event.request?.client_ip ?? "—"}</td><td>{new Date(event.timestamp).toLocaleString()}</td></tr>
                      ))}</tbody>
                    </table>
                  </div>
                ) : <div className="monitoring-empty">No security-related events in this reporting period.</div>}
              </section>
            </div>
          ) : activeSection === "accounts" && expectedRole === "admin" ? (
            <section className="section-card">
              <div className="section-heading">
                <div><h2>Registered accounts</h2><p>Manage account status and platform roles. Administrator roles remain provisioned separately.</p></div>
                <label className="search-box"><Icon name="search" size={17} /><input aria-label="Search accounts" placeholder="Search email or role..." value={accountSearch} onChange={(event) => setAccountSearch(event.target.value)} /></label>
              </div>
              <div className="file-table-wrap"><table className="file-table">
                <thead><tr><th>EMAIL</th><th>ROLE</th><th>STATUS</th><th>REGISTERED</th><th>ACTIONS</th></tr></thead>
                <tbody>{members.filter((account) => `${account.email} ${account.role}`.toLowerCase().includes(accountSearch.toLowerCase())).map((account) => (
                  <tr key={account.id}>
                    <td>{account.email}</td>
                    <td>
                      <select aria-label={`Set platform role for ${account.email}`} value={account.role === "organization" ? "organization" : "user"} disabled={account.id === user.id} onChange={(event) => {
                        const role = event.target.value === "organization" ? "organization" : "user";
                        void request(`/auth/users/${account.id}`, token, { method: "PATCH", body: JSON.stringify({ role }) })
                          .then(async () => setMembers(await request<Member[]>("/auth/users", token)))
                          .catch((cause) => reportWorkspaceError(cause, "Could not update account role."));
                      }}><option value="user">User</option><option value="organization">Organization</option></select>
                    </td>
                    <td>{account.is_active ? "Active" : "Suspended"}</td>
                    <td>{account.created_at ? formatDate(account.created_at) : "—"}</td>
                    <td><button className="text-button" type="button" disabled={account.id === user.id} onClick={() => {
                      void request(`/auth/users/${account.id}`, token, { method: "PATCH", body: JSON.stringify({ is_active: !account.is_active }) })
                        .then(async () => setMembers(await request<Member[]>("/auth/users", token)))
                        .catch((cause) => reportWorkspaceError(cause, "Could not update account status."));
                    }}>{account.is_active ? "Suspend" : "Activate"}</button></td>
                  </tr>
                ))}</tbody>
              </table></div>
            </section>
          ) : activeSection === "organization" && expectedRole === "organization" ? (
            <div className="organization-content">
              {organization && (
                <div className="organization-hero">
                  <span className="organization-avatar">{organization.name.slice(0, 1).toUpperCase()}</span>
                  <div>
                    <span className="organization-kicker">Organization workspace</span>
                    <strong>{organization.name}</strong>
                    <p>{organization.description || "Manage members, teams and secure shared resources."}</p>
                  </div>
                  <span className="organization-role-badge">
                    {organization.membership_role === "admin" ? "Manager" : organization.owner_id === user.id ? "Owner" : "Member"}
                  </span>
                </div>
              )}
              {organizationMemberships.length > 1 && (
                <label className="organization-workspace-switcher" htmlFor="organization-workspace-select">
                  <span>Organization workspace</span>
                  <select
                    id="organization-workspace-select"
                    value={organization?.id ?? ""}
                    onChange={(event) => void switchOrganizationWorkspace(Number(event.target.value))}
                  >
                    {organizationMemberships.map((membership) => (
                      <option key={membership.id} value={membership.id}>{membership.name}</option>
                    ))}
                  </select>
                </label>
              )}
              <nav className="organization-tabs" aria-label="Organization sections">
                <button type="button" className={organizationTab === "overview" ? "active" : ""} onClick={() => setOrganizationTab("overview")}>Overview</button>
                <button type="button" className={organizationTab === "profile" ? "active" : ""} onClick={() => setOrganizationTab("profile")}>Profile</button>
                {canManageOrganization && <button type="button" className={organizationTab === "members" ? "active" : ""} onClick={() => setOrganizationTab("members")}>Members</button>}
                <button type="button" className={organizationTab === "teams" ? "active" : ""} onClick={() => setOrganizationTab("teams")}>Teams</button>
                <button type="button" className={organizationTab === "folders" ? "active" : ""} onClick={() => setOrganizationTab("folders")}>Shared folders</button>
              </nav>
              <section className={`section-card organization-profile-panel ${organizationTab !== "profile" && organizationTab !== "overview" ? "organization-panel-hidden" : ""}`}>
                <div className="section-heading"><div><h2>Organization profile</h2><p>{organization ? "Update your organization details." : "Create your organization profile."}</p></div></div>
                {canManageOrganization ? (
                  <form className="share-form" onSubmit={saveOrganizationProfile}>
                    <label htmlFor="organization-name">Name</label><input id="organization-name" value={organizationName} onChange={(event) => setOrganizationName(event.target.value)} required maxLength={200} />
                    <label htmlFor="organization-description">Description</label><input id="organization-description" value={organizationDescription} onChange={(event) => setOrganizationDescription(event.target.value)} maxLength={1000} />
                    <label htmlFor="organization-contact-email">Contact email</label><input id="organization-contact-email" type="email" value={organizationContactEmail} onChange={(event) => setOrganizationContactEmail(event.target.value)} />
                    <label htmlFor="organization-contact-phone">Contact phone</label><input id="organization-contact-phone" value={organizationContactPhone} onChange={(event) => setOrganizationContactPhone(event.target.value)} maxLength={50} />
                    <label htmlFor="organization-address">Address</label><input id="organization-address" value={organizationAddress} onChange={(event) => setOrganizationAddress(event.target.value)} maxLength={500} />
                    <button className="button button-primary" disabled={busy}>{busy ? "Saving..." : "Save profile"}</button>
                  </form>
                ) : (
                  <dl className="organization-details">
                    <dt>Name</dt><dd>{organization?.name}</dd>
                    <dt>Description</dt><dd>{organization?.description || "—"}</dd>
                    <dt>Contact email</dt><dd>{organization?.contact_email || "—"}</dd>
                    <dt>Contact phone</dt><dd>{organization?.contact_phone || "—"}</dd>
                    <dt>Address</dt><dd>{organization?.address || "—"}</dd>
                    <dt>Your role</dt><dd>{organization?.membership_role === "admin" ? "Manager" : "Member"}</dd>
                  </dl>
                )}
              </section>
              {organization && (
                <>
                  <div className="stats-grid">
                    <article className="stat-card"><span className="stat-caption">MEMBERS</span><strong>{organizationMembers.length}</strong></article>
                    <article className="stat-card"><span className="stat-caption">TEAMS</span><strong>{organizationTeams.length}</strong></article>
                    <article className="stat-card"><span className="stat-caption">SHARED FOLDERS</span><strong>{organizationFolders.length}</strong></article>
                  </div>
                  {canManageOrganization && <section className={`section-card organization-members-panel ${organizationTab !== "members" ? "organization-panel-hidden" : ""}`}>
                    <div className="section-heading"><div><h2>Members</h2><p>Add existing TrustShare users and manage organization roles.</p></div></div>
                    <form className="share-form" onSubmit={addOrganizationMember}>
                      <label htmlFor="organization-member-email">Member email</label><input id="organization-member-email" type="email" value={organizationMemberEmail} onChange={(event) => setOrganizationMemberEmail(event.target.value)} required />
                      <button className="button button-secondary" disabled={busy}>Add member</button>
                    </form>
                    <div className="active-shares"><ul>{organizationMembers.map((member) => (
                      <li key={member.id}>
                        <span><strong>{member.email}</strong><small>{member.role === "admin" ? "Manager" : "Member"} · {member.is_active ? "Active" : "Inactive"}</small></span>
                        <select aria-label={`Set role for ${member.email}`} value={member.role} onChange={(event) => {
                          const role = event.target.value === "admin" ? "admin" : "member";
                          void request(`/organizations/${organization.id}/members/${member.id}`, token, { method: "PATCH", body: JSON.stringify({ role }) })
                            .then(async () => setOrganizationMembers(await request<OrganizationMember[]>(`/organizations/${organization.id}/members`, token)))
                            .catch((cause) => reportWorkspaceError(cause, "Could not update member role."));
                        }}><option value="member">Member</option><option value="admin">Manager</option></select>
                        <button className="text-button" type="button" onClick={() => {
                          void request(`/organizations/${organization.id}/members/${member.id}`, token, { method: "DELETE" })
                            .then(async () => setOrganizationMembers(await request<OrganizationMember[]>(`/organizations/${organization.id}/members`, token)))
                            .catch((cause) => reportWorkspaceError(cause, "Could not remove member."));
                        }}>Remove</button>
                      </li>
                    ))}</ul></div>
                    <h3>Pending invitations</h3>
                    {organizationInvitations.length ? (
                      <div className="active-shares"><ul>{organizationInvitations.map((invitation) => (
                        <li key={invitation.id}>
                          <span><strong>{invitation.email}</strong><small>{invitation.role === "admin" ? "Manager" : "Member"} · Expires {new Date(invitation.expires_at).toLocaleString()}</small></span>
                          <button className="text-button" type="button" onClick={() => void revokeOrganizationInvitation(invitation)}>Revoke</button>
                        </li>
                      ))}</ul></div>
                    ) : <div className="monitoring-empty">No pending invitations.</div>}
                  </section>}
                  <section className={`section-card organization-teams-panel ${organizationTab !== "teams" && organizationTab !== "overview" ? "organization-panel-hidden" : ""}`}>
                    <div className="section-heading"><div><h2>Teams</h2><p>Assign members and share your owned files with teams.</p></div></div>
                    {canManageOrganization && (
                      <form className="share-form" onSubmit={createOrganizationTeam}>
                        <label htmlFor="organization-team-name">Team name</label><input id="organization-team-name" value={organizationTeamName} onChange={(event) => setOrganizationTeamName(event.target.value)} required maxLength={200} />
                        <button className="button button-secondary" disabled={busy}>Create team</button>
                      </form>
                    )}
                    {canManageOrganization && (
                      <>
                        <label htmlFor="organization-team-member-role">Role for new team assignments</label>
                        <select id="organization-team-member-role" value={organizationTeamMemberRole} onChange={(event) => setOrganizationTeamMemberRole(event.target.value === "lead" ? "lead" : "member")}>
                          <option value="member">Member</option><option value="lead">Team lead</option>
                        </select>
                      </>
                    )}
                    <label htmlFor="organization-team-share-permission">Default team file permission</label>
                    <select id="organization-team-share-permission" value={organizationTeamSharePermission} onChange={(event) => setOrganizationTeamSharePermission(event.target.value === "view" ? "view" : "download")}>
                      <option value="view">View only</option><option value="download">Download</option>
                    </select>
                    <label htmlFor="organization-team-share-expiry">Default team file expiry</label>
                    <select id="organization-team-share-expiry" value={organizationTeamShareExpiryHours} onChange={(event) => setOrganizationTeamShareExpiryHours(Number(event.target.value))}>
                      <option value={24}>24 hours</option><option value={168}>7 days</option><option value={720}>30 days</option>
                    </select>
                    <div className="active-shares"><ul>{organizationTeams.map((team) => (
                      <li key={team.id}>
                        <span><strong>{team.name}</strong><small>{team.description || "Team workspace"}</small></span>
                        {canManageOrganization && (
                          <>
                            <button className="text-button" type="button" onClick={() => void renameOrganizationTeam(team)}>Rename</button>
                            <button className="text-button" type="button" onClick={() => void deleteOrganizationTeam(team)}>Delete</button>
                          </>
                        )}
                        <select aria-label={`Assign member to ${team.name}`} defaultValue="" disabled={!canManageOrganizationTeam(team.id)} onChange={(event) => {
                          const emailToAdd = event.target.value;
                          if (!emailToAdd) return;
                          event.currentTarget.value = "";
                          const role = canManageOrganization ? organizationTeamMemberRole : "member";
                          void request(`/organizations/${organization.id}/teams/${team.id}/members`, token, { method: "POST", body: JSON.stringify({ email: emailToAdd, role }) })
                            .then(async () => {
                              await refreshOrganizationTeamMembers(team.id);
                              setNotice(`Added ${emailToAdd} to ${team.name}.`);
                            })
                            .catch((cause) => reportWorkspaceError(cause, "Could not assign team member."));
                        }}><option value="" disabled>Assign member</option>{organizationMembers.filter((member) => !(organizationTeamMembers[team.id] ?? []).some((teamMember) => teamMember.id === member.id)).map((member) => <option key={member.id} value={member.email}>{member.email}</option>)}</select>
                        <select aria-label={`Share a file with ${team.name}`} defaultValue="" disabled={!canManageOrganizationTeam(team.id)} onChange={(event) => {
                          const fileId = event.target.value;
                          if (!fileId) return;
                          event.currentTarget.value = "";
                          void request(`/organizations/${organization.id}/teams/${team.id}/files/${fileId}`, token, { method: "POST", body: JSON.stringify({ permission: organizationTeamSharePermission, expires_in_hours: organizationTeamShareExpiryHours }) })
                            .then(async () => {
                              await refreshOrganizationTeamFiles(team.id);
                              setNotice(`File shared with ${team.name}.`);
                            })
                            .catch((cause) => reportWorkspaceError(cause, "Could not share file with team."));
                        }}><option value="" disabled>Share a file</option>{files.filter((file) => file.owner_id === user.id).map((file) => <option key={file.file_id} value={file.file_id}>{file.filename}</option>)}</select>
                        <div className="active-shares">
                          <ul>{(organizationTeamMembers[team.id] ?? []).map((member) => (
                            <li key={member.id}>
                              <span><strong>{member.email}</strong><small>{member.role === "lead" ? "Team lead" : "Member"}</small></span>
                              <select aria-label={`Set team role for ${member.email}`} value={member.role} disabled={!canManageOrganization} onChange={(event) => {
                                void updateOrganizationTeamMemberRole(team, member, event.target.value === "lead" ? "lead" : "member");
                              }}>
                                <option value="member">Member</option>{canManageOrganization && <option value="lead">Team lead</option>}
                              </select>
                              <button className="text-button" type="button" disabled={!canManageOrganization && member.role === "lead"} onClick={() => void removeOrganizationTeamMember(team, member)}>Remove</button>
                            </li>
                          ))}</ul>
                        </div>
                        <div className="active-shares">
                          <ul>{(organizationTeamFiles[team.id] ?? []).map((file) => (
                            <li key={file.file_id}>
                              <span><strong>{file.filename}</strong><small>{file.permission} · Expires {new Date(file.expires_at).toLocaleString()}</small></span>
                              <select
                                aria-label={`Set access to ${file.filename}`}
                                value={file.permission}
                                disabled={!canManageOrganizationTeam(team.id) || (!canManageOrganization && file.owner_id !== user.id)}
                                onChange={(event) => void updateOrganizationTeamFilePermission(
                                  team,
                                  file,
                                  event.target.value === "view" ? "view" : "download",
                                )}
                              >
                                <option value="view">View</option><option value="download">Download</option>
                              </select>
                              <button
                                className="text-button"
                                type="button"
                                disabled={!canManageOrganizationTeam(team.id)}
                                onClick={() => void revokeOrganizationTeamFile(team, file.file_id)}
                              >
                                Revoke
                              </button>
                            </li>
                          ))}</ul>
                        </div>
                      </li>
                    ))}</ul></div>
                  </section>
                  <section className={`section-card organization-folders-panel ${organizationTab !== "folders" ? "organization-panel-hidden" : ""}`}>
                    <div className="section-heading"><div><h2>Shared folders</h2><p>Grant view, download, upload, or manage permissions to a team.</p></div></div>
                    {canManageOrganization && (
                      <>
                        <form className="share-form" onSubmit={createOrganizationFolder}>
                          <label htmlFor="organization-folder-name">Folder name</label><input id="organization-folder-name" value={organizationFolderName} onChange={(event) => setOrganizationFolderName(event.target.value)} required maxLength={200} />
                          <button className="button button-secondary" disabled={busy}>Create shared folder</button>
                        </form>
                        <label htmlFor="organization-folder-team">Team for folder permission</label>
                        <select id="organization-folder-team" value={organizationSelectedTeamId} onChange={(event) => setOrganizationSelectedTeamId(event.target.value)}>
                          <option value="">Select a team</option>{organizationTeams.map((team) => <option key={team.id} value={team.id}>{team.name}</option>)}
                        </select>
                      </>
                    )}
                    <div className="active-shares"><ul>{organizationFolders.map((folder) => (
                      <li key={folder.id}>
                        <span><strong>{folder.name}</strong><small>Shared organization folder</small></span>
                        <button className="text-button" type="button" disabled={!folder.can_view && !folder.can_download} onClick={() => void toggleOrganizationFolder(folder)}>
                          {expandedOrganizationFolder === folder.id ? "Hide files" : "View files"}
                        </button>
                        <select aria-label={`Add a file to ${folder.name}`} defaultValue="" disabled={!folder.can_upload} onChange={(event) => {
                          const fileId = event.target.value;
                          if (!fileId) return;
                          event.currentTarget.value = "";
                          void request(`/organizations/${organization.id}/folders/${folder.id}/files/${fileId}`, token, { method: "POST" })
                            .then(async () => {
                              if (expandedOrganizationFolder === folder.id) {
                                setOrganizationFolderFiles(await request<OrganizationFolderFileItem[]>(`/organizations/${organization.id}/folders/${folder.id}/files`, token));
                              }
                              setNotice(`File added to ${folder.name}.`);
                            })
                            .catch((cause) => reportWorkspaceError(cause, "Could not add file to shared folder."));
                        }}><option value="" disabled>Add a file</option>{files.filter((file) => file.owner_id === user.id).map((file) => <option key={file.file_id} value={file.file_id}>{file.filename}</option>)}</select>
                        {canManageOrganization && <select aria-label={`Set access to ${folder.name}`} defaultValue="view" disabled={!organizationSelectedTeamId} onChange={(event) => {
                          void request(`/organizations/${organization.id}/folders/${folder.id}/permissions`, token, { method: "PUT", body: JSON.stringify({ team_id: Number(organizationSelectedTeamId), permission: event.target.value }) })
                            .then(async () => {
                              await refreshOrganizationFolderPermissions(folder.id);
                              setNotice(`Folder access updated for ${folder.name}.`);
                            })
                            .catch((cause) => reportWorkspaceError(cause, "Could not update folder permission."));
                        }}><option value="view">View</option><option value="download">Download</option><option value="upload">Upload</option><option value="manage">Manage</option></select>}
                        {canManageOrganization && (
                          <>
                            <button className="text-button" type="button" onClick={() => void deleteOrganizationFolder(folder)}>Delete folder</button>
                            <div className="active-shares">
                              <ul>{(organizationFolderPermissions[folder.id] ?? []).map((grant) => (
                                <li key={grant.team_id}>
                                  <span><strong>{grant.team_name}</strong><small>{grant.permission}</small></span>
                                  <select
                                    aria-label={`Set ${grant.team_name} access to ${folder.name}`}
                                    value={grant.permission}
                                    onChange={(event) => {
                                      void request(`/organizations/${organization.id}/folders/${folder.id}/permissions`, token, {
                                        method: "PUT",
                                        body: JSON.stringify({ team_id: grant.team_id, permission: event.target.value }),
                                      }).then(() => refreshOrganizationFolderPermissions(folder.id))
                                        .catch((cause) => reportWorkspaceError(cause, "Could not update folder permission."));
                                    }}
                                  >
                                    <option value="view">View</option><option value="download">Download</option><option value="upload">Upload</option><option value="manage">Manage</option>
                                  </select>
                                  <button className="text-button" type="button" onClick={() => void revokeOrganizationFolderPermission(folder, grant.team_id)}>Revoke</button>
                                </li>
                              ))}</ul>
                            </div>
                          </>
                        )}
                        {expandedOrganizationFolder === folder.id && (
                          <div className="file-table-wrap">
                            {organizationFolderFiles.length ? (
                              <table className="file-table">
                                <thead><tr><th>FILE</th><th>SIZE</th><th>FOLDER ACCESS</th><th>ACTIONS</th></tr></thead>
                                <tbody>{organizationFolderFiles.map((item) => {
                                  const file = organizationFolderFileItem(folder.id, item);
                                  return (
                                    <tr key={item.file_id}>
                                      <td>{item.filename}</td>
                                      <td>{item.size_bytes === null ? "—" : formatBytes(item.size_bytes)}</td>
                                      <td>{item.permission}</td>
                                      <td className="file-actions">
                                        {item.can_view && <button className="icon-button" type="button" onClick={() => void viewFile(file)}>View</button>}
                                        {item.can_download && <button className="icon-button" type="button" onClick={() => void downloadFile(file)}>Download</button>}
                                        {item.can_manage && <button className="icon-button danger" type="button" onClick={() => {
                                          void request(`/organizations/${organization.id}/folders/${folder.id}/files/${item.file_id}`, token, { method: "DELETE" })
                                            .then(async () => setOrganizationFolderFiles(await request<OrganizationFolderFileItem[]>(`/organizations/${organization.id}/folders/${folder.id}/files`, token)))
                                            .catch((cause) => reportWorkspaceError(cause, "Could not remove file from shared folder."));
                                        }}>Remove</button>}
                                      </td>
                                    </tr>
                                  );
                                })}</tbody>
                              </table>
                            ) : <div className="monitoring-empty">This shared folder has no files yet.</div>}
                          </div>
                        )}
                      </li>
                    ))}</ul></div>
                  </section>
                </>
              )}
            </div>
          ) : ["notifications", "sessions", "activity"].includes(activeSection) ? (
            null
          ) : activeSection === "folders" && expectedRole !== "admin" ? (
            <section className="section-card">
              <div className="section-heading"><div><h2>Folders</h2><p>{folders.length} {folders.length === 1 ? "folder" : "folders"} to keep things tidy</p></div><button className="text-button" onClick={() => setShowFolderForm(true)}><Icon name="plus" size={16} /> Create folder</button></div>
              {folders.length ? (
                <div className="folder-grid">
                  {folders.map((folder) => (
                    <button className="folder-card" key={folder.folder_id} onClick={() => { setSelectedFolder(folder.folder_id); setActiveSection("files"); }}>
                      <span className="folder-card-icon"><Icon name="folder" size={23} /></span>
                      <span className="folder-card-name">{folder.name}</span>
                      <span className="folder-card-meta">{files.filter((item) => item.folder_id === folder.folder_id).length} files <span>·</span> {formatDate(folder.created_at)}</span>
                      <span className="folder-arrow">→</span>
                    </button>
                  ))}
                </div>
              ) : (
                <div className="empty-state"><span className="empty-icon"><Icon name="folder" size={25} /></span><strong>No folders yet</strong><p>Create a folder to organize your files.</p><button className="button button-secondary" onClick={() => setShowFolderForm(true)}><Icon name="plus" size={16} /> Create folder</button></div>
              )}
            </section>
          ) : expectedRole === "admin" ? (
            <section className="section-card">
              <div className="section-heading"><div><h2>Platform overview</h2><p>Platform-wide operational status and resource totals.</p></div></div>
              <div className="stats-grid">
                <article className="stat-card"><span className="stat-caption">ACCOUNTS</span><strong>{members.length}</strong><span className="stat-description">{members.filter((account) => account.is_active).length} active</span></article>
                <article className="stat-card"><span className="stat-caption">ENCRYPTED FILES</span><strong>{analytics?.file_count ?? "—"}</strong><span className="stat-description">{formatBytes(analytics?.storage_bytes ?? 0)} known storage</span></article>
                <article className="stat-card"><span className="stat-caption">RECENT ACTIVITY</span><strong>{analytics?.activity_last_7_days ?? "—"}</strong><span className="stat-description">API requests in last 7 days</span></article>
              </div>
              <p>Use Monitoring for audit activity, file events, security alerts, and storage reports. Use User accounts to review account status and roles.</p>
            </section>
          ) : (
            <section className="section-card files-section">
              <div className="section-heading">
                <div><h2>{currentFolder ? "Folder contents" : "Recent files"}</h2><p>{currentFolder ? `Files inside ${currentFolder.name}` : "Your latest secure uploads"}</p></div>
                <div className="file-toolbar">
                  <label className="search-box"><Icon name="search" size={17} /><input aria-label="Search files" placeholder="Search files..." value={query} onChange={(event) => { setQuery(event.target.value); setFilePage(1); }} /></label>
                  <select aria-label="Filter by category" value={categoryFilter} onChange={(event) => { setCategoryFilter(event.target.value); setFilePage(1); }}>
                    <option value="all">All categories</option>
                    {[...new Set(files.map((item) => item.category ?? "General"))].sort().map((category) => <option key={category} value={category}>{category}</option>)}
                  </select>
                  <select aria-label="Sort files" value={fileSort} onChange={(event) => setFileSort(event.target.value as "recent" | "name" | "category")}>
                    <option value="recent">Newest first</option>
                    <option value="name">Name A-Z</option>
                    <option value="category">Category</option>
                  </select>
                  <div className="view-toggle" aria-label="File view">
                    <button type="button" className={fileViewMode === "list" ? "active" : ""} aria-label="List view" onClick={() => setFileViewMode("list")}>☷</button>
                    <button type="button" className={fileViewMode === "grid" ? "active" : ""} aria-label="Grid view" onClick={() => setFileViewMode("grid")}>▦</button>
                  </div>
                </div>
              </div>
              {visibleFiles.length ? (
                <>
                {fileViewMode === "grid" ? (
                  <div className="file-grid">
                    {paginatedFiles.map((item) => {
                      const folder = folders.find((entry) => entry.folder_id === item.folder_id);
                      const isOwner = item.owner_id === user.id;
                      const canDownload = isOwner || item.can_download === true;
                      return (
                        <article className="file-grid-card" key={item.file_id}>
                          <div className={`file-grid-icon ${fileKind(item.filename)}`}><Icon name="file" size={24} /></div>
                          <strong title={item.filename}>{item.filename}</strong>
                          <span>{item.category ?? "General"} · {formatBytes(item.size_bytes ?? 0)}</span>
                          <small>{folder?.name ?? "My files"} · {formatDate(item.created_at)}</small>
                          <div className="file-grid-actions">
                            {(isOwner || item.can_view === true) && item.storage_available && (
                              <button className="icon-button" type="button" aria-label={`Preview ${item.filename}`} onClick={() => void viewFile(item)}>View</button>
                            )}
                            {canDownload && item.storage_available && (
                              <button className="icon-button" type="button" aria-label={`Download ${item.filename}`} onClick={() => void downloadFile(item)}><Icon name="download" size={17} /></button>
                            )}
                            {(isOwner || item.can_reshare === true) && item.storage_available && (
                              <button className="icon-button" type="button" aria-label={`Share ${item.filename}`} onClick={() => setSelectedShareFile(item)}><Icon name="share" size={17} /></button>
                            )}
                          </div>
                        </article>
                      );
                    })}
                  </div>
                ) : (
                <div className="file-table-wrap">
                  <table className="file-table">
                    <thead><tr><th>FILE NAME</th><th>LOCATION</th><th>DATE ADDED</th><th><span className="sr-only">Actions</span></th></tr></thead>
                    <tbody>
                      {paginatedFiles.map((item) => {
                        const folder = folders.find((entry) => entry.folder_id === item.folder_id);
                        const isOwner = item.owner_id === user.id;
                        const canDownload = isOwner || item.can_download === true;
                        const canReshare = isOwner || item.can_reshare === true;
                        return (
                          <tr key={item.file_id}>
                            <td><div className="file-name-cell"><span className={`file-type ${fileKind(item.filename)}`}><Icon name="file" size={17} /></span><span className="file-name-copy"><strong>{item.filename}</strong><small>{item.category ?? "General"} · {restoringFileId === item.file_id ? "Restoring..." : item.storage_available ? `Encrypted file · version ${item.current_version ?? 1}` : "Missing - restore with original"}</small></span></div></td>
                            <td><span className="location-pill"><Icon name="folder" size={14} />{folder?.name ?? "My files"}</span></td>
                            <td className="table-muted">{formatDate(item.created_at)}</td>
                            <td className="file-actions">
                              {isOwner && (
                                <button className="icon-button" title="Rename file" aria-label={`Rename ${item.filename}`} onClick={() => void renameFile(item)}>A</button>
                              )}
                              {isOwner && (
                                <button className="icon-button" title="Change category" aria-label={`Categorize ${item.filename}`} onClick={() => void categorizeFile(item)}>#</button>
                              )}
                              {(isOwner || item.can_view === true) && item.storage_available && (
                                <button className="icon-button" title="Preview file" aria-label={`Preview ${item.filename}`} onClick={() => void viewFile(item)}>View</button>
                              )}
                              {isOwner && (
                                <button
                                  className="icon-button"
                                  title="File version history"
                                  aria-label={`View versions of ${item.filename}`}
                                  onClick={() => void openFileVersions(item)}
                                >
                                  v{item.current_version ?? 1}
                                </button>
                              )}
                              {isOwner && folders.some((entry) => entry.folder_id !== item.folder_id) && (
                                <select
                                  className="move-select"
                                  aria-label={`Move ${item.filename} to a folder`}
                                  value=""
                                  onChange={(event) => {
                                    void moveFile(item, event.target.value);
                                  }}
                                >
                                  <option value="" disabled>Move</option>
                                  {folders.filter((entry) => entry.folder_id !== item.folder_id).map((entry) => (
                                    <option key={entry.folder_id} value={entry.folder_id}>{entry.name}</option>
                                  ))}
                                </select>
                              )}
                              {canDownload && item.storage_available && (
                                <button className="icon-button" title="Download file" aria-label={`Download ${item.filename}`} onClick={() => void downloadFile(item)}><Icon name="download" size={17} /></button>
                              )}
                              {isOwner && !item.storage_available && (
                                <label className="icon-button restore-control" title="Select original file to restore">
                                  <Icon name="upload" size={17} />
                                  <input
                                    type="file"
                                    aria-label={`Select original file to restore ${item.filename}`}
                                    disabled={restoringFileId !== null}
                                    onChange={(event) => {
                                      void restoreFile(item, event.currentTarget.files?.[0]);
                                      event.currentTarget.value = "";
                                    }}
                                  />
                                </label>
                              )}
                              {canReshare && item.storage_available && (
                                <button
                                  className="icon-button"
                                  title="Share file"
                                  aria-label={`Share ${item.filename}`}
                                  onClick={() => setSelectedShareFile(item)}
                                >
                                  <Icon name="share" size={17} />
                                </button>
                              )}
                              {isOwner && (
                                <button
                                  className="icon-button danger"
                                  title="Delete file"
                                  aria-label={`Delete ${item.filename}`}
                                  disabled={deletingFileId !== null}
                                  onClick={() => void deleteFile(item)}
                                >
                                  <Icon name="trash" size={17} />
                                </button>
                              )}
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
                )}
                <div className="file-pagination" aria-label="File pagination">
                  <button type="button" disabled={currentFilePage <= 1} onClick={() => setFilePage(Math.max(1, currentFilePage - 1))}>Previous</button>
                  <span>Page {currentFilePage} of {filePageCount}</span>
                  <button type="button" disabled={currentFilePage >= filePageCount} onClick={() => setFilePage(Math.min(filePageCount, currentFilePage + 1))}>Next</button>
                </div>
                </>
              ) : (
                <div className="empty-state"><span className="empty-icon"><Icon name="file" size={25} /></span><strong>{query ? "No matching files" : "Your workspace is ready"}</strong><p>{query ? "Try a different search term." : "Upload a file to see it here. Files are encrypted before they are stored."}</p>{!query && <label className="button button-secondary upload-empty"><Icon name="upload" size={16} /> Upload your first file<input type="file" onChange={(event) => { void uploadFile(event.target.files?.[0]); event.currentTarget.value = ""; }} /></label>}</div>
              )}
            </section>
          )}

          <footer className="page-footer"><span><Icon name="shield" size={14} /> Your files are encrypted with AES-256-GCM</span><span>Private by default</span></footer>
        </div>
      </section>

      {showFolderForm && (
        <div className="modal-backdrop" role="presentation" onMouseDown={(event) => { if (event.target === event.currentTarget) setShowFolderForm(false); }}>
          <section className="modal" role="dialog" aria-modal="true" aria-labelledby="folder-modal-title">
            <button className="modal-close" aria-label="Close dialog" onClick={() => setShowFolderForm(false)}>×</button>
            <span className="modal-icon"><Icon name="folder" size={22} /></span>
            <h2 id="folder-modal-title">Create a folder</h2>
            <p>Give your files a place to live.</p>
            <form onSubmit={createFolder}>
              <label htmlFor="folder-name">Folder name</label>
              <input id="folder-name" autoFocus maxLength={100} value={newFolderName} onChange={(event) => setNewFolderName(event.target.value)} placeholder="e.g. Project files" required />
              <div className="modal-actions"><button type="button" className="button button-secondary" onClick={() => setShowFolderForm(false)}>Cancel</button><button className="button button-primary" disabled={busy}>{busy ? "Creating..." : "Create folder"}</button></div>
            </form>
          </section>
        </div>
      )}
      {previewFile && previewUrl && (
        <div className="modal-backdrop" role="presentation" onMouseDown={(event) => {
          if (event.target === event.currentTarget) {
            URL.revokeObjectURL(previewUrl);
            setPreviewUrl("");
            setPreviewFile(null);
          }
        }}>
          <section className="modal" role="dialog" aria-modal="true" aria-labelledby="preview-title" style={{ width: "min(92vw, 1000px)" }}>
            <button className="modal-close" aria-label="Close preview" onClick={() => {
              URL.revokeObjectURL(previewUrl);
              setPreviewUrl("");
              setPreviewFile(null);
            }}>×</button>
            <h2 id="preview-title">{previewFile.filename}</h2>
            <iframe title={`Preview of ${previewFile.filename}`} src={previewUrl} style={{ width: "100%", height: "70vh", border: "1px solid #e3ebe5" }} />
          </section>
        </div>
      )}
      {selectedVersionFile && (
        <div
          className="modal-backdrop"
          role="presentation"
          onMouseDown={(event) => {
            if (event.target === event.currentTarget && !busy) {
              setSelectedVersionFile(null);
            }
          }}
        >
          <section
            className="modal"
            role="dialog"
            aria-modal="true"
            aria-labelledby="version-modal-title"
          >
            <button
              className="modal-close"
              aria-label="Close version history"
              onClick={() => setSelectedVersionFile(null)}
              disabled={busy}
            >
              ×
            </button>
            <span className="modal-icon"><Icon name="file" size={22} /></span>
            <h2 id="version-modal-title">Version history</h2>
            <p>{selectedVersionFile.filename}</p>
            {selectedVersionFile.storage_available && (
              <label className="button button-secondary upload-button">
                <Icon name="upload" size={17} /> Upload new version
                <input
                  type="file"
                  disabled={busy}
                  onChange={(event) => {
                    void uploadFileVersion(event.currentTarget.files?.[0]);
                    event.currentTarget.value = "";
                  }}
                />
              </label>
            )}
            {loadingVersions ? (
              <p>Loading versions...</p>
            ) : fileVersions.length ? (
              <div className="active-shares">
                <ul>
                  {fileVersions.map((version) => (
                    <li key={version.version_number}>
                      <span>
                        <strong>
                          Version {version.version_number}
                          {version.current ? " · Current" : ""}
                        </strong>
                        <small>
                          {version.size_bytes === null
                            ? "Unknown size"
                            : formatBytes(version.size_bytes)}
                          {" · "}
                          {formatDate(version.created_at)}
                        </small>
                      </span>
                      {!version.current && (
                        <button
                          className="text-button"
                          type="button"
                          disabled={busy}
                          onClick={() => void restoreFileVersion(version.version_number)}
                        >
                          Restore
                        </button>
                      )}
                    </li>
                  ))}
                </ul>
              </div>
            ) : (
              <p>No versions are available.</p>
            )}
          </section>
        </div>
      )}
      {selectedShareFile && user && (
        <ShareFileDialog
          fileId={selectedShareFile.file_id}
          filename={selectedShareFile.filename}
          token={token}
          loginPath={loginPath}
          isOwner={selectedShareFile.owner_id === user.id}
          canReshare={
            selectedShareFile.owner_id === user.id
            || selectedShareFile.can_reshare === true
          }
          onClose={() => setSelectedShareFile(null)}
        />
      )}
    </main>
  );
}
