import React, {useRef, useState} from 'react';
import {Lock, Upload, X} from 'lucide-react';
import {apiClient, extractApiError} from '../services/apiClient';
import type {FileItem, Folder} from '../types/api';
import {formatBytes} from '../utils/format';

interface UploadModalProps {
  open: boolean;
  folders: Folder[];
  defaultFolderId?: string | null;
  onClose: () => void;
  onUploaded: (file: FileItem) => void;
}

export function UploadModal({
  open,
  folders,
  defaultFolderId = null,
  onClose,
  onUploaded,
}: UploadModalProps) {
  const inputRef = useRef<HTMLInputElement | null>(null);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [folderId, setFolderId] = useState<string>(defaultFolderId || '');
  const [progress, setProgress] = useState<number>(0);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (!open) return null;

  const resetAndClose = () => {
    if (uploading) return;
    setSelectedFile(null);
    setProgress(0);
    setError(null);
    onClose();
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedFile) {
      setError('Select a file to encrypt and upload.');
      return;
    }

    setUploading(true);
    setError(null);
    setProgress(0);

    const formData = new FormData();
    formData.append('file', selectedFile);
    if (folderId) {
      formData.append('folder_id', folderId);
    }

    try {
      const res = await apiClient.post<FileItem>('/files/upload', formData, {
        headers: {'Content-Type': 'multipart/form-data'},
        onUploadProgress: (evt) => {
          if (evt.total) {
            setProgress(Math.round((evt.loaded * 100) / evt.total));
          }
        },
      });
      setSelectedFile(null);
      setProgress(0);
      onUploaded(res.data);
      onClose();
    } catch (err) {
      setError(extractApiError(err, 'Upload failed.'));
    } finally {
      setUploading(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/40 px-4"
      role="dialog"
      aria-modal="true"
    >
      <div className="w-full max-w-lg bg-white border border-slate-200 rounded-lg p-6">
        <div className="flex items-center justify-between pb-4 border-b border-slate-200">
          <div>
            <h2 className="text-lg font-semibold text-slate-900">Encrypt and Upload File</h2>
            <p className="text-xs text-slate-500 mt-0.5">
              Encrypted server-side with a unique 256-bit AES-GCM data key before storage.
            </p>
          </div>
          <button
            type="button"
            onClick={resetAndClose}
            disabled={uploading}
            className="p-1.5 text-slate-500 hover:text-slate-900 rounded-md cursor-pointer"
            aria-label="Close upload dialog"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="mt-5 space-y-4">
          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1.5">
              Target Folder
            </label>
            <select
              value={folderId}
              onChange={(e) => setFolderId(e.target.value)}
              disabled={uploading}
              className="w-full px-3 py-2 text-sm bg-white border border-slate-200 rounded-md text-slate-900 focus:outline-none focus:ring-2 focus:ring-blue-600/20 focus:border-blue-600"
            >
              <option value="">Root Workspace</option>
              {folders.map((folder) => (
                <option key={folder.id} value={folder.id}>
                  {folder.name}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-700 mb-1.5">
              Select File
            </label>
            <div
              onClick={() => !uploading && inputRef.current?.click()}
              className="border border-dashed border-slate-300 rounded-md p-6 text-center hover:border-slate-400 hover:bg-slate-50/60 transition-colors cursor-pointer"
            >
              <input
                ref={inputRef}
                type="file"
                className="hidden"
                onChange={(e) => {
                  const file = e.target.files?.[0] || null;
                  setSelectedFile(file);
                  setError(null);
                }}
              />
              <Upload className="h-6 w-6 text-slate-400 mx-auto mb-2" />
              {selectedFile ? (
                <div>
                  <p className="text-sm font-medium text-slate-900 truncate">{selectedFile.name}</p>
                  <p className="text-xs text-slate-500 font-mono tabular-nums mt-1">
                    {formatBytes(selectedFile.size)} · {selectedFile.type || 'application/octet-stream'}
                  </p>
                </div>
              ) : (
                <div>
                  <p className="text-sm font-medium text-slate-700">Click to choose a file</p>
                  <p className="text-xs text-slate-500 mt-1">
                    PDF, DOCX, XLSX, PPTX, PNG, JPG, TXT, CSV, JSON, ZIP (max 100 MB)
                  </p>
                </div>
              )}
            </div>
          </div>

          {uploading && (
            <div>
              <div className="flex items-center justify-between text-xs text-slate-600 mb-1">
                <span>Uploading and encrypting stream...</span>
                <span className="font-mono tabular-nums">{progress}%</span>
              </div>
              <div className="h-1.5 w-full bg-slate-100 rounded-full overflow-hidden">
                <div
                  className="h-full bg-blue-700 transition-all duration-150"
                  style={{width: `${progress}%`}}
                />
              </div>
            </div>
          )}

          {error && (
            <div className="p-3 text-xs text-red-700 bg-red-50 border border-red-200 rounded-md">
              {error}
            </div>
          )}

          <div className="flex items-center justify-between pt-2">
            <div className="flex items-center gap-1.5 text-xs text-slate-500">
              <Lock className="h-3.5 w-3.5 text-emerald-600" />
              <span>AES-256-GCM Envelope Encryption</span>
            </div>
            <div className="flex items-center gap-3">
              <button
                type="button"
                onClick={resetAndClose}
                disabled={uploading}
                className="px-4 py-2 text-sm font-medium text-slate-700 bg-white border border-slate-200 rounded-md hover:bg-slate-50 whitespace-nowrap shrink-0 cursor-pointer"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={uploading || !selectedFile}
                className="px-4 py-2 text-sm font-medium text-white bg-slate-900 rounded-md hover:bg-slate-800 disabled:opacity-50 whitespace-nowrap shrink-0 cursor-pointer"
              >
                {uploading ? 'Encrypting...' : 'Upload File'}
              </button>
            </div>
          </div>
        </form>
      </div>
    </div>
  );
}
