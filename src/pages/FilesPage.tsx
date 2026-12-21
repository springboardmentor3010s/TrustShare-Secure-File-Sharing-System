import React, {useCallback, useEffect, useMemo, useState} from 'react';
import {Link} from 'react-router-dom';
import {
  ChevronRight,
  Download,
  FileText,
  Folder as FolderIcon,
  FolderPlus,
  Lock,
  Search,
  Share2,
  Trash2,
} from 'lucide-react';
import {AppLayout} from '../components/AppLayout';
import {ConfirmDialog} from '../components/ConfirmDialog';
import {ShareModal} from '../components/ShareModal';
import {UploadModal} from '../components/UploadModal';
import {useAuth} from '../context/AuthContext';
import {apiClient, extractApiError} from '../services/apiClient';
import type {FileItem, Folder, PaginatedResponse} from '../types/api';
import {formatBytes, formatDateShort, triggerBlobDownload} from '../utils/format';

const CATEGORIES = ['All', 'Document', 'Spreadsheet', 'Presentation', 'Image', 'Archive', 'Code', 'Text'];

export function FilesPage() {
  const {refreshUser} = useAuth();
  const [folders, setFolders] = useState<Folder[]>([]);
  const [allFolders, setAllFolders] = useState<Folder[]>([]);
  const [currentFolderId, setCurrentFolderId] = useState<string | null>(null);
  const [files, setFiles] = useState<FileItem[]>([]);
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);
  const [totalFiles, setTotalFiles] = useState(0);

  const [search, setSearch] = useState('');
  const [category, setCategory] = useState('All');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [uploadOpen, setUploadOpen] = useState(false);
  const [shareTarget, setShareTarget] = useState<FileItem | null>(null);
  const [deleteFileTarget, setDeleteFileTarget] = useState<FileItem | null>(null);
  const [deleteFolderTarget, setDeleteFolderTarget] = useState<Folder | null>(null);
  const [deleting, setDeleting] = useState(false);

  const [newFolderOpen, setNewFolderOpen] = useState(false);
  const [newFolderName, setNewFolderName] = useState('');
  const [creatingFolder, setCreatingFolder] = useState(false);

  const loadWorkspace = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const isFiltering = Boolean(search.trim() || category !== 'All');
      const [foldersRes, allFoldersRes, filesRes] = await Promise.all([
        apiClient.get<Folder[]>('/folders/', {
          params: currentFolderId ? {parent_folder_id: currentFolderId} : {},
        }),
        apiClient.get<Folder[]>('/folders/', {params: {all_folders: true}}),
        apiClient.get<PaginatedResponse<FileItem>>('/files/', {
          params: {
            ...(isFiltering
              ? {}
              : {filter_by_folder: true, ...(currentFolderId ? {folder_id: currentFolderId} : {})}),
            ...(search.trim() ? {search: search.trim()} : {}),
            ...(category !== 'All' ? {category} : {}),
            page,
            page_size: 15,
          },
        }),
      ]);
      setFolders(foldersRes.data);
      setAllFolders(allFoldersRes.data);
      setFiles(filesRes.data.items);
      setTotalPages(filesRes.data.meta.total_pages);
      setTotalFiles(filesRes.data.meta.total);
    } catch (err) {
      setError(extractApiError(err, 'Failed to load files.'));
    } finally {
      setLoading(false);
    }
  }, [currentFolderId, search, category, page]);

  useEffect(() => {
    loadWorkspace();
  }, [loadWorkspace]);

  const folderBreadcrumbs = useMemo(() => {
    const map = new Map(allFolders.map((f) => [f.id, f]));
    const trail: Folder[] = [];
    let cursor = currentFolderId ? map.get(currentFolderId) : undefined;
    while (cursor) {
      trail.unshift(cursor);
      cursor = cursor.parent_folder_id ? map.get(cursor.parent_folder_id) : undefined;
    }
    return trail;
  }, [allFolders, currentFolderId]);

  const handleCreateFolder = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newFolderName.trim()) return;
    setCreatingFolder(true);
    setError(null);
    try {
      await apiClient.post('/folders/', {
        name: newFolderName.trim(),
        parent_folder_id: currentFolderId,
      });
      setNewFolderName('');
      setNewFolderOpen(false);
      setNotice('Folder created.');
      await loadWorkspace();
    } catch (err) {
      setError(extractApiError(err, 'Could not create folder.'));
    } finally {
      setCreatingFolder(false);
    }
  };

  const handleDownload = async (file: FileItem) => {
    try {
      const res = await apiClient.get<Blob>(`/files/${file.id}/download`, {
        responseType: 'blob',
      });
      triggerBlobDownload(res.data, file.original_filename);
    } catch (err) {
      setError(extractApiError(err, 'Download failed.'));
    }
  };

  const confirmDeleteFile = async () => {
    if (!deleteFileTarget) return;
    setDeleting(true);
    try {
      await apiClient.delete(`/files/${deleteFileTarget.id}`);
      setDeleteFileTarget(null);
      setNotice('File removed from vault.');
      await Promise.all([loadWorkspace(), refreshUser()]);
    } catch (err) {
      setError(extractApiError(err, 'Failed to delete file.'));
    } finally {
      setDeleting(false);
    }
  };

  const confirmDeleteFolder = async () => {
    if (!deleteFolderTarget) return;
    setDeleting(true);
    try {
      await apiClient.delete(`/folders/${deleteFolderTarget.id}`);
      setDeleteFolderTarget(null);
      setNotice('Folder deleted.');
      await loadWorkspace();
    } catch (err) {
      setError(extractApiError(err, 'Failed to delete folder.'));
    } finally {
      setDeleting(false);
    }
  };

  return (
    <AppLayout
      title="My Encrypted Files"
      breadcrumb="Files"
      onQuickUpload={() => setUploadOpen(true)}
    >
      <div className="mb-5 flex flex-col lg:flex-row lg:items-center lg:justify-between gap-4">
        <div className="flex items-center gap-1.5 text-sm text-slate-600 flex-wrap">
          <button
            type="button"
            onClick={() => {
              setCurrentFolderId(null);
              setPage(1);
            }}
            className={`font-medium hover:text-slate-900 cursor-pointer ${
              currentFolderId === null ? 'text-slate-900' : 'text-slate-500'
            }`}
          >
            Root Vault
          </button>
          {folderBreadcrumbs.map((folder) => (
            <React.Fragment key={folder.id}>
              <ChevronRight className="h-4 w-4 text-slate-400" />
              <button
                type="button"
                onClick={() => {
                  setCurrentFolderId(folder.id);
                  setPage(1);
                }}
                className="font-medium text-slate-900 hover:underline cursor-pointer"
              >
                {folder.name}
              </button>
            </React.Fragment>
          ))}
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <div className="relative">
            <Search className="h-4 w-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="search"
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setPage(1);
              }}
              placeholder="Search filenames..."
              className="pl-9 pr-3 py-2 text-sm bg-white border border-slate-200 rounded-md w-56 text-slate-900 focus:outline-none focus:ring-2 focus:ring-blue-600/20 focus:border-blue-600"
            />
          </div>

          <select
            value={category}
            onChange={(e) => {
              setCategory(e.target.value);
              setPage(1);
            }}
            className="px-3 py-2 text-sm bg-white border border-slate-200 rounded-md text-slate-700"
          >
            {CATEGORIES.map((cat) => (
              <option key={cat} value={cat}>
                {cat === 'All' ? 'All Categories' : cat}
              </option>
            ))}
          </select>

          <button
            type="button"
            onClick={() => setNewFolderOpen(true)}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 text-xs font-medium text-slate-700 bg-white border border-slate-200 rounded-md hover:bg-slate-50 whitespace-nowrap shrink-0 cursor-pointer"
          >
            <FolderPlus className="h-3.5 w-3.5" />
            New Folder
          </button>
        </div>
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

      {!search.trim() && category === 'All' && folders.length > 0 && (
        <section className="mb-6">
          <h2 className="text-xs font-semibold text-slate-500 mb-3">Folders</h2>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
            {folders.map((folder) => (
              <div
                key={folder.id}
                className="bg-white border border-slate-200 rounded-lg px-4 py-3 flex items-center justify-between gap-2 hover:border-slate-300 transition-colors"
              >
                <button
                  type="button"
                  onClick={() => {
                    setCurrentFolderId(folder.id);
                    setPage(1);
                  }}
                  className="flex items-center gap-2.5 min-w-0 flex-1 text-left cursor-pointer"
                >
                  <FolderIcon className="h-4 w-4 text-blue-700 shrink-0" />
                  <div className="min-w-0">
                    <p className="text-sm font-medium text-slate-900 truncate">{folder.name}</p>
                    <p className="text-xs text-slate-500 font-mono tabular-nums">
                      {folder.file_count} files
                    </p>
                  </div>
                </button>
                <button
                  type="button"
                  onClick={() => setDeleteFolderTarget(folder)}
                  className="p-1.5 text-slate-400 hover:text-red-600 rounded cursor-pointer shrink-0"
                  title="Delete empty folder"
                  aria-label={`Delete folder ${folder.name}`}
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            ))}
          </div>
        </section>
      )}

      <section className="bg-white border border-slate-200 rounded-lg overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="border-b border-slate-200 bg-slate-50/70 text-xs font-medium text-slate-500">
                <th className="py-3 px-4">Filename</th>
                <th className="py-3 px-4">Category</th>
                <th className="py-3 px-4">Encryption</th>
                <th className="py-3 px-4 text-right">Size</th>
                <th className="py-3 px-4">Uploaded</th>
                <th className="py-3 px-4 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 text-sm">
              {loading ? (
                [1, 2, 3, 4].map((idx) => (
                  <tr key={idx}>
                    <td colSpan={6} className="py-4 px-4">
                      <div className="h-4 bg-slate-100 rounded animate-pulse" />
                    </td>
                  </tr>
                ))
              ) : files.length === 0 ? (
                <tr>
                  <td colSpan={6} className="py-12 px-4 text-center">
                    <FileText className="h-8 w-8 text-slate-300 mx-auto mb-2" />
                    <p className="text-sm font-medium text-slate-900">No files found</p>
                    <p className="text-xs text-slate-500 mt-1 mb-4">
                      {search.trim() || category !== 'All'
                        ? 'Try adjusting your search query or category filter.'
                        : 'Upload a file into this folder to protect it with AES-256-GCM.'}
                    </p>
                    <button
                      type="button"
                      onClick={() => setUploadOpen(true)}
                      className="px-4 py-2 text-xs font-medium text-white bg-slate-900 rounded-md hover:bg-slate-800 cursor-pointer"
                    >
                      Upload File
                    </button>
                  </td>
                </tr>
              ) : (
                files.map((file) => (
                  <tr key={file.id} className="hover:bg-slate-50/70 transition-colors">
                    <td className="py-3 px-4 max-w-xs">
                      <Link
                        to={`/files/${file.id}`}
                        className="font-medium text-slate-900 hover:text-blue-700 truncate block"
                      >
                        {file.original_filename}
                      </Link>
                      {file.folder_name && (
                        <span className="text-xs text-slate-500">{file.folder_name}</span>
                      )}
                    </td>
                    <td className="py-3 px-4 text-xs text-slate-600">{file.category}</td>
                    <td className="py-3 px-4">
                      <span className="inline-flex items-center gap-1.5 text-xs text-emerald-700 font-mono">
                        <Lock className="h-3.5 w-3.5" />
                        {file.encryption?.algorithm || 'AES-256-GCM'}
                      </span>
                    </td>
                    <td className="py-3 px-4 text-right text-xs font-mono tabular-nums text-slate-700">
                      {formatBytes(file.file_size)}
                    </td>
                    <td className="py-3 px-4 text-xs font-mono tabular-nums text-slate-500 whitespace-nowrap">
                      {formatDateShort(file.created_at)}
                    </td>
                    <td className="py-3 px-4 text-right whitespace-nowrap">
                      <div className="inline-flex items-center gap-1">
                        <button
                          type="button"
                          onClick={() => handleDownload(file)}
                          className="p-1.5 text-slate-600 hover:text-slate-900 hover:bg-slate-100 rounded cursor-pointer"
                          title="Decrypt and download"
                          aria-label={`Download ${file.original_filename}`}
                        >
                          <Download className="h-4 w-4" />
                        </button>
                        <button
                          type="button"
                          onClick={() => setShareTarget(file)}
                          className="p-1.5 text-slate-600 hover:text-blue-700 hover:bg-blue-50 rounded cursor-pointer"
                          title="Share file"
                          aria-label={`Share ${file.original_filename}`}
                        >
                          <Share2 className="h-4 w-4" />
                        </button>
                        <button
                          type="button"
                          onClick={() => setDeleteFileTarget(file)}
                          className="p-1.5 text-slate-500 hover:text-red-600 hover:bg-red-50 rounded cursor-pointer"
                          title="Delete file"
                          aria-label={`Delete ${file.original_filename}`}
                        >
                          <Trash2 className="h-4 w-4" />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>

        {totalPages > 1 && (
          <div className="px-4 py-3 border-t border-slate-200 flex items-center justify-between text-xs text-slate-600">
            <span className="font-mono tabular-nums">
              Page {page} of {totalPages} · {totalFiles} total files
            </span>
            <div className="flex items-center gap-2">
              <button
                type="button"
                disabled={page <= 1}
                onClick={() => setPage((p) => Math.max(1, p - 1))}
                className="px-3 py-1.5 border border-slate-200 rounded hover:bg-slate-50 disabled:opacity-40 cursor-pointer"
              >
                Previous
              </button>
              <button
                type="button"
                disabled={page >= totalPages}
                onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                className="px-3 py-1.5 border border-slate-200 rounded hover:bg-slate-50 disabled:opacity-40 cursor-pointer"
              >
                Next
              </button>
            </div>
          </div>
        )}
      </section>

      {newFolderOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/40 px-4">
          <div className="w-full max-w-sm bg-white border border-slate-200 rounded-lg p-6">
            <h3 className="text-base font-semibold text-slate-900">Create Folder</h3>
            <form onSubmit={handleCreateFolder} className="mt-4 space-y-4">
              <input
                type="text"
                required
                autoFocus
                value={newFolderName}
                onChange={(e) => setNewFolderName(e.target.value)}
                placeholder="e.g. Board Documents"
                className="w-full px-3 py-2 text-sm border border-slate-200 rounded-md text-slate-900"
              />
              <div className="flex justify-end gap-3">
                <button
                  type="button"
                  onClick={() => setNewFolderOpen(false)}
                  className="px-4 py-2 text-sm font-medium text-slate-700 border border-slate-200 rounded-md cursor-pointer"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={creatingFolder}
                  className="px-4 py-2 text-sm font-medium text-white bg-slate-900 rounded-md hover:bg-slate-800 cursor-pointer"
                >
                  {creatingFolder ? 'Creating...' : 'Create'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      <UploadModal
        open={uploadOpen}
        folders={allFolders}
        defaultFolderId={currentFolderId}
        onClose={() => setUploadOpen(false)}
        onUploaded={async () => {
          setNotice('File encrypted and uploaded.');
          await Promise.all([loadWorkspace(), refreshUser()]);
        }}
      />

      <ShareModal file={shareTarget} onClose={() => setShareTarget(null)} />

      <ConfirmDialog
        open={Boolean(deleteFileTarget)}
        title="Delete Encrypted File"
        description={`Permanently delete "${deleteFileTarget?.original_filename}" and revoke all active shares? This cannot be undone.`}
        confirmLabel="Delete File"
        destructive
        busy={deleting}
        onCancel={() => setDeleteFileTarget(null)}
        onConfirm={confirmDeleteFile}
      />

      <ConfirmDialog
        open={Boolean(deleteFolderTarget)}
        title="Delete Folder"
        description={`Delete folder "${deleteFolderTarget?.name}"? Empty folders can be deleted immediately.`}
        confirmLabel="Delete Folder"
        destructive
        busy={deleting}
        onCancel={() => setDeleteFolderTarget(null)}
        onConfirm={confirmDeleteFolder}
      />
    </AppLayout>
  );
}
