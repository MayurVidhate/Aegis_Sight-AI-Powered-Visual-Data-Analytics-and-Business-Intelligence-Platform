import { CheckCircle2, Clock, ExternalLink, Filter, ShieldAlert } from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, mediaSrc } from "../api";
import { EmptyState, ErrorBanner, LoadingBlock } from "../components/EmptyState";
import { PageHeader } from "../components/PageHeader";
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
      <PageHeader
        eyebrow="Review Queue"
        title="Safety Findings"
        description="Potential findings indicate missing PPE detected by the model. Uncertain detections route to Needs Review; Confirmed and Cleared are set by human reviewers."
        actions={
          <div className="flex items-center gap-2">
            <span className="hidden items-center gap-1.5 text-xs font-medium text-slate-500 sm:inline-flex">
              <Filter className="h-3.5 w-3.5" /> Status:
            </span>
            <select
              value={status}
              onChange={(e) => setStatus(e.target.value)}
              className="aegis-select"
              aria-label="Filter findings by status"
            >
              <option value="">All findings</option>
              <option value="potential_violation">Potential</option>
              <option value="needs_review">Needs review</option>
              <option value="confirmed_violation">Confirmed</option>
              <option value="cleared">Cleared</option>
            </select>
          </div>
        }
      />

      {error ? <ErrorBanner message={error} /> : null}
      {loading ? (
        <LoadingBlock label="Loading safety findings..." />
      ) : items.length === 0 ? (
        <EmptyState title="No findings in this filter">
          Completed jobs create potential or review items only when rules fire on stored detections.
        </EmptyState>
      ) : (
        <div className="grid gap-4">
          {items.map((item) => (
            <article
              key={item.id}
              className="aegis-card-hover grid gap-5 p-5 lg:grid-cols-[210px_1fr]"
            >
              {item.evidence_url ? (
                <div className="overflow-hidden rounded-xl border border-slate-200 bg-slate-900">
                  <img
                    src={mediaSrc(item.evidence_url)}
                    alt={`Evidence for ${item.rule_name}`}
                    className="h-44 w-full object-cover"
                  />
                </div>
              ) : (
                <div className="flex h-44 items-center justify-center rounded-xl border border-dashed border-slate-200 bg-slate-50 text-xs font-medium text-slate-500">
                  No still available
                </div>
              )}

              <div className="flex flex-col justify-between">
                <div>
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h2 className="text-base font-bold text-slate-900">{item.rule_name}</h2>
                    <StatusBadge value={item.status} />
                  </div>
                  <p className="mt-2 text-sm leading-relaxed text-slate-600">{item.reason}</p>
                  <div className="mt-2.5 flex flex-wrap items-center gap-2 text-xs text-slate-500">
                    <span className="rounded-md bg-slate-100 px-2 py-0.5 font-medium text-slate-700">
                      {item.original_filename || "Media"}
                    </span>
                    <span>Frame {item.frame_index}</span>
                    <span>·</span>
                    <span>{new Date(item.created_at).toLocaleString()}</span>
                    <span>·</span>
                    <Link
                      className="inline-flex items-center gap-1 font-semibold text-teal-700 hover:underline"
                      to={`/history/${item.job_id}`}
                    >
                      Open job <ExternalLink className="h-3 w-3" />
                    </Link>
                  </div>

                  <textarea
                    value={notes[item.id] ?? item.notes ?? ""}
                    onChange={(e) => setNotes((prev) => ({ ...prev, [item.id]: e.target.value }))}
                    placeholder="Add reviewer notes or corrective context..."
                    className="aegis-input mt-3 text-xs"
                    rows={2}
                  />
                </div>

                <div className="mt-3 flex flex-wrap gap-2">
                  <button
                    type="button"
                    onClick={() => review(item.id, "confirmed_violation")}
                    className="inline-flex items-center gap-1.5 rounded-xl border border-rose-200 bg-rose-50 px-3.5 py-2 text-xs font-semibold text-rose-700 transition hover:bg-rose-100"
                  >
                    <ShieldAlert className="h-3.5 w-3.5" />
                    Confirm violation
                  </button>
                  <button
                    type="button"
                    onClick={() => review(item.id, "cleared")}
                    className="inline-flex items-center gap-1.5 rounded-xl border border-emerald-200 bg-emerald-50 px-3.5 py-2 text-xs font-semibold text-emerald-700 transition hover:bg-emerald-100"
                  >
                    <CheckCircle2 className="h-3.5 w-3.5" />
                    Clear
                  </button>
                  <button
                    type="button"
                    onClick={() => review(item.id, "needs_review")}
                    className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-slate-50 px-3.5 py-2 text-xs font-semibold text-slate-700 transition hover:bg-slate-100"
                  >
                    <Clock className="h-3.5 w-3.5" />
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
