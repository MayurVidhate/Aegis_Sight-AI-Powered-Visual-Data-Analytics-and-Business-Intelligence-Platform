import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Activity, AlertCircle, ArrowRight, Building2, Loader2, Lock, Mail } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import type { AuthToken, Membership } from "../types";

export function LoginPage() {
  const { login, applyAuthSession } = useAuth();
  const navigate = useNavigate();

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const [pendingSession, setPendingSession] = useState<AuthToken | null>(null);
  const [choices, setChoices] = useState<Membership[]>([]);
  const [switchingOrgId, setSwitchingOrgId] = useState<number | null>(null);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const res = await login(email, password);
      if (res.requires_org_selection && res.memberships && res.memberships.length > 1) {
        const active = res.memberships.filter((m) => m.organization_status === "active");
        if (active.length > 1) {
          setPendingSession(res);
          setChoices(active);
          return;
        }
      }
      navigate("/");
    } catch (err: unknown) {
      if (err instanceof Error) {
        setError(err.message);
      } else {
        setError("Invalid email or password.");
      }
    } finally {
      setLoading(false);
    }
  };

  const handleSelectOrg = async (orgId: number) => {
    setError(null);
    setSwitchingOrgId(orgId);
    try {
      await login(email, password, orgId);
      navigate("/");
    } catch (err) {
      if (pendingSession) {
        await applyAuthSession(pendingSession);
      }
      setError(err instanceof Error ? err.message : "Could not enter the selected organization.");
    } finally {
      setSwitchingOrgId(null);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-gradient-to-br from-teal-50/70 via-[#f6f8fb] to-violet-50/70 px-4 py-12">
      <div className="w-full max-w-md">
        <div className="mb-8 text-center">
          <div className="mx-auto mb-3 flex h-14 w-14 items-center justify-center rounded-2xl bg-gradient-to-br from-teal-500 to-emerald-600 text-white shadow-lg shadow-teal-500/25">
            <Activity className="h-7 w-7" />
          </div>
          <h1 className="font-display text-2xl font-bold tracking-tight text-slate-900">Aegis Sight</h1>
          <p className="mt-1 text-xs font-bold uppercase tracking-[0.2em] text-teal-700">
            Workplace Safety Intelligence
          </p>
        </div>

        <div className="aegis-page-enter rounded-3xl border border-slate-200/90 bg-white p-8 shadow-panel">
          {choices.length > 0 ? (
            <>
              <h2 className="mb-1 text-xl font-bold text-slate-900">Select Organization</h2>
              <p className="mb-6 text-sm text-slate-600">
                Your account belongs to multiple organizations. Choose the workspace to open.
              </p>

              {error && (
                <div
                  role="alert"
                  className="mb-5 flex items-start gap-3 rounded-xl border border-rose-200 bg-rose-50 p-3.5 text-sm text-rose-800"
                >
                  <AlertCircle className="h-5 w-5 shrink-0 text-rose-600" aria-hidden="true" />
                  <span>{error}</span>
                </div>
              )}

              <div className="space-y-2.5">
                {choices.map((m) => (
                  <button
                    key={m.id}
                    type="button"
                    disabled={switchingOrgId !== null}
                    onClick={() => handleSelectOrg(m.organization_id)}
                    className="aegis-focus-ring flex w-full items-center justify-between rounded-2xl border border-slate-200 bg-slate-50/70 p-4 text-left transition hover:border-teal-300 hover:bg-teal-50/50 disabled:opacity-60"
                  >
                    <div className="flex min-w-0 items-center gap-3">
                      <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-white text-teal-600 shadow-sm ring-1 ring-slate-200">
                        <Building2 className="h-5 w-5" />
                      </div>
                      <div className="min-w-0">
                        <p className="truncate text-sm font-semibold text-slate-900">
                          {m.organization_name}
                        </p>
                        <p className="text-xs font-medium text-slate-500">{m.role_label}</p>
                      </div>
                    </div>
                    {switchingOrgId === m.organization_id ? (
                      <Loader2 className="h-4 w-4 shrink-0 animate-spin text-teal-600" />
                    ) : (
                      <ArrowRight className="h-4 w-4 shrink-0 text-slate-400" />
                    )}
                  </button>
                ))}
              </div>

              <button
                type="button"
                onClick={() => {
                  setChoices([]);
                  setPendingSession(null);
                  setError(null);
                }}
                className="mt-5 w-full text-center text-xs font-semibold text-slate-500 hover:text-slate-800"
              >
                Use a different account
              </button>
            </>
          ) : (
            <>
              <h2 className="mb-1 text-xl font-bold text-slate-900">Sign In</h2>
              <p className="mb-6 text-sm text-slate-600">
                Access your organization's safety monitoring and intelligence workspace
              </p>

              {error && (
                <div
                  role="alert"
                  className="mb-5 flex items-start gap-3 rounded-xl border border-rose-200 bg-rose-50 p-3.5 text-sm text-rose-800"
                >
                  <AlertCircle className="h-5 w-5 shrink-0 text-rose-600" aria-hidden="true" />
                  <span>{error}</span>
                </div>
              )}

              <form onSubmit={handleSubmit} className="space-y-4">
                <div>
                  <label className="mb-1.5 block text-xs font-semibold text-slate-700">Email Address</label>
                  <div className="relative">
                    <Mail className="absolute left-3.5 top-3 h-4 w-4 text-slate-400" />
                    <input
                      type="email"
                      required
                      value={email}
                      onChange={(e) => setEmail(e.target.value)}
                      placeholder="safety.officer@company.com"
                      className="aegis-input pl-10"
                    />
                  </div>
                </div>

                <div>
                  <div className="mb-1.5 flex items-center justify-between">
                    <label className="text-xs font-semibold text-slate-700">Password</label>
                    <Link
                      to="/forgot-password"
                      className="text-xs font-semibold text-teal-700 transition hover:text-teal-800 hover:underline"
                    >
                      Forgot password?
                    </Link>
                  </div>
                  <div className="relative">
                    <Lock className="absolute left-3.5 top-3 h-4 w-4 text-slate-400" />
                    <input
                      type="password"
                      required
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                      placeholder="••••••••••••"
                      className="aegis-input pl-10"
                    />
                  </div>
                </div>

                <button type="submit" disabled={loading} className="aegis-btn-primary mt-2 w-full py-3">
                  {loading ? (
                    <>
                      <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                      <span>Authenticating...</span>
                    </>
                  ) : (
                    <>
                      <span>Sign In</span>
                      <ArrowRight className="h-4 w-4" aria-hidden="true" />
                    </>
                  )}
                </button>
              </form>

              <div className="mt-6 border-t border-slate-200/80 pt-5 text-center text-xs text-slate-600">
                Setting up a new company?{" "}
                <Link
                  to="/register"
                  className="font-semibold text-teal-700 hover:text-teal-800 hover:underline"
                >
                  Register Organization
                </Link>
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
