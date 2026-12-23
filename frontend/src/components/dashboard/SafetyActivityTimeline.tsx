import { ArrowUpRight, Clock, FileText, ScanLine, ShieldAlert } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import type { SafetyActivityEvent } from "../../utils/dashboardAnalytics";
import { EmptyState } from "../EmptyState";
import { StatusBadge } from "../StatusBadge";

const KIND_STYLES: Record<
  SafetyActivityEvent["kind"],
  { iconBox: string; Icon: typeof ScanLine; label: string }
> = {
  job: {
    iconBox: "bg-sky-50 text-sky-700 ring-1 ring-sky-200/80",
    Icon: ScanLine,
    label: "Inspection",
  },
  violation: {
    iconBox: "bg-orange-50 text-orange-700 ring-1 ring-orange-200/80",
    Icon: ShieldAlert,
    label: "Finding",
  },
  document: {
    iconBox: "bg-violet-50 text-violet-700 ring-1 ring-violet-200/80",
    Icon: FileText,
    label: "Document",
  },
};

export function SafetyActivityTimeline({ events }: { events: SafetyActivityEvent[] }) {
  const [filter, setFilter] = useState<"all" | SafetyActivityEvent["kind"]>("all");

  const visibleEvents =
    filter === "all" ? events : events.filter((event) => event.kind === filter);

  return (
    <div className="aegis-card min-w-0 p-4 sm:p-5">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex items-center gap-2.5">
          <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-teal-50 text-teal-700 ring-1 ring-teal-200/70">
            <Clock className="h-4 w-4" aria-hidden="true" />
          </span>
          <div>
            <h2 className="text-sm font-bold text-slate-900">Recent Safety Activity</h2>
            <p className="mt-0.5 text-xs text-slate-500">
              Unified chronological feed of inspections, rule evaluations, and indexed documents
            </p>
          </div>
        </div>

        <div
          role="group"
          aria-label="Filter activity timeline"
          className="inline-flex flex-wrap items-center gap-1 rounded-xl border border-slate-200 bg-slate-50/70 p-1"
        >
          {[
            { key: "all", label: "All" },
            { key: "job", label: "Inspections" },
            { key: "violation", label: "Findings" },
            { key: "document", label: "Documents" },
          ].map((tab) => {
            const active = filter === tab.key;
            return (
              <button
                key={tab.key}
                type="button"
                aria-pressed={active}
                onClick={() => setFilter(tab.key as typeof filter)}
                className={`aegis-focus-ring rounded-lg px-2.5 py-1 text-[11px] font-semibold transition-all duration-150 ${
                  active
                    ? "bg-white text-teal-800 shadow-sm ring-1 ring-slate-200"
                    : "text-slate-600 hover:text-slate-900"
                }`}
              >
                {tab.label}
              </button>
            );
          })}
        </div>
      </div>

      {visibleEvents.length === 0 ? (
        <div className="mt-4">
          <EmptyState title="No recent safety activity">
            {filter === "all"
              ? "Run an inspection or upload a safety document to populate the timeline."
              : "No recent events recorded in this activity category."}
          </EmptyState>
        </div>
      ) : (
        <ol className="mt-4 space-y-2.5">
          {visibleEvents.map((item) => {
            const style = KIND_STYLES[item.kind];
            const Icon = style.Icon;
            return (
              <li key={item.id}>
                <Link
                  to={item.to}
                  className="aegis-focus-ring group flex flex-col gap-2.5 rounded-xl border border-slate-200/75 bg-slate-50/60 p-3.5 transition-all duration-150 hover:border-teal-200 hover:bg-teal-50/35 sm:flex-row sm:items-center sm:justify-between"
                >
                  <div className="flex min-w-0 items-start gap-3">
                    <span
                      className={`mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-xl transition-transform duration-150 group-hover:scale-105 ${style.iconBox}`}
                    >
                      <Icon className="h-4 w-4" aria-hidden="true" />
                    </span>
                    <div className="min-w-0">
                      <p className="truncate text-xs font-semibold text-slate-900 group-hover:text-teal-800 sm:text-sm">
                        {item.title}
                      </p>
                      <p className="mt-0.5 truncate text-xs text-slate-500">
                        {item.detail} · {new Date(item.timestamp).toLocaleString()}
                      </p>
                    </div>
                  </div>

                  <div className="flex shrink-0 items-center justify-between gap-2 pl-11 sm:justify-end sm:pl-0">
                    <StatusBadge value={item.status} />
                    <ArrowUpRight
                      aria-hidden="true"
                      className="h-3.5 w-3.5 text-slate-400 transition-transform duration-150 group-hover:translate-x-0.5 group-hover:-translate-y-0.5 group-hover:text-teal-700"
                    />
                  </div>
                </Link>
              </li>
            );
          })}
        </ol>
      )}
    </div>
  );
}
