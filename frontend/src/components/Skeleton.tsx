export function Skeleton({ className = "" }: { className?: string }) {
  return <div aria-hidden="true" className={`aegis-skeleton rounded-xl ${className}`} />;
}

export function DashboardSkeleton() {
  return (
    <div role="status" aria-live="polite" aria-label="Loading dashboard metrics" className="space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div className="space-y-2.5">
          <Skeleton className="h-5 w-24 rounded-full" />
          <Skeleton className="h-8 w-56" />
          <Skeleton className="h-4 w-80 max-w-full" />
        </div>
        <div className="flex flex-wrap gap-2.5">
          <Skeleton className="h-10 w-28" />
          <Skeleton className="h-10 w-32" />
          <Skeleton className="h-10 w-36" />
        </div>
      </div>

      <div className="grid gap-4 min-[420px]:grid-cols-2 xl:grid-cols-4">
        {Array.from({ length: 8 }).map((_, index) => (
          <div
            key={index}
            className="flex h-[134px] flex-col justify-between rounded-2xl border border-slate-200/80 bg-white p-5 shadow-card"
          >
            <div className="flex items-start justify-between">
              <Skeleton className="h-3.5 w-24" />
              <Skeleton className="h-9 w-9 rounded-xl" />
            </div>
            <Skeleton className="h-8 w-16" />
            <div className="flex items-center gap-2">
              <Skeleton className="h-5 w-14 rounded-md" />
              <Skeleton className="h-3.5 w-32" />
            </div>
          </div>
        ))}
      </div>

      <div className="grid gap-4 xl:grid-cols-[1.4fr_1fr]">
        <div className="aegis-card p-5">
          <Skeleton className="h-4 w-40" />
          <Skeleton className="mt-1.5 h-3 w-52" />
          <Skeleton className="mt-5 h-60 w-full" />
        </div>
        <div className="aegis-card p-5">
          <Skeleton className="h-4 w-44" />
          <Skeleton className="mt-1.5 h-3 w-48" />
          <div className="mt-6 flex items-center justify-center">
            <Skeleton className="h-44 w-44 rounded-full" />
          </div>
        </div>
      </div>
    </div>
  );
}

export function TableSkeleton({ rows = 5, columns = 6 }: { rows?: number; columns?: number }) {
  return (
    <div
      role="status"
      aria-live="polite"
      aria-label="Loading table rows"
      className="space-y-3"
    >
      {/* Mobile compact card skeleton */}
      <div className="grid gap-3 md:hidden">
        {Array.from({ length: Math.min(rows, 4) }).map((_, idx) => (
          <div key={idx} className="aegis-card space-y-3 p-4">
            <div className="flex items-center justify-between gap-2">
              <Skeleton className="h-4 w-40 max-w-full" />
              <Skeleton className="h-5 w-20 rounded-full" />
            </div>
            <Skeleton className="h-3.5 w-32" />
            <div className="flex gap-2">
              <Skeleton className="h-6 w-16" />
              <Skeleton className="h-6 w-16" />
            </div>
          </div>
        ))}
      </div>

      {/* Tablet/Desktop table skeleton */}
      <div className="aegis-card hidden overflow-hidden md:block">
        <div className="border-b border-slate-200 bg-slate-50/90 px-5 py-3.5">
          <div className="grid gap-4" style={{ gridTemplateColumns: `repeat(${columns}, minmax(0, 1fr))` }}>
            {Array.from({ length: columns }).map((_, colIdx) => (
              <Skeleton key={colIdx} className="h-3 w-20" />
            ))}
          </div>
        </div>
        <div className="divide-y divide-slate-200/70">
          {Array.from({ length: rows }).map((_, rowIdx) => (
            <div
              key={rowIdx}
              className="grid items-center gap-4 px-5 py-4"
              style={{ gridTemplateColumns: `repeat(${columns}, minmax(0, 1fr))` }}
            >
              {Array.from({ length: columns }).map((_, colIdx) => (
                <Skeleton
                  key={colIdx}
                  className={colIdx === 0 ? "h-4 w-36 max-w-full" : "h-4 w-16 max-w-full"}
                />
              ))}
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

export function CardListSkeleton({ cards = 3 }: { cards?: number }) {
  return (
    <div role="status" aria-live="polite" aria-label="Loading items" className="grid gap-4">
      {Array.from({ length: cards }).map((_, idx) => (
        <div key={idx} className="aegis-card grid gap-5 p-5 lg:grid-cols-[210px_1fr]">
          <Skeleton className="h-44 w-full" />
          <div className="space-y-3">
            <div className="flex items-center justify-between gap-3">
              <Skeleton className="h-5 w-48" />
              <Skeleton className="h-6 w-24 rounded-full" />
            </div>
            <Skeleton className="h-4 w-full" />
            <Skeleton className="h-4 w-3/4" />
            <Skeleton className="h-14 w-full" />
            <div className="flex gap-2">
              <Skeleton className="h-8 w-32" />
              <Skeleton className="h-8 w-24" />
              <Skeleton className="h-8 w-28" />
            </div>
          </div>
        </div>
      ))}
    </div>
  );
}
