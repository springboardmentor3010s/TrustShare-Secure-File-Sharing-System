
import { useState, useEffect } from "react";
import "./App.css";
import {
  buildSharePayload,
  createShareRequest,
  getOwnedSharesRequest,
  revokeShareRequest
} from "./sharingApi.js";
import {
  ROLE_OPTIONS,
  REGISTRATION_ROLES,
  buildLoginFormData,
  buildRegistrationPayload,
  verifySelectedLoginRole
} from "./authRoles.js";
import {
  acceptTeamInvitationRequest,
  createTeamInvitationRequest,
  getTeamInvitationsRequest,
  rejectTeamInvitationRequest
} from "./teamInvitationsApi.js";

const API = (
  import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000"
).replace(/\/+$/, "");

const ROLE_NAVIGATION = {
  individual: [
    { id: "overview", label: "🏠 Overview" },
    { id: "myfiles", label: "📁 My Files" },
    { id: "my-shares", label: "🔗 Shared by Me" },
    { id: "team", label: "👥 Team Workspace & Invitations" },
    { id: "recent", label: "🕒 Recent Files" },
    { id: "shared", label: "🤝 Shared With Me" },
    { id: "activity", label: "📊 Activity History" },
    { id: "reports", label: "🛡️ Security Reports" },
    { id: "suspicious", label: "🚨 Suspicious Activity" },
    { id: "analytics", label: "📈 Storage Analytics" }
  ],
  team: [
    { id: "overview", label: "🏠 Overview" },
    { id: "myfiles", label: "📁 My Files" },
    { id: "my-shares", label: "🔗 Shared by Me" },
    { id: "recent", label: "🕒 Recent Files" },
    { id: "shared", label: "🤝 Shared With Me" },
    { id: "team", label: "👥 Team Workspace & Invitations" },
    { id: "activity", label: "📊 Activity History" },
    { id: "reports", label: "🛡️ Security Reports" },
    { id: "suspicious", label: "🚨 Suspicious Activity" },
    { id: "analytics", label: "📈 Storage Analytics" }
  ],
  guest: [
    { id: "guest-home", label: "🏠 Guest Overview" },
    { id: "shared", label: "🤝 Shared With Me" },
    { id: "activity", label: "📊 Activity History" },
    { id: "reports", label: "🛡️ Security Reports" },
    { id: "suspicious", label: "🚨 Suspicious Activity" },
    { id: "analytics", label: "📈 Storage Analytics" }
  ],
  admin: [
    { id: "admin", label: "🛡️ Admin Dashboard" },
    { id: "admin-users", label: "👤 Users Management" },
    { id: "admin-audit", label: "📜 Global Audit Logs" },
    { id: "admin-security", label: "🚨 Security Monitoring" }
  ]
};

const formatDateTime = (dateValue) => {
  if (!dateValue) return "";

  const value = String(dateValue);
  const hasTimezone = /Z$|[+-]\d{2}:\d{2}$/.test(value);
  const utcValue = hasTimezone ? value : `${value}Z`;
  const date = new Date(utcValue);

  if (Number.isNaN(date.getTime())) return "";

  return date.toLocaleString("en-IN", {
    timeZone: "Asia/Kolkata",
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hour12: true
  });
};

async function getResponseError(response, fallback) {
  if (response.status === 401) {
    return "Your session has expired. Please sign in again.";
  }

  if (response.status === 403) {
    return "You are not authorized to access this feature.";
  }

  try {
    const result = await response.json();
    return result.detail || fallback;
  } catch {
    return fallback;
  }
}

function buildAdminFilterQuery(filters, offset = 0) {
  const params = new URLSearchParams({
    limit: "100",
    offset: String(offset)
  });
  for (const key of ["user_id", "action", "start_date", "end_date"]) {
    const value = filters[key]?.trim();
    if (value) params.set(key, value);
  }
  return params.toString();
}

function App() {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [token, setToken] = useState("");
  const [user, setUser] = useState(null);

  const [files, setFiles] = useState([]);
  const [sharedFiles, setSharedFiles] = useState([]);
  const [ownedShares, setOwnedShares] = useState([]);
  const [ownedSharesLoading, setOwnedSharesLoading] = useState(false);
  const [ownedSharesError, setOwnedSharesError] = useState("");
  const [revokingShareId, setRevokingShareId] = useState(null);

  const [message, setMessage] = useState("");
  const [loading, setLoading] = useState(false);
  const [search, setSearch] = useState("");
  const [filter, setFilter] = useState("All");
  const [activeSection, setActiveSection] = useState("overview");

  // Notifications
  const [notifications, setNotifications] = useState([]);
  const [showNotifications, setShowNotifications] = useState(false);
  const [notificationLoading, setNotificationLoading] = useState(false);

  // Activity and reports
  const [activities, setActivities] = useState([]);
  const [securityReports, setSecurityReports] = useState([]);
  const [reportSummary, setReportSummary] = useState(null);
  const [reportsLoading, setReportsLoading] = useState(false);

  // Storage analytics
  const [storageSummary, setStorageSummary] = useState(null);
  const [storageByType, setStorageByType] = useState([]);
  const [storageFiles, setStorageFiles] = useState([]);
  const [analyticsLoading, setAnalyticsLoading] = useState(false);

  // Role-specific dashboards
  const [adminData, setAdminData] = useState(null);
  const [adminLoading, setAdminLoading] = useState(false);
  const [adminUsers, setAdminUsers] = useState([]);
  const [adminUserTotal, setAdminUserTotal] = useState(0);
  const [adminUserOffset, setAdminUserOffset] = useState(0);
  const [adminUsersLoading, setAdminUsersLoading] = useState(false);
  const [adminUsersError, setAdminUsersError] = useState("");
  const [userRoleSelections, setUserRoleSelections] = useState({});
  const [adminRoleUpdatingId, setAdminRoleUpdatingId] = useState(null);
  const [adminAuditLogs, setAdminAuditLogs] = useState([]);
  const [adminAuditTotal, setAdminAuditTotal] = useState(0);
  const [adminAuditOffset, setAdminAuditOffset] = useState(0);
  const [adminAuditLoading, setAdminAuditLoading] = useState(false);
  const [adminAuditError, setAdminAuditError] = useState("");
  const [adminSecurity, setAdminSecurity] = useState(null);
  const [adminSecurityOffset, setAdminSecurityOffset] = useState(0);
  const [adminSecurityLoading, setAdminSecurityLoading] = useState(false);
  const [adminSecurityError, setAdminSecurityError] = useState("");
  const [adminMonitorFilters, setAdminMonitorFilters] = useState({
    user_id: "",
    action: "",
    start_date: "",
    end_date: ""
  });
  const [myTeam, setMyTeam] = useState(null);
  const [teamMembers, setTeamMembers] = useState([]);
  const [teamLoading, setTeamLoading] = useState(false);
  const [teamActionLoading, setTeamActionLoading] = useState(false);
  const [teamName, setTeamName] = useState("");
  const [teamInviteEmail, setTeamInviteEmail] = useState("");
  const [teamInvitations, setTeamInvitations] = useState([]);
  const [teamInvitationsLoading, setTeamInvitationsLoading] = useState(false);
  const [teamInvitationsError, setTeamInvitationsError] = useState("");
  const [teamInvitationActionId, setTeamInvitationActionId] = useState(null);

  // Registration
  const [isRegister, setIsRegister] = useState(false);
  const [name, setName] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [selectedRole, setSelectedRole] = useState("individual");

  // Sharing
  const [shareMessage, setShareMessage] = useState("");
  const [shareFile, setShareFile] = useState(null);
  const [recipientEmail, setRecipientEmail] = useState("");
  const [shareTarget, setShareTarget] = useState("individual");
  const [permission, setPermission] = useState("view");
  const [shareExpiry, setShareExpiry] = useState("");
  const [shareLoading, setShareLoading] = useState(false);
  const [sharedLoading, setSharedLoading] = useState(false);

  const unreadCount = notifications.filter(
    notification => !notification.is_read
  ).length;

  // Notification auto refresh
  useEffect(() => {
    if (!token) return undefined;

    const interval = window.setInterval(async () => {
      try {
        const response = await fetch(`${API}/notifications/`, {
          headers: { Authorization: `Bearer ${token}` }
        });

        if (response.ok) {
          const result = await response.json();
          setNotifications(Array.isArray(result) ? result : []);
        }
      } catch (error) {
        console.error("Notification refresh error:", error);
      }
    }, 5000);

    return () => window.clearInterval(interval);
  }, [token]);

  // Load user files
  async function loadFiles(accessToken) {
    const response = await fetch(`${API}/files`, {
      headers: { Authorization: `Bearer ${accessToken}` }
    });

    if (!response.ok) {
      throw new Error(await getResponseError(response, "Could not load files"));
    }

    const result = await response.json();
    setFiles(Array.isArray(result) ? result : []);
  }

  // Load shared files
  async function loadSharedFiles(accessToken) {
    const response = await fetch(`${API}/shared-with-me`, {
      headers: { Authorization: `Bearer ${accessToken}` }
    });

    if (!response.ok) {
      throw new Error(
        await getResponseError(response, "Could not load shared files")
      );
    }

    const result = await response.json();
    setSharedFiles(Array.isArray(result) ? result : []);
  }

  async function loadOwnedShares(accessToken) {
    setOwnedSharesLoading(true);
    setOwnedSharesError("");

    try {
      const response = await getOwnedSharesRequest(API, accessToken);

      if (!response.ok) {
        throw new Error(
          await getResponseError(response, "Could not load your shared files")
        );
      }

      const result = await response.json();
      setOwnedShares(Array.isArray(result) ? result : []);
    } catch (error) {
      setOwnedSharesError(
        error.message || "Could not load your shared files."
      );
      throw error;
    } finally {
      setOwnedSharesLoading(false);
    }
  }

  // Load notifications
  async function loadNotifications(accessToken) {
    if (!accessToken) return;

    setNotificationLoading(true);

    try {
      const response = await fetch(`${API}/notifications/`, {
        headers: { Authorization: `Bearer ${accessToken}` }
      });

      if (!response.ok) throw new Error("Could not load notifications");

      const result = await response.json();
      setNotifications(Array.isArray(result) ? result : []);
    } catch (error) {
      console.error("Notification error:", error);
      setMessage(error.message || "Could not load notifications.");
    } finally {
      setNotificationLoading(false);
    }
  }

  // Load reports
  async function loadReports(accessToken) {
    if (!accessToken) return;

    setReportsLoading(true);

    try {
      const headers = {
        Authorization: `Bearer ${accessToken}`
      };

      const [
        activityResponse,
        securityResponse,
        summaryResponse
      ] = await Promise.all([
        fetch(`${API}/reports/file-activity`, { headers }),
        fetch(`${API}/reports/security`, { headers }),
        fetch(`${API}/reports/summary`, { headers })
      ]);

      if (
        !activityResponse.ok ||
        !securityResponse.ok ||
        !summaryResponse.ok
      ) {
        throw new Error("Could not load reports. Please check the reports API.");
      }

      const [activityData, securityData, summaryData] =
        await Promise.all([
          activityResponse.json(),
          securityResponse.json(),
          summaryResponse.json()
        ]);

      setActivities(Array.isArray(activityData) ? activityData : []);
      setSecurityReports(Array.isArray(securityData) ? securityData : []);
      setReportSummary(summaryData || null);

    } catch (error) {
      console.error("Reports error:", error);
      setMessage(error.message);
    } finally {
      setReportsLoading(false);
    }
  }

  // Load storage analytics
  async function loadStorageAnalytics(accessToken) {
    if (!accessToken) return;

    setAnalyticsLoading(true);

    try {
      const headers = {
        Authorization: `Bearer ${accessToken}`
      };

      const [
        summaryResponse,
        typeResponse,
        filesResponse
      ] = await Promise.all([
        fetch(`${API}/storage-analytics/summary`, { headers }),
        fetch(`${API}/storage-analytics/by-type`, { headers }),
        fetch(`${API}/storage-analytics/files`, { headers })
      ]);

      if (
        !summaryResponse.ok ||
        !typeResponse.ok ||
        !filesResponse.ok
      ) {
        throw new Error(
          "Could not load storage analytics. Please check the storage analytics API."
        );
      }

      const [summaryData, typeData, filesData] =
        await Promise.all([
          summaryResponse.json(),
          typeResponse.json(),
          filesResponse.json()
        ]);

      setStorageSummary(summaryData || null);
      setStorageByType(Array.isArray(typeData) ? typeData : []);
      setStorageFiles(Array.isArray(filesData) ? filesData : []);

    } catch (error) {
      console.error("Storage analytics error:", error);
      setMessage(error.message);
    } finally {
      setAnalyticsLoading(false);
    }
  }

  async function loadAdminDashboard(accessToken) {
    setAdminLoading(true);

    try {
      const headers = { Authorization: `Bearer ${accessToken}` };
      const responses = await Promise.all([
        fetch(`${API}/admin`, { headers }),
        fetch(`${API}/admin/files`, { headers }),
        fetch(`${API}/admin/shares`, { headers }),
        fetch(`${API}/teams/admin/all`, { headers })
      ]);

      const failedResponse = responses.find(response => !response.ok);
      if (failedResponse) {
        throw new Error(
          await getResponseError(
            failedResponse,
            "Could not load admin dashboard"
          )
        );
      }

      const [adminInfo, fileData, shares, teams] = await Promise.all(
        responses.map(response => response.json())
      );

      if (adminInfo.role !== "admin") {
        throw new Error("Your account is not authorized for the admin dashboard.");
      }

      setAdminData({
        files: Array.isArray(fileData.files) ? fileData.files : [],
        shares: Array.isArray(shares) ? shares : [],
        teams: Array.isArray(teams) ? teams : []
      });
    } catch (error) {
      setMessage(error.message || "Could not load admin dashboard.");
    } finally {
      setAdminLoading(false);
    }
  }

  async function loadAdminUsers(accessToken, offset = 0) {
    setAdminUsersLoading(true);
    setAdminUsersError("");

    try {
      const response = await fetch(
        `${API}/admin/users?limit=100&offset=${offset}`,
        {
        headers: { Authorization: `Bearer ${accessToken}` }
        }
      );
      if (!response.ok) {
        throw new Error(
          await getResponseError(response, "Could not load registered users")
        );
      }

      const result = await response.json();
      setAdminUsers(Array.isArray(result.users) ? result.users : []);
      setAdminUserTotal(Number(result.total_users) || 0);
      setAdminUserOffset(Number(result.offset) || 0);
      setUserRoleSelections({});
    } catch (error) {
      setAdminUsersError(error.message || "Could not load registered users.");
    } finally {
      setAdminUsersLoading(false);
    }
  }

  async function loadAdminAuditLogs(
    accessToken,
    filters = adminMonitorFilters,
    offset = 0
  ) {
    setAdminAuditLoading(true);
    setAdminAuditError("");

    try {
      const query = buildAdminFilterQuery(filters, offset);
      const response = await fetch(`${API}/admin/audit-logs?${query}`, {
        headers: { Authorization: `Bearer ${accessToken}` }
      });
      if (!response.ok) {
        throw new Error(
          await getResponseError(response, "Could not load global audit logs")
        );
      }

      const result = await response.json();
      setAdminAuditLogs(Array.isArray(result.logs) ? result.logs : []);
      setAdminAuditTotal(Number(result.total) || 0);
      setAdminAuditOffset(Number(result.offset) || 0);
    } catch (error) {
      setAdminAuditError(error.message || "Could not load global audit logs.");
    } finally {
      setAdminAuditLoading(false);
    }
  }

  async function loadAdminSecurity(
    accessToken,
    filters = adminMonitorFilters,
    offset = 0
  ) {
    setAdminSecurityLoading(true);
    setAdminSecurityError("");

    try {
      const query = buildAdminFilterQuery(filters, offset);
      const response = await fetch(`${API}/admin/security-alerts?${query}`, {
        headers: { Authorization: `Bearer ${accessToken}` }
      });
      if (!response.ok) {
        throw new Error(
          await getResponseError(response, "Could not load security monitoring")
        );
      }

      const result = await response.json();
      setAdminSecurity({
        alerts: Array.isArray(result.alerts) ? result.alerts : [],
        events: Array.isArray(result.events) ? result.events : [],
        notifications: Array.isArray(result.notifications)
          ? result.notifications
          : []
      });
      setAdminSecurityOffset(offset);
    } catch (error) {
      setAdminSecurityError(error.message || "Could not load security monitoring.");
    } finally {
      setAdminSecurityLoading(false);
    }
  }

  async function loadTeamDashboard(accessToken) {
    setTeamLoading(true);

    try {
      const headers = { Authorization: `Bearer ${accessToken}` };
      const response = await fetch(`${API}/teams/my-team`, { headers });
      if (!response.ok) {
        throw new Error(
          await getResponseError(response, "Could not load your team")
        );
      }

      const teamData = await response.json();
      if (!teamData.id) {
        setMyTeam(null);
        setTeamMembers([]);
        return;
      }

      const membersResponse = await fetch(
        `${API}/teams/${teamData.id}/members`,
        { headers }
      );
      if (!membersResponse.ok) {
        throw new Error(
          await getResponseError(
            membersResponse,
            "Could not load team members"
          )
        );
      }

      const members = await membersResponse.json();
      setMyTeam(teamData);
      setTeamMembers(Array.isArray(members) ? members : []);
    } catch (error) {
      setMessage(error.message || "Could not load your team.");
    } finally {
      setTeamLoading(false);
    }
  }

  async function loadTeamInvitations(accessToken) {
    setTeamInvitationsLoading(true);
    setTeamInvitationsError("");

    try {
      const response = await getTeamInvitationsRequest(API, accessToken);
      if (!response.ok) {
        throw new Error(
          await getResponseError(response, "Could not load team invitations")
        );
      }

      const result = await response.json();
      setTeamInvitations(Array.isArray(result) ? result : []);
    } catch (error) {
      setTeamInvitationsError(
        error.message || "Could not load team invitations."
      );
    } finally {
      setTeamInvitationsLoading(false);
    }
  }

  async function refreshTeamWorkspace() {
    const results = await Promise.allSettled([
      loadTeamDashboard(token),
      loadTeamInvitations(token)
    ]);
    const failed = results.find(result => result.status === "rejected");
    if (failed) {
      setMessage(
        failed.reason.message || "Could not refresh team invitations."
      );
    }
  }

  // Toggle notifications
  function toggleNotifications() {
    const shouldOpen = !showNotifications;
    setShowNotifications(shouldOpen);

    if (shouldOpen) {
      loadNotifications(token);
    }
  }

  // Mark one notification as read
  async function markNotificationRead(notificationId) {
    try {
      const response = await fetch(
        `${API}/notifications/${notificationId}/read`,
        {
          method: "PATCH",
          headers: { Authorization: `Bearer ${token}` }
        }
      );

      if (!response.ok) {
        throw new Error("Could not mark notification as read");
      }

      await loadNotifications(token);
    } catch (error) {
      setMessage(error.message);
    }
  }

  // Mark all notifications as read
  async function markAllNotificationsRead() {
    try {
      const response = await fetch(`${API}/notifications/read-all`, {
        method: "PATCH",
        headers: { Authorization: `Bearer ${token}` }
      });

      if (!response.ok) {
        throw new Error("Could not mark all notifications as read");
      }

      await loadNotifications(token);
    } catch (error) {
      setMessage(error.message);
    }
  }

  // Refresh shared files
  async function refreshSharedFiles(showConfirmation = false) {
    if (!token) return;

    setSharedLoading(true);

    try {
      await loadSharedFiles(token);

      if (showConfirmation) {
        setMessage("Shared files list updated successfully.");
      }
    } catch (error) {
      setMessage(error.message || "Could not refresh shared files.");
    } finally {
      setSharedLoading(false);
    }
  }

  async function refreshOwnedShares(showConfirmation = false) {
    if (!token) return;

    try {
      await loadOwnedShares(token);
      if (showConfirmation) {
        setMessage("Your shared files list was refreshed.");
      }
    } catch (error) {
      setOwnedSharesError(
        error.message || "Could not load your shared files."
      );
    }
  }

  async function createTeam(event) {
    event.preventDefault();
    setTeamActionLoading(true);
    setMessage("");

    try {
      const response = await fetch(`${API}/teams/create`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`
        },
        body: JSON.stringify({ name: teamName.trim() })
      });

      if (!response.ok) {
        throw new Error(
          await getResponseError(response, "Could not create organization")
        );
      }

      setTeamName("");
      setMessage("Organization created successfully.");
      await loadTeamDashboard(token);
    } catch (error) {
      setMessage(error.message || "Could not create organization.");
    } finally {
      setTeamActionLoading(false);
    }
  }

  async function inviteTeamMember(event) {
    event.preventDefault();
    if (!myTeam) return;

    setTeamActionLoading(true);
    setMessage("");

    try {
      const response = await createTeamInvitationRequest(
        API,
        token,
        myTeam.id,
        teamInviteEmail
      );

      if (!response.ok) {
        throw new Error(
          await getResponseError(response, "Could not invite team member")
        );
      }

      const result = await response.json();
      setTeamInviteEmail("");
      setMessage(result.message);
    } catch (error) {
      setMessage(error.message || "Could not invite team member.");
    } finally {
      setTeamActionLoading(false);
    }
  }

  async function acceptTeamInvitation(invitation) {
    setTeamInvitationActionId(invitation.invitation_id);
    setMessage("");

    try {
      const response = await acceptTeamInvitationRequest(
        API,
        token,
        invitation.invitation_id
      );

      if (!response.ok) {
        throw new Error(
          await getResponseError(response, "Could not accept invitation")
        );
      }

      setMessage("You joined the organization successfully.");
      await Promise.all([
        loadTeamDashboard(token),
        loadTeamInvitations(token)
      ]);
    } catch (error) {
      setMessage(error.message || "Could not accept invitation.");
    } finally {
      setTeamInvitationActionId(null);
    }
  }

  async function rejectTeamInvitation(invitation) {
    if (!window.confirm(
      `Decline the invitation to join "${invitation.team_name}"?`
    )) {
      return;
    }

    setTeamInvitationActionId(invitation.invitation_id);
    setMessage("");

    try {
      const response = await rejectTeamInvitationRequest(
        API,
        token,
        invitation.invitation_id
      );

      if (!response.ok) {
        throw new Error(
          await getResponseError(response, "Could not decline invitation")
        );
      }

      setMessage("Invitation declined.");
      await loadTeamInvitations(token);
    } catch (error) {
      setMessage(error.message || "Could not decline invitation.");
    } finally {
      setTeamInvitationActionId(null);
    }
  }

  async function revokeAdminShare(shareId) {
    if (!window.confirm("Revoke this file share?")) return;

    try {
      const response = await fetch(`${API}/shares/${shareId}`, {
        method: "DELETE",
        headers: { Authorization: `Bearer ${token}` }
      });

      if (!response.ok) {
        throw new Error(
          await getResponseError(response, "Could not revoke file share")
        );
      }

      setMessage("File share revoked successfully.");
      await loadAdminDashboard(token);
    } catch (error) {
      setMessage(error.message || "Could not revoke file share.");
    }
  }

  async function revokeOwnedShare(share) {
    if (!["individual", "team"].includes(user?.role)) {
      setMessage("Only Individual and Team users can revoke their shares.");
      return;
    }

    if (!window.confirm(
      `Revoke access to "${share.original_filename}" for ${share.recipient_email}?`
    )) {
      return;
    }

    setRevokingShareId(share.share_id);
    setOwnedSharesError("");
    setMessage("");

    try {
      const response = await revokeShareRequest(
        API,
        token,
        share.share_id
      );

      if (!response.ok) {
        throw new Error(
          await getResponseError(response, "Could not revoke file share")
        );
      }

      setMessage("File share revoked successfully.");
      try {
        await loadOwnedShares(token);
      } catch (error) {
        setOwnedSharesError(
          `Share revoked, but the list could not be refreshed: ${
            error.message || "Please refresh and try again."
          }`
        );
      }
    } catch (error) {
      setMessage(error.message || "Could not revoke file share.");
    } finally {
      setRevokingShareId(null);
    }
  }

  async function changeUserRole(account, nextRole) {
    if (account.role === nextRole) return;

    const confirmed = window.confirm(
      `Change ${account.name}'s role from ${account.role} to ${nextRole}?`
    );
    if (!confirmed) return;

    setMessage("");
    setAdminRoleUpdatingId(account.id);
    try {
      const response = await fetch(
        `${API}/admin/users/${account.id}/role`,
        {
          method: "PATCH",
          headers: {
            "Content-Type": "application/json",
            Authorization: `Bearer ${token}`
          },
          body: JSON.stringify({ role: nextRole })
        }
      );

      if (!response.ok) {
        throw new Error(
          await getResponseError(response, "Could not update user role")
        );
      }

      setMessage(`Role updated for ${account.email}.`);

      if (Number(account.id) === Number(user.id) && nextRole !== "admin") {
        logout();
        setMessage("Your role changed. Please sign in again.");
        return;
      }

      await loadAdminUsers(token, adminUserOffset);
    } catch (error) {
      setMessage(error.message || "Could not update user role.");
    } finally {
      setAdminRoleUpdatingId(null);
    }
  }

  // Login
  async function login(event) {
    event.preventDefault();

    setLoading(true);
    setMessage("");
    setShareMessage("");

    try {
      const formData = buildLoginFormData(email, password);

      const response = await fetch(`${API}/login`, {
        method: "POST",
        headers: {
          "Content-Type": "application/x-www-form-urlencoded"
        },
        body: formData
      });

      const result = await response.json();

      if (!response.ok) {
        throw new Error(result.detail || "Login failed");
      }

      const accessToken = result.access_token;

      const userResponse = await fetch(`${API}/me`, {
        headers: {
          Authorization: `Bearer ${accessToken}`
        }
      });

      if (!userResponse.ok) {
        throw new Error("Could not verify user");
      }

      const userData = await userResponse.json();
      const verifiedRole = verifySelectedLoginRole(
        selectedRole,
        userData.role
      );
      if (!Object.prototype.hasOwnProperty.call(ROLE_NAVIGATION, verifiedRole)) {
        throw new Error(
          "Your account has an unsupported role. Please contact an administrator."
        );
      }
      const authenticatedUser = { ...userData, role: verifiedRole };

      setToken(accessToken);
      setUser(authenticatedUser);
      setPassword("");
      setActiveSection(
        verifiedRole === "admin"
          ? "admin"
          : verifiedRole === "guest"
            ? "guest-home"
            : "overview"
      );
      setMessage("Welcome to TrustShare!");

      const loaders = [];
      if (verifiedRole === "individual" || verifiedRole === "team") {
        loaders.push(loadFiles(accessToken));
        loaders.push(loadOwnedShares(accessToken));
      }
      if (
        verifiedRole === "individual" ||
        verifiedRole === "team" ||
        verifiedRole === "guest"
      ) {
        loaders.push(loadSharedFiles(accessToken));
      }
      if (verifiedRole === "team" || verifiedRole === "individual") {
        loaders.push(loadTeamDashboard(accessToken));
        loaders.push(loadTeamInvitations(accessToken));
      }
      if (verifiedRole === "admin") {
        loaders.push(loadAdminDashboard(accessToken));
      }
      loaders.push(loadNotifications(accessToken));
      if (verifiedRole !== "admin") {
        loaders.push(loadReports(accessToken));
        loaders.push(loadStorageAnalytics(accessToken));
      }

      const loadResults = await Promise.allSettled(loaders);
      const failedLoad = loadResults.find(
        result => result.status === "rejected"
      );
      if (failedLoad) {
        setMessage(
          `Signed in, but dashboard data could not be loaded: ${failedLoad.reason?.message || "Please retry."}`
        );
      }

    } catch (error) {
      setMessage(error.message);
    } finally {
      setLoading(false);
    }
  }

  // Register
  async function register(event) {
    event.preventDefault();

    if (password.length < 8) {
      setMessage("Password must contain at least 8 characters");
      return;
    }

    if (password !== confirmPassword) {
      setMessage("Passwords do not match");
      return;
    }

    if (!name.trim()) {
      setMessage("Please enter your full name");
      return;
    }

    setLoading(true);
    setMessage("");

    try {
      const registrationPayload = buildRegistrationPayload({
        name,
        email,
        password,
        role: selectedRole
      });
      const response = await fetch(`${API}/register`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json"
        },
        body: JSON.stringify(registrationPayload)
      });

      const result = await response.json();

      if (!response.ok) {
        throw new Error(result.detail || "Registration failed");
      }

      setMessage("Account created successfully! Please login.");
      setIsRegister(false);
      setName("");
      setPassword("");
      setConfirmPassword("");

    } catch (error) {
      setMessage(error.message);
    } finally {
      setLoading(false);
    }
  }

  // Upload file
  async function uploadFile(event) {
    const selectedFile = event.target.files[0];

    if (!selectedFile) return;

    if (selectedFile.size > 5 * 1024 * 1024) {
      setMessage("File size must be under 5 MB");
      event.target.value = "";
      return;
    }

    const formData = new FormData();
    formData.append("file", selectedFile);

    setLoading(true);
    setMessage("");

    try {
      const response = await fetch(`${API}/upload`, {
        method: "POST",
        headers: {
          Authorization: `Bearer ${token}`
        },
        body: formData
      });

      const result = await response.json();

      if (!response.ok) {
        throw new Error(result.detail || "Upload failed");
      }

      await loadFiles(token);
      await loadReports(token);
      await loadStorageAnalytics(token);

      setMessage("File uploaded successfully!");

    } catch (error) {
      setMessage(error.message);
    } finally {
      setLoading(false);
      event.target.value = "";
    }
  }

  // Download owned file
  async function downloadFile(file) {
    try {
      const response = await fetch(
        `${API}/files/${file.id}/download`,
        {
          headers: {
            Authorization: `Bearer ${token}`
          }
        }
      );

      if (!response.ok) {
        throw new Error("Download failed");
      }

      const blob = await response.blob();
      const url = window.URL.createObjectURL(blob);
      const link = document.createElement("a");

      link.href = url;
      link.download = file.original_filename;

      document.body.appendChild(link);
      link.click();
      link.remove();

      window.setTimeout(() => {
        window.URL.revokeObjectURL(url);
      }, 60000);

      await loadReports(token);
      setMessage("File downloaded successfully!");

    } catch (error) {
      setMessage(error.message);
    }
  }

  // Open share window
  function openShareWindow(file) {
    if (!["individual", "team"].includes(user?.role)) {
      setMessage("Only Individual and Team users can share files.");
      return;
    }

    setShareFile(file);
    setRecipientEmail("");
    setShareTarget("individual");
    setPermission("view");
    setShareExpiry("");
    setShareMessage("");
    setMessage("");
  }

  // Share file
  async function shareFileWithUser(event) {
    event.preventDefault();

    if (!["individual", "team"].includes(user?.role)) {
      setShareMessage("Only Individual and Team users can share files.");
      return;
    }

    if (!shareFile) return;

    const shareWithTeam = shareTarget === "team";
    const canShareWithTeam = Boolean(
      user?.role === "team" &&
      myTeam &&
      Number(myTeam.owner_id) === Number(user.id)
    );
    if (shareWithTeam && !canShareWithTeam) {
      setShareMessage(
        "Only the organization owner can share a file with the entire team."
      );
      return;
    }

    let payload;
    try {
      payload = buildSharePayload({
        fileId: shareFile.id,
        recipientEmail,
        permission,
        expiresAt: shareExpiry,
        shareWithTeam
      });
    } catch (error) {
      setShareMessage(`❌ ${error.message}`);
      return;
    }

    setShareLoading(true);
    setShareMessage("");

    try {
      const response = await createShareRequest(API, token, payload);

      if (!response.ok) {
        throw new Error(
          await getResponseError(response, `File sharing failed (${response.status})`)
        );
      }

      const result = await response.json();
      const successMessage = shareWithTeam
        ? result.team_member_count
          ? `✅ Team access applied to ${result.team_member_count} member${
              result.team_member_count === 1 ? "" : "s"
            }: ${result.shared_count} new; ${
              result.already_shared_count
            } already had access.${
              result.updated_count
                ? ` Updated permission/expiry for ${result.updated_count}.`
                : ""
            }`
          : "✅ No other active team members need access."
        : `✅ File shared successfully with ${payload.recipient_email}.`;
      setShareMessage(successMessage);
      try {
        await loadOwnedShares(token);
      } catch (error) {
        setOwnedSharesError(
          `The file was shared, but the list could not be refreshed: ${
            error.message || "Please refresh the list."
          }`
        );
        setShareMessage(`${successMessage} Refresh Shared by Me to update the list.`);
      }
      await loadReports(token);
    } catch (error) {
      setShareMessage(`❌ ${error.message}`);
    } finally {
      setShareLoading(false);
    }
  }

  // Access shared file
  async function accessSharedFile(file) {
    const viewWindow =
      file.permission === "view"
        ? window.open("about:blank", "_blank")
        : null;

    try {
      const response = await fetch(
        `${API}/shares/${file.share_id}/access`,
        {
          headers: {
            Authorization: `Bearer ${token}`
          }
        }
      );

      if (!response.ok) {
        const result = await response.json().catch(() => ({}));
        throw new Error(result.detail || "Unable to access shared file");
      }

      const blob = await response.blob();
      const url = window.URL.createObjectURL(blob);

      if (file.permission === "view") {
        if (viewWindow) {
          viewWindow.location.href = url;
        } else {
          window.open(url, "_blank");
          setMessage("Allow pop-ups to view this file.");
        }

        setMessage("Shared file opened successfully!");

      } else if (file.permission === "download") {
        if (viewWindow) viewWindow.close();

        const link = document.createElement("a");
        link.href = url;
        link.download = file.original_filename;

        document.body.appendChild(link);
        link.click();
        link.remove();

        setMessage("Shared file downloaded successfully!");
      }

      window.setTimeout(() => {
        window.URL.revokeObjectURL(url);
      }, 60000);

      await loadReports(token);

    } catch (error) {
      if (viewWindow && !viewWindow.closed) {
        viewWindow.close();
      }

      setMessage(error.message);
    }
  }

  // Delete file
  async function deleteFile(fileId) {
    if (!window.confirm("Are you sure you want to delete this file?")) {
      return;
    }

    try {
      const response = await fetch(`${API}/files/${fileId}`, {
        method: "DELETE",
        headers: {
          Authorization: `Bearer ${token}`
        }
      });

      const result = await response.json();

      if (!response.ok) {
        throw new Error(result.detail || "Delete failed");
      }

      await loadFiles(token);
      await loadReports(token);
      await loadStorageAnalytics(token);

      setMessage("File deleted successfully!");

    } catch (error) {
      setMessage(error.message);
    }
  }

  // Logout
  function logout() {
    setToken("");
    setUser(null);
    setFiles([]);
    setSharedFiles([]);
    setOwnedShares([]);
    setOwnedSharesError("");
    setOwnedSharesLoading(false);
    setRevokingShareId(null);
    setNotifications([]);
    setActivities([]);
    setSecurityReports([]);
    setReportSummary(null);
    setStorageSummary(null);
    setStorageByType([]);
    setStorageFiles([]);
    setAdminData(null);
    setAdminUsers([]);
    setAdminUserTotal(0);
    setAdminUserOffset(0);
    setAdminUsersError("");
    setUserRoleSelections({});
    setAdminRoleUpdatingId(null);
    setAdminAuditLogs([]);
    setAdminAuditTotal(0);
    setAdminAuditOffset(0);
    setAdminAuditError("");
    setAdminSecurity(null);
    setAdminSecurityOffset(0);
    setAdminSecurityError("");
    setMyTeam(null);
    setTeamMembers([]);
    setTeamName("");
    setTeamInviteEmail("");
    setTeamInvitations([]);
    setTeamInvitationsLoading(false);
    setTeamInvitationsError("");
    setTeamInvitationActionId(null);
    setShowNotifications(false);
    setEmail("");
    setPassword("");
    setSearch("");
    setFilter("All");
    setShareFile(null);
    setRecipientEmail("");
    setShareTarget("individual");
    setPermission("view");
    setShareExpiry("");
    setShareMessage("");
    setActiveSection("overview");
    setMessage("You have logged out.");
  }

  // Format file size
  function formatSize(bytes = 0) {
    const size = Number(bytes) || 0;

    if (size < 1024) return `${size} B`;
    if (size < 1024 * 1024) {
      return `${(size / 1024).toFixed(1)} KB`;
    }

    return `${(size / (1024 * 1024)).toFixed(2)} MB`;
  }

  // File icon
  function fileIcon(filename = "") {
    const ext = filename.split(".").pop().toLowerCase();

    if (ext === "pdf") return "📕";
    if (["png", "jpg", "jpeg"].includes(ext)) return "🖼️";

    return "📄";
  }

  // Dashboard statistics
  const totalSize = files.reduce(
    (sum, file) => sum + (Number(file.file_size) || 0),
    0
  );

  const pdfCount = files.filter(
    file => (file.original_filename || "")
      .toLowerCase()
      .endsWith(".pdf")
  ).length;

  const imageCount = files.filter(
    file => /\.(png|jpg|jpeg)$/i.test(file.original_filename || "")
  ).length;

  // Search and filter
  const filteredFiles = files.filter(file => {
    const fileName = (file.original_filename || "").toLowerCase();
    const matchesSearch = fileName.includes(search.toLowerCase());
    const isPdf = fileName.endsWith(".pdf");
    const isImage = /\.(png|jpg|jpeg)$/i.test(fileName);

    const matchesFilter =
      filter === "All" ||
      (filter === "PDF" && isPdf) ||
      (filter === "Images" && isImage);

    return matchesSearch && matchesFilter;
  });

  // Suspicious activity detection
  const suspiciousActivities = securityReports.filter(report => {
    const action = (report.action || "").toLowerCase();
    const details = (report.details || "").toLowerCase();
    const status = (report.status || "").toLowerCase();

    return (
      ["failed", "blocked", "denied"].includes(status) ||
      action.includes("unauthorized") ||
      action.includes("suspicious") ||
      action.includes("failed") ||
      details.includes("unauthorized") ||
      details.includes("suspicious") ||
      details.includes("repeated failed")
    );
  });

  const navigationItems = ROLE_NAVIGATION[user?.role] || [];

  // Navigation helper
  function navigateTo(section) {
    if (!navigationItems.some(item => item.id === section)) {
      setMessage("You are not authorized to access this section.");
      return;
    }

    const targetSection = section === "recent" ? "myfiles" : section;
    setActiveSection(targetSection);
    setShowNotifications(false);
    setMessage("");
    if (targetSection === "admin-users") loadAdminUsers(token);
    if (targetSection === "admin-audit") loadAdminAuditLogs(token);
    if (targetSection === "admin-security") loadAdminSecurity(token);
  }

  // Login and registration screen
  if (!token) {
    const availableRoles = isRegister ? REGISTRATION_ROLES : ROLE_OPTIONS;
    const selectedRoleOption = ROLE_OPTIONS.find(
      role => role.value === selectedRole
    );

    return (
      <div className="trustshare-page">
        <div className="trustshare-card">
          <div className="logo">
            <span className="logo-icon">🔐</span>
            <h1>TrustShare</h1>
          </div>

          <p className="subtitle">Secure File Sharing Platform</p>

          <div className="welcome">
            <h2>{isRegister ? "Create Your Account" : "Welcome Back!"}</h2>
            <p>
              {isRegister
                ? "Join TrustShare and keep your files secure."
                : "Sign in to access your secure file-sharing workspace."}
            </p>
          </div>

          <div className="auth-tabs">
            <button
              type="button"
              className={!isRegister ? "auth-tab active" : "auth-tab"}
              disabled={loading}
              onClick={() => {
                setIsRegister(false);
                setMessage("");
              }}
            >
              Login
            </button>

            <button
              type="button"
              className={isRegister ? "auth-tab active" : "auth-tab"}
              disabled={loading}
              onClick={() => {
                setIsRegister(true);
                if (selectedRole === "admin") {
                  setSelectedRole("individual");
                }
                setMessage("");
              }}
            >
              Register
            </button>
          </div>

          <fieldset className="role-picker" disabled={loading}>
            <legend>{isRegister ? "Choose your account type" : "Sign in as"}</legend>
            <div className="role-choice-grid">
              {availableRoles.map(role => (
                <button
                  key={role.value}
                  type="button"
                  className={`role-choice ${
                    selectedRole === role.value ? "selected" : ""
                  }`}
                  aria-pressed={selectedRole === role.value}
                  onClick={() => {
                    setSelectedRole(role.value);
                    setMessage("");
                  }}
                >
                  <span className="role-choice-icon" aria-hidden="true">
                    {role.icon}
                  </span>
                  <span className="role-choice-copy">
                    <strong>{role.label}</strong>
                    <small>{role.description}</small>
                  </span>
                </button>
              ))}
            </div>
          </fieldset>
          <p className="selected-role-summary">
            Selected role: <strong>{selectedRoleOption?.label}</strong>
          </p>
          <p className="role-picker-note">
            {isRegister
              ? "Admin accounts can only be assigned by an existing administrator."
              : "Your selection only checks your account type. It never grants or changes permissions."}
          </p>

          <form onSubmit={isRegister ? register : login}>
            {isRegister && (
              <div className="form-group">
                <label>Full Name</label>
                <input
                  type="text"
                  placeholder="Enter your full name"
                  value={name}
                  onChange={event => setName(event.target.value)}
                  maxLength={100}
                  required
                />
              </div>
            )}

            <div className="form-group">
              <label>Email Address</label>
              <input
                type="email"
                placeholder="Enter your email"
                value={email}
                onChange={event => setEmail(event.target.value)}
                required
              />
            </div>

            <div className="form-group">
              <label>Password</label>
              <input
                type="password"
                placeholder="Enter your password"
                value={password}
                onChange={event => setPassword(event.target.value)}
                minLength={8}
                required
              />
            </div>

            {isRegister && (
              <div className="form-group">
                <label>Confirm Password</label>
                <input
                  type="password"
                  placeholder="Confirm your password"
                  value={confirmPassword}
                  onChange={event => setConfirmPassword(event.target.value)}
                  minLength={8}
                  required
                />
              </div>
            )}

            <button
              type="submit"
              className="connect-button"
              disabled={loading}
            >
              {loading
                ? "Please wait..."
                : isRegister
                  ? "Create Account"
                  : "Login"}
            </button>
          </form>

          {message && (
            <div className="connection-status">{message}</div>
          )}

          <p className="footer">
            {isRegister
              ? "Already have an account? Click Login above."
              : "New to TrustShare? Click Register above."}
          </p>

          <p className="footer">
            Your files. Your privacy. Your control.
          </p>
        </div>
      </div>
    );
  }

  // Main dashboard
  return (
    <div className="dashboard-page">

      {/* SIDEBAR */}
      <aside className="sidebar">

        <div className="sidebar-logo">
          🔐 <span>TrustShare</span>
        </div>

        <p className="side-heading">
          {user?.role === "admin" ? "ADMINISTRATION" : "WORKSPACE"}
        </p>

        <nav aria-label={`${user?.role || "user"} navigation`}>
          {navigationItems.map(item => (
            <a
              key={item.id}
              href={`#${item.id}`}
              className={`side-link ${
                activeSection === item.id ||
                (item.id === "recent" && activeSection === "myfiles")
                  ? "active"
                  : ""
              }`}
              onClick={event => {
                event.preventDefault();
                navigateTo(item.id);
                if (item.id === "shared") refreshSharedFiles(false);
                if (item.id === "my-shares") refreshOwnedShares(false);
                if (item.id === "admin") loadAdminDashboard(token);
                if (item.id === "team") refreshTeamWorkspace();
              }}
            >
              {item.id === "shared"
                ? `${item.label} (${sharedFiles.length})`
                : item.id === "my-shares"
                  ? `${item.label} (${ownedShares.length})`
                  : item.id === "team"
                    ? `${item.label} (${teamInvitations.length})`
                    : item.label}
            </a>
          ))}
        </nav>

        <div className="sidebar-bottom">
          <div className="secure-box">
            <span>🛡️</span>
            <strong>Your files are secure</strong>
            <small>Private file access enabled</small>
          </div>

          <button className="sidebar-logout" onClick={logout}>
            ↪ Logout
          </button>
        </div>

      </aside>

      {/* MAIN DASHBOARD */}
      <main className="main-dashboard">

        {/* TOPBAR */}
        <header className="topbar">
          <div>
            <h3>
              {user?.role === "admin"
                ? "Admin Workspace"
                : user?.role === "team"
                  ? "Team Workspace"
                  : user?.role === "guest"
                    ? "Shared Workspace"
                    : "My Workspace"}
            </h3>
            <p>Welcome back, {user?.name} 👋</p>
          </div>

          <div
            style={{
              display: "flex",
              alignItems: "center",
              gap: "18px"
            }}
          >
            <button
              type="button"
              onClick={toggleNotifications}
              aria-label="Toggle notifications"
              title="Notifications"
              style={{
                position: "relative",
                background: "#f0efff",
                color: "#5145a5",
                border: "1px solid #dedbff",
                borderRadius: "12px",
                padding: "10px 15px",
                fontSize: "22px",
                cursor: "pointer",
                zIndex: 10
              }}
            >
              🔔

              {unreadCount > 0 && (
                <span
                  style={{
                    position: "absolute",
                    top: "5px",
                    right: "7px",
                    width: "11px",
                    height: "11px",
                    background: "#ff3030",
                    borderRadius: "50%",
                    border: "2px solid #ffffff"
                  }}
                />
              )}
            </button>

            <div className="profile">
              <span>👤</span>
              <div>
                <strong>{user?.name}</strong>
                <small>{user?.role}</small>
              </div>
            </div>
          </div>
        </header>

        {/* GLOBAL MESSAGE */}
        {message && (
          <div className="dashboard-message">
            {message}
          </div>
        )}

        {/* NOTIFICATIONS - AVAILABLE FROM EVERY SECTION */}
        {showNotifications && (
          <section
            className="files-panel"
            style={{
              marginBottom: "22px",
              background: "#eeecfa",
              border: "1px solid #d8d3f0",
              borderRadius: "16px",
              padding: "22px",
              color: "#242044"
            }}
          >
            <div
              style={{
                display: "flex",
                justifyContent: "space-between",
                alignItems: "center",
                gap: "15px",
                flexWrap: "wrap",
                marginBottom: "20px"
              }}
            >
              <div>
                <h2 style={{ color: "#29234f", fontSize: "22px" }}>
                  🔔 Notifications
                </h2>

                <p style={{ color: "#5c567c" }}>
                  You have {unreadCount} unread notifications.
                </p>
              </div>

              <div style={{ display: "flex", gap: "9px", flexWrap: "wrap" }}>
                <button
                  type="button"
                  onClick={() => loadNotifications(token)}
                  disabled={notificationLoading}
                >
                  {notificationLoading ? "Loading..." : "↻ Refresh"}
                </button>

                <button
                  type="button"
                  onClick={markAllNotificationsRead}
                  disabled={unreadCount === 0}
                >
                  ✓ Mark All Read
                </button>

                <button
                  type="button"
                  onClick={() => setShowNotifications(false)}
                >
                  ✕ Close
                </button>
              </div>
            </div>

            {notificationLoading ? (
              <div className="empty-files">
                <p>Loading notifications...</p>
              </div>
            ) : notifications.length === 0 ? (
              <div className="empty-files">
                <span>🔕</span>
                <h3>No Notifications Yet</h3>
                <p>
                  File sharing and security notifications will appear here.
                </p>
              </div>
            ) : (
              notifications.map(notification => {
                const isSecurityAlert =
                  notification.notification_type === "security_alert";

                const isFileShared =
                  notification.notification_type === "file_shared";

                return (
                  <div
                    key={notification.id}
                    style={{
                      display: "flex",
                      justifyContent: "space-between",
                      alignItems: "center",
                      gap: "15px",
                      flexWrap: "wrap",
                      padding: "17px",
                      marginBottom: "12px",
                      borderRadius: "12px",
                      background: notification.is_read ? "#ffffff" : "#e1dcfa",
                      border: "1px solid #d8d3f0"
                    }}
                  >
                    <div style={{ display: "flex", gap: "13px", flex: 1 }}>
                      <div style={{ fontSize: "24px" }}>
                        {isSecurityAlert ? "🚨" : isFileShared ? "📁" : "🔔"}
                      </div>

                      <div>
                        <h4>
                          {isSecurityAlert
                            ? "Security Alert"
                            : isFileShared
                              ? "File Shared With You"
                              : "Notification"}
                        </h4>

                        <p>{notification.message}</p>

                        <small>
                          🕒 {formatDateTime(notification.created_at)}
                        </small>

                        <p>
                          {notification.is_read ? "✓ READ" : "● NEW"}
                        </p>
                      </div>
                    </div>

                    {!notification.is_read && (
                      <button
                        type="button"
                        onClick={() =>
                          markNotificationRead(notification.id)
                        }
                      >
                        ✓ Mark as Read
                      </button>
                    )}
                  </div>
                );
              })
            )}
          </section>
        )}

        {!navigationItems.some(item => item.id === activeSection) &&
          !(activeSection === "myfiles" &&
            navigationItems.some(item => item.id === "recent")) && (
            <section className="files-panel unauthorized-panel" role="alert">
              <h2>Access denied</h2>
              <p>Your account is not authorized to view this section.</p>
            </section>
          )}

        {activeSection === "admin" && user?.role === "admin" && (
          <section className="files-panel" aria-labelledby="admin-title">
            <div className="files-heading">
              <div>
                <h2 id="admin-title">🛡️ Admin Dashboard</h2>
                <p>
                  Monitor file, sharing, and team metadata using admin-only
                  endpoints.
                </p>
              </div>
              <button
                type="button"
                className="download-button"
                onClick={() => loadAdminDashboard(token)}
                disabled={adminLoading}
              >
                {adminLoading ? "Loading..." : "↻ Refresh"}
              </button>
            </div>

            {adminLoading && !adminData ? (
              <div className="empty-files" role="status">
                <p>Loading admin dashboard...</p>
              </div>
            ) : !adminData ? (
              <div className="empty-files" role="alert">
                <h3>Admin data is unavailable</h3>
                <p>
                  Refresh to retry. Access is still validated by the backend.
                </p>
              </div>
            ) : (
              <>
                <div className="stats-grid">
                  <div className="stat-card purple">
                    <span>📁</span>
                    <p>Files monitored</p>
                    <h2>{adminData.files.length}</h2>
                  </div>
                  <div className="stat-card pink">
                    <span>🤝</span>
                    <p>Shares monitored</p>
                    <h2>{adminData.shares.length}</h2>
                  </div>
                  <div className="stat-card blue">
                    <span>👥</span>
                    <p>Teams monitored</p>
                    <h2>{adminData.teams.length}</h2>
                  </div>
                </div>

                <div className="admin-section">
                  <h3>All Files</h3>
                  {adminData.files.length === 0 ? (
                    <p className="role-empty-state">No files are stored.</p>
                  ) : (
                    <div className="role-table-wrap">
                      <table className="role-table">
                        <thead>
                          <tr>
                            <th>File</th>
                            <th>Owner</th>
                            <th>Role</th>
                            <th>Size</th>
                          </tr>
                        </thead>
                        <tbody>
                          {adminData.files.map(file => (
                            <tr key={file.id}>
                              <td>{file.original_filename}</td>
                              <td>
                                {file.owner_name} ({file.owner_email})
                              </td>
                              <td>{file.owner_role}</td>
                              <td>{formatSize(file.file_size)}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  )}
                </div>

                <div className="admin-section">
                  <h3>Sharing Monitor</h3>
                  {adminData.shares.length === 0 ? (
                    <p className="role-empty-state">No shares are recorded.</p>
                  ) : (
                    adminData.shares.map(share => (
                      <div className="file-item" key={share.share_id}>
                        <div className="file-details">
                          <span className="file-icon">🤝</span>
                          <div>
                            <h4>{share.original_filename}</h4>
                            <p>
                              {share.owner_name} → {share.recipient_name}
                              {" · "}
                              {share.permission}
                            </p>
                            <small>
                              {share.revoked_at
                                ? "Revoked"
                                : share.expires_at
                                  ? `Expires ${formatDateTime(share.expires_at)}`
                                  : "No expiry set"}
                            </small>
                          </div>
                        </div>
                        {!share.revoked_at && (
                          <button
                            type="button"
                            className="delete-button"
                            onClick={() => revokeAdminShare(share.share_id)}
                          >
                            Revoke access
                          </button>
                        )}
                      </div>
                    ))
                  )}
                </div>

                <div className="admin-section">
                  <h3>Teams</h3>
                  {adminData.teams.length === 0 ? (
                    <p className="role-empty-state">No teams are registered.</p>
                  ) : (
                    adminData.teams.map(team => (
                      <div className="file-item" key={team.id}>
                        <div className="file-details">
                          <span className="file-icon">👥</span>
                          <div>
                            <h4>{team.name}</h4>
                            <p>
                              Owner: {team.owner_name} ({team.owner_email})
                              {" · "}
                              {team.member_count} members
                            </p>
                            <small>
                              Created {formatDateTime(team.created_at)}
                            </small>
                          </div>
                        </div>
                      </div>
                    ))
                  )}
                </div>
              </>
            )}
          </section>
        )}

        {activeSection === "admin-users" && user?.role === "admin" && (
          <section className="files-panel" aria-labelledby="admin-users-title">
            <div className="files-heading">
              <div>
                <h2 id="admin-users-title">👤 Users Management</h2>
                <p>
                  {adminUserTotal} registered accounts. Account status is not
                  available in the existing user profile fields.
                </p>
              </div>
              <button
                type="button"
                className="download-button"
                onClick={() => loadAdminUsers(token, adminUserOffset)}
                disabled={adminUsersLoading}
              >
                {adminUsersLoading ? "Loading..." : "↻ Refresh"}
              </button>
            </div>

            {adminUsersError && (
              <p className="admin-error" role="alert">{adminUsersError}</p>
            )}
            {adminUsersLoading && adminUsers.length === 0 ? (
              <div className="empty-files" role="status">
                <p>Loading registered users...</p>
              </div>
            ) : adminUsers.length === 0 ? (
              <div className="empty-files">
                <h3>No registered users found</h3>
                <p>Try refreshing to check for updated account data.</p>
              </div>
            ) : (
              <>
                <div className="role-table-wrap">
                  <table className="role-table admin-data-table">
                    <thead>
                      <tr>
                        <th>User ID</th>
                        <th>Name</th>
                        <th>Email</th>
                        <th>Role</th>
                        <th>Role management</th>
                      </tr>
                    </thead>
                    <tbody>
                      {adminUsers.map(account => {
                        const selectedRole =
                          userRoleSelections[account.id] ?? account.role;
                        const isUpdating =
                          adminRoleUpdatingId === account.id;

                        return (
                          <tr key={account.id}>
                            <td>{account.id}</td>
                            <td>{account.name}</td>
                            <td>{account.email}</td>
                            <td>{account.role}</td>
                            <td>
                              <div className="admin-role-controls">
                                <select
                                  aria-label={`New role for ${account.email}`}
                                  value={selectedRole}
                                  disabled={isUpdating}
                                  onChange={event =>
                                    setUserRoleSelections(current => ({
                                      ...current,
                                      [account.id]: event.target.value
                                    }))
                                  }
                                >
                                  {["individual", "team", "guest", "admin"].map(
                                    role => (
                                      <option key={role} value={role}>
                                        {role}
                                      </option>
                                    )
                                  )}
                                </select>
                                <button
                                  type="button"
                                  className="download-button"
                                  disabled={
                                    isUpdating || selectedRole === account.role
                                  }
                                  onClick={() =>
                                    changeUserRole(account, selectedRole)
                                  }
                                >
                                  {isUpdating ? "Saving..." : "Update role"}
                                </button>
                              </div>
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
                <div className="admin-pagination" aria-label="User pages">
                  <span>
                    Showing {adminUserOffset + 1}–
                    {adminUserOffset + adminUsers.length} of {adminUserTotal}
                  </span>
                  <button
                    type="button"
                    className="download-button"
                    disabled={adminUsersLoading || adminUserOffset === 0}
                    onClick={() =>
                      loadAdminUsers(token, Math.max(0, adminUserOffset - 100))
                    }
                  >
                    Previous
                  </button>
                  <button
                    type="button"
                    className="download-button"
                    disabled={
                      adminUsersLoading ||
                      adminUserOffset + adminUsers.length >= adminUserTotal
                    }
                    onClick={() =>
                      loadAdminUsers(token, adminUserOffset + 100)
                    }
                  >
                    Next
                  </button>
                </div>
              </>
            )}
          </section>
        )}

        {activeSection === "admin-audit" && user?.role === "admin" && (
          <section className="files-panel" aria-labelledby="admin-audit-title">
            <div className="files-heading">
              <div>
                <h2 id="admin-audit-title">📜 Global Audit Logs</h2>
                <p>{adminAuditTotal} matching audit records.</p>
              </div>
              <button
                type="button"
                className="download-button"
                onClick={() =>
                  loadAdminAuditLogs(token, adminMonitorFilters, adminAuditOffset)
                }
                disabled={adminAuditLoading}
              >
                {adminAuditLoading ? "Loading..." : "↻ Refresh"}
              </button>
            </div>

            <form
              className="admin-filter-form"
              onSubmit={event => {
                event.preventDefault();
                loadAdminAuditLogs(token, adminMonitorFilters, 0);
              }}
            >
              <label>
                User ID
                <input
                  type="number"
                  min="1"
                  value={adminMonitorFilters.user_id}
                  onChange={event =>
                    setAdminMonitorFilters(current => ({
                      ...current,
                      user_id: event.target.value
                    }))
                  }
                />
              </label>
              <label>
                Action
                <input
                  type="text"
                  maxLength="100"
                  value={adminMonitorFilters.action}
                  onChange={event =>
                    setAdminMonitorFilters(current => ({
                      ...current,
                      action: event.target.value
                    }))
                  }
                />
              </label>
              <label>
                From
                <input
                  type="date"
                  value={adminMonitorFilters.start_date}
                  onChange={event =>
                    setAdminMonitorFilters(current => ({
                      ...current,
                      start_date: event.target.value
                    }))
                  }
                />
              </label>
              <label>
                To
                <input
                  type="date"
                  value={adminMonitorFilters.end_date}
                  onChange={event =>
                    setAdminMonitorFilters(current => ({
                      ...current,
                      end_date: event.target.value
                    }))
                  }
                />
              </label>
              <div className="admin-filter-actions">
                <button
                  type="submit"
                  className="connect-button"
                  disabled={adminAuditLoading}
                >
                  Apply filters
                </button>
                <button
                  type="button"
                  className="download-button"
                  onClick={() => {
                    const emptyFilters = {
                      user_id: "",
                      action: "",
                      start_date: "",
                      end_date: ""
                    };
                    setAdminMonitorFilters(emptyFilters);
                    loadAdminAuditLogs(token, emptyFilters, 0);
                  }}
                  disabled={adminAuditLoading}
                >
                  Clear
                </button>
              </div>
            </form>

            {adminAuditError && (
              <p className="admin-error" role="alert">{adminAuditError}</p>
            )}
            {adminAuditLoading && adminAuditLogs.length === 0 ? (
              <div className="empty-files" role="status">
                <p>Loading audit records...</p>
              </div>
            ) : adminAuditLogs.length === 0 ? (
              <div className="empty-files">
                <h3>No audit records found</h3>
                <p>Adjust the filters or clear them to see more results.</p>
              </div>
            ) : (
              <>
              <div className="role-table-wrap">
                <table className="role-table admin-data-table">
                  <thead>
                    <tr>
                      <th>User</th>
                      <th>Action</th>
                      <th>Timestamp</th>
                      <th>Status</th>
                      <th>Details</th>
                    </tr>
                  </thead>
                  <tbody>
                    {adminAuditLogs.map(log => (
                      <tr key={log.id}>
                        <td>
                          {log.user_name || "Unknown"} ({log.user_email || log.user_id})
                        </td>
                        <td>{log.action}</td>
                        <td>{formatDateTime(log.timestamp)}</td>
                        <td>{log.status}</td>
                        <td>{log.details || "—"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <div className="admin-pagination" aria-label="Audit log pages">
                <span>
                  Showing {adminAuditOffset + 1}–
                  {adminAuditOffset + adminAuditLogs.length} of {adminAuditTotal}
                </span>
                <button
                  type="button"
                  className="download-button"
                  disabled={adminAuditLoading || adminAuditOffset === 0}
                  onClick={() =>
                    loadAdminAuditLogs(
                      token,
                      adminMonitorFilters,
                      Math.max(0, adminAuditOffset - 100)
                    )
                  }
                >
                  Previous
                </button>
                <button
                  type="button"
                  className="download-button"
                  disabled={
                    adminAuditLoading ||
                    adminAuditOffset + adminAuditLogs.length >= adminAuditTotal
                  }
                  onClick={() =>
                    loadAdminAuditLogs(
                      token,
                      adminMonitorFilters,
                      adminAuditOffset + 100
                    )
                  }
                >
                  Next
                </button>
              </div>
              </>
            )}
          </section>
        )}

        {activeSection === "admin-security" && user?.role === "admin" && (
          <section
            className="files-panel"
            aria-labelledby="admin-security-title"
          >
            <div className="files-heading">
              <div>
                <h2 id="admin-security-title">🚨 Security Monitoring</h2>
                <p>
                  Existing suspicious audit events, failed activity, and
                  security-alert notifications.
                </p>
              </div>
              <button
                type="button"
                className="download-button"
                onClick={() =>
                  loadAdminSecurity(
                    token,
                    adminMonitorFilters,
                    adminSecurityOffset
                  )
                }
                disabled={adminSecurityLoading}
              >
                {adminSecurityLoading ? "Loading..." : "↻ Refresh"}
              </button>
            </div>

            <form
              className="admin-filter-form"
              onSubmit={event => {
                event.preventDefault();
                loadAdminSecurity(token, adminMonitorFilters, 0);
              }}
            >
              <label>
                User ID
                <input
                  type="number"
                  min="1"
                  value={adminMonitorFilters.user_id}
                  onChange={event =>
                    setAdminMonitorFilters(current => ({
                      ...current,
                      user_id: event.target.value
                    }))
                  }
                />
              </label>
              <label>
                Action
                <input
                  type="text"
                  maxLength="100"
                  value={adminMonitorFilters.action}
                  onChange={event =>
                    setAdminMonitorFilters(current => ({
                      ...current,
                      action: event.target.value
                    }))
                  }
                />
              </label>
              <label>
                From
                <input
                  type="date"
                  value={adminMonitorFilters.start_date}
                  onChange={event =>
                    setAdminMonitorFilters(current => ({
                      ...current,
                      start_date: event.target.value
                    }))
                  }
                />
              </label>
              <label>
                To
                <input
                  type="date"
                  value={adminMonitorFilters.end_date}
                  onChange={event =>
                    setAdminMonitorFilters(current => ({
                      ...current,
                      end_date: event.target.value
                    }))
                  }
                />
              </label>
              <div className="admin-filter-actions">
                <button
                  type="submit"
                  className="connect-button"
                  disabled={adminSecurityLoading}
                >
                  Apply filters
                </button>
                <button
                  type="button"
                  className="download-button"
                  onClick={() => {
                    const emptyFilters = {
                      user_id: "",
                      action: "",
                      start_date: "",
                      end_date: ""
                    };
                    setAdminMonitorFilters(emptyFilters);
                    loadAdminSecurity(token, emptyFilters, 0);
                  }}
                  disabled={adminSecurityLoading}
                >
                  Clear
                </button>
              </div>
            </form>

            {adminSecurityError && (
              <p className="admin-error" role="alert">{adminSecurityError}</p>
            )}
            {adminSecurityLoading && !adminSecurity ? (
              <div className="empty-files" role="status">
                <p>Loading security monitoring data...</p>
              </div>
            ) : !adminSecurity ? (
              <div className="empty-files" role="alert">
                <h3>Security data is unavailable</h3>
                <p>Refresh to retry. Access is validated by the backend.</p>
              </div>
            ) : (
              <>
                {[
                  ["Suspicious sharing alerts", adminSecurity.alerts],
                  ["Security events", adminSecurity.events],
                  ["Security notifications", adminSecurity.notifications]
                ].map(([title, records]) => (
                  <div className="admin-section" key={title}>
                    <h3>{title}</h3>
                    {records.length === 0 ? (
                      <p className="role-empty-state">
                        No {title.toLowerCase()} found.
                      </p>
                    ) : (
                      <div className="role-table-wrap">
                        <table className="role-table admin-data-table">
                          <thead>
                            <tr>
                              <th>User</th>
                              <th>Action / Message</th>
                              <th>Timestamp</th>
                              <th>Status</th>
                              <th>Details</th>
                            </tr>
                          </thead>
                          <tbody>
                            {records.map(record => (
                              <tr key={record.id}>
                                <td>
                                  {record.user_name || "Unknown"} (
                                  {record.user_email || record.user_id})
                                </td>
                                <td>
                                  {record.action || record.message || "—"}
                                </td>
                                <td>{formatDateTime(record.timestamp)}</td>
                                <td>
                                  {record.status ||
                                    (record.is_read ? "read" : "unread")}
                                </td>
                                <td>{record.details || "—"}</td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    )}
                  </div>
                ))}
                <div className="admin-pagination" aria-label="Security monitoring pages">
                  <span>
                    Batch {Math.floor(adminSecurityOffset / 100) + 1}
                  </span>
                  <button
                    type="button"
                    className="download-button"
                    disabled={adminSecurityLoading || adminSecurityOffset === 0}
                    onClick={() =>
                      loadAdminSecurity(
                        token,
                        adminMonitorFilters,
                        Math.max(0, adminSecurityOffset - 100)
                      )
                    }
                  >
                    Previous
                  </button>
                  <button
                    type="button"
                    className="download-button"
                    disabled={
                      adminSecurityLoading ||
                      !Object.values(adminSecurity).some(
                        records => records.length === 100
                      )
                    }
                    onClick={() =>
                      loadAdminSecurity(
                        token,
                        adminMonitorFilters,
                        adminSecurityOffset + 100
                      )
                    }
                  >
                    Next
                  </button>
                </div>
              </>
            )}
          </section>
        )}

        {activeSection === "team" &&
          ["individual", "team"].includes(user?.role) && (
          <section className="files-panel" aria-labelledby="team-title">
            <div className="files-heading">
              <div>
                <h2 id="team-title">👥 Team Workspace &amp; Invitations</h2>
                <p>
                  {user.role === "team"
                    ? "Manage your organization and invitations."
                    : "Review invitations and organizations you have joined."}
                </p>
              </div>
              <button
                type="button"
                className="download-button"
                onClick={refreshTeamWorkspace}
                disabled={teamLoading || teamInvitationsLoading}
              >
                {teamLoading || teamInvitationsLoading
                  ? "Loading..."
                  : "↻ Refresh"}
              </button>
            </div>

            {teamLoading ? (
              <div className="empty-files" role="status">
                <p>Loading team workspace...</p>
              </div>
            ) : myTeam ? (
              <>
                <div className="team-summary">
                  <h3>{myTeam.name}</h3>
                  <p>
                    {Number(myTeam.owner_id) === Number(user.id)
                      ? "You are the organization owner."
                      : "You are a member of this organization."}
                  </p>
                </div>

                {Number(myTeam.owner_id) === Number(user.id) && (
                  <form className="role-form" onSubmit={inviteTeamMember}>
                    <h3>Invite a team member</h3>
                    <label htmlFor="team-invite-email">Registered user email</label>
                    <input
                      id="team-invite-email"
                      type="email"
                      value={teamInviteEmail}
                      onChange={event => setTeamInviteEmail(event.target.value)}
                      required
                    />
                    <button
                      type="submit"
                      className="connect-button"
                      disabled={teamActionLoading}
                    >
                      {teamActionLoading ? "Sending..." : "Send invitation"}
                    </button>
                  </form>
                )}

                <div className="admin-section">
                  <h3>Organization members</h3>
                  {teamMembers.length === 0 ? (
                    <p className="role-empty-state">No members are listed.</p>
                  ) : (
                    teamMembers.map(member => (
                      <div className="file-item" key={member.id}>
                        <div className="file-details">
                          <span className="file-icon">👤</span>
                          <div>
                            <h4>{member.name}</h4>
                            <p>{member.email}</p>
                          </div>
                        </div>
                      </div>
                    ))
                  )}
                </div>
              </>
            ) : user.role === "team" ? (
              <div className="team-setup-grid">
                <form className="role-form" onSubmit={createTeam}>
                  <h3>Create an organization</h3>
                  <label htmlFor="team-name">Organization name</label>
                  <input
                    id="team-name"
                    type="text"
                    value={teamName}
                    onChange={event => setTeamName(event.target.value)}
                    maxLength={150}
                    required
                  />
                  <button
                    type="submit"
                    className="connect-button"
                    disabled={teamActionLoading}
                  >
                    {teamActionLoading ? "Creating..." : "Create organization"}
                  </button>
                </form>
              </div>
            ) : (
              <div className="empty-files">
                <span>👥</span>
                <h3>You have not joined an organization</h3>
                <p>Invitations addressed to your account will appear below.</p>
              </div>
            )}

            <div className="team-invitations">
              <div className="files-heading">
                <div>
                  <h3>Pending invitations</h3>
                  <p>Only invitations sent to your signed-in email are shown.</p>
                </div>
                <button
                  type="button"
                  className="download-button"
                  onClick={() => loadTeamInvitations(token)}
                  disabled={teamInvitationsLoading}
                >
                  {teamInvitationsLoading ? "Loading..." : "↻ Refresh"}
                </button>
              </div>

              {teamInvitationsError && (
                <div className="team-invitation-error" role="alert">
                  {teamInvitationsError}
                </div>
              )}

              {teamInvitationsLoading && teamInvitations.length === 0 ? (
                <div className="empty-files" role="status">
                  <p>Loading invitations...</p>
                </div>
              ) : teamInvitations.length === 0 ? (
                <div className="empty-files">
                  <span>📨</span>
                  <h3>No pending invitations</h3>
                  <p>New organization invitations will appear here.</p>
                </div>
              ) : (
                teamInvitations.map(invitation => (
                  <div
                    className="file-item team-invitation-item"
                    key={invitation.invitation_id}
                  >
                    <div className="file-details">
                      <span className="file-icon">📨</span>
                      <div>
                        <h4>{invitation.team_name}</h4>
                        <p>Organization invitation</p>
                        <small>
                          Expires: {formatDateTime(invitation.expires_at)}
                        </small>
                      </div>
                    </div>
                    <div className="file-actions">
                      <button
                        type="button"
                        className="download-button invitation-accept-button"
                        onClick={() => acceptTeamInvitation(invitation)}
                        disabled={teamInvitationActionId !== null}
                      >
                        {teamInvitationActionId === invitation.invitation_id
                          ? "Accepting..."
                          : "Accept"}
                      </button>
                      <button
                        type="button"
                        className="delete-button"
                        onClick={() => rejectTeamInvitation(invitation)}
                        disabled={teamInvitationActionId !== null}
                      >
                        {teamInvitationActionId === invitation.invitation_id
                          ? "Processing..."
                          : "Decline"}
                      </button>
                    </div>
                  </div>
                ))
              )}
            </div>
          </section>
        )}

        {activeSection === "guest-home" && user?.role === "guest" && (
          <section className="files-panel guest-overview">
            <h2>Shared workspace</h2>
            <p>
              Guest accounts can access files that have been explicitly shared
              with them. Private file management is not available for this role.
            </p>
            <div className="stats-grid">
              <div className="stat-card purple">
                <span>🤝</span>
                <p>Files shared with you</p>
                <h2>{sharedFiles.length}</h2>
              </div>
              <div className="stat-card blue">
                <span>🔔</span>
                <p>Unread notifications</p>
                <h2>{unreadCount}</h2>
              </div>
            </div>
            <button
              type="button"
              className="download-button"
              onClick={() => navigateTo("shared")}
            >
              Open shared files
            </button>
          </section>
        )}

        {/* OVERVIEW */}
        {activeSection === "overview" &&
          (user?.role === "individual" || user?.role === "team") && (
          <div key="overview" className="section-content">

            <section id="overview" className="hero-banner">
              <div>
                <span className="hero-tag">
                  YOUR PERSONAL CLOUD SPACE
                </span>

                <h1>
                  Manage your files.
                  <br />
                  Keep them safe.
                </h1>

                <p>
                  Upload, organize and access your documents securely.
                </p>

                <label className="hero-upload">
                  + Upload New File

                  <input
                    type="file"
                    accept=".pdf,.png,.jpg,.jpeg"
                    onChange={uploadFile}
                    disabled={loading}
                    hidden
                  />
                </label>
              </div>

              <div className="hero-art">☁️</div>
            </section>

            <section className="stats-grid">
              <div className="stat-card purple">
                <span>📁</span>
                <p>Total Files</p>
                <h2>{files.length}</h2>
                <small>Files in your workspace</small>
              </div>

              <div className="stat-card pink">
                <span>📕</span>
                <p>PDF Documents</p>
                <h2>{pdfCount}</h2>
                <small>PDF files uploaded</small>
              </div>

              <div className="stat-card blue">
                <span>🖼️</span>
                <p>Images</p>
                <h2>{imageCount}</h2>
                <small>PNG and JPG files</small>
              </div>

              <div className="stat-card green">
                <span>💾</span>
                <p>Storage Used</p>
                <h2>{formatSize(totalSize)}</h2>
                <small>Total uploaded size</small>
              </div>
            </section>

            <section className="files-panel" style={{ marginTop: "25px" }}>
              <div className="files-heading">
                <div>
                  <h2>Welcome to TrustShare!</h2>
                  <p>Your secure file-sharing workspace is ready.</p>
                </div>
              </div>

              <div className="stats-grid">
                <div className="stat-card purple">
                  <span>🤝</span>
                  <p>Shared With Me</p>
                  <h2>{sharedFiles.length}</h2>
                </div>

                <div className="stat-card blue">
                  <span>🔔</span>
                  <p>Unread Notifications</p>
                  <h2>{unreadCount}</h2>
                </div>

                <div className="stat-card pink">
                  <span>🚨</span>
                  <p>Suspicious Activities</p>
                  <h2>{suspiciousActivities.length}</h2>
                </div>
              </div>
            </section>

          </div>
        )}

        {/* MY FILES */}
        {activeSection === "myfiles" &&
          (user?.role === "individual" || user?.role === "team") && (
          <div key="myfiles" className="section-content">

            <section id="myfiles" className="files-panel">
              <div className="files-heading">
                <div>
                  <h2>📁 My Files</h2>
                  <p>All your uploaded documents in one place.</p>
                </div>

                <span className="file-count">
                  {files.length} Files
                </span>
              </div>

              <div className="file-toolbar">
                <input
                  type="search"
                  placeholder="🔍 Search your files..."
                  value={search}
                  onChange={event => setSearch(event.target.value)}
                />

                <select
                  value={filter}
                  onChange={event => setFilter(event.target.value)}
                >
                  <option>All</option>
                  <option>PDF</option>
                  <option>Images</option>
                </select>
              </div>

              <div id="recent">
                {filteredFiles.length === 0 ? (
                  <div className="empty-files">
                    <span>📂</span>

                    <h3>
                      {files.length === 0
                        ? "Your workspace is empty"
                        : "No matching files"}
                    </h3>

                    <p>
                      {files.length === 0
                        ? "Upload your first file to get started."
                        : "Try another search or filter."}
                    </p>
                  </div>
                ) : (
                  filteredFiles.map(file => (
                    <div className="file-item" key={file.id}>
                      <div className="file-details">
                        <span className="file-icon">
                          {fileIcon(file.original_filename)}
                        </span>

                        <div>
                          <h4>{file.original_filename}</h4>

                          <p>
                            {formatSize(file.file_size)} ·{" "}
                            {formatDateTime(file.uploaded_at)}
                          </p>
                        </div>
                      </div>

                      <div className="file-actions">
                        <button
                          className="download-button"
                          onClick={() => downloadFile(file)}
                        >
                          ↓ Download
                        </button>

                        <button
                          type="button"
                          onClick={() => openShareWindow(file)}
                          className="share-button"
                          aria-label={`Share ${file.original_filename}`}
                        >
                          ↗ Share
                        </button>

                        <button
                          className="delete-button"
                          onClick={() => deleteFile(file.id)}
                        >
                          Delete
                        </button>
                      </div>
                    </div>
                  ))
                )}
              </div>
            </section>

          </div>
        )}

        {/* SHARED BY ME */}
        {activeSection === "my-shares" &&
          ["individual", "team"].includes(user?.role) && (
          <div key="my-shares" className="section-content">
            <section className="files-panel">
              <div className="files-heading">
                <div>
                  <h2>🔗 Shared by Me</h2>
                  <p>Manage the files you have shared with other users.</p>
                </div>

                <div className="shared-by-toolbar">
                  <span className="file-count">
                    {ownedShares.length} Shares
                  </span>
                  <button
                    type="button"
                    className="download-button"
                    onClick={() => refreshOwnedShares(true)}
                    disabled={ownedSharesLoading}
                  >
                    {ownedSharesLoading ? "Refreshing..." : "↻ Refresh"}
                  </button>
                </div>
              </div>

              {ownedSharesError && (
                <div className="share-list-error" role="alert">
                  {ownedSharesError}
                </div>
              )}

              {ownedSharesLoading && ownedShares.length === 0 ? (
                <div className="empty-files">
                  <p>Loading your shared files...</p>
                </div>
              ) : ownedShares.length === 0 ? (
                <div className="empty-files">
                  <span>🔗</span>
                  <h3>No files shared yet</h3>
                  <p>Files you share with other users will appear here.</p>
                </div>
              ) : (
                ownedShares.map(share => {
                  const status = share.status || (
                    share.revoked_at
                      ? "revoked"
                      : share.expires_at &&
                          new Date(share.expires_at) <= new Date()
                        ? "expired"
                        : "active"
                  );

                  return (
                    <div className="file-item shared-by-item" key={share.share_id}>
                      <div className="file-details">
                        <span className="file-icon">
                          {fileIcon(share.original_filename)}
                        </span>

                        <div className="shared-by-details">
                          <h4>{share.original_filename}</h4>
                          <p>
                            Recipient: {share.recipient_name
                              ? `${share.recipient_name} · `
                              : ""}
                            {share.recipient_email}
                          </p>
                          <p>
                            Permission:{" "}
                            {share.permission === "view" ? "View" : "Download"}
                            {" · "}
                            Expires:{" "}
                            {share.expires_at
                              ? formatDateTime(share.expires_at)
                              : "Never"}
                          </p>
                          <p>
                            Shared: {formatDateTime(share.created_at)}
                          </p>
                        </div>
                      </div>

                      <div className="file-actions shared-by-actions">
                        <span className={`share-status share-status-${status}`}>
                          {status}
                        </span>
                        {status === "active" && (
                          <button
                            type="button"
                            className="delete-button"
                            onClick={() => revokeOwnedShare(share)}
                            disabled={revokingShareId === share.share_id}
                          >
                            {revokingShareId === share.share_id
                              ? "Revoking..."
                              : "Revoke"}
                          </button>
                        )}
                      </div>
                    </div>
                  );
                })
              )}
            </section>
          </div>
        )}

        {/* SHARED WITH ME */}
        {activeSection === "shared" &&
          ["individual", "team", "guest"].includes(user?.role) && (
          <div key="shared" className="section-content">

            <section className="files-panel">
              <div className="files-heading">
                <div>
                  <h2>🤝 Shared With Me</h2>
                  <p>Files shared with you by other users.</p>
                </div>

                <div style={{ display: "flex", gap: "10px", alignItems: "center" }}>
                  <span className="file-count">
                    {sharedFiles.length} Files
                  </span>

                  <button
                    type="button"
                    onClick={() => refreshSharedFiles(true)}
                    disabled={sharedLoading}
                    className="download-button"
                  >
                    {sharedLoading ? "Refreshing..." : "↻ Refresh"}
                  </button>
                </div>
              </div>

              {sharedLoading && sharedFiles.length === 0 ? (
                <div className="empty-files">
                  <p>Loading shared files...</p>
                </div>
              ) : sharedFiles.length === 0 ? (
                <div className="empty-files">
                  <span>📂</span>
                  <h3>No shared files yet</h3>
                  <p>Files shared with your account will appear here.</p>
                </div>
              ) : (
                sharedFiles.map(file => (
                  <div className="file-item" key={file.share_id}>
                    <div className="file-details">
                      <span className="file-icon">
                        {fileIcon(file.original_filename)}
                      </span>

                      <div>
                        <h4>{file.original_filename}</h4>

                        <p>
                          {formatSize(file.file_size)} · Shared by:{" "}
                          {file.shared_by}
                        </p>

                        <small>
                          Permission:{" "}
                          {file.permission === "view"
                            ? "View Only"
                            : "Download"}
                        </small>
                      </div>
                    </div>

                    <div className="file-actions">
                      <button
                        type="button"
                        onClick={() => accessSharedFile(file)}
                        className="download-button"
                      >
                        {file.permission === "view"
                          ? "👁 View File"
                          : "↓ Download"}
                      </button>
                    </div>
                  </div>
                ))
              )}
            </section>

          </div>
        )}

        {/* ACTIVITY HISTORY */}
        {activeSection === "activity" && user?.role !== "admin" && (
          <div key="activity" className="section-content">

            <section className="files-panel">
              <div className="files-heading">
                <div>
                  <h2>📊 Activity History</h2>
                  <p>Track recent file activities in your workspace.</p>
                </div>

                <button
                  type="button"
                  onClick={() => loadReports(token)}
                  disabled={reportsLoading}
                  className="download-button"
                >
                  {reportsLoading ? "Loading..." : "↻ Refresh"}
                </button>
              </div>

              {reportsLoading ? (
                <div className="empty-files">
                  <p>Loading activities...</p>
                </div>
              ) : activities.length === 0 ? (
                <div className="empty-files">
                  <span>📋</span>
                  <h3>No activities found</h3>
                  <p>Your file activities will appear here.</p>
                </div>
              ) : (
                activities.map((activity, index) => (
                  <div className="file-item" key={activity.id || index}>
                    <div className="file-details">
                      <span className="file-icon">📄</span>

                      <div>
                        <h4>{activity.action || "File Activity"}</h4>

                        <p>
                          {activity.details || "Activity recorded"}
                        </p>

                        <small>
                          {formatDateTime(activity.created_at)}
                        </small>
                      </div>
                    </div>
                  </div>
                ))
              )}
            </section>

          </div>
        )}

        {/* SECURITY REPORTS */}
        {activeSection === "reports" && user?.role !== "admin" && (
          <div key="reports" className="section-content">

            <section className="files-panel">
              <div className="files-heading">
                <div>
                  <h2>🛡️ Security Reports</h2>
                  <p>Monitor security events and file activities.</p>
                </div>

                <button
                  type="button"
                  onClick={() => loadReports(token)}
                  disabled={reportsLoading}
                  className="download-button"
                >
                  {reportsLoading ? "Loading..." : "↻ Refresh"}
                </button>
              </div>

              {reportSummary && (
                <section className="stats-grid">
                  <div className="stat-card purple">
                    <span>📤</span>
                    <p>Total Uploads</p>
                    <h2>{reportSummary.total_uploads ?? 0}</h2>
                  </div>

                  <div className="stat-card blue">
                    <span>⬇️</span>
                    <p>Total Downloads</p>
                    <h2>{reportSummary.total_downloads ?? 0}</h2>
                  </div>

                  <div className="stat-card pink">
                    <span>🤝</span>
                    <p>Total Shares</p>
                    <h2>{reportSummary.total_shares ?? 0}</h2>
                  </div>

                  <div className="stat-card green">
                    <span>✅</span>
                    <p>Successful Activities</p>
                    <h2>{reportSummary.successful_activities ?? 0}</h2>
                  </div>

                  <div className="stat-card pink">
                    <span>🚫</span>
                    <p>Blocked Activities</p>
                    <h2>{reportSummary.blocked_activities ?? 0}</h2>
                  </div>
                </section>
              )}

              <h3 style={{ marginTop: "25px" }}>
                Security Events
              </h3>

              {reportsLoading ? (
                <div className="empty-files">
                  <p>Loading security reports...</p>
                </div>
              ) : securityReports.length === 0 ? (
                <div className="empty-files">
                  <span>🛡️</span>
                  <h3>No security events found</h3>
                  <p>Security events will appear here when recorded.</p>
                </div>
              ) : (
                securityReports.map((report, index) => (
                  <div className="file-item" key={report.id || index}>
                    <div className="file-details">
                      <span className="file-icon">🔐</span>

                      <div>
                        <h4>{report.action || "Security Event"}</h4>

                        <p>
                          {report.details || "Security activity recorded"}
                        </p>

                        <small>
                          Status: {report.status || "Recorded"}
                          {report.timestamp
                            ? ` · ${formatDateTime(report.timestamp)}`
                            : ""}
                        </small>
                      </div>
                    </div>
                  </div>
                ))
              )}
            </section>

          </div>
        )}

        {/* SUSPICIOUS ACTIVITY */}
        {activeSection === "suspicious" && user?.role !== "admin" && (
          <div key="suspicious" className="section-content">

            <section className="files-panel">
              <div className="files-heading">
                <div>
                  <h2>🚨 Suspicious Activity Monitoring</h2>
                  <p>
                    Monitor unauthorized access and failed security activities.
                  </p>
                </div>

                <button
                  type="button"
                  onClick={() => loadReports(token)}
                  disabled={reportsLoading}
                  className="download-button"
                >
                  {reportsLoading ? "Loading..." : "↻ Refresh"}
                </button>
              </div>

              <section className="stats-grid">
                <div className="stat-card pink">
                  <span>🚨</span>
                  <p>Suspicious Activities</p>
                  <h2>{suspiciousActivities.length}</h2>
                </div>

                <div className="stat-card green">
                  <span>🛡️</span>
                  <p>Normal Security Events</p>
                  <h2>
                    {securityReports.length - suspiciousActivities.length}
                  </h2>
                </div>
              </section>

              <h3 style={{ marginTop: "25px" }}>
                Detected Suspicious Events
              </h3>

              {reportsLoading ? (
                <div className="empty-files">
                  <p>Checking suspicious activities...</p>
                </div>
              ) : suspiciousActivities.length === 0 ? (
                <div className="empty-files">
                  <span>✅</span>
                  <h3>No Suspicious Activities Found</h3>
                  <p>
                    No suspicious events were detected in the available security reports.
                  </p>
                </div>
              ) : (
                suspiciousActivities.map((activity, index) => (
                  <div
                    className="file-item"
                    key={activity.id || index}
                    style={{
                      borderLeft: "4px solid #dc4545",
                      marginBottom: "12px"
                    }}
                  >
                    <div className="file-details">
                      <span className="file-icon">🚨</span>

                      <div>
                        <h4>
                          {activity.action || "Suspicious Activity"}
                        </h4>

                        <p>
                          {activity.details ||
                            "Unusual security activity detected"}
                        </p>

                        <small>
                          Status: {activity.status || "Unknown"}
                          {activity.timestamp
                            ? ` · ${formatDateTime(activity.timestamp)}`
                            : ""}
                        </small>

                        <div style={{ marginTop: "8px" }}>
                          <span
                            style={{
                              background: "#fde8e8",
                              color: "#c62828",
                              padding: "5px 10px",
                              borderRadius: "20px",
                              fontSize: "12px",
                              fontWeight: "700"
                            }}
                          >
                            ⚠ Suspicious Event
                          </span>
                        </div>
                      </div>
                    </div>
                  </div>
                ))
              )}
            </section>

          </div>
        )}

        {/* STORAGE ANALYTICS */}
        {activeSection === "analytics" && user?.role !== "admin" && (
          <div key="analytics" className="section-content">

            <section className="files-panel">
              <div className="files-heading">
                <div>
                  <h2>📈 Storage Analytics</h2>
                  <p>
                    Monitor cloud storage usage and file distribution.
                  </p>
                </div>

                <button
                  type="button"
                  onClick={() => loadStorageAnalytics(token)}
                  disabled={analyticsLoading}
                  className="download-button"
                >
                  {analyticsLoading ? "Loading..." : "↻ Refresh"}
                </button>
              </div>

              {analyticsLoading ? (
                <div className="empty-files">
                  <p>Loading storage analytics...</p>
                </div>
              ) : storageSummary ? (
                <>
                  <section className="stats-grid">
                    <div className="stat-card purple">
                      <span>📁</span>
                      <p>Total Files</p>
                      <h2>{storageSummary.total_files ?? 0}</h2>
                    </div>

                    <div className="stat-card blue">
                      <span>💾</span>
                      <p>Storage Used</p>
                      <h2>{storageSummary.total_storage_mb ?? 0} MB</h2>
                    </div>

                    <div className="stat-card green">
                      <span>☁️</span>
                      <p>Storage in GB</p>
                      <h2>{storageSummary.total_storage_gb ?? 0} GB</h2>
                    </div>
                  </section>

                  <h3 style={{ marginTop: "25px" }}>
                    Storage by File Type
                  </h3>

                  {storageByType.length === 0 ? (
                    <p>No file type information available.</p>
                  ) : (
                    storageByType.map((item, index) => (
                      <div
                        className="file-item"
                        key={item.file_type || index}
                      >
                        <div className="file-details">
                          <span className="file-icon">📂</span>

                          <div>
                            <h4>{item.file_type || "Other"}</h4>

                            <p>
                              {item.file_count ?? 0} files ·{" "}
                              {item.total_size_mb ?? 0} MB
                            </p>
                          </div>
                        </div>
                      </div>
                    ))
                  )}

                  <h3 style={{ marginTop: "25px" }}>
                    File Storage Details
                  </h3>

                  {storageFiles.length === 0 ? (
                    <p>No stored files found.</p>
                  ) : (
                    storageFiles.map((file, index) => (
                      <div
                        className="file-item"
                        key={file.file_id || index}
                      >
                        <div className="file-details">
                          <span className="file-icon">
                            {fileIcon(file.filename || "")}
                          </span>

                          <div>
                            <h4>{file.filename || "Unnamed file"}</h4>

                            <p>
                              {file.file_type || "File"} ·{" "}
                              {file.size_mb ?? 0} MB
                            </p>

                            <small>
                              {formatDateTime(file.uploaded_at)}
                            </small>
                          </div>
                        </div>
                      </div>
                    ))
                  )}
                </>
              ) : (
                <div className="empty-files">
                  <p>Storage analytics are not available.</p>
                </div>
              )}
            </section>

          </div>
        )}

        {/* SHARE POPUP */}
        {shareFile && (
          <div
            className="share-modal-backdrop"
            onMouseDown={event => {
              if (
                event.target === event.currentTarget &&
                !shareLoading
              ) {
                setShareFile(null);
              }
            }}
          >
            <section
              className="share-dialog"
              role="dialog"
              aria-modal="true"
              aria-labelledby="share-dialog-title"
              aria-describedby="share-dialog-description"
            >
              <div className="share-dialog-heading">
                <div>
                  <h2 id="share-dialog-title">Share File</h2>
                  <p id="share-dialog-description">
                    {user?.role === "team" &&
                    myTeam &&
                    Number(myTeam.owner_id) === Number(user.id)
                      ? "Share securely with an individual or all current organization members."
                      : "Share securely with another registered user."}
                  </p>
                </div>
                <button
                  type="button"
                  className="share-dialog-close"
                  aria-label="Close share dialog"
                  onClick={() => setShareFile(null)}
                  disabled={shareLoading}
                >
                  ×
                </button>
              </div>

              <div className="share-file-preview">
                <span aria-hidden="true">📁</span>
                <strong>{shareFile.original_filename}</strong>
              </div>

              <form onSubmit={shareFileWithUser}>
                {shareMessage && (
                  <div
                    className={`share-message ${
                      shareMessage.startsWith("✅")
                        ? "share-message-success"
                        : "share-message-error"
                    }`}
                    role="alert"
                    aria-live="polite"
                  >
                    {shareMessage}
                  </div>
                )}

                <div className="share-form-fields">
                  <fieldset className="share-target-picker">
                    <legend>Share with</legend>
                    <div className="share-target-grid">
                      <button
                        type="button"
                        className={`share-target-card ${
                          shareTarget === "individual" ? "selected" : ""
                        }`}
                        aria-pressed={shareTarget === "individual"}
                        disabled={shareLoading}
                        onClick={() => setShareTarget("individual")}
                      >
                        <span aria-hidden="true">👤</span>
                        <span>
                          <strong>Individual User</strong>
                          <small>Share with one registered user.</small>
                        </span>
                      </button>
                      {user?.role === "team" &&
                        myTeam &&
                        Number(myTeam.owner_id) === Number(user.id) && (
                          <button
                            type="button"
                            className={`share-target-card ${
                              shareTarget === "team" ? "selected" : ""
                            }`}
                            aria-pressed={shareTarget === "team"}
                            disabled={shareLoading}
                            onClick={() => setShareTarget("team")}
                          >
                            <span aria-hidden="true">👥</span>
                            <span>
                              <strong>Entire Team</strong>
                              <small>Share with current organization members.</small>
                            </span>
                          </button>
                        )}
                    </div>
                  </fieldset>

                  {shareTarget === "individual" && (
                    <div className="share-field">
                      <label htmlFor="recipientEmail">Recipient email</label>
                      <input
                        id="recipientEmail"
                        type="email"
                        autoComplete="email"
                        placeholder="name@example.com"
                        value={recipientEmail}
                        onChange={event => setRecipientEmail(event.target.value)}
                        required
                        autoFocus
                      />
                    </div>
                  )}

                  <div className="share-field">
                    <label htmlFor="sharePermission">Permission</label>
                    <select
                      id="sharePermission"
                      value={permission}
                      onChange={event => setPermission(event.target.value)}
                    >
                      <option value="view">View</option>
                      <option value="download">Download</option>
                    </select>
                  </div>

                  <div className="share-field">
                    <label htmlFor="shareExpiry">Expiry date and time</label>
                    <input
                      id="shareExpiry"
                      type="datetime-local"
                      value={shareExpiry}
                      onChange={event => setShareExpiry(event.target.value)}
                    />
                    <small>Optional. Leave blank for no expiry.</small>
                  </div>
                </div>

                <div className="share-dialog-actions">
                  <button
                    type="submit"
                    className="share-button share-submit-button"
                    disabled={shareLoading}
                  >
                    {shareLoading
                      ? "Sharing..."
                      : shareTarget === "team"
                        ? "Share with Entire Team"
                        : "Share File"}
                  </button>

                  <button
                    type="button"
                    className="share-cancel-button"
                    disabled={shareLoading}
                    onClick={() => setShareFile(null)}
                  >
                    Cancel
                  </button>
                </div>
              </form>
            </section>
          </div>
        )}

        {/* FOOTER */}
        <footer className="dashboard-footer">
          🔐 TrustShare · Your files. Your privacy. Your control.
        </footer>

      </main>
    </div>
  );
}

export default App;
