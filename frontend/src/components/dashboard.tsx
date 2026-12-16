"use client";

import { useEffect, useState } from "react";
import {
  ShieldCheck,
  LayoutDashboard,
  Folder,
  FolderOpen,
  Share2,
  Users,
  Activity,
  Bell,
  ChartNoAxesCombined,
  Settings,
  Files,
  HardDrive,
  Link,
  PanelLeftClose,
  PanelLeftOpen,
  UserCircle,
  RefreshCw,
} from "lucide-react";

import { ThemeToggle } from "@/components/theme-toggle";
import { checkBackendHealth } from "@/lib/api";

const navigation = [
  { name: "Dashboard", icon: LayoutDashboard },
  { name: "My Files", icon: Folder },
  { name: "Shared by Me", icon: Share2 },
  { name: "Shared with Me", icon: Users },
  { name: "Activity", icon: Activity },
  { name: "Notifications", icon: Bell },
  { name: "Analytics", icon: ChartNoAxesCombined },
  { name: "Settings", icon: Settings },
];

const statistics = [
  {
    name: "Total Files",
    icon: Files,
    color: "text-blue-500",
    background: "bg-blue-500/10",
  },
  {
    name: "Storage Used",
    icon: HardDrive,
    color: "text-teal-500",
    background: "bg-teal-500/10",
  },
  {
    name: "Active Shares",
    icon: Link,
    color: "text-cyan-500",
    background: "bg-cyan-500/10",
  },
  {
    name: "Security Alerts",
    icon: ShieldCheck,
    color: "text-emerald-500",
    background: "bg-emerald-500/10",
  },
];

type BackendStatus =
  | "checking"
  | "connected"
  | "offline";

export default function Dashboard() {
  const [activePage, setActivePage] =
    useState("Dashboard");

  const [collapsed, setCollapsed] =
    useState(false);

  const [backendStatus, setBackendStatus] =
    useState<BackendStatus>("checking");

  const [checking, setChecking] =
    useState(false);

  async function refreshBackendStatus() {
    setChecking(true);

    try {
      const data = await checkBackendHealth();

      setBackendStatus(
        data.status === "healthy"
          ? "connected"
          : "offline"
      );
    } catch {
      setBackendStatus("offline");
    } finally {
      setChecking(false);
    }
  }

  useEffect(() => {
    let active = true;

    async function check() {
      try {
        const data = await checkBackendHealth();

        if (active) {
          setBackendStatus(
            data.status === "healthy"
              ? "connected"
              : "offline"
          );
        }
      } catch {
        if (active) {
          setBackendStatus("offline");
        }
      }
    }

    void check();

    const interval = setInterval(check, 30000);

    return () => {
      active = false;
      clearInterval(interval);
    };
  }, []);

  const CurrentIcon =
    navigation.find(
      (item) => item.name === activePage
    )?.icon || Folder;

  return (
    <div className="flex min-h-screen bg-background">

      {/* Sidebar */}
      <aside
        className={`sticky top-0 flex h-screen
          shrink-0 flex-col border-r border-border
          bg-surface transition-all duration-200
          ${
            collapsed
              ? "w-16"
              : "w-16 md:w-60"
          }`}
      >
        {/* Brand */}
        <div
          className="flex h-20 items-center
                     justify-center gap-3 px-3"
        >
          <div
            className="flex h-10 w-10 shrink-0
                       items-center justify-center
                       rounded-xl bg-linear-to-br
                       from-blue-600 to-emerald-600
                       text-white"
          >
            <ShieldCheck size={25} />
          </div>

          {!collapsed && (
            <span
              className="hidden text-xl font-bold
                         md:block"
            >
              TrustShare
            </span>
          )}
        </div>

        {/* Collapse control */}
        <div className="hidden px-3 pb-4 md:block">
          <button
            type="button"
            onClick={() => setCollapsed(!collapsed)}
            aria-label="Toggle sidebar"
            className="flex w-full justify-center
                       rounded-lg border border-border
                       p-2 hover:bg-active"
          >
            {collapsed ? (
              <PanelLeftOpen size={18} />
            ) : (
              <PanelLeftClose size={18} />
            )}
          </button>
        </div>

        {/* Navigation */}
        <nav
          aria-label="Main navigation"
          className="flex-1 space-y-1
                     overflow-y-auto px-2"
        >
          {navigation.map((item) => {
            const Icon = item.icon;
            const selected =
              activePage === item.name;

            return (
              <button
                key={item.name}
                type="button"
                title={item.name}
                aria-label={item.name}
                aria-current={
                  selected ? "page" : undefined
                }
                onClick={() =>
                  setActivePage(item.name)
                }
                className={`flex w-full items-center
                  gap-3 rounded-lg px-3 py-3
                  text-sm transition-colors
                  ${
                    selected
                      ? "bg-active font-semibold text-active-text"
                      : "text-muted hover:bg-active hover:text-active-text"
                  }`}
              >
                <Icon
                  size={19}
                  className="shrink-0"
                />

                {!collapsed && (
                  <span
                    className="hidden whitespace-nowrap
                               md:block"
                  >
                    {item.name}
                  </span>
                )}
              </button>
            );
          })}
        </nav>

        {/* Sidebar footer */}
        {!collapsed && (
          <div
            className="hidden border-t border-border
                       p-4 text-xs text-muted md:block"
          >
            <p className="font-semibold">
              TrustShare v0.1.0
            </p>
            <p className="mt-1">
              Development environment
            </p>
          </div>
        )}
      </aside>

      {/* Main workspace */}
      <div className="min-w-0 flex-1">

        {/* Header */}
        <header
          className="sticky top-0 z-10 flex
                     flex-wrap items-center
                     justify-between gap-3
                     border-b border-border
                     bg-surface px-4 py-4 md:px-8"
        >
          <h1 className="text-lg font-semibold">
            {activePage}
          </h1>

          <div className="flex items-center gap-3">
            <button
              type="button"
              aria-label="Notifications"
              onClick={() =>
                setActivePage("Notifications")
              }
              className="rounded-lg p-2
                         hover:bg-active"
            >
              <Bell size={20} />
            </button>

            <ThemeToggle />

            <button
              type="button"
              aria-label="Account settings"
              onClick={() =>
                setActivePage("Settings")
              }
              className="rounded-full text-primary
                         dark:text-teal-400"
            >
              <UserCircle size={30} />
            </button>
          </div>
        </header>

        <main className="space-y-6 p-4 md:p-8">

          {activePage === "Dashboard" ? (
            <>
              {/* Welcome banner */}
              <section
                className="relative overflow-hidden
                           rounded-2xl bg-linear-to-r
                           from-blue-700 to-teal-700
                           p-6 text-white md:p-8"
              >
                <div
                  className="absolute -right-12
                             -top-12 h-48 w-48
                             rounded-full bg-white/10"
                />

                <div
                  className="absolute -bottom-20
                             right-20 h-40 w-40
                             rounded-full bg-white/5"
                />

                <div className="relative">
                  <p
                    className="text-xs font-semibold
                               tracking-widest
                               text-teal-100"
                  >
                    YOUR SECURE WORKSPACE
                  </p>

                  <h2
                    className="mt-3 text-2xl
                               font-bold md:text-3xl"
                  >
                    Welcome to TrustShare
                  </h2>

                  <p className="mt-2 text-blue-100">
                    Your files. Your control.
                  </p>

                  <p
                    className="mt-4 text-sm
                               text-teal-100"
                  >
                    Secure file sharing and
                    digital collaboration.
                  </p>
                </div>
              </section>

              {/* Statistics */}
              <section
                className="grid grid-cols-1 gap-4
                           sm:grid-cols-2
                           xl:grid-cols-4"
              >
                {statistics.map((item) => {
                  const Icon = item.icon;

                  return (
                    <div
                      key={item.name}
                      className="rounded-xl
                                 border border-border
                                 bg-surface p-5"
                    >
                      <div
                        className={`mb-4 flex h-11
                          w-11 items-center
                          justify-center rounded-xl
                          ${item.background}
                          ${item.color}`}
                      >
                        <Icon size={23} />
                      </div>

                      <p className="text-sm text-muted">
                        {item.name}
                      </p>

                      <p
                        className="mt-2 text-2xl
                                   font-bold"
                      >
                        —
                      </p>

                      <p
                        className="mt-1 text-xs
                                   text-muted"
                      >
                        Data integration pending
                      </p>
                    </div>
                  );
                })}
              </section>

              {/* Recent files */}
              <section
                className="rounded-xl border
                           border-border bg-surface"
              >
                <div
                  className="flex items-center
                             justify-between
                             border-b border-border
                             p-5"
                >
                  <h2 className="font-semibold">
                    Recent Files
                  </h2>

                  <button
                    type="button"
                    onClick={() =>
                      setActivePage("My Files")
                    }
                    className="text-sm font-medium
                               text-primary
                               dark:text-teal-400"
                  >
                    View files
                  </button>
                </div>

                <div
                  className="flex flex-col
                             items-center
                             justify-center p-10
                             text-center"
                >
                  <div
                    className="rounded-2xl
                               bg-teal-500/10 p-4
                               text-teal-500"
                  >
                    <FolderOpen size={38} />
                  </div>

                  <h3
                    className="mt-4
                               font-semibold"
                  >
                    Your workspace is ready
                  </h3>

                  <p
                    className="mt-2 text-sm
                               text-muted"
                  >
                    File management will be
                    available after database
                    integration.
                  </p>
                </div>
              </section>
            </>
          ) : (
            /* Upcoming module placeholder */
            <section
              className="flex min-h-80 flex-col
                         items-center justify-center
                         rounded-xl border
                         border-border bg-surface
                         p-8 text-center"
            >
              <div
                className="rounded-2xl
                           bg-teal-500/10 p-5
                           text-teal-500"
              >
                <CurrentIcon size={40} />
              </div>

              <h2
                className="mt-5 text-xl
                           font-semibold"
              >
                {activePage}
              </h2>

              <p
                className="mt-2 max-w-md
                           text-sm text-muted"
              >
                This module is planned and will
                be implemented in its respective
                development step.
              </p>

              <button
                type="button"
                onClick={() =>
                  setActivePage("Dashboard")
                }
                className="mt-6 rounded-lg
                           bg-primary px-5 py-2.5
                           text-sm font-medium
                           text-white"
              >
                Back to Dashboard
              </button>
            </section>
          )}

          {/* Backend connection status */}
          <section
            className="flex flex-wrap items-center
                       justify-between gap-3
                       rounded-xl border
                       border-border bg-surface p-4"
          >
            <div className="flex items-center gap-3">
              <span
                className={`h-3 w-3 rounded-full
                  ${
                    backendStatus === "connected"
                      ? "bg-emerald-500"
                      : backendStatus === "offline"
                        ? "bg-red-500"
                        : "bg-amber-500"
                  }`}
              />

              <div>
                <p
                  role="status"
                  className="text-sm font-medium"
                >
                  {backendStatus === "connected"
                    ? "Backend connected"
                    : backendStatus === "offline"
                      ? "Backend offline"
                      : "Checking backend..."}
                </p>

                <p className="text-xs text-muted">
                  FastAPI health endpoint
                </p>
              </div>
            </div>

            <button
              type="button"
              disabled={checking}
              onClick={refreshBackendStatus}
              className="flex items-center gap-2
                         rounded-lg border
                         border-border px-3 py-2
                         text-sm hover:bg-active
                         disabled:opacity-50"
            >
              <RefreshCw
                size={15}
                className={
                  checking ? "animate-spin" : ""
                }
              />
              Refresh
            </button>
          </section>

          <footer
            className="py-3 text-center
                       text-xs text-muted"
          >
            TrustShare · Secure File-Sharing System
          </footer>
        </main>
      </div>
    </div>
  );
}
