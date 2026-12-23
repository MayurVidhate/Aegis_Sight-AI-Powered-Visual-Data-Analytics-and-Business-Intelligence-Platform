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
  RefreshCw,
  ScanLine,
  ScanSearch,
  ShieldAlert,
  Sparkles,
  XCircle,
} from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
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
import { ChartTooltip } from "../components/dashboard/ChartTooltip";
import { SafetyActivityTimeline } from "../components/dashboard/SafetyActivityTimeline";
import { EmptyState, ErrorBanner } from "../components/EmptyState";
import { PageHeader } from "../components/PageHeader";
import { DashboardSkeleton } from "../components/Skeleton";
import { StatCard } from "../components/StatCard";
import { StatusBadge } from "../components/StatusBadge";
import { useToast } from "../context/ToastContext";
import type {
  DashboardStats,
  JobSummary,
  SafetyDocument,
  SafetyRule,
  Violation,
} from "../types";
import {
  buildInspectionActivitySeries,
  buildInspectionOutcomeDistribution,
  buildPpeCoverageCatalog,
  buildRuleFindingsBreakdown,
  buildSafetyActivityFeed,
  buildViolationsByCategorySeries,
  buildViolationTrendSeries,
} from "../utils/dashboardAnalytics";

const STATUS_COLORS: Record<string, string> = {
  potential_violation: "#fb923c",
  needs_review: "#facc15",
  confirmed_violation: "#fb7185",
  cleared: "#34d399",
};

const OUTCOME_COLORS: Record<string, string> = {
  completed: "#10b981",
  failed: "#f43f5e",
  processing: "#14b8a6",
  pending: "#38bdf8",
};

const SEVERITY_COLORS: Record<string, string> = {
  critical: "#e11d48",
  high: "#fb923c",
  medium: "#facc15",
  low: "#38bdf8",
};

function usePrefersReducedMotion() {
  const [reduced, setReduced] = useState(() =>
    typeof window !== "undefined" &&
    window.matchMedia?.("(prefers-reduced-motion: reduce)").matches
  );

  useEffect(() => {
    if (typeof window === "undefined" || !window.matchMedia) return;
    const media = window.matchMedia("(prefers-reduced-motion: reduce)");
    const listener = (event: MediaQueryListEvent) => setReduced(event.matches);
    media.addEventListener("change", listener);
    return () => media.removeEventListener("change", listener);
  }, []);

  return reduced;
}

function SectionHeading({
  eyebrow,
  title,
  description,
}: {
  eyebrow: string;
  title: string;
  description: string;
}) {
  return (
    <div className="flex flex-col gap-0.5 border-b border-slate-200/80 pb-2.5">
      <span className="text-[11px] font-bold uppercase tracking-[0.16em] text-teal-700">
        {eyebrow}
      </span>
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="text-base font-bold text-slate-900 sm:text-lg">{title}</h2>
        <p className="text-xs text-slate-500">{description}</p>
      </div>
    </div>
  );
}

export function DashboardPage() {
  const navigate = useNavigate();
  const [data, setData] = useState<DashboardStats | null>(null);
  const [jobs, setJobs] = useState<JobSummary[]>([]);
  const [violations, setViolations] = useState<Violation[]>([]);
  const [documents, setDocuments] = useState<SafetyDocument[]>([]);
  const [rules, setRules] = useState<SafetyRule[]>([]);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);

  // Interactive chart controls
  const [hoveredStatus, setHoveredStatus] = useState<string | null>(null);
  const [selectedStatus, setSelectedStatus] = useState<string | null>(null);
  const [hoveredOutcome, setHoveredOutcome] = useState<string | null>(null);
  const [selectedOutcome, setSelectedOutcome] = useState<string | null>(null);
  const [visibleJobSeries, setVisibleJobSeries] = useState({
    completed: true,
    failed: true,
    active: true,
  });
  const [visibleRuleSeries, setVisibleRuleSeries] = useState({
    potential_violation: true,
    needs_review: true,
    confirmed_violation: true,
    cleared: true,
  });
  const [visibleViolationSeries, setVisibleViolationSeries] = useState({
    potential_violation: true,
    confirmed_violation: true,
    cleared: true,
    needs_review: true,
  });

  const reducedMotion = usePrefersReducedMotion();
  const toast = useToast();

  const loadDashboard = useCallback(
    async (manual = false) => {
      if (manual) {
        setRefreshing(true);
      } else {
        setLoading(true);
      }
      setError("");
      try {
        const [dashData, jobsData, violationsData, documentsData, rulesData] = await Promise.all([
          api.dashboard(),
          api.jobs().catch(() => [] as JobSummary[]),
          api.violations().catch(() => [] as Violation[]),
          api.documents.list().catch(() => [] as SafetyDocument[]),
          api.rules().catch(() => [] as SafetyRule[]),
        ]);
        setData(dashData);
        setJobs(jobsData);
        setViolations(violationsData);
        setDocuments(documentsData);
        setRules(rulesData);
        if (manual) {
          toast.success("Live dashboard analytics refreshed.");
        }
      } catch (err) {
        const message = err instanceof Error ? err.message : "Failed to load dashboard";
        setError(message);
        if (manual) {
          toast.error(message, "Refresh failed");
        }
      } finally {
        setLoading(false);
        setRefreshing(false);
      }
    },
    [toast]
  );

  useEffect(() => {
    loadDashboard(false);
  }, [loadDashboard]);

  const inspectionActivity = useMemo(
    () => (data ? buildInspectionActivitySeries(jobs, data.jobs_by_day) : []),
    [data, jobs]
  );

  const inspectionOutcomes = useMemo(
    () =>
      data
        ? buildInspectionOutcomeDistribution(jobs, {
            completed: data.completed_jobs,
            failed: data.failed_jobs,
          })
        : [],
    [data, jobs]
  );

  const violationTrend = useMemo(
    () => (data ? buildViolationTrendSeries(violations, data.violations_by_day) : []),
    [data, violations]
  );

  const ruleFindings = useMemo(
    () => buildRuleFindingsBreakdown(violations, rules, data?.violations_by_category ?? []),
    [violations, rules, data]
  );

  const violationsByCategory = useMemo(
    () => buildViolationsByCategorySeries(rules, data?.violations_by_category ?? []),
    [rules, data]
  );

  const ppeCoverage = useMemo(
    () => (data ? buildPpeCoverageCatalog(rules, data.model, ruleFindings) : []),
    [rules, data, ruleFindings]
  );

  const activityFeed = useMemo(
    () =>
      buildSafetyActivityFeed(
        jobs.length > 0 ? jobs : data?.recent_jobs ?? [],
        violations.length > 0 ? violations : data?.recent_violations ?? [],
        documents,
        12
      ),
    [jobs, violations, documents, data]
  );

  if (loading && !data) return <DashboardSkeleton />;
  if (error && !data) return <ErrorBanner message={error} />;
  if (!data) return null;

  const activeStatus = selectedStatus ?? hoveredStatus;
  const totalStatusCount = data.violations_by_status.reduce((sum, item) => sum + item.count, 0);
  const activeStatusRow = activeStatus
    ? data.violations_by_status.find((row) => row.status === activeStatus)
    : null;

  const activeOutcome = selectedOutcome ?? hoveredOutcome;
  const totalOutcomeCount = inspectionOutcomes.reduce((sum, item) => sum + item.count, 0);
  const activeOutcomeRow = activeOutcome
    ? inspectionOutcomes.find((row) => row.status === activeOutcome)
    : null;

  const severityRows = (data.incident_intelligence?.incidents_by_severity ?? []).map((item) => ({
    severity: String(item.severity),
    label: String(item.severity).replaceAll("_", " "),
    count: Number(item.count || 0),
  }));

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
    <div className="space-y-8">
      <PageHeader
        eyebrow="Business Intelligence"
        title="Safety Monitoring"
        description="Live workplace safety analytics derived from stored inspection jobs, rule evaluations, documents, and incident workflows."
        actions={
          <>
            <button
              type="button"
              onClick={() => loadDashboard(true)}
              disabled={refreshing}
              aria-label="Refresh dashboard metrics"
              className="aegis-btn-secondary"
            >
              <RefreshCw
                className={`h-4 w-4 text-slate-500 ${refreshing ? "animate-spin text-teal-600" : ""}`}
                aria-hidden="true"
              />
              <span>{refreshing ? "Refreshing..." : "Refresh"}</span>
            </button>
            <Link to="/reports" className="aegis-btn-secondary">
              <FileBarChart className="h-4 w-4 text-slate-500" aria-hidden="true" />
              <span>Export Reports</span>
            </Link>
            <Link to="/analyze" className="aegis-btn-primary">
              <ScanSearch className="h-4 w-4" aria-hidden="true" />
              <span>New Inspection</span>
            </Link>
          </>
        }
      />

      {!data.model.ready || !data.model.ppe_capable ? (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-amber-200 bg-amber-50 px-4 py-3.5 text-sm text-amber-900 shadow-sm">
          <div className="flex items-center gap-2.5">
            <AlertTriangle className="h-4 w-4 shrink-0 text-amber-600" aria-hidden="true" />
            <span>{data.model.message}</span>
          </div>
          <Link
            className="aegis-focus-ring inline-flex items-center gap-1 rounded-lg bg-amber-100 px-3 py-1 text-xs font-semibold text-amber-900 transition-colors duration-150 hover:bg-amber-200"
            to="/settings"
          >
            Open settings <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
          </Link>
        </div>
      ) : null}

      {/* SECTION 1 — Overview KPI Cards */}
      <section aria-label="Safety KPI summary" className="grid gap-4 min-[420px]:grid-cols-2 xl:grid-cols-4">
        <StatCard
          label="Total Jobs"
          value={data.total_jobs}
          tag="Live"
          hint={`${data.completed_jobs} completed`}
          icon={ClipboardList}
          tone="green"
          to="/history"
          ariaLabel={`Total Jobs: ${data.total_jobs}. Open detection history`}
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
          to="/violations?status=potential_violation"
          ariaLabel={`Potential violations: ${data.potential_violations}. View potential violations`}
        />
        <StatCard
          label="Needs Review"
          value={data.needs_review}
          tag="Queue"
          hint="Class or person uncertainty"
          icon={Eye}
          tone="yellow"
          to="/violations?status=needs_review"
          ariaLabel={`Needs review: ${data.needs_review}. View findings needing review`}
        />
        <StatCard
          label="Confirmed"
          value={data.confirmed_violations}
          tag="Priority"
          hint="Human confirmed violations"
          icon={ShieldAlert}
          tone="pink"
          to="/violations?status=confirmed_violation"
          ariaLabel={`Confirmed violations: ${data.confirmed_violations}. View confirmed violations`}
        />
        <StatCard
          label="Cleared"
          value={data.cleared}
          tag="Audited"
          hint="Human dismissed findings"
          icon={CheckCircle2}
          tone="teal"
          to="/violations?status=cleared"
          ariaLabel={`Cleared findings: ${data.cleared}. View cleared findings`}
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
          to="/history?status=failed"
          ariaLabel={`Failed jobs: ${data.failed_jobs}. View failed jobs in detection history`}
        />
      </section>

      {/* SECTION 2 — Inspection Analytics */}
      <section className="space-y-4">
        <SectionHeading
          eyebrow="Section 02 · Operations"
          title="Inspection Analytics"
          description="7-day inspection volume by status and overall job outcome breakdown"
        />

        <div className="grid gap-4 xl:grid-cols-[1.4fr_1fr]">
          {/* Inspection Activity Trend (Area Chart) */}
          <div className="aegis-card min-w-0 p-4 hover:shadow-card-hover sm:p-5">
            <div className="flex flex-wrap items-start justify-between gap-2">
              <div>
                <h3 className="text-sm font-bold text-slate-900">Inspection Activity Trend</h3>
                <p className="mt-0.5 text-xs text-slate-500">
                  Daily completed, failed, and active inspections over the last 7 days
                </p>
              </div>
              <div className="flex flex-wrap items-center gap-1.5" role="group" aria-label="Toggle inspection activity series">
                {[
                  { key: "completed", label: "Completed", color: "#10b981" },
                  { key: "failed", label: "Failed", color: "#f43f5e" },
                  { key: "active", label: "Pending/Proc", color: "#38bdf8" },
                ].map((series) => {
                  const active = visibleJobSeries[series.key as keyof typeof visibleJobSeries];
                  return (
                    <button
                      key={series.key}
                      type="button"
                      aria-pressed={active}
                      onClick={() =>
                        setVisibleJobSeries((prev) => ({
                          ...prev,
                          [series.key]: !prev[series.key as keyof typeof visibleJobSeries],
                        }))
                      }
                      className={`aegis-focus-ring inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px] font-semibold transition-all duration-150 ${
                        active
                          ? "border-slate-300 bg-white text-slate-800 shadow-sm"
                          : "border-slate-200 bg-slate-50 text-slate-400"
                      }`}
                    >
                      <span
                        aria-hidden="true"
                        className="h-2 w-2 rounded-full"
                        style={{ backgroundColor: active ? series.color : "#cbd5e1" }}
                      />
                      <span>{series.label}</span>
                    </button>
                  );
                })}
              </div>
            </div>

            {inspectionActivity.every((row) => row.total === 0) ? (
              <div className="mt-4">
                <EmptyState
                  title="No jobs yet"
                  action={
                    <Link to="/analyze" className="aegis-btn-primary py-2 text-xs">
                      <ScanSearch className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>Analyze Media</span>
                    </Link>
                  }
                >
                  Upload an image or video on Analyze Media to populate this chart.
                </EmptyState>
              </div>
            ) : (
              <div className="mt-4 h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={inspectionActivity}>
                    <defs>
                      <linearGradient id="completedGrad" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="5%" stopColor="#10b981" stopOpacity={0.22} />
                        <stop offset="95%" stopColor="#10b981" stopOpacity={0.02} />
                      </linearGradient>
                      <linearGradient id="failedGrad" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="5%" stopColor="#f43f5e" stopOpacity={0.2} />
                        <stop offset="95%" stopColor="#f43f5e" stopOpacity={0.02} />
                      </linearGradient>
                    </defs>
                    <CartesianGrid stroke="#e2e8f0" strokeDasharray="3 3" vertical={false} />
                    <XAxis dataKey="label" stroke="#64748b" fontSize={11} tickLine={false} axisLine={false} />
                    <YAxis allowDecimals={false} stroke="#64748b" fontSize={11} tickLine={false} axisLine={false} />
                    <Tooltip content={<ChartTooltip />} />
                    {visibleJobSeries.completed ? (
                      <Area
                        type="monotone"
                        dataKey="completed"
                        name="Completed"
                        stroke="#10b981"
                        strokeWidth={2.5}
                        fill="url(#completedGrad)"
                        dot={{ r: 3.5, fill: "#10b981", stroke: "#ffffff", strokeWidth: 1.5 }}
                        activeDot={{ r: 5.5 }}
                        isAnimationActive={!reducedMotion}
                        animationDuration={450}
                      />
                    ) : null}
                    {visibleJobSeries.failed ? (
                      <Area
                        type="monotone"
                        dataKey="failed"
                        name="Failed"
                        stroke="#f43f5e"
                        strokeWidth={2}
                        fill="url(#failedGrad)"
                        dot={{ r: 3, fill: "#f43f5e", stroke: "#ffffff", strokeWidth: 1.5 }}
                        activeDot={{ r: 5 }}
                        isAnimationActive={!reducedMotion}
                        animationDuration={450}
                      />
                    ) : null}
                    {visibleJobSeries.active ? (
                      <Area
                        type="monotone"
                        dataKey="active"
                        name="Pending / Processing"
                        stroke="#38bdf8"
                        strokeWidth={2}
                        fillOpacity={0.08}
                        fill="#38bdf8"
                        dot={{ r: 3, fill: "#38bdf8", stroke: "#ffffff", strokeWidth: 1.5 }}
                        activeDot={{ r: 5 }}
                        isAnimationActive={!reducedMotion}
                        animationDuration={450}
                      />
                    ) : null}
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            )}
          </div>

          {/* Inspection Outcome Distribution (Donut Chart) */}
          <div className="aegis-card min-w-0 p-4 hover:shadow-card-hover sm:p-5">
            <div className="flex items-start justify-between gap-2">
              <div>
                <h3 className="text-sm font-bold text-slate-900">Inspection Outcome Distribution</h3>
                <p className="mt-0.5 text-xs text-slate-500">
                  {activeOutcomeRow
                    ? `${activeOutcomeRow.label}: ${activeOutcomeRow.count} (${
                        totalOutcomeCount > 0
                          ? Math.round((activeOutcomeRow.count / totalOutcomeCount) * 100)
                          : 0
                      }%)`
                    : "Click a slice or pill to filter History"}
                </p>
              </div>
              {selectedOutcome ? (
                <Link
                  to={`/history?status=${selectedOutcome}`}
                  className="aegis-focus-ring inline-flex items-center gap-1 rounded-lg bg-teal-50 px-2.5 py-1 text-[11px] font-semibold text-teal-800 hover:bg-teal-100"
                >
                  Open <ArrowRight className="h-3 w-3" aria-hidden="true" />
                </Link>
              ) : null}
            </div>

            {totalOutcomeCount === 0 ? (
              <div className="mt-4">
                <EmptyState title="No inspection outcomes yet">
                  Run an image or video analysis to track completion and failure rates.
                </EmptyState>
              </div>
            ) : (
              <div className="mt-3">
                <div className="h-52">
                  <ResponsiveContainer width="100%" height="100%">
                    <PieChart>
                      <Pie
                        data={inspectionOutcomes.filter((row) => row.count > 0)}
                        dataKey="count"
                        nameKey="label"
                        cx="50%"
                        cy="50%"
                        innerRadius={54}
                        outerRadius={80}
                        paddingAngle={4}
                        strokeWidth={2}
                        stroke="#ffffff"
                        isAnimationActive={!reducedMotion}
                        animationDuration={450}
                        onMouseEnter={(_, index) => {
                          const visible = inspectionOutcomes.filter((row) => row.count > 0);
                          if (visible[index]) setHoveredOutcome(visible[index].status);
                        }}
                        onMouseLeave={() => setHoveredOutcome(null)}
                        onClick={(entry: { status?: string }) => {
                          if (entry?.status) {
                            navigate(`/history?status=${encodeURIComponent(entry.status)}`);
                          }
                        }}
                      >
                        {inspectionOutcomes
                          .filter((row) => row.count > 0)
                          .map((row) => {
                            const dimmed = activeOutcome !== null && activeOutcome !== row.status;
                            return (
                              <Cell
                                key={row.status}
                                cursor="pointer"
                                fill={OUTCOME_COLORS[row.status] ?? "#94a3b8"}
                                fillOpacity={dimmed ? 0.3 : 1}
                              />
                            );
                          })}
                      </Pie>
                      <Tooltip content={<ChartTooltip total={totalOutcomeCount} />} />
                    </PieChart>
                  </ResponsiveContainer>
                </div>

                <div
                  className="mt-2 flex flex-wrap justify-center gap-1.5"
                  role="group"
                  aria-label="Inspection outcome legend"
                >
                  {inspectionOutcomes.map((row) => {
                    const isActive = selectedOutcome === row.status;
                    return (
                      <button
                        key={row.status}
                        type="button"
                        aria-pressed={isActive}
                        onMouseEnter={() => setHoveredOutcome(row.status)}
                        onMouseLeave={() => setHoveredOutcome(null)}
                        onClick={() =>
                          setSelectedOutcome((prev) => (prev === row.status ? null : row.status))
                        }
                        className={`aegis-focus-ring inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px] font-semibold transition-all duration-150 ${
                          isActive
                            ? "border-slate-400 bg-slate-100 text-slate-900 shadow-sm"
                            : "border-slate-200 bg-white text-slate-600 hover:border-slate-300 hover:bg-slate-50"
                        }`}
                      >
                        <span
                          aria-hidden="true"
                          className="h-2 w-2 rounded-full"
                          style={{ backgroundColor: OUTCOME_COLORS[row.status] }}
                        />
                        <span>{row.label}</span>
                        <span className="tabular-nums text-slate-500">({row.count})</span>
                      </button>
                    );
                  })}
                </div>
              </div>
            )}
          </div>
        </div>
      </section>

      {/* SECTION 3 — PPE & Rule Analytics */}
      <section className="space-y-4">
        <SectionHeading
          eyebrow="Section 03 · PPE Rules"
          title="PPE Rule Findings Analytics"
          description="Configured PPE safety rules, stored violation counts, and model class availability"
        />

        <div className="grid gap-4 xl:grid-cols-2">
          {/* PPE Rule Findings Breakdown (Stacked Horizontal Bar) */}
          <div className="aegis-card min-w-0 p-4 hover:shadow-card-hover sm:p-5">
            <div className="flex flex-wrap items-start justify-between gap-2">
              <div>
                <h3 className="text-sm font-bold text-slate-900">PPE Rule Findings Breakdown</h3>
                <p className="mt-0.5 text-xs text-slate-500">
                  All configured PPE rules by review outcome (stored triggers, not worker compliance %)
                </p>
              </div>
              <Link
                to="/violations"
                className="aegis-focus-ring inline-flex items-center gap-1 rounded-lg bg-slate-100 px-2.5 py-1 text-xs font-semibold text-teal-700 transition-colors hover:bg-teal-50"
              >
                Review <ArrowRight className="h-3 w-3" aria-hidden="true" />
              </Link>
            </div>

            <div
              className="mt-3 flex flex-wrap items-center gap-1.5"
              role="group"
              aria-label="Toggle PPE rule finding statuses"
            >
              {[
                { key: "potential_violation", label: "Potential", color: "#fb923c" },
                { key: "needs_review", label: "Needs review", color: "#facc15" },
                { key: "confirmed_violation", label: "Confirmed", color: "#fb7185" },
                { key: "cleared", label: "Cleared", color: "#34d399" },
              ].map((series) => {
                const active = visibleRuleSeries[series.key as keyof typeof visibleRuleSeries];
                return (
                  <button
                    key={series.key}
                    type="button"
                    aria-pressed={active}
                    onClick={() =>
                      setVisibleRuleSeries((prev) => ({
                        ...prev,
                        [series.key]: !prev[series.key as keyof typeof visibleRuleSeries],
                      }))
                    }
                    className={`aegis-focus-ring inline-flex items-center gap-1.5 rounded-full border px-2 py-0.5 text-[11px] font-semibold transition-all duration-150 ${
                      active
                        ? "border-slate-300 bg-white text-slate-800 shadow-sm"
                        : "border-slate-200 bg-slate-50 text-slate-400"
                    }`}
                  >
                    <span
                      aria-hidden="true"
                      className="h-2 w-2 rounded-full"
                      style={{ backgroundColor: active ? series.color : "#cbd5e1" }}
                    />
                    <span>{series.label}</span>
                  </button>
                );
              })}
            </div>

            {ruleFindings.length === 0 ? (
              <div className="mt-4">
                <EmptyState title="No PPE rules or findings yet">
                  Configured safety rules and rule evaluations will appear here.
                </EmptyState>
              </div>
            ) : (
              <div className="mt-3 max-h-[320px] overflow-y-auto pr-1">
                <div style={{ height: Math.max(256, ruleFindings.length * 52) }}>
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={ruleFindings} layout="vertical" margin={{ left: 4, right: 16 }}>
                      <CartesianGrid stroke="#e2e8f0" strokeDasharray="3 3" horizontal={false} />
                      <XAxis type="number" allowDecimals={false} stroke="#64748b" fontSize={11} tickLine={false} axisLine={false} />
                      <YAxis
                        type="category"
                        dataKey="shortLabel"
                        width={108}
                        stroke="#475569"
                        fontSize={11}
                        tickLine={false}
                        axisLine={false}
                      />
                      <Tooltip content={<ChartTooltip />} cursor={{ fill: "#f8fafc" }} />
                      {visibleRuleSeries.potential_violation ? (
                        <Bar
                          dataKey="potential_violation"
                          name="Potential"
                          stackId="findings"
                          fill="#fb923c"
                          isAnimationActive={!reducedMotion}
                          animationDuration={450}
                        />
                      ) : null}
                      {visibleRuleSeries.needs_review ? (
                        <Bar
                          dataKey="needs_review"
                          name="Needs review"
                          stackId="findings"
                          fill="#facc15"
                          isAnimationActive={!reducedMotion}
                          animationDuration={450}
                        />
                      ) : null}
                      {visibleRuleSeries.confirmed_violation ? (
                        <Bar
                          dataKey="confirmed_violation"
                          name="Confirmed"
                          stackId="findings"
                          fill="#fb7185"
                          isAnimationActive={!reducedMotion}
                          animationDuration={450}
                        />
                      ) : null}
                      {visibleRuleSeries.cleared ? (
                        <Bar
                          dataKey="cleared"
                          name="Cleared"
                          stackId="findings"
                          fill="#34d399"
                          radius={[0, 6, 6, 0]}
                          isAnimationActive={!reducedMotion}
                          animationDuration={450}
                        />
                      ) : null}
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>
            )}
          </div>

          {/* Violations by PPE category (All Configured Rules) */}
          <div className="aegis-card min-w-0 p-4 hover:shadow-card-hover sm:p-5">
            <div className="flex flex-wrap items-start justify-between gap-2">
              <div>
                <h3 className="text-sm font-bold text-slate-900">Violations by PPE category</h3>
                <p className="mt-0.5 text-xs text-slate-500">
                  Stored violation records across all configured PPE rules (0 indicates no recorded triggers)
                </p>
              </div>
              <Link
                to="/settings"
                className="aegis-focus-ring inline-flex items-center gap-1 rounded-lg bg-slate-100 px-2.5 py-1 text-xs font-semibold text-teal-700 transition-colors hover:bg-teal-50"
              >
                Rules <ArrowRight className="h-3 w-3" aria-hidden="true" />
              </Link>
            </div>

            {violationsByCategory.length === 0 ? (
              <div className="mt-4">
                <EmptyState title="No PPE categories configured">
                  Configure safety rules in Settings or process media to populate PPE categories.
                </EmptyState>
              </div>
            ) : (
              <div className="mt-4 h-72">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={violationsByCategory} margin={{ bottom: 8 }}>
                    <CartesianGrid stroke="#e2e8f0" strokeDasharray="3 3" vertical={false} />
                    <XAxis
                      dataKey="shortLabel"
                      interval={violationsByCategory.length > 6 ? "preserveStartEnd" : 0}
                      stroke="#64748b"
                      fontSize={11}
                      tickLine={false}
                      axisLine={false}
                    />
                    <YAxis allowDecimals={false} stroke="#64748b" fontSize={11} tickLine={false} axisLine={false} />
                    <Tooltip content={<ChartTooltip />} cursor={{ fill: "#f5f3ff" }} />
                    <Bar
                      dataKey="count"
                      name="Violation records"
                      fill="#8b5cf6"
                      radius={[8, 8, 0, 0]}
                      activeBar={{ fill: "#7c3aed", stroke: "#ddd6fe", strokeWidth: 2 }}
                      isAnimationActive={!reducedMotion}
                      animationDuration={450}
                    />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            )}
          </div>
        </div>

        {/* PPE Equipment Configuration & Model Coverage */}
        <div className="aegis-card p-4 sm:p-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h3 className="text-sm font-bold text-slate-900">
                PPE Equipment Configuration &amp; Model Coverage
              </h3>
              <p className="mt-0.5 text-xs text-slate-500">
                Distinguishes active rule findings, configured zero-finding rules, model-only classes, and unavailable equipment
              </p>
            </div>
            <Link
              to="/settings"
              className="aegis-focus-ring inline-flex items-center gap-1 rounded-lg bg-slate-100 px-2.5 py-1 text-xs font-semibold text-teal-700 transition-colors hover:bg-teal-50"
            >
              Configure rules &amp; model <ArrowRight className="h-3 w-3" aria-hidden="true" />
            </Link>
          </div>

          <div className="mt-4 grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-4">
            {ppeCoverage.map((item) => {
              const badgeStyle =
                item.state === "has_findings"
                  ? "border-emerald-200 bg-emerald-50/75 text-emerald-900"
                  : item.state === "configured_zero"
                    ? "border-sky-200 bg-sky-50/75 text-sky-900"
                    : item.state === "model_only"
                      ? "border-violet-200 bg-violet-50/75 text-violet-900"
                      : "border-slate-200 bg-slate-50/75 text-slate-700";

              const pillStyle =
                item.state === "has_findings"
                  ? "bg-emerald-100 text-emerald-800"
                  : item.state === "configured_zero"
                    ? "bg-sky-100 text-sky-800"
                    : item.state === "model_only"
                      ? "bg-violet-100 text-violet-800"
                      : "bg-slate-200/80 text-slate-600";

              const pillLabel =
                item.state === "has_findings"
                  ? `${item.findingsCount} findings`
                  : item.state === "configured_zero"
                    ? "Configured · 0"
                    : item.state === "model_only"
                      ? "Model class only"
                      : "Unavailable";

              return (
                <div
                  key={item.key}
                  className={`rounded-xl border p-3 transition-colors ${badgeStyle}`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-bold">{item.label}</span>
                    <span
                      className={`shrink-0 rounded-full px-2 py-0.5 text-[10px] font-bold ${pillStyle}`}
                    >
                      {pillLabel}
                    </span>
                  </div>
                  <p className="mt-1.5 text-[11px] leading-relaxed opacity-85">{item.detail}</p>
                </div>
              );
            })}
          </div>
        </div>
      </section>

      {/* SECTION 4 — Safety Analytics */}
      <section className="space-y-4">
        <SectionHeading
          eyebrow="Section 04 · Risk & Trends"
          title="Safety Analytics"
          description="Violation review distribution, 7-day status trends, and incident severity metrics"
        />

        <div className="grid gap-4 xl:grid-cols-2">
          {/* Violation Status Breakdown (Preserved Donut with Click-to-Filter) */}
          <div className="aegis-card min-w-0 p-4 hover:shadow-card-hover sm:p-5">
            <div className="flex items-start justify-between gap-2">
              <div>
                <h3 className="text-sm font-bold text-slate-900">Violation status breakdown</h3>
                <p className="mt-0.5 text-xs text-slate-500">
                  {activeStatusRow
                    ? `${activeStatusRow.status.replaceAll("_", " ")}: ${activeStatusRow.count} (${
                        totalStatusCount > 0
                          ? Math.round((activeStatusRow.count / totalStatusCount) * 100)
                          : 0
                      }%)`
                    : "Click a slice or pill to inspect and filter Violations"}
                </p>
              </div>
              {selectedStatus ? (
                <Link
                  to={`/violations?status=${encodeURIComponent(selectedStatus)}`}
                  className="aegis-focus-ring inline-flex items-center gap-1 rounded-lg bg-teal-50 px-2.5 py-1 text-[11px] font-semibold text-teal-800 hover:bg-teal-100"
                >
                  View <ArrowRight className="h-3 w-3" aria-hidden="true" />
                </Link>
              ) : null}
            </div>

            {data.violations_by_status.length === 0 ||
            data.violations_by_status.every((row) => row.count === 0) ? (
              <div className="mt-4">
                <EmptyState title="No violation data yet">
                  Process an image or video to populate this chart.
                </EmptyState>
              </div>
            ) : (
              <div className="mt-3">
                <div className="h-52">
                  <ResponsiveContainer width="100%" height="100%">
                    <PieChart>
                      <Pie
                        data={data.violations_by_status}
                        dataKey="count"
                        nameKey="status"
                        cx="50%"
                        cy="50%"
                        innerRadius={54}
                        outerRadius={80}
                        paddingAngle={4}
                        strokeWidth={2}
                        stroke="#ffffff"
                        isAnimationActive={!reducedMotion}
                        animationDuration={450}
                        onMouseEnter={(_, index) => {
                          const row = data.violations_by_status[index];
                          if (row) setHoveredStatus(row.status);
                        }}
                        onMouseLeave={() => setHoveredStatus(null)}
                        onClick={(entry: { status?: string }) => {
                          if (entry?.status) {
                            navigate(`/violations?status=${encodeURIComponent(entry.status)}`);
                          }
                        }}
                      >
                        {data.violations_by_status.map((row) => {
                          const dimmed = activeStatus !== null && activeStatus !== row.status;
                          return (
                            <Cell
                              key={row.status}
                              cursor="pointer"
                              fill={STATUS_COLORS[row.status.toLowerCase()] ?? "#94a3b8"}
                              fillOpacity={dimmed ? 0.3 : 1}
                            />
                          );
                        })}
                      </Pie>
                      <Tooltip content={<ChartTooltip total={totalStatusCount} />} />
                    </PieChart>
                  </ResponsiveContainer>
                </div>

                <div
                  className="mt-2 flex flex-wrap justify-center gap-1.5"
                  role="group"
                  aria-label="Violation status legend"
                >
                  {data.violations_by_status.map((row) => {
                    const isActive = selectedStatus === row.status;
                    const color = STATUS_COLORS[row.status.toLowerCase()] ?? "#94a3b8";
                    return (
                      <button
                        key={row.status}
                        type="button"
                        aria-pressed={isActive}
                        onMouseEnter={() => setHoveredStatus(row.status)}
                        onMouseLeave={() => setHoveredStatus(null)}
                        onClick={() =>
                          setSelectedStatus((prev) => (prev === row.status ? null : row.status))
                        }
                        className={`aegis-focus-ring inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px] font-semibold capitalize transition-all duration-150 ${
                          isActive
                            ? "border-slate-400 bg-slate-100 text-slate-900 shadow-sm"
                            : "border-slate-200 bg-white text-slate-600 hover:border-slate-300 hover:bg-slate-50"
                        }`}
                      >
                        <span
                          aria-hidden="true"
                          className="h-2 w-2 rounded-full"
                          style={{ backgroundColor: color }}
                        />
                        <span>{row.status.replaceAll("_", " ")}</span>
                        <span className="tabular-nums text-slate-500">({row.count})</span>
                      </button>
                    );
                  })}
                </div>
              </div>
            )}
          </div>

          {/* Violation Trend Analysis (Multi-Series Line Chart) */}
          <div className="aegis-card min-w-0 p-4 hover:shadow-card-hover sm:p-5">
            <div className="flex flex-wrap items-start justify-between gap-2">
              <div>
                <h3 className="text-sm font-bold text-slate-900">Violation Trend Analysis</h3>
                <p className="mt-0.5 text-xs text-slate-500">
                  7-day violation creation split by review status
                </p>
              </div>
              <div className="flex flex-wrap items-center gap-1.5" role="group" aria-label="Toggle violation trend series">
                {[
                  { key: "potential_violation", label: "Potential", color: "#fb923c" },
                  { key: "confirmed_violation", label: "Confirmed", color: "#fb7185" },
                  { key: "cleared", label: "Cleared", color: "#34d399" },
                  { key: "needs_review", label: "Review", color: "#facc15" },
                ].map((series) => {
                  const active =
                    visibleViolationSeries[series.key as keyof typeof visibleViolationSeries];
                  return (
                    <button
                      key={series.key}
                      type="button"
                      aria-pressed={active}
                      onClick={() =>
                        setVisibleViolationSeries((prev) => ({
                          ...prev,
                          [series.key]:
                            !prev[series.key as keyof typeof visibleViolationSeries],
                        }))
                      }
                      className={`aegis-focus-ring inline-flex items-center gap-1.5 rounded-full border px-2 py-0.5 text-[11px] font-semibold transition-all duration-150 ${
                        active
                          ? "border-slate-300 bg-white text-slate-800 shadow-sm"
                          : "border-slate-200 bg-slate-50 text-slate-400"
                      }`}
                    >
                      <span
                        aria-hidden="true"
                        className="h-2 w-2 rounded-full"
                        style={{ backgroundColor: active ? series.color : "#cbd5e1" }}
                      />
                      <span>{series.label}</span>
                    </button>
                  );
                })}
              </div>
            </div>

            {violationTrend.every((row) => row.total === 0) ? (
              <div className="mt-4">
                <EmptyState title="No violation trends yet">
                  Daily violation trends will populate once rules fire on stored media.
                </EmptyState>
              </div>
            ) : (
              <div className="mt-4 h-60">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={violationTrend}>
                    <CartesianGrid stroke="#e2e8f0" strokeDasharray="3 3" vertical={false} />
                    <XAxis dataKey="label" stroke="#64748b" fontSize={11} tickLine={false} axisLine={false} />
                    <YAxis allowDecimals={false} stroke="#64748b" fontSize={11} tickLine={false} axisLine={false} />
                    <Tooltip content={<ChartTooltip />} />
                    {visibleViolationSeries.potential_violation ? (
                      <Line
                        type="monotone"
                        dataKey="potential_violation"
                        name="Potential"
                        stroke="#fb923c"
                        strokeWidth={2.5}
                        dot={{ r: 3.5, fill: "#fb923c", stroke: "#ffffff", strokeWidth: 1.5 }}
                        activeDot={{ r: 5.5 }}
                        isAnimationActive={!reducedMotion}
                        animationDuration={450}
                      />
                    ) : null}
                    {visibleViolationSeries.confirmed_violation ? (
                      <Line
                        type="monotone"
                        dataKey="confirmed_violation"
                        name="Confirmed"
                        stroke="#fb7185"
                        strokeWidth={2.5}
                        dot={{ r: 3.5, fill: "#fb7185", stroke: "#ffffff", strokeWidth: 1.5 }}
                        activeDot={{ r: 5.5 }}
                        isAnimationActive={!reducedMotion}
                        animationDuration={450}
                      />
                    ) : null}
                    {visibleViolationSeries.cleared ? (
                      <Line
                        type="monotone"
                        dataKey="cleared"
                        name="Cleared"
                        stroke="#34d399"
                        strokeWidth={2}
                        dot={{ r: 3, fill: "#34d399", stroke: "#ffffff", strokeWidth: 1.5 }}
                        activeDot={{ r: 5 }}
                        isAnimationActive={!reducedMotion}
                        animationDuration={450}
                      />
                    ) : null}
                    {visibleViolationSeries.needs_review ? (
                      <Line
                        type="monotone"
                        dataKey="needs_review"
                        name="Needs review"
                        stroke="#facc15"
                        strokeWidth={2}
                        dot={{ r: 3, fill: "#facc15", stroke: "#ffffff", strokeWidth: 1.5 }}
                        activeDot={{ r: 5 }}
                        isAnimationActive={!reducedMotion}
                        animationDuration={450}
                      />
                    ) : null}
                  </LineChart>
                </ResponsiveContainer>
              </div>
            )}
          </div>
        </div>

        {/* Incident Severity Distribution (Stored SafetyIncident.severity) */}
        <div className="aegis-card min-w-0 p-4 hover:shadow-card-hover sm:p-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h3 className="text-sm font-bold text-slate-900">Incident Severity Analysis</h3>
              <p className="mt-0.5 text-xs text-slate-500">
                Severity distribution from stored Safety Incidents (individual Violation rows do not store severity)
              </p>
            </div>
            <Link
              to="/agent"
              className="aegis-focus-ring inline-flex items-center gap-1 rounded-lg bg-slate-100 px-2.5 py-1 text-xs font-semibold text-teal-700 transition-colors hover:bg-teal-50"
            >
              Manage incidents <ArrowRight className="h-3 w-3" aria-hidden="true" />
            </Link>
          </div>

          {severityRows.length === 0 ? (
            <div className="mt-4">
              <EmptyState title="No logged incidents yet">
                Safety incidents generated via VisionDesk Agent will populate severity analytics here.
              </EmptyState>
            </div>
          ) : (
            <div className="mt-4 h-56">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={severityRows}>
                  <CartesianGrid stroke="#e2e8f0" strokeDasharray="3 3" vertical={false} />
                  <XAxis dataKey="label" stroke="#64748b" fontSize={11} tickLine={false} axisLine={false} />
                  <YAxis allowDecimals={false} stroke="#64748b" fontSize={11} tickLine={false} axisLine={false} />
                  <Tooltip content={<ChartTooltip />} cursor={{ fill: "#f8fafc" }} />
                  <Bar
                    dataKey="count"
                    name="Incidents"
                    radius={[8, 8, 0, 0]}
                    isAnimationActive={!reducedMotion}
                    animationDuration={450}
                  >
                    {severityRows.map((entry) => (
                      <Cell
                        key={entry.severity}
                        fill={SEVERITY_COLORS[entry.severity.toLowerCase()] ?? "#94a3b8"}
                      />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>

        {/* Document Intelligence */}
        {data.document_intelligence && (
          <section className="rounded-2xl border border-violet-200/80 bg-gradient-to-br from-violet-50/70 via-white to-sky-50/60 p-4 shadow-card transition-shadow duration-200 hover:shadow-card-hover sm:p-5">
            <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
              <div>
                <div className="flex items-center gap-2">
                  <span className="flex h-7 w-7 items-center justify-center rounded-lg bg-violet-100 text-violet-700">
                    <Sparkles className="h-4 w-4" aria-hidden="true" />
                  </span>
                  <h3 className="text-sm font-bold text-slate-900">
                    Document Intelligence & Knowledge Engine
                  </h3>
                </div>
                <p className="mt-1 text-xs text-slate-600">
                  Ground-truth safety manuals, OSHA standards, and vectorized rules powering AI compliance.
                </p>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <Link to="/documents" className="aegis-btn-secondary py-1.5 text-xs">
                  <FileText className="h-3.5 w-3.5 text-sky-600" aria-hidden="true" />
                  <span>Documents ({data.document_intelligence.total_documents})</span>
                </Link>
                <Link
                  to="/knowledge"
                  className="aegis-focus-ring inline-flex items-center gap-1.5 rounded-xl bg-violet-600 px-3.5 py-1.5 text-xs font-semibold text-white shadow-sm shadow-violet-600/20 transition-all duration-150 hover:bg-violet-700 active:scale-[0.98]"
                >
                  <BookOpen className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Knowledge Base</span>
                </Link>
              </div>
            </div>

            <div className="mt-4 grid grid-cols-1 gap-3 min-[420px]:grid-cols-2 sm:grid-cols-4">
              <div className="rounded-xl border border-sky-200/80 bg-sky-50/70 p-3.5 transition-transform duration-200 hover:-translate-y-0.5">
                <p className="text-[11px] font-semibold text-sky-800">Indexed Documents</p>
                <p className="mt-1 text-2xl font-bold tabular-nums text-slate-900">
                  {data.document_intelligence.processed_documents}
                </p>
                <p className="mt-0.5 text-[11px] text-slate-600">
                  {data.document_intelligence.total_documents} total in repository
                </p>
              </div>
              <div className="rounded-xl border border-violet-200/80 bg-violet-50/70 p-3.5 transition-transform duration-200 hover:-translate-y-0.5">
                <p className="text-[11px] font-semibold text-violet-800">Extracted Rules</p>
                <p className="mt-1 text-2xl font-bold tabular-nums text-violet-900">
                  {data.document_intelligence.extracted_safety_rules}
                </p>
                <p className="mt-0.5 text-[11px] text-violet-700">Verified policy rules</p>
              </div>
              <div className="rounded-xl border border-orange-200/80 bg-orange-50/70 p-3.5 transition-transform duration-200 hover:-translate-y-0.5">
                <p className="text-[11px] font-semibold text-orange-800">Cataloged Hazards</p>
                <p className="mt-1 text-2xl font-bold tabular-nums text-orange-900">
                  {data.document_intelligence.extracted_hazards}
                </p>
                <p className="mt-0.5 text-[11px] text-orange-700">Workplace risk factors</p>
              </div>
              <div className="rounded-xl border border-emerald-200/80 bg-emerald-50/70 p-3.5 transition-transform duration-200 hover:-translate-y-0.5">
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
          <section className="aegis-card p-4 sm:p-5">
            <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
              <div>
                <h3 className="text-sm font-bold text-slate-900">Incident Management</h3>
                <p className="mt-0.5 text-xs text-slate-500">
                  Incident approvals, severity distribution, and supervisor notification outcomes
                </p>
              </div>
              <Link
                to="/agent"
                className="aegis-focus-ring inline-flex items-center gap-1 rounded-lg bg-slate-100 px-2.5 py-1 text-xs font-semibold text-teal-700 transition-colors duration-150 hover:bg-teal-50"
              >
                Open VisionDesk <ArrowRight className="h-3 w-3" aria-hidden="true" />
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
                  <h4 className="text-xs font-bold uppercase tracking-wider text-slate-700">
                    {group.title}
                  </h4>

                  <div className="mt-3 space-y-2">
                    {group.items.length === 0 ? (
                      <p className="text-xs text-slate-500">No data available</p>
                    ) : (
                      group.items.map((item) => (
                        <div
                          key={`${group.title}-${String(item[group.name as keyof typeof item])}`}
                          className="flex items-center justify-between gap-3 rounded-lg bg-white px-2.5 py-1.5 text-xs ring-1 ring-slate-200/70 transition-colors hover:ring-slate-300"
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
      </section>

      {/* SECTION 5 — Recent Activity & Queues */}
      <section className="space-y-4">
        <SectionHeading
          eyebrow="Section 05 · Activity"
          title="Recent Safety Activity & Queues"
          description="Chronological audit trail of inspections, findings, and processed documents"
        />

        <SafetyActivityTimeline events={activityFeed} />

        <div className="grid gap-4 lg:grid-cols-2">
          <div className="aegis-card min-w-0 p-4 sm:p-5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h3 className="text-sm font-bold text-slate-900">Recent detections</h3>
                <p className="mt-0.5 text-xs text-slate-500">Latest processed media files</p>
              </div>
              <Link
                to="/history"
                className="aegis-focus-ring inline-flex items-center gap-1 rounded-lg bg-slate-100 px-2.5 py-1 text-xs font-semibold text-teal-700 transition-colors duration-150 hover:bg-teal-50"
              >
                View history <ArrowRight className="h-3 w-3" aria-hidden="true" />
              </Link>
            </div>
            {data.recent_jobs.length === 0 ? (
              <div className="mt-4">
                <EmptyState
                  title="No analysis jobs stored yet"
                  action={
                    <Link to="/analyze" className="aegis-btn-secondary py-2 text-xs">
                      <ScanSearch className="h-3.5 w-3.5 text-teal-600" aria-hidden="true" />
                      <span>Start first inspection</span>
                    </Link>
                  }
                >
                  Upload your first image or video to inspect detections here.
                </EmptyState>
              </div>
            ) : (
              <ul className="mt-4 space-y-2.5">
                {data.recent_jobs.map((job) => (
                  <li key={job.id}>
                    <Link
                      to={`/history/${job.id}`}
                      className="aegis-focus-ring group block rounded-xl border border-slate-200/70 bg-slate-50/70 px-3.5 py-3 transition-all duration-150 hover:-translate-y-0.5 hover:border-teal-200 hover:bg-teal-50/40 hover:shadow-sm"
                    >
                      <div className="flex items-center justify-between gap-3">
                        <p className="truncate text-sm font-semibold text-slate-900 transition-colors group-hover:text-teal-800">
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

          <div className="aegis-card min-w-0 p-4 sm:p-5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h3 className="text-sm font-bold text-slate-900">Violation feed</h3>
                <p className="mt-0.5 text-xs text-slate-500">Most recent rule evaluations</p>
              </div>
              <Link
                to="/violations"
                className="aegis-focus-ring inline-flex items-center gap-1 rounded-lg bg-slate-100 px-2.5 py-1 text-xs font-semibold text-teal-700 transition-colors duration-150 hover:bg-teal-50"
              >
                Review queue <ArrowRight className="h-3 w-3" aria-hidden="true" />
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
                    className="rounded-xl border border-slate-200/70 bg-slate-50/70 px-3.5 py-3 transition-colors duration-150 hover:border-slate-300/80 hover:bg-white"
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
        </div>

        {/* Safety Analysis Workflow */}
        <div className="aegis-card p-4 sm:p-5">
          <h3 className="text-sm font-bold text-slate-900">Safety analysis workflow</h3>
          <p className="mt-0.5 text-xs text-slate-500">How Aegis Sight processes an inspection</p>

          <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-5">
            {workflowSteps.map((step, index) => (
              <div
                key={step.number}
                className={`relative flex flex-col justify-between rounded-xl border p-4 transition-all duration-200 hover:-translate-y-0.5 hover:shadow-sm ${step.tone}`}
              >
                <div>
                  <span
                    className={`inline-flex rounded-md px-2 py-0.5 text-[10px] font-bold tracking-wider ${step.badge}`}
                  >
                    STEP {step.number}
                  </span>
                  <h4 className="mt-2.5 text-sm font-bold text-slate-900">{step.title}</h4>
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
        </div>
      </section>
    </div>
  );
}
