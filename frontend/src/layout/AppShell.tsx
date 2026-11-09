import {
  Activity,
  BookOpen,
  Bot,
  FileBarChart,
  FileText,
  History,
  LayoutDashboard,
  LogIn,
  LogOut,
  ScanSearch,
  Settings,
  ShieldAlert,
} from "lucide-react";
import { Link, NavLink, Outlet } from "react-router-dom";
import { useAuth } from "../context/AuthContext";

const links = [
  { to: "/", label: "Dashboard", icon: LayoutDashboard },
  { to: "/analyze", label: "Analyze", icon: ScanSearch },
  { to: "/history", label: "History", icon: History },
  { to: "/violations", label: "Violations", icon: ShieldAlert },
  { to: "/agent", label: "VisionDesk Agent", icon: Bot },
  { to: "/documents", label: "Documents", icon: FileText },
  { to: "/knowledge", label: "Knowledge Base", icon: BookOpen },
  { to: "/reports", label: "Reports", icon: FileBarChart },
  { to: "/settings", label: "Settings", icon: Settings },
];

export function AppShell() {
  const { user, isAuthenticated, logout } = useAuth();

  return (
    <div className="min-h-screen lg:grid lg:grid-cols-[260px_1fr]">
      <aside className="flex flex-col justify-between border-b border-white/10 bg-navy-900/90 px-4 py-5 lg:border-b-0 lg:border-r">
        <div>
          {/* Logo / Title */}
          <div className="flex items-center gap-3 px-2">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-cyan-400/10 text-cyan-300">
              <Activity className="h-5 w-5" />
            </div>
            <div>
              <p className="text-sm font-semibold tracking-wide text-white">AEGIS SIGHT</p>
              <p className="text-[11px] uppercase tracking-[0.2em] text-teal-300/80">SAFETY DETECTION </p>
            </div>
          </div>

          {/* Navigation Links */}
          <nav className="mt-6 grid grid-cols-2 gap-2 lg:grid-cols-1">
            {links.map((link) => (
              <NavLink
                key={link.to}
                to={link.to}
                end={link.to === "/"}
                className={({ isActive }) =>
                  `flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm transition ${
                    isActive
                      ? "bg-cyan-400/10 text-cyan-200 shadow-panel font-medium"
                      : "text-slate-400 hover:bg-white/5 hover:text-white"
                  }`
                }
              >
                <link.icon className="h-4 w-4" />
                {link.label}
              </NavLink>
            ))}
          </nav>
        </div>

        {/* User Profile / Auth Status Footer */}
        <div className="mt-8 border-t border-white/10 pt-4">
          {isAuthenticated && user ? (
            <div className="flex items-center justify-between rounded-xl bg-white/[0.03] p-2.5">
              <div className="flex items-center gap-2.5 min-w-0">
                <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-gradient-to-tr from-purple-600 to-indigo-600 text-xs font-bold text-white uppercase">
                  {user.full_name ? user.full_name[0] : user.email[0]}
                </div>
                <div className="min-w-0">
                  <p className="truncate text-xs font-semibold text-white">
                    {user.full_name || "Safety Officer"}
                  </p>
                  <p className="truncate text-[10px] text-slate-400">{user.email}</p>
                </div>
              </div>
              <button
                onClick={logout}
                title="Sign Out"
                className="rounded-lg p-1.5 text-slate-400 hover:bg-rose-500/10 hover:text-rose-400 transition"
              >
                <LogOut className="h-4 w-4" />
              </button>
            </div>
          ) : (
            <div className="flex flex-col gap-2">
              <Link
                to="/login"
                className="flex items-center justify-center gap-2 rounded-xl bg-white/5 py-2 text-xs font-semibold text-cyan-300 transition hover:bg-white/10"
              >
                <LogIn className="h-3.5 w-3.5" />
                <span>Sign In / Register</span>
              </Link>
            </div>
          )}
        </div>
      </aside>

      <main className="px-4 py-6 sm:px-6 lg:px-8">
        <Outlet />
      </main>
    </div>
  );
}
