import type { ReactNode } from "react";

export function EmptyState({
  title,
  children,
}: {
  title: string;
  children: ReactNode;
}) {
  return (
    <div className="rounded-2xl border border-dashed border-cyan-500/20 bg-navy-800/40 px-6 py-12 text-center">
      <h3 className="text-base font-semibold text-cyan-100">{title}</h3>
      <p className="mx-auto mt-2 max-w-xl text-sm text-slate-400">{children}</p>
    </div>
  );
}

export function ErrorBanner({ message }: { message: string }) {
  return (
    <div className="rounded-xl border border-red-400/30 bg-red-500/10 px-4 py-3 text-sm text-red-200">
      {message}
    </div>
  );
}

export function LoadingBlock({ label = "Loading…" }: { label?: string }) {
  return (
    <div className="flex items-center gap-3 rounded-2xl border border-white/5 bg-navy-800/60 px-4 py-6 text-sm text-slate-300">
      <span className="h-4 w-4 animate-spin rounded-full border-2 border-cyan-300 border-t-transparent" />
      {label}
    </div>
  );
}
