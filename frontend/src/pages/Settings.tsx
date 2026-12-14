import { CheckCircle2, Cpu, ShieldCheck, Sliders, User as UserIcon } from "lucide-react";
import { type FormEvent, useEffect, useState } from "react";
import { api } from "../api";
import { ErrorBanner, LoadingBlock } from "../components/EmptyState";
import { PageHeader } from "../components/PageHeader";
import { StatusBadge } from "../components/StatusBadge";
import { useAuth } from "../context/AuthContext";
import type { AppSettings, SafetyRule } from "../types";

export function SettingsPage() {
  const { user, isAuthenticated, updateProfile } = useAuth();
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
      setCurrentPass("");
      setNewPass("");
    } catch (err) {
      setProfileErr(err instanceof Error ? err.message : "Profile update failed.");
    } finally {
      setProfileLoading(false);
    }
  }

  async function saveSettings(event: FormEvent) {
    event.preventDefault();
    if (!settings) return;
    setError("");
    setSaved("");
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
      setRules(await api.rules());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Save failed");
    }
  }

  async function toggleRule(rule: SafetyRule) {
    const next = await api.patchRule(rule.id, { enabled: !rule.enabled });
    setRules((prev) => prev.map((item) => (item.id === rule.id ? next : item)));
  }

  async function saveAliases(rule: SafetyRule, value: string) {
    const aliases = value
      .split(",")
      .map((part) => part.trim())
      .filter(Boolean);
    const next = await api.patchRule(rule.id, { class_aliases: aliases });
    setRules((prev) => prev.map((item) => (item.id === rule.id ? next : item)));
  }

  if (!settings) {
    return error ? <ErrorBanner message={error} /> : <LoadingBlock label="Loading configuration..." />;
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
        <section className="rounded-2xl border border-violet-200/80 bg-gradient-to-br from-violet-50/50 via-white to-white p-6 shadow-card">
          <div className="flex items-center gap-2.5">
            <span className="flex h-8 w-8 items-center justify-center rounded-xl bg-violet-100 text-violet-700">
              <UserIcon className="h-4 w-4" />
            </span>
            <div>
              <h2 className="text-sm font-bold text-slate-900">Officer Account Profile & Security</h2>
              <p className="text-xs text-slate-600">
                Signed in as <strong className="text-violet-800">{user.email}</strong> · Role: Safety Reviewer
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
                className="inline-flex items-center justify-center rounded-xl bg-violet-600 px-4 py-2.5 text-xs font-semibold text-white shadow-sm shadow-violet-600/20 transition hover:bg-violet-700 disabled:opacity-50"
              >
                {profileLoading ? "Updating Profile..." : "Update Account Profile"}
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
      <div className="aegis-card p-5">
        <div className="flex items-center gap-2.5">
          <span className="flex h-8 w-8 items-center justify-center rounded-xl bg-sky-100 text-sky-700">
            <Cpu className="h-4 w-4" />
          </span>
          <div>
            <h2 className="text-sm font-bold text-slate-900">YOLO Model Status</h2>
            <p className="text-xs text-slate-600">{settings.model.message}</p>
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
      <form onSubmit={saveSettings} className="aegis-card p-6 space-y-5">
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
          <button type="submit" className="aegis-btn-primary">
            Save detection settings
          </button>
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
                    onClick={() => toggleRule(rule)}
                    className={`rounded-xl border px-3 py-1.5 text-xs font-semibold transition ${
                      rule.enabled
                        ? "border-emerald-200 bg-emerald-50 text-emerald-800 hover:bg-emerald-100"
                        : "border-slate-200 bg-slate-100 text-slate-600 hover:bg-slate-200"
                    }`}
                  >
                    {rule.enabled ? "Enabled" : "Disabled"}
                  </button>
                </div>
              </div>
              <label className="mt-3 block text-xs font-semibold text-slate-600">
                Class aliases (must match the model names)
                <input
                  defaultValue={rule.class_aliases.join(", ")}
                  onBlur={(e) => saveAliases(rule, e.target.value)}
                  className="aegis-input mt-1.5 font-mono text-xs"
                />
              </label>
            </article>
          ))}
        </div>
      </section>
    </div>
  );
}
