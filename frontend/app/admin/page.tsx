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

type Section = "overview" | "storage" | "activity" | "security" | "notifications";

type Overview = {
  total_files: number;
  total_storage_bytes: number;
  total_storage_mb: number;
  total_storage_gb: number;
  total_users: number;
  active_users: number;
  total_shares: number;
  active_shares: number;
  total_share_accesses: number;
  total_uploads: number;
  total_downloads: number;
};

type StorageUser = {
  user_id: number;
  name: string;
  email: string;
  total_files: number;
  storage_bytes: number;
  storage_mb: number;
};

type FileType = {
  file_type: string;
  total_files: number;
  storage_bytes: number;
  storage_mb: number;
};

type ActivitySummary = {
  action: string;
  count: number;
};

type RecentActivity = {
  activity_id: number;
  user_id: number;
  user_name: string | null;
  user_email: string | null;
  action: string;
  description: string;
  file_name: string | null;
  created_at: string;
};

type SecurityEvent = {
  id: number;
  user_id: number | null;
  event_type: string;
  attempted_email: string | null;
  description: string;
  created_at: string;
};

type AdminNotification = {
  id: number;
  title: string;
  message: string;
  notification_type: string;
  is_read: boolean;
  created_at: string;
};

function formatSize(bytes: number) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 ** 2) return `${(bytes / 1024).toFixed(1)} KB`;
  if (bytes < 1024 ** 3) return `${(bytes / 1024 ** 2).toFixed(2)} MB`;
  return `${(bytes / 1024 ** 3).toFixed(3)} GB`;
}

function fileFormatLabel(mime: string) {
  const names: Record<string, string> = {
    "application/pdf": "PDF",
    "text/plain": "Text",
    "text/csv": "CSV",
    "image/jpeg": "JPEG",
    "image/png": "PNG",
    "image/webp": "WebP",
    "image/gif": "GIF",
    "application/zip": "ZIP",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "DOCX",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": "XLSX",
    "application/vnd.openxmlformats-officedocument.presentationml.presentation": "PPTX",
    "application/msword": "DOC",
    "application/vnd.ms-excel": "XLS",
    "application/vnd.ms-powerpoint": "PPT",
    "application/octet-stream": "Binary file",
  };
  return names[mime.toLowerCase()] || mime;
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

function cleanLabel(value: string) {
  return value.replaceAll("_", " ").replace(/\b\w/g, (c) => c.toUpperCase());
}

function getNotificationRows(data: any): AdminNotification[] {
  if (Array.isArray(data)) return data;
  return data?.notifications ?? data?.items ?? data?.results ?? [];
}

export default function AdminDashboard() {
  const [activeSection, setActiveSection] = useState<Section>("overview");
  const [fileMetric, setFileMetric] = useState<"count" | "bytes">("count");
  const [securityFilter, setSecurityFilter] = useState("all");

  const [overview, setOverview] = useState<Overview | null>(null);
  const [storageUsers, setStorageUsers] = useState<StorageUser[]>([]);
  const [fileTypes, setFileTypes] = useState<FileType[]>([]);
  const [activitySummary, setActivitySummary] = useState<ActivitySummary[]>([]);
  const [recentActivity, setRecentActivity] = useState<RecentActivity[]>([]);
  const [securityEvents, setSecurityEvents] = useState<SecurityEvent[]>([]);
  const [notifications, setNotifications] = useState<AdminNotification[]>([]);

  const [securityError, setSecurityError] = useState("");
  const [notificationBusy, setNotificationBusy] = useState(false);
  const [notificationOpen, setNotificationOpen] = useState(false);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState("");

  const unreadCount = notifications.filter((item) => !item.is_read).length;

  async function loadAnalytics(showRefresh = false) {
    const token = sessionStorage.getItem("access_token");

    if (!token) {
      setError("Please log in with an administrator account.");
      setLoading(false);
      return;
    }

    const headers = { Authorization: `Bearer ${token}` };

    if (showRefresh) setRefreshing(true);

    try {
      setError("");

      const endpoints = [
        `${API}/api/admin/analytics/overview`,
        `${API}/api/admin/analytics/storage-by-user`,
        `${API}/api/admin/analytics/file-types`,
        `${API}/api/admin/analytics/activity-summary`,
        `${API}/api/admin/analytics/recent-activity?limit=10`,
      ];

      const responses = await Promise.all(
        endpoints.map((url) => fetch(url, { headers }))
      );

      const failedResponse = responses.find((response) => !response.ok);

      if (failedResponse) {
        if (failedResponse.status === 403) {
          throw new Error(
            "Access denied. This dashboard is available only to administrators."
          );
        }

        if (failedResponse.status === 401) {
          throw new Error("Your session has expired. Please log in again.");
        }

        throw new Error(
          `Unable to load analytics. Server returned ${failedResponse.status}.`
        );
      }

      const [
        overviewData,
        storageData,
        fileTypeData,
        activityData,
        recentData,
      ] = await Promise.all(responses.map((response) => response.json()));

      setOverview(overviewData);
      setStorageUsers(storageData.storage_by_user ?? []);
      setFileTypes(fileTypeData.file_type_distribution ?? []);
      setActivitySummary(activityData.activity_summary ?? []);
      setRecentActivity(recentData.recent_activity ?? []);

      const [securityResponse, notificationResponse] = await Promise.all([
        fetch(`${API}/api/admin/reports/security?limit=50&offset=0`, {
          headers,
        }),
        fetch(`${API}/api/notifications/`, { headers }),
      ]);

      if (securityResponse.ok) {
        const securityData = await securityResponse.json();
        setSecurityEvents(securityData.security_events ?? []);
        setSecurityFilter("all");
        setSecurityError("");
      } else {
        setSecurityError(
          `Could not load security events (HTTP ${securityResponse.status}).`
        );
      }

      if (notificationResponse.ok) {
        const notificationData = await notificationResponse.json();
        setNotifications(getNotificationRows(notificationData));
      } else {
        setSecurityError((previous) =>
          [
            previous,
            `Could not load notifications (HTTP ${notificationResponse.status}).`,
          ]
            .filter(Boolean)
            .join(" ")
        );
      }
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Unable to load analytics."
      );
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }

  async function refreshNotifications() {
    const token = sessionStorage.getItem("access_token");
    if (!token) return;

    try {
      const response = await fetch(`${API}/api/notifications/`, {
        headers: { Authorization: `Bearer ${token}` },
      });

      if (response.ok) {
        const data = await response.json();
        setNotifications(getNotificationRows(data));
      }
    } catch {
      // Retain existing notification data if the network is unavailable.
    }
  }

  async function markNotificationRead(notificationId: number) {
    const token = sessionStorage.getItem("access_token");
    if (!token) return;

    setNotificationBusy(true);

    try {
      const response = await fetch(
        `${API}/api/notifications/${notificationId}/read`,
        {
          method: "PATCH",
          headers: { Authorization: `Bearer ${token}` },
        }
      );

      if (!response.ok) {
        throw new Error(
          `Could not mark notification as read (${response.status}).`
        );
      }

      setNotifications((current) =>
        current.map((item) =>
          item.id === notificationId ? { ...item, is_read: true } : item
        )
      );
    } catch (err) {
      setSecurityError(
        err instanceof Error ? err.message : "Could not update notification."
      );
    } finally {
      setNotificationBusy(false);
    }
  }

  async function markAllNotificationsRead() {
    const token = sessionStorage.getItem("access_token");
    if (!token) return;

    setNotificationBusy(true);

    try {
      const response = await fetch(`${API}/api/notifications/read-all`, {
        method: "PATCH",
        headers: { Authorization: `Bearer ${token}` },
      });

      if (!response.ok) {
        throw new Error(
          `Could not mark notifications as read (${response.status}).`
        );
      }

      setNotifications((current) =>
        current.map((item) => ({ ...item, is_read: true }))
      );
    } catch (err) {
      setSecurityError(
        err instanceof Error ? err.message : "Could not update notification."
      );
    } finally {
      setNotificationBusy(false);
    }
  }

  useEffect(() => {
    loadAnalytics();

    const interval = window.setInterval(refreshNotifications, 30000);
    return () => window.clearInterval(interval);
  }, []);

  const navigation: {
    id: Section;
    label: string;
    icon: string;
    description: string;
  }[] = [
    {
      id: "overview",
      label: "Overview",
      icon: "⌂",
      description: "Platform dashboard",
    },
    {
      id: "storage",
      label: "Storage",
      icon: "▣",
      description: "Files and storage",
    },
    {
      id: "activity",
      label: "Activity",
      icon: "↗",
      description: "Platform usage",
    },
    {
      id: "security",
      label: "Security",
      icon: "◈",
      description: "Security monitoring",
    },
    {
      id: "notifications",
      label: "Notifications",
      icon: "♧",
      description: "Administrator alerts",
    },
  ];

  const pageTitles: Record<Section, { title: string; subtitle: string }> = {
    overview: {
      title: "System Overview",
      subtitle: "Your TrustShare platform at a glance.",
    },
    storage: {
      title: "Storage Management",
      subtitle: "Monitor user storage, uploaded files and file types.",
    },
    activity: {
      title: "Platform Activity",
      subtitle: "Review file operations and platform usage.",
    },
    security: {
      title: "Security Monitoring",
      subtitle: "Monitor suspicious activity and security events.",
    },
    notifications: {
      title: "Notifications",
      subtitle: "Stay informed about administrator alerts.",
    },
  };

  const maxStorage = Math.max(
    ...storageUsers.map((user) => user.storage_bytes),
    1
  );
  const maxActivity = Math.max(
    ...activitySummary.map((item) => item.count),
    1
  );

  const suspiciousCount = securityEvents.filter(
    (event) =>
      event.event_type.toLowerCase().includes("suspicious") ||
      event.event_type === "repeated_share_access"
  ).length;

  const cardClass = "panel";
  const tableClass = "data-table";

  function renderStorageUsers() {
    if (storageUsers.length === 0) {
      return <div className="empty-state">No storage data available.</div>;
    }

    return (
      <div className="storage-list">
        {storageUsers.map((user) => (
          <div className="storage-user" key={user.user_id}>
            <div className="storage-user-top">
              <div className="user-avatar">
                {(user.name || user.email || "U").charAt(0).toUpperCase()}
              </div>
              <div className="storage-user-info">
                <strong>{user.name || user.email}</strong>
                <span>{user.email}</span>
              </div>
              <strong className="storage-value">
                {formatSize(user.storage_bytes)}
              </strong>
            </div>

            <div className="progress-track">
              <div
                className="progress-fill green-fill"
                style={{
                  width: `${(user.storage_bytes / maxStorage) * 100}%`,
                }}
              />
            </div>

            <span className="small-muted">
              {user.total_files} files stored
            </span>
          </div>
        ))}
      </div>
    );
  }

  function renderFileTypes() {
    if (fileTypes.length === 0) return <div className="empty-state">No file data available.</div>;
    const palette = ["#6454cb", "#238a83", "#889950", "#b87f52", "#4a74a9", "#a36c96"];
    const items = fileTypes
      .map(item => ({ ...item, value: Math.max(0, fileMetric === "count" ? item.total_files : item.storage_bytes) }))
      .sort((a, b) => b.value - a.value);
    const total = items.reduce((sum, item) => sum + item.value, 0);
    const leading = items.slice(0, 5).map(item => ({ label: item.file_type, value: item.value }));
    const other = items.slice(5).reduce((sum, item) => sum + item.value, 0);
    const segments = other > 0 ? [...leading, { label: "Other formats", value: other }] : leading;
    let offset = 0;
    const gradient = segments.filter(segment => segment.value > 0).map((segment) => {
      const i = segments.indexOf(segment);
      const start = offset;
      offset += total > 0 ? segment.value / total * 100 : 0;
      return `${palette[i]} ${start}% ${offset}%`;
    }).join(", ");
    const display = (value: number) => fileMetric === "count" ? value.toLocaleString("en-IN") : formatSize(value);

    return (
      <div className="analytics-distribution">
        <div className="chart-switch" role="group" aria-label="File type metric">
          <button type="button" aria-pressed={fileMetric === "count"} onClick={() => setFileMetric("count")}>File count</button>
          <button type="button" aria-pressed={fileMetric === "bytes"} onClick={() => setFileMetric("bytes")}>Storage used</button>
        </div>
        <div className="distribution-layout">
          <div role="img" aria-label={`Total ${display(total)} ${fileMetric === "count" ? "files" : "storage"}; distribution is listed beside this chart.`} className="analytics-donut" style={{ background: total > 0 && gradient ? `conic-gradient(${gradient})` : "#edf2ef" }}>
            <div className="donut-center"><strong>{display(total)}</strong><span>{fileMetric === "count" ? "Total files" : "Storage"}</span></div>
          </div>
          <ul className="chart-legend">
            {segments.map((segment, i) => (
              <li key={segment.label}><span className="legend-dot" style={{ background: palette[i] }}/><span className="legend-name" title={segment.label}>{fileFormatLabel(segment.label)}</span><strong>{display(segment.value)}</strong><small>{total > 0 ? ((segment.value / total) * 100).toFixed(1) : "0.0"}%</small></li>
            ))}
          </ul>
        </div>
        <details className="chart-details"><summary>All file formats ({items.length})</summary>
          <ul className="format-detail-list">{items.map(item => <li key={item.file_type}><span>{item.file_type}</span><strong>{item.total_files} files · {formatSize(item.storage_bytes)}</strong></li>)}</ul>
        </details>
      </div>
    );
  }

  function renderAccessMetrics() {
    if (!overview) return null;
    const entries = [
      { label: "Active shares", active: overview.active_shares, total: overview.total_shares, note: "Not revoked or expired", color: "#6454cb" },
      { label: "Enabled accounts", active: overview.active_users, total: overview.total_users, note: "Accounts currently enabled", color: "#238a83" },
    ];
    return (
      <section className="panel access-metrics">
        <div className="panel-heading"><div><h3>Access overview</h3><p>Current status of sharing and accounts</p></div></div>
        {entries.map(entry => {
          const remaining = Math.max(0, entry.total - entry.active);
          const percent = entry.total > 0 ? Math.min(100, Math.max(0, entry.active / entry.total * 100)) : 0;
          return <div className="access-row" key={entry.label}><div className="access-row-top"><div><strong>{entry.label}</strong><small>{entry.note}</small></div><b>{entry.active}<span> / {entry.total}</span></b></div><div className="access-track" role="img" aria-label={`${entry.active} active, ${remaining} inactive`}><span style={{width: `${percent}%`, background: entry.color}}/></div><div className="access-legend"><span>{entry.active} {entry.label === "Enabled accounts" ? "enabled" : "active"}</span><span>{remaining} {entry.label === "Enabled accounts" ? "disabled" : "inactive"}</span></div></div>;
        })}
      </section>
    );
  }

  function renderOperationMetrics() {
    if (!overview) return null;
    const metrics = [
      { label: "Uploads", value: overview.total_uploads, color: "#238a83" },
      { label: "Downloads", value: overview.total_downloads, color: "#6454cb" },
      { label: "Share accesses", value: overview.total_share_accesses, color: "#a17d45" },
    ];
    const max = Math.max(1, ...metrics.map(item => item.value));
    return (
      <section className="panel operation-metrics">
        <div className="panel-heading"><div><h3>File operations</h3><p>Cumulative recorded counters</p></div><button type="button" className="text-link" onClick={() => setActiveSection("activity")}>Activity →</button></div>
        <div className="operation-chart">
          {metrics.map(item => <div className="operation-row" key={item.label}><div><span>{item.label}</span><strong>{item.value.toLocaleString("en-IN")}</strong></div><div className="operation-track" role="img" aria-label={`${item.label}: ${item.value}`}><span style={{width: `${item.value / max * 100}%`, background: item.color}}/></div></div>)}
        </div>
        <p className="chart-footnote">Counts reflect recorded operations, not unique users or files.</p>
      </section>
    );
  }

  function renderSecurityBreakdown() {
    if (securityError || securityEvents.length === 0) return null;
    const counts = Object.entries(securityEvents.reduce<Record<string, number>>((out, item) => {
      out[item.event_type] = (out[item.event_type] || 0) + 1;
      return out;
    }, {})).sort((a, b) => b[1] - a[1]);
    return (
      <section className="panel security-breakdown">
        <div className="panel-heading"><div><h3>Security event breakdown</h3><p>Latest {securityEvents.length} returned records; select an event type to filter the history below.</p></div><button type="button" className="text-link" onClick={() => setSecurityFilter("all")}>Show all</button></div>
        <div className="security-filter-list">
          {counts.map(([name, count]) => <button type="button" key={name} aria-pressed={securityFilter === name} onClick={() => setSecurityFilter(securityFilter === name ? "all" : name)} className="security-filter"><span>{cleanLabel(name)}</span><strong>{count}</strong><span className="security-filter-track"><i style={{width: `${count / securityEvents.length * 100}%`}}/></span></button>)}
        </div>
      </section>
    );
  }

  function renderStorageTable() {
    if (storageUsers.length === 0) {
      return <div className="empty-state">No users found.</div>;
    }

    return (
      <div className="table-wrap">
        <table className={tableClass}>
          <thead>
            <tr>
              <th>User ID</th>
              <th>Name</th>
              <th>Email</th>
              <th>Total Files</th>
              <th>Storage Used</th>
            </tr>
          </thead>
          <tbody>
            {storageUsers.map((user) => (
              <tr key={user.user_id}>
                <td>{user.user_id}</td>
                <td>{user.name || "—"}</td>
                <td>{user.email}</td>
                <td>{user.total_files}</td>
                <td>{formatSize(user.storage_bytes)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    );
  }

  function renderRecentActivity() {
    if (recentActivity.length === 0) {
      return <div className="empty-state">No recent activity found.</div>;
    }

    return (
      <div className="table-wrap">
        <table className={tableClass}>
          <thead>
            <tr>
              <th>User</th>
              <th>Action</th>
              <th>Description</th>
              <th>File</th>
              <th>Date &amp; Time (IST)</th>
            </tr>
          </thead>
          <tbody>
            {recentActivity.map((item) => (
              <tr key={item.activity_id}>
                <td>{item.user_name || item.user_email || "Unknown"}</td>
                <td>
                  <span className="soft-tag">{cleanLabel(item.action)}</span>
                </td>
                <td className="description-cell">{item.description}</td>
                <td>{item.file_name || "—"}</td>
                <td className="date-cell">{formatIST(item.created_at)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    );
  }

  function renderSecurityEvents() {
    if (securityEvents.length === 0) {
      return (
        <div className="empty-state">
          {securityError ? "Security events could not be loaded." : "No security events were returned."}
        </div>
      );
    }

    return (
      <div className="table-wrap">
        <table className={tableClass}>
          <thead>
            <tr>
              <th>Event</th>
              <th>User ID</th>
              <th>Details</th>
              <th>Attempted Email</th>
              <th>Date &amp; Time (IST)</th>
            </tr>
          </thead>
          <tbody>
            {securityEvents.filter(event => securityFilter === "all" || event.event_type === securityFilter).map((event) => {
              const suspicious =
                event.event_type.toLowerCase().includes("suspicious") ||
                event.event_type === "repeated_share_access";

              return (
                <tr key={event.id}>
                  <td>
                    <span className={suspicious ? "danger-tag" : "soft-tag"}>
                      {cleanLabel(event.event_type)}
                    </span>
                  </td>
                  <td>{event.user_id ?? "—"}</td>
                  <td className="description-cell">{event.description}</td>
                  <td>{event.attempted_email || "—"}</td>
                  <td className="date-cell">{formatIST(event.created_at)}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    );
  }

  function renderNotifications() {
    if (notifications.length === 0) {
      return (
        <div className="empty-state large-empty">
          <div className="empty-icon">♧</div>
          <strong>You're all caught up!</strong>
          <span>No administrator notifications found.</span>
        </div>
      );
    }

    return (
      <div className="notification-list">
        {notifications.map((item) => (
          <div
            key={item.id}
            className={`notification-card ${item.is_read ? "" : "unread-card"}`}
          >
            <div className="notification-symbol">
              {item.is_read ? "✓" : "●"}
            </div>

            <div className="notification-content">
              <div className="notification-heading">
                <strong>{item.title}</strong>
                {!item.is_read && <span className="new-tag">NEW</span>}
                <span className="notification-type">
                  {cleanLabel(item.notification_type)}
                </span>
              </div>

              <p>{item.message}</p>
              <span className="notification-date">
                {formatIST(item.created_at)}
              </span>
            </div>

            {!item.is_read && (
              <button
                className="small-action"
                onClick={() => markNotificationRead(item.id)}
                disabled={notificationBusy}
              >
                Mark as read
              </button>
            )}
          </div>
        ))}
      </div>
    );
  }

  function renderOverview() {
    if (!overview) return null;

    const stats = [
      {
        label: "Total Users",
        value: overview.total_users,
        detail: `${overview.active_users} enabled accounts`,
        icon: "♙",
        tone: "purple",
      },
      {
        label: "Total Files",
        value: overview.total_files,
        detail: "Files on the platform",
        icon: "▤",
        tone: "green",
      },
      {
        label: "Storage Used",
        value: formatSize(overview.total_storage_bytes),
        detail: `${overview.total_storage_mb} MB`,
        icon: "▣",
        tone: "blue",
      },
      {
        label: "Active Shares",
        value: overview.active_shares,
        detail: `${overview.total_shares} total shares`,
        icon: "↗",
        tone: "orange",
      },
      {
        label: "Total Uploads",
        value: overview.total_uploads,
        detail: "Recorded upload activities",
        icon: "↑",
        tone: "green",
      },
      {
        label: "Total Downloads",
        value: overview.total_downloads,
        detail: "Recorded download activities",
        icon: "↓",
        tone: "purple",
      },
      {
        label: "Share Accesses",
        value: overview.total_share_accesses,
        detail: "Recorded share-link accesses",
        icon: "⌁",
        tone: "blue",
      },
    ];

    return (
      <>
        <div className="stats-grid">
          {stats.slice(0, 4).map((item) => (
            <div className="stat-card" key={item.label}>
              <div className="stat-top">
                <span className="stat-label">{item.label}</span>
                <span className={`stat-icon ${item.tone}`}>{item.icon}</span>
              </div>
              <strong className="stat-value">{item.value}</strong>
              <span className="stat-detail">{item.detail}</span>
            </div>
          ))}
        </div>

        <div className="analytics-feature-grid">{renderOperationMetrics()}{renderAccessMetrics()}</div>

        <div className="overview-grid">
          <section className={cardClass}>
            <div className="panel-heading">
              <div>
                <h3>Storage by User</h3>
                <p>Users consuming platform storage</p>
              </div>
              <button
                className="text-link"
                onClick={() => setActiveSection("storage")}
              >
                View all →
              </button>
            </div>
            {renderStorageUsers()}
          </section>

          <section className={cardClass}>
            <div className="panel-heading">
              <div>
                <h3>File Type Distribution</h3>
                <p>Breakdown of uploaded file formats</p>
              </div>
              <button
                className="text-link"
                onClick={() => setActiveSection("storage")}
              >
                View all →
              </button>
            </div>
            {renderFileTypes()}
          </section>
        </div>

        <section className={cardClass + " overview-activity"}>
          <div className="panel-heading">
            <div>
              <h3>Recent Platform Activity</h3>
              <p>Latest recorded user operations</p>
            </div>
            <button
              className="text-link"
              onClick={() => setActiveSection("activity")}
            >
              View activity →
            </button>
          </div>
          {renderRecentActivity()}
        </section>
      </>
    );
  }

  return (
    <main className="admin-shell">
      <style jsx global>{`
        * {
          box-sizing: border-box;
        }

        body {
          margin: 0;
          background: #edf6f2;
          font-family: Arial, Helvetica, sans-serif;
        }

        button {
          font-family: inherit;
        }

        .admin-shell {
          min-height: 100vh;
          display: flex;
          background: #edf6f2;
          color: #263b35;
        }

        .sidebar {
          width: 255px;
          min-width: 255px;
          min-height: 100vh;
          background: linear-gradient(180deg, #173f38 0%, #204c43 100%);
          color: #fff;
          display: flex;
          flex-direction: column;
          padding: 25px 16px 18px;
          position: sticky;
          top: 0;
          height: 100vh;
          overflow-y: auto;
        }

        .brand {
          display: flex;
          align-items: center;
          gap: 12px;
          padding: 5px 9px 28px;
          border-bottom: 1px solid rgba(255,255,255,.13);
        }

        .brand-mark {
          width: 42px;
          height: 42px;
          border-radius: 13px;
          display: grid;
          place-items: center;
          background: #7b55b4;
          color: white;
          font-size: 23px;
          font-weight: 800;
          box-shadow: 0 5px 15px rgba(0,0,0,.18);
        }

        .brand-name {
          font-size: 19px;
          font-weight: 800;
          letter-spacing: .2px;
        }

        .brand-subtitle {
          color: #b9d5ca;
          font-size: 10px;
          margin-top: 4px;
          letter-spacing: 1.2px;
          text-transform: uppercase;
        }

        .side-label {
          color: #a9c7bb;
          font-size: 10px;
          letter-spacing: 1.5px;
          font-weight: 700;
          padding: 27px 12px 11px;
          text-transform: uppercase;
        }

        .side-nav {
          display: grid;
          gap: 7px;
        }

        .nav-item {
          border: 0;
          width: 100%;
          text-align: left;
          display: flex;
          align-items: center;
          gap: 12px;
          border-radius: 10px;
          padding: 12px 13px;
          color: #d6e8e0;
          background: transparent;
          cursor: pointer;
          transition: .2s ease;
        }

        .nav-item:hover {
          background: rgba(255,255,255,.09);
          color: #fff;
        }

        .nav-item.active {
          background: #7650ac;
          color: #fff;
          box-shadow: 0 5px 15px rgba(10,20,20,.15);
        }

        .nav-icon {
          width: 24px;
          text-align: center;
          font-size: 20px;
        }

        .nav-copy {
          flex: 1;
          min-width: 0;
        }

        .nav-title {
          display: block;
          font-size: 13px;
          font-weight: 700;
        }

        .nav-description {
          display: block;
          color: #b6d0c5;
          font-size: 10px;
          margin-top: 3px;
        }

        .nav-item.active .nav-description {
          color: #e8dcf8;
        }

        .nav-count {
          min-width: 21px;
          height: 21px;
          border-radius: 20px;
          padding: 0 5px;
          display: grid;
          place-items: center;
          background: #f0a35d;
          color: #382516;
          font-size: 10px;
          font-weight: 800;
        }

        .sidebar-bottom {
          margin-top: auto;
          padding-top: 20px;
        }

        .admin-profile {
          display: flex;
          align-items: center;
          gap: 10px;
          border-top: 1px solid rgba(255,255,255,.13);
          padding: 18px 7px 12px;
        }

        .profile-avatar {
          width: 36px;
          height: 36px;
          border-radius: 50%;
          display: grid;
          place-items: center;
          background: #d8e9b7;
          color: #365345;
          font-weight: 800;
        }

        .profile-name {
          font-size: 12px;
          font-weight: 700;
        }

        .profile-role {
          font-size: 10px;
          color: #b9d5ca;
          margin-top: 3px;
        }

        .main-area {
          flex: 1;
          min-width: 0;
          padding: 27px 34px 35px;
          max-width: calc(100% - 255px);
        }

        .topbar {
          display: flex;
          align-items: center;
          justify-content: space-between;
          gap: 18px;
          margin-bottom: 27px;
        }

        .page-title {
          color: #1d5145;
          font-size: 25px;
          font-weight: 800;
          margin: 0;
        }

        .page-subtitle {
          color: #788d84;
          font-size: 13px;
          margin: 7px 0 0;
        }

        .top-actions {
          display: flex;
          align-items: center;
          gap: 10px;
        }

        .icon-button {
          position: relative;
          height: 42px;
          width: 43px;
          display: grid;
          place-items: center;
          border: 1px solid #dce9e3;
          border-radius: 11px;
          background: #fff;
          color: #68469c;
          font-size: 19px;
          cursor: pointer;
        }

        .notification-dot {
          position: absolute;
          top: -6px;
          right: -5px;
          min-width: 18px;
          height: 18px;
          padding: 0 4px;
          display: grid;
          place-items: center;
          border-radius: 20px;
          background: #8056ba;
          color: #fff;
          border: 2px solid #edf6f2;
          font-size: 9px;
          font-weight: 800;
        }

        .primary-button {
          border: 0;
          background: #7450a9;
          color: white;
          padding: 11px 16px;
          border-radius: 9px;
          font-size: 12px;
          font-weight: 700;
          cursor: pointer;
          transition: .2s ease;
        }

        .primary-button:hover {
          background: #624091;
          transform: translateY(-1px);
        }

        .secondary-button {
          border: 1px solid #d6e5de;
          background: #fff;
          color: #41665a;
          padding: 10px 14px;
          border-radius: 9px;
          font-size: 12px;
          font-weight: 700;
          cursor: pointer;
        }

        .secondary-button:disabled,
        .primary-button:disabled {
          opacity: .5;
          cursor: not-allowed;
        }

        .notification-popover {
          position: absolute;
          top: 51px;
          right: 0;
          width: min(370px, calc(100vw - 30px));
          max-height: 430px;
          overflow-y: auto;
          z-index: 50;
          background: #fff;
          border: 1px solid #dce9e3;
          border-radius: 14px;
          box-shadow: 0 15px 40px rgba(25,48,43,.18);
          padding: 14px;
        }

        .popover-title {
          display: flex;
          justify-content: space-between;
          align-items: center;
          gap: 10px;
          padding-bottom: 11px;
          border-bottom: 1px solid #edf2ef;
          color: #29483e;
          font-size: 14px;
          font-weight: 800;
        }

        .popover-item {
          padding: 12px 8px;
          border-bottom: 1px solid #f0f3f2;
          border-radius: 8px;
          margin-top: 5px;
        }

        .popover-item.unread {
          background: #f6f2fb;
        }

        .popover-item strong {
          color: #29483e;
          font-size: 12px;
        }

        .popover-item p {
          color: #64766e;
          font-size: 11px;
          line-height: 1.5;
          margin: 5px 0;
        }

        .popover-item small {
          color: #93a19b;
          font-size: 10px;
        }

        .page-content {
          display: grid;
          gap: 20px;
        }

        .stats-grid {
          display: grid;
          grid-template-columns: repeat(4, minmax(0, 1fr));
          gap: 15px;
        }

        .stat-card {
          background: #fff;
          border: 1px solid #e0ebe5;
          border-radius: 14px;
          padding: 17px 18px;
          min-width: 0;
          box-shadow: 0 4px 14px rgba(30,70,55,.035);
        }

        .stat-top {
          display: flex;
          align-items: center;
          justify-content: space-between;
          gap: 8px;
        }

        .stat-label {
          color: #71847b;
          font-size: 12px;
          font-weight: 600;
        }

        .stat-icon {
          width: 33px;
          height: 33px;
          display: grid;
          place-items: center;
          border-radius: 10px;
          font-size: 17px;
          font-weight: 700;
        }

        .stat-icon.purple {
          color: #7650a9;
          background: #f0eafb;
        }

        .stat-icon.green {
          color: #39816b;
          background: #e6f3ec;
        }

        .stat-icon.blue {
          color: #4a8091;
          background: #e8f2f6;
        }

        .stat-icon.orange {
          color: #a66d35;
          background: #fff1e3;
        }

        .stat-value {
          display: block;
          color: #245b4d;
          font-size: 26px;
          margin-top: 13px;
          overflow-wrap: anywhere;
        }

        .stat-detail {
          display: block;
          color: #9aa9a1;
          font-size: 11px;
          margin-top: 5px;
        }

        .overview-grid {
          display: grid;
          grid-template-columns: repeat(2, minmax(0, 1fr));
          gap: 18px;
        }

        .panel {
          background: #fff;
          border: 1px solid #e0ebe5;
          border-radius: 15px;
          padding: 21px;
          min-width: 0;
          box-shadow: 0 4px 14px rgba(30,70,55,.035);
        }

        .overview-activity {
          margin-top: 0;
        }

        .panel-heading {
          display: flex;
          justify-content: space-between;
          align-items: center;
          gap: 12px;
          margin-bottom: 19px;
        }

        .panel-heading h3 {
          color: #285447;
          font-size: 15px;
          margin: 0;
        }

        .panel-heading p {
          color: #93a29a;
          font-size: 11px;
          margin: 5px 0 0;
        }

        .text-link {
          border: 0;
          background: transparent;
          color: #7650a9;
          font-size: 11px;
          font-weight: 800;
          cursor: pointer;
          white-space: nowrap;
        }

        .storage-list {
          display: grid;
          gap: 17px;
        }

        .storage-user-top {
          display: flex;
          align-items: center;
          gap: 10px;
          margin-bottom: 9px;
          min-width: 0;
        }

        .user-avatar,
        .file-avatar {
          width: 34px;
          height: 34px;
          flex-shrink: 0;
          border-radius: 10px;
          display: grid;
          place-items: center;
          background: #e6f3ec;
          color: #3c816a;
          font-size: 13px;
          font-weight: 800;
        }

        .file-avatar {
          background: #f0eafb;
          color: #7650a9;
          font-size: 18px;
        }

        .storage-user-info {
          display: grid;
          gap: 3px;
          flex: 1;
          min-width: 0;
        }

        .storage-user-info strong {
          color: #385a4e;
          font-size: 12px;
        }

        .storage-user-info span {
          color: #9aa8a0;
          font-size: 10px;
          overflow-wrap: anywhere;
        }

        .storage-value {
          color: #55766a;
          font-size: 11px;
          white-space: nowrap;
        }

        .progress-track {
          height: 7px;
          border-radius: 20px;
          background: #edf3ef;
          overflow: hidden;
        }

        .progress-fill {
          height: 100%;
          border-radius: 20px;
        }

        .green-fill {
          background: linear-gradient(90deg, #62b393, #39836c);
        }

        .purple-fill {
          background: linear-gradient(90deg, #a58ad0, #7650a9);
        }

        .small-muted {
          display: block;
          color: #9aa8a0;
          font-size: 10px;
          margin-top: 6px;
        }

        .empty-state {
          border: 1px dashed #dce8e1;
          background: #f8fbf9;
          color: #899b91;
          border-radius: 11px;
          padding: 24px 15px;
          text-align: center;
          font-size: 12px;
        }

        .large-empty {
          padding: 60px 20px;
          display: grid;
          justify-items: center;
          gap: 10px;
        }

        .large-empty strong {
          color: #3e6658;
          font-size: 15px;
        }

        .large-empty span {
          color: #92a198;
          font-size: 12px;
        }

        .empty-icon {
          width: 54px;
          height: 54px;
          display: grid;
          place-items: center;
          border-radius: 17px;
          background: #f0eafb;
          color: #7650a9;
          font-size: 26px;
        }

        .table-wrap {
          width: 100%;
          overflow-x: auto;
          border: 1px solid #e9efeb;
          border-radius: 10px;
        }

        .data-table {
          width: 100%;
          border-collapse: collapse;
          min-width: 680px;
        }

        .data-table th {
          background: #f0f7f3;
          color: #527064;
          font-size: 11px;
          font-weight: 700;
          text-align: left;
          padding: 13px 14px;
          white-space: nowrap;
        }

        .data-table td {
          color: #536b60;
          font-size: 11px;
          padding: 13px 14px;
          border-top: 1px solid #edf2ef;
          vertical-align: top;
        }

        .data-table tbody tr:hover {
          background: #fafcfb;
        }

        .description-cell {
          min-width: 210px;
          max-width: 330px;
          overflow-wrap: anywhere;
        }

        .date-cell {
          white-space: nowrap;
        }

        .soft-tag,
        .danger-tag {
          display: inline-block;
          padding: 5px 8px;
          border-radius: 6px;
          background: #edf5f0;
          color: #527566;
          font-size: 10px;
          font-weight: 700;
          white-space: nowrap;
        }

        .danger-tag {
          background: #fff0ed;
          color: #b44436;
        }

        .activity-grid {
          display: grid;
          grid-template-columns: repeat(3, minmax(0, 1fr));
          gap: 14px;
        }

        .activity-card {
          border: 1px solid #e7eee9;
          background: #f8fbf9;
          border-radius: 12px;
          padding: 17px;
        }

        .activity-card span {
          display: block;
          color: #758b80;
          font-size: 11px;
        }

        .activity-card strong {
          display: block;
          color: #2f705b;
          font-size: 25px;
          margin: 9px 0 12px;
        }

        .notification-list {
          display: grid;
          gap: 11px;
        }

        .notification-card {
          display: flex;
          align-items: flex-start;
          gap: 13px;
          padding: 16px;
          border: 1px solid #e4ece7;
          border-radius: 12px;
          background: #fff;
        }

        .notification-card.unread-card {
          background: #f8f5fc;
          border-color: #e8ddf5;
        }

        .notification-symbol {
          width: 32px;
          height: 32px;
          flex-shrink: 0;
          display: grid;
          place-items: center;
          border-radius: 10px;
          background: #e9f3ed;
          color: #4c866c;
          font-size: 13px;
        }

        .unread-card .notification-symbol {
          background: #eee6f8;
          color: #7650a9;
        }

        .notification-content {
          flex: 1;
          min-width: 0;
        }

        .notification-heading {
          display: flex;
          align-items: center;
          flex-wrap: wrap;
          gap: 8px;
        }

        .notification-heading strong {
          color: #355a4d;
          font-size: 13px;
        }

        .new-tag {
          background: #e9e0f5;
          color: #704ba2;
          border-radius: 20px;
          padding: 3px 7px;
          font-size: 9px;
          font-weight: 800;
        }

        .notification-type {
          color: #96a59d;
          font-size: 10px;
        }

        .notification-content p {
          color: #63776d;
          font-size: 12px;
          line-height: 1.6;
          margin: 7px 0;
          overflow-wrap: anywhere;
        }

        .notification-date {
          color: #9aa8a0;
          font-size: 10px;
        }

        .small-action {
          border: 1px solid #e0d5ef;
          border-radius: 7px;
          padding: 7px 10px;
          color: #704ba2;
          background: #fff;
          font-size: 10px;
          font-weight: 700;
          white-space: nowrap;
          cursor: pointer;
        }

        .security-summary {
          display: grid;
          grid-template-columns: repeat(3, minmax(0, 1fr));
          gap: 14px;
          margin-bottom: 20px;
        }

        .security-stat {
          border-radius: 12px;
          padding: 17px;
          background: #fff;
          border: 1px solid #e5ece7;
        }

        .security-stat.warning {
          background: #fff8f5;
          border-color: #f4e3dd;
        }

        .security-stat span {
          color: #7d8d85;
          font-size: 11px;
        }

        .security-stat strong {
          display: block;
          margin-top: 9px;
          color: #315f50;
          font-size: 26px;
        }

        .security-stat.warning strong {
          color: #b44436;
        }

        .inline-error,
        .page-error {
          border: 1px solid #f3c8c2;
          background: #fff3f1;
          color: #a83d32;
          padding: 12px 14px;
          border-radius: 9px;
          font-size: 12px;
          line-height: 1.5;
        }

        .page-error {
          margin-bottom: 18px;
        }

        .loading-state {
          background: #fff;
          border: 1px solid #e0ebe5;
          border-radius: 14px;
          padding: 35px;
          color: #668075;
          text-align: center;
          font-size: 13px;
        }

        .page-footer {
          color: #9aaba2;
          text-align: center;
          font-size: 10px;
          padding: 25px 0 0;
        }

        @media (max-width: 1150px) {
          .stats-grid {
            grid-template-columns: repeat(3, minmax(0, 1fr));
          }

          .main-area {
            padding: 24px;
          }
        }

        @media (max-width: 850px) {
          .sidebar {
            width: 205px;
            min-width: 205px;
          }

          .main-area {
            max-width: calc(100% - 205px);
            padding: 20px;
          }

          .stats-grid {
            grid-template-columns: repeat(2, minmax(0, 1fr));
          }

          .overview-grid {
            grid-template-columns: 1fr;
          }
        }

        @media (max-width: 620px) {
          .admin-shell {
            display: block;
          }

          .sidebar {
            position: relative;
            width: 100%;
            min-width: 0;
            height: auto;
            min-height: 0;
            padding: 14px;
          }

          .brand {
            padding: 3px 5px 13px;
          }

          .side-label {
            padding: 15px 5px 8px;
          }

          .side-nav {
            display: flex;
            overflow-x: auto;
            padding-bottom: 5px;
            gap: 7px;
          }

          .nav-item {
            width: auto;
            min-width: 112px;
            padding: 10px;
            gap: 7px;
          }

          .nav-icon {
            width: auto;
          }

          .nav-description,
          .sidebar-bottom {
            display: none;
          }

          .main-area {
            max-width: 100%;
            padding: 20px 14px;
          }

          .topbar {
            align-items: flex-start;
          }

          .page-title {
            font-size: 21px;
          }

          .page-subtitle {
            max-width: 230px;
            line-height: 1.5;
          }

          .stats-grid {
            grid-template-columns: repeat(2, minmax(0, 1fr));
            gap: 10px;
          }

          .stat-card {
            padding: 13px;
          }

          .stat-value {
            font-size: 21px;
          }

          .security-summary,
          .activity-grid {
            grid-template-columns: 1fr;
          }

          .panel {
            padding: 15px;
          }

          .notification-card {
            flex-wrap: wrap;
          }

          .small-action {
            margin-left: 45px;
          }
        }

        @media (max-width: 380px) {
          .stats-grid {
            grid-template-columns: 1fr;
          }

          .top-actions {
            gap: 6px;
          }

          .primary-button {
            padding: 10px;
          }
        }

        /* TrustShare admin workspace — calm, premium and consistent with the user dashboard */
        body { background:#f5f6fb !important; color:#282740; }
        .admin-shell {
          background:
            radial-gradient(circle at 92% 4%,rgba(224,219,255,.5),transparent 27rem),
            radial-gradient(circle at 12% 8%,rgba(222,240,232,.52),transparent 25rem),
            linear-gradient(135deg,#f4f5fb 0%,#f8f9fc 58%,#f1f6f5 100%) !important;
          color:#292840 !important;
        }
        .admin-shell .sidebar {
          width:270px; min-width:270px;
          background:linear-gradient(165deg,#24233f 0%,#302b50 58%,#39345c 100%) !important;
          border-right:1px solid rgba(255,255,255,.08);
          box-shadow:14px 0 40px rgba(37,35,65,.10);
          padding:27px 18px 20px;
        }
        .admin-shell .brand { border-bottom-color:rgba(255,255,255,.13); padding:5px 9px 25px; }
        .admin-shell .brand-mark {
          background:linear-gradient(145deg,#8a79e4,#6552c7) !important;
          border:1px solid rgba(255,255,255,.24); border-radius:14px;
          box-shadow:0 9px 22px rgba(15,12,40,.28);
        }
        .admin-shell .brand-name { letter-spacing:-.025em; }
        .admin-shell .brand-subtitle { color:#c2bce9 !important; letter-spacing:1.35px; }
        .admin-shell .side-label { color:#b8b0e9 !important; padding:25px 12px 12px; }
        .admin-shell .nav-item {
          min-height:48px; border:1px solid transparent; border-radius:13px;
          padding:11px 13px; color:#d7d5e8; transition:all .18s ease;
        }
        .admin-shell .nav-item:hover { color:#fff; background:rgba(255,255,255,.085); transform:translateX(2px); }
        .admin-shell .nav-item.active {
          color:#fff; background:linear-gradient(110deg,#7160d1,#8474df) !important;
          border-color:rgba(255,255,255,.16); box-shadow:0 9px 20px rgba(13,10,40,.22);
        }
        .admin-shell .nav-description { color:#bcb9d2 !important; }
        .admin-shell .nav-item.active .nav-description { color:#f0edff !important; }
        .admin-shell .nav-count { background:#f2c28d !important; color:#51391e !important; }
        .admin-shell .admin-profile { border-top-color:rgba(255,255,255,.14); }
        .admin-shell .profile-avatar { background:#e5e0ff; color:#5545ae; }
        .admin-shell .profile-role { color:#c2bce9 !important; }
        .admin-shell .main-area { padding:30px clamp(20px,3vw,42px) 42px; max-width:calc(100% - 270px); }
        .admin-shell .topbar {
          position:relative; padding:17px 20px; margin-bottom:25px;
          border:1px solid rgba(255,255,255,.9); border-radius:19px;
          background:rgba(255,255,255,.82); box-shadow:0 9px 26px rgba(42,39,76,.055);
          backdrop-filter:blur(18px);
        }
        .admin-shell .page-title { color:#292740 !important; font-size:26px; letter-spacing:-.04em; }
        .admin-shell .page-subtitle { color:#77768d !important; }
        .admin-shell .icon-button {
          width:44px; height:44px; border:1px solid #e5e2f0;
          border-radius:13px; background:#f7f6ff; color:#6755c8;
          transition:all .18s ease;
        }
        .admin-shell .icon-button:hover { background:#efedff; border-color:#d7d1fa; transform:translateY(-2px); }
        .admin-shell .notification-dot { background:#dc6b79 !important; border-color:#fff; }
        .admin-shell .primary-button {
          background:linear-gradient(120deg,#6755c8,#8272df) !important;
          border-radius:11px; box-shadow:0 7px 16px rgba(103,85,200,.18);
        }
        .admin-shell .primary-button:hover { background:#5545b4 !important; }
        .admin-shell .secondary-button {
          border:1px solid #e2e0ed !important; background:#fff !important;
          color:#5c567b !important; border-radius:11px;
        }
        .admin-shell .secondary-button:hover { background:#f5f3ff !important; border-color:#d6d0f6 !important; }
        .admin-shell .panel,.admin-shell .stat-card,.admin-shell .activity-card,
        .admin-shell .security-stat,.admin-shell .notification-card {
          border:1px solid #e7e5f0 !important; border-radius:18px !important;
          background:rgba(255,255,255,.94) !important;
          box-shadow:0 9px 26px rgba(41,38,75,.055) !important;
        }
        .admin-shell .panel { padding:22px; }
        .admin-shell .panel-heading h3 { color:#2b2946 !important; letter-spacing:-.025em; }
        .admin-shell .panel-heading p { color:#85849a !important; }
        .admin-shell .stat-card {
          position:relative; overflow:hidden; padding:19px 20px;
          transition:transform .18s ease,box-shadow .18s ease;
        }
        .admin-shell .stat-card:hover { transform:translateY(-3px); box-shadow:0 15px 30px rgba(41,38,75,.09) !important; }
        .admin-shell .stat-card:before {
          content:""; position:absolute; left:0; top:0; bottom:0; width:4px;
          background:linear-gradient(180deg,#8b7ce0,#6654c7);
        }
        .admin-shell .stat-label,.admin-shell .stat-detail { color:#77768d !important; }
        .admin-shell .stat-value { color:#302d50 !important; font-size:28px; letter-spacing:-.04em; }
        .admin-shell .stat-icon { border-radius:12px; background:#f0edff !important; color:#6755c8 !important; }
        .admin-shell .stat-icon.green { background:#edf6f0 !important; color:#4f8062 !important; }
        .admin-shell .stat-icon.orange { background:#fbf1e8 !important; color:#ad7642 !important; }
        .admin-shell .stat-icon.blue { background:#eef2fb !important; color:#6575a9 !important; }
        .admin-shell .stat-icon.purple { background:#f0edff !important; color:#6755c8 !important; }
        .admin-shell .overview-grid { gap:18px; }
        .admin-shell .activity-card { padding:17px; box-shadow:none !important; background:#fbfaff !important; }
        .admin-shell .activity-card strong { color:#6755c8 !important; }
        .admin-shell .progress-track { background:#eeedf5 !important; }
        .admin-shell .progress-fill { background:linear-gradient(90deg,#7665d3,#a296e8) !important; }
        .admin-shell .green-fill,.admin-shell .purple-fill { background:linear-gradient(90deg,#7665d3,#a296e8) !important; }
        .admin-shell .text-link { color:#6755c8 !important; }
        .admin-shell .text-link:hover { color:#493b9f !important; }
        .admin-shell .table-wrap,.admin-shell .data-table { border-color:#e9e7f0 !important; border-radius:13px; }
        .admin-shell table { border-collapse:separate; border-spacing:0; }
        .admin-shell thead th { background:#f2f0fb !important; color:#5b5779 !important; }
        .admin-shell tbody td { border-color:#efedf4 !important; color:#56556b !important; }
        .admin-shell tbody tr:hover { background:#f8f7ff !important; }
        .admin-shell .notification-popover {
          border:1px solid #e6e3f0; border-radius:17px;
          box-shadow:0 22px 55px rgba(35,32,68,.18);
        }
        .admin-shell .popover-title { color:#302d50; }
        .admin-shell .popover-item.unread { background:#f5f3ff; border-radius:11px; }
        .admin-shell .notification-card { padding:17px; }
        .admin-shell .page-error,.admin-shell .inline-error {
          border-radius:13px; border:1px solid #f0d4d8; background:#fff6f6;
        }
        .admin-shell .loading-state,.admin-shell .empty-state {
          border:1px solid #e7e5f0; border-radius:16px; background:rgba(255,255,255,.9);
          color:#77768d;
        }
        .admin-shell button:focus-visible { outline:3px solid rgba(103,85,200,.25); outline-offset:2px; }
        @media (max-width:850px) {
          .admin-shell .sidebar { width:220px; min-width:220px; }
          .admin-shell .main-area { max-width:calc(100% - 220px); }
        }
        @media (max-width:620px) {
          .admin-shell .sidebar { background:linear-gradient(165deg,#24233f,#39345c) !important; }
          .admin-shell .main-area { max-width:100%; padding:16px 12px 30px; }
          .admin-shell .topbar { padding:14px; border-radius:16px; }
          .admin-shell .panel { padding:15px; }
        }

        /* TrustShare Admin — cohesive teal, plum and violet visual identity */
        body { background:#eaf7f1 !important; color:#263b33; }
        .admin-shell {
          background:
            radial-gradient(circle at 8% 4%,rgba(190,230,211,.48),transparent 28rem),
            radial-gradient(circle at 94% 12%,rgba(204,235,229,.5),transparent 30rem),
            linear-gradient(135deg,#eaf7f1 0%,#f4faf7 52%,#eaf4f5 100%) !important;
          color:#263b33 !important;
        }
        .admin-shell .sidebar {
          width:270px; min-width:270px;
          background:linear-gradient(165deg,#282640 0%,#332e52 58%,#403963 100%) !important;
          border-right:1px solid rgba(255,255,255,.1);
          box-shadow:12px 0 34px rgba(38,45,57,.10);
          padding:27px 18px 20px;
        }
        .admin-shell .brand { border-bottom-color:rgba(255,255,255,.14); padding:5px 9px 25px; }
        .admin-shell .brand-mark {
          background:linear-gradient(145deg,#7b6bd6,#5948bd) !important;
          border:1px solid rgba(255,255,255,.22); border-radius:14px;
          box-shadow:0 8px 20px rgba(15,12,40,.25);
        }
        .admin-shell .brand-subtitle { color:#c7c2e9 !important; }
        .admin-shell .side-label { color:#bdb7e7 !important; }
        .admin-shell .nav-item { color:#e0deee; border:1px solid transparent; border-radius:12px; min-height:47px; }
        .admin-shell .nav-item:hover { color:#fff; background:rgba(255,255,255,.09); transform:translateX(2px); }
        .admin-shell .nav-item.active {
          color:#fff; background:linear-gradient(110deg,#6255bf,#796bd3) !important;
          border-color:rgba(255,255,255,.15); box-shadow:0 8px 18px rgba(15,12,40,.2);
        }
        .admin-shell .nav-description { color:#c4c1d9 !important; }
        .admin-shell .nav-item.active .nav-description { color:#f1efff !important; }
        .admin-shell .nav-count { background:#dcefe7 !important; color:#356b5b !important; }
        .admin-shell .admin-profile { border-top-color:rgba(255,255,255,.14); }
        .admin-shell .profile-avatar { background:#d9eee5; color:#397260; }
        .admin-shell .profile-role { color:#c7c2e9 !important; }
        .admin-shell .main-area { padding:30px clamp(20px,3vw,42px) 42px; max-width:calc(100% - 270px); }
        .admin-shell .topbar {
          position:relative; padding:17px 20px; margin-bottom:25px;
          border:1px solid rgba(255,255,255,.92); border-radius:19px;
          background:rgba(255,255,255,.84); box-shadow:0 9px 26px rgba(40,76,59,.07);
          backdrop-filter:blur(16px);
        }
        .admin-shell .page-title { color:#5145cd !important; font-size:26px; letter-spacing:-.04em; }
        .admin-shell .page-subtitle { color:#718078 !important; }
        .admin-shell .icon-button { border:1px solid #dcebe3; border-radius:13px; background:#f1f8f5; color:#5145cd; }
        .admin-shell .icon-button:hover { background:#e6f3ed; border-color:#c6e2d6; transform:translateY(-2px); }
        .admin-shell .notification-dot { background:#d66b79 !important; border-color:#fff; }
        .admin-shell .primary-button {
          background:linear-gradient(120deg,#5945c7,#7664d8) !important;
          border-radius:11px; box-shadow:0 7px 16px rgba(89,69,199,.19);
        }
        .admin-shell .primary-button:hover { background:#4633aa !important; }
        .admin-shell .secondary-button { border:1px solid #dcebe3 !important; background:#fff !important; color:#477363 !important; border-radius:11px; }
        .admin-shell .secondary-button:hover { background:#eff8f3 !important; border-color:#c9e3d7 !important; }
        .admin-shell .panel,.admin-shell .stat-card,.admin-shell .activity-card,
        .admin-shell .security-stat,.admin-shell .notification-card {
          border:1px solid #deebe4 !important; border-radius:18px !important;
          background:rgba(255,255,255,.95) !important;
          box-shadow:0 9px 26px rgba(40,76,59,.055) !important;
        }
        .admin-shell .panel { padding:22px; }
        .admin-shell .panel-heading h3 { color:#2d463b !important; letter-spacing:-.025em; }
        .admin-shell .panel-heading p { color:#829188 !important; }
        .admin-shell .stat-card { position:relative; overflow:hidden; padding:19px 20px; transition:transform .18s ease,box-shadow .18s ease; }
        .admin-shell .stat-card:hover { transform:translateY(-3px); box-shadow:0 15px 30px rgba(40,76,59,.09) !important; }
        .admin-shell .stat-card:before { content:""; position:absolute; left:0; top:0; bottom:0; width:4px; background:linear-gradient(180deg,#62b7a0,#5945c7); }
        .admin-shell .stat-label,.admin-shell .stat-detail { color:#718078 !important; }
        .admin-shell .stat-value { color:#29483b !important; font-size:28px; letter-spacing:-.04em; }
        .admin-shell .stat-icon { border-radius:12px; background:#f0edff !important; color:#5945c7 !important; }
        .admin-shell .stat-icon.green { background:#e5f4ec !important; color:#39816b !important; }
        .admin-shell .stat-icon.orange { background:#fbf1e8 !important; color:#ad7642 !important; }
        .admin-shell .stat-icon.blue { background:#e7f3f4 !important; color:#438b91 !important; }
        .admin-shell .stat-icon.purple { background:#f0edff !important; color:#5945c7 !important; }
        .admin-shell .activity-card { padding:17px; box-shadow:none !important; background:#f8fcfa !important; }
        .admin-shell .activity-card strong { color:#4f8876 !important; }
        .admin-shell .progress-track { background:#e8f1ec !important; }
        .admin-shell .progress-fill { background:linear-gradient(90deg,#48a88f,#786bd3) !important; }
        .admin-shell .green-fill { background:linear-gradient(90deg,#48a88f,#7bc5ad) !important; }
        .admin-shell .purple-fill { background:linear-gradient(90deg,#7665d3,#a296e8) !important; }
        .admin-shell .text-link { color:#5945c7 !important; }
        .admin-shell .text-link:hover { color:#4633aa !important; }
        .admin-shell .table-wrap,.admin-shell .data-table { border-color:#deebe4 !important; border-radius:13px; }
        .admin-shell table { border-collapse:separate; border-spacing:0; }
        .admin-shell thead th { background:linear-gradient(90deg,#edf7f2,#f1efff) !important; color:#526b60 !important; }
        .admin-shell tbody td { border-color:#edf2ef !important; color:#586c61 !important; }
        .admin-shell tbody tr:hover { background:#f4faf7 !important; }
        .admin-shell .notification-popover { border:1px solid #dcebe3; border-radius:17px; box-shadow:0 22px 55px rgba(35,55,48,.16); }
        .admin-shell .popover-title { color:#29483b; }
        .admin-shell .popover-item.unread { background:#eef7f2; border-radius:11px; }
        .admin-shell .notification-card { padding:17px; }
        .admin-shell .page-error,.admin-shell .inline-error { border-radius:13px; border:1px solid #f0d4d8; background:#fff6f6; }
        .admin-shell .loading-state,.admin-shell .empty-state { border:1px solid #deebe4; border-radius:16px; background:rgba(255,255,255,.92); color:#718078; }
        .admin-shell input:focus,.admin-shell select:focus { border-color:#62a995 !important; box-shadow:0 0 0 3px rgba(72,168,143,.13) !important; }
        .admin-shell button:focus-visible { outline:3px solid rgba(89,69,199,.23); outline-offset:2px; }
        @media (max-width:850px) { .admin-shell .sidebar { width:220px; min-width:220px; } .admin-shell .main-area { max-width:calc(100% - 220px); } }
        @media (max-width:620px) { .admin-shell .sidebar { background:linear-gradient(165deg,#282640,#403963) !important; } .admin-shell .main-area { max-width:100%; padding:16px 12px 30px; } .admin-shell .topbar { padding:14px; border-radius:16px; } .admin-shell .panel { padding:15px; } }

        /* Notification dropdown layering fix: keep it above overview cards */
        .admin-shell .main-area {
          position: relative !important;
          isolation: isolate;
        }
        .admin-shell .topbar {
          position: relative !important;
          z-index: 1000 !important;
          isolation: isolate;
        }
        .admin-shell .top-actions {
          position: relative !important;
          z-index: 1001 !important;
        }
        .admin-shell .notification-anchor {
          position: relative !important;
          z-index: 1002 !important;
        }
        .admin-shell .notification-popover {
          position: absolute !important;
          z-index: 2000 !important;
          top: 51px;
          right: 0;
        }
        .admin-shell .page-content {
          position: relative;
          z-index: 1;
        }


        /* Final analytics visual system */
        .admin-shell { background:linear-gradient(135deg,#e9f5ef,#f5f9f7 52%,#e6f1ee) !important; font-family:var(--font-geist-sans),system-ui,sans-serif; }
        .admin-shell .sidebar { width:248px; min-width:248px; background:#25283e !important; padding:25px 17px 20px; }
        .admin-shell .brand-mark { background:#6454cb !important; box-shadow:none; }
        .admin-shell .brand-name { font-size:19px; letter-spacing:-.3px; }
        .admin-shell .brand-subtitle { text-transform:none; font-size:11px; letter-spacing:0; }
        .admin-shell .side-label { letter-spacing:.06em; font-size:11px; }
        .admin-shell .nav-item.active { background:#6454cb !important; }
        .admin-shell .nav-title { font-size:13px; }
        .admin-shell .nav-description { font-size:11px; }
        .admin-shell .main-area { max-width:calc(100% - 248px); padding:24px clamp(17px,2.5vw,34px) 40px; }
        .admin-shell .topbar { background:#fff; border:1px solid #dcebe3; padding:17px 19px; border-radius:16px; margin-bottom:22px; flex-wrap:wrap; box-shadow:0 5px 22px #203b3609; }
        .admin-shell .page-title { color:#243e36 !important; font-size:26px; font-weight:800; letter-spacing:-1px; }
        .admin-shell .page-subtitle { color:#5d6f65 !important; font-size:13px; }
        .admin-shell .top-actions { flex-wrap:wrap; gap:8px; }
        .admin-shell .primary-button,.admin-shell .secondary-button { font-size:12px; border-radius:10px; font-weight:650; }
        .admin-shell .primary-button { background:#5748c7 !important; box-shadow:none; }
        .admin-shell .admin-signout { color:#a34855 !important; }
        .admin-shell .icon-button { background:#f1f6f3; }
        .admin-shell .stats-grid { gap:12px; grid-template-columns:repeat(4,minmax(0,1fr)); }
        .admin-shell .stat-card { border-radius:15px !important; padding:17px; border:1px solid #dcebe4 !important; box-shadow:0 4px 12px #203b3609 !important; }
        .admin-shell .stat-card:before { left:16px; right:16px; top:0; bottom:auto; height:3px; width:auto; border-radius:0 0 4px 4px; background:#6454cb; }
        .admin-shell .stat-card:nth-child(2):before { background:#238a83; }
        .admin-shell .stat-card:nth-child(3):before { background:#4a74a9; }
        .admin-shell .stat-card:nth-child(4):before { background:#a17d45; }
        .admin-shell .stat-value { font-size:clamp(23px,2.3vw,30px); color:#253d35 !important; font-variant-numeric:tabular-nums; }
        .admin-shell .stat-label { font-size:12px; font-weight:650; color:#546960 !important; }
        .admin-shell .stat-detail { font-size:11px; color:#586f65 !important; }
        .admin-shell .panel { padding:20px; border-radius:16px !important; box-shadow:0 5px 20px #203b3609 !important; }
        .admin-shell .panel-heading h3 { font-size:17px; font-weight:750; color:#243e36 !important; }
        .admin-shell .panel-heading p { font-size:12px; color:#5e7167 !important; line-height:1.45; }
        .admin-shell .panel-heading { align-items:flex-start; gap:10px; }
        .admin-shell .text-link { font-size:12px; }
        .admin-shell .analytics-feature-grid { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:16px; }
        .admin-shell .overview-grid { gap:16px; align-items:start; }
        .admin-shell .operation-chart { display:grid; gap:18px; padding:5px 0 0; }
        .admin-shell .operation-row>div:first-child { display:flex; justify-content:space-between; align-items:center; gap:12px; color:#435b50; font-size:13px; margin-bottom:8px; }
        .admin-shell .operation-row strong { font-size:17px; color:#253b33; font-variant-numeric:tabular-nums; }
        .admin-shell .operation-track,.admin-shell .access-track { height:12px; overflow:hidden; background:#edf1ef; border-radius:4px; }
        .admin-shell .operation-track span,.admin-shell .access-track span { display:block; height:100%; border-radius:4px; }
        .admin-shell .chart-footnote { margin:16px 0 0; font-size:11px; color:#62766b; line-height:1.5; }
        .admin-shell .access-metrics { min-height:100%; }
        .admin-shell .access-row + .access-row { margin-top:20px; }
        .admin-shell .access-row-top { display:flex; justify-content:space-between; align-items:center; gap:12px; margin-bottom:10px; }
        .admin-shell .access-row-top strong { display:block; font-size:13px; color:#30483b; }
        .admin-shell .access-row-top small { display:block; font-size:11px; color:#627369; margin-top:3px; }
        .admin-shell .access-row-top b { font-size:22px; color:#2e493d; white-space:nowrap; font-variant-numeric:tabular-nums; }
        .admin-shell .access-row-top b span { font-size:13px; font-weight:600; color:#627369; }
        .admin-shell .access-track { height:11px; }
        .admin-shell .access-legend { display:flex; justify-content:space-between; gap:10px; font-size:11px; margin-top:6px; color:#52675d; }
        .admin-shell .chart-switch { display:inline-flex; flex-wrap:wrap; align-items:center; padding:3px; background:#eff4f2; border:1px solid #e1ebe6; border-radius:9px; gap:3px; margin-bottom:15px; }
        .admin-shell .chart-switch button { background:transparent; color:#52665c; border:0; font-size:12px; font-weight:650; padding:7px 11px; border-radius:7px; cursor:pointer; }
        .admin-shell .chart-switch button[aria-pressed="true"] { color:#5545c0; background:white; box-shadow:0 1px 5px #203b3614; }
        .admin-shell .distribution-layout { display:grid; grid-template-columns:minmax(108px,155px) minmax(0,1fr); align-items:center; gap:18px; }
        .admin-shell .analytics-donut { aspect-ratio:1; width:100%; max-width:155px; border-radius:50%; display:grid; place-items:center; margin:auto; box-shadow:inset 0 0 0 1px #172c3010; }
        .admin-shell .donut-center { width:68%; aspect-ratio:1; border-radius:50%; background:#fff; display:flex; flex-direction:column; justify-content:center; align-items:center; padding:8px; text-align:center; }
        .admin-shell .donut-center strong { font-size:clamp(14px,1.6vw,21px); font-weight:800; color:#253d35; font-variant-numeric:tabular-nums; max-width:100%; overflow-wrap:anywhere; line-height:1.15; }
        .admin-shell .donut-center span { text-align:center; font-size:10px; margin-top:4px; color:#627369; }
        .admin-shell .chart-legend { display:grid; gap:12px; margin:0; padding:0; list-style:none; }
        .admin-shell .chart-legend li { display:grid; grid-template-columns:9px minmax(0,1fr) auto auto; align-items:center; gap:6px; font-size:11px; color:#455d51; }
        .admin-shell .legend-dot { width:9px; height:9px; border-radius:50%; }
        .admin-shell .legend-name { overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
        .admin-shell .chart-legend strong { color:#283c33; white-space:nowrap; }
        .admin-shell .chart-legend small { font-size:10px; color:#61756a; text-align:right; }
        .admin-shell .chart-details { border-top:1px solid #e4ece7; margin-top:18px; padding-top:12px; color:#536a60; font-size:12px; }
        .admin-shell .chart-details summary { cursor:pointer; font-weight:650; color:#5b4bc8; }
        .admin-shell .format-detail-list { display:grid; gap:10px; padding:0; margin:12px 0 0; list-style:none; }
        .admin-shell .format-detail-list li { display:flex; flex-wrap:wrap; gap:8px; justify-content:space-between; overflow-wrap:anywhere; }
        .admin-shell .format-detail-list li strong { color:#344e40; font-weight:650; }
        .admin-shell .security-filter-list { display:grid; grid-template-columns:repeat(auto-fit,minmax(145px,1fr)); gap:10px; }
        .admin-shell .security-filter { display:grid; grid-template-columns:1fr auto; align-items:center; text-align:left; gap:10px; border:1px solid #dcebe4; border-radius:12px; background:#f8fbf9; color:#354d40; padding:12px; font-size:12px; cursor:pointer; }
        .admin-shell .security-filter strong { color:#263c32; font-size:20px; }
        .admin-shell .security-filter[aria-pressed="true"] { background:#efecff; border-color:#b0a4e9; color:#5142bc; }
        .admin-shell .security-filter-track { grid-column:1/-1; height:6px; background:#e1e8e3; border-radius:3px; overflow:hidden; }
        .admin-shell .security-filter-track i { display:block; height:100%; background:#7767d1; }
        .admin-shell .data-table th,.admin-shell .data-table td { font-size:12px; }
        .admin-shell .data-table th { background:#eff4f1 !important; color:#344d40 !important; }
        .admin-shell .data-table td { color:#3b5147 !important; }
        .admin-shell .storage-user-info strong { font-size:13px; }
        .admin-shell .storage-user-info span,.admin-shell .storage-value,.admin-shell .small-muted { color:#546e61; font-size:11px; }
        @media(max-width:1180px) { .admin-shell .distribution-layout { grid-template-columns:1fr; gap:14px; } .admin-shell .analytics-donut { max-width:145px; } }
        @media(max-width:1000px) { .admin-shell .stats-grid { grid-template-columns:repeat(2,minmax(0,1fr)); } .admin-shell .analytics-feature-grid,.admin-shell .overview-grid { grid-template-columns:1fr; } .admin-shell .distribution-layout { grid-template-columns:minmax(118px,155px) 1fr; } }
        @media(max-width:850px) { .admin-shell .sidebar { width:210px; min-width:210px; } .admin-shell .main-area { max-width:calc(100% - 210px); } }
        @media(max-width:620px) { .admin-shell .sidebar { width:100%; min-width:0; padding:13px; height:auto; min-height:0; } .admin-shell .main-area { width:100%; max-width:100%; padding:13px; } .admin-shell .topbar { gap:13px; padding:15px; } .admin-shell .page-subtitle { max-width:unset; } .admin-shell .panel { padding:16px; } .admin-shell .distribution-layout { grid-template-columns:1fr; } .admin-shell .stats-grid { gap:10px; } .admin-shell .stat-card { padding:13px; } .admin-shell .stat-value { font-size:22px; } .admin-shell .notification-popover { right:auto; left:0; max-width:calc(100vw - 56px); } }
        @media(max-width:620px) { .admin-shell .side-nav { display:flex; flex-wrap:wrap; overflow:visible; gap:6px; } .admin-shell .nav-item { min-width:0; width:auto; flex:0 0 auto; min-height:40px; padding:8px 10px; } }
        @media(max-width:350px) { .admin-shell .stats-grid { grid-template-columns:1fr; } }

      `}</style>

      <aside className="sidebar">
        <div className="brand">
          <div className="brand-mark">T</div>
          <div>
            <div className="brand-name">TrustShare</div>
            <div className="brand-subtitle">Admin Workspace</div>
          </div>
        </div>

        <div className="side-label">Workspace</div>

        <nav className="side-nav" aria-label="Admin sections">
          {navigation.map((item) => (
            <button
              key={item.id}
              aria-label={item.label}
              aria-current={activeSection === item.id ? "page" : undefined}
              className={`nav-item ${
                activeSection === item.id ? "active" : ""
              }`}
              onClick={() => {
                setActiveSection(item.id);
                setNotificationOpen(false);
                if (item.id === "notifications") refreshNotifications();
              }}
            >
              <span className="nav-icon">{item.icon}</span>
              <span className="nav-copy">
                <span className="nav-title">{item.label}</span>
                <span className="nav-description">{item.description}</span>
              </span>
              {item.id === "notifications" && unreadCount > 0 && (
                <span className="nav-count">
                  {unreadCount > 99 ? "99+" : unreadCount}
                </span>
              )}
            </button>
          ))}
        </nav>

        <div className="sidebar-bottom">
          <div className="admin-profile">
            <div className="profile-avatar">A</div>
            <div>
              <div className="profile-name">Administrator</div>
              <div className="profile-role">System Management</div>
            </div>
          </div>
        </div>
      </aside>

      <div className="main-area">
        <header className="topbar">
          <div>
            <h1 className="page-title">{pageTitles[activeSection].title}</h1>
            <p className="page-subtitle">
              {pageTitles[activeSection].subtitle}
            </p>
          </div>

          <div className="top-actions">
            <div className="notification-anchor">
              <button
                className="icon-button"
                type="button"
                aria-label="Notifications"
                aria-expanded={notificationOpen}
                onClick={() => {
                  const nextOpen = !notificationOpen;
                  setNotificationOpen(nextOpen);
                  if (nextOpen) refreshNotifications();
                }}
              >
                <span aria-hidden="true">🔔</span>
                {unreadCount > 0 && (
                  <span className="notification-dot">
                    {unreadCount > 99 ? "99+" : unreadCount}
                  </span>
                )}
              </button>

              {notificationOpen && (
                <div className="notification-popover">
                  <div className="popover-title">
                    <span>Notifications ({unreadCount} unread)</span>
                    <button
                      className="text-link"
                      onClick={() => {
                        setActiveSection("notifications");
                        setNotificationOpen(false);
                        refreshNotifications();
                      }}
                    >
                      View all
                    </button>
                  </div>

                  {notifications.length === 0 ? (
                    <div className="empty-state" style={{ marginTop: 12 }}>
                      No notifications yet.
                    </div>
                  ) : (
                    notifications.slice(0, 8).map((item) => (
                      <div
                        key={item.id}
                        className={`popover-item ${
                          item.is_read ? "" : "unread"
                        }`}
                      >
                        <strong>{item.title}</strong>
                        <p>{item.message}</p>
                        <small>{formatIST(item.created_at)}</small>
                        {!item.is_read && (
                          <button
                            className="text-link"
                            style={{ display: "block", marginTop: 6 }}
                            disabled={notificationBusy}
                            onClick={() => markNotificationRead(item.id)}
                          >
                            Mark as read
                          </button>
                        )}
                      </div>
                    ))
                  )}
                </div>
              )}
            </div>

            <a href="/dashboard" className="secondary-button" style={{ textDecoration: "none" }}>
              User Dashboard
            </a>

            <button type="button" className="secondary-button admin-signout" onClick={() => { sessionStorage.removeItem("access_token"); window.location.replace("/login"); }}>Sign out</button>
            <button
              className="primary-button"
              onClick={() => loadAnalytics(true)}
              disabled={refreshing}
            >
              {refreshing ? "Refreshing..." : "↻ Refresh"}
            </button>
          </div>
        </header>

        {error && <div className="page-error">{error}</div>}

        {loading ? (
          <div className="loading-state">Loading TrustShare analytics...</div>
        ) : !error ? (
          <div className="page-content">
            {activeSection === "overview" && renderOverview()}

            {activeSection === "storage" && (
              <>
                <div className="stats-grid">
                  <div className="stat-card">
                    <span className="stat-label">Total Files</span>
                    <strong className="stat-value">
                      {overview?.total_files ?? 0}
                    </strong>
                    <span className="stat-detail">Platform files</span>
                  </div>
                  <div className="stat-card">
                    <span className="stat-label">Total Storage</span>
                    <strong className="stat-value">
                      {formatSize(overview?.total_storage_bytes ?? 0)}
                    </strong>
                    <span className="stat-detail">Storage consumed</span>
                  </div>
                  <div className="stat-card">
                    <span className="stat-label">Users</span>
                    <strong className="stat-value">
                      {overview?.total_users ?? 0}
                    </strong>
                    <span className="stat-detail">Registered users</span>
                  </div>
                </div>

                <div className="overview-grid">
                  <section className="panel">
                    <div className="panel-heading">
                      <div>
                        <h3>Storage by User</h3>
                        <p>Storage consumed by each user</p>
                      </div>
                    </div>
                    {renderStorageUsers()}
                  </section>

                  <section className="panel">
                    <div className="panel-heading">
                      <div>
                        <h3>File Type Distribution</h3>
                        <p>File formats and their storage usage</p>
                      </div>
                    </div>
                    {renderFileTypes()}
                  </section>
                </div>

                <section className="panel">
                  <div className="panel-heading">
                    <div>
                      <h3>Storage Usage by User — Details</h3>
                      <p>Detailed breakdown of user storage consumption</p>
                    </div>
                  </div>
                  {renderStorageTable()}
                </section>
              </>
            )}

            {activeSection === "activity" && (
              <>
                <div className="activity-grid">
                  {activitySummary.length === 0 ? (
                    <div className="empty-state">
                      No activity records available.
                    </div>
                  ) : (
                    activitySummary.map((item) => (
                      <div className="activity-card" key={item.action}>
                        <span>{cleanLabel(item.action)}</span>
                        <strong>{item.count}</strong>
                        <div className="progress-track">
                          <div
                            className="progress-fill green-fill"
                            style={{
                              width: `${(item.count / maxActivity) * 100}%`,
                            }}
                          />
                        </div>
                      </div>
                    ))
                  )}
                </div>

                <section className="panel">
                  <div className="panel-heading">
                    <div>
                      <h3>Recent Platform Activity</h3>
                      <p>Latest 10 recorded user operations</p>
                    </div>
                  </div>
                  {renderRecentActivity()}
                </section>
              </>
            )}

            {activeSection === "security" && (
              <>
                {renderSecurityBreakdown()}
                {securityError && (
                  <div className="inline-error">{securityError}</div>
                )}

                <div className="security-summary">
                  <div className="security-stat">
                    <span>Security Events Loaded</span>
                    <strong>{securityEvents.length}</strong>
                  </div>
                  <div className="security-stat warning">
                    <span>Suspicious Activity</span>
                    <strong>{suspiciousCount}</strong>
                  </div>
                  <div className="security-stat">
                    <span>Unread Notifications</span>
                    <strong>{unreadCount}</strong>
                  </div>
                </div>

                <section className="panel">
                  <div className="panel-heading">
                    <div>
                      <h3>Security Event History</h3>
                      <p>{securityFilter === "all" ? "Recent security events and suspicious activity" : `Filtered to ${cleanLabel(securityFilter)}`}</p>
                    </div>
                    <button
                      className="secondary-button"
                      onClick={() => loadAnalytics(true)}
                      disabled={refreshing}
                    >
                      {refreshing ? "Refreshing..." : "↻ Refresh"}
                    </button>
                  </div>
                  {renderSecurityEvents()}
                </section>
              </>
            )}

            {activeSection === "notifications" && (
              <>
                <div className="panel">
                  <div className="panel-heading">
                    <div>
                      <h3>Administrator Notifications</h3>
                      <p>
                        {unreadCount} unread notification
                        {unreadCount === 1 ? "" : "s"}
                      </p>
                    </div>
                    <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                      <button
                        className="secondary-button"
                        onClick={refreshNotifications}
                      >
                        ↻ Refresh
                      </button>
                      <button
                        className="primary-button"
                        onClick={markAllNotificationsRead}
                        disabled={notificationBusy || unreadCount === 0}
                      >
                        Mark all as read
                      </button>
                    </div>
                  </div>
                  {renderNotifications()}
                </div>
              </>
            )}
          </div>
        ) : null}

        <footer className="page-footer">
          TrustShare · Secure File-Sharing and Monitoring System
        </footer>
      </div>
    </main>
  );
}