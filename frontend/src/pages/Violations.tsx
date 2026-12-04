import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, mediaSrc } from "../api";
import { EmptyState, ErrorBanner, LoadingBlock } from "../components/EmptyState";
import { StatusBadge } from "../components/StatusBadge";
import type { Violation } from "../types";

export function ViolationsPage() {
  const [items, setItems] = useState<Violation[]>([]);
  const [status, setStatus] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [notes, setNotes] = useState<Record<number, string>>({});

  function load() {
    setLoading(true);
    api
      .violations(status || undefined)
      .then(setItems)
      .catch((err: Error) => setError(err.message))
      .finally(() => setLoading(false));
  }

  useEffect(() => {
    load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [status]);

  async function review(id: number, next: string) {
    try {
      await api.review(id, { status: next, notes: notes[id] });
      load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Review failed");
    }
  }

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-xs uppercase tracking-[0.25em] text-teal-700">Review</p>
          <h1 className="mt-1 text-3xl font-semibold text-slate-900">Safety findings</h1>
          <p className="mt-2 max-w-2xl text-sm text-slate-600">
            Potential = model saw a person without required PPE. Needs review = the model cannot decide
            (missing class or no person). Confirmed and cleared are set only by a reviewer.
          </p>
        </div>
        <select
          value={status}
          onChange={(e) => setStatus(e.target.value)}
          className="rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm"
        >
          <option value="">All</option>
          <option value="potential_violation">Potential</option>
          <option value="needs_review">Needs review</option>
          <option value="confirmed_violation">Confirmed</option>
          <option value="cleared">Cleared</option>
        </select>
      </header>
      {error ? <ErrorBanner message={error} /> : null}
      {loading ? (
        <LoadingBlock />
      ) : items.length === 0 ? (
        <EmptyState title="No findings in this filter">
          Completed jobs create potential or review items only when rules fire on stored detections.
        </EmptyState>
      ) : (
        <div className="grid gap-4">
          {items.map((item) => (
            <article key={item.id} className="grid gap-4 rounded-2xl border border-slate-200 bg-white/70 p-4 lg:grid-cols-[180px_1fr]">
              {item.evidence_url ? (
                <img src={mediaSrc(item.evidence_url)} alt="" className="h-36 w-full rounded-xl object-cover bg-black/30" />
              ) : (
                <div className="flex h-36 items-center justify-center rounded-xl bg-slate-50 text-xs text-slate-500">
                  No still
                </div>
              )}
              <div>
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h2 className="font-medium text-slate-900">{item.rule_name}</h2>
                  <StatusBadge value={item.status} />
                </div>
                <p className="mt-2 text-sm text-slate-600">{item.reason}</p>
                <p className="mt-2 text-xs text-slate-600">
                  {item.original_filename} | frame {item.frame_index} | {new Date(item.created_at).toLocaleString()} |{" "}
                  <Link className="text-cyan-700" to={`/history/${item.job_id}`}>
                    Open job
                  </Link>
                </p>
                <textarea
                  value={notes[item.id] ?? item.notes ?? ""}
                  onChange={(e) => setNotes((prev) => ({ ...prev, [item.id]: e.target.value }))}
                  placeholder="Reviewer notes"
                  className="mt-3 w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm"
                  rows={2}
                />
                <div className="mt-3 flex flex-wrap gap-2">
                  <button
                    type="button"
                    onClick={() => review(item.id, "confirmed_violation")}
                    className="rounded-lg bg-red-100 text-red-700 hover:bg-red-200 px-3 py-1.5 text-xs font-semibold"
                  >
                    Confirm violation
                  </button>
                  <button
                    type="button"
                    onClick={() => review(item.id, "cleared")}
                    className="rounded-lg bg-teal-100 text-teal-800 hover:bg-teal-200 px-3 py-1.5 text-xs font-semibold text-teal-900"
                  >
                    Clear
                  </button>
                  <button
                    type="button"
                    onClick={() => review(item.id, "needs_review")}
                    className="rounded-lg bg-slate-100 px-3 py-1.5 text-xs"
                  >
                    Keep in review
                  </button>
                </div>
              </div>
            </article>
          ))}
        </div>
      )}
    </div>
  );
}
