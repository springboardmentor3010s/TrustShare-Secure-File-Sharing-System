import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/router";
import api from "../lib/api";

const ACTIONS = ["login", "logout", "register", "file_upload", "file_download", "file_delete",
  "file_access", "share_create", "share_revoke", "share_open", "key_rotate", "key_rotate_all",
  "admin_access", "audit_verify", "audit_export"];
const PAGE = 15;
const when = (t) => new Date(t + "Z").toLocaleString();
const label = (a) => a.replace(/_/g, " ");
const resultColor = { success: "text-green-700", denied: "text-red-600", failed: "text-red-600" };
const EMPTY = { action: "", result: "", user: "", hours: "" };

// Milestone 3: activity monitoring (everyone) and audit log (admin)
export default function Monitoring() {
  const router = useRouter();
  const [user, setUser] = useState(null);
  const [tab, setTab] = useState("activity");
  const [summary, setSummary] = useState(null);
  const [rows, setRows] = useState([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(0);
  const [filters, setFilters] = useState(EMPTY);
  const [auto, setAuto] = useState(false);
  const [verify, setVerify] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api.get("/me").then((res) => setUser(res.data)).catch(() => router.push("/"));
  }, []);

  async function load() {
    try {
      setError("");
      const params = { skip: page * PAGE, limit: PAGE };
      if (filters.action) params.action = filters.action;
      if (filters.result) params.result = filters.result;
      if (filters.user) params.user = filters.user;
      if (filters.hours) params.hours = filters.hours;
      const url = tab === "audit" ? "/admin/audit" : tab === "logins" ? "/activity/logins" : "/activity";
      const res = await api.get(url, { params });
      setRows(res.data.events);
      setTotal(res.data.total);
      const sum = await api.get("/activity/summary");
      setSummary(sum.data);
    } catch (err) {
      setError(err.response?.data?.detail || "Could not load the log");
    }
  }

  // Reload whenever the tab, page or filters change
  useEffect(() => { if (user) load(); }, [user, tab, page, filters]);

  // Optional live view: refresh every 15 seconds
  useEffect(() => {
    if (!auto) return;
    const timer = setInterval(load, 15000);
    return () => clearInterval(timer);
  }, [auto, user, tab, page, filters]);

  function switchTab(next) {
    setTab(next);
    setPage(0);
    setFilters(EMPTY);
    setVerify(null);
  }

  function setFilter(key, value) {
    setFilters({ ...filters, [key]: value });
    setPage(0);
  }

  async function runVerify() {
    try {
      const res = await api.get("/admin/audit/verify");
      setVerify(res.data);
      load();
    } catch (err) {
      setError(err.response?.data?.detail || "Could not verify the log");
    }
  }

  async function exportCsv() {
    try {
      const res = await api.get("/admin/audit/export", { responseType: "blob" });
      const link = document.createElement("a");
      link.href = URL.createObjectURL(res.data);
      link.download = "trustshare_audit_log.csv";
      link.click();
      load();
    } catch (err) {
      setError("Export failed");
    }
  }

  async function logout() {
    await api.post("/logout").catch(() => {});
    localStorage.removeItem("token");
    router.push("/");
  }

  if (!user) return null;
  const isAdmin = user.role === "admin";
  const pages = Math.max(1, Math.ceil(total / PAGE));
  const cards = summary ? [
    ["Logins", summary.logins, false],
    ["Failed logins", summary.failed_logins, summary.failed_logins > 0],
    ["Uploads", summary.uploads, false],
    ["Downloads", summary.downloads, false],
    ["Link downloads", summary.link_downloads, false],
    ["Security events", summary.security_events, summary.security_events > 0],
  ] : [];

  return (
    <main className="max-w-5xl mx-auto p-4 space-y-4">
      <header className="flex justify-between items-center">
        <h1 className="text-2xl font-semibold text-teal-800">TrustShare: Monitoring</h1>
        <div className="text-sm">
          <Link href="/dashboard" className="mr-2 text-teal-700 underline">Dashboard</Link>
          {user.email} ({user.role}){" "}
          <button onClick={logout} className="ml-2 text-teal-700 underline">Log out</button>
        </div>
      </header>

      {/* Summary of the last 24 hours */}
      <section>
        <p className="text-sm text-slate-600 mb-2">
          Last 24 hours{isAdmin ? ", all users" : ", your activity"}
        </p>
        <div className="grid grid-cols-2 md:grid-cols-6 gap-3">
          {cards.map(([name, value, danger]) => (
            <div key={name} className="bg-white rounded shadow p-3">
              <p className={`text-2xl font-semibold ${danger ? "text-red-600" : "text-teal-800"}`}>{value}</p>
              <p className="text-xs text-slate-600">{name}</p>
            </div>
          ))}
        </div>
      </section>

      {/* Tabs */}
      <section className="flex flex-wrap gap-2 items-center">
        {[["activity", "Activity"], ["logins", "Login activity"], ...(isAdmin ? [["audit", "Audit log"]] : [])].map(([key, name]) => (
          <button key={key} onClick={() => switchTab(key)}
            className={`rounded px-3 py-2 text-sm ${tab === key ? "bg-teal-700 text-white" : "bg-white text-teal-800 shadow"}`}>
            {name}
          </button>
        ))}
        <label className="ml-auto text-sm text-slate-600 flex items-center gap-1">
          <input type="checkbox" checked={auto} onChange={(e) => setAuto(e.target.checked)} />
          Auto-refresh (15 s)
        </label>
        <button onClick={load} className="text-sm text-teal-700 underline">Refresh</button>
      </section>

      {/* Filters */}
      <section className="flex flex-wrap gap-2">
        {tab !== "logins" && (
          <select className="border rounded p-2 text-sm" value={filters.action}
            onChange={(e) => setFilter("action", e.target.value)}>
            <option value="">All actions</option>
            {ACTIONS.map((a) => <option key={a} value={a}>{label(a)}</option>)}
          </select>
        )}
        <select className="border rounded p-2 text-sm" value={filters.result}
          onChange={(e) => setFilter("result", e.target.value)}>
          <option value="">Any result</option>
          <option value="success">Success</option>
          <option value="denied">Denied</option>
          <option value="failed">Failed</option>
        </select>
        {tab !== "logins" && (
          <select className="border rounded p-2 text-sm" value={filters.hours}
            onChange={(e) => setFilter("hours", e.target.value)}>
            <option value="">Any time</option>
            <option value="1">Last hour</option>
            <option value="24">Last 24 hours</option>
            <option value="168">Last 7 days</option>
          </select>
        )}
        {isAdmin && (
          <input className="border rounded p-2 text-sm" placeholder="User email"
            value={filters.user} onChange={(e) => setFilter("user", e.target.value)} />
        )}
        {tab === "audit" && (
          <div className="ml-auto flex gap-2">
            <button onClick={runVerify} className="bg-teal-700 text-white rounded px-3 py-2 text-sm hover:bg-teal-800">
              Verify integrity
            </button>
            <button onClick={exportCsv} className="bg-white text-teal-800 shadow rounded px-3 py-2 text-sm">
              Export CSV
            </button>
          </div>
        )}
      </section>

      {verify && (
        <p className={`text-sm rounded p-2 ${verify.ok ? "bg-green-50 text-green-800" : "bg-red-50 text-red-700"}`}>
          {verify.ok
            ? `Audit log intact: ${verify.checked} records checked, none changed or removed.`
            : `Audit log problem: ${verify.problem}. ${verify.checked} records checked before the problem.`}
        </p>
      )}
      {error && <p className="text-sm text-red-600">{error}</p>}

      {/* Log table */}
      <section className="bg-white rounded shadow overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="text-left bg-slate-50">
            <tr>
              {tab === "audit" && <th className="p-3">#</th>}
              <th className="p-3">Time</th>
              <th className="p-3">User</th>
              <th className="p-3">Action</th>
              <th className="p-3">Result</th>
              <th className="p-3">Details</th>
              <th className="p-3">IP</th>
              {tab === "audit" && <th className="p-3">Hash</th>}
            </tr>
          </thead>
          <tbody>
            {rows.map((e) => (
              <tr key={e.seq} className="border-t">
                {tab === "audit" && <td className="p-3">{e.seq}</td>}
                <td className="p-3 whitespace-nowrap">{when(e.time)}</td>
                <td className="p-3">{e.user || "unknown"}</td>
                <td className="p-3">{label(e.action)}</td>
                <td className={`p-3 ${resultColor[e.result] || ""}`}>{e.result}</td>
                <td className="p-3">{e.details || ""}</td>
                <td className="p-3">{e.ip || ""}</td>
                {tab === "audit" && <td className="p-3 font-mono text-xs text-slate-500">{e.hash.slice(0, 12)}</td>}
              </tr>
            ))}
            {rows.length === 0 && (
              <tr><td colSpan="8" className="p-6 text-center text-slate-500">No records match.</td></tr>
            )}
          </tbody>
        </table>
      </section>

      {/* Paging */}
      <section className="flex justify-between items-center text-sm text-slate-600">
        <span>{total} record(s), page {page + 1} of {pages}</span>
        <span className="space-x-3">
          <button disabled={page === 0} onClick={() => setPage(page - 1)}
            className="text-teal-700 underline disabled:text-slate-400 disabled:no-underline">Previous</button>
          <button disabled={page + 1 >= pages} onClick={() => setPage(page + 1)}
            className="text-teal-700 underline disabled:text-slate-400 disabled:no-underline">Next</button>
        </span>
      </section>
    </main>
  );
}
