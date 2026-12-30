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

export default function Register() {
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");

  const [accountType, setAccountType] = useState<
    "Individual User" | "Organization User"
  >("Individual User");

  const [organizationName, setOrganizationName] = useState("");
  const [message, setMessage] = useState("");
  const [isError, setIsError] = useState(false);
  const [loading, setLoading] = useState(false);

  const handleRegister = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();

    setLoading(true);
    setMessage("");
    setIsError(false);

    try {
      const response = await fetch(`${API}/api/auth/register`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          name: name.trim(),
          email: email.trim(),
          password,
          account_type: accountType,
          organization_name:
            accountType === "Organization User"
              ? organizationName.trim()
              : null,
        }),
      });

      const data = await response.json();

      if (!response.ok) {
        const errorMessage = Array.isArray(data.detail)
          ? data.detail
              .map((item: { msg?: string }) => item.msg)
              .join(", ")
          : data.detail;

        throw new Error(errorMessage || "Registration failed.");
      }

      setMessage("Account created successfully! You can now log in.");
      setIsError(false);

      setName("");
      setEmail("");
      setPassword("");
      setOrganizationName("");
      setAccountType("Individual User");
    } catch (error) {
      setIsError(true);
      setMessage(
        error instanceof Error
          ? error.message
          : "Something went wrong."
      );
    } finally {
      setLoading(false);
    }
  };

  return (
    <main className="auth-page">
      <AuthIntro mode="register" />
      <form
        onSubmit={handleRegister}
        className="auth-card register-card"
      >
        <Link href="/" className="auth-brand">
          <span className="brand-icon">T</span>
          <span>TrustShare</span>
        </Link>

        <div className="auth-heading">
          <h1>Create Your Account</h1>
          <p>
            Set up your secure workspace and start sharing files
            with confidence.
          </p>
        </div>

        <div className="auth-form">
          <div className="auth-field">
            <label htmlFor="name">Full Name</label>
            <input
              id="name"
              type="text"
              placeholder="Enter your full name"
              value={name}
              onChange={(e) => setName(e.target.value)}
              required
              minLength={2}
              maxLength={100}
              autoComplete="name"
            />
          </div>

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
            <label htmlFor="accountType">Account Type</label>
            <select
              id="accountType"
              value={accountType}
              onChange={(e) => {
                setAccountType(
                  e.target.value as
                    | "Individual User"
                    | "Organization User"
                );
                setMessage("");
              }}
            >
              <option value="Individual User">Individual User</option>
              <option value="Organization User">Organization User</option>
            </select>
            <p className="auth-hint">
              Choose an individual workspace or create a shared
              organization workspace.
            </p>
          </div>

          {accountType === "Organization User" && (
            <div className="auth-field">
              <label htmlFor="organizationName">
                Organization Name
              </label>
              <input
                id="organizationName"
                type="text"
                placeholder="Enter your organization name"
                value={organizationName}
                onChange={(e) => setOrganizationName(e.target.value)}
                required
                minLength={2}
                maxLength={150}
              />
              <p className="auth-hint">
                You will become the first administrator of this
                organization.
              </p>
            </div>
          )}

          <div className="auth-field">
            <label htmlFor="password">Password</label>
            <input
              id="password"
              type="password"
              placeholder="Create a password (minimum 8 characters)"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
              minLength={8}
              maxLength={72}
              autoComplete="new-password"
            />
          </div>

          <button
            type="submit"
            disabled={loading}
            className="auth-submit"
          >
            {loading ? "Creating account..." : "Create Account"}
          </button>

          {message && (
            <p
              className={`auth-message ${
                isError ? "error" : "success"
              }`}
              role="status"
            >
              {message}
            </p>
          )}
        </div>

        <div className="auth-footer">
          <p>
            Already registered?{" "}
            <Link href="/login">Log in</Link>
          </p>
        </div>

        <div className="auth-security">
          <span>🔒</span>
          Your files. Your privacy. Your control.
        </div>
      </form>
    </main>
  );
}