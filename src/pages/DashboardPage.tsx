import {useCallback, useEffect, useState} from 'react';
import {Link} from 'react-router-dom';
import {ArrowRight, BarChart3, Bell, Download, FileText, Lock} from 'lucide-react';
import {AppLayout} from '../components/AppLayout';
import {UploadModal} from '../components/UploadModal';
import {useAuth} from '../context/AuthContext';
import {apiClient, extractApiError} from '../services/apiClient';
import type {DashboardMetrics, Folder, UserAnalytics} from '../types/api';
import {formatBytes, formatDateTime, triggerBlobDownload} from '../utils/format';

export function DashboardPage() {
  const {refreshUser} = useAuth();
  const [metrics, setMetrics] = useState<DashboardMetrics | null>(null);
  const [userAnalytics, setUserAnalytics] = useState<UserAnalytics | null>(null);
  const [folders, setFolders] = useState<Folder[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [uploadOpen, setUploadOpen] = useState(false);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [dashRes, foldersRes, uaRes] = await Promise.all([
        apiClient.get<DashboardMetrics>('/files/dashboard'),
        apiClient.get<Folder[]>('/folders/', {params: {all_folders: true}}),
        apiClient.get<UserAnalytics>('/analytics/user'),
      ]);
      setMetrics(dashRes.data);
      setFolders(foldersRes.data);
      setUserAnalytics(uaRes.data);
    } catch (err) {
      setError(extractApiError(err, 'Failed to load dashboard metrics.'));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleDownload = async (fileId: string, filename: string) => {
    try {
      const res = await apiClient.get<Blob>(`/files/${fileId}/download`, {
        responseType: 'blob',
      });
      triggerBlobDownload(res.data, filename);
      await loadData();
    } catch (err) {
      setError(extractApiError(err, 'Download failed.'));
    }
  };

  return (
    <AppLayout
      title="Workspace Overview"
      breadcrumb="Dashboard"
      onQuickUpload={() => setUploadOpen(true)}
    >
      {error && (
        <div className="mb-6 p-3.5 text-sm text-red-700 bg-red-50 border border-red-200 rounded-md">
          {error}
        </div>
      )}

      {loading ? (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 mb-8">
          {[1, 2, 3, 4].map((idx) => (
            <div key={idx} className="bg-white border border-slate-200 rounded-lg p-5 h-28 animate-pulse">
              <div className="h-3 w-24 bg-slate-200 rounded mb-3" />
              <div className="h-6 w-16 bg-slate-100 rounded" />
            </div>
          ))}
        </div>
      ) : metrics ? (
        <>
          <section className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 mb-8">
            <div className="bg-white border border-slate-200 rounded-lg p-5">
              <p className="text-xs font-medium text-slate-500">Encrypted Files</p>
              <p className="mt-2 text-2xl font-semibold text-slate-900 font-mono tabular-nums">
                {metrics.total_files}
              </p>
              <p className="mt-1 text-xs text-slate-500">
                {metrics.total_folders} folders · AES-256-GCM
              </p>
            </div>

            <div className="bg-white border border-slate-200 rounded-lg p-5">
              <p className="text-xs font-medium text-slate-500">Storage Used</p>
              <p className="mt-2 text-2xl font-semibold text-slate-900 font-mono tabular-nums">
                {formatBytes(metrics.storage_used_bytes)}
              </p>
              <p className="mt-1 text-xs text-slate-500 font-mono tabular-nums">
                {formatBytes(metrics.available_quota_bytes)} available
              </p>
            </div>

            <div className="bg-white border border-slate-200 rounded-lg p-5">
              <p className="text-xs font-medium text-slate-500">Active Share Links</p>
              <p className="mt-2 text-2xl font-semibold text-slate-900 font-mono tabular-nums">
                {userAnalytics?.active_share_links_count ?? metrics.shared_by_me_count}
              </p>
              <p className="mt-1 text-xs text-slate-500 font-mono tabular-nums">
                {userAnalytics?.expiring_share_links_count ?? 0} expiring within 48h
              </p>
            </div>

            <div className="bg-white border border-slate-200 rounded-lg p-5">
              <p className="text-xs font-medium text-slate-500">Unread Notifications</p>
              <p className="mt-2 text-2xl font-semibold text-slate-900 font-mono tabular-nums">
                {userAnalytics?.unread_notifications_count ?? 0}
              </p>
              <Link
                to="/notifications"
                className="mt-1 inline-flex items-center gap-1 text-xs text-blue-700 hover:underline"
              >
                <Bell className="h-3 w-3" />
                Open inbox
              </Link>
            </div>
          </section>

          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
            <section className="lg:col-span-2 bg-white border border-slate-200 rounded-lg overflow-hidden">
              <div className="px-5 py-4 border-b border-slate-200 flex items-center justify-between gap-4">
                <h2 className="text-sm font-semibold text-slate-900">Recent Encrypted Uploads</h2>
                <div className="flex items-center gap-4">
                  <Link
                    to="/analytics"
                    className="inline-flex items-center gap-1 text-xs font-medium text-slate-600 hover:text-slate-900 whitespace-nowrap"
                  >
                    <BarChart3 className="h-3.5 w-3.5" />
                    Analytics
                  </Link>
                  <Link
                    to="/files"
                    className="inline-flex items-center gap-1 text-xs font-medium text-blue-700 hover:underline whitespace-nowrap"
                  >
                    View all files
                    <ArrowRight className="h-3.5 w-3.5" />
                  </Link>
                </div>
              </div>

              {metrics.recent_files.length === 0 ? (
                <div className="p-10 text-center">
                  <FileText className="h-8 w-8 text-slate-300 mx-auto mb-3" />
                  <p className="text-sm font-medium text-slate-900">No encrypted files yet</p>
                  <p className="text-xs text-slate-500 mt-1 mb-4">
                    Upload a document to encrypt it with a unique AES-256-GCM key.
                  </p>
                  <button
                    type="button"
                    onClick={() => setUploadOpen(true)}
                    className="px-4 py-2 text-xs font-medium text-white bg-slate-900 rounded-md hover:bg-slate-800 cursor-pointer"
                  >
                    Upload First File
                  </button>
                </div>
              ) : (
                <div className="divide-y divide-slate-100">
                  {metrics.recent_files.map((file) => (
                    <div
                      key={file.id}
                      className="px-5 py-3.5 flex items-center justify-between gap-4 hover:bg-slate-50/70 transition-colors"
                    >
                      <div className="min-w-0 flex-1">
                        <Link
                          to={`/files/${file.id}`}
                          className="text-sm font-medium text-slate-900 hover:text-blue-700 truncate block"
                        >
                          {file.original_filename}
                        </Link>
                        <div className="flex items-center gap-2 text-xs text-slate-500 mt-0.5 font-mono tabular-nums">
                          <span>{file.category}</span>
                          <span aria-hidden="true">·</span>
                          <span>{formatBytes(file.file_size)}</span>
                          <span aria-hidden="true">·</span>
                          <span className="inline-flex items-center gap-1 text-emerald-700">
                            <Lock className="h-3 w-3" />
                            {file.encryption?.algorithm || 'AES-256-GCM'}
                          </span>
                        </div>
                      </div>
                      <div className="flex items-center gap-2 shrink-0">
                        <button
                          type="button"
                          onClick={() => handleDownload(file.id, file.original_filename)}
                          className="p-2 text-slate-600 hover:text-slate-900 hover:bg-slate-100 rounded-md cursor-pointer"
                          title="Decrypt and download"
                          aria-label={`Download ${file.original_filename}`}
                        >
                          <Download className="h-4 w-4" />
                        </button>
                        <Link
                          to={`/files/${file.id}`}
                          className="px-3 py-1.5 text-xs font-medium text-slate-700 border border-slate-200 rounded-md hover:bg-slate-50 whitespace-nowrap"
                        >
                          Details
                        </Link>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </section>

            <section className="bg-white border border-slate-200 rounded-lg overflow-hidden">
              <div className="px-5 py-4 border-b border-slate-200 flex items-center justify-between">
                <h2 className="text-sm font-semibold text-slate-900">Recent Activity</h2>
                <Link
                  to="/activity"
                  className="inline-flex items-center gap-1 text-xs font-medium text-blue-700 hover:underline"
                >
                  Full log
                </Link>
              </div>
              {metrics.recent_activity.length === 0 ? (
                <div className="p-8 text-center text-xs text-slate-500">
                  Activity events will appear here as you upload, preview, download, and share files.
                </div>
              ) : (
                <div className="divide-y divide-slate-100">
                  {metrics.recent_activity.map((evt, idx) => (
                    <div key={`${evt.timestamp}-${idx}`} className="px-5 py-3">
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-xs font-medium text-slate-900">
                          {evt.action.replace(/_/g, ' ')}
                        </span>
                        <span
                          className={`text-xs font-medium font-mono ${
                            evt.outcome === 'FAILURE'
                              ? 'text-red-600'
                              : evt.outcome === 'ALERT'
                                ? 'text-amber-700'
                                : 'text-emerald-700'
                          }`}
                        >
                          {evt.outcome}
                        </span>
                      </div>
                      <p className="text-xs text-slate-500 font-mono tabular-nums mt-0.5">
                        {formatDateTime(evt.timestamp)}
                      </p>
                    </div>
                  ))}
                </div>
              )}
            </section>
          </div>
        </>
      ) : null}

      <UploadModal
        open={uploadOpen}
        folders={folders}
        onClose={() => setUploadOpen(false)}
        onUploaded={async () => {
          await Promise.all([loadData(), refreshUser()]);
        }}
      />
    </AppLayout>
  );
}
