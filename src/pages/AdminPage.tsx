import {useCallback, useEffect, useState} from 'react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import {RefreshCw, Search, ShieldAlert} from 'lucide-react';
import {AppLayout} from '../components/AppLayout';
import {useAuth} from '../context/AuthContext';
import {useToast} from '../context/ToastContext';
import {apiClient, extractApiError} from '../services/apiClient';
import type {
  AdminAnalytics,
  AuditLogItem,
  PaginatedResponse,
  Role,
  SecurityAlertItem,
  SecurityAnalytics,
  StorageAnalytics,
  User,
} from '../types/api';
import {formatBytes, formatDateShort, formatDateTime} from '../utils/format';

type AdminTab = 'users' | 'security' | 'alerts' | 'audit' | 'storage';

export function AdminPage() {
  const {user: currentUser} = useAuth();
  const {showToast} = useToast();
  const [tab, setTab] = useState<AdminTab>('users');

  // Users tab state
  const [users, setUsers] = useState<User[]>([]);
  const [roles, setRoles] = useState<Role[]>([]);
  const [search, setSearch] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Security & Admin analytics state
  const [secAnalytics, setSecAnalytics] = useState<SecurityAnalytics | null>(null);
  const [adminAnalytics, setAdminAnalytics] = useState<AdminAnalytics | null>(null);
  const [storageAnalytics, setStorageAnalytics] = useState<StorageAnalytics | null>(null);

  // Alerts state
  const [alerts, setAlerts] = useState<SecurityAlertItem[]>([]);
  const [alertStatusFilter, setAlertStatusFilter] = useState('ALL');

  // Audit logs state
  const [auditLogs, setAuditLogs] = useState<AuditLogItem[]>([]);
  const [auditAction, setAuditAction] = useState('');
  const [auditOutcome, setAuditOutcome] = useState('');
  const [auditPage, setAuditPage] = useState(1);
  const [auditTotalPages, setAuditTotalPages] = useState(1);

  const loadUsers = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [usersRes, rolesRes] = await Promise.all([
        apiClient.get<PaginatedResponse<User>>('/users/', {
          params: search.trim() ? {search: search.trim()} : {},
        }),
        apiClient.get<Role[]>('/users/roles'),
      ]);
      setUsers(usersRes.data.items);
      setRoles(rolesRes.data);
    } catch (err) {
      setError(extractApiError(err, 'Failed to load administration records.'));
    } finally {
      setLoading(false);
    }
  }, [search]);

  const loadSecurity = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [secRes, adminRes] = await Promise.all([
        apiClient.get<SecurityAnalytics>('/analytics/security', {params: {days: 14}}),
        apiClient.get<AdminAnalytics>('/analytics/admin'),
      ]);
      setSecAnalytics(secRes.data);
      setAdminAnalytics(adminRes.data);
    } catch (err) {
      setError(extractApiError(err, 'Failed to load security analytics.'));
    } finally {
      setLoading(false);
    }
  }, []);

  const loadAlerts = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await apiClient.get<PaginatedResponse<SecurityAlertItem>>('/security/alerts', {
        params: {status: alertStatusFilter === 'ALL' ? undefined : alertStatusFilter, page_size: 50},
      });
      setAlerts(res.data.items);
    } catch (err) {
      setError(extractApiError(err, 'Failed to load security alerts.'));
    } finally {
      setLoading(false);
    }
  }, [alertStatusFilter]);

  const loadAudit = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await apiClient.get<PaginatedResponse<AuditLogItem>>('/audit-logs/', {
        params: {
          action: auditAction || undefined,
          outcome: auditOutcome || undefined,
          page: auditPage,
          page_size: 25,
        },
      });
      setAuditLogs(res.data.items);
      setAuditTotalPages(res.data.meta.total_pages);
    } catch (err) {
      setError(extractApiError(err, 'Failed to load audit logs.'));
    } finally {
      setLoading(false);
    }
  }, [auditAction, auditOutcome, auditPage]);

  const loadStorage = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [storRes, adminRes] = await Promise.all([
        apiClient.get<StorageAnalytics>('/analytics/storage'),
        apiClient.get<AdminAnalytics>('/analytics/admin'),
      ]);
      setStorageAnalytics(storRes.data);
      setAdminAnalytics(adminRes.data);
    } catch (err) {
      setError(extractApiError(err, 'Failed to load storage analytics.'));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (tab === 'users') void loadUsers();
    else if (tab === 'security') void loadSecurity();
    else if (tab === 'alerts') void loadAlerts();
    else if (tab === 'audit') void loadAudit();
    else if (tab === 'storage') void loadStorage();
  }, [tab, loadUsers, loadSecurity, loadAlerts, loadAudit, loadStorage]);

  const handleRoleChange = async (userId: string, roleId: string) => {
    setError(null);
    try {
      await apiClient.patch(`/users/${userId}/role`, {role_id: roleId});
      showToast('User role updated.', 'success');
      await loadUsers();
    } catch (err) {
      setError(extractApiError(err, 'Unable to update role.'));
    }
  };

  const handleToggleActive = async (target: User) => {
    setError(null);
    try {
      await apiClient.patch(`/users/${target.id}/status`, {is_active: !target.is_active});
      showToast(`Account ${target.is_active ? 'suspended' : 'reactivated'}.`, 'success');
      await loadUsers();
    } catch (err) {
      setError(extractApiError(err, 'Unable to update account status.'));
    }
  };

  const handleAlertStatus = async (alertId: string, status: string) => {
    try {
      await apiClient.patch(`/security/alerts/${alertId}/status`, {status});
      showToast(`Alert marked as ${status}.`, 'success');
      await loadAlerts();
    } catch (err) {
      showToast(extractApiError(err, 'Failed to update alert status.'), 'error');
    }
  };

  const tabs: Array<{id: AdminTab; label: string}> = [
    {id: 'users', label: 'Users & Roles'},
    {id: 'security', label: 'Security Dashboard'},
    {id: 'alerts', label: 'Security Alerts'},
    {id: 'audit', label: 'Audit Logs'},
    {id: 'storage', label: 'Storage & Health'},
  ];

  return (
    <AppLayout title="Platform Administration" breadcrumb="Administration">
      <div className="mb-6 flex flex-wrap items-center gap-1 p-1 bg-slate-200/70 rounded-md w-fit">
        {tabs.map((t) => (
          <button
            key={t.id}
            type="button"
            onClick={() => setTab(t.id)}
            className={`px-3.5 py-1.5 text-xs font-medium rounded transition-colors cursor-pointer whitespace-nowrap ${
              tab === t.id ? 'bg-white text-slate-900 shadow-xs' : 'text-slate-600 hover:text-slate-900'
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      {error && (
        <div className="mb-5 p-3 text-xs text-red-700 bg-red-50 border border-red-200 rounded-md">
          {error}
        </div>
      )}

      {tab === 'users' && (
        <div className="space-y-5">
          <div className="grid grid-cols-1 md:grid-cols-3 lg:grid-cols-5 gap-3">
            {roles.map((role) => (
              <div key={role.id} className="bg-white border border-slate-200 rounded-md p-3.5">
                <p className="text-xs font-semibold text-slate-900">{role.name}</p>
                <p className="text-[11px] text-slate-500 mt-1 leading-relaxed">{role.description}</p>
              </div>
            ))}
          </div>

          <div className="flex items-center justify-between gap-4">
            <div className="relative">
              <Search className="h-4 w-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                type="search"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Filter users by name or email..."
                className="pl-9 pr-3 py-2 text-xs bg-white border border-slate-200 rounded-md w-72 text-slate-900"
              />
            </div>
          </div>

          <section className="bg-white border border-slate-200 rounded-lg overflow-hidden">
            <div className="overflow-x-auto">
              <table className="w-full text-left border-collapse">
                <thead>
                  <tr className="border-b border-slate-200 bg-slate-50/70 text-xs font-medium text-slate-500">
                    <th className="py-3 px-4">User</th>
                    <th className="py-3 px-4">Role Assignment</th>
                    <th className="py-3 px-4 text-right">Storage Used</th>
                    <th className="py-3 px-4">Joined</th>
                    <th className="py-3 px-4">Status</th>
                    <th className="py-3 px-4 text-right">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 text-sm">
                  {loading ? (
                    <tr>
                      <td colSpan={6} className="py-8 px-4 text-center text-xs text-slate-500">
                        Loading users…
                      </td>
                    </tr>
                  ) : (
                    users.map((u) => {
                      const isSelf = u.id === currentUser?.id;
                      return (
                        <tr key={u.id} className="hover:bg-slate-50/70">
                          <td className="py-3 px-4">
                            <p className="font-medium text-slate-900">{u.full_name}</p>
                            <p className="text-xs text-slate-500 font-mono">{u.email}</p>
                          </td>
                          <td className="py-3 px-4">
                            <select
                              disabled={isSelf}
                              value={u.role.id}
                              onChange={(e) => handleRoleChange(u.id, e.target.value)}
                              className="px-2.5 py-1.5 text-xs bg-white border border-slate-200 rounded-md text-slate-800 disabled:opacity-50"
                            >
                              {roles.map((r) => (
                                <option key={r.id} value={r.id}>
                                  {r.name}
                                </option>
                              ))}
                            </select>
                          </td>
                          <td className="py-3 px-4 text-right text-xs font-mono tabular-nums text-slate-700">
                            {formatBytes(u.storage_used_bytes)}
                          </td>
                          <td className="py-3 px-4 text-xs font-mono tabular-nums text-slate-500">
                            {formatDateShort(u.created_at)}
                          </td>
                          <td
                            className={`py-3 px-4 text-xs font-medium ${
                              u.is_active ? 'text-emerald-700' : 'text-red-600'
                            }`}
                          >
                            {u.is_active ? 'Active' : 'Suspended'}
                          </td>
                          <td className="py-3 px-4 text-right">
                            {!isSelf && (
                              <button
                                type="button"
                                onClick={() => handleToggleActive(u)}
                                className="px-3 py-1.5 text-xs font-medium border border-slate-200 rounded-md hover:bg-slate-50 text-slate-700 cursor-pointer"
                              >
                                {u.is_active ? 'Suspend' : 'Activate'}
                              </button>
                            )}
                          </td>
                        </tr>
                      );
                    })
                  )}
                </tbody>
              </table>
            </div>
          </section>
        </div>
      )}

      {tab === 'security' && (
        <div className="space-y-6">
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <div className="bg-white border border-slate-200 rounded-md p-5">
              <p className="text-xs font-medium text-slate-500">Successful Logins (14d)</p>
              <p className="mt-2 text-2xl font-bold font-mono tabular-nums text-slate-900">
                {secAnalytics?.successful_logins ?? 0}
              </p>
            </div>
            <div className="bg-white border border-slate-200 rounded-md p-5">
              <p className="text-xs font-medium text-slate-500">Failed Logins (14d)</p>
              <p className="mt-2 text-2xl font-bold font-mono tabular-nums text-red-700">
                {secAnalytics?.failed_logins ?? 0}
              </p>
            </div>
            <div className="bg-white border border-slate-200 rounded-md p-5">
              <p className="text-xs font-medium text-slate-500">Unauthorized Attempts</p>
              <p className="mt-2 text-2xl font-bold font-mono tabular-nums text-amber-700">
                {secAnalytics?.unauthorized_access_attempts ?? 0}
              </p>
            </div>
            <div className="bg-white border border-slate-200 rounded-md p-5">
              <p className="text-xs font-medium text-slate-500">Open Security Alerts</p>
              <p className="mt-2 text-2xl font-bold font-mono tabular-nums text-slate-900">
                {secAnalytics?.open_security_alerts ?? 0}
              </p>
              <p className="mt-1 text-xs text-slate-500 font-mono tabular-nums">
                {secAnalytics?.revoked_sharing_permissions ?? 0} revoked ·{' '}
                {secAnalytics?.expired_sharing_links ?? 0} expired shares
              </p>
            </div>
          </div>

          <div className="bg-white border border-slate-200 rounded-md p-5">
            <h2 className="text-sm font-semibold text-slate-900 mb-1">
              Authentication &amp; Access Telemetry (14 Days)
            </h2>
            <p className="text-xs text-slate-500 mb-4">
              Real rule-based security event counts aggregated from append-only audit logs.
            </p>
            <div className="h-72 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart
                  data={(secAnalytics?.login_timeline ?? []).map((d) => ({
                    ...d,
                    label: d.date.slice(5),
                  }))}
                  margin={{top: 5, right: 16, left: -12, bottom: 5}}
                >
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis dataKey="label" tick={{fontSize: 11, fill: '#64748b'}} />
                  <YAxis allowDecimals={false} tick={{fontSize: 11, fill: '#64748b'}} />
                  <Tooltip contentStyle={{fontSize: '12px', borderColor: '#cbd5e1'}} />
                  <Legend wrapperStyle={{fontSize: '12px'}} />
                  <Line type="monotone" dataKey="successful_logins" name="Logins" stroke="#0f766e" strokeWidth={2} dot={{r: 2}} />
                  <Line type="monotone" dataKey="failed_logins" name="Failed Logins" stroke="#b91c1c" strokeWidth={2} dot={{r: 2}} />
                  <Line type="monotone" dataKey="unauthorized_attempts" name="Access Denied" stroke="#b45309" strokeWidth={2} dot={{r: 2}} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </div>

          {adminAnalytics && (
            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
              <div className="bg-white border border-slate-200 rounded-md p-4">
                <p className="text-xs text-slate-500">Users</p>
                <p className="mt-1 text-lg font-mono font-semibold text-slate-900">
                  {adminAnalytics.active_users} active / {adminAnalytics.suspended_users} suspended
                </p>
              </div>
              <div className="bg-white border border-slate-200 rounded-md p-4">
                <p className="text-xs text-slate-500">Shares</p>
                <p className="mt-1 text-lg font-mono font-semibold text-slate-900">
                  {adminAnalytics.active_shares} active / {adminAnalytics.total_shares} total
                </p>
              </div>
              <div className="bg-white border border-slate-200 rounded-md p-4">
                <p className="text-xs text-slate-500">Notifications Dispatched</p>
                <p className="mt-1 text-lg font-mono font-semibold text-slate-900">
                  {adminAnalytics.total_notifications}
                </p>
              </div>
            </div>
          )}
        </div>
      )}

      {tab === 'alerts' && (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap gap-2">
              {['ALL', 'OPEN', 'ACKNOWLEDGED', 'RESOLVED', 'DISMISSED'].map((st) => (
                <button
                  key={st}
                  type="button"
                  onClick={() => setAlertStatusFilter(st)}
                  className={`px-3 py-1.5 text-xs font-medium rounded-md border cursor-pointer ${
                    alertStatusFilter === st
                      ? 'bg-slate-900 text-white border-slate-900'
                      : 'bg-white text-slate-600 border-slate-200 hover:bg-slate-50'
                  }`}
                >
                  {st}
                </button>
              ))}
            </div>
            <button
              type="button"
              onClick={() => void loadAlerts()}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium border border-slate-200 rounded-md bg-white hover:bg-slate-50 cursor-pointer"
            >
              <RefreshCw className="h-3.5 w-3.5" />
              Refresh
            </button>
          </div>

          <div className="bg-white border border-slate-200 rounded-md divide-y divide-slate-100">
            {loading ? (
              <div className="p-8 text-center text-xs text-slate-500">Loading alerts…</div>
            ) : alerts.length === 0 ? (
              <div className="p-12 text-center text-xs text-slate-500">
                <ShieldAlert className="h-6 w-6 text-slate-300 mx-auto mb-2" />
                No rule-based security alerts match this filter.
              </div>
            ) : (
              alerts.map((alert) => (
                <div key={alert.id} className="p-4 flex flex-col lg:flex-row lg:items-center justify-between gap-4">
                  <div className="space-y-1 min-w-0">
                    <div className="flex flex-wrap items-center gap-2 text-xs font-mono">
                      <span
                        className={`font-semibold ${
                          alert.severity === 'CRITICAL' || alert.severity === 'HIGH'
                            ? 'text-red-700'
                            : 'text-amber-700'
                        }`}
                      >
                        {alert.severity}
                      </span>
                      <span className="text-slate-300">·</span>
                      <span className="text-slate-600">{alert.rule_code}</span>
                      <span className="text-slate-300">·</span>
                      <span className="text-slate-500">Count: {alert.trigger_count}</span>
                      <span className="text-slate-300">·</span>
                      <span className="text-slate-700 font-semibold">{alert.status}</span>
                    </div>
                    <p className="text-sm font-semibold text-slate-900">{alert.title}</p>
                    <p className="text-xs text-slate-600">{alert.description}</p>
                    <p className="text-[11px] font-mono text-slate-400">
                      {formatDateTime(alert.created_at)}
                      {alert.source_ip ? ` · IP ${alert.source_ip}` : ''}
                    </p>
                  </div>
                  <div className="flex flex-wrap gap-2 shrink-0">
                    {alert.status === 'OPEN' && (
                      <button
                        type="button"
                        onClick={() => void handleAlertStatus(alert.id, 'ACKNOWLEDGED')}
                        className="px-3 py-1.5 text-xs font-medium bg-white border border-slate-200 rounded-md hover:bg-slate-50 cursor-pointer"
                      >
                        Acknowledge
                      </button>
                    )}
                    {alert.status !== 'RESOLVED' && (
                      <button
                        type="button"
                        onClick={() => void handleAlertStatus(alert.id, 'RESOLVED')}
                        className="px-3 py-1.5 text-xs font-medium text-white bg-slate-900 rounded-md hover:bg-slate-800 cursor-pointer"
                      >
                        Resolve
                      </button>
                    )}
                    {alert.status === 'OPEN' && (
                      <button
                        type="button"
                        onClick={() => void handleAlertStatus(alert.id, 'DISMISSED')}
                        className="px-3 py-1.5 text-xs font-medium text-slate-500 bg-white border border-slate-200 rounded-md hover:bg-slate-50 cursor-pointer"
                      >
                        Dismiss
                      </button>
                    )}
                  </div>
                </div>
              ))
            )}
          </div>
        </div>
      )}

      {tab === 'audit' && (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3 bg-white border border-slate-200 rounded-md p-3.5">
            <div className="flex flex-wrap items-center gap-2.5">
              <select
                value={auditAction}
                onChange={(e) => {
                  setAuditAction(e.target.value);
                  setAuditPage(1);
                }}
                className="text-xs border border-slate-200 rounded-md px-3 py-1.5 bg-white text-slate-700"
              >
                <option value="">All Actions</option>
                <option value="USER_REGISTERED">USER_REGISTERED</option>
                <option value="USER_LOGIN">USER_LOGIN</option>
                <option value="LOGIN_FAILED">LOGIN_FAILED</option>
                <option value="PASSWORD_CHANGED">PASSWORD_CHANGED</option>
                <option value="FILE_UPLOADED">FILE_UPLOADED</option>
                <option value="FILE_PREVIEWED">FILE_PREVIEWED</option>
                <option value="FILE_DOWNLOADED">FILE_DOWNLOADED</option>
                <option value="FILE_DELETED">FILE_DELETED</option>
                <option value="SHARE_CREATED">SHARE_CREATED</option>
                <option value="SHARE_LINK_CREATED">SHARE_LINK_CREATED</option>
                <option value="SHARE_REVOKED">SHARE_REVOKED</option>
                <option value="ACCESS_DENIED">ACCESS_DENIED</option>
                <option value="SECURITY_ALERT_CREATED">SECURITY_ALERT_CREATED</option>
                <option value="USER_ROLE_UPDATED">USER_ROLE_UPDATED</option>
                <option value="USER_SUSPENDED">USER_SUSPENDED</option>
              </select>
              <select
                value={auditOutcome}
                onChange={(e) => {
                  setAuditOutcome(e.target.value);
                  setAuditPage(1);
                }}
                className="text-xs border border-slate-200 rounded-md px-3 py-1.5 bg-white text-slate-700"
              >
                <option value="">All Outcomes</option>
                <option value="SUCCESS">SUCCESS</option>
                <option value="FAILURE">FAILURE</option>
                <option value="ALERT">ALERT</option>
              </select>
            </div>
            <button
              type="button"
              onClick={() => void loadAudit()}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium border border-slate-200 rounded-md bg-white hover:bg-slate-50 cursor-pointer"
            >
              <RefreshCw className="h-3.5 w-3.5" />
              Refresh
            </button>
          </div>

          <div className="bg-white border border-slate-200 rounded-md overflow-hidden">
            <div className="overflow-x-auto">
              <table className="w-full text-left border-collapse">
                <thead>
                  <tr className="border-b border-slate-200 bg-slate-50 text-[11px] uppercase tracking-wider text-slate-500">
                    <th className="px-4 py-3 font-medium">Timestamp</th>
                    <th className="px-4 py-3 font-medium">Actor</th>
                    <th className="px-4 py-3 font-medium">Action</th>
                    <th className="px-4 py-3 font-medium">Outcome</th>
                    <th className="px-4 py-3 font-medium">IP</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 text-xs">
                  {loading ? (
                    <tr>
                      <td colSpan={5} className="px-4 py-8 text-center text-slate-500">
                        Loading audit logs…
                      </td>
                    </tr>
                  ) : auditLogs.length === 0 ? (
                    <tr>
                      <td colSpan={5} className="px-4 py-8 text-center text-slate-500">
                        No audit log events found.
                      </td>
                    </tr>
                  ) : (
                    auditLogs.map((ev) => (
                      <tr key={ev.event_id} className="hover:bg-slate-50">
                        <td className="px-4 py-2.5 font-mono tabular-nums text-slate-500 whitespace-nowrap">
                          {formatDateTime(ev.timestamp)}
                        </td>
                        <td className="px-4 py-2.5 font-mono text-slate-700">
                          {ev.actor_email || 'anonymous'}
                        </td>
                        <td className="px-4 py-2.5 font-mono font-medium text-slate-900 whitespace-nowrap">
                          {ev.action}
                        </td>
                        <td
                          className={`px-4 py-2.5 font-mono font-semibold whitespace-nowrap ${
                            ev.outcome === 'FAILURE'
                              ? 'text-red-700'
                              : ev.outcome === 'ALERT'
                                ? 'text-amber-700'
                                : 'text-emerald-700'
                          }`}
                        >
                          {ev.outcome}
                        </td>
                        <td className="px-4 py-2.5 font-mono text-slate-500 whitespace-nowrap">
                          {ev.ip_address || '—'}
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </div>

          {auditTotalPages > 1 && (
            <div className="flex items-center justify-between text-xs text-slate-600">
              <span className="font-mono tabular-nums">
                Page {auditPage} of {auditTotalPages}
              </span>
              <div className="flex gap-2">
                <button
                  type="button"
                  disabled={auditPage <= 1}
                  onClick={() => setAuditPage((p) => p - 1)}
                  className="px-3 py-1.5 border border-slate-200 rounded-md bg-white disabled:opacity-50 cursor-pointer"
                >
                  Previous
                </button>
                <button
                  type="button"
                  disabled={auditPage >= auditTotalPages}
                  onClick={() => setAuditPage((p) => p + 1)}
                  className="px-3 py-1.5 border border-slate-200 rounded-md bg-white disabled:opacity-50 cursor-pointer"
                >
                  Next
                </button>
              </div>
            </div>
          )}
        </div>
      )}

      {tab === 'storage' && (
        <div className="space-y-6">
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <div className="bg-white border border-slate-200 rounded-md p-5">
              <p className="text-xs text-slate-500">Total Encrypted Usage</p>
              <p className="mt-2 text-2xl font-bold font-mono tabular-nums text-slate-900">
                {formatBytes(storageAnalytics?.total_used_bytes ?? 0)}
              </p>
            </div>
            <div className="bg-white border border-slate-200 rounded-md p-5">
              <p className="text-xs text-slate-500">Allocated Quota Pool</p>
              <p className="mt-2 text-2xl font-bold font-mono tabular-nums text-slate-900">
                {formatBytes(storageAnalytics?.total_quota_bytes ?? 0)}
              </p>
            </div>
            <div className="bg-white border border-slate-200 rounded-md p-5">
              <p className="text-xs text-slate-500">Utilization</p>
              <p className="mt-2 text-2xl font-bold font-mono tabular-nums text-slate-900">
                {storageAnalytics?.utilization_percent ?? 0}%
              </p>
            </div>
            <div className="bg-white border border-slate-200 rounded-md p-5">
              <p className="text-xs text-slate-500">Storage Backend</p>
              <p className="mt-2 text-lg font-mono font-semibold uppercase text-slate-900">
                {adminAnalytics?.system_health.storage_provider || 'local'}
              </p>
            </div>
          </div>

          <div className="bg-white border border-slate-200 rounded-md p-5">
            <h2 className="text-sm font-semibold text-slate-900 mb-4">Top Storage Consumers</h2>
            <div className="h-64 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={storageAnalytics?.top_users ?? []} margin={{top: 5, right: 16, left: 0, bottom: 5}}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis dataKey="name" tick={{fontSize: 11, fill: '#64748b'}} />
                  <YAxis tickFormatter={(v) => formatBytes(Number(v))} tick={{fontSize: 11, fill: '#64748b'}} />
                  <Tooltip formatter={(v) => [formatBytes(Number(v)), 'Used']} />
                  <Bar dataKey="used_bytes" fill="#0f172a" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>

          {adminAnalytics && (
            <div className="bg-white border border-slate-200 rounded-md p-5">
              <h2 className="text-sm font-semibold text-slate-900 mb-3">Backend Infrastructure Modes</h2>
              <dl className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 text-xs">
                <div>
                  <dt className="text-slate-500">Relational DB</dt>
                  <dd className="mt-1 font-mono font-semibold text-slate-900">
                    {adminAnalytics.system_health.relational_db}
                  </dd>
                </div>
                <div>
                  <dt className="text-slate-500">Audit Store</dt>
                  <dd className="mt-1 font-mono font-semibold text-slate-900">
                    {adminAnalytics.system_health.audit_mongodb.status} ({adminAnalytics.system_health.audit_mongodb.mode})
                  </dd>
                </div>
                <div>
                  <dt className="text-slate-500">Cache &amp; Alert Counters</dt>
                  <dd className="mt-1 font-mono font-semibold text-slate-900">
                    {adminAnalytics.system_health.cache_redis.status} ({adminAnalytics.system_health.cache_redis.mode})
                  </dd>
                </div>
                <div>
                  <dt className="text-slate-500">SMTP Email</dt>
                  <dd className="mt-1 font-mono font-semibold text-slate-900">
                    {adminAnalytics.system_health.smtp_enabled ? 'enabled' : 'disabled (in-app only)'}
                  </dd>
                </div>
              </dl>
            </div>
          )}
        </div>
      )}
    </AppLayout>
  );
}
