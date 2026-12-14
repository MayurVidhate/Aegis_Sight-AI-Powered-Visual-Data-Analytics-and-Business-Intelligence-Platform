import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { ExternalLink, Filter } from "lucide-react";
import { api } from "../api";
import { EmptyState, ErrorBanner, LoadingBlock } from "../components/EmptyState";
import { PageHeader } from "../components/PageHeader";
import { StatusBadge } from "../components/StatusBadge";
import type { JobSummary } from "../types";

export function HistoryPage() {
  const [jobs, setJobs] = useState<JobSummary[]>([]);
  const [status, setStatus] = useState("");
  const [media, setMedia] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setLoading(true);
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
          <div className="flex flex-wrap items-center gap-2.5">
            <span className="hidden items-center gap-1.5 text-xs font-medium text-slate-500 sm:inline-flex">
              <Filter className="h-3.5 w-3.5" /> Filters:
            </span>
            <select
              value={status}
              onChange={(e) => setStatus(e.target.value)}
              className="aegis-select"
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
              onChange={(e) => setMedia(e.target.value)}
              className="aegis-select"
              aria-label="Filter by media type"
            >
              <option value="">All media</option>
              <option value="image">Images</option>
              <option value="video">Videos</option>
            </select>
          </div>
        }
      />

      {error ? <ErrorBanner message={error} /> : null}
      {loading ? (
        <LoadingBlock label="Loading inspection history..." />
      ) : filtered.length === 0 ? (
        <EmptyState title="No jobs match these filters">
          Run an analysis on Analyze Media to create history records.
        </EmptyState>
      ) : (
        <div className="aegis-card overflow-hidden">
          <div className="overflow-x-auto">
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
                  <tr key={job.id} className="transition hover:bg-teal-50/30">
                    <td className="px-5 py-3.5">
                      <Link
                        to={`/history/${job.id}`}
                        className="inline-flex items-center gap-1.5 font-semibold text-teal-700 hover:text-teal-900 hover:underline"
                      >
                        <span className="max-w-[240px] truncate">{job.original_filename}</span>
                        <ExternalLink className="h-3.5 w-3.5 shrink-0 opacity-60" />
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
