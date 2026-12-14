import {
  AlertTriangle,
  ArrowRight,
  BookOpen,
  CheckCircle2,
  ClipboardList,
  Cpu,
  Eye,
  FileBarChart,
  FileText,
  ScanLine,
  ScanSearch,
  ShieldAlert,
  Sparkles,
  XCircle,
} from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api } from "../api";
import { EmptyState, ErrorBanner, LoadingBlock } from "../components/EmptyState";
import { PageHeader } from "../components/PageHeader";
import { StatCard } from "../components/StatCard";
import { StatusBadge } from "../components/StatusBadge";
import type { DashboardStats } from "../types";

const STATUS_COLORS: Record<string, string> = {
  potential_violation: "#fb923c",
  needs_review: "#facc15",
  confirmed_violation: "#fb7185",
  cleared: "#34d399",
};

const TOOLTIP_STYLE = {
  background: "#ffffff",
  border: "1px solid #e2e8f0",
  borderRadius: 12,
  boxShadow: "0 10px 25px -5px rgba(15, 23, 42, 0.08)",
  color: "#0f172a",
  fontSize: "12px",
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

  if (loading) return <LoadingBlock label="Loading live dashboard..." />;
  if (error) return <ErrorBanner message={error} />;
  if (!data) return null;

  const workflowSteps = [
    {
      number: "01",
      title: "Upload",
      detail: "Select image or video",
      tone: "border-emerald-200/80 bg-emerald-50/70",
      badge: "bg-emerald-100 text-emerald-800",
    },
    {
      number: "02",
      title: "AI Detection",
      detail: "Find visible PPE",
      tone: "border-sky-200/80 bg-sky-50/70",
      badge: "bg-sky-100 text-sky-800",
    },
    {
      number: "03",
      title: "Rule Evaluation",
      detail: "Evaluate available evidence",
      tone: "border-orange-200/80 bg-orange-50/70",
      badge: "bg-orange-100 text-orange-800",
    },
    {
      number: "04",
      title: "Human Review",
      detail: "Verify uncertain findings",
      tone: "border-violet-200/80 bg-violet-50/70",
      badge: "bg-violet-100 text-violet-800",
    },
    {
      number: "05",
      title: "Report",
      detail: "Export inspection results",
      tone: "border-teal-200/80 bg-teal-50/70",
      badge: "bg-teal-100 text-teal-800",
    },
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Operations"
        title="Safety Monitoring"
        description="Live workplace safety metrics derived from stored inspection jobs, model detections, and reviewer decisions."
        actions={
          <>
            <Link to="/reports" className="aegis-btn-secondary">
              <FileBarChart className="h-4 w-4 text-slate-500" />
              <span>Export Reports</span>
            </Link>
            <Link to="/analyze" className="aegis-btn-primary">
              <ScanSearch className="h-4 w-4" />
              <span>New Inspection</span>
            </Link>
          </>
        }
      />

      {!data.model.ready || !data.model.ppe_capable ? (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-amber-200 bg-amber-50 px-4 py-3.5 text-sm text-amber-900 shadow-sm">
          <div className="flex items-center gap-2.5">
            <AlertTriangle className="h-4 w-4 shrink-0 text-amber-600" />
            <span>{data.model.message}</span>
          </div>
          <Link
            className="inline-flex items-center gap-1 rounded-lg bg-amber-100 px-3 py-1 text-xs font-semibold text-amber-900 transition hover:bg-amber-200"
            to="/settings"
          >
            Open settings <ArrowRight className="h-3.5 w-3.5" />
          </Link>
        </div>
      ) : null}

      {/* Pastel KPI Stat Grid */}
      <section className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard
          label="Total Jobs"
          value={data.total_jobs}
          tag="Live"
          hint={`${data.completed_jobs} completed`}
          icon={ClipboardList}
          tone="green"
        />
        <StatCard
          label="Detections"
          value={data.total_detections}
          tag="Model"
          hint="Boxes stored from the model"
          icon={ScanLine}
          tone="blue"
        />
        <StatCard
          label="Potential"
          value={data.potential_violations}
          tag="Flagged"
          hint="Automated PPE gaps, not yet confirmed"
          icon={AlertTriangle}
          tone="peach"
        />
        <StatCard
          label="Needs Review"
          value={data.needs_review}
          tag="Queue"
          hint="Class or person uncertainty"
          icon={Eye}
          tone="yellow"
        />
        <StatCard
          label="Confirmed"
          value={data.confirmed_violations}
          tag="Priority"
          hint="Human confirmed violations"
          icon={ShieldAlert}
          tone="pink"
        />
        <StatCard
          label="Cleared"
          value={data.cleared}
          tag="Audited"
          hint="Human dismissed findings"
          icon={CheckCircle2}
          tone="teal"
        />
        <StatCard
          label="In Progress"
          value={data.processing_jobs}
          tag="Active"
          hint="Pending or processing jobs"
          icon={Cpu}
          tone="lavender"
        />
        <StatCard
          label="Failed Jobs"
          value={data.failed_jobs}
          tag="Check"
          hint="Read errors on History"
          icon={XCircle}
          tone="slate"
        />
      </section>

      {/* Primary Charts */}
      <section className="grid gap-4 xl:grid-cols-[1.4fr_1fr]">
        <div className="aegis-card p-5">
          <div className="flex items-center justify-between gap-2">
            <div>
              <h2 className="text-sm font-bold text-slate-900">Jobs in the last 7 days</h2>
              <p className="mt-0.5 text-xs text-slate-500">Daily media inspection volume</p>
            </div>
            <span className="rounded-full bg-teal-50 px-2.5 py-0.5 text-[11px] font-semibold text-teal-700">
              7-day window
            </span>
          </div>

          {data.jobs_by_day.every((row) => row.jobs === 0) ? (
            <div className="mt-4">
              <EmptyState title="No jobs yet">
                Upload an image or video on Analyze Media to populate this chart.
              </EmptyState>
            </div>
          ) : (
            <div className="mt-4 h-64">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={data.jobs_by_day}>
                  <CartesianGrid stroke="#e2e8f0" strokeDasharray="3 3" vertical={false} />
                  <XAxis dataKey="date" stroke="#64748b" fontSize={11} tickLine={false} axisLine={false} />
                  <YAxis allowDecimals={false} stroke="#64748b" fontSize={11} tickLine={false} axisLine={false} />
                  <Tooltip contentStyle={TOOLTIP_STYLE} cursor={{ fill: "#f1f5f9" }} />
                  <Bar dataKey="jobs" name="Inspection jobs" fill="#14b8a6" radius={[8, 8, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>

        <div className="aegis-card p-5">
          <div>
            <h2 className="text-sm font-bold text-slate-900">Violation status breakdown</h2>
            <p className="mt-0.5 text-xs text-slate-500">Distribution of stored violation statuses</p>
          </div>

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
                    cy="44%"
                    innerRadius={56}
                    outerRadius={84}
                    paddingAngle={4}
                    strokeWidth={2}
                    stroke="#ffffff"
                  >
                    {data.violations_by_status.map((row) => (
                      <Cell
                        key={row.status}
                        fill={STATUS_COLORS[row.status.toLowerCase()] ?? "#94a3b8"}
                      />
                    ))}
                  </Pie>
                  <Tooltip
                    contentStyle={TOOLTIP_STYLE}
                    formatter={(value: number, name: string) => [
                      value,
                      String(name).replaceAll("_", " "),
                    ]}
                  />
                  <Legend
                    verticalAlign="bottom"
                    iconType="circle"
                    formatter={(value: string) => (
                      <span className="text-xs capitalize text-slate-600">
                        {String(value).replaceAll("_", " ")}
                      </span>
                    )}
                  />
                </PieChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>
      </section>

      {/* Recent Detections & Violation Feed */}
      <section className="grid gap-4 lg:grid-cols-2">
        <div className="aegis-card p-5">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-sm font-bold text-slate-900">Recent detections</h2>
              <p className="mt-0.5 text-xs text-slate-500">Latest processed media files</p>
            </div>
            <Link
              to="/history"
              className="inline-flex items-center gap-1 rounded-lg bg-slate-100 px-2.5 py-1 text-xs font-semibold text-teal-700 transition hover:bg-teal-50"
            >
              View history <ArrowRight className="h-3 w-3" />
            </Link>
          </div>
          {data.recent_jobs.length === 0 ? (
            <div className="mt-4">
              <EmptyState title="No analysis jobs stored yet">
                Upload your first image or video to inspect detections here.
              </EmptyState>
            </div>
          ) : (
            <ul className="mt-4 space-y-2.5">
              {data.recent_jobs.map((job) => (
                <li key={job.id}>
                  <Link
                    to={`/history/${job.id}`}
                    className="block rounded-xl border border-slate-200/70 bg-slate-50/70 px-3.5 py-3 transition hover:border-teal-200 hover:bg-teal-50/40"
                  >
                    <div className="flex items-center justify-between gap-3">
                      <p className="truncate text-sm font-semibold text-slate-900">
                        {job.original_filename}
                      </p>
                      <StatusBadge value={job.status} />
                    </div>
                    <p className="mt-1 text-xs text-slate-500">
                      {new Date(job.created_at).toLocaleString()} · {job.detection_count} boxes
                    </p>
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </div>

        <div className="aegis-card p-5">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-sm font-bold text-slate-900">Violation feed</h2>
              <p className="mt-0.5 text-xs text-slate-500">Most recent rule evaluations</p>
            </div>
            <Link
              to="/violations"
              className="inline-flex items-center gap-1 rounded-lg bg-slate-100 px-2.5 py-1 text-xs font-semibold text-teal-700 transition hover:bg-teal-50"
            >
              Review queue <ArrowRight className="h-3 w-3" />
            </Link>
          </div>
          {data.recent_violations.length === 0 ? (
            <div className="mt-4">
              <EmptyState title="No violations stored yet">
                Rule findings will appear here when safety rules trigger on detections.
              </EmptyState>
            </div>
          ) : (
            <ul className="mt-4 space-y-2.5">
              {data.recent_violations.map((item) => (
                <li
                  key={item.id}
                  className="rounded-xl border border-slate-200/70 bg-slate-50/70 px-3.5 py-3 transition hover:border-slate-300/80"
                >
                  <div className="flex items-center justify-between gap-3">
                    <p className="text-sm font-semibold text-slate-900">{item.rule_name}</p>
                    <StatusBadge value={item.status} />
                  </div>
                  <p className="mt-1 line-clamp-2 text-xs leading-relaxed text-slate-600">
                    {item.reason}
                  </p>
                </li>
              ))}
            </ul>
          )}
        </div>
      </section>

      {/* Secondary Analytics Charts */}
      <section className="grid gap-4 xl:grid-cols-2">
        <div className="aegis-card p-5">
          <div>
            <h2 className="text-sm font-bold text-slate-900">Violations by PPE category</h2>
            <p className="mt-0.5 text-xs text-slate-500">
              Stored violation records grouped by safety rule
            </p>
          </div>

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
                  <CartesianGrid stroke="#e2e8f0" strokeDasharray="3 3" vertical={false} />
                  <XAxis dataKey="category" stroke="#64748b" fontSize={11} tickLine={false} axisLine={false} />
                  <YAxis allowDecimals={false} stroke="#64748b" fontSize={11} tickLine={false} axisLine={false} />
                  <Tooltip contentStyle={TOOLTIP_STYLE} cursor={{ fill: "#f5f3ff" }} />
                  <Bar
                    dataKey="count"
                    name="Violation records"
                    fill="#8b5cf6"
                    radius={[8, 8, 0, 0]}
                  />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>

        <div className="aegis-card p-5">
          <div>
            <h2 className="text-sm font-bold text-slate-900">Daily violation trend</h2>
            <p className="mt-0.5 text-xs text-slate-500">
              Violation records created over the last 7 days
            </p>
          </div>

          <div className="mt-4 h-64">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={data.violations_by_day}>
                <defs>
                  <linearGradient id="violationGradient" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#f43f5e" stopOpacity={0.22} />
                    <stop offset="95%" stopColor="#f43f5e" stopOpacity={0.01} />
                  </linearGradient>
                </defs>
                <CartesianGrid stroke="#e2e8f0" strokeDasharray="3 3" vertical={false} />
                <XAxis dataKey="date" stroke="#64748b" fontSize={11} tickLine={false} axisLine={false} />
                <YAxis allowDecimals={false} stroke="#64748b" fontSize={11} tickLine={false} axisLine={false} />
                <Tooltip contentStyle={TOOLTIP_STYLE} />
                <Area
                  type="monotone"
                  dataKey="violations"
                  name="Violation records"
                  stroke="#f43f5e"
                  strokeWidth={2.5}
                  fill="url(#violationGradient)"
                  dot={{ r: 4, fill: "#f43f5e", stroke: "#ffffff", strokeWidth: 2 }}
                  activeDot={{ r: 6 }}
                />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>
      </section>

      {/* Document Intelligence */}
      {data.document_intelligence && (
        <section className="rounded-2xl border border-violet-200/80 bg-gradient-to-br from-violet-50/70 via-white to-sky-50/60 p-5 shadow-card">
          <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <div className="flex items-center gap-2">
                <span className="flex h-7 w-7 items-center justify-center rounded-lg bg-violet-100 text-violet-700">
                  <Sparkles className="h-4 w-4" />
                </span>
                <h2 className="text-sm font-bold text-slate-900">
                  Document Intelligence & Knowledge Engine
                </h2>
              </div>
              <p className="mt-1 text-xs text-slate-600">
                Ground-truth safety manuals, OSHA standards, and vectorized rules powering AI compliance.
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <Link
                to="/documents"
                className="aegis-btn-secondary py-1.5 text-xs"
              >
                <FileText className="h-3.5 w-3.5 text-sky-600" />
                <span>Documents ({data.document_intelligence.total_documents})</span>
              </Link>
              <Link
                to="/knowledge"
                className="inline-flex items-center gap-1.5 rounded-xl bg-violet-600 px-3.5 py-1.5 text-xs font-semibold text-white shadow-sm shadow-violet-600/20 transition hover:bg-violet-700"
              >
                <BookOpen className="h-3.5 w-3.5" />
                <span>Knowledge Base</span>
              </Link>
            </div>
          </div>

          <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-4">
            <div className="rounded-xl border border-sky-200/80 bg-sky-50/70 p-3.5">
              <p className="text-[11px] font-semibold text-sky-800">Indexed Documents</p>
              <p className="mt-1 text-2xl font-bold tabular-nums text-slate-900">
                {data.document_intelligence.processed_documents}
              </p>
              <p className="mt-0.5 text-[11px] text-slate-600">
                {data.document_intelligence.total_documents} total in repository
              </p>
            </div>
            <div className="rounded-xl border border-violet-200/80 bg-violet-50/70 p-3.5">
              <p className="text-[11px] font-semibold text-violet-800">Extracted Rules</p>
              <p className="mt-1 text-2xl font-bold tabular-nums text-violet-900">
                {data.document_intelligence.extracted_safety_rules}
              </p>
              <p className="mt-0.5 text-[11px] text-violet-700">Verified policy rules</p>
            </div>
            <div className="rounded-xl border border-orange-200/80 bg-orange-50/70 p-3.5">
              <p className="text-[11px] font-semibold text-orange-800">Cataloged Hazards</p>
              <p className="mt-1 text-2xl font-bold tabular-nums text-orange-900">
                {data.document_intelligence.extracted_hazards}
              </p>
              <p className="mt-0.5 text-[11px] text-orange-700">Workplace risk factors</p>
            </div>
            <div className="rounded-xl border border-emerald-200/80 bg-emerald-50/70 p-3.5">
              <p className="text-[11px] font-semibold text-emerald-800">Semantic Queries</p>
              <p className="mt-1 text-2xl font-bold tabular-nums text-emerald-900">
                {data.document_intelligence.search_queries}
              </p>
              <p className="mt-0.5 text-[11px] text-emerald-700">Ground-truth retrievals</p>
            </div>
          </div>
        </section>
      )}

      {/* Incident Management */}
      {data.incident_intelligence && (
        <section className="aegis-card p-5">
          <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <h2 className="text-sm font-bold text-slate-900">Incident Management</h2>
              <p className="mt-0.5 text-xs text-slate-500">
                Incident approvals, severity distribution, and supervisor notification outcomes
              </p>
            </div>
            <Link
              to="/agent"
              className="inline-flex items-center gap-1 rounded-lg bg-slate-100 px-2.5 py-1 text-xs font-semibold text-teal-700 transition hover:bg-teal-50"
            >
              Open VisionDesk <ArrowRight className="h-3 w-3" />
            </Link>
          </div>

          <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-3">
            <div className="rounded-xl border border-slate-200 bg-slate-50/90 p-3.5">
              <p className="text-xs font-semibold text-slate-600">Total Incidents</p>
              <p className="mt-1 text-2xl font-bold tabular-nums text-slate-900">
                {data.incident_intelligence.total_incidents}
              </p>
            </div>

            <div className="rounded-xl border border-amber-200 bg-amber-50/90 p-3.5">
              <p className="text-xs font-semibold text-amber-800">Awaiting Approval</p>
              <p className="mt-1 text-2xl font-bold tabular-nums text-amber-900">
                {data.incident_intelligence.awaiting_approval_incidents}
              </p>
            </div>

            <div className="rounded-xl border border-emerald-200 bg-emerald-50/90 p-3.5">
              <p className="text-xs font-semibold text-emerald-800">Logged Incidents</p>
              <p className="mt-1 text-2xl font-bold tabular-nums text-emerald-900">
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
                className="rounded-xl border border-slate-200/80 bg-slate-50/50 p-3.5"
              >
                <h3 className="text-xs font-bold uppercase tracking-wider text-slate-700">
                  {group.title}
                </h3>

                <div className="mt-3 space-y-2">
                  {group.items.length === 0 ? (
                    <p className="text-xs text-slate-500">No data available</p>
                  ) : (
                    group.items.map((item) => (
                      <div
                        key={`${group.title}-${String(item[group.name as keyof typeof item])}`}
                        className="flex items-center justify-between gap-3 rounded-lg bg-white px-2.5 py-1.5 text-xs ring-1 ring-slate-200/70"
                      >
                        <span className="capitalize text-slate-600">
                          {String(item[group.name as keyof typeof item]).replaceAll("_", " ")}
                        </span>
                        <span className="font-bold tabular-nums text-slate-900">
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

      {/* Safety Analysis Workflow */}
      <section className="aegis-card p-5">
        <h2 className="text-sm font-bold text-slate-900">Safety analysis workflow</h2>
        <p className="mt-0.5 text-xs text-slate-500">How Aegis Sight processes an inspection</p>

        <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-5">
          {workflowSteps.map((step, index) => (
            <div
              key={step.number}
              className={`relative flex flex-col justify-between rounded-xl border p-4 transition hover:-translate-y-0.5 hover:shadow-sm ${step.tone}`}
            >
              <div>
                <span
                  className={`inline-flex rounded-md px-2 py-0.5 text-[10px] font-bold tracking-wider ${step.badge}`}
                >
                  STEP {step.number}
                </span>
                <h3 className="mt-2.5 text-sm font-bold text-slate-900">{step.title}</h3>
                <p className="mt-1 text-xs leading-relaxed text-slate-600">{step.detail}</p>
              </div>
              {index < workflowSteps.length - 1 && (
                <div
                  className="mt-3 hidden items-center gap-1 text-[11px] font-semibold text-slate-500 lg:flex"
                  aria-hidden="true"
                >
                  <span>Next</span>
                  <ArrowRight className="h-3 w-3" />
                </div>
              )}
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}
