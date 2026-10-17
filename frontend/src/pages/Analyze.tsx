import { Upload } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../api";
import { ErrorBanner } from "../components/EmptyState";
import type { AppSettings, JobSummary } from "../types";

export function AnalyzePage() {
  const navigate = useNavigate();
  const inputRef = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [settings, setSettings] = useState<AppSettings | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [job, setJob] = useState<JobSummary | null>(null);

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

  return (
    <div className="space-y-6">
      <header>
        <p className="text-xs uppercase tracking-[0.25em] text-teal-300">Workspace</p>
        <h1 className="mt-1 text-3xl font-semibold text-white">Visual analysis</h1>
      </header>
      {error ? <ErrorBanner message={error} /> : null}
      {settings && !settings.model.ready ? (
        <div className="rounded-2xl border border-amber-400/30 bg-amber-500/10 px-4 py-3 text-sm text-amber-100">
          {settings.model.message}
        </div>
      ) : null}

      <div className="grid gap-4 lg:grid-cols-[1.2fr_0.8fr]">
        <button
          type="button"
          onClick={() => inputRef.current?.click()}
          onDragOver={(event) => event.preventDefault()}
          onDrop={(event) => {
            event.preventDefault();
            setFile(event.dataTransfer.files?.[0] ?? null);
          }}
          className="flex min-h-[280px] flex-col items-center justify-center rounded-2xl border border-dashed border-cyan-400/30 bg-navy-800/70 p-8 text-center shadow-panel"
        >
          <Upload className="h-8 w-8 text-cyan-300" />
          <p className="mt-4 text-lg font-medium text-white">Drop or choose an image or video</p>
          <p className="mt-2 max-w-md text-sm text-slate-400">
            PNG, JPG, WEBP, MP4, MOV, AVI, MKV, WEBM. Max {settings?.max_upload_mb ?? 80} MB.
            Video is sampled using the FPS and frame cap in Settings.
          </p>
          {file ? <p className="mt-4 text-sm text-teal-200">{file.name}</p> : null}
          <input
            ref={inputRef}
            type="file"
            className="hidden"
            accept=".jpg,.jpeg,.png,.webp,.bmp,.mp4,.avi,.mov,.mkv,.webm"
            onChange={(event) => setFile(event.target.files?.[0] ?? null)}
          />
        </button>
        <div className="rounded-2xl border border-white/10 bg-navy-800/70 p-5 shadow-panel">
          <h2 className="text-sm font-semibold text-white">Run</h2>
          <p className="mt-2 text-sm text-slate-400">
            The backend loads the configured YOLO model, stores every box, then evaluates safety rules.
            Missing PPE is a potential violation. Missing classes or no person is sent to human review.
          </p>
          <button
            type="button"
            disabled={!file || busy}
            onClick={onSubmit}
            className="mt-6 w-full rounded-xl bg-cyan-400 px-4 py-2.5 text-sm font-semibold text-navy-950 disabled:opacity-50"
          >
            {busy ? "Uploading…" : "Start detection"}
          </button>
          {job ? (
            <p className="mt-4 text-sm text-slate-300">
              Job {job.id.slice(0, 8)}… · <span className="capitalize">{job.status}</span>
              {job.status === "processing" || job.status === "pending" ? " · analyzing frames" : null}
              {job.error_message ? ` · ${job.error_message}` : null}
            </p>
          ) : null}
        </div>
      </div>
    </div>
  );
}
