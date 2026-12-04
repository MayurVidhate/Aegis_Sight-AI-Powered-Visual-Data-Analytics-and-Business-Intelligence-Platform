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
      <Link to="/history" className="text-sm text-cyan-700">
        ?� History
      </Link>
      <header className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-3xl font-semibold text-slate-900">{job.original_filename}</h1>
          <p className="mt-2 text-sm text-slate-600">
            {new Date(job.created_at).toLocaleString()} | {job.media_type} | {job.frame_count} sampled frames
          </p>
        </div>
        <StatusBadge value={job.status} />
      </header>
      {job.error_message ? <ErrorBanner message={job.error_message} /> : null}

      <section className="grid gap-4 xl:grid-cols-[1.4fr_1fr]">
        <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
          <h2 className="text-sm font-semibold text-slate-900">Annotated evidence</h2>
          {evidence ? (
            <img
              src={mediaSrc(evidence.url)}
              alt={`Annotated frame ${evidence.frame_index}`}
              className="mt-4 max-h-[540px] w-full rounded-xl object-contain bg-black/40"
            />
          ) : (
            <div className="mt-4">
              <EmptyState title="No annotated frames">This job did not produce evidence images.</EmptyState>
            </div>
          )}
          {job.evidence.length > 1 ? (
            <div className="mt-4 flex flex-wrap gap-2">
              {job.evidence.map((item) => (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => setFrame(item.frame_index)}
                  className={`rounded-lg px-3 py-1 text-xs ${
                    frame === item.frame_index ? "bg-cyan-400 text-navy-950" : "bg-slate-100 text-slate-700"
                  }`}
                >
                  Frame {item.frame_index}
                </button>
              ))}
            </div>
          ) : null}
        </div>
        <div className="space-y-4">
          <div className="rounded-2xl border border-slate-200 bg-white p-4">
            <h2 className="text-sm font-semibold text-slate-900">Model classes used</h2>
            {job.model_classes.length === 0 ? (
              <p className="mt-2 text-sm text-slate-600">No class list stored (job failed before load or model missing).</p>
            ) : (
              <p className="mt-2 text-xs leading-6 text-slate-600">{job.model_classes.join(", ")}</p>
            )}
          </div>
          <div className="rounded-2xl border border-slate-200 bg-white p-4">
            <h2 className="text-sm font-semibold text-slate-900">Detections on this frame</h2>
            {frameDetections.length === 0 ? (
              <p className="mt-2 text-sm text-slate-600">No boxes stored for this frame.</p>
            ) : (
              <ul className="mt-3 space-y-2 text-sm">
                {frameDetections.map((item) => (
                  <li key={item.id} className="flex justify-between text-slate-700">
                    <span>{item.class_name}</span>
                    <span>{item.confidence.toFixed(2)}</span>
                  </li>
                ))}
              </ul>
            )}
          </div>
          <div className="rounded-2xl border border-slate-200 bg-white p-4">
            <h2 className="text-sm font-semibold text-slate-900">Findings</h2>
            {frameViolations.length === 0 ? (
              <p className="mt-2 text-sm text-slate-600">No rule findings on this frame.</p>
            ) : (
              <ul className="mt-3 space-y-3">
                {frameViolations.map((item) => (
                  <li key={item.id} className="rounded-xl bg-slate-50 p-3">
                    <div className="flex items-center justify-between gap-2">
                      <p className="text-sm text-slate-900">{item.rule_name}</p>
                      <StatusBadge value={item.status} />
                    </div>
                    <p className="mt-1 text-xs text-slate-600">{item.reason}</p>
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
