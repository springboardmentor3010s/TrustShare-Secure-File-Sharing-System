import {useCallback, useEffect, useState} from 'react';
import {Search} from 'lucide-react';
import {AppLayout} from '../components/AppLayout';
import {useAuth} from '../context/AuthContext';
import {apiClient, extractApiError} from '../services/apiClient';
import type {PaginatedResponse, Role, User} from '../types/api';
import {formatBytes, formatDateShort} from '../utils/format';

export function AdminPage() {
  const {user: currentUser} = useAuth();
  const [users, setUsers] = useState<User[]>([]);
  const [roles, setRoles] = useState<Role[]>([]);
  const [search, setSearch] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const loadAdminData = useCallback(async () => {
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

  useEffect(() => {
    loadAdminData();
  }, [loadAdminData]);

  const handleRoleChange = async (userId: string, roleId: string) => {
    setError(null);
    setNotice(null);
    try {
      await apiClient.patch(`/users/${userId}/role`, {role_id: roleId});
      setNotice('User role updated.');
      await loadAdminData();
    } catch (err) {
      setError(extractApiError(err, 'Unable to update role.'));
    }
  };

  const handleToggleActive = async (target: User) => {
    setError(null);
    setNotice(null);
    try {
      await apiClient.patch(`/users/${target.id}/status`, {is_active: !target.is_active});
      setNotice(`Account ${target.is_active ? 'deactivated' : 'activated'}.`);
      await loadAdminData();
    } catch (err) {
      setError(extractApiError(err, 'Unable to update account status.'));
    }
  };

  return (
    <AppLayout title="User & Role Administration" breadcrumb="Administration">
      <div className="mb-6 grid grid-cols-1 lg:grid-cols-3 gap-4">
        {roles.map((role) => (
          <div key={role.id} className="bg-white border border-slate-200 rounded-lg p-4">
            <p className="text-xs font-semibold text-slate-900">{role.name}</p>
            <p className="text-xs text-slate-500 mt-1 leading-relaxed">{role.description}</p>
          </div>
        ))}
      </div>

      <div className="mb-4 flex items-center justify-between gap-4">
        <div className="relative">
          <Search className="h-4 w-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            type="search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Filter users by name or email..."
            className="pl-9 pr-3 py-2 text-sm bg-white border border-slate-200 rounded-md w-72 text-slate-900"
          />
        </div>
      </div>

      {notice && (
        <div className="mb-4 p-3 text-xs text-emerald-800 bg-emerald-50 border border-emerald-200 rounded-md">
          {notice}
        </div>
      )}
      {error && (
        <div className="mb-4 p-3 text-xs text-red-700 bg-red-50 border border-red-200 rounded-md">
          {error}
        </div>
      )}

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
                [1, 2, 3].map((idx) => (
                  <tr key={idx}>
                    <td colSpan={6} className="py-4 px-4">
                      <div className="h-4 bg-slate-100 rounded animate-pulse" />
                    </td>
                  </tr>
                ))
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
                        {u.is_active ? 'Active' : 'Deactivated'}
                      </td>
                      <td className="py-3 px-4 text-right">
                        {!isSelf && (
                          <button
                            type="button"
                            onClick={() => handleToggleActive(u)}
                            className="px-3 py-1.5 text-xs font-medium border border-slate-200 rounded-md hover:bg-slate-50 text-slate-700 cursor-pointer"
                          >
                            {u.is_active ? 'Deactivate' : 'Activate'}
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
    </AppLayout>
  );
}
