import { CheckCircle2, Cpu, Loader2, ShieldCheck, Sliders, User as UserIcon } from "lucide-react";
import { type FormEvent, useEffect, useState } from "react";
import { api } from "../api";
import { ErrorBanner } from "../components/EmptyState";
import { PageHeader } from "../components/PageHeader";
import { Skeleton } from "../components/Skeleton";
import { StatusBadge } from "../components/StatusBadge";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";
import type { AppSettings, SafetyRule } from "../types";

export function SettingsPage() {
  const { user, isAuthenticated, updateProfile, activeOrganization, activeRole, hasPermission } = useAuth();
  const canUpdateSettings = hasPermission("settings:update");
  const canUpdateRules = hasPermission("rules:update");
  const roleLabelMap: Record<string, string> = {
    org_admin: "Organization Admin",
    safety_officer: "Safety Officer",
    supervisor: "Supervisor",
    viewer: "Viewer",
  };
  const roleLabel = activeRole ? roleLabelMap[activeRole] ?? activeRole : "Member";
  const toast = useToast();
  const [profileName, setProfileName] = useState("");
  const [currentPass, setCurrentPass] = useState("");
  const [newPass, setNewPass] = useState("");
  const [profileMsg, setProfileMsg] = useState("");
  const [profileErr, setProfileErr] = useState("");
  const [profileLoading, setProfileLoading] = useState(false);

  const [settings, setSettings] = useState<AppSettings | null>(null);
  const [rules, setRules] = useState<SafetyRule[]>([]);
  const [error, setError] = useState("");
  const [saved, setSaved] = useState("");
  const [savingSettings, setSavingSettings] = useState(false);
  const [togglingRuleId, setTogglingRuleId] = useState<number | null>(null);

  useEffect(() => {
    if (user?.full_name) {
      setProfileName(user.full_name);
    }
  }, [user]);

  async function load() {
    try {
      const [nextSettings, nextRules] = await Promise.all([api.settings(), api.rules()]);
      setSettings(nextSettings);
      setRules(nextRules);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load settings");
    }
  }

  useEffect(() => {
    load();
  }, []);

  async function handleUpdateProfile(e: FormEvent) {
    e.preventDefault();
    setProfileErr("");
    setProfileMsg("");
    setProfileLoading(true);
    try {
      await updateProfile(
        profileName || undefined,
        currentPass || undefined,
        newPass || undefined
      );
      setProfileMsg("Profile updated successfully.");
      toast.success("Account profile updated.");
      setCurrentPass("");
      setNewPass("");
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Profile update failed.";
      setProfileErr(msg);
      toast.error(msg);
    } finally {
      setProfileLoading(false);
    }
  }

  async function saveSettings(event: FormEvent) {
    event.preventDefault();
    if (!settings || savingSettings) return;
    setError("");
    setSaved("");
    setSavingSettings(true);
    try {
      const next = await api.updateSettings({
        model_path: settings.model_path,
        confidence_threshold: settings.confidence_threshold,
        iou_threshold: settings.iou_threshold,
        video_sample_fps: settings.video_sample_fps,
        max_video_frames: settings.max_video_frames,
        max_upload_mb: settings.max_upload_mb,
      });
      setSettings(next);
      setSaved("Settings saved successfully.");
      toast.success("Detection settings saved.");
      setRules(await api.rules());
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Save failed";
      setError(msg);
      toast.error(msg);
    } finally {
      setSavingSettings(false);
    }
  }

  async function toggleRule(rule: SafetyRule) {
    if (togglingRuleId === rule.id) return;
    setTogglingRuleId(rule.id);
    try {
      const next = await api.patchRule(rule.id, { enabled: !rule.enabled });
      setRules((prev) => prev.map((item) => (item.id === rule.id ? next : item)));
      toast.info(`${next.name} ${next.enabled ? "enabled" : "disabled"}.`);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Failed to update rule.");
    } finally {
      setTogglingRuleId(null);
    }
  }

  async function saveAliases(rule: SafetyRule, value: string) {
    const aliases = value
      .split(",")
      .map((part) => part.trim())
      .filter(Boolean);
    try {
      const next = await api.patchRule(rule.id, { class_aliases: aliases });
      setRules((prev) => prev.map((item) => (item.id === rule.id ? next : item)));
      toast.success(`Updated aliases for ${next.name}.`);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Failed to save aliases.");
    }
  }

  if (!settings) {
    if (error) return <ErrorBanner message={error} />;
    return (
      <div role="status" aria-live="polite" aria-label="Loading configuration" className="space-y-6">
        <div className="space-y-2">
          <Skeleton className="h-5 w-28 rounded-full" />
          <Skeleton className="h-8 w-52" />
          <Skeleton className="h-4 w-80 max-w-full" />
        </div>
        <div className="aegis-card space-y-4 p-6">
          <Skeleton className="h-5 w-48" />
          <div className="grid gap-4 md:grid-cols-3">
            <Skeleton className="h-10 w-full" />
            <Skeleton className="h-10 w-full" />
            <Skeleton className="h-10 w-full" />
          </div>
          <Skeleton className="h-10 w-44" />
        </div>
        <div className="aegis-card space-y-4 p-6">
          <Skeleton className="h-5 w-52" />
          <Skeleton className="h-10 w-full" />
          <div className="grid gap-4 md:grid-cols-2">
            <Skeleton className="h-20 w-full" />
            <Skeleton className="h-20 w-full" />
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Configuration"
        title="System Settings"
        description="Configure YOLO detection thresholds, class mappings, and reviewer account credentials."
      />

      {/* Account Profile & Security Section */}
      {isAuthenticated && user && (
        <section className="rounded-2xl border border-violet-200/80 bg-gradient-to-br from-violet-50/50 via-white to-white p-4 shadow-card sm:p-6">
          <div className="flex items-center gap-2.5">
            <span className="flex h-8 w-8 items-center justify-center rounded-xl bg-violet-100 text-violet-700">
              <UserIcon className="h-4 w-4" />
            </span>
            <div>
              <h2 className="text-sm font-bold text-slate-900">Officer Account Profile & Security</h2>
              <p className="text-xs text-slate-600">
                Signed in as <strong className="text-violet-800">{user.email}</strong>
                {activeOrganization ? (
                  <>
                    {" "}· Organization: <strong className="text-slate-800">{activeOrganization.name}</strong>
                  </>
                ) : null}{" "}
                · Role: <strong className="text-teal-700">{roleLabel}</strong>
              </p>
            </div>
          </div>

          {profileMsg && (
            <div className="mt-4 flex items-center gap-2 rounded-xl border border-emerald-200 bg-emerald-50 p-3 text-xs font-medium text-emerald-800">
              <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-600" />
              <span>{profileMsg}</span>
            </div>
          )}

          {profileErr && (
            <div className="mt-4 rounded-xl border border-rose-200 bg-rose-50 p-3 text-xs font-medium text-rose-800">
              {profileErr}
            </div>
          )}

          <form onSubmit={handleUpdateProfile} className="mt-4 grid gap-4 md:grid-cols-3">
            <label className="text-xs font-semibold text-slate-700">
              Full Name
              <input
                type="text"
                value={profileName}
                onChange={(e) => setProfileName(e.target.value)}
                className="aegis-input mt-1.5"
                placeholder="Officer Name"
              />
            </label>

            <label className="text-xs font-semibold text-slate-700">
              Current Password (to change)
              <input
                type="password"
                value={currentPass}
                onChange={(e) => setCurrentPass(e.target.value)}
                className="aegis-input mt-1.5"
                placeholder="Current password"
              />
            </label>

            <label className="text-xs font-semibold text-slate-700">
              New Password
              <input
                type="password"
                value={newPass}
                onChange={(e) => setNewPass(e.target.value)}
                className="aegis-input mt-1.5"
                placeholder="Minimum 8 characters"
              />
            </label>

            <div className="md:col-span-3">
              <button
                type="submit"
                disabled={profileLoading}
                className="aegis-focus-ring inline-flex w-full items-center justify-center gap-2 rounded-xl bg-violet-600 px-4 py-2.5 text-xs font-semibold text-white shadow-sm shadow-violet-600/20 transition-all duration-150 hover:bg-violet-700 active:scale-[0.98] disabled:pointer-events-none disabled:opacity-50 sm:w-auto"
              >
                {profileLoading ? (
                  <>
                    <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                    <span>Updating Profile...</span>
                  </>
                ) : (
                  <span>Update Account Profile</span>
                )}
              </button>
            </div>
          </form>
        </section>
      )}

      {error ? <ErrorBanner message={error} /> : null}
      {saved ? (
        <div className="flex items-center gap-2 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm font-medium text-emerald-800">
          <CheckCircle2 className="h-4 w-4 text-emerald-600" />
          <span>{saved}</span>
        </div>
      ) : null}

      {/* YOLO Model Status */}
      <div className="aegis-card p-4 sm:p-5">
        <div className="flex items-start gap-2.5">
          <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-sky-100 text-sky-700">
            <Cpu className="h-4 w-4" />
          </span>
          <div className="min-w-0">
            <h2 className="text-sm font-bold text-slate-900">YOLO Model Status</h2>
            <p className="break-words text-xs text-slate-600">{settings.model.message}</p>
          </div>
        </div>
        <div className="mt-3 flex flex-wrap items-center gap-1.5">
          <span className="text-xs font-semibold text-slate-500">Loaded classes:</span>
          {settings.model.class_names.length ? (
            settings.model.class_names.map((name) => (
              <span
                key={name}
                className="rounded-lg border border-teal-200 bg-teal-50 px-2 py-0.5 font-mono text-xs font-medium text-teal-800"
              >
                {name}
              </span>
            ))
          ) : (
            <span className="font-mono text-xs text-slate-500">none</span>
          )}
        </div>
      </div>

      {/* Detection Settings Form */}
      <form onSubmit={saveSettings} className="aegis-card space-y-5 p-4 sm:p-6">
        <div className="flex items-center gap-2.5 border-b border-slate-200/80 pb-3">
          <span className="flex h-8 w-8 items-center justify-center rounded-xl bg-teal-100 text-teal-700">
            <Sliders className="h-4 w-4" />
          </span>
          <h2 className="text-sm font-bold text-slate-900">Detection & Upload Parameters</h2>
        </div>

        <div className="grid gap-4 md:grid-cols-2">
          <label className="text-xs font-semibold text-slate-700 md:col-span-2">
            Model path (.pt file)
            <input
              type="text"
              value={settings.model_path}
              onChange={(e) => setSettings({ ...settings, model_path: e.target.value })}
              className="aegis-input mt-1.5 font-mono"
            />
          </label>
          <label className="rounded-xl border border-slate-200/80 bg-slate-50/70 p-3.5 text-xs font-semibold text-slate-700">
            <div className="flex items-center justify-between">
              <span>Confidence threshold</span>
              <span className="rounded-md bg-white px-2 py-0.5 font-mono text-teal-700 ring-1 ring-slate-200">
                {settings.confidence_threshold}
              </span>
            </div>
            <input
              type="range"
              min={0.1}
              max={0.9}
              step={0.05}
              value={settings.confidence_threshold}
              onChange={(e) => setSettings({ ...settings, confidence_threshold: Number(e.target.value) })}
              className="mt-3 w-full accent-teal-600"
            />
          </label>
          <label className="rounded-xl border border-slate-200/80 bg-slate-50/70 p-3.5 text-xs font-semibold text-slate-700">
            <div className="flex items-center justify-between">
              <span>IoU threshold</span>
              <span className="rounded-md bg-white px-2 py-0.5 font-mono text-teal-700 ring-1 ring-slate-200">
                {settings.iou_threshold}
              </span>
            </div>
            <input
              type="range"
              min={0.1}
              max={0.9}
              step={0.05}
              value={settings.iou_threshold}
              onChange={(e) => setSettings({ ...settings, iou_threshold: Number(e.target.value) })}
              className="mt-3 w-full accent-teal-600"
            />
          </label>
          <label className="text-xs font-semibold text-slate-700">
            Video sampling (FPS)
            <input
              type="number"
              min={0.2}
              max={5}
              step={0.2}
              value={settings.video_sample_fps}
              onChange={(e) => setSettings({ ...settings, video_sample_fps: Number(e.target.value) })}
              className="aegis-input mt-1.5"
            />
          </label>
          <label className="text-xs font-semibold text-slate-700">
            Max frames per video
            <input
              type="number"
              min={5}
              max={300}
              value={settings.max_video_frames}
              onChange={(e) => setSettings({ ...settings, max_video_frames: Number(e.target.value) })}
              className="aegis-input mt-1.5"
            />
          </label>
          <label className="text-xs font-semibold text-slate-700 md:col-span-2">
            Max upload (MB)
            <input
              type="number"
              min={1}
              max={500}
              value={settings.max_upload_mb}
              onChange={(e) => setSettings({ ...settings, max_upload_mb: Number(e.target.value) })}
              className="aegis-input mt-1.5"
            />
          </label>
        </div>

        <div>
          {canUpdateSettings ? (
            <button type="submit" disabled={savingSettings} className="aegis-btn-primary w-full sm:w-auto">
              {savingSettings ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                  <span>Saving settings...</span>
                </>
              ) : (
                <span>Save detection settings</span>
              )}
            </button>
          ) : (
            <p className="text-xs font-medium text-slate-500">
              Read-only · Only Organization Admins can modify detection settings.
            </p>
          )}
        </div>
      </form>

      {/* Safety Rules */}
      <section className="space-y-3">
        <div className="flex items-center gap-2">
          <ShieldCheck className="h-4 w-4 text-teal-700" />
          <h2 className="text-sm font-bold text-slate-900">Safety Rules</h2>
        </div>
        <div className="grid gap-3">
          {rules.map((rule) => (
            <article key={rule.id} className="aegis-card p-5">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h3 className="text-sm font-bold text-slate-900">{rule.name}</h3>
                  <p className="mt-0.5 text-xs text-slate-600">{rule.description}</p>
                </div>
                <div className="flex items-center gap-2">
                  {rule.class_available === false ? <StatusBadge value="needs_review" /> : null}
                  {rule.class_available === true ? <StatusBadge value="cleared" /> : null}
                  <button
                    type="button"
                    disabled={!canUpdateRules || togglingRuleId === rule.id}
                    onClick={() => toggleRule(rule)}
                    className={`aegis-focus-ring inline-flex items-center gap-1.5 rounded-xl border px-3 py-1.5 text-xs font-semibold transition-all duration-150 active:scale-[0.98] disabled:pointer-events-none disabled:opacity-50 ${
                      rule.enabled
                        ? "border-emerald-200 bg-emerald-50 text-emerald-800 hover:bg-emerald-100"
                        : "border-slate-200 bg-slate-100 text-slate-600 hover:bg-slate-200"
                    }`}
                  >
                    {togglingRuleId === rule.id ? (
                      <Loader2 className="h-3 w-3 animate-spin" aria-hidden="true" />
                    ) : null}
                    {rule.enabled ? "Enabled" : "Disabled"}
                  </button>
                </div>
              </div>
              <label className="mt-3 block text-xs font-semibold text-slate-600">
                Class aliases (must match the model names)
                <input
                  disabled={!canUpdateRules}
                  defaultValue={rule.class_aliases.join(", ")}
                  onBlur={(e) => canUpdateRules && saveAliases(rule, e.target.value)}
                  className="aegis-input mt-1.5 font-mono text-xs disabled:bg-slate-100 disabled:text-slate-500"
                />
              </label>
            </article>
          ))}
        </div>
      </section>
    </div>
  );
}
