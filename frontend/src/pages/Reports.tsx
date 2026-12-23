import { Download, FileSpreadsheet, FileText, Loader2 } from "lucide-react";
import { useState } from "react";
import { api } from "../api";
import { ErrorBanner } from "../components/EmptyState";
import { PageHeader } from "../components/PageHeader";
import { useToast } from "../context/ToastContext";

export function ReportsPage() {
  const toast = useToast();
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
      toast.success(`Downloaded aegis-sight-report.${kind}.`);
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Report download failed.";
      setError(msg);
      toast.error(msg);
    } finally {
      setDownloading(null);
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Compliance Exports"
        title="Reports"
        description="CSV and PDF exports are generated directly from stored violation records. Empty filters still download a valid file with headers or an empty-state PDF."
      />

      {error ? <ErrorBanner message={error} /> : null}

      <div className="aegis-card p-4 sm:p-6">
        <div className="w-full max-w-sm">
          <label className="block text-xs font-bold uppercase tracking-wider text-slate-600">
            Status Filter
          </label>
          <select
            value={status}
            disabled={downloading !== null}
            onChange={(e) => setStatus(e.target.value)}
            aria-label="Filter report findings by status"
            className="aegis-select mt-2 w-full"
          >
            <option value="">All stored findings</option>
            <option value="potential_violation">Potential</option>
            <option value="needs_review">Needs review</option>
            <option value="confirmed_violation">Confirmed</option>
            <option value="cleared">Cleared</option>
          </select>
        </div>

        <div className="mt-6 grid gap-4 sm:grid-cols-2">
          <div className="flex flex-col justify-between rounded-2xl border border-emerald-200/80 bg-gradient-to-br from-emerald-50/80 to-white p-5">
            <div>
              <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-emerald-100 text-emerald-700">
                <FileSpreadsheet className="h-5 w-5" />
              </div>
              <h2 className="mt-3 text-base font-bold text-slate-900">CSV Data Export</h2>
              <p className="mt-1 text-xs leading-relaxed text-slate-600">
                Structured spreadsheet export of filtered violation records for BI tools, Excel audits, and
                external reporting pipelines.
              </p>
            </div>
            <button
              type="button"
              onClick={() => handleDownload("csv")}
              disabled={downloading !== null}
              className="aegis-btn-primary mt-5 w-full sm:w-auto"
            >
              {downloading === "csv" ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  <span>Generating CSV...</span>
                </>
              ) : (
                <>
                  <Download className="h-4 w-4" />
                  <span>Download CSV</span>
                </>
              )}
            </button>
          </div>

          <div className="flex flex-col justify-between rounded-2xl border border-violet-200/80 bg-gradient-to-br from-violet-50/80 to-white p-5">
            <div>
              <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-violet-100 text-violet-700">
                <FileText className="h-5 w-5" />
              </div>
              <h2 className="mt-3 text-base font-bold text-slate-900">Certified PDF Report</h2>
              <p className="mt-1 text-xs leading-relaxed text-slate-600">
                Formatted compliance report ready for safety officer sign-off, regulatory archiving, and
                executive review.
              </p>
            </div>
            <button
              type="button"
              onClick={() => handleDownload("pdf")}
              disabled={downloading !== null}
              className="aegis-focus-ring mt-5 inline-flex w-full items-center justify-center gap-2 rounded-xl bg-violet-600 px-4 py-2.5 text-sm font-semibold text-white shadow-sm shadow-violet-600/20 transition-all duration-150 hover:bg-violet-700 active:scale-[0.98] disabled:pointer-events-none disabled:cursor-not-allowed disabled:opacity-50 sm:w-auto"
            >
              {downloading === "pdf" ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  <span>Generating PDF...</span>
                </>
              ) : (
                <>
                  <Download className="h-4 w-4" />
                  <span>Download PDF</span>
                </>
              )}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
