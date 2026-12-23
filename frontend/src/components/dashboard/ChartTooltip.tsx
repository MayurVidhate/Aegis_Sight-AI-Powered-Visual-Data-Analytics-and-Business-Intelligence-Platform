type TooltipPayloadItem = {
  name?: string;
  value?: number | string;
  color?: string;
  payload?: {
    status?: string;
    label?: string;
    ruleName?: string;
    shortLabel?: string;
    statusSummary?: string;
  };
};

export function ChartTooltip({
  active,
  payload,
  label,
  total,
}: {
  active?: boolean;
  payload?: TooltipPayloadItem[];
  label?: string;
  total?: number;
}) {
  if (!active || !payload || payload.length === 0) return null;

  const firstPayload = payload[0]?.payload;
  const headerLabel = firstPayload?.ruleName || label || firstPayload?.label;
  const subLabel = firstPayload?.statusSummary;

  return (
    <div className="rounded-xl border border-slate-200/90 bg-white/95 px-3 py-2 text-xs shadow-panel backdrop-blur-sm">
      {headerLabel ? <p className="font-semibold text-slate-900">{headerLabel}</p> : null}
      {subLabel ? <p className="mt-0.5 text-[11px] text-slate-500">{subLabel}</p> : null}
      <div className={headerLabel || subLabel ? "mt-1.5 space-y-1" : "space-y-1"}>
        {payload.map((entry, idx) => {
          const rawName = String(
            entry.name ?? entry.payload?.label ?? entry.payload?.status ?? "Count"
          ).replaceAll("_", " ");
          const numericVal = typeof entry.value === "number" ? entry.value : Number(entry.value);
          const share =
            total && total > 0 && Number.isFinite(numericVal)
              ? ` (${Math.round((numericVal / total) * 100)}%)`
              : "";
          return (
            <div key={idx} className="flex items-center justify-between gap-4">
              <span className="flex items-center gap-1.5 capitalize text-slate-600">
                <span
                  aria-hidden="true"
                  className="h-2 w-2 shrink-0 rounded-full"
                  style={{ backgroundColor: entry.color || "#14b8a6" }}
                />
                {rawName}
              </span>
              <span className="font-bold tabular-nums text-slate-900">
                {Number.isFinite(numericVal) ? numericVal.toLocaleString() : entry.value}
                {share ? <span className="ml-1 font-medium text-slate-500">{share}</span> : null}
              </span>
            </div>
          );
        })}
      </div>
    </div>
  );
}
