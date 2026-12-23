import { useEffect, useState, type FormEvent } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import {
  Activity,
  AlertCircle,
  ArrowRight,
  Building2,
  CheckCircle2,
  Loader2,
  Lock,
  User,
} from "lucide-react";
import { api } from "../api";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";
import type { InvitationPreview } from "../types";

export function AcceptInvitationPage() {
  const [searchParams] = useSearchParams();
  const token = searchParams.get("token") || "";
  const { applyAuthSession, user } = useAuth();
  const navigate = useNavigate();
  const toast = useToast();

  const [preview, setPreview] = useState<InvitationPreview | null>(null);
  const [loadingPreview, setLoadingPreview] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [fullName, setFullName] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    let active = true;
    if (!token) {
      setError("Invitation token is missing from the link.");
      setLoadingPreview(false);
      return;
    }
    api.organizations
      .previewInvitation(token)
      .then((data) => {
        if (active) setPreview(data);
      })
      .catch((err) => {
        if (active) setError(err instanceof Error ? err.message : "Invalid or expired invitation.");
      })
      .finally(() => {
        if (active) setLoadingPreview(false);
      });
    return () => {
      active = false;
    };
  }, [token]);

  const isSignedInAsInvited =
    Boolean(preview && user) && user!.email.toLowerCase() === preview!.email.toLowerCase();

  const handleAccept = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      const res = await api.organizations.acceptInvitation({
        token,
        full_name: preview?.account_exists ? undefined : fullName.trim(),
        password: isSignedInAsInvited ? undefined : password,
      });
      await applyAuthSession(res);
      toast.success(`Joined ${preview?.organization_name || "organization"}!`);
      navigate("/");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not accept invitation.");
    } finally {
      setSubmitting(false);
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
            Team Invitation
          </p>
        </div>

        <div className="aegis-page-enter rounded-3xl border border-slate-200/90 bg-white p-8 shadow-panel">
          {loadingPreview ? (
            <div className="flex flex-col items-center gap-3 py-8 text-sm text-slate-500">
              <Loader2 className="h-6 w-6 animate-spin text-teal-600" />
              <span>Verifying invitation...</span>
            </div>
          ) : error && !preview ? (
            <div className="text-center">
              <div className="mx-auto mb-4 flex h-12 w-12 items-center justify-center rounded-full bg-rose-50 text-rose-600">
                <AlertCircle className="h-6 w-6" />
              </div>
              <h2 className="text-lg font-bold text-slate-900">Invitation Unavailable</h2>
              <p className="mt-2 text-sm text-slate-600">{error}</p>
              <Link to="/login" className="aegis-btn-primary mt-6 inline-flex">
                Go to Sign In
              </Link>
            </div>
          ) : preview ? (
            <form onSubmit={handleAccept} className="space-y-4">
              <div className="rounded-2xl border border-teal-200/80 bg-teal-50/60 p-4">
                <div className="flex items-center gap-3">
                  <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-teal-600 text-white">
                    <Building2 className="h-5 w-5" />
                  </div>
                  <div className="min-w-0">
                    <p className="truncate text-sm font-bold text-slate-900">
                      {preview.organization_name}
                    </p>
                    <p className="text-xs text-teal-800">
                      Invited as <span className="font-semibold">{preview.role_label}</span>
                    </p>
                  </div>
                </div>
                <p className="mt-2.5 text-xs text-slate-600">
                  Email: <span className="font-medium text-slate-900">{preview.email}</span>
                </p>
              </div>

              {error && (
                <div
                  role="alert"
                  className="flex items-start gap-3 rounded-xl border border-rose-200 bg-rose-50 p-3.5 text-sm text-rose-800"
                >
                  <AlertCircle className="h-5 w-5 shrink-0 text-rose-600" />
                  <span>{error}</span>
                </div>
              )}

              {preview.account_exists ? (
                isSignedInAsInvited ? (
                  <div className="flex items-start gap-2.5 rounded-xl border border-slate-200 bg-slate-50 p-3.5 text-xs text-slate-700">
                    <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-600" />
                    <span>
                      You are signed in as <strong>{preview.email}</strong>. Click below to join
                      this organization with your current account.
                    </span>
                  </div>
                ) : (
                  <>
                    <div className="flex items-start gap-2.5 rounded-xl border border-slate-200 bg-slate-50 p-3.5 text-xs text-slate-700">
                      <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-600" />
                      <span>
                        An account already exists for <strong>{preview.email}</strong>. Enter your
                        account password to confirm and join this organization.
                      </span>
                    </div>
                    <div>
                      <label className="mb-1.5 block text-xs font-semibold text-slate-700">
                        Account Password
                      </label>
                      <div className="relative">
                        <Lock className="absolute left-3.5 top-3 h-4 w-4 text-slate-400" />
                        <input
                          type="password"
                          required
                          value={password}
                          onChange={(e) => setPassword(e.target.value)}
                          placeholder="Enter your existing password"
                          className="aegis-input pl-10"
                        />
                      </div>
                    </div>
                  </>
                )
              ) : (
                <>
                  <div>
                    <label className="mb-1.5 block text-xs font-semibold text-slate-700">
                      Full Name
                    </label>
                    <div className="relative">
                      <User className="absolute left-3.5 top-3 h-4 w-4 text-slate-400" />
                      <input
                        type="text"
                        required
                        value={fullName}
                        onChange={(e) => setFullName(e.target.value)}
                        placeholder="Alex Morgan"
                        className="aegis-input pl-10"
                      />
                    </div>
                  </div>
                  <div>
                    <label className="mb-1.5 block text-xs font-semibold text-slate-700">
                      Create Password
                    </label>
                    <div className="relative">
                      <Lock className="absolute left-3.5 top-3 h-4 w-4 text-slate-400" />
                      <input
                        type="password"
                        required
                        value={password}
                        onChange={(e) => setPassword(e.target.value)}
                        placeholder="Min. 8 chars with letter & number"
                        className="aegis-input pl-10"
                      />
                    </div>
                  </div>
                </>
              )}

              <button type="submit" disabled={submitting} className="aegis-btn-primary w-full py-3">
                {submitting ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin" />
                    <span>Joining Organization...</span>
                  </>
                ) : (
                  <>
                    <span>Accept &amp; Join</span>
                    <ArrowRight className="h-4 w-4" />
                  </>
                )}
              </button>
            </form>
          ) : null}
        </div>
      </div>
    </div>
  );
}
