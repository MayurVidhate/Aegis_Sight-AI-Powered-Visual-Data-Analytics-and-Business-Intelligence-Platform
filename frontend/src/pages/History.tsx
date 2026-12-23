import { useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { ExternalLink, Filter, ScanSearch, X } from "lucide-react";
import { api } from "../api";
import { EmptyState, ErrorBanner } from "../components/EmptyState";
import { PageHeader } from "../components/PageHeader";
import { TableSkeleton } from "../components/Skeleton";
import { StatusBadge } from "../components/StatusBadge";
import type { JobSummary } from "../types";

const VALID_JOB_STATUSES = new Set(["completed", "failed", "processing", "pending"]);
const VALID_MEDIA_TYPES = new Set(["image", "video"]);

export function HistoryPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const rawStatus = searchParams.get("status") ?? "";
  const rawMedia = searchParams.get("media_type") ?? "";
  const status = VALID_JOB_STATUSES.has(rawStatus) ? rawStatus : "";
  const media = VALID_MEDIA_TYPES.has(rawMedia) ? rawMedia : "";

  const [jobs, setJobs] = useState<JobSummary[]>([]);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  const updateFilter = (key: "status" | "media_type", value: string) => {
    const next = new URLSearchParams(searchParams);
    if (value) {
      next.set(key, value);
    } else {
      next.delete(key);
    }
    setSearchParams(next, { replace: true });
  };

  const clearFilters = () => {
    setSearchParams({}, { replace: true });
  };

  useEffect(() => {
    setLoading(true);
    setError("");
    api
      .jobs({ status: status || undefined, media_type: media || undefined })
      .then(setJobs)
      .catch((err: Error) => setError(err.message))
      .finally(() => setLoading(false));
  }, [status, media]);

  const filtered = useMemo(() => jobs, [jobs]);

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Archive"
        title="Detection History"
        description="Browse completed, active, and failed visual inspection jobs across images and videos."
        actions={
          <div className="flex w-full flex-wrap items-center gap-2 sm:w-auto sm:gap-2.5">
            <span className="hidden items-center gap-1.5 text-xs font-medium text-slate-500 sm:inline-flex">
              <Filter className="h-3.5 w-3.5" /> Filters:
            </span>
            <select
              value={status}
              onChange={(e) => updateFilter("status", e.target.value)}
              className="aegis-select min-w-[130px] flex-1 sm:flex-none"
              aria-label="Filter by job status"
            >
              <option value="">All statuses</option>
              <option value="completed">Completed</option>
              <option value="failed">Failed</option>
              <option value="processing">Processing</option>
              <option value="pending">Pending</option>
            </select>
            <select
              value={media}
              onChange={(e) => updateFilter("media_type", e.target.value)}
              className="aegis-select min-w-[120px] flex-1 sm:flex-none"
              aria-label="Filter by media type"
            >
              <option value="">All media</option>
              <option value="image">Images</option>
              <option value="video">Videos</option>
            </select>
            {(status || media) && (
              <button
                type="button"
                onClick={clearFilters}
                aria-label="Clear history filters"
                className="aegis-btn-secondary py-2 text-xs"
              >
                <X className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Clear</span>
              </button>
            )}
          </div>
        }
      />

      {error ? <ErrorBanner message={error} /> : null}
      {loading ? (
        <TableSkeleton rows={6} columns={7} />
      ) : filtered.length === 0 ? (
        <EmptyState
          title="No jobs match these filters"
          action={
            status || media ? (
              <button type="button" onClick={clearFilters} className="aegis-btn-secondary py-2 text-xs">
                <X className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Clear filters</span>
              </button>
            ) : (
              <Link to="/analyze" className="aegis-btn-primary py-2 text-xs">
                <ScanSearch className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Analyze Media</span>
              </Link>
            )
          }
        >
          {status || media
            ? "Try broadening or clearing your active status and media filters."
            : "Run an analysis on Analyze Media to create history records."}
        </EmptyState>
      ) : (
        <div className="aegis-card aegis-page-enter overflow-hidden">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200/80 bg-slate-50/60 px-4 py-2.5 text-xs text-slate-600 sm:px-5">
            <span>
              Showing <strong className="font-semibold tabular-nums text-slate-900">{filtered.length}</strong>{" "}
              inspection job{filtered.length === 1 ? "" : "s"}
            </span>
            {(status || media) && (
              <span className="rounded-full bg-teal-50 px-2.5 py-0.5 text-[11px] font-semibold text-teal-800">
                Filtered view
              </span>
            )}
          </div>

          {/* Mobile Card Layout */}
          <div className="divide-y divide-slate-200/80 md:hidden">
            {filtered.map((job) => (
              <div key={job.id} className="space-y-2.5 p-4">
                <div className="flex items-start justify-between gap-2">
                  <Link
                    to={`/history/${job.id}`}
                    className="aegis-focus-ring inline-flex min-w-0 items-center gap-1.5 rounded-md font-semibold text-teal-700 hover:underline"
                  >
                    <span className="truncate">{job.original_filename}</span>
                    <ExternalLink className="h-3.5 w-3.5 shrink-0 opacity-60" aria-hidden="true" />
                  </Link>
                  <div className="shrink-0">
                    <StatusBadge value={job.status} />
                  </div>
                </div>

                <div className="flex flex-wrap items-center gap-2 text-xs text-slate-500">
                  <StatusBadge value={job.media_type} />
                  <span>{new Date(job.created_at).toLocaleString()}</span>
                </div>

                {job.error_message ? (
                  <p className="text-xs text-rose-700">{job.error_message}</p>
                ) : null}

                <div className="grid grid-cols-4 gap-2 pt-1 text-center text-[11px]">
                  <div className="rounded-lg bg-slate-50 px-2 py-1.5">
                    <p className="text-slate-500">Boxes</p>
                    <p className="font-bold tabular-nums text-slate-900">{job.detection_count}</p>
                  </div>
                  <div className="rounded-lg bg-orange-50 px-2 py-1.5">
                    <p className="text-orange-700">Potential</p>
                    <p className="font-bold tabular-nums text-orange-800">{job.potential_count}</p>
                  </div>
                  <div className="rounded-lg bg-amber-50 px-2 py-1.5">
                    <p className="text-amber-800">Review</p>
                    <p className="font-bold tabular-nums text-amber-900">{job.needs_review_count}</p>
                  </div>
                  <div className="rounded-lg bg-rose-50 px-2 py-1.5">
                    <p className="text-rose-700">Conf.</p>
                    <p className="font-bold tabular-nums text-rose-800">{job.confirmed_count}</p>
                  </div>
                </div>
              </div>
            ))}
          </div>

          {/* Tablet & Desktop Table Layout */}
          <div className="hidden overflow-x-auto md:block">
            <table className="min-w-full text-left text-sm">
              <thead className="border-b border-slate-200 bg-slate-50/90 text-[11px] font-bold uppercase tracking-wider text-slate-600">
                <tr>
                  <th className="px-5 py-3.5">File</th>
                  <th className="px-4 py-3.5">When</th>
                  <th className="px-4 py-3.5">Status</th>
                  <th className="px-4 py-3.5">Boxes</th>
                  <th className="px-4 py-3.5">Potential</th>
                  <th className="px-4 py-3.5">Review</th>
                  <th className="px-5 py-3.5">Confirmed</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200/70">
                {filtered.map((job) => (
                  <tr
                    key={job.id}
                    className="transition-colors duration-150 hover:bg-teal-50/40 focus-within:bg-teal-50/30"
                  >
                    <td className="px-5 py-3.5">
                      <Link
                        to={`/history/${job.id}`}
                        className="aegis-focus-ring inline-flex items-center gap-1.5 rounded-md font-semibold text-teal-700 transition-colors hover:text-teal-900 hover:underline"
                      >
                        <span className="max-w-[240px] truncate">{job.original_filename}</span>
                        <ExternalLink className="h-3.5 w-3.5 shrink-0 opacity-60" aria-hidden="true" />
                      </Link>
                      <div className="mt-1.5">
                        <StatusBadge value={job.media_type} />
                      </div>
                    </td>
                    <td className="whitespace-nowrap px-4 py-3.5 text-xs text-slate-600">
                      {new Date(job.created_at).toLocaleString()}
                    </td>
                    <td className="px-4 py-3.5">
                      <StatusBadge value={job.status} />
                      {job.error_message ? (
                        <p className="mt-1.5 max-w-xs text-xs text-rose-700">{job.error_message}</p>
                      ) : null}
                    </td>
                    <td className="px-4 py-3.5 font-semibold tabular-nums text-slate-800">
                      {job.detection_count}
                    </td>
                    <td className="px-4 py-3.5">
                      <span className="inline-flex min-w-[2rem] justify-center rounded-lg bg-orange-50 px-2 py-0.5 text-xs font-bold tabular-nums text-orange-700">
                        {job.potential_count}
                      </span>
                    </td>
                    <td className="px-4 py-3.5">
                      <span className="inline-flex min-w-[2rem] justify-center rounded-lg bg-amber-50 px-2 py-0.5 text-xs font-bold tabular-nums text-amber-800">
                        {job.needs_review_count}
                      </span>
                    </td>
                    <td className="px-5 py-3.5">
                      <span className="inline-flex min-w-[2rem] justify-center rounded-lg bg-rose-50 px-2 py-0.5 text-xs font-bold tabular-nums text-rose-700">
                        {job.confirmed_count}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
