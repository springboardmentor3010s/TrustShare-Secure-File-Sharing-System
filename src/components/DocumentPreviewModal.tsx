import {useEffect, useState} from 'react';
import {Download, FileWarning, Loader2, ShieldAlert, X} from 'lucide-react';
import {apiClient} from '../services/apiClient';
import {formatBytes} from '../utils/format';

interface DocumentPreviewModalProps {
  isOpen: boolean;
  onClose: () => void;
  fileName: string;
  contentType: string;
  fileSize?: number;
  previewUrl: string;
  canDownload: boolean;
  onDownload?: () => void;
  isPublicLink?: boolean;
}

const TEXT_TYPES = new Set([
  'text/plain',
  'text/markdown',
  'text/csv',
  'application/csv',
  'application/json',
]);

export function DocumentPreviewModal({
  isOpen,
  onClose,
  fileName,
  contentType,
  fileSize,
  previewUrl,
  canDownload,
  onDownload,
  isPublicLink = false,
}: DocumentPreviewModalProps) {
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [blobUrl, setBlobUrl] = useState<string | null>(null);
  const [textContent, setTextContent] = useState<string | null>(null);

  const normalizedType = contentType.split(';')[0].trim().toLowerCase();
  const isPdf = normalizedType === 'application/pdf';
  const isImage = normalizedType.startsWith('image/');
  const isText = TEXT_TYPES.has(normalizedType);
  const isSupported = isPdf || isImage || isText;

  useEffect(() => {
    if (!isOpen || !isSupported) {
      return;
    }

    let revoked = false;
    let createdUrl: string | null = null;
    setLoading(true);
    setError(null);
    setBlobUrl(null);
    setTextContent(null);

    const fetchPreview = async () => {
      try {
        if (isPublicLink) {
          const resp = await fetch(previewUrl, {method: 'GET', cache: 'no-store'});
          if (!resp.ok) {
            let msg = 'Unable to load preview for this link.';
            try {
              const data = await resp.json();
              if (data?.error?.message) msg = data.error.message;
            } catch {
              // ignore non-json error body
            }
            throw new Error(msg);
          }
          const blob = await resp.blob();
          if (revoked) return;
          if (isText) {
            setTextContent(await blob.text());
          } else {
            createdUrl = URL.createObjectURL(blob);
            setBlobUrl(createdUrl);
          }
        } else {
          const res = await apiClient.get<Blob>(previewUrl, {responseType: 'blob'});
          if (revoked) return;
          if (isText) {
            setTextContent(await res.data.text());
          } else {
            createdUrl = URL.createObjectURL(res.data);
            setBlobUrl(createdUrl);
          }
        }
      } catch (err: unknown) {
        if (revoked) return;
        const message =
          err instanceof Error ? err.message : 'Unable to decrypt and preview this file.';
        setError(message);
      } finally {
        if (!revoked) setLoading(false);
      }
    };

    void fetchPreview();

    return () => {
      revoked = true;
      if (createdUrl) {
        URL.revokeObjectURL(createdUrl);
      }
    };
  }, [isOpen, isSupported, isText, isPublicLink, previewUrl]);

  if (!isOpen) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/60 p-3 sm:p-6"
      role="dialog"
      aria-modal="true"
      aria-label={`Preview ${fileName}`}
    >
      <div className="bg-white border border-slate-200 rounded-md w-full max-w-5xl max-h-[90vh] flex flex-col overflow-hidden shadow-xl">
        <div className="px-5 py-3.5 border-b border-slate-200 flex items-center justify-between gap-4 shrink-0">
          <div className="min-w-0">
            <h2 className="text-sm font-semibold text-slate-900 truncate">{fileName}</h2>
            <p className="text-xs text-slate-500 font-mono tabular-nums">
              {normalizedType}
              {fileSize !== undefined ? ` · ${formatBytes(fileSize)}` : ''} ·{' '}
              {canDownload ? 'Preview & Download' : 'View-Only Preview'}
            </p>
          </div>
          <div className="flex items-center gap-2 shrink-0">
            {canDownload && onDownload && (
              <button
                type="button"
                onClick={onDownload}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium text-white bg-slate-900 rounded-md hover:bg-slate-800 cursor-pointer"
              >
                <Download className="h-3.5 w-3.5" />
                Download
              </button>
            )}
            <button
              type="button"
              onClick={onClose}
              className="p-1.5 text-slate-500 hover:text-slate-900 hover:bg-slate-100 rounded-md cursor-pointer"
              aria-label="Close preview"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        </div>

        {!canDownload && (
          <div className="px-5 py-2 bg-slate-50 border-b border-slate-200 flex items-center gap-2 text-xs text-slate-600 shrink-0">
            <ShieldAlert className="h-3.5 w-3.5 text-slate-500 shrink-0" />
            <span>
              Direct file downloads are disabled server-side for VIEWER permission. Note: browsers
              cannot fully prevent screenshots or manual capture of displayed content.
            </span>
          </div>
        )}

        <div
          className="flex-1 min-h-[380px] bg-slate-100 overflow-auto flex items-center justify-center p-4"
          onContextMenu={!canDownload ? (e) => e.preventDefault() : undefined}
        >
          {!isSupported ? (
            <div className="bg-white border border-slate-200 rounded-md p-8 max-w-md text-center space-y-2">
              <FileWarning className="h-8 w-8 text-slate-400 mx-auto" />
              <p className="text-sm font-medium text-slate-900">Inline preview unavailable</p>
              <p className="text-xs text-slate-500 leading-relaxed">
                This file format ({normalizedType}) cannot be rendered safely inside the browser.
                {canDownload
                  ? ' Use the Download button to open it locally.'
                  : ' Ask the file owner for DOWNLOADER permission if you need a local copy.'}
              </p>
            </div>
          ) : loading ? (
            <div className="flex flex-col items-center gap-2 text-xs text-slate-600">
              <Loader2 className="h-6 w-6 animate-spin text-slate-500" />
              <span>Decrypting stream for preview…</span>
            </div>
          ) : error ? (
            <div className="bg-white border border-red-200 rounded-md p-6 max-w-md text-center space-y-1.5">
              <p className="text-sm font-medium text-red-700">Preview blocked or unavailable</p>
              <p className="text-xs text-slate-600">{error}</p>
            </div>
          ) : isPdf && blobUrl ? (
            <iframe
              title={fileName}
              src={`${blobUrl}${canDownload ? '' : '#toolbar=0&navpanes=0'}`}
              className="w-full h-[68vh] bg-white border border-slate-200 rounded-md"
            />
          ) : isImage && blobUrl ? (
            <img
              src={blobUrl}
              alt={fileName}
              draggable={canDownload}
              className="max-h-[68vh] max-w-full object-contain rounded-md border border-slate-200 bg-white select-none"
            />
          ) : isText && textContent !== null ? (
            <pre
              className={`w-full h-[68vh] overflow-auto bg-white border border-slate-200 rounded-md p-5 text-xs font-mono text-slate-800 whitespace-pre-wrap leading-relaxed ${
                !canDownload ? 'select-none' : ''
              }`}
            >
              {textContent}
            </pre>
          ) : null}
        </div>
      </div>
    </div>
  );
}
