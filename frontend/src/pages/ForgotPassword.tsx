import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { Activity, AlertCircle, ArrowLeft, CheckCircle2, ExternalLink, Mail } from "lucide-react";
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
    <div className="flex min-h-screen items-center justify-center bg-[#070d18] px-4 py-12">
      <div className="w-full max-w-md">
        {/* Brand Header */}
        <div className="mb-8 text-center">
          <div className="mx-auto mb-3 flex h-14 w-14 items-center justify-center rounded-2xl bg-gradient-to-tr from-purple-600 to-cyan-500 shadow-lg shadow-purple-900/30">
            <Activity className="h-7 w-7 text-white" />
          </div>
          <h1 className="text-2xl font-bold tracking-tight text-white">AEGIS SIGHT</h1>
          <p className="mt-1 text-xs uppercase tracking-[0.25em] text-purple-400 font-semibold">
            Password Recovery
          </p>
        </div>

        {/* Card */}
        <div className="rounded-2xl border border-purple-500/20 bg-navy-900/90 p-8 shadow-2xl backdrop-blur-md">
          <h2 className="mb-1 text-xl font-semibold text-white">Reset Password</h2>
          <p className="mb-6 text-sm text-slate-400">
            Enter your work email address to receive secure reset instructions.
          </p>

          {error && (
            <div className="mb-5 flex items-start gap-3 rounded-xl border border-red-500/30 bg-red-500/10 p-3.5 text-sm text-red-300">
              <AlertCircle className="h-5 w-5 shrink-0 text-red-400" />
              <span>{error}</span>
            </div>
          )}

          {successMessage && (
            <div className="mb-5 space-y-3 rounded-xl border border-emerald-500/30 bg-emerald-500/10 p-4 text-sm text-emerald-200">
              <div className="flex items-start gap-3">
                <CheckCircle2 className="h-5 w-5 shrink-0 text-emerald-400" />
                <span>{successMessage}</span>
              </div>
              {resetUrl && (
                <div className="mt-3 rounded-lg border border-purple-500/30 bg-purple-950/60 p-3 text-xs">
                  <p className="font-semibold text-purple-300">Development Mode Direct Reset Link:</p>
                  <a
                    href={resetUrl}
                    className="mt-1.5 flex items-center gap-1.5 break-all text-cyan-300 hover:underline"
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
              <label className="mb-1.5 block text-xs font-medium text-slate-300">Email Address</label>
              <div className="relative">
                <Mail className="absolute left-3.5 top-3 h-4 w-4 text-slate-400" />
                <input
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="safety.officer@site.com"
                  className="w-full rounded-xl border border-white/10 bg-navy-950 py-2.5 pl-10 pr-3 text-sm text-white placeholder-slate-500 focus:border-purple-500 focus:outline-none focus:ring-1 focus:ring-purple-500"
                />
              </div>
            </div>

            <button
              type="submit"
              disabled={loading}
              className="mt-2 flex w-full items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-purple-600 to-indigo-600 py-2.5 text-sm font-semibold text-white shadow-lg shadow-purple-900/40 transition hover:from-purple-500 hover:to-indigo-500 disabled:opacity-50"
            >
              {loading ? "Sending..." : "Send Reset Link"}
            </button>
          </form>

          <div className="mt-6 border-t border-white/10 pt-4 text-center">
            <Link
              to="/login"
              className="inline-flex items-center gap-2 text-xs font-medium text-slate-400 hover:text-white transition"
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
