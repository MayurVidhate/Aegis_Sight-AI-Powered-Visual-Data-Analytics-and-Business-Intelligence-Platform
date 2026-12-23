import {
  Building2,
  CheckCircle2,
  FileText,
  ScanSearch,
  ScrollText,
  Search,
  ShieldBan,
  ShieldCheck,
  Users,
} from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { api } from "../api";
import { ConfirmDialog } from "../components/ConfirmDialog";
import { EmptyState, ErrorBanner, LoadingBlock } from "../components/EmptyState";
import { PageHeader } from "../components/PageHeader";
import { StatCard } from "../components/StatCard";
import { useToast } from "../context/ToastContext";
import type { ActivityLogItem, PlatformOrganization, PlatformStats } from "../types";

export function PlatformAdminPage() {
  const toast = useToast();
  const [stats, setStats] = useState<PlatformStats | null>(null);
  const [orgs, setOrgs] = useState<PlatformOrganization[]>([]);
  const [logs, setLogs] = useState<ActivityLogItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [tab, setTab] = useState<"orgs" | "logs">("orgs");

  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [toggleTarget, setToggleTarget] = useState<PlatformOrganization | null>(null);
  const [busyId, setBusyId] = useState<number | null>(null);

  const load = useCallback(async () => {
    setError("");
    try {
      const [s, o, l] = await Promise.all([
        api.platform.statistics(),
        api.platform.organizations({
          search: search || undefined,
          status: statusFilter || undefined,
        }),
        api.platform.activityLogs(100),
      ]);
      setStats(s);
      setOrgs(o);
      setLogs(l);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load platform console.");
    } finally {
      setLoading(false);
    }
  }, [search, statusFilter]);

  useEffect(() => {
    load();
  }, [load]);

  const handleToggleOrgStatus = async (org: PlatformOrganization) => {
    const nextStatus = org.status === "active" ? "suspended" : "active";
    setBusyId(org.id);
    try {
      await api.platform.updateOrganizationStatus(org.id, nextStatus);
      toast.success(`${org.name} is now ${nextStatus}.`);
      setToggleTarget(null);
      await load();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Failed to update organization status.");
    } finally {
      setBusyId(null);
    }
  };

  if (loading) return <LoadingBlock label="Loading platform administration..." />;
  if (error) return <ErrorBanner message={error} />;

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Platform Governance"
        title="Platform Super Admin"
        description="Monitor all registered organizations, global safety platform usage, and audit logs."
      />

      {stats ? (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <StatCard
            label="Total Organizations"
            value={stats.total_organizations}
            icon={Building2}
            tone="blue"
          />
          <StatCard
            label="Active Organizations"
            value={stats.active_organizations}
            icon={CheckCircle2}
            tone="green"
          />
          <StatCard
            label="Suspended Orgs"
            value={stats.suspended_organizations}
            icon={ShieldBan}
            tone="pink"
          />
          <StatCard
            label="Registered Users"
            value={stats.total_users}
            icon={Users}
            tone="lavender"
          />
          <StatCard
            label="Total Jobs"
            value={stats.total_jobs}
            icon={ScanSearch}
            tone="teal"
          />
          <StatCard
            label="Total Documents"
            value={stats.total_documents}
            icon={FileText}
            tone="green"
          />
          <StatCard
            label="Total Incidents"
            value={stats.total_incidents}
            icon={ShieldCheck}
            tone="peach"
          />
          <StatCard
            label="Total Violations"
            value={stats.total_violations}
            icon={ScrollText}
            tone="pink"
          />
        </div>
      ) : null}

      <div className="flex gap-2">
        <button
          type="button"
          onClick={() => setTab("orgs")}
          className={tab === "orgs" ? "aegis-btn-primary" : "aegis-btn-secondary"}
        >
          Organizations ({orgs.length})
        </button>
        <button
          type="button"
          onClick={() => setTab("logs")}
          className={tab === "logs" ? "aegis-btn-primary" : "aegis-btn-secondary"}
        >
          Platform Audit Logs ({logs.length})
        </button>
      </div>

      {tab === "orgs" ? (
        <div className="space-y-4">
          <div className="flex flex-col gap-3 rounded-2xl border border-slate-200/80 bg-white p-4 shadow-sm sm:flex-row">
            <div className="relative flex-1">
              <Search className="absolute left-3.5 top-2.5 h-4 w-4 text-slate-400" />
              <input
                type="text"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search organizations by name, slug, or industry..."
                className="aegis-input pl-10"
              />
            </div>
            <select
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="aegis-input sm:w-44"
            >
              <option value="">All Statuses</option>
              <option value="active">Active</option>
              <option value="suspended">Suspended</option>
            </select>
          </div>

          <section className="overflow-hidden rounded-2xl border border-slate-200/80 bg-white shadow-sm">
            {orgs.length === 0 ? (
              <div className="p-6">
                <EmptyState title="No organizations found">
                  No tenants match your search filter.
                </EmptyState>
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="min-w-full divide-y divide-slate-100 text-sm">
                  <thead className="bg-slate-50 text-left text-xs font-semibold uppercase tracking-wider text-slate-500">
                    <tr>
                      <th className="px-6 py-3">Organization</th>
                      <th className="px-6 py-3">Status</th>
                      <th className="px-6 py-3">Members</th>
                      <th className="px-6 py-3">Jobs</th>
                      <th className="px-6 py-3">Docs</th>
                      <th className="px-6 py-3">Incidents</th>
                      <th className="px-6 py-3 text-right">Actions</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {orgs.map((org) => (
                      <tr key={org.id} className="hover:bg-slate-50/70">
                        <td className="px-6 py-3.5">
                          <p className="font-semibold text-slate-900">{org.name}</p>
                          <p className="text-xs text-slate-500">
                            {org.slug} · {org.contact_email || "No email"}
                          </p>
                        </td>
                        <td className="px-6 py-3.5">
                          <span
                            className={`inline-flex rounded-full px-2.5 py-0.5 text-xs font-semibold capitalize ${
                              org.status === "active"
                                ? "bg-emerald-50 text-emerald-700 ring-1 ring-emerald-200"
                                : "bg-rose-50 text-rose-700 ring-1 ring-rose-200"
                            }`}
                          >
                            {org.status}
                          </span>
                        </td>
                        <td className="px-6 py-3.5 text-xs font-semibold text-slate-700">
                          {org.member_count}
                        </td>
                        <td className="px-6 py-3.5 text-xs text-slate-600">{org.job_count}</td>
                        <td className="px-6 py-3.5 text-xs text-slate-600">{org.document_count}</td>
                        <td className="px-6 py-3.5 text-xs text-slate-600">{org.incident_count}</td>
                        <td className="px-6 py-3.5 text-right">
                          <button
                            type="button"
                            disabled={busyId === org.id}
                            onClick={() => setToggleTarget(org)}
                            className={`rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                              org.status === "active"
                                ? "border border-rose-200 bg-rose-50 text-rose-700 hover:bg-rose-100"
                                : "border border-emerald-200 bg-emerald-50 text-emerald-700 hover:bg-emerald-100"
                            }`}
                          >
                            {org.status === "active" ? "Suspend" : "Activate"}
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </div>
      ) : (
        <section className="overflow-hidden rounded-2xl border border-slate-200/80 bg-white shadow-sm">
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-100 text-sm">
              <thead className="bg-slate-50 text-left text-xs font-semibold uppercase tracking-wider text-slate-500">
                <tr>
                  <th className="px-6 py-3">Timestamp</th>
                  <th className="px-6 py-3">Organization</th>
                  <th className="px-6 py-3">Action</th>
                  <th className="px-6 py-3">User</th>
                  <th className="px-6 py-3">Details</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {logs.map((log) => (
                  <tr key={log.id} className="hover:bg-slate-50/70">
                    <td className="whitespace-nowrap px-6 py-3 text-xs text-slate-500">
                      {new Date(log.created_at).toLocaleString()}
                    </td>
                    <td className="whitespace-nowrap px-6 py-3 text-xs font-medium text-slate-700">
                      {log.organization_name || "Platform"}
                    </td>
                    <td className="whitespace-nowrap px-6 py-3">
                      <span className="inline-flex rounded-full bg-violet-50 px-2.5 py-0.5 text-[11px] font-semibold text-violet-700 ring-1 ring-violet-200/70">
                        {log.action.replace(/_/g, " ")}
                      </span>
                    </td>
                    <td className="whitespace-nowrap px-6 py-3 text-xs text-slate-600">
                      {log.user_email || "System"}
                    </td>
                    <td className="px-6 py-3 text-xs text-slate-700">{log.description}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      <ConfirmDialog
        open={Boolean(toggleTarget)}
        tone={toggleTarget?.status === "active" ? "danger" : "warning"}
        title={toggleTarget?.status === "active" ? "Suspend Organization?" : "Activate Organization?"}
        description={
          <span>
            {toggleTarget?.status === "active"
              ? `Members of ${toggleTarget?.name} will be immediately blocked from accessing data until reactivated.`
              : `Restore full access for members of ${toggleTarget?.name}?`}
          </span>
        }
        confirmLabel={toggleTarget?.status === "active" ? "Suspend Organization" : "Activate"}
        busy={busyId === toggleTarget?.id}
        onCancel={() => setToggleTarget(null)}
        onConfirm={() => toggleTarget && handleToggleOrgStatus(toggleTarget)}
      />
    </div>
  );
}
