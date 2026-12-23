import {BrowserRouter, Navigate, Route, Routes} from 'react-router-dom';
import {ProtectedRoute} from './components/ProtectedRoute';
import {AuthProvider} from './context/AuthContext';
import {ToastProvider} from './context/ToastContext';
import {ActivityPage} from './pages/ActivityPage';
import {AdminPage} from './pages/AdminPage';
import {AnalyticsPage} from './pages/AnalyticsPage';
import {DashboardPage} from './pages/DashboardPage';
import {FileDetailPage} from './pages/FileDetailPage';
import {FilesPage} from './pages/FilesPage';
import {LoginPage} from './pages/LoginPage';
import {NotificationsPage} from './pages/NotificationsPage';
import {ProfilePage} from './pages/ProfilePage';
import {RegisterPage} from './pages/RegisterPage';
import {ShareAccessPage} from './pages/ShareAccessPage';
import {SharedPage} from './pages/SharedPage';

export default function App() {
  return (
    <ToastProvider>
      <AuthProvider>
        <BrowserRouter>
          <Routes>
            <Route path="/login" element={<LoginPage />} />
            <Route path="/register" element={<RegisterPage />} />
            <Route path="/share/:token" element={<ShareAccessPage />} />

            <Route
              path="/dashboard"
              element={
                <ProtectedRoute>
                  <DashboardPage />
                </ProtectedRoute>
              }
            />
            <Route
              path="/files"
              element={
                <ProtectedRoute>
                  <FilesPage />
                </ProtectedRoute>
              }
            />
            <Route
              path="/files/:fileId"
              element={
                <ProtectedRoute>
                  <FileDetailPage />
                </ProtectedRoute>
              }
            />
            <Route
              path="/shared"
              element={
                <ProtectedRoute>
                  <SharedPage />
                </ProtectedRoute>
              }
            />
            <Route
              path="/analytics"
              element={
                <ProtectedRoute>
                  <AnalyticsPage />
                </ProtectedRoute>
              }
            />
            <Route
              path="/activity"
              element={
                <ProtectedRoute>
                  <ActivityPage />
                </ProtectedRoute>
              }
            />
            <Route
              path="/notifications"
              element={
                <ProtectedRoute>
                  <NotificationsPage />
                </ProtectedRoute>
              }
            />
            <Route
              path="/profile"
              element={
                <ProtectedRoute>
                  <ProfilePage />
                </ProtectedRoute>
              }
            />
            <Route
              path="/admin"
              element={
                <ProtectedRoute requireAdmin>
                  <AdminPage />
                </ProtectedRoute>
              }
            />

            <Route path="/" element={<Navigate to="/dashboard" replace />} />
            <Route path="*" element={<Navigate to="/dashboard" replace />} />
          </Routes>
        </BrowserRouter>
      </AuthProvider>
    </ToastProvider>
  );
}
