import { lazy, Suspense } from "react";
import { Navigate, Outlet, Route, Routes } from "react-router-dom";
import { LoadingBlock } from "./components/EmptyState";
import { AuthProvider, useAuth } from "./context/AuthContext";
import { ToastProvider } from "./context/ToastContext";
import { AppShell } from "./layout/AppShell";

const DashboardPage = lazy(() => import("./pages/Dashboard").then((m) => ({ default: m.DashboardPage })));
const AnalyzePage = lazy(() => import("./pages/Analyze").then((m) => ({ default: m.AnalyzePage })));
const HistoryPage = lazy(() => import("./pages/History").then((m) => ({ default: m.HistoryPage })));
const JobDetailPage = lazy(() => import("./pages/JobDetail").then((m) => ({ default: m.JobDetailPage })));
const ViolationsPage = lazy(() => import("./pages/Violations").then((m) => ({ default: m.ViolationsPage })));
const VisionDeskPage = lazy(() => import("./pages/VisionDesk").then((m) => ({ default: m.VisionDeskPage })));
const DocumentsPage = lazy(() => import("./pages/Documents").then((m) => ({ default: m.DocumentsPage })));
const KnowledgeBasePage = lazy(() =>
  import("./pages/KnowledgeBase").then((m) => ({ default: m.KnowledgeBasePage }))
);
const ReportsPage = lazy(() => import("./pages/Reports").then((m) => ({ default: m.ReportsPage })));
const SettingsPage = lazy(() => import("./pages/Settings").then((m) => ({ default: m.SettingsPage })));
const LoginPage = lazy(() => import("./pages/Login").then((m) => ({ default: m.LoginPage })));
const RegisterOrganizationPage = lazy(() =>
  import("./pages/RegisterOrganization").then((m) => ({ default: m.RegisterOrganizationPage }))
);
const AcceptInvitationPage = lazy(() =>
  import("./pages/AcceptInvitation").then((m) => ({ default: m.AcceptInvitationPage }))
);
const ForgotPasswordPage = lazy(() =>
  import("./pages/ForgotPassword").then((m) => ({ default: m.ForgotPasswordPage }))
);
const ResetPasswordPage = lazy(() =>
  import("./pages/ResetPassword").then((m) => ({ default: m.ResetPasswordPage }))
);
const OrgAdminDashboardPage = lazy(() =>
  import("./pages/OrgAdminDashboard").then((m) => ({ default: m.OrgAdminDashboardPage }))
);
const OrgUsersPage = lazy(() => import("./pages/OrgUsers").then((m) => ({ default: m.OrgUsersPage })));
const OrgSettingsPage = lazy(() =>
  import("./pages/OrgSettings").then((m) => ({ default: m.OrgSettingsPage }))
);
const ActivityLogsPage = lazy(() =>
  import("./pages/ActivityLogs").then((m) => ({ default: m.ActivityLogsPage }))
);
const PlatformAdminPage = lazy(() =>
  import("./pages/PlatformAdmin").then((m) => ({ default: m.PlatformAdminPage }))
);

function RouteLoadingFallback() {
  return (
    <div className="flex min-h-screen items-center justify-center bg-[#f6f8fb] px-4">
      <div className="w-full max-w-xs">
        <LoadingBlock label="Loading Aegis Sight..." />
      </div>
    </div>
  );
}

function ProtectedRoute() {
  const { loading, isAuthenticated } = useAuth();

  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#f6f8fb] px-4">
        <div className="w-full max-w-xs">
          <LoadingBlock label="Verifying your session..." />
        </div>
      </div>
    );
  }

  return isAuthenticated ? <Outlet /> : <Navigate to="/login" replace />;
}

function PermissionRoute({ permission }: { permission: string }) {
  const { hasPermission } = useAuth();
  return hasPermission(permission) ? <Outlet /> : <Navigate to="/" replace />;
}

function PlatformAdminRoute() {
  const { user } = useAuth();
  return user?.is_platform_admin ? <Outlet /> : <Navigate to="/" replace />;
}

export default function App() {
  return (
    <ToastProvider>
      <AuthProvider>
        <Suspense fallback={<RouteLoadingFallback />}>
          <Routes>
            {/* Public Authentication & Onboarding Pages */}
            <Route path="/login" element={<LoginPage />} />
            <Route path="/register" element={<RegisterOrganizationPage />} />
            <Route path="/register-organization" element={<RegisterOrganizationPage />} />
            <Route path="/accept-invite" element={<AcceptInvitationPage />} />
            <Route path="/forgot-password" element={<ForgotPasswordPage />} />
            <Route path="/reset-password" element={<ResetPasswordPage />} />

            {/* Protected Application */}
            <Route element={<ProtectedRoute />}>
              <Route element={<AppShell />}>
                <Route path="/" element={<DashboardPage />} />
                <Route element={<PermissionRoute permission="jobs:create" />}>
                  <Route path="/analyze" element={<AnalyzePage />} />
                </Route>
                <Route path="/history" element={<HistoryPage />} />
                <Route path="/history/:jobId" element={<JobDetailPage />} />
                <Route path="/violations" element={<ViolationsPage />} />
                <Route path="/agent" element={<VisionDeskPage />} />
                <Route path="/documents" element={<DocumentsPage />} />
                <Route path="/knowledge" element={<KnowledgeBasePage />} />
                <Route path="/reports" element={<ReportsPage />} />
                <Route path="/settings" element={<SettingsPage />} />

                {/* Organization Admin Routes */}
                <Route element={<PermissionRoute permission="members:read" />}>
                  <Route path="/admin" element={<OrgAdminDashboardPage />} />
                  <Route path="/admin/users" element={<OrgUsersPage />} />
                </Route>
                <Route element={<PermissionRoute permission="org:update" />}>
                  <Route path="/admin/organization" element={<OrgSettingsPage />} />
                </Route>
                <Route element={<PermissionRoute permission="activity_logs:read" />}>
                  <Route path="/admin/activity" element={<ActivityLogsPage />} />
                </Route>

                {/* Platform Super Admin Route */}
                <Route element={<PlatformAdminRoute />}>
                  <Route path="/platform" element={<PlatformAdminPage />} />
                </Route>

                <Route path="*" element={<Navigate to="/" replace />} />
              </Route>
            </Route>
          </Routes>
        </Suspense>
      </AuthProvider>
    </ToastProvider>
  );
}
