import {useCallback, useEffect, useState} from 'react';
import {Link} from 'react-router-dom';
import {Ban, Download, Eye, Info, Link2, Users} from 'lucide-react';
import {AppLayout} from '../components/AppLayout';
import {ConfirmDialog} from '../components/ConfirmDialog';
import {DocumentPreviewModal} from '../components/DocumentPreviewModal';
import {apiClient, extractApiError} from '../services/apiClient';
import type {PermissionLevel, ShareItem, ShareListResponse} from '../types/api';
import {formatBytes, formatDateTime, triggerBlobDownload} from '../utils/format';

export function SharedPage() {
  const [tab, setTab] = useState<'with_me' | 'by_me'>('with_me');
  const [statusFilter, setStatusFilter] = useState<'active' | 'revoked' | 'all'>('active');
  const [shares, setShares] = useState<ShareListResponse>({shared_by_me: [], shared_with_me: []});
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [revokeTarget, setRevokeTarget] = useState<ShareItem | null>(null);
  const [previewTarget, setPreviewTarget] = useState<ShareItem | null>(null);
  const [revoking, setRevoking] = useState(false);

  const loadShares = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await apiClient.get<ShareListResponse>('/shares/');
      setShares(res.data);
    } catch (err) {
      setError(extractApiError(err, 'Failed to load shared files.'));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadShares();
  }, [loadShares]);

  const handleDownload = async (share: ShareItem) => {
    setError(null);
    try {
      const res = await apiClient.get<Blob>(`/files/${share.file_id}/download`, {
        responseType: 'blob',
      });
      triggerBlobDownload(res.data, share.file_name);
      await loadShares();
    } catch (err) {
      setError(extractApiError(err, 'Unable to download shared file.'));
    }
  };

  const handlePermissionChange = async (shareId: string, level: PermissionLevel) => {
    try {
      await apiClient.patch(`/shares/${shareId}`, {permission_level: level});
      setNotice('Share permission updated.');
      await loadShares();
    } catch (err) {
      setError(extractApiError(err, 'Failed to update share.'));
    }
  };

  const confirmRevoke = async () => {
    if (!revokeTarget) return;
    setRevoking(true);
    try {
      await apiClient.delete(`/shares/${revokeTarget.id}`);
      setRevokeTarget(null);
      setNotice('Share access revoked.');
      await loadShares();
    } catch (err) {
      setError(extractApiError(err, 'Failed to revoke share.'));
    } finally {
      setRevoking(false);
    }
  };

  const visibleByMe = shares.shared_by_me.filter((s) => {
    if (statusFilter === 'active') return !s.is_revoked;
    if (statusFilter === 'revoked') return s.is_revoked;
    return true;
  });

  const rows = tab === 'with_me' ? shares.shared_with_me : visibleByMe;

  return (
    <AppLayout title="Shared Files & Access Control" breadcrumb="Sharing">
      <div className="mb-5 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div className="inline-flex items-center gap-1 p-1 bg-slate-200/70 rounded-md self-start">
          <button
            type="button"
            onClick={() => setTab('with_me')}
            className={`px-3.5 py-1.5 text-xs font-medium rounded transition-colors cursor-pointer whitespace-nowrap ${
              tab === 'with_me'
                ? 'bg-white text-slate-900 shadow-xs'
                : 'text-slate-600 hover:text-slate-900'
            }`}
          >
            Shared With Me ({shares.shared_with_me.length})
          </button>
          <button
            type="button"
            onClick={() => setTab('by_me')}
            className={`px-3.5 py-1.5 text-xs font-medium rounded transition-colors cursor-pointer whitespace-nowrap ${
              tab === 'by_me'
                ? 'bg-white text-slate-900 shadow-xs'
                : 'text-slate-600 hover:text-slate-900'
            }`}
          >
            Shared By Me ({shares.shared_by_me.length})
          </button>
        </div>

        {tab === 'by_me' && (
          <div className="inline-flex items-center gap-1 p-1 bg-slate-100 border border-slate-200 rounded-md self-start">
            {(['active', 'revoked', 'all'] as const).map((status) => (
              <button
                key={status}
                type="button"
                onClick={() => setStatusFilter(status)}
                className={`px-3 py-1 text-xs font-medium rounded capitalize cursor-pointer ${
                  statusFilter === status
                    ? 'bg-slate-900 text-white'
                    : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                {status}
              </button>
            ))}
          </div>
        )}
      </div>

      {notice && (
        <div className="mb-4 p-3 text-xs text-emerald-800 bg-emerald-50 border border-emerald-200 rounded-md flex items-center justify-between">
          <span>{notice}</span>
          <button type="button" onClick={() => setNotice(null)} className="font-semibold cursor-pointer">
            Dismiss
          </button>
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
                <th className="py-3 px-4">File</th>
                <th className="py-3 px-4">{tab === 'with_me' ? 'Owner' : 'Target'}</th>
                <th className="py-3 px-4">Permission</th>
                <th className="py-3 px-4">Downloads</th>
                <th className="py-3 px-4">Expires</th>
                <th className="py-3 px-4">State</th>
                <th className="py-3 px-4 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 text-sm">
              {loading ? (
                [1, 2, 3].map((idx) => (
                  <tr key={idx}>
                    <td colSpan={7} className="py-4 px-4">
                      <div className="h-4 bg-slate-100 rounded animate-pulse" />
                    </td>
                  </tr>
                ))
              ) : rows.length === 0 ? (
                <tr>
                  <td colSpan={7} className="py-12 px-4 text-center text-xs text-slate-500">
                    {tab === 'with_me'
                      ? 'No files have been shared with your account yet.'
                      : 'No outbound shares match the selected filter.'}
                  </td>
                </tr>
              ) : (
                rows.map((share) => {
                  const isExpired = Boolean(
                    share.expires_at && new Date(share.expires_at).getTime() <= Date.now(),
                  );
                  const stateLabel = share.is_revoked
                    ? 'Revoked'
                    : isExpired
                      ? 'Expired'
                      : 'Active';
                  const stateColor = share.is_revoked
                    ? 'text-red-600'
                    : isExpired
                      ? 'text-amber-700'
                      : 'text-emerald-700';

                  return (
                    <tr key={share.id} className="hover:bg-slate-50/70">
                      <td className="py-3 px-4 max-w-xs">
                        <p className="font-medium text-slate-900 truncate">{share.file_name}</p>
                        <p className="text-xs text-slate-500 font-mono tabular-nums">
                          {share.file_category} · {formatBytes(share.file_size)}
                        </p>
                      </td>
                      <td className="py-3 px-4 text-xs">
                        {tab === 'with_me' ? (
                          <div>
                            <p className="font-medium text-slate-800">{share.creator_name}</p>
                            <p className="text-slate-500 font-mono">{share.creator_email}</p>
                          </div>
                        ) : share.is_link_share ? (
                          <span className="inline-flex items-center gap-1.5 text-slate-700">
                            <Link2 className="h-3.5 w-3.5 text-blue-700" />
                            Temporary Link
                          </span>
                        ) : (
                          <div className="flex items-center gap-1.5">
                            <Users className="h-3.5 w-3.5 text-slate-400 shrink-0" />
                            <div>
                              <p className="font-medium text-slate-800">{share.recipient_name}</p>
                              <p className="text-slate-500 font-mono">{share.recipient_email}</p>
                            </div>
                          </div>
                        )}
                      </td>
                      <td className="py-3 px-4 text-xs">
                        {tab === 'by_me' && !share.is_revoked ? (
                          <select
                            value={share.permission_level}
                            onChange={(e) =>
                              handlePermissionChange(share.id, e.target.value as PermissionLevel)
                            }
                            className="px-2 py-1 text-xs bg-white border border-slate-200 rounded text-slate-800"
                          >
                            <option value="VIEWER">VIEWER</option>
                            <option value="DOWNLOADER">DOWNLOADER</option>
                          </select>
                        ) : (
                          <span className="font-mono text-slate-700">{share.permission_level}</span>
                        )}
                      </td>
                      <td className="py-3 px-4 text-xs font-mono tabular-nums text-slate-700">
                        {share.download_count}
                        {share.max_downloads ? ` / ${share.max_downloads}` : ' / ∞'}
                      </td>
                      <td className="py-3 px-4 text-xs font-mono tabular-nums text-slate-500 whitespace-nowrap">
                        {formatDateTime(share.expires_at)}
                      </td>
                      <td className={`py-3 px-4 text-xs font-medium ${stateColor}`}>{stateLabel}</td>
                      <td className="py-3 px-4 text-right whitespace-nowrap">
                        {tab === 'with_me' ? (
                          <div className="inline-flex items-center gap-1.5">
                            {!isExpired && !share.is_revoked && (
                              <button
                                type="button"
                                onClick={() => setPreviewTarget(share)}
                                className="inline-flex items-center gap-1 px-2.5 py-1.5 text-xs font-medium text-slate-700 bg-white border border-slate-200 rounded hover:bg-slate-50 cursor-pointer"
                              >
                                <Eye className="h-3.5 w-3.5" />
                                Preview
                              </button>
                            )}
                            <Link
                              to={`/files/${share.file_id}`}
                              className="p-1.5 text-slate-600 hover:text-slate-900 hover:bg-slate-100 rounded"
                              title="View file details"
                            >
                              <Info className="h-4 w-4" />
                            </Link>
                            {share.permission_level !== 'VIEWER' && !isExpired && !share.is_revoked && (
                              <button
                                type="button"
                                onClick={() => handleDownload(share)}
                                className="inline-flex items-center gap-1 px-2.5 py-1.5 text-xs font-medium text-white bg-slate-900 rounded hover:bg-slate-800 cursor-pointer"
                              >
                                <Download className="h-3.5 w-3.5" />
                                Download
                              </button>
                            )}
                          </div>
                        ) : (
                          !share.is_revoked && (
                            <button
                              type="button"
                              onClick={() => setRevokeTarget(share)}
                              className="inline-flex items-center gap-1 px-2.5 py-1.5 text-xs font-medium text-red-600 border border-red-200 rounded hover:bg-red-50 cursor-pointer"
                            >
                              <Ban className="h-3.5 w-3.5" />
                              Revoke
                            </button>
                          )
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

      {previewTarget && (
        <DocumentPreviewModal
          isOpen
          onClose={() => setPreviewTarget(null)}
          fileName={previewTarget.file_name}
          contentType={previewTarget.file_content_type}
          fileSize={previewTarget.file_size}
          previewUrl={`/files/${previewTarget.file_id}/preview`}
          canDownload={previewTarget.permission_level !== 'VIEWER'}
          onDownload={() => void handleDownload(previewTarget)}
        />
      )}

      <ConfirmDialog
        open={Boolean(revokeTarget)}
        title="Revoke Share Access"
        description={`Immediately revoke access to "${revokeTarget?.file_name}"? Subsequent preview or download requests will be rejected.`}
        confirmLabel="Revoke Access"
        destructive
        busy={revoking}
        onCancel={() => setRevokeTarget(null)}
        onConfirm={confirmRevoke}
      />
    </AppLayout>
  );
}
