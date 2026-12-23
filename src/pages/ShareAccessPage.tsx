import {useEffect, useState} from 'react';
import {Link, useParams} from 'react-router-dom';
import {AlertCircle, Download, Eye, Lock, ShieldCheck} from 'lucide-react';
import {DocumentPreviewModal} from '../components/DocumentPreviewModal';
import {apiClient, extractApiError} from '../services/apiClient';
import type {ShareAccessInfo} from '../types/api';
import {formatBytes, formatDateTime, triggerBlobDownload} from '../utils/format';

export function ShareAccessPage() {
  const {token} = useParams<{token: string}>();
  const [info, setInfo] = useState<ShareAccessInfo | null>(null);
  const [loading, setLoading] = useState(true);
  const [downloading, setDownloading] = useState(false);
  const [previewOpen, setPreviewOpen] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const validateToken = async () => {
    if (!token) return;
    setLoading(true);
    setError(null);
    try {
      const res = await apiClient.post<ShareAccessInfo>('/shares/access/validate', {token});
      setInfo(res.data);
    } catch (err) {
      setError(extractApiError(err, 'This share link is invalid, expired, or has been revoked.'));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    validateToken();
  }, [token]);

  const handleDownload = async () => {
    if (!token || !info) return;
    setDownloading(true);
    setError(null);
    try {
      const res = await apiClient.get<Blob>(`/shares/access/${encodeURIComponent(token)}/download`, {
        responseType: 'blob',
      });
      triggerBlobDownload(res.data, info.file_name);
      await validateToken();
    } catch (err) {
      setError(extractApiError(err, 'Unable to download shared file.'));
    } finally {
      setDownloading(false);
    }
  };

  return (
    <div className="min-h-screen bg-slate-50 flex flex-col justify-center py-12 px-4 sm:px-6">
      <div className="sm:mx-auto sm:w-full sm:max-w-lg">
        <div className="flex items-center justify-center gap-2.5 mb-6">
          <div className="h-9 w-9 rounded-md bg-slate-900 text-white flex items-center justify-center">
            <ShieldCheck className="h-5 w-5" />
          </div>
          <span className="text-xl font-bold tracking-tight text-slate-900">TrustShare</span>
        </div>

        <div className="bg-white border border-slate-200 rounded-lg p-8">
          {loading ? (
            <div className="space-y-3 animate-pulse">
              <div className="h-5 w-48 bg-slate-200 rounded" />
              <div className="h-4 w-64 bg-slate-100 rounded" />
            </div>
          ) : error ? (
            <div className="text-center py-4">
              <AlertCircle className="h-9 w-9 text-red-600 mx-auto mb-3" />
              <h1 className="text-lg font-semibold text-slate-900">Access Unavailable</h1>
              <p className="mt-2 text-sm text-slate-600">{error}</p>
              <Link
                to="/login"
                className="inline-block mt-6 px-4 py-2 text-xs font-medium text-white bg-slate-900 rounded-md hover:bg-slate-800"
              >
                Go to Sign In
              </Link>
            </div>
          ) : info ? (
            <div>
              <div className="flex items-center gap-2 text-xs text-emerald-700 font-medium mb-2">
                <Lock className="h-3.5 w-3.5" />
                <span>Verified Encrypted Share Link</span>
              </div>
              <h1 className="text-xl font-semibold text-slate-900 break-words">{info.file_name}</h1>
              <p className="text-xs text-slate-500 mt-1">
                Shared by {info.creator_name} · Permission: {info.permission_level}
              </p>

              <dl className="mt-6 divide-y divide-slate-100 text-xs border-y border-slate-200">
                <div className="py-3 flex justify-between">
                  <dt className="text-slate-500">File Size</dt>
                  <dd className="font-mono tabular-nums text-slate-900">
                    {formatBytes(info.file_size)}
                  </dd>
                </div>
                <div className="py-3 flex justify-between">
                  <dt className="text-slate-500">Category</dt>
                  <dd className="text-slate-900">{info.category}</dd>
                </div>
                <div className="py-3 flex justify-between">
                  <dt className="text-slate-500">Expiration</dt>
                  <dd className="font-mono tabular-nums text-slate-900">
                    {formatDateTime(info.expires_at)}
                  </dd>
                </div>
                <div className="py-3 flex justify-between">
                  <dt className="text-slate-500">Downloads Used</dt>
                  <dd className="font-mono tabular-nums text-slate-900">
                    {info.download_count}
                    {info.max_downloads ? ` / ${info.max_downloads}` : ' (unlimited)'}
                  </dd>
                </div>
              </dl>

              <div className="mt-6 space-y-2.5">
                <button
                  type="button"
                  onClick={() => setPreviewOpen(true)}
                  className="w-full inline-flex items-center justify-center gap-2 py-2.5 px-4 text-sm font-medium text-slate-800 bg-white border border-slate-200 rounded-md hover:bg-slate-50 cursor-pointer"
                >
                  <Eye className="h-4 w-4" />
                  Preview Document
                </button>

                {info.can_download ? (
                  <button
                    type="button"
                    disabled={downloading}
                    onClick={handleDownload}
                    className="w-full inline-flex items-center justify-center gap-2 py-2.5 px-4 text-sm font-medium text-white bg-slate-900 rounded-md hover:bg-slate-800 disabled:opacity-60 cursor-pointer"
                  >
                    <Download className="h-4 w-4" />
                    {downloading ? 'Decrypting & Downloading...' : 'Decrypt & Download File'}
                  </button>
                ) : (
                  <p className="text-xs text-slate-600 bg-slate-50 border border-slate-200 rounded-md p-3 text-center">
                    {info.permission_level === 'VIEWER'
                      ? 'This link grants view-only inline preview access. Downloading is disabled server-side.'
                      : 'The maximum download limit for this share link has been reached.'}
                  </p>
                )}
              </div>
            </div>
          ) : null}
        </div>
      </div>

      {info && token && (
        <DocumentPreviewModal
          isOpen={previewOpen}
          onClose={() => setPreviewOpen(false)}
          fileName={info.file_name}
          contentType={info.content_type}
          fileSize={info.file_size}
          previewUrl={`/api/v1/shares/access/${encodeURIComponent(token)}/preview`}
          canDownload={info.can_download}
          onDownload={() => void handleDownload()}
          isPublicLink
        />
      )}
    </div>
  );
}
