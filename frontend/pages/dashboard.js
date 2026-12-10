import { useEffect, useState } from "react";
import { useRouter } from "next/router";
import api from "../lib/api";

const errorText = (err, fallback) => err.response?.data?.detail || fallback;

// File dashboard: upload, folders, search, filter, download, delete,
// plus Milestone 2: secure share links and key rotation
export default function Dashboard() {
  const router = useRouter();
  const [user, setUser] = useState(null);
  const [files, setFiles] = useState([]);
  const [folders, setFolders] = useState([]);
  const [search, setSearch] = useState("");
  const [category, setCategory] = useState("");
  const [folderFilter, setFolderFilter] = useState("");
  const [uploadFolder, setUploadFolder] = useState("");
  const [newFolder, setNewFolder] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [storage, setStorage] = useState(null);     // admin: where files are stored
  const [activity, setActivity] = useState(null);   // share activity being viewed

  // sharing panel
  const [sharing, setSharing] = useState(null);   // the file being shared
  const [shares, setShares] = useState([]);
  const [form, setForm] = useState({ hours: 24, maxDownloads: "", access: "anyone", email: "" });

  async function loadFiles() {
    const params = { q: search, category };
    if (folderFilter) params.folder_id = folderFilter;
    const res = await api.get("/files", { params });
    setFiles(res.data);
  }

  async function loadFolders() {
    const res = await api.get("/folders");
    setFolders(res.data);
  }

  // On page load: check login, then load data
  useEffect(() => {
    api.get("/me")
      .then((res) => {
        setUser(res.data);
        loadFolders();
        if (res.data.role === "admin") {
          api.get("/admin/storage-status").then((r) => setStorage(r.data)).catch(() => {});
        }
      })
      .catch(() => router.push("/"));
  }, []);

  // Reload the file list whenever search or filters change
  useEffect(() => {
    if (user) loadFiles();
  }, [user, search, category, folderFilter]);

  async function upload(e) {
    const file = e.target.files[0];
    if (!file) return;
    const data = new FormData();
    data.append("file", file);
    if (uploadFolder) data.append("folder_id", uploadFolder);
    try {
      setError("");
      await api.post("/files", data);
      loadFiles();
    } catch (err) {
      setError(errorText(err, "Upload failed"));
    }
    e.target.value = "";
  }

  async function download(file) {
    try {
      const res = await api.get(`/files/${file.id}/download`, { responseType: "blob" });
      const link = document.createElement("a");
      link.href = URL.createObjectURL(res.data);
      link.download = file.name;
      link.click();
    } catch (err) {
      setError("Download failed. The file could not be decrypted.");
    }
  }

  async function remove(file) {
    if (!confirm(`Delete ${file.name}?`)) return;
    await api.delete(`/files/${file.id}`);
    if (sharing && sharing.id === file.id) setSharing(null);
    loadFiles();
  }

  async function addFolder(e) {
    e.preventDefault();
    if (!newFolder) return;
    await api.post("/folders", { name: newFolder });
    setNewFolder("");
    loadFolders();
  }

  async function logout() {
    await api.post("/logout").catch(() => {});
    localStorage.removeItem("token");
    router.push("/");
  }

  // ---------- Milestone 2: key rotation ----------
  async function rotateKey(file) {
    try {
      setError("");
      await api.post(`/files/${file.id}/rotate-key`);
      setNotice(`New encryption key created for ${file.name}.`);
    } catch (err) {
      setError(errorText(err, "Key rotation failed"));
    }
  }

  async function rotateAll() {
    if (!confirm("Create new encryption keys for ALL files?")) return;
    try {
      setError("");
      const res = await api.post("/admin/rotate-keys");
      setNotice(`Keys rotated: ${res.data.rotated} file(s), failed: ${res.data.failed}.`);
    } catch (err) {
      setError(errorText(err, "Key rotation failed"));
    }
  }

  // ---------- Milestone 2: secure sharing ----------
  async function loadShares(fileId) {
    const res = await api.get(`/files/${fileId}/shares`);
    setShares(res.data);
  }

  function openShare(file) {
    setSharing(file);
    setError("");
    loadShares(file.id);
  }

  async function createShare(e) {
    e.preventDefault();
    try {
      setError("");
      await api.post(`/files/${sharing.id}/share`, {
        expires_in_hours: Number(form.hours),
        max_downloads: form.maxDownloads ? Number(form.maxDownloads) : null,
        access_level: form.access,
        shared_with: form.access === "specific_user" ? form.email : null,
      });
      loadShares(sharing.id);
    } catch (err) {
      setError(errorText(err, "Could not create the link"));
    }
  }

  async function showActivity(share) {
    if (activity && activity.shareId === share.id) { setActivity(null); return; }
    const res = await api.get(`/shares/${share.id}/activity`);
    setActivity({ shareId: share.id, events: res.data });
  }

  async function revoke(share) {
    await api.delete(`/shares/${share.id}`);
    loadShares(sharing.id);
  }

  function copyLink(share) {
    navigator.clipboard.writeText(`${window.location.origin}/s/${share.token}`);
    setNotice("Link copied.");
  }

  const accessLabel = {
    anyone: "Anyone with the link",
    logged_in: "Logged-in users only",
    specific_user: "One specific user",
  };

  if (!user) return null;

  return (
    <main className="max-w-5xl mx-auto p-4 space-y-4">
      <header className="flex justify-between items-center">
        <h1 className="text-2xl font-semibold text-teal-800">TrustShare</h1>
        <div className="text-sm">
          {user.email} ({user.role}){" "}
          {user.role === "admin" && (
            <button onClick={rotateAll} className="ml-2 text-teal-700 underline">Rotate all keys</button>
          )}
          <button onClick={logout} className="ml-2 text-teal-700 underline">Log out</button>
        </div>
      </header>

      {notice && <p className="text-sm bg-teal-50 text-teal-800 rounded p-2">{notice}</p>}

      {storage && (
        <p className="text-xs text-slate-600">
          Storage: <b>{storage.backend}</b>{" "}
          {storage.ok ? "(connected)" : `(PROBLEM: ${storage.detail})`}
          {" | "}Automatic key rotation: keys older than {storage.key_rotation_days} days
        </p>
      )}

      {/* Upload and folders */}
      <section className="bg-white p-4 rounded shadow space-y-3">
        <div className="flex flex-wrap gap-2 items-center">
          <select className="border rounded p-2" value={uploadFolder}
            onChange={(e) => setUploadFolder(e.target.value)}>
            <option value="">No folder</option>
            {folders.map((f) => <option key={f.id} value={f.id}>{f.name}</option>)}
          </select>
          <input type="file" onChange={upload} />
        </div>
        <p className="text-xs text-slate-500">
          Allowed: PNG, JPG, PDF, TXT, DOC, DOCX. Max 10 MB. Files are encrypted before storage.
        </p>
        {error && <p className="text-sm text-red-600">{error}</p>}
        <form onSubmit={addFolder} className="flex gap-2">
          <input className="border rounded p-2" placeholder="New folder name"
            value={newFolder} onChange={(e) => setNewFolder(e.target.value)} />
          <button className="bg-teal-700 text-white rounded px-3 hover:bg-teal-800">Create folder</button>
        </form>
      </section>

      {/* Search and filters */}
      <section className="flex flex-wrap gap-2">
        <input className="border rounded p-2 flex-1" placeholder="Search files"
          value={search} onChange={(e) => setSearch(e.target.value)} />
        <select className="border rounded p-2" value={category}
          onChange={(e) => setCategory(e.target.value)}>
          <option value="">All categories</option>
          <option value="image">Images</option>
          <option value="document">Documents</option>
          <option value="other">Other</option>
        </select>
        <select className="border rounded p-2" value={folderFilter}
          onChange={(e) => setFolderFilter(e.target.value)}>
          <option value="">All folders</option>
          {folders.map((f) => <option key={f.id} value={f.id}>{f.name}</option>)}
        </select>
      </section>

      {/* File list */}
      <section className="bg-white rounded shadow overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="text-left bg-slate-50">
            <tr>
              <th className="p-3">Name</th>
              <th className="p-3">Category</th>
              <th className="p-3">Size</th>
              <th className="p-3">Version</th>
              <th className="p-3">Security</th>
              <th className="p-3"></th>
            </tr>
          </thead>
          <tbody>
            {files.map((f) => (
              <tr key={f.id} className="border-t">
                <td className="p-3">{f.name}</td>
                <td className="p-3">{f.category}</td>
                <td className="p-3">{(f.size / 1024).toFixed(1)} KB</td>
                <td className="p-3">v{f.version}</td>
                <td className="p-3">
                  {f.encrypted ? "AES-256 encrypted" : "Not encrypted"}
                  <span className="block text-xs text-slate-500">
                    key created {new Date(f.key_created_at + "Z").toLocaleString()}
                  </span>
                </td>
                <td className="p-3 text-right space-x-3 whitespace-nowrap">
                  <button onClick={() => openShare(f)} className="text-teal-700 underline">Share</button>
                  <button onClick={() => rotateKey(f)} className="text-teal-700 underline">Rotate key</button>
                  <button onClick={() => download(f)} className="text-teal-700 underline">Download</button>
                  <button onClick={() => remove(f)} className="text-red-600 underline">Delete</button>
                </td>
              </tr>
            ))}
            {files.length === 0 && (
              <tr><td colSpan="6" className="p-6 text-center text-slate-500">
                No files yet. Choose a file above to upload it.
              </td></tr>
            )}
          </tbody>
        </table>
      </section>

      {/* Share panel */}
      {sharing && (
        <section className="bg-white p-4 rounded shadow space-y-4">
          <div className="flex justify-between items-center">
            <h2 className="text-lg font-semibold text-teal-800">Share: {sharing.name}</h2>
            <button onClick={() => setSharing(null)} className="text-sm text-slate-500 underline">Close</button>
          </div>

          <form onSubmit={createShare} className="grid grid-cols-1 md:grid-cols-4 gap-3 items-end">
            <label className="text-sm">Who can open it
              <select className="border rounded p-2 w-full mt-1" value={form.access}
                onChange={(e) => setForm({ ...form, access: e.target.value })}>
                <option value="anyone">Anyone with the link</option>
                <option value="logged_in">Logged-in users only</option>
                <option value="specific_user">One specific user</option>
              </select>
            </label>
            <label className="text-sm">Link expires after
              <select className="border rounded p-2 w-full mt-1" value={form.hours}
                onChange={(e) => setForm({ ...form, hours: e.target.value })}>
                <option value="1">1 hour</option>
                <option value="24">24 hours</option>
                <option value="168">7 days</option>
              </select>
            </label>
            <label className="text-sm">Download limit
              <input className="border rounded p-2 w-full mt-1" type="number" min="1"
                placeholder="No limit" value={form.maxDownloads}
                onChange={(e) => setForm({ ...form, maxDownloads: e.target.value })} />
            </label>
            <button className="bg-teal-700 text-white rounded p-2 hover:bg-teal-800">Create secure link</button>
            {form.access === "specific_user" && (
              <input className="border rounded p-2 md:col-span-4" type="email"
                placeholder="Email of the registered user"
                value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} />
            )}
          </form>

          <table className="w-full text-sm">
            <thead className="text-left bg-slate-50">
              <tr>
                <th className="p-2">Access</th>
                <th className="p-2">Expires</th>
                <th className="p-2">Downloads</th>
                <th className="p-2">Status</th>
                <th className="p-2"></th>
              </tr>
            </thead>
            <tbody>
              {shares.map((s) => (
                <tr key={s.id} className="border-t">
                  <td className="p-2">
                    {accessLabel[s.access_level]}{s.shared_with ? `: ${s.shared_with}` : ""}
                  </td>
                  <td className="p-2">{new Date(s.expires_at + "Z").toLocaleString()}</td>
                  <td className="p-2">{s.download_count}{s.max_downloads ? ` / ${s.max_downloads}` : ""}</td>
                  <td className="p-2">{s.status}</td>
                  <td className="p-2 text-right space-x-3 whitespace-nowrap">
                    <button onClick={() => showActivity(s)} className="text-teal-700 underline">Activity</button>
                    {s.status === "active" && (
                      <>
                        <button onClick={() => copyLink(s)} className="text-teal-700 underline">Copy link</button>
                        <button onClick={() => revoke(s)} className="text-red-600 underline">Revoke</button>
                      </>
                    )}
                  </td>
                </tr>
              ))}
              {shares.length === 0 && (
                <tr><td colSpan="5" className="p-4 text-center text-slate-500">No links yet for this file.</td></tr>
              )}
            </tbody>
          </table>

          {activity && (
            <div className="bg-slate-50 rounded p-3 text-sm space-y-1">
              <p className="font-semibold">Link activity</p>
              {activity.events.map((e, i) => (
                <p key={i} className="text-slate-700">
                  {new Date(e.time + "Z").toLocaleString()}: {e.kind.replace("_", " ")} by {e.user || "unknown"}
                  {e.ip ? ` (${e.ip})` : ""}{e.result && e.result !== "ok" ? `: ${e.result}` : ""}
                </p>
              ))}
              {activity.events.length === 0 && <p className="text-slate-500">No activity yet.</p>}
            </div>
          )}
        </section>
      )}
    </main>
  );
}
