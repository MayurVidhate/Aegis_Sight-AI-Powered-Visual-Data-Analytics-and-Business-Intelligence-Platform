import {
  Activity,
  BookOpen,
  Bot,
  Building2,
  Calendar,
  ChevronDown,
  FileBarChart,
  FileText,
  Globe,
  History,
  LayoutDashboard,
  LogOut,
  Menu,
  PanelLeftClose,
  PanelLeftOpen,
  ScanSearch,
  ScrollText,
  Settings,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  Users,
  X,
} from "lucide-react";
import { Suspense, useEffect, useState } from "react";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import { api, mediaSrc } from "../api";
import { LoadingBlock } from "../components/EmptyState";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";

type NavItem = {
  to: string;
  label: string;
  icon: typeof LayoutDashboard;
  badge?: string;
  permission?: string;
  platformOnly?: boolean;
};

type NavGroup = {
  heading: string;
  items: NavItem[];
};

const ROLE_DISPLAY: Record<string, string> = {
  org_admin: "Org Admin",
  safety_officer: "Safety Officer",
  supervisor: "Supervisor",
  viewer: "Viewer",
};

const navGroups: NavGroup[] = [
  {
    heading: "Safety Monitoring",
    items: [
      { to: "/", label: "Dashboard", icon: LayoutDashboard },
      { to: "/analyze", label: "Analyze Media", icon: ScanSearch, permission: "jobs:create" },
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
  {
    heading: "Organization Admin",
    items: [
      { to: "/admin", label: "Admin Overview", icon: ShieldCheck, permission: "members:read" },
      { to: "/admin/users", label: "Users & Invites", icon: Users, permission: "members:read" },
      { to: "/admin/organization", label: "Organization", icon: Building2, permission: "org:update" },
      { to: "/admin/activity", label: "Activity Logs", icon: ScrollText, permission: "activity_logs:read" },
    ],
  },
  {
    heading: "Platform",
    items: [
      { to: "/platform", label: "Super Admin", icon: Globe, platformOnly: true },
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
  "/admin": "Organization Admin",
  "/admin/users": "User Management",
  "/admin/organization": "Organization Settings",
  "/admin/activity": "Activity & Audit Logs",
  "/platform": "Platform Super Admin",
};

const SIDEBAR_STORAGE_KEY = "aegis_sidebar_collapsed";

export function AppShell() {
  const {
    user,
    isAuthenticated,
    activeOrganization,
    activeRole,
    memberships,
    hasPermission,
    switchOrganization,
    logout,
  } = useAuth();
  const toast = useToast();
  const location = useLocation();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [orgMenuOpen, setOrgMenuOpen] = useState(false);
  const [switchingOrg, setSwitchingOrg] = useState(false);
  const [collapsed, setCollapsed] = useState<boolean>(() => {
    try {
      return localStorage.getItem(SIDEBAR_STORAGE_KEY) === "true";
    } catch {
      return false;
    }
  });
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
    setOrgMenuOpen(false);
  }, [location.pathname]);

  useEffect(() => {
    if (!mobileOpen) return;
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";

    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setMobileOpen(false);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => {
      document.body.style.overflow = previousOverflow;
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [mobileOpen]);

  const toggleCollapsed = () => {
    setCollapsed((prev) => {
      const next = !prev;
      try {
        localStorage.setItem(SIDEBAR_STORAGE_KEY, String(next));
      } catch {
        // ignore storage errors
      }
      return next;
    });
  };

  const handleSwitchOrg = async (orgId: number) => {
    if (orgId === activeOrganization?.id || switchingOrg) {
      setOrgMenuOpen(false);
      return;
    }
    setSwitchingOrg(true);
    try {
      await switchOrganization(orgId);
      setOrgMenuOpen(false);
      toast.success("Switched organization workspace.");
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Failed to switch organization.");
    } finally {
      setSwitchingOrg(false);
    }
  };

  const activeMemberships = memberships.filter((m) => m.organization_status === "active");
  const canSwitchOrgs = activeMemberships.length > 1;

  const visibleGroups = navGroups
    .map((group) => ({
      ...group,
      items: group.items.filter((item) => {
        if (item.platformOnly) return Boolean(user?.is_platform_admin);
        if (item.permission) return hasPermission(item.permission);
        return true;
      }),
    }))
    .filter((group) => group.items.length > 0);

  const pageTitle =
    ROUTE_TITLES[location.pathname] ??
    (location.pathname.startsWith("/history/") ? "Inspection Detail" : "Aegis Sight");

  const formattedDate = new Date().toLocaleDateString("en-US", {
    weekday: "short",
    day: "numeric",
    month: "short",
    year: "numeric",
  });

  const roleBadgeLabel = activeRole ? ROLE_DISPLAY[activeRole] ?? activeRole : user?.is_platform_admin ? "Platform Admin" : "";

  const renderSidebar = (isCompact: boolean) => (
    <div
      className={`flex h-full flex-col justify-between bg-gradient-to-b from-white via-slate-50/70 to-teal-50/40 py-5 transition-all duration-200 ${
        isCompact ? "px-2.5" : "px-4"
      }`}
    >
      <div>
        {/* Logo / Brand Area */}
        <div className={`flex items-center ${isCompact ? "justify-center" : "justify-between px-1.5"}`}>
          <div className="flex min-w-0 items-center gap-3">
            <div className="flex h-10 w-10 shrink-0 items-center justify-center overflow-hidden rounded-xl bg-gradient-to-br from-teal-500 to-emerald-600 text-white shadow-sm shadow-teal-500/25">
              {activeOrganization?.logo_url ? (
                <img
                  src={mediaSrc(activeOrganization.logo_url)}
                  alt={activeOrganization.name}
                  className="h-full w-full object-cover"
                />
              ) : (
                <Activity className="h-5 w-5" aria-hidden="true" />
              )}
            </div>
            {!isCompact ? (
              <div className="min-w-0">
                <p className="font-display truncate text-sm font-bold tracking-tight text-slate-900">
                  {activeOrganization?.name || "Aegis Sight"}
                </p>
                <p className="truncate text-[10px] font-semibold uppercase tracking-[0.16em] text-teal-700">
                  Aegis Sight
                </p>
              </div>
            ) : null}
          </div>

          <button
            type="button"
            onClick={() => setMobileOpen(false)}
            className="aegis-focus-ring rounded-lg p-1.5 text-slate-500 transition-colors hover:bg-slate-100 hover:text-slate-900 lg:hidden"
            aria-label="Close navigation menu"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        {/* Organization Switcher */}
        {!isCompact && canSwitchOrgs ? (
          <div className="relative mt-4">
            <button
              type="button"
              onClick={() => setOrgMenuOpen((prev) => !prev)}
              disabled={switchingOrg}
              className="aegis-focus-ring flex w-full items-center justify-between gap-2 rounded-xl border border-slate-200 bg-white px-3 py-2 text-left text-xs font-semibold text-slate-700 shadow-sm transition hover:border-teal-300"
            >
              <span className="flex min-w-0 items-center gap-2">
                <Building2 className="h-3.5 w-3.5 shrink-0 text-teal-600" />
                <span className="truncate">Switch Workspace</span>
              </span>
              <ChevronDown className="h-3.5 w-3.5 shrink-0 text-slate-400" />
            </button>

            {orgMenuOpen ? (
              <div className="absolute left-0 right-0 z-40 mt-1.5 rounded-xl border border-slate-200 bg-white p-1.5 shadow-xl">
                {activeMemberships.map((m) => {
                  const selected = m.organization_id === activeOrganization?.id;
                  return (
                    <button
                      key={m.id}
                      type="button"
                      onClick={() => handleSwitchOrg(m.organization_id)}
                      className={`flex w-full items-center justify-between rounded-lg px-2.5 py-2 text-left text-xs transition ${
                        selected
                          ? "bg-teal-50 font-semibold text-teal-900"
                          : "text-slate-700 hover:bg-slate-50"
                      }`}
                    >
                      <span className="truncate">{m.organization_name}</span>
                      <span className="ml-2 shrink-0 text-[10px] font-medium text-slate-500">
                        {ROLE_DISPLAY[m.role] ?? m.role}
                      </span>
                    </button>
                  );
                })}
              </div>
            ) : null}
          </div>
        ) : null}

        {/* Navigation Groups */}
        <nav className="mt-6 space-y-5" aria-label="Primary Navigation">
          {visibleGroups.map((group) => (
            <div key={group.heading}>
              {!isCompact ? (
                <p className="mb-2 px-3 text-[10px] font-bold uppercase tracking-[0.16em] text-slate-400">
                  {group.heading}
                </p>
              ) : (
                <div className="mx-auto mb-2 h-px w-8 bg-slate-200/80" aria-hidden="true" />
              )}
              <div className="space-y-1">
                {group.items.map((link) => (
                  <NavLink
                    key={link.to}
                    to={link.to}
                    end={link.to === "/" || link.to === "/admin"}
                    title={isCompact ? link.label : undefined}
                    aria-label={isCompact ? link.label : undefined}
                    className={({ isActive }) =>
                      `aegis-focus-ring group relative flex items-center rounded-xl text-sm transition-all duration-150 ${
                        isCompact ? "justify-center px-2 py-2.5" : "justify-between px-3 py-2.5"
                      } ${
                        isActive
                          ? "bg-teal-50/95 font-semibold text-teal-900 shadow-sm ring-1 ring-teal-200/80"
                          : "font-medium text-slate-600 hover:bg-slate-100/80 hover:text-slate-900 active:scale-[0.99]"
                      }`
                    }
                  >
                    {({ isActive }) => (
                      <>
                        {isActive && !isCompact ? (
                          <span
                            aria-hidden="true"
                            className="absolute left-0 top-2 bottom-2 w-1 rounded-r-full bg-teal-600"
                          />
                        ) : null}
                        <span className="flex items-center gap-3">
                          <span
                            className={`flex h-7 w-7 shrink-0 items-center justify-center rounded-lg transition-all duration-150 ${
                              isActive
                                ? "bg-teal-600 text-white shadow-sm"
                                : "bg-slate-100/80 text-slate-500 group-hover:scale-105 group-hover:bg-white group-hover:text-teal-700"
                            }`}
                          >
                            <link.icon className="h-4 w-4" aria-hidden="true" />
                          </span>
                          {!isCompact ? <span className="truncate">{link.label}</span> : null}
                        </span>
                        {!isCompact && link.badge ? (
                          <span className="inline-flex items-center gap-1 rounded-full bg-violet-100 px-2 py-0.5 text-[10px] font-bold text-violet-700 transition-colors group-hover:bg-violet-200/80">
                            <Sparkles className="h-2.5 w-2.5" aria-hidden="true" />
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
      <div className="mt-6 space-y-2.5 border-t border-slate-200/80 pt-4">
        <button
          type="button"
          onClick={toggleCollapsed}
          aria-label={isCompact ? "Expand sidebar" : "Collapse sidebar"}
          aria-expanded={!isCompact}
          title={isCompact ? "Expand sidebar" : "Collapse sidebar"}
          className={`aegis-focus-ring hidden w-full items-center rounded-xl border border-slate-200/80 bg-white/80 py-2 text-xs font-semibold text-slate-600 transition-all duration-150 hover:border-slate-300 hover:bg-white hover:text-slate-900 lg:flex ${
            isCompact ? "justify-center px-2" : "justify-between px-3"
          }`}
        >
          {!isCompact ? <span>Collapse menu</span> : null}
          {isCompact ? (
            <PanelLeftOpen className="h-4 w-4" aria-hidden="true" />
          ) : (
            <PanelLeftClose className="h-4 w-4" aria-hidden="true" />
          )}
        </button>

        {isAuthenticated && user ? (
          <div
            className={`flex items-center rounded-2xl border border-slate-200/80 bg-white p-2.5 shadow-sm transition-shadow hover:shadow-card ${
              isCompact ? "flex-col gap-2" : "justify-between gap-2"
            }`}
          >
            <div className={`flex min-w-0 items-center ${isCompact ? "justify-center" : "gap-2.5"}`}>
              <div
                title={isCompact ? user.full_name || user.email : undefined}
                className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-teal-500 to-sky-600 text-xs font-bold uppercase text-white shadow-sm"
              >
                {user.full_name ? user.full_name[0] : user.email[0]}
              </div>
              {!isCompact ? (
                <div className="min-w-0">
                  <p className="truncate text-xs font-semibold text-slate-900">
                    {user.full_name || user.email}
                  </p>
                  {roleBadgeLabel ? (
                    <span className="mt-0.5 inline-flex rounded-full bg-teal-50 px-1.5 py-0.5 text-[10px] font-bold text-teal-700">
                      {roleBadgeLabel}
                    </span>
                  ) : (
                    <p className="truncate text-[11px] text-slate-500">{user.email}</p>
                  )}
                </div>
              ) : null}
            </div>
            <button
              type="button"
              onClick={logout}
              title="Sign Out"
              aria-label="Sign Out"
              className="aegis-focus-ring rounded-lg p-1.5 text-slate-400 transition-colors duration-150 hover:bg-rose-50 hover:text-rose-600 active:scale-95"
            >
              <LogOut className="h-4 w-4" aria-hidden="true" />
            </button>
          </div>
        ) : null}
      </div>
    </div>
  );

  return (
    <div
      className={`min-h-screen bg-[#f6f8fb] transition-[grid-template-columns] duration-200 lg:grid ${
        collapsed ? "lg:grid-cols-[84px_1fr]" : "lg:grid-cols-[268px_1fr]"
      }`}
    >
      <aside className="hidden border-r border-slate-200/80 bg-white lg:sticky lg:top-0 lg:block lg:h-screen lg:overflow-y-auto">
        {renderSidebar(collapsed)}
      </aside>

      {mobileOpen ? (
        <div
          className="fixed inset-0 z-50 flex lg:hidden"
          role="dialog"
          aria-modal="true"
          aria-label="Navigation menu"
        >
          <div
            className="aegis-modal-backdrop fixed inset-0 bg-slate-900/35 backdrop-blur-sm"
            onClick={() => setMobileOpen(false)}
          />
          <aside className="aegis-drawer-panel relative z-10 h-full w-72 max-w-[85vw] overflow-y-auto border-r border-slate-200 bg-white shadow-2xl">
            {renderSidebar(false)}
          </aside>
        </div>
      ) : null}

      <div className="flex min-w-0 flex-col">
        <header className="sticky top-0 z-30 flex items-center justify-between gap-4 border-b border-slate-200/80 bg-white/85 px-4 py-3 backdrop-blur-md sm:px-6 lg:px-8">
          <div className="flex min-w-0 items-center gap-3">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              className="aegis-focus-ring rounded-xl border border-slate-200 bg-white p-2 text-slate-600 shadow-sm transition-all duration-150 hover:bg-slate-50 hover:text-slate-900 active:scale-95 lg:hidden"
              aria-label="Open navigation menu"
              aria-expanded={mobileOpen}
            >
              <Menu className="h-5 w-5" aria-hidden="true" />
            </button>
            <div className="min-w-0">
              <p className="font-display truncate text-sm font-bold text-slate-900 sm:text-base">
                {pageTitle}
              </p>
              {activeOrganization ? (
                <p className="truncate text-[11px] font-medium text-slate-500">
                  {activeOrganization.name}
                  {roleBadgeLabel ? ` · ${roleBadgeLabel}` : ""}
                </p>
              ) : null}
            </div>
          </div>

          <div className="flex items-center gap-2.5">
            <div
              className={`hidden items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-semibold transition-colors duration-200 sm:inline-flex ${
                apiOnline === false
                  ? "border-rose-200 bg-rose-50 text-rose-700"
                  : "border-emerald-200 bg-emerald-50 text-emerald-700"
              }`}
            >
              <span
                aria-hidden="true"
                className={`h-2 w-2 rounded-full ${
                  apiOnline === false ? "bg-rose-500" : "bg-emerald-500"
                }`}
              />
              <span>{apiOnline === false ? "API Offline" : "System Online"}</span>
            </div>

            <div className="hidden items-center gap-1.5 rounded-full border border-slate-200 bg-slate-50 px-3 py-1 text-xs font-medium text-slate-600 md:inline-flex">
              <Calendar className="h-3.5 w-3.5 text-slate-400" aria-hidden="true" />
              <span>{formattedDate}</span>
            </div>

            {isAuthenticated && user ? (
              <button
                type="button"
                onClick={logout}
                title="Sign Out"
                aria-label="Sign Out"
                className="aegis-focus-ring inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-semibold text-slate-600 transition-all duration-150 hover:border-rose-200 hover:bg-rose-50 hover:text-rose-700 active:scale-95 lg:hidden"
              >
                <LogOut className="h-3.5 w-3.5" aria-hidden="true" />
                <span className="hidden sm:inline">Sign out</span>
              </button>
            ) : null}
          </div>
        </header>

        <main className="mx-auto w-full max-w-[1440px] flex-1 px-4 py-6 sm:px-6 lg:px-8">
          <div key={`${activeOrganization?.id ?? "none"}-${location.pathname}`} className="aegis-page-enter">
            <Suspense fallback={<LoadingBlock label="Loading module..." />}>
              <Outlet />
            </Suspense>
          </div>
        </main>
      </div>
    </div>
  );
}
