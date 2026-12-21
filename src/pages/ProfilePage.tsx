import React, {useState} from 'react';
import {AppLayout} from '../components/AppLayout';
import {useAuth} from '../context/AuthContext';
import {apiClient, extractApiError} from '../services/apiClient';
import {formatBytes, formatDateTime} from '../utils/format';

export function ProfilePage() {
  const {user, refreshUser} = useAuth();
  const [fullName, setFullName] = useState(user?.full_name || '');
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [savedMsg, setSavedMsg] = useState<string | null>(null);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSavedMsg(null);
    setSaving(true);
    try {
      await apiClient.patch('/users/me', {full_name: fullName.trim()});
      await refreshUser();
      setSavedMsg('Profile updated.');
    } catch (err) {
      setError(extractApiError(err, 'Could not update profile.'));
    } finally {
      setSaving(false);
    }
  };

  return (
    <AppLayout title="Account Settings" breadcrumb="Profile">
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <section className="lg:col-span-2 bg-white border border-slate-200 rounded-lg p-6">
          <h2 className="text-sm font-semibold text-slate-900">User Profile</h2>
          <p className="text-xs text-slate-500 mt-0.5">
            Update your display name for collaborator sharing records.
          </p>

          <form onSubmit={handleSave} className="mt-5 space-y-4 max-w-md">
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1.5">Full Name</label>
              <input
                type="text"
                required
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                className="w-full px-3 py-2 text-sm border border-slate-200 rounded-md text-slate-900"
              />
            </div>

            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1.5">Email Address</label>
              <input
                type="email"
                readOnly
                value={user?.email || ''}
                className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-md text-slate-600 font-mono"
              />
            </div>

            {savedMsg && (
              <div className="p-3 text-xs text-emerald-800 bg-emerald-50 border border-emerald-200 rounded-md">
                {savedMsg}
              </div>
            )}
            {error && (
              <div className="p-3 text-xs text-red-700 bg-red-50 border border-red-200 rounded-md">
                {error}
              </div>
            )}

            <button
              type="submit"
              disabled={saving}
              className="px-4 py-2 text-xs font-medium text-white bg-slate-900 rounded-md hover:bg-slate-800 disabled:opacity-60 cursor-pointer"
            >
              {saving ? 'Saving...' : 'Save Changes'}
            </button>
          </form>
        </section>

        <section className="bg-white border border-slate-200 rounded-lg p-6">
          <h2 className="text-sm font-semibold text-slate-900 mb-4">Role &amp; Vault Quota</h2>
          {user && (
            <dl className="divide-y divide-slate-100 text-xs">
              <div className="py-2.5 flex justify-between">
                <dt className="text-slate-500">Assigned Role</dt>
                <dd className="font-semibold text-slate-900">{user.role.name}</dd>
              </div>
              <div className="py-2.5 flex justify-between">
                <dt className="text-slate-500">Account Status</dt>
                <dd className="text-emerald-700 font-medium">
                  {user.is_active ? 'Active' : 'Inactive'}
                </dd>
              </div>
              <div className="py-2.5 flex justify-between">
                <dt className="text-slate-500">Storage Used</dt>
                <dd className="font-mono tabular-nums text-slate-900">
                  {formatBytes(user.storage_used_bytes)}
                </dd>
              </div>
              <div className="py-2.5 flex justify-between">
                <dt className="text-slate-500">Total Quota</dt>
                <dd className="font-mono tabular-nums text-slate-900">
                  {formatBytes(user.storage_quota_bytes)}
                </dd>
              </div>
              <div className="py-2.5 flex justify-between">
                <dt className="text-slate-500">Member Since</dt>
                <dd className="font-mono tabular-nums text-slate-900">
                  {formatDateTime(user.created_at)}
                </dd>
              </div>
            </dl>
          )}
        </section>
      </div>
    </AppLayout>
  );
}
