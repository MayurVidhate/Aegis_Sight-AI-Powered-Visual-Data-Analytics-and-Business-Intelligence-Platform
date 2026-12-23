import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { Activity, AlertCircle, ArrowLeft, CheckCircle2, ExternalLink, Loader2, Mail } from "lucide-react";
import { api } from "../api";

export function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [successMessage, setSuccessMessage] = useState<string | null>(null);
  const [resetUrl, setResetUrl] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setSuccessMessage(null);
    setResetUrl(null);
    setLoading(true);

    try {
      const res = await api.auth.forgotPassword(email);
      setSuccessMessage(res.message);
      if (res.reset_url) {
        setResetUrl(res.reset_url);
      }
    } catch (err: unknown) {
      if (err instanceof Error) {
        setError(err.message);
      } else {
        setError("Failed to request password reset.");
      }
    } finally {
      setLoading(false);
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
            Password Recovery
          </p>
        </div>

        <div className="aegis-page-enter rounded-3xl border border-slate-200/90 bg-white p-8 shadow-panel">
          <h2 className="mb-1 text-xl font-bold text-slate-900">Reset Password</h2>
          <p className="mb-6 text-sm text-slate-600">
            Enter your work email address to receive secure reset instructions.
          </p>

          {error && (
            <div role="alert" className="mb-5 flex items-start gap-3 rounded-xl border border-rose-200 bg-rose-50 p-3.5 text-sm text-rose-800">
              <AlertCircle className="h-5 w-5 shrink-0 text-rose-600" aria-hidden="true" />
              <span>{error}</span>
            </div>
          )}

          {successMessage && (
            <div className="mb-5 space-y-3 rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-800">
              <div className="flex items-start gap-3">
                <CheckCircle2 className="h-5 w-5 shrink-0 text-emerald-700" />
                <span>{successMessage}</span>
              </div>
              {resetUrl && (
                <div className="mt-3 rounded-lg border border-teal-200 bg-white p-3 text-xs">
                  <p className="font-semibold text-teal-800">Development Mode Direct Reset Link:</p>
                  <a
                    href={resetUrl}
                    className="mt-1.5 flex items-center gap-1.5 break-all text-teal-700 hover:underline"
                  >
                    <span>{resetUrl}</span>
                    <ExternalLink className="h-3.5 w-3.5 shrink-0" />
                  </a>
                </div>
              )}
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
                  placeholder="safety.officer@site.com"
                  className="aegis-input pl-10"
                />
              </div>
            </div>

            <button type="submit" disabled={loading} className="aegis-btn-primary mt-2 w-full py-2.5">
              {loading ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                  <span>Sending...</span>
                </>
              ) : (
                <span>Send Reset Link</span>
              )}
            </button>
          </form>

          <div className="mt-6 border-t border-slate-200/80 pt-4 text-center">
            <Link
              to="/login"
              className="inline-flex items-center gap-2 text-xs font-semibold text-slate-600 transition hover:text-teal-700"
            >
              <ArrowLeft className="h-3.5 w-3.5" />
              Back to Sign In
            </Link>
          </div>
        </div>
      </div>
    </div>
  );
}
