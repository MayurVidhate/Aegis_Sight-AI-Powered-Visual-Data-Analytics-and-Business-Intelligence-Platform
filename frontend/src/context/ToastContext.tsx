import { AlertCircle, AlertTriangle, CheckCircle2, Info, X } from "lucide-react";
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";

export type ToastVariant = "success" | "error" | "warning" | "info";

export type ToastOptions = {
  title?: string;
  message: string;
  variant?: ToastVariant;
  durationMs?: number;
};

type ToastItem = Required<Pick<ToastOptions, "message" | "variant">> & {
  id: string;
  title?: string;
  durationMs: number;
  exiting?: boolean;
};

type ToastApi = {
  show: (options: ToastOptions) => string;
  success: (message: string, title?: string) => string;
  error: (message: string, title?: string) => string;
  warning: (message: string, title?: string) => string;
  info: (message: string, title?: string) => string;
  dismiss: (id: string) => void;
};

const ToastContext = createContext<ToastApi | undefined>(undefined);

const VARIANT_STYLES: Record<
  ToastVariant,
  {
    container: string;
    iconBox: string;
    title: string;
    Icon: typeof CheckCircle2;
  }
> = {
  success: {
    container: "border-emerald-200 bg-white shadow-panel",
    iconBox: "bg-emerald-50 text-emerald-600 ring-1 ring-emerald-200/80",
    title: "text-emerald-950",
    Icon: CheckCircle2,
  },
  error: {
    container: "border-rose-200 bg-white shadow-panel",
    iconBox: "bg-rose-50 text-rose-600 ring-1 ring-rose-200/80",
    title: "text-rose-950",
    Icon: AlertCircle,
  },
  warning: {
    container: "border-amber-200 bg-white shadow-panel",
    iconBox: "bg-amber-50 text-amber-600 ring-1 ring-amber-200/80",
    title: "text-amber-950",
    Icon: AlertTriangle,
  },
  info: {
    container: "border-sky-200 bg-white shadow-panel",
    iconBox: "bg-sky-50 text-sky-600 ring-1 ring-sky-200/80",
    title: "text-sky-950",
    Icon: Info,
  },
};

function ToastCard({
  toast,
  onDismiss,
}: {
  toast: ToastItem;
  onDismiss: (id: string) => void;
}) {
  const [paused, setPaused] = useState(false);
  const remainingRef = useRef(toast.durationMs);
  const startedAtRef = useRef<number>(Date.now());

  useEffect(() => {
    if (toast.exiting || paused || remainingRef.current <= 0) return;
    startedAtRef.current = Date.now();
    const timer = window.setTimeout(() => {
      onDismiss(toast.id);
    }, remainingRef.current);

    return () => {
      window.clearTimeout(timer);
      const elapsed = Date.now() - startedAtRef.current;
      remainingRef.current = Math.max(0, remainingRef.current - elapsed);
    };
  }, [paused, toast.id, toast.exiting, onDismiss]);

  const style = VARIANT_STYLES[toast.variant];
  const Icon = style.Icon;

  return (
    <div
      role={toast.variant === "error" ? "alert" : "status"}
      aria-live={toast.variant === "error" ? "assertive" : "polite"}
      onMouseEnter={() => setPaused(true)}
      onMouseLeave={() => setPaused(false)}
      onFocus={() => setPaused(true)}
      onBlur={() => setPaused(false)}
      className={`${
        toast.exiting ? "aegis-toast-exit" : "aegis-toast-enter"
      } pointer-events-auto flex w-full max-w-sm items-start gap-3 rounded-2xl border p-3.5 transition-all duration-200 ${style.container}`}
    >
      <div
        className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-xl ${style.iconBox}`}
      >
        <Icon className="h-4 w-4" aria-hidden="true" />
      </div>
      <div className="min-w-0 flex-1 pt-0.5">
        {toast.title ? (
          <p className={`text-xs font-bold ${style.title}`}>{toast.title}</p>
        ) : null}
        <p className="text-xs leading-relaxed text-slate-600">{toast.message}</p>
      </div>
      <button
        type="button"
        onClick={() => onDismiss(toast.id)}
        aria-label="Dismiss notification"
        className="aegis-focus-ring rounded-lg p-1 text-slate-400 transition-colors duration-150 hover:bg-slate-100 hover:text-slate-700 active:scale-95"
      >
        <X className="h-3.5 w-3.5" aria-hidden="true" />
      </button>
    </div>
  );
}

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<ToastItem[]>([]);
  const timersRef = useRef<Record<string, number>>({});

  useEffect(() => {
    const timers = timersRef.current;
    return () => {
      Object.values(timers).forEach((timerId) => window.clearTimeout(timerId));
    };
  }, []);

  const dismiss = useCallback((id: string) => {
    setToasts((prev) => prev.map((item) => (item.id === id ? { ...item, exiting: true } : item)));
    if (timersRef.current[id]) {
      window.clearTimeout(timersRef.current[id]);
    }
    timersRef.current[id] = window.setTimeout(() => {
      setToasts((prev) => prev.filter((item) => item.id !== id));
      delete timersRef.current[id];
    }, 180);
  }, []);

  const show = useCallback(
    ({ title, message, variant = "info", durationMs }: ToastOptions) => {
      const id = `toast-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`;
      const resolvedDuration = durationMs ?? (variant === "error" ? 6000 : 4500);
      setToasts((prev) => [...prev.slice(-3), { id, title, message, variant, durationMs: resolvedDuration }]);
      return id;
    },
    []
  );

  const api = useMemo<ToastApi>(
    () => ({
      show,
      dismiss,
      success: (message, title) => show({ message, title: title ?? "Success", variant: "success" }),
      error: (message, title) => show({ message, title: title ?? "Action failed", variant: "error" }),
      warning: (message, title) => show({ message, title: title ?? "Notice", variant: "warning" }),
      info: (message, title) => show({ message, title: title ?? "Info", variant: "info" }),
    }),
    [show, dismiss]
  );

  return (
    <ToastContext.Provider value={api}>
      {children}
      <div
        aria-label="Notifications"
        className="pointer-events-none fixed right-3 top-3 z-[60] flex w-[calc(100vw-1.5rem)] max-w-sm flex-col gap-2.5 sm:bottom-6 sm:right-6 sm:top-auto sm:w-[calc(100vw-2rem)]"
      >
        {toasts.map((toast) => (
          <ToastCard key={toast.id} toast={toast} onDismiss={dismiss} />
        ))}
      </div>
    </ToastContext.Provider>
  );
}

export function useToast() {
  const context = useContext(ToastContext);
  if (!context) {
    throw new Error("useToast must be used within a ToastProvider");
  }
  return context;
}
