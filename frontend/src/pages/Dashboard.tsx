import {
  AlertTriangle,
  BookOpen,
  CheckCircle2,
  ClipboardList,
  Cpu,
  Eye,
  FileText,
  ScanLine,
  Sparkles,
} from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api } from "../api";
import { EmptyState, ErrorBanner, LoadingBlock } from "../components/EmptyState";
import { StatCard } from "../components/StatCard";
import { StatusBadge } from "../components/StatusBadge";
import type { DashboardStats } from "../types";

const STATUS_COLORS: Record<string, string> = {
  potential_violation: "#fbbf24",
  needs_review: "#38bdf8",
  confirmed_violation: "#f87171",
  cleared: "#34d399",
};

export function DashboardPage() {
  const [data, setData] = useState<DashboardStats | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api
      .dashboard()
      .then(setData)
      .catch((err: Error) => setError(err.message))
      .finally(() => setLoading(false));
  }, []);

  if (loading) return <LoadingBlock label="Loading live dashboard…" />;
  if (error) return <ErrorBanner message={error} />;
  if (!data) return null;

  return (
    <div className="space-y-6">
      <header>
        <p className="text-xs uppercase tracking-[0.25em] text-teal-700">Operations</p>
        <h1 className="mt-1 text-3xl font-semibold text-slate-900">Safety monitoring</h1>
        <p className="mt-2 max-w-3xl text-sm text-slate-600">
          Counts come from stored jobs and reviews. Nothing is invented when the model is missing or idle.
        </p>
      </header>

      {!data.model.ready || !data.model.ppe_capable ? (
        <div className="rounded-2xl border border-amber-400/30 bg-amber-500/10 px-4 py-3 text-sm text-amber-100">
          {data.model.message}
          <Link className="ml-2 underline decoration-amber-300" to="/settings">
            Open settings
          </Link>
        </div>
      ) : null}

      <section className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard label="Jobs" value={data.total_jobs} hint={`${data.completed_jobs} completed`} icon={ClipboardList} />
        <StatCard label="Detections" value={data.total_detections} hint="Boxes stored from the model" icon={ScanLine} />
        <StatCard
          label="Potential"
          value={data.potential_violations}
          hint="Automated PPE gaps, not yet confirmed"
          icon={AlertTriangle}
        />
        <StatCard label="Needs review" value={data.needs_review} hint="Class or person uncertainty" icon={Eye} />
        <StatCard label="Confirmed" value={data.confirmed_violations} hint="Human confirmed" icon={CheckCircle2} />
        <StatCard label="Cleared" value={data.cleared} hint="Human dismissed" icon={CheckCircle2} />
        <StatCard label="In progress" value={data.processing_jobs} hint="Pending or processing" icon={Cpu} />
        <StatCard label="Failed jobs" value={data.failed_jobs} hint="Read errors on History" icon={AlertTriangle} />
      </section>

      <section className="grid gap-4 xl:grid-cols-[1.4fr_1fr]">
        <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
          <h2 className="text-sm font-semibold text-slate-900">Jobs in the last 7 days</h2>
          {data.jobs_by_day.every((row) => row.jobs === 0) ? (
            <div className="mt-4">
              <EmptyState title="No jobs yet">Upload an image or video on Analyze to populate this chart.</EmptyState>
            </div>
          ) : (
            <div className="mt-4 h-64">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={data.jobs_by_day}>
                  <CartesianGrid stroke="rgba(148,163,184,0.22)" vertical={false} />
                  <XAxis dataKey="date" stroke="#64748b" fontSize={11} />
                  <YAxis allowDecimals={false} stroke="#64748b" fontSize={11} />
                  <Tooltip
                    contentStyle={{ background: "#ffffff", border: "1px solid #e2e8f0", borderRadius: 12 }}
                  />
                  <Bar dataKey="jobs" fill="#22d3ee" radius={[6, 6, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>

<div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
  <h2 className="text-sm font-semibold text-slate-900">
    Violation status breakdown
  </h2>
  <p className="mt-1 text-xs text-slate-600">
    Distribution of stored violation statuses
  </p>

  {data.violations_by_status.length === 0 ||
  data.violations_by_status.every((row) => row.count === 0) ? (
    <div className="mt-4">
      <EmptyState title="No violation data yet">
        Process an image or video to populate this chart.
      </EmptyState>
    </div>
  ) : (
    <div className="mt-4 h-64">
      <ResponsiveContainer width="100%" height="100%">
        <PieChart>
          <Pie
            data={data.violations_by_status}
            dataKey="count"
            nameKey="status"
            cx="50%"
            cy="45%"
            innerRadius={55}
            outerRadius={85}
            paddingAngle={3}
          >
            {data.violations_by_status.map((row) => (
              <Cell
                key={row.status}
                fill={STATUS_COLORS[row.status.toLowerCase()] ?? "#94a3b8"}
              />
            ))}
          </Pie>
          <Tooltip
            contentStyle={{
              background: "#ffffff",
              border: "1px solid #e2e8f0",
              borderRadius: 12,
              color: "#172033",
            }}
          />
          <Legend verticalAlign="bottom" />
        </PieChart>
      </ResponsiveContainer>
    </div>
  )}
</div>

      </section>

      <section className="grid gap-4 lg:grid-cols-2">
        <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-slate-900">Recent detections</h2>
            <Link to="/history" className="text-xs text-cyan-700">
              View history
            </Link>
          </div>
          {data.recent_jobs.length === 0 ? (
            <p className="mt-4 text-sm text-slate-600">No analysis jobs stored yet.</p>
          ) : (
            <ul className="mt-4 space-y-3">
              {data.recent_jobs.map((job) => (
                <li key={job.id}>
                  <Link to={`/history/${job.id}`} className="block rounded-xl bg-slate-50 px-3 py-3 hover:bg-slate-100">
                    <div className="flex items-center justify-between gap-3">
                      <p className="truncate text-sm text-slate-900">{job.original_filename}</p>
                      <StatusBadge value={job.status} />
                    </div>
                    <p className="mt-1 text-xs text-slate-600">
                      {new Date(job.created_at).toLocaleString()} · {job.detection_count} boxes
                    </p>
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </div>
        <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-slate-900">Violation feed</h2>
            <Link to="/violations" className="text-xs text-cyan-700">
              Review queue
            </Link>
          </div>
          {data.recent_violations.length === 0 ? (
            <p className="mt-4 text-sm text-slate-600">No violations stored yet.</p>
          ) : (
            <ul className="mt-4 space-y-3">
              {data.recent_violations.map((item) => (
                <li key={item.id} className="rounded-xl bg-slate-50 px-3 py-3">
                  <div className="flex items-center justify-between gap-3">
                    <p className="text-sm text-slate-900">{item.rule_name}</p>
                    <StatusBadge value={item.status} />
                  </div>
                  <p className="mt-1 line-clamp-2 text-xs text-slate-600">{item.reason}</p>
                </li>
              ))}
            </ul>
          )}
        </div>
      </section>



      <section className="grid gap-4 xl:grid-cols-2">
        <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
          <h2 className="text-sm font-semibold text-slate-900">
            Violations by PPE category
          </h2>
          <p className="mt-1 text-xs text-slate-600">
            Stored violation records grouped by safety rule
          </p>

          {data.violations_by_category.length === 0 ? (
            <div className="mt-4">
              <EmptyState title="No category data yet">
                Violation categories will appear after records are stored.
              </EmptyState>
            </div>
          ) : (
            <div className="mt-4 h-64">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={data.violations_by_category}>
                  <CartesianGrid
                    stroke="rgba(148,163,184,0.22)"
                    vertical={false}
                  />
                  <XAxis
                    dataKey="category"
                    stroke="#64748b"
                    fontSize={11}
                  />
                  <YAxis
                    allowDecimals={false}
                    stroke="#64748b"
                    fontSize={11}
                  />
                  <Tooltip
                    contentStyle={{
                      background: "#ffffff",
                      border: "1px solid #e2e8f0",
                      borderRadius: 12,
                    }}
                  />
                  <Bar
                    dataKey="count"
                    name="Violation records"
                    fill="#22d3ee"
                    radius={[6, 6, 0, 0]}
                  />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
          <h2 className="text-sm font-semibold text-slate-900">
            Daily violation trend
          </h2>
          <p className="mt-1 text-xs text-slate-600">
            Violation records created over the last 7 days
          </p>

          <div className="mt-4 h-64">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={data.violations_by_day}>
                <CartesianGrid
                  stroke="rgba(148,163,184,0.22)"
                  vertical={false}
                />
                <XAxis
                  dataKey="date"
                  stroke="#64748b"
                  fontSize={11}
                />
                <YAxis
                  allowDecimals={false}
                  stroke="#64748b"
                  fontSize={11}
                />
                <Tooltip
                  contentStyle={{
                    background: "#ffffff",
                    border: "1px solid #e2e8f0",
                    borderRadius: 12,
                  }}
                />
                <Line
                  type="monotone"
                  dataKey="violations"
                  name="Violation records"
                  stroke="#f87171"
                  strokeWidth={3}
                  dot={{ r: 4, fill: "#f87171" }}
                  activeDot={{ r: 6 }}
                />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>
      </section>




      {data.document_intelligence && (
        <section className="rounded-2xl border border-purple-200 bg-gradient-to-r from-white via-purple-50 to-white p-5 shadow-sm">
          <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <div className="flex items-center gap-2">
                <Sparkles className="h-4 w-4 text-purple-700" />
                <h2 className="text-sm font-semibold text-slate-900">Document Intelligence & Knowledge Engine</h2>
              </div>
              <p className="mt-1 text-xs text-slate-600">
                Ground-truth safety manuals, OSHA standards, and vectorized rules powering AI compliance.
              </p>
            </div>
            <div className="flex items-center gap-2">
              <Link
                to="/documents"
                className="flex items-center gap-1.5 rounded-xl border border-slate-200 bg-slate-50 px-3 py-1.5 text-xs font-semibold text-slate-700 transition hover:bg-slate-100 hover:text-slate-900"
              >
                <FileText className="h-3.5 w-3.5 text-cyan-700" />
                <span>Documents ({data.document_intelligence.total_documents})</span>
              </Link>
              <Link
                to="/knowledge"
                className="flex items-center gap-1.5 rounded-xl bg-purple-600 px-3 py-1.5 text-xs font-semibold text-white shadow-md shadow-purple-900/30 transition hover:bg-purple-500"
              >
                <BookOpen className="h-3.5 w-3.5" />
                <span>Knowledge Base</span>
              </Link>
            </div>
          </div>

          <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-4">
            <div className="rounded-xl border border-slate-200 bg-slate-50 p-3">
              <p className="text-[11px] font-medium text-slate-600">Indexed Documents</p>
              <p className="mt-1 text-xl font-bold text-slate-900">
                {data.document_intelligence.processed_documents}
              </p>
              <p className="mt-0.5 text-[10px] text-slate-500">
                {data.document_intelligence.total_documents} total in repository
              </p>
            </div>
            <div className="rounded-xl border border-slate-200 bg-slate-50 p-3">
              <p className="text-[11px] font-medium text-purple-700">Extracted Rules</p>
              <p className="mt-1 text-xl font-bold text-purple-700">
                {data.document_intelligence.extracted_safety_rules}
              </p>
              <p className="mt-0.5 text-[10px] text-purple-700/70">Verified policy rules</p>
            </div>
            <div className="rounded-xl border border-slate-200 bg-slate-50 p-3">
              <p className="text-[11px] font-medium text-amber-700">Cataloged Hazards</p>
              <p className="mt-1 text-xl font-bold text-amber-700">
                {data.document_intelligence.extracted_hazards}
              </p>
              <p className="mt-0.5 text-[10px] text-amber-700/70">Workplace risk factors</p>
            </div>
            <div className="rounded-xl border border-slate-200 bg-slate-50 p-3">
              <p className="text-[11px] font-medium text-emerald-700">Semantic Queries</p>
              <p className="mt-1 text-xl font-bold text-emerald-700">
                {data.document_intelligence.search_queries}
              </p>
              <p className="mt-0.5 text-[10px] text-emerald-700/70">Ground-truth retrievals</p>
            </div>
          </div>
        </section>

      )}

      {data.incident_intelligence && (
        <section className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
          <div>
            <h2 className="text-sm font-semibold text-slate-900">
              Incident Management
            </h2>
            <p className="mt-1 text-xs text-slate-600">
              Incident approvals, severity distribution and supervisor notification outcomes
            </p>
          </div>

          <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-3">
            <div className="rounded-xl border border-slate-200 bg-slate-50 p-3">
              <p className="text-xs font-medium text-slate-600">Total Incidents</p>
              <p className="mt-1 text-2xl font-bold text-slate-900">
                {data.incident_intelligence.total_incidents}
              </p>
            </div>

            <div className="rounded-xl border border-amber-200 bg-amber-50 p-3">
              <p className="text-xs font-medium text-amber-700">Awaiting Approval</p>
              <p className="mt-1 text-2xl font-bold text-amber-700">
                {data.incident_intelligence.awaiting_approval_incidents}
              </p>
            </div>

            <div className="rounded-xl border border-emerald-200 bg-emerald-50 p-3">
              <p className="text-xs font-medium text-emerald-700">Logged Incidents</p>
              <p className="mt-1 text-2xl font-bold text-emerald-700">
                {data.incident_intelligence.logged_incidents}
              </p>
            </div>
          </div>

          <div className="mt-4 grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
            {[
              {
                title: "Incidents by Status",
                items: data.incident_intelligence.incidents_by_status,
                name: "status",
              },
              {
                title: "Incidents by Severity",
                items: data.incident_intelligence.incidents_by_severity,
                name: "severity",
              },
              {
                title: "Notification Outcomes",
                items: data.incident_intelligence.notification_outcomes,
                name: "status",
              },
            ].map((group) => (
              <div
                key={group.title}
                className="rounded-xl border border-slate-200 p-3"
              >
                <h3 className="text-xs font-semibold text-slate-800">
                  {group.title}
                </h3>

                <div className="mt-3 space-y-2">
                  {group.items.length === 0 ? (
                    <p className="text-xs text-slate-500">
                      No data available
                    </p>
                  ) : (
                    group.items.map((item) => (
                      <div
                        key={`${group.title}-${String(item[group.name as keyof typeof item])}`}
                        className="flex items-center justify-between gap-3 text-xs"
                      >
                        <span className="capitalize text-slate-600">
                          {String(item[group.name as keyof typeof item]).replaceAll("_", " ")}
                        </span>
                        <span className="font-semibold tabular-nums text-slate-900">
                          {item.count}
                        </span>
                      </div>
                    ))
                  )}
                </div>
              </div>
            ))}
          </div>
        </section>
      )}

      <section className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
        <h2 className="text-sm font-semibold text-slate-900">
          Safety analysis workflow

        </h2>
        <p className="mt-1 text-xs text-slate-600">
          How Aegis Sight processes an inspection
        </p>

        <div className="mt-5 grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-5">
          {[
            { number: "01", title: "Upload", detail: "Select image or video" },
            { number: "02", title: "AI Detection", detail: "Find visible PPE" },
            { number: "03", title: "Rule Evaluation", detail: "Evaluate available evidence" },
            { number: "04", title: "Human Review", detail: "Verify uncertain findings" },
            { number: "05", title: "Report", detail: "Export inspection results" },
          ].map((step, index) => (
            <div key={step.number} className="relative rounded-xl border border-cyan-200 bg-slate-50 p-4">
              <p className="text-xs font-semibold tracking-widest text-cyan-700">
                STEP {step.number}
              </p>
              <h3 className="mt-2 text-sm font-semibold text-slate-900">
                {step.title}
              </h3>
              <p className="mt-1 text-xs leading-5 text-slate-600">
                {step.detail}
              </p>
              {index < 4 && (
                <div className="mt-3 hidden text-cyan-700 lg:block" aria-hidden="true">
                  ↓ Next step
                </div>
              )}
            </div>
          ))}
        </div>
      </section>

    </div>
  );
}
