import { CheckCircle2, Clock, ExternalLink, Filter, Loader2, ShieldAlert, X } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api, mediaSrc } from "../api";
import { EmptyState, ErrorBanner } from "../components/EmptyState";
import { PageHeader } from "../components/PageHeader";
import { CardListSkeleton } from "../components/Skeleton";
import { StatusBadge } from "../components/StatusBadge";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";
import type { Violation } from "../types";

const VALID_VIOLATION_STATUSES = new Set([
  "potential_violation",
  "needs_review",
  "confirmed_violation",
  "cleared",
]);

export function ViolationsPage() {
  const { hasPermission } = useAuth();
  const canReview = hasPermission("violations:review");
  const toast = useToast();
  const [searchParams, setSearchParams] = useSearchParams();
  const rawStatus = searchParams.get("status") ?? "";
  const status = VALID_VIOLATION_STATUSES.has(rawStatus) ? rawStatus : "";

  const [items, setItems] = useState<Violation[]>([]);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [reviewingId, setReviewingId] = useState<number | null>(null);
  const [notes, setNotes] = useState<Record<number, string>>({});

  const updateStatusFilter = (nextStatus: string) => {
    const next = new URLSearchParams(searchParams);
    if (nextStatus) {
      next.set("status", nextStatus);
    } else {
      next.delete("status");
    }
    setSearchParams(next, { replace: true });
  };

  const load = useCallback(() => {
    setLoading(true);
    setError("");
    api
      .violations(status || undefined)
      .then(setItems)
      .catch((err: Error) => setError(err.message))
      .finally(() => setLoading(false));
  }, [status]);

  useEffect(() => {
    load();
  }, [load]);

  async function review(id: number, next: string) {
    if (reviewingId === id) return;
    setReviewingId(id);
    try {
      await api.review(id, { status: next, notes: notes[id] });
      toast.success(`Finding updated to ${next.replaceAll("_", " ")}.`);
      load();
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Review failed";
      setError(msg);
      toast.error(msg);
    } finally {
      setReviewingId(null);
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Review Queue"
        title="Safety Findings"
        description="Potential findings indicate missing PPE detected by the model. Uncertain detections route to Needs Review; Confirmed and Cleared are set by human reviewers."
        actions={
          <div className="flex w-full flex-wrap items-center gap-2 sm:w-auto">
            <span className="hidden items-center gap-1.5 text-xs font-medium text-slate-500 sm:inline-flex">
              <Filter className="h-3.5 w-3.5" /> Status:
            </span>
            <select
              value={status}
              onChange={(e) => updateStatusFilter(e.target.value)}
              className="aegis-select min-w-[160px] flex-1 sm:flex-none"
              aria-label="Filter findings by status"
            >
              <option value="">All findings</option>
              <option value="potential_violation">Potential</option>
              <option value="needs_review">Needs review</option>
              <option value="confirmed_violation">Confirmed</option>
              <option value="cleared">Cleared</option>
            </select>
            {status ? (
              <button
                type="button"
                onClick={() => updateStatusFilter("")}
                aria-label="Clear status filter"
                className="aegis-btn-secondary py-2 text-xs"
              >
                <X className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Clear</span>
              </button>
            ) : null}
          </div>
        }
      />

      {error ? <ErrorBanner message={error} /> : null}
      {loading ? (
        <CardListSkeleton cards={3} />
      ) : items.length === 0 ? (
        <EmptyState
          title="No findings in this filter"
          action={
            status ? (
              <button
                type="button"
                onClick={() => updateStatusFilter("")}
                className="aegis-btn-secondary py-2 text-xs"
              >
                <X className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Show all findings</span>
              </button>
            ) : undefined
          }
        >
          Completed jobs create potential or review items only when rules fire on stored detections.
        </EmptyState>
      ) : (
        <div className="aegis-page-enter space-y-3">
          <div className="flex items-center justify-between text-xs text-slate-500">
            <span>
              Showing <strong className="font-semibold tabular-nums text-slate-900">{items.length}</strong>{" "}
              safety finding{items.length === 1 ? "" : "s"}
            </span>
          </div>
          <div className="grid gap-4">
            {items.map((item) => {
              const isReviewing = reviewingId === item.id;
              return (
                <article
                  key={item.id}
                  className="aegis-card-hover grid min-w-0 gap-4 p-4 sm:gap-5 sm:p-5 lg:grid-cols-[210px_1fr]"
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

                  <div className="flex min-w-0 flex-col justify-between">
                    <div className="min-w-0">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <h2 className="text-base font-bold text-slate-900">{item.rule_name}</h2>
                        <StatusBadge value={item.status} />
                      </div>
                      <p className="mt-2 break-words text-sm leading-relaxed text-slate-600">{item.reason}</p>
                      <div className="mt-2.5 flex flex-wrap items-center gap-2 text-xs text-slate-500">
                        <span className="max-w-full truncate rounded-md bg-slate-100 px-2 py-0.5 font-medium text-slate-700">
                          {item.original_filename || "Media"}
                        </span>
                        <span>Frame {item.frame_index}</span>
                        <span>·</span>
                        <span>{new Date(item.created_at).toLocaleString()}</span>
                        <span>·</span>
                        <Link
                          className="aegis-focus-ring inline-flex items-center gap-1 rounded font-semibold text-teal-700 hover:underline"
                          to={`/history/${item.job_id}`}
                        >
                          Open job <ExternalLink className="h-3 w-3" aria-hidden="true" />
                        </Link>
                      </div>

                      {canReview ? (
                        <textarea
                          value={notes[item.id] ?? item.notes ?? ""}
                          onChange={(e) => setNotes((prev) => ({ ...prev, [item.id]: e.target.value }))}
                          placeholder="Add reviewer notes or corrective context..."
                          disabled={isReviewing}
                          className="aegis-input mt-3 text-xs"
                          rows={2}
                        />
                      ) : item.notes ? (
                        <p className="mt-3 rounded-xl bg-slate-50 p-2.5 text-xs text-slate-600">
                          Notes: {item.notes}
                        </p>
                      ) : null}
                    </div>

                    {canReview ? (
                      <div className="mt-3 flex flex-wrap gap-2">
                        <button
                          type="button"
                          disabled={isReviewing}
                          onClick={() => review(item.id, "confirmed_violation")}
                          className="aegis-focus-ring inline-flex items-center gap-1.5 rounded-xl border border-rose-200 bg-rose-50 px-3.5 py-2 text-xs font-semibold text-rose-700 transition-all duration-150 hover:bg-rose-100 active:scale-[0.98] disabled:pointer-events-none disabled:opacity-50"
                        >
                          {isReviewing ? (
                            <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                          ) : (
                            <ShieldAlert className="h-3.5 w-3.5" aria-hidden="true" />
                          )}
                          Confirm violation
                        </button>
                        <button
                          type="button"
                          disabled={isReviewing}
                          onClick={() => review(item.id, "cleared")}
                          className="aegis-focus-ring inline-flex items-center gap-1.5 rounded-xl border border-emerald-200 bg-emerald-50 px-3.5 py-2 text-xs font-semibold text-emerald-700 transition-all duration-150 hover:bg-emerald-100 active:scale-[0.98] disabled:pointer-events-none disabled:opacity-50"
                        >
                          <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                          Clear
                        </button>
                        <button
                          type="button"
                          disabled={isReviewing}
                          onClick={() => review(item.id, "needs_review")}
                          className="aegis-focus-ring inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-slate-50 px-3.5 py-2 text-xs font-semibold text-slate-700 transition-all duration-150 hover:bg-slate-100 active:scale-[0.98] disabled:pointer-events-none disabled:opacity-50"
                        >
                          <Clock className="h-3.5 w-3.5" aria-hidden="true" />
                          Keep in review
                        </button>
                      </div>
                    ) : (
                      <p className="mt-3 text-xs font-medium text-slate-400">
                        Read-only view · Reviewing violations requires Supervisor, Safety Officer, or Org Admin role.
                      </p>
                    )}
                  </div>
                </article>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
}
