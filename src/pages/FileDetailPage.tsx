import {useCallback, useEffect, useState} from 'react';
import {Link, useNavigate, useParams} from 'react-router-dom';
import {ArrowLeft, Download, Eye, Lock, Share2, Trash2} from 'lucide-react';
import {AppLayout} from '../components/AppLayout';
import {ConfirmDialog} from '../components/ConfirmDialog';
import {DocumentPreviewModal} from '../components/DocumentPreviewModal';
import {ShareModal} from '../components/ShareModal';
import {apiClient, extractApiError} from '../services/apiClient';
import type {FileDetail, PermissionLevel} from '../types/api';
import {formatBytes, formatDateTime, triggerBlobDownload} from '../utils/format';

export function FileDetailPage() {
  const {fileId} = useParams<{fileId: string}>();
  const navigate = useNavigate();

  const [file, setFile] = useState<FileDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [shareOpen, setShareOpen] = useState(false);
  const [previewOpen, setPreviewOpen] = useState(false);
  const [deleteOpen, setDeleteOpen] = useState(false);
  const [deleting, setDeleting] = useState(false);

  const loadDetail = useCallback(async () => {
    if (!fileId) return;
    setLoading(true);
    setError(null);
    try {
      const res = await apiClient.get<FileDetail>(`/files/${fileId}`);
      setFile(res.data);
    } catch (err) {
      setError(extractApiError(err, 'Unable to load file details.'));
    } finally {
      setLoading(false);
    }
  }, [fileId]);

  useEffect(() => {
    loadDetail();
  }, [loadDetail]);

  const handleDownload = async () => {
    if (!file) return;
    try {
      const res = await apiClient.get<Blob>(`/files/${file.id}/download`, {
        responseType: 'blob',
      });
      triggerBlobDownload(res.data, file.original_filename);
    } catch (err) {
      setError(extractApiError(err, 'Decryption or download failed.'));
    }
  };

  const handlePermissionChange = async (targetUserId: string, level: PermissionLevel) => {
    if (!file) return;
    try {
      await apiClient.put(`/files/${file.id}/permissions/${targetUserId}`, {
        permission_level: level,
      });
      await loadDetail();
    } catch (err) {
      setError(extractApiError(err, 'Failed to update permission.'));
    }
  };

  const handleDelete = async () => {
    if (!file) return;
    setDeleting(true);
    try {
      await apiClient.delete(`/files/${file.id}`);
      navigate('/files', {replace: true});
    } catch (err) {
      setError(extractApiError(err, 'Failed to delete file.'));
      setDeleting(false);
    }
  };

  const isOwner = file?.effective_permission === 'OWNER';
  const canDownload =
    file?.effective_permission === 'OWNER' ||
    file?.effective_permission === 'EDITOR' ||
    file?.effective_permission === 'DOWNLOADER';

  return (
    <AppLayout title={file?.original_filename || 'File Details'} breadcrumb="Files / Details">
      <div className="mb-5">
        <Link
          to="/files"
          className="inline-flex items-center gap-1.5 text-xs font-medium text-slate-600 hover:text-slate-900"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          Back to My Files
        </Link>
      </div>

      {error && (
        <div className="mb-5 p-3.5 text-sm text-red-700 bg-red-50 border border-red-200 rounded-md">
          {error}
        </div>
      )}

      {loading ? (
        <div className="bg-white border border-slate-200 rounded-lg p-8 animate-pulse space-y-4">
          <div className="h-6 w-64 bg-slate-200 rounded" />
          <div className="h-4 w-96 bg-slate-100 rounded" />
        </div>
      ) : file ? (
        <div className="space-y-6">
          <section className="bg-white border border-slate-200 rounded-lg p-6 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
            <div className="min-w-0">
              <h2 className="text-lg font-semibold text-slate-900 truncate">
                {file.original_filename}
              </h2>
              <p className="text-xs text-slate-500 mt-1 font-mono tabular-nums">
                {file.category} · {formatBytes(file.file_size)} · {file.content_type} · Version{' '}
                {file.current_version} · Access: {file.effective_permission}
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-2 shrink-0">
              <button
                type="button"
                onClick={() => setPreviewOpen(true)}
                className="inline-flex items-center gap-1.5 px-4 py-2 text-xs font-medium text-slate-700 bg-white border border-slate-200 rounded-md hover:bg-slate-50 whitespace-nowrap cursor-pointer"
              >
                <Eye className="h-3.5 w-3.5" />
                Preview
              </button>
              {canDownload && (
                <button
                  type="button"
                  onClick={handleDownload}
                  className="inline-flex items-center gap-1.5 px-4 py-2 text-xs font-medium text-white bg-slate-900 rounded-md hover:bg-slate-800 whitespace-nowrap cursor-pointer"
                >
                  <Download className="h-3.5 w-3.5" />
                  Decrypt &amp; Download
                </button>
              )}
              {isOwner && (
                <>
                  <button
                    type="button"
                    onClick={() => setShareOpen(true)}
                    className="inline-flex items-center gap-1.5 px-4 py-2 text-xs font-medium text-slate-700 bg-white border border-slate-200 rounded-md hover:bg-slate-50 whitespace-nowrap cursor-pointer"
                  >
                    <Share2 className="h-3.5 w-3.5" />
                    Share
                  </button>
                  <button
                    type="button"
                    onClick={() => setDeleteOpen(true)}
                    className="inline-flex items-center gap-1.5 px-4 py-2 text-xs font-medium text-red-600 bg-white border border-red-200 rounded-md hover:bg-red-50 whitespace-nowrap cursor-pointer"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                    Delete
                  </button>
                </>
              )}
            </div>
          </section>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <section className="bg-white border border-slate-200 rounded-lg p-6">
              <div className="flex items-center gap-2 mb-4">
                <Lock className="h-4 w-4 text-emerald-700" />
                <h3 className="text-sm font-semibold text-slate-900">
                  Cryptographic &amp; Storage Metadata
                </h3>
              </div>

              <dl className="divide-y divide-slate-100 text-xs">
                <div className="py-2.5 flex justify-between gap-4">
                  <dt className="text-slate-500">Encryption Algorithm</dt>
                  <dd className="font-mono text-slate-900">
                    {file.encryption?.algorithm || 'AES-256-GCM'}
                  </dd>
                </div>
                <div className="py-2.5 flex justify-between gap-4">
                  <dt className="text-slate-500">Container Format</dt>
                  <dd className="font-mono text-slate-900">
                    {file.encryption?.format_version || 'TSAEAD1'} ({file.encryption?.total_chunks || 1}{' '}
                    chunks)
                  </dd>
                </div>
                <div className="py-2.5 flex justify-between gap-4">
                  <dt className="text-slate-500">Envelope Key Version</dt>
                  <dd className="font-mono text-slate-900">
                    {file.encryption?.key_version || 'v1'}
                  </dd>
                </div>
                <div className="py-2.5 flex justify-between gap-4">
                  <dt className="text-slate-500">Storage Backend</dt>
                  <dd className="font-mono text-slate-900 uppercase">{file.storage_provider}</dd>
                </div>
                <div className="py-2.5 flex justify-between gap-4">
                  <dt className="text-slate-500">Plaintext SHA-256</dt>
                  <dd className="font-mono text-slate-900 truncate max-w-xs">
                    {file.encryption?.plaintext_sha256 || '—'}
                  </dd>
                </div>
                <div className="py-2.5 flex justify-between gap-4">
                  <dt className="text-slate-500">Uploaded At</dt>
                  <dd className="font-mono tabular-nums text-slate-900">
                    {formatDateTime(file.created_at)}
                  </dd>
                </div>
              </dl>
            </section>

            <section className="bg-white border border-slate-200 rounded-lg p-6">
              <h3 className="text-sm font-semibold text-slate-900 mb-4">Version History</h3>
              <div className="divide-y divide-slate-100 text-xs">
                {file.versions.map((ver) => (
                  <div key={ver.id} className="py-2.5 flex items-center justify-between gap-4">
                    <div>
                      <p className="font-medium text-slate-900 font-mono">
                        Version {ver.version_number}
                      </p>
                      <p className="text-slate-500 font-mono tabular-nums">
                        {formatDateTime(ver.created_at)}
                      </p>
                    </div>
                    <span className="font-mono tabular-nums text-slate-700">
                      {formatBytes(ver.file_size)}
                    </span>
                  </div>
                ))}
              </div>
            </section>
          </div>

          {isOwner && (
            <section className="bg-white border border-slate-200 rounded-lg p-6">
              <h3 className="text-sm font-semibold text-slate-900 mb-4">
                Authorized Collaborator Permissions
              </h3>
              {file.permissions.length === 0 ? (
                <p className="text-xs text-slate-500">
                  No collaborators have explicit permissions yet. Use the Share button to invite users.
                </p>
              ) : (
                <div className="divide-y divide-slate-100">
                  {file.permissions.map((perm) => (
                    <div
                      key={perm.id}
                      className="py-3 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3"
                    >
                      <div>
                        <p className="text-sm font-medium text-slate-900">{perm.user_name}</p>
                        <p className="text-xs text-slate-500 font-mono">{perm.user_email}</p>
                      </div>
                      <select
                        value={perm.permission_level}
                        onChange={(e) =>
                          handlePermissionChange(perm.user_id, e.target.value as PermissionLevel)
                        }
                        className="px-3 py-1.5 text-xs bg-white border border-slate-200 rounded-md text-slate-800"
                      >
                        <option value="VIEWER">VIEWER (Preview Only)</option>
                        <option value="DOWNLOADER">DOWNLOADER (Preview &amp; Download)</option>
                        <option value="EDITOR">EDITOR</option>
                      </select>
                    </div>
                  ))}
                </div>
              )}
            </section>
          )}
        </div>
      ) : null}

      {file && (
        <DocumentPreviewModal
          isOpen={previewOpen}
          onClose={() => setPreviewOpen(false)}
          fileName={file.original_filename}
          contentType={file.content_type}
          fileSize={file.file_size}
          previewUrl={`/files/${file.id}/preview`}
          canDownload={canDownload}
          onDownload={() => void handleDownload()}
        />
      )}

      <ShareModal
        file={shareOpen ? file : null}
        onClose={() => setShareOpen(false)}
        onShared={() => loadDetail()}
      />

      <ConfirmDialog
        open={deleteOpen}
        title="Delete Encrypted File"
        description={`Permanently delete "${file?.original_filename}" and revoke all shares?`}
        confirmLabel="Delete"
        destructive
        busy={deleting}
        onCancel={() => setDeleteOpen(false)}
        onConfirm={handleDelete}
      />
    </AppLayout>
  );
}
