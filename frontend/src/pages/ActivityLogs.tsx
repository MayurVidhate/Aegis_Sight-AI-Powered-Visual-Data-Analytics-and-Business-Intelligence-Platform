import { RefreshCw, Search } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { api } from "../api";
import { EmptyState, ErrorBanner, LoadingBlock } from "../components/EmptyState";
import { PageHeader } from "../components/PageHeader";
import type { ActivityLogItem } from "../types";

export function ActivityLogsPage() {
  const [logs, setLogs] = useState<ActivityLogItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [search, setSearch] = useState("");
  const [actionFilter, setActionFilter] = useState("");

  const load = useCallback(async () => {
    setError("");
    setLoading(true);
    try {
      const items = await api.organizations.activityLogs({
        search: search || undefined,
        action: actionFilter || undefined,
        limit: 150,
      });
      setLogs(items);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load activity logs.");
    } finally {
      setLoading(false);
    }
  }, [search, actionFilter]);

  useEffect(() => {
    load();
  }, [load]);

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Audit & Compliance"
        title="Activity & Audit Logs"
        description="Immutable record of authentication, membership, document, PPE analysis, and incident events."
        actions={
          <button type="button" onClick={load} className="aegis-btn-secondary">
            <RefreshCw className="h-4 w-4" />
            <span>Refresh</span>
          </button>
        }
      />

      {error ? <ErrorBanner message={error} /> : null}

      <div className="flex flex-col gap-3 rounded-2xl border border-slate-200/80 bg-white p-4 shadow-sm sm:flex-row">
        <div className="relative flex-1">
          <Search className="absolute left-3.5 top-2.5 h-4 w-4 text-slate-400" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search descriptions, actions, or user email..."
            className="aegis-input pl-10"
          />
        </div>
        <select
          value={actionFilter}
          onChange={(e) => setActionFilter(e.target.value)}
          className="aegis-input sm:w-56"
        >
          <option value="">All Actions</option>
          <option value="user_login">User Login</option>
          <option value="user_logout">User Logout</option>
          <option value="user_invited">User Invited</option>
          <option value="invitation_accepted">Invitation Accepted</option>
          <option value="member_role_changed">Role Changed</option>
          <option value="member_deactivated">Member Deactivated</option>
          <option value="document_uploaded">Document Uploaded</option>
          <option value="document_deleted">Document Deleted</option>
          <option value="ppe_analysis_created">PPE Analysis</option>
          <option value="violation_reviewed">Violation Reviewed</option>
          <option value="incident_created">Incident Created</option>
          <option value="incident_reviewed">Incident Reviewed</option>
          <option value="report_generated">Report Generated</option>
          <option value="organization_updated">Organization Updated</option>
        </select>
      </div>

      <section className="overflow-hidden rounded-2xl border border-slate-200/80 bg-white shadow-sm">
        {loading ? (
          <div className="p-6">
            <LoadingBlock label="Loading audit log..." />
          </div>
        ) : logs.length === 0 ? (
          <div className="p-6">
            <EmptyState title="No activity logs found">
              No audited events match your current filter.
            </EmptyState>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-100 text-sm">
              <thead className="bg-slate-50 text-left text-xs font-semibold uppercase tracking-wider text-slate-500">
                <tr>
                  <th className="px-6 py-3">Timestamp</th>
                  <th className="px-6 py-3">Action</th>
                  <th className="px-6 py-3">User</th>
                  <th className="px-6 py-3">Resource</th>
                  <th className="px-6 py-3">Details</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {logs.map((log) => (
                  <tr key={log.id} className="hover:bg-slate-50/70">
                    <td className="whitespace-nowrap px-6 py-3 text-xs text-slate-500">
                      {new Date(log.created_at).toLocaleString()}
                    </td>
                    <td className="whitespace-nowrap px-6 py-3">
                      <span className="inline-flex rounded-full bg-teal-50 px-2.5 py-0.5 text-[11px] font-semibold text-teal-700 ring-1 ring-teal-200/70">
                        {log.action.replace(/_/g, " ")}
                      </span>
                    </td>
                    <td className="whitespace-nowrap px-6 py-3 text-xs font-medium text-slate-700">
                      {log.user_email || "System"}
                    </td>
                    <td className="whitespace-nowrap px-6 py-3 text-xs text-slate-500">
                      {log.resource_type}
                      {log.resource_id ? ` #${log.resource_id.slice(0, 12)}` : ""}
                    </td>
                    <td className="px-6 py-3 text-xs text-slate-700">{log.description}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
