import { useEffect, useState } from "react";
import { useRouter } from "next/router";
import api from "../../lib/api";

// Page opened from a secure share link: /s/<token>
export default function SharePage() {
  const router = useRouter();
  const { token } = router.query;
  const [info, setInfo] = useState(null);
  const [message, setMessage] = useState("");

  useEffect(() => {
    if (!token) return;
    api.get(`/s/${token}/info`)
      .then((res) => setInfo(res.data))
      .catch(() => setMessage("This link does not exist."));
  }, [token]);

  async function download() {
    setMessage("");
    try {
      const res = await api.get(`/s/${token}`, { responseType: "blob" });
      const link = document.createElement("a");
      link.href = URL.createObjectURL(res.data);
      link.download = info.file_name;
      link.click();
      api.get(`/s/${token}/info`).then((r) => setInfo(r.data));   // refresh downloads left
    } catch (err) {
      // errors arrive as a blob, so read the text inside it
      let detail = "Download failed";
      try { detail = JSON.parse(await err.response.data.text()).detail; } catch (e) {}
      setMessage(detail);
    }
  }

  const active = info && info.status === "active";

  return (
    <main className="min-h-screen flex items-center justify-center p-4">
      <div className="w-full max-w-md bg-white p-8 rounded shadow space-y-4">
        <h1 className="text-2xl font-semibold text-teal-800">TrustShare</h1>
        {!info && !message && <p className="text-sm text-slate-500">Loading...</p>}
        {info && (
          <>
            <p className="text-sm text-slate-500">A file was shared with you securely.</p>
            <div className="border rounded p-3 space-y-1 text-sm">
              <p className="font-semibold">{info.file_name}</p>
              <p>Size: {(info.size / 1024).toFixed(1)} KB</p>
              <p>Expires: {new Date(info.expires_at + "Z").toLocaleString()}</p>
              {info.downloads_left !== null && <p>Downloads left: {info.downloads_left}</p>}
              <p>Status: {info.status}</p>
              {info.login_required && <p className="text-slate-500">You need to be logged in to open this link.</p>}
            </div>
            {active && (
              <button onClick={download}
                className="w-full bg-teal-700 text-white rounded p-2 hover:bg-teal-800">
                Download file
              </button>
            )}
            {info.login_required && (
              <a href="/" className="block text-center text-sm text-teal-700 underline">Log in</a>
            )}
          </>
        )}
        {message && <p className="text-sm text-red-600">{message}</p>}
      </div>
    </main>
  );
}
