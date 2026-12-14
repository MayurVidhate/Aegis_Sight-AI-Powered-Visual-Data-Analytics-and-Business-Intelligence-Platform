import { AlertTriangle, CheckCircle2, FileVideo, Image as ImageIcon, Loader2, Play, Upload } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api } from "../api";
import { ErrorBanner } from "../components/EmptyState";
import { PageHeader } from "../components/PageHeader";
import { StatusBadge } from "../components/StatusBadge";
import type { AppSettings, JobSummary } from "../types";

export function AnalyzePage() {
  const navigate = useNavigate();
  const inputRef = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [settings, setSettings] = useState<AppSettings | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [job, setJob] = useState<JobSummary | null>(null);
  const [dragging, setDragging] = useState(false);

  useEffect(() => {
    api.settings().then(setSettings).catch((err: Error) => setError(err.message));
  }, []);

  useEffect(() => {
    if (!job || (job.status !== "pending" && job.status !== "processing")) return;
    const timer = window.setInterval(async () => {
      try {
        const next = await api.job(job.id);
        setJob(next);
        if (next.status === "completed") {
          navigate(`/history/${next.id}`);
        }
      } catch (err) {
        setError(err instanceof Error ? err.message : "Polling failed");
      }
    }, 1200);
    return () => window.clearInterval(timer);
  }, [job, navigate]);

  async function onSubmit() {
    if (!file) return;
    setBusy(true);
    setError("");
    try {
      const created = await api.upload(file);
      setJob(created);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Upload failed");
    } finally {
      setBusy(false);
    }
  }

  const isVideo = file ? file.type.startsWith("video/") || /\.(mp4|avi|mov|mkv|webm)$/i.test(file.name) : false;

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Workspace"
        title="Visual Analysis"
        description="Upload workplace images or video footage for automated YOLO PPE detection and safety rule evaluation."
      />

      {error ? <ErrorBanner message={error} /> : null}
      {settings && !settings.model.ready ? (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">
          <div className="flex items-center gap-2">
            <AlertTriangle className="h-4 w-4 shrink-0 text-amber-600" />
            <span>{settings.model.message}</span>
          </div>
          <Link to="/settings" className="text-xs font-semibold underline">
            Open settings
          </Link>
        </div>
      ) : null}

      <div className="grid gap-5 lg:grid-cols-[1.25fr_0.75fr]">
        <button
          type="button"
          onClick={() => inputRef.current?.click()}
          onDragOver={(event) => {
            event.preventDefault();
            setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={(event) => {
            event.preventDefault();
            setDragging(false);
            setFile(event.dataTransfer.files?.[0] ?? null);
          }}
          className={`group flex min-h-[300px] flex-col items-center justify-center rounded-2xl border-2 border-dashed p-8 text-center transition-all ${
            dragging
              ? "border-teal-500 bg-teal-50/70 shadow-card-hover"
              : file
                ? "border-emerald-300 bg-emerald-50/40 shadow-card"
                : "border-slate-300 bg-white shadow-card hover:border-teal-400 hover:bg-teal-50/20"
          }`}
        >
          <div
            className={`flex h-14 w-14 items-center justify-center rounded-2xl transition-transform duration-200 group-hover:scale-105 ${
              file ? "bg-emerald-100 text-emerald-700" : "bg-teal-50 text-teal-700 ring-1 ring-teal-200/70"
            }`}
          >
            {file ? (isVideo ? <FileVideo className="h-7 w-7" /> : <ImageIcon className="h-7 w-7" />) : <Upload className="h-7 w-7" />}
          </div>
          <p className="mt-4 text-lg font-bold text-slate-900">
            {file ? "File ready for inspection" : "Drop or choose an image or video"}
          </p>
          <p className="mt-2 max-w-md text-sm leading-relaxed text-slate-600">
            PNG, JPG, WEBP, MP4, MOV, AVI, MKV, WEBM. Max {settings?.max_upload_mb ?? 80} MB. Video is
            sampled using the FPS and frame cap configured in Settings.
          </p>
          {file ? (
            <div className="mt-4 inline-flex items-center gap-2 rounded-xl border border-emerald-200 bg-white px-3.5 py-2 text-xs font-semibold text-emerald-800 shadow-sm">
              <CheckCircle2 className="h-4 w-4 text-emerald-600" />
              <span className="max-w-[260px] truncate">{file.name}</span>
              <span className="text-slate-400">({(file.size / (1024 * 1024)).toFixed(2)} MB)</span>
            </div>
          ) : (
            <span className="mt-4 rounded-xl bg-slate-100 px-3.5 py-1.5 text-xs font-semibold text-slate-700 transition group-hover:bg-teal-100 group-hover:text-teal-800">
              Browse local files
            </span>
          )}
          <input
            ref={inputRef}
            type="file"
            className="hidden"
            accept=".jpg,.jpeg,.png,.webp,.bmp,.mp4,.avi,.mov,.mkv,.webm"
            onChange={(event) => setFile(event.target.files?.[0] ?? null)}
          />
        </button>

        <div className="flex flex-col justify-between rounded-2xl border border-slate-200/80 bg-white p-6 shadow-card">
          <div>
            <span className="inline-flex rounded-lg bg-sky-50 px-2.5 py-1 text-[11px] font-bold uppercase tracking-wider text-sky-700">
              Detection Pipeline
            </span>
            <h2 className="mt-3 text-base font-bold text-slate-900">Run Safety Inspection</h2>
            <p className="mt-2 text-sm leading-relaxed text-slate-600">
              The backend loads the configured YOLO model, stores every bounding box, and evaluates PPE
              safety rules. Missing PPE is flagged as a potential violation; uncertain detections route to
              human review.
            </p>

            <div className="mt-4 space-y-2 rounded-xl border border-slate-200/80 bg-slate-50/70 p-3.5 text-xs text-slate-600">
              <div className="flex items-center justify-between">
                <span>Confidence threshold</span>
                <span className="font-semibold tabular-nums text-slate-900">
                  {settings?.confidence_threshold ?? "—"}
                </span>
              </div>
              <div className="flex items-center justify-between">
                <span>Video sample rate</span>
                <span className="font-semibold tabular-nums text-slate-900">
                  {settings?.video_sample_fps ?? "—"} FPS
                </span>
              </div>
              <div className="flex items-center justify-between">
                <span>Max sampled frames</span>
                <span className="font-semibold tabular-nums text-slate-900">
                  {settings?.max_video_frames ?? "—"}
                </span>
              </div>
            </div>
          </div>

          <div className="mt-6 space-y-3">
            <button
              type="button"
              disabled={!file || busy}
              onClick={onSubmit}
              className="aegis-btn-primary w-full py-3"
            >
              {busy ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  <span>Uploading media...</span>
                </>
              ) : (
                <>
                  <Play className="h-4 w-4" />
                  <span>Start Detection</span>
                </>
              )}
            </button>

            {job ? (
              <div className="rounded-xl border border-slate-200 bg-slate-50 p-3.5 text-xs text-slate-700">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-mono font-semibold text-slate-900">
                    Job {job.id.slice(0, 8)}…
                  </span>
                  <StatusBadge value={job.status} />
                </div>
                {(job.status === "processing" || job.status === "pending") && (
                  <p className="mt-2 flex items-center gap-1.5 text-teal-700">
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                    <span>Analyzing frames and evaluating PPE rules...</span>
                  </p>
                )}
                {job.error_message ? (
                  <p className="mt-2 text-rose-700">{job.error_message}</p>
                ) : null}
              </div>
            ) : null}
          </div>
        </div>
      </div>
    </div>
  );
}
