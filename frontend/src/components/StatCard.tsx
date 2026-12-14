import type { LucideIcon } from "lucide-react";

export type StatTone =
  | "green"
  | "peach"
  | "blue"
  | "yellow"
  | "pink"
  | "lavender"
  | "teal"
  | "slate";

const TONE_CLASSES: Record<
  StatTone,
  {
    card: string;
    iconBox: string;
    tag: string;
    value: string;
  }
> = {
  green: {
    card: "border-emerald-200/80 bg-gradient-to-br from-emerald-50/95 via-emerald-50/70 to-white",
    iconBox: "bg-emerald-100/90 text-emerald-700 ring-1 ring-emerald-200/60",
    tag: "bg-emerald-100 text-emerald-800",
    value: "text-slate-900",
  },
  peach: {
    card: "border-orange-200/80 bg-gradient-to-br from-orange-50/95 via-orange-50/70 to-white",
    iconBox: "bg-orange-100/90 text-orange-700 ring-1 ring-orange-200/60",
    tag: "bg-orange-100 text-orange-800",
    value: "text-slate-900",
  },
  blue: {
    card: "border-sky-200/80 bg-gradient-to-br from-sky-50/95 via-sky-50/70 to-white",
    iconBox: "bg-sky-100/90 text-sky-700 ring-1 ring-sky-200/60",
    tag: "bg-sky-100 text-sky-800",
    value: "text-slate-900",
  },
  yellow: {
    card: "border-amber-200/80 bg-gradient-to-br from-amber-50/95 via-yellow-50/70 to-white",
    iconBox: "bg-amber-100/90 text-amber-700 ring-1 ring-amber-200/60",
    tag: "bg-amber-100 text-amber-800",
    value: "text-slate-900",
  },
  pink: {
    card: "border-rose-200/80 bg-gradient-to-br from-rose-50/95 via-rose-50/70 to-white",
    iconBox: "bg-rose-100/90 text-rose-700 ring-1 ring-rose-200/60",
    tag: "bg-rose-100 text-rose-800",
    value: "text-slate-900",
  },
  lavender: {
    card: "border-violet-200/80 bg-gradient-to-br from-violet-50/95 via-purple-50/70 to-white",
    iconBox: "bg-violet-100/90 text-violet-700 ring-1 ring-violet-200/60",
    tag: "bg-violet-100 text-violet-800",
    value: "text-slate-900",
  },
  teal: {
    card: "border-teal-200/80 bg-gradient-to-br from-teal-50/95 via-teal-50/70 to-white",
    iconBox: "bg-teal-100/90 text-teal-700 ring-1 ring-teal-200/60",
    tag: "bg-teal-100 text-teal-800",
    value: "text-slate-900",
  },
  slate: {
    card: "border-slate-200/90 bg-gradient-to-br from-slate-100/80 via-slate-50/80 to-white",
    iconBox: "bg-white text-slate-700 ring-1 ring-slate-200",
    tag: "bg-slate-200/80 text-slate-700",
    value: "text-slate-900",
  },
};

export function StatCard({
  label,
  value,
  hint,
  icon: Icon,
  tone = "slate",
  tag,
}: {
  label: string;
  value: number | string;
  hint?: string;
  icon: LucideIcon;
  tone?: StatTone;
  tag?: string;
}) {
  const styles = TONE_CLASSES[tone];

  return (
    <div
      className={`group flex h-full flex-col justify-between rounded-2xl border p-5 shadow-card transition-all duration-200 hover:-translate-y-0.5 hover:shadow-card-hover ${styles.card}`}
    >
      <div className="flex items-start justify-between gap-3">
        <p className="text-[11px] font-bold uppercase tracking-[0.12em] text-slate-600">{label}</p>
        <div
          className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-xl shadow-sm transition-transform duration-200 group-hover:scale-105 ${styles.iconBox}`}
        >
          <Icon className="h-4 w-4" />
        </div>
      </div>

      <p className={`mt-3 text-3xl font-bold tracking-tight tabular-nums ${styles.value}`}>{value}</p>

      {(tag || hint) && (
        <div className="mt-3 flex items-center gap-2">
          {tag ? (
            <span className={`shrink-0 rounded-md px-2 py-0.5 text-[11px] font-semibold ${styles.tag}`}>
              {tag}
            </span>
          ) : null}
          {hint ? <p className="text-xs leading-snug text-slate-600">{hint}</p> : null}
        </div>
      )}
    </div>
  );
}
