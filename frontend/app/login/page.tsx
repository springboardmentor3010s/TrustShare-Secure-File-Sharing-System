"use client";

import { useState } from "react";
import Link from "next/link";
import AuthIntro from "../_components/AuthIntro";

const API =
  process.env.NEXT_PUBLIC_API_URL?.trim().replace(/\/+$/, "") ||
  (
    typeof window !== "undefined" &&
  !(["localhost", "127.0.0.1"].includes(window.location.hostname) &&
    window.location.port === "3000")
    ? window.location.origin
    : "http://127.0.0.1:8000"
  );

function getUserRoles(token: string): string[] {
  try {
    const payload = token.split(".")[1];

    if (!payload) return [];

    const base64 = payload
      .replace(/-/g, "+")
      .replace(/_/g, "/");

    const decoded = JSON.parse(
      atob(base64.padEnd(Math.ceil(base64.length / 4) * 4, "="))
    );

    const roles = decoded.roles ?? decoded.role ?? [];

    if (Array.isArray(roles)) {
      return roles
        .map((role) =>
          typeof role === "string" ? role : role?.name
        )
        .filter(Boolean);
    }

    return typeof roles === "string" ? [roles] : [];
  } catch {
    return [];
  }
}

export default function Login() {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [message, setMessage] = useState("");
  const [loading, setLoading] = useState(false);
  const [showPassword, setShowPassword] = useState(false);

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();

    setLoading(true);
    setMessage("");

    try {
      const response = await fetch(`${API}/api/auth/login`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          email: email.trim().toLowerCase(),
          password,
        }),
      });

      const data = await response.json();

      if (!response.ok) {
        throw new Error(data.detail || "Login failed");
      }

      const token = data.access_token;

      if (!token) {
        throw new Error("Login token was not received.");
      }

      // Store the token before checking organization membership.
      sessionStorage.setItem("access_token", token);

      const roles = getUserRoles(token);

      // Global administrator access takes priority.
      if (roles.includes("Administrator")) {
        window.location.replace("/admin");
        return;
      }

      // IMPORTANT:
      // Organization access is determined by actual active
      // organization membership, not only the global JWT role.
      const organizationResponse = await fetch(
        `${API}/api/organizations/my`,
        {
          method: "GET",
          headers: {
            Authorization: `Bearer ${token}`,
          },
        }
      );

      if (organizationResponse.ok) {
        const organizationData = await organizationResponse.json();

        const organizations = Array.isArray(
          organizationData.organizations
        )
          ? organizationData.organizations
          : [];

        if (organizations.length > 0) {
          window.location.replace("/organization");
          return;
        }
      } else if (organizationResponse.status === 401) {
        throw new Error(
          "Your login session is invalid. Please log in again."
        );
      }

      // Fallback for users who have the global organization role
      // but do not currently have an active organization membership.
      if (roles.includes("Organization User")) {
        window.location.replace("/organization");
        return;
      }

      if (roles.includes("Individual User")) {
        window.location.replace("/dashboard");
        return;
      }

      // Keep the account authenticated so that the user is not
      // unnecessarily logged out because of an unknown role.
      throw new Error(
        "Your account does not have an active organization membership or a recognized account category. Please contact your administrator."
      );
    } catch (error) {
      sessionStorage.removeItem("access_token");

      setMessage(
        error instanceof Error
          ? error.message
          : "Something went wrong. Please try again."
      );
    } finally {
      setLoading(false);
    }
  };

  return (
    <main className="auth-page">
      <AuthIntro mode="login" />
      <div className="auth-card">
        <Link href="/" className="auth-brand">
          <span className="brand-icon">T</span>
          <span>TrustShare</span>
        </Link>

        <div className="auth-heading">
          <h1>Welcome Back!</h1>
          <p>
            Log in to access your secure file-sharing workspace.
          </p>
        </div>

        <form onSubmit={handleLogin} className="auth-form">
          <div className="auth-field">
            <label htmlFor="email">Email Address</label>
            <input
              id="email"
              type="email"
              placeholder="Enter your email address"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              required
              autoComplete="email"
            />
          </div>

          <div className="auth-field">
            <label htmlFor="password">Password</label>

            <div className="password-wrapper">
              <input
                id="password"
                type={showPassword ? "text" : "password"}
                placeholder="Enter your password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
                autoComplete="current-password"
              />

              <button
                type="button"
                className="password-toggle"
                onClick={() => setShowPassword(!showPassword)}
              >
                {showPassword ? "Hide" : "Show"}
              </button>
            </div>
          </div>

          <button
            type="submit"
            disabled={loading}
            className="auth-submit"
          >
            {loading ? "Checking your account..." : "Log In"}
          </button>

          {message && (
            <p className="auth-message error" role="alert">
              {message}
            </p>
          )}
        </form>

        <div className="auth-footer">
          <p>
            New to TrustShare?{" "}
            <Link href="/register">Create an account</Link>
          </p>
        </div>

        <div className="auth-security">
          <span>🔒</span>
          Your files. Your privacy. Your control.
        </div>
      </div>
    </main>
  );
}