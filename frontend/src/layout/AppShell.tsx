import {
  Activity,
  BookOpen,
  Bot,
  Calendar,
  FileBarChart,
  FileText,
  History,
  LayoutDashboard,
  LogOut,
  Menu,
  ScanSearch,
  Settings,
  ShieldAlert,
  Sparkles,
  X,
} from "lucide-react";
import { useEffect, useState } from "react";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import { api } from "../api";
import { useAuth } from "../context/AuthContext";

type NavItem = {
  to: string;
  label: string;
  icon: typeof LayoutDashboard;
  badge?: string;
};

const navGroups: { heading: string; items: NavItem[] }[] = [
  {
    heading: "Safety Monitoring",
    items: [
      { to: "/", label: "Dashboard", icon: LayoutDashboard },
      { to: "/analyze", label: "Analyze Media", icon: ScanSearch },
      { to: "/history", label: "History", icon: History },
      { to: "/violations", label: "Violations", icon: ShieldAlert },
    ],
  },
  {
    heading: "AI & Knowledge",
    items: [
      { to: "/agent", label: "VisionDesk Agent", icon: Bot, badge: "AI" },
      { to: "/documents", label: "Documents", icon: FileText },
      { to: "/knowledge", label: "Knowledge Base", icon: BookOpen },
    ],
  },
  {
    heading: "Governance",
    items: [
      { to: "/reports", label: "Reports", icon: FileBarChart },
      { to: "/settings", label: "Settings", icon: Settings },
    ],
  },
];

const ROUTE_TITLES: Record<string, string> = {
  "/": "Safety Dashboard",
  "/analyze": "Visual Analysis",
  "/history": "Detection History",
  "/violations": "Safety Findings",
  "/agent": "VisionDesk Agent",
  "/documents": "Document Library",
  "/knowledge": "Knowledge Base",
  "/reports": "Compliance Reports",
  "/settings": "System Settings",
};

export function AppShell() {
  const { user, isAuthenticated, logout } = useAuth();
  const location = useLocation();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [apiOnline, setApiOnline] = useState<boolean | null>(null);

  useEffect(() => {
    let active = true;
    api
      .health()
      .then(() => {
        if (active) setApiOnline(true);
      })
      .catch(() => {
        if (active) setApiOnline(false);
      });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    setMobileOpen(false);
  }, [location.pathname]);

  const pageTitle =
    ROUTE_TITLES[location.pathname] ??
    (location.pathname.startsWith("/history/") ? "Inspection Detail" : "Aegis Sight");

  const formattedDate = new Date().toLocaleDateString("en-US", {
    weekday: "short",
    day: "numeric",
    month: "short",
    year: "numeric",
  });

  const sidebarContent = (
    <div className="flex h-full flex-col justify-between bg-gradient-to-b from-white via-slate-50/70 to-teal-50/40 px-4 py-5">
      <div>
        {/* Logo / Brand Area */}
        <div className="flex items-center justify-between px-1.5">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-br from-teal-500 to-emerald-600 text-white shadow-sm shadow-teal-500/25">
              <Activity className="h-5 w-5" />
            </div>
            <div>
              <p className="font-display text-sm font-bold tracking-tight text-slate-900">
                Aegis Sight
              </p>
              <p className="text-[10px] font-semibold uppercase tracking-[0.16em] text-teal-700">
                Workplace Safety AI
              </p>
            </div>
          </div>

          <button
            type="button"
            onClick={() => setMobileOpen(false)}
            className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-100 hover:text-slate-900 lg:hidden"
            aria-label="Close navigation menu"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        {/* Navigation Groups */}
        <nav className="mt-6 space-y-5" aria-label="Primary Navigation">
          {navGroups.map((group) => (
            <div key={group.heading}>
              <p className="mb-2 px-3 text-[10px] font-bold uppercase tracking-[0.16em] text-slate-400">
                {group.heading}
              </p>
              <div className="space-y-1">
                {group.items.map((link) => (
                  <NavLink
                    key={link.to}
                    to={link.to}
                    end={link.to === "/"}
                    className={({ isActive }) =>
                      `group flex items-center justify-between rounded-xl px-3 py-2.5 text-sm transition-all duration-150 ${
                        isActive
                          ? "bg-teal-50/95 text-teal-900 font-semibold shadow-sm ring-1 ring-teal-200/80"
                          : "text-slate-600 font-medium hover:bg-slate-100/80 hover:text-slate-900"
                      }`
                    }
                  >
                    {({ isActive }) => (
                      <>
                        <span className="flex items-center gap-3">
                          <span
                            className={`flex h-7 w-7 items-center justify-center rounded-lg transition-colors ${
                              isActive
                                ? "bg-teal-600 text-white shadow-sm"
                                : "bg-slate-100/80 text-slate-500 group-hover:bg-white group-hover:text-teal-700"
                            }`}
                          >
                            <link.icon className="h-4 w-4" />
                          </span>
                          <span>{link.label}</span>
                        </span>
                        {link.badge ? (
                          <span className="inline-flex items-center gap-1 rounded-full bg-violet-100 px-2 py-0.5 text-[10px] font-bold text-violet-700">
                            <Sparkles className="h-2.5 w-2.5" />
                            {link.badge}
                          </span>
                        ) : null}
                      </>
                    )}
                  </NavLink>
                ))}
              </div>
            </div>
          ))}
        </nav>
      </div>

      {/* User Profile / Auth Status Footer */}
      <div className="mt-6 border-t border-slate-200/80 pt-4">
        {isAuthenticated && user ? (
          <div className="flex items-center justify-between gap-2 rounded-2xl border border-slate-200/80 bg-white p-2.5 shadow-sm">
            <div className="flex min-w-0 items-center gap-2.5">
              <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-teal-500 to-sky-600 text-xs font-bold uppercase text-white shadow-sm">
                {user.full_name ? user.full_name[0] : user.email[0]}
              </div>
              <div className="min-w-0">
                <p className="truncate text-xs font-semibold text-slate-900">
                  {user.full_name || "Safety Officer"}
                </p>
                <p className="truncate text-[11px] text-slate-500">{user.email}</p>
              </div>
            </div>
            <button
              type="button"
              onClick={logout}
              title="Sign Out"
              className="rounded-lg p-1.5 text-slate-400 transition hover:bg-rose-50 hover:text-rose-600"
            >
              <LogOut className="h-4 w-4" />
            </button>
          </div>
        ) : null}
      </div>
    </div>
  );

  return (
    <div className="min-h-screen bg-[#f6f8fb] lg:grid lg:grid-cols-[268px_1fr]">
      {/* Desktop Sticky Sidebar */}
      <aside className="hidden border-r border-slate-200/80 bg-white lg:sticky lg:top-0 lg:block lg:h-screen lg:overflow-y-auto">
        {sidebarContent}
      </aside>

      {/* Mobile Drawer Overlay */}
      {mobileOpen ? (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div
            className="fixed inset-0 bg-slate-900/35 backdrop-blur-sm"
            onClick={() => setMobileOpen(false)}
          />
          <aside className="relative z-10 h-full w-72 max-w-[85vw] overflow-y-auto border-r border-slate-200 bg-white shadow-2xl">
            {sidebarContent}
          </aside>
        </div>
      ) : null}

      {/* Main Content Area */}
      <div className="flex min-w-0 flex-col">
        {/* Top Utility Header Bar */}
        <header className="sticky top-0 z-30 flex items-center justify-between gap-4 border-b border-slate-200/80 bg-white/85 px-4 py-3 backdrop-blur-md sm:px-6 lg:px-8">
          <div className="flex items-center gap-3 min-w-0">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              className="rounded-xl border border-slate-200 bg-white p-2 text-slate-600 shadow-sm transition hover:bg-slate-50 hover:text-slate-900 lg:hidden"
              aria-label="Open navigation menu"
            >
              <Menu className="h-5 w-5" />
            </button>
            <div className="min-w-0">
              <p className="truncate font-display text-sm font-bold text-slate-900 sm:text-base">
                {pageTitle}
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2.5">
            {/* Live API Status Pill */}
            <div
              className={`hidden items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-semibold sm:inline-flex ${
                apiOnline === false
                  ? "border-rose-200 bg-rose-50 text-rose-700"
                  : "border-emerald-200 bg-emerald-50 text-emerald-700"
              }`}
            >
              <span
                className={`h-2 w-2 rounded-full ${
                  apiOnline === false ? "bg-rose-500" : "bg-emerald-500 animate-pulse"
                }`}
              />
              <span>{apiOnline === false ? "API Offline" : "System Online"}</span>
            </div>

            {/* Date Chip */}
            <div className="hidden items-center gap-1.5 rounded-full border border-slate-200 bg-slate-50 px-3 py-1 text-xs font-medium text-slate-600 md:inline-flex">
              <Calendar className="h-3.5 w-3.5 text-slate-400" />
              <span>{formattedDate}</span>
            </div>

            {isAuthenticated && user ? (
              <button
                type="button"
                onClick={logout}
                title="Sign Out"
                className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-semibold text-slate-600 transition hover:border-rose-200 hover:bg-rose-50 hover:text-rose-700 lg:hidden"
              >
                <LogOut className="h-3.5 w-3.5" />
                <span className="hidden sm:inline">Sign out</span>
              </button>
            ) : null}
          </div>
        </header>

        <main className="mx-auto w-full max-w-[1440px] flex-1 px-4 py-6 sm:px-6 lg:px-8">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
