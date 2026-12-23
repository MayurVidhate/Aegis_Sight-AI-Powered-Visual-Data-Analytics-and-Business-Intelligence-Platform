import {
  Activity,
  AlertTriangle,
  ArrowRight,
  Building2,
  ClipboardCheck,
  FileText,
  ScanSearch,
  ScrollText,
  ShieldAlert,
  UserCheck,
  Users,
} from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";
import { EmptyState, ErrorBanner, LoadingBlock } from "../components/EmptyState";
import { PageHeader } from "../components/PageHeader";
import { StatCard } from "../components/StatCard";
import type { OrgAdminOverview } from "../types";

export function OrgAdminDashboardPage() {
  const [data, setData] = useState<OrgAdminOverview | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    api.organizations
      .overview()
      .then((res) => {
        if (active) setData(res);
      })
      .catch((err) => {
        if (active) setError(err instanceof Error ? err.message : "Failed to load organization overview.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  if (loading) return <LoadingBlock label="Loading organization overview..." />;
  if (error) return <ErrorBanner message={error} />;
  if (!data) return null;

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Organization Admin"
        title={`${data.organization.name} — Admin Overview`}
        description="Manage members, safety governance, organization settings, and audit activity."
        actions={
          <div className="flex flex-wrap gap-2">
            <Link to="/admin/users" className="aegis-btn-primary">
              <Users className="h-4 w-4" />
              <span>Manage Users</span>
            </Link>
            <Link to="/admin/organization" className="aegis-btn-secondary">
              <Building2 className="h-4 w-4" />
              <span>Organization Settings</span>
            </Link>
          </div>
        }
      />

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard label="Total Users" value={data.total_users} icon={Users} tone="blue" to="/admin/users" />
        <StatCard label="Active Users" value={data.active_users} icon={UserCheck} tone="green" to="/admin/users" />
        <StatCard
          label="Pending Invitations"
          value={data.pending_invitations}
          icon={ClipboardCheck}
          tone="yellow"
          to="/admin/users"
        />
        <StatCard
          label="PPE Analysis Jobs"
          value={data.total_jobs}
          icon={ScanSearch}
          tone="lavender"
          to="/history"
        />
        <StatCard
          label="Total Incidents"
          value={data.total_incidents}
          icon={AlertTriangle}
          tone="peach"
          to="/agent"
        />
        <StatCard
          label="Confirmed Violations"
          value={data.confirmed_violations}
          icon={ShieldAlert}
          tone="pink"
          to="/violations?status=confirmed_violation"
        />
        <StatCard
          label="Pending Reviews"
          value={data.pending_reviews}
          icon={Activity}
          tone="teal"
          to="/violations?status=potential_violation"
        />
        <StatCard
          label="Safety Documents"
          value={data.total_documents}
          icon={FileText}
          tone="green"
          to="/documents"
        />
      </div>

      <section className="rounded-2xl border border-slate-200/80 bg-white p-6 shadow-sm">
        <div className="mb-4 flex items-center justify-between gap-3">
          <div>
            <h2 className="text-base font-bold text-slate-900">Recent Organization Activity</h2>
            <p className="text-xs text-slate-500">Latest audited user, safety, and administrative events.</p>
          </div>
          <Link
            to="/admin/activity"
            className="inline-flex items-center gap-1.5 text-xs font-semibold text-teal-700 hover:text-teal-800"
          >
            <ScrollText className="h-3.5 w-3.5" />
            <span>View Full Audit Log</span>
            <ArrowRight className="h-3.5 w-3.5" />
          </Link>
        </div>

        {data.recent_activities.length === 0 ? (
          <EmptyState title="No activity recorded yet">
            Administrative and safety events inside your organization will appear here.
          </EmptyState>
        ) : (
          <div className="divide-y divide-slate-100">
            {data.recent_activities.map((item) => (
              <div key={item.id} className="flex flex-col justify-between gap-2 py-3 sm:flex-row sm:items-center">
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="rounded-full bg-teal-50 px-2.5 py-0.5 text-[11px] font-semibold text-teal-700 ring-1 ring-teal-200/70">
                      {item.action.replace(/_/g, " ")}
                    </span>
                    <span className="truncate text-sm font-medium text-slate-800">
                      {item.description}
                    </span>
                  </div>
                  <p className="mt-1 text-xs text-slate-500">
                    {item.user_email || "System"} · {new Date(item.created_at).toLocaleString()}
                  </p>
                </div>
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
