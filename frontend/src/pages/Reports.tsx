
import { useState } from "react";
import { api } from "../api";

export function ReportsPage() {
  const [status, setStatus] = useState("");
  const [downloading, setDownloading] = useState<"csv" | "pdf" | null>(null);
  const [error, setError] = useState("");

  async function handleDownload(kind: "csv" | "pdf") {
    try {
      setDownloading(kind);
      setError("");

      const blob = await api.downloadReport(kind, status || undefined);
      const objectUrl = URL.createObjectURL(blob);
      const link = document.createElement("a");

      link.href = objectUrl;
      link.download = `aegis-sight-report.${kind}`;
      document.body.appendChild(link);
      link.click();
      link.remove();

      URL.revokeObjectURL(objectUrl);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Report download failed."
      );
    } finally {
      setDownloading(null);
    }
  }

  return (
    <div className="space-y-6">
      <header>
        <p className="text-xs uppercase tracking-[0.25em] text-teal-700">
          Exports
        </p>
        <h1 className="mt-1 text-3xl font-semibold text-slate-900">
          Reports
        </h1>
        <p className="mt-2 max-w-2xl text-sm text-slate-600">
          CSV and PDF are generated from stored violation records. Empty
          filters still download a valid file with headers or an empty-state PDF.
        </p>
      </header>

      <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
        <label className="text-sm text-slate-700">
          Status filter
          <select
            value={status}
            onChange={(e) => setStatus(e.target.value)}
            className="mt-2 block rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm"
          >
            <option value="">All stored findings</option>
            <option value="potential_violation">Potential</option>
            <option value="needs_review">Needs review</option>
            <option value="confirmed_violation">Confirmed</option>
            <option value="cleared">Cleared</option>
          </select>
        </label>

        <div className="mt-6 flex flex-wrap gap-3">
          <button
            type="button"
            onClick={() => handleDownload("csv")}
            disabled={downloading !== null}
            className="rounded-xl bg-cyan-400 px-4 py-2 text-sm font-semibold text-navy-950 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {downloading === "csv" ? "Downloading CSV..." : "Download CSV"}
          </button>

          <button
            type="button"
            onClick={() => handleDownload("pdf")}
            disabled={downloading !== null}
            className="rounded-xl border border-cyan-200 px-4 py-2 text-sm text-cyan-800 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {downloading === "pdf" ? "Downloading PDF..." : "Download PDF"}
          </button>
        </div>

        {error && (
          <p className="mt-4 text-sm text-red-600" role="alert">
            {error}
          </p>
        )}
      </div>
    </div>
  );
}
