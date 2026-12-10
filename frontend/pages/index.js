import { useState } from "react";
import { useRouter } from "next/router";
import api from "../lib/api";

// Login + Register on one page
export default function Home() {
  const router = useRouter();
  const [mode, setMode] = useState("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [message, setMessage] = useState("");

  async function submit(e) {
    e.preventDefault();
    setMessage("");
    try {
      if (mode === "register") {
        await api.post("/register", { email, password });
        setMode("login");
        setMessage("Account created. You can log in now.");
      } else {
        // FastAPI's login expects form data with "username" and "password"
        const form = new URLSearchParams({ username: email, password });
        const res = await api.post("/login", form);
        localStorage.setItem("token", res.data.access_token);
        router.push("/dashboard");
      }
    } catch (err) {
      setMessage(err.response?.data?.detail || "Something went wrong");
    }
  }

  return (
    <main className="min-h-screen flex items-center justify-center p-4">
      <form onSubmit={submit} className="w-full max-w-sm bg-white p-8 rounded shadow space-y-4">
        <h1 className="text-2xl font-semibold text-teal-800">TrustShare</h1>
        <p className="text-sm text-slate-500">
          {mode === "login" ? "Log in to your files" : "Create your account"}
        </p>
        <input className="w-full border rounded p-2" type="email" placeholder="Email"
          value={email} onChange={(e) => setEmail(e.target.value)} required />
        <input className="w-full border rounded p-2" type="password"
          placeholder="Password (min 8 characters)"
          value={password} onChange={(e) => setPassword(e.target.value)} required />
        {message && <p className="text-sm text-red-600">{message}</p>}
        <button className="w-full bg-teal-700 text-white rounded p-2 hover:bg-teal-800">
          {mode === "login" ? "Log in" : "Register"}
        </button>
        <button type="button" className="w-full text-sm text-teal-700"
          onClick={() => setMode(mode === "login" ? "register" : "login")}>
          {mode === "login" ? "Need an account? Register" : "Have an account? Log in"}
        </button>
      </form>
    </main>
  );
}
