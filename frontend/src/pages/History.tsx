import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";
import { EmptyState, ErrorBanner, LoadingBlock } from "../components/EmptyState";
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
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-xs uppercase tracking-[0.25em] text-teal-700">Archive</p>
          <h1 className="mt-1 text-3xl font-semibold text-slate-900">Detection history</h1>
        </div>
        <div className="flex gap-3">
          <select
            value={status}
            onChange={(e) => setStatus(e.target.value)}
            className="rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm"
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
            className="rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm"
          >
            <option value="">All media</option>
            <option value="image">Images</option>
            <option value="video">Videos</option>
          </select>
        </div>
      </header>
      {error ? <ErrorBanner message={error} /> : null}
      {loading ? (
        <LoadingBlock />
      ) : filtered.length === 0 ? (
        <EmptyState title="No jobs match these filters">Run an analysis to create history records.</EmptyState>
      ) : (
        <div className="overflow-x-auto rounded-2xl border border-slate-200">
          <table className="min-w-full text-left text-sm">
            <thead className="bg-white text-xs uppercase tracking-wider text-slate-600">
              <tr>
                <th className="px-4 py-3">File</th>
                <th className="px-4 py-3">When</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Boxes</th>
                <th className="px-4 py-3">Potential</th>
                <th className="px-4 py-3">Review</th>
                <th className="px-4 py-3">Confirmed</th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((job) => (
                <tr key={job.id} className="border-t border-slate-200 hover:bg-slate-50">
                  <td className="px-4 py-3">
                    <Link to={`/history/${job.id}`} className="text-cyan-700 hover:underline">
                      {job.original_filename}
                    </Link>
                    <div className="mt-1">
                      <StatusBadge value={job.media_type} />
                    </div>
                  </td>
                  <td className="px-4 py-3 text-slate-600">{new Date(job.created_at).toLocaleString()}</td>
                  <td className="px-4 py-3">
                    <StatusBadge value={job.status} />
                    {job.error_message ? <p className="mt-1 max-w-xs text-xs text-red-700">{job.error_message}</p> : null}
                  </td>
                  <td className="px-4 py-3">{job.detection_count}</td>
                  <td className="px-4 py-3">{job.potential_count}</td>
                  <td className="px-4 py-3">{job.needs_review_count}</td>
                  <td className="px-4 py-3">{job.confirmed_count}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
