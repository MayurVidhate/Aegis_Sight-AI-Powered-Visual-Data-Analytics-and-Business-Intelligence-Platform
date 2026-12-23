import { ArrowLeft } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api, mediaSrc } from "../api";
import { EmptyState, ErrorBanner, LoadingBlock } from "../components/EmptyState";
import { StatusBadge } from "../components/StatusBadge";
import type { JobDetail } from "../types";

export function JobDetailPage() {
  const { jobId } = useParams();
  const [job, setJob] = useState<JobDetail | null>(null);
  const [error, setError] = useState("");
  const [frame, setFrame] = useState(0);

  useEffect(() => {
    if (!jobId) return;
    api
      .job(jobId)
      .then((data) => {
        setJob(data);
        setFrame(data.evidence[0]?.frame_index ?? 0);
      })
      .catch((err: Error) => setError(err.message));
  }, [jobId]);

  if (error) return <ErrorBanner message={error} />;
  if (!job) return <LoadingBlock label="Loading job evidence..." />;

  const evidence = job.evidence.find((item) => item.frame_index === frame) ?? job.evidence[0];
  const frameDetections = job.detections.filter((item) => item.frame_index === (evidence?.frame_index ?? 0));
  const frameViolations = job.violations.filter((item) => item.frame_index === (evidence?.frame_index ?? 0));

  return (
    <div className="space-y-6">
      <Link
        to="/history"
        className="aegis-focus-ring inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 shadow-sm transition-all duration-150 hover:bg-slate-50 hover:text-teal-700 active:scale-[0.98]"
      >
        <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
        <span>Back to History</span>
      </Link>

      <header className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900 sm:text-3xl">
            {job.original_filename}
          </h1>
          <p className="mt-1.5 text-sm text-slate-600">
            {new Date(job.created_at).toLocaleString()} · <span className="capitalize">{job.media_type}</span> ·{" "}
            {job.frame_count} sampled frame{job.frame_count === 1 ? "" : "s"}
          </p>
        </div>
        <StatusBadge value={job.status} />
      </header>

      {job.error_message ? <ErrorBanner message={job.error_message} /> : null}

      <section className="grid gap-5 xl:grid-cols-[1.4fr_1fr]">
        <div className="aegis-card p-5">
          <h2 className="text-sm font-bold text-slate-900">Annotated evidence</h2>
          {evidence ? (
            <div className="mt-4 overflow-hidden rounded-xl border border-slate-200 bg-slate-900/95">
              <img
                src={mediaSrc(evidence.url)}
                alt={`Annotated frame ${evidence.frame_index}`}
                className="max-h-[540px] w-full object-contain"
              />
            </div>
          ) : (
            <div className="mt-4">
              <EmptyState title="No annotated frames">
                This job did not produce evidence images.
              </EmptyState>
            </div>
          )}

          {job.evidence.length > 1 ? (
            <div className="mt-4 flex flex-wrap gap-2">
              {job.evidence.map((item) => (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => setFrame(item.frame_index)}
                  className={`aegis-focus-ring rounded-xl px-3 py-1.5 text-xs font-semibold transition-all duration-150 active:scale-[0.98] ${
                    frame === item.frame_index
                      ? "bg-teal-600 text-white shadow-sm"
                      : "border border-slate-200 bg-slate-50 text-slate-700 hover:bg-slate-100"
                  }`}
                >
                  Frame {item.frame_index}
                </button>
              ))}
            </div>
          ) : null}
        </div>

        <div className="space-y-4">
          <div className="aegis-card p-5">
            <h2 className="text-sm font-bold text-slate-900">Model classes used</h2>
            {job.model_classes.length === 0 ? (
              <p className="mt-2 text-sm text-slate-600">
                No class list stored (job failed before load or model missing).
              </p>
            ) : (
              <div className="mt-3 flex flex-wrap gap-1.5">
                {job.model_classes.map((cls) => (
                  <span
                    key={cls}
                    className="rounded-lg border border-sky-200 bg-sky-50 px-2.5 py-1 text-xs font-medium text-sky-800"
                  >
                    {cls}
                  </span>
                ))}
              </div>
            )}
          </div>

          <div className="aegis-card p-5">
            <h2 className="text-sm font-bold text-slate-900">Detections on this frame</h2>
            {frameDetections.length === 0 ? (
              <p className="mt-2 text-sm text-slate-600">No boxes stored for this frame.</p>
            ) : (
              <ul className="mt-3 space-y-2 text-sm">
                {frameDetections.map((item) => (
                  <li
                    key={item.id}
                    className="flex items-center justify-between rounded-xl border border-slate-200/70 bg-slate-50/70 px-3 py-2 text-slate-700"
                  >
                    <span className="font-medium text-slate-900">{item.class_name}</span>
                    <span className="rounded-md bg-teal-50 px-2 py-0.5 text-xs font-bold tabular-nums text-teal-800">
                      {(item.confidence * 100).toFixed(0)}%
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </div>

          <div className="aegis-card p-5">
            <h2 className="text-sm font-bold text-slate-900">Findings</h2>
            {frameViolations.length === 0 ? (
              <p className="mt-2 text-sm text-slate-600">No rule findings on this frame.</p>
            ) : (
              <ul className="mt-3 space-y-3">
                {frameViolations.map((item) => (
                  <li
                    key={item.id}
                    className="rounded-xl border border-slate-200/80 bg-slate-50/80 p-3.5"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <p className="text-sm font-semibold text-slate-900">{item.rule_name}</p>
                      <StatusBadge value={item.status} />
                    </div>
                    <p className="mt-1.5 text-xs leading-relaxed text-slate-600">{item.reason}</p>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </div>
      </section>
    </div>
  );
}
