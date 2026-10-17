import { useState } from "react";
import { api } from "../api";

export function ReportsPage() {
  const [status, setStatus] = useState("");

  return (
    <div className="space-y-6">
      <header>
        <p className="text-xs uppercase tracking-[0.25em] text-teal-300">Exports</p>
        <h1 className="mt-1 text-3xl font-semibold text-white">Reports</h1>
        <p className="mt-2 max-w-2xl text-sm text-slate-400">
          CSV and PDF are generated from stored violation records. Empty filters still download a valid
          file with headers or an empty-state PDF.
        </p>
      </header>
      <div className="rounded-2xl border border-white/10 bg-navy-800/70 p-6 shadow-panel">
        <label className="text-sm text-slate-300">
          Status filter
          <select
            value={status}
            onChange={(e) => setStatus(e.target.value)}
            className="mt-2 block rounded-xl border border-white/10 bg-navy-900 px-3 py-2 text-sm"
          >
            <option value="">All stored findings</option>
            <option value="potential_violation">Potential</option>
            <option value="needs_review">Needs review</option>
            <option value="confirmed_violation">Confirmed</option>
            <option value="cleared">Cleared</option>
          </select>
        </label>
        <div className="mt-6 flex flex-wrap gap-3">
          <a
            href={api.reportUrl("csv", status || undefined)}
            className="rounded-xl bg-cyan-400 px-4 py-2 text-sm font-semibold text-navy-950"
          >
            Download CSV
          </a>
          <a
            href={api.reportUrl("pdf", status || undefined)}
            className="rounded-xl border border-cyan-400/40 px-4 py-2 text-sm text-cyan-100"
          >
            Download PDF
          </a>
        </div>
      </div>
    </div>
  );
}
