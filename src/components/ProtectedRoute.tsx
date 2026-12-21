import React from 'react';
import {Navigate, useLocation} from 'react-router-dom';
import {useAuth} from '../context/AuthContext';

const ADMIN_ROLES = new Set(['Super Admin', 'Organization Admin']);

export function ProtectedRoute({
  children,
  requireAdmin = false,
}: {
  children: React.ReactNode;
  requireAdmin?: boolean;
}) {
  const {isAuthenticated, isLoading, user} = useAuth();
  const location = useLocation();

  if (isLoading) {
    return (
      <div className="min-h-screen bg-slate-50 flex items-center justify-center">
        <div className="w-full max-w-sm px-6 py-8 bg-white border border-slate-200 rounded-lg">
          <div className="h-4 w-32 bg-slate-200 rounded animate-pulse mb-3" />
          <div className="h-3 w-48 bg-slate-100 rounded animate-pulse" />
        </div>
      </div>
    );
  }

  if (!isAuthenticated) {
    return <Navigate to="/login" state={{from: location.pathname}} replace />;
  }

  if (requireAdmin && (!user || !ADMIN_ROLES.has(user.role.name))) {
    return <Navigate to="/dashboard" replace />;
  }

  return <>{children}</>;
}
