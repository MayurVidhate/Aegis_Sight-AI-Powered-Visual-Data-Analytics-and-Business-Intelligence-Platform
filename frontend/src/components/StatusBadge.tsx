const STYLES: Record<string, string> = {
  completed: "bg-teal-500/15 text-teal-300 border-teal-500/30",
  pending: "bg-cyan-500/15 text-cyan-200 border-cyan-500/30",
  processing: "bg-cyan-500/15 text-cyan-200 border-cyan-500/30",
  failed: "bg-red-500/15 text-red-300 border-red-500/30",
  potential_violation: "bg-amber-500/15 text-amber-300 border-amber-500/30",
  needs_review: "bg-sky-500/15 text-sky-300 border-sky-500/30",
  confirmed_violation: "bg-red-500/20 text-red-300 border-red-400/40",
  cleared: "bg-emerald-500/15 text-emerald-300 border-emerald-500/30",
  image: "bg-slate-500/20 text-slate-200 border-slate-400/20",
  video: "bg-indigo-500/15 text-indigo-200 border-indigo-400/30",
};

function label(value: string) {
  return value.replaceAll("_", " ");
}

export function StatusBadge({ value }: { value: string }) {
  return (
    <span
      className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-medium capitalize ${STYLES[value] ?? "bg-white/5 text-slate-300 border-white/10"}`}
    >
      {label(value)}
    </span>
  );
}
