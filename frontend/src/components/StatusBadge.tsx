const STYLES: Record<string, string> = {
  completed: "bg-teal-50 text-teal-700 border-teal-200",
  pending: "bg-cyan-50 text-cyan-700 border-cyan-200",
  processing: "bg-cyan-50 text-cyan-700 border-cyan-200",
  failed: "bg-red-50 text-red-700 border-red-200",
  potential_violation: "bg-amber-50 text-amber-700 border-amber-200",
  needs_review: "bg-sky-50 text-sky-700 border-sky-200",
  confirmed_violation: "bg-red-100 text-red-800 border-red-300",
  cleared: "bg-emerald-50 text-emerald-700 border-emerald-200",
  image: "bg-slate-100 text-slate-700 border-slate-200",
  video: "bg-indigo-50 text-indigo-700 border-indigo-200",
};

function label(value: string) {
  return value.replaceAll("_", " ");
}

export function StatusBadge({ value }: { value: string }) {
  return (
    <span
      className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-medium capitalize ${STYLES[value] ?? "bg-slate-100 text-slate-700 border-slate-200"}`}
    >
      {label(value)}
    </span>
  );
}
