import React, {useEffect, useState} from 'react';
import {Link, useLocation, useNavigate} from 'react-router-dom';
import {
  Activity,
  BarChart3,
  Bell,
  FolderOpen,
  LayoutDashboard,
  LogOut,
  Menu,
  Share2,
  Shield,
  ShieldCheck,
  Upload,
  User as UserIcon,
  X,
} from 'lucide-react';
import {useAuth} from '../context/AuthContext';
import {apiClient} from '../services/apiClient';
import {formatBytes} from '../utils/format';

const ADMIN_ROLES = new Set(['Super Admin', 'Organization Admin']);

interface AppLayoutProps {
  title: string;
  breadcrumb?: string;
  onQuickUpload?: () => void;
  children: React.ReactNode;
}

export function AppLayout({title, breadcrumb, onQuickUpload, children}: AppLayoutProps) {
  const {user, logout} = useAuth();
  const location = useLocation();
  const navigate = useNavigate();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [unreadCount, setUnreadCount] = useState(0);

  const isAdmin = Boolean(user && ADMIN_ROLES.has(user.role.name));
  const usedPct = user
    ? Math.min(100, Math.round((user.storage_used_bytes / Math.max(1, user.storage_quota_bytes)) * 100))
    : 0;

  useEffect(() => {
    if (!user) return;
    let active = true;
    apiClient
      .get<{unread_count: number}>('/notifications/unread-count')
      .then((res) => {
        if (active) setUnreadCount(res.data.unread_count);
      })
      .catch(() => {
        // non-blocking
      });
    return () => {
      active = false;
    };
  }, [user, location.pathname]);

  const navItems = [
    {to: '/dashboard', label: 'Dashboard', icon: LayoutDashboard},
    {to: '/files', label: 'My Files', icon: FolderOpen},
    {to: '/shared', label: 'Shared Files', icon: Share2},
    {to: '/analytics', label: 'Analytics', icon: BarChart3},
    {to: '/activity', label: 'Activity History', icon: Activity},
    {to: '/notifications', label: 'Notifications', icon: Bell, badge: unreadCount},
    {to: '/profile', label: 'Account Settings', icon: UserIcon},
    ...(isAdmin ? [{to: '/admin', label: 'Administration', icon: Shield}] : []),
  ];

  const handleLogout = async () => {
    await logout();
    navigate('/login', {replace: true});
  };

  const sidebarContent = (
    <div className="flex flex-col h-full bg-white border-r border-slate-200 w-64">
      <div className="h-16 px-5 flex items-center gap-2.5 border-b border-slate-200 shrink-0">
        <div className="h-8 w-8 rounded-md bg-slate-900 text-white flex items-center justify-center shrink-0">
          <ShieldCheck className="h-4 w-4" />
        </div>
        <span className="text-base font-bold tracking-tight text-slate-900 whitespace-nowrap">
          TrustShare
        </span>
      </div>

      <nav className="flex-1 px-3 py-4 space-y-1 overflow-y-auto">
        {navItems.map((item) => {
          const Icon = item.icon;
          const active =
            location.pathname === item.to ||
            (item.to === '/files' && location.pathname.startsWith('/files/'));
          return (
            <Link
              key={item.to}
              to={item.to}
              onClick={() => setMobileOpen(false)}
              className={`flex items-center justify-between gap-2 px-3 py-2 text-sm font-medium rounded-md transition-colors whitespace-nowrap ${
                active
                  ? 'bg-slate-900 text-white'
                  : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900'
              }`}
            >
              <span className="flex items-center gap-3 min-w-0">
                <Icon className="h-4 w-4 shrink-0" />
                <span className="truncate">{item.label}</span>
              </span>
              {typeof item.badge === 'number' && item.badge > 0 && (
                <span
                  className={`font-mono tabular-nums text-[11px] font-semibold px-1.5 py-0.5 rounded-sm ${
                    active ? 'bg-white/20 text-white' : 'bg-blue-50 text-blue-700'
                  }`}
                >
                  {item.badge > 99 ? '99+' : item.badge}
                </span>
              )}
            </Link>
          );
        })}
      </nav>

      {user && (
        <div className="p-4 border-t border-slate-200 space-y-3">
          <div>
            <div className="flex items-center justify-between text-xs text-slate-600 mb-1.5">
              <span>Vault Storage</span>
              <span className="font-mono tabular-nums">{usedPct}%</span>
            </div>
            <div className="h-1.5 w-full bg-slate-100 rounded-full overflow-hidden">
              <div
                className="h-full bg-blue-700 rounded-full"
                style={{width: `${usedPct}%`}}
              />
            </div>
            <p className="text-xs text-slate-500 font-mono tabular-nums mt-1.5">
              {formatBytes(user.storage_used_bytes)} / {formatBytes(user.storage_quota_bytes)}
            </p>
          </div>

          <div className="pt-3 border-t border-slate-100 flex items-center justify-between gap-2">
            <div className="min-w-0">
              <p className="text-xs font-semibold text-slate-900 truncate">{user.full_name}</p>
              <p className="text-xs text-slate-500 truncate">{user.role.name}</p>
            </div>
            <button
              type="button"
              onClick={handleLogout}
              title="Sign out"
              className="p-2 text-slate-500 hover:text-red-600 hover:bg-red-50 rounded-md transition-colors cursor-pointer shrink-0"
              aria-label="Sign out"
            >
              <LogOut className="h-4 w-4" />
            </button>
          </div>
        </div>
      )}
    </div>
  );

  return (
    <div className="min-h-screen bg-slate-50 flex">
      <aside className="hidden lg:block shrink-0">{sidebarContent}</aside>

      {mobileOpen && (
        <div className="fixed inset-0 z-40 lg:hidden flex">
          <div
            className="fixed inset-0 bg-slate-950/40"
            onClick={() => setMobileOpen(false)}
          />
          <div className="relative z-50 flex">
            {sidebarContent}
            <button
              type="button"
              onClick={() => setMobileOpen(false)}
              className="m-3 h-9 w-9 bg-white rounded-md flex items-center justify-center text-slate-700"
              aria-label="Close navigation"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        </div>
      )}

      <div className="flex-1 min-w-0 flex flex-col">
        <header className="h-16 bg-white border-b border-slate-200 px-4 sm:px-8 flex items-center justify-between gap-6 shrink-0">
          <div className="flex items-center gap-3 min-w-0">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              className="lg:hidden p-2 text-slate-600 hover:text-slate-900 rounded-md"
              aria-label="Open navigation"
            >
              <Menu className="h-5 w-5" />
            </button>
            <div className="min-w-0">
              <div className="flex items-center gap-2 text-xs text-slate-500 whitespace-nowrap">
                <span>TrustShare</span>
                {breadcrumb && (
                  <>
                    <span aria-hidden="true">/</span>
                    <span className="truncate">{breadcrumb}</span>
                  </>
                )}
              </div>
              <h1 className="text-base sm:text-lg font-semibold text-slate-900 truncate">
                {title}
              </h1>
            </div>
          </div>

          <div className="flex items-center gap-2.5 shrink-0">
            <Link
              to="/notifications"
              className="relative p-2 text-slate-600 hover:text-slate-900 hover:bg-slate-100 rounded-md transition-colors"
              aria-label="Notifications"
            >
              <Bell className="h-4 w-4" />
              {unreadCount > 0 && (
                <span className="absolute top-1.5 right-1.5 h-2 w-2 rounded-full bg-blue-700" />
              )}
            </Link>
            {onQuickUpload ? (
              <button
                type="button"
                onClick={onQuickUpload}
                className="inline-flex items-center gap-2 px-4 py-2 text-xs font-medium text-white bg-slate-900 rounded-md hover:bg-slate-800 transition-colors whitespace-nowrap shrink-0 cursor-pointer"
              >
                <Upload className="h-3.5 w-3.5" />
                Upload File
              </button>
            ) : (
              <Link
                to="/files"
                className="inline-flex items-center gap-2 px-4 py-2 text-xs font-medium text-white bg-slate-900 rounded-md hover:bg-slate-800 transition-colors whitespace-nowrap shrink-0"
              >
                <Upload className="h-3.5 w-3.5" />
                Upload File
              </Link>
            )}
          </div>
        </header>

        <main className="flex-1 p-4 sm:p-8 max-w-[1360px] w-full mx-auto">{children}</main>
      </div>
    </div>
  );
}
