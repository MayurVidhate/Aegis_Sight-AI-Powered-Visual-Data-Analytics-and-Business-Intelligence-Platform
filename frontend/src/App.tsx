import { Navigate, Route, Routes } from "react-router-dom";
import { AuthProvider } from "./context/AuthContext";
import { AppShell } from "./layout/AppShell";
import { AnalyzePage } from "./pages/Analyze";
import { DashboardPage } from "./pages/Dashboard";
import { DocumentsPage } from "./pages/Documents";
import { ForgotPasswordPage } from "./pages/ForgotPassword";
import { HistoryPage } from "./pages/History";
import { JobDetailPage } from "./pages/JobDetail";
import { KnowledgeBasePage } from "./pages/KnowledgeBase";
import { LoginPage } from "./pages/Login";
import { RegisterPage } from "./pages/Register";
import { ReportsPage } from "./pages/Reports";
import { ResetPasswordPage } from "./pages/ResetPassword";
import { SettingsPage } from "./pages/Settings";
import { ViolationsPage } from "./pages/Violations";
import { VisionDeskPage } from "./pages/VisionDesk";

export default function App() {
  return (
    <AuthProvider>
      <Routes>
        {/* Standalone Authentication Pages */}
        <Route path="/login" element={<LoginPage />} />
        <Route path="/register" element={<RegisterPage />} />
        <Route path="/forgot-password" element={<ForgotPasswordPage />} />
        <Route path="/reset-password" element={<ResetPasswordPage />} />

        {/* Main Application with Sidebar Shell */}
        <Route element={<AppShell />}>
          <Route path="/" element={<DashboardPage />} />
          <Route path="/analyze" element={<AnalyzePage />} />
          <Route path="/history" element={<HistoryPage />} />
          <Route path="/history/:jobId" element={<JobDetailPage />} />
          <Route path="/violations" element={<ViolationsPage />} />
          <Route path="/agent" element={<VisionDeskPage />} />
          <Route path="/documents" element={<DocumentsPage />} />
          <Route path="/knowledge" element={<KnowledgeBasePage />} />
          <Route path="/reports" element={<ReportsPage />} />
          <Route path="/settings" element={<SettingsPage />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Route>
      </Routes>
    </AuthProvider>
  );
}
