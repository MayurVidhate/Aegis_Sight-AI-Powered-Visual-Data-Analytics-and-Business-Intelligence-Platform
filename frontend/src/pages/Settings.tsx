import { type FormEvent, useEffect, useState } from "react";
import { CheckCircle2, User as UserIcon } from "lucide-react";
import { api } from "../api";
import { ErrorBanner, LoadingBlock } from "../components/EmptyState";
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
      setSaved("Settings saved.");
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
    return error ? <ErrorBanner message={error} /> : <LoadingBlock label="Loading configuration…" />;
  }

  return (
    <div className="space-y-6">
      <header>
        <p className="text-xs uppercase tracking-[0.25em] text-teal-700">Configuration</p>
        <h1 className="mt-1 text-3xl font-semibold text-slate-900">System Settings</h1>
        <p className="mt-1 text-sm text-slate-600">
          Configure YOLO detection thresholds, class mappings, and reviewer account credentials.
        </p>
      </header>

      {/* Account Profile & Security Section */}
      {isAuthenticated && user && (
        <section className="rounded-2xl border border-purple-500/20 bg-white p-5 shadow-sm">
          <div className="flex items-center gap-2">
            <UserIcon className="h-4 w-4 text-purple-700" />
            <h2 className="text-sm font-semibold text-slate-900">Officer Account Profile & Security</h2>
          </div>
          <p className="mt-1 text-xs text-slate-600">
            Signed in as <strong className="text-purple-800">{user.email}</strong> • Role: Safety Reviewer
          </p>

          {profileMsg && (
            <div className="mt-3 flex items-center gap-2 rounded-xl border border-emerald-500/30 bg-emerald-50 p-3 text-xs text-emerald-700">
              <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-700" />
              <span>{profileMsg}</span>
            </div>
          )}

          {profileErr && (
            <div className="mt-3 rounded-xl border border-red-500/30 bg-red-50 p-3 text-xs text-red-700">
              {profileErr}
            </div>
          )}

          <form onSubmit={handleUpdateProfile} className="mt-4 grid gap-4 md:grid-cols-3">
            <label className="text-xs text-slate-600">
              Full Name
              <input
                type="text"
                value={profileName}
                onChange={(e) => setProfileName(e.target.value)}
                className="mt-2 w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm text-slate-900"
                placeholder="Officer Name"
              />
            </label>

            <label className="text-xs text-slate-600">
              Current Password (to change)
              <input
                type="password"
                value={currentPass}
                onChange={(e) => setCurrentPass(e.target.value)}
                className="mt-2 w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm text-slate-900"
                placeholder="Current password"
              />
            </label>

            <label className="text-xs text-slate-600">
              New Password
              <input
                type="password"
                value={newPass}
                onChange={(e) => setNewPass(e.target.value)}
                className="mt-2 w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm text-slate-900"
                placeholder="Minimum 8 characters"
              />
            </label>

            <div className="md:col-span-3">
              <button
                type="submit"
                disabled={profileLoading}
                className="rounded-xl bg-purple-600 px-4 py-2 text-xs font-semibold text-slate-900 shadow-md shadow-purple-200 hover:bg-purple-500 disabled:opacity-50"
              >
                {profileLoading ? "Updating Profile..." : "Update Account Profile"}
              </button>
            </div>
          </form>
        </section>
      )}

      {error ? <ErrorBanner message={error} /> : null}
      {saved ? (
        <div className="rounded-xl border border-teal-500/30 bg-teal-50 px-4 py-2 text-sm text-teal-800">
          {saved}
        </div>
      ) : null}

      <div className="rounded-2xl border border-slate-200 bg-white p-4">
        <h2 className="text-sm font-semibold text-slate-900">YOLO Model Status</h2>
        <p className="mt-1 text-xs text-slate-600">{settings.model.message}</p>
        <p className="mt-2 text-xs text-slate-600">
          Loaded classes:{" "}
          <span className="font-mono text-cyan-700">
            {settings.model.class_names.length ? settings.model.class_names.join(", ") : "none"}
          </span>
        </p>
      </div>

      <form onSubmit={saveSettings} className="grid gap-4 md:grid-cols-2">
        <label className="text-xs text-slate-600 md:col-span-2">
          Model path (.pt file)
          <input
            type="text"
            value={settings.model_path}
            onChange={(e) => setSettings({ ...settings, model_path: e.target.value })}
            className="mt-2 w-full rounded-xl border border-slate-200 bg-white px-3 py-2 font-mono text-sm text-slate-900"
          />
        </label>
        <label className="text-xs text-slate-600">
          Confidence threshold ({settings.confidence_threshold})
          <input
            type="range"
            min={0.1}
            max={0.9}
            step={0.05}
            value={settings.confidence_threshold}
            onChange={(e) => setSettings({ ...settings, confidence_threshold: Number(e.target.value) })}
            className="mt-2 w-full"
          />
        </label>
        <label className="text-xs text-slate-600">
          IoU threshold ({settings.iou_threshold})
          <input
            type="range"
            min={0.1}
            max={0.9}
            step={0.05}
            value={settings.iou_threshold}
            onChange={(e) => setSettings({ ...settings, iou_threshold: Number(e.target.value) })}
            className="mt-2 w-full"
          />
        </label>
        <label className="text-xs text-slate-600">
          Video sampling (FPS)
          <input
            type="number"
            min={0.2}
            max={5}
            step={0.2}
            value={settings.video_sample_fps}
            onChange={(e) => setSettings({ ...settings, video_sample_fps: Number(e.target.value) })}
            className="mt-2 w-full rounded-xl border border-slate-200 bg-white px-3 py-2"
          />
        </label>
        <label className="text-xs text-slate-600">
          Max frames per video
          <input
            type="number"
            min={5}
            max={300}
            value={settings.max_video_frames}
            onChange={(e) => setSettings({ ...settings, max_video_frames: Number(e.target.value) })}
            className="mt-2 w-full rounded-xl border border-slate-200 bg-white px-3 py-2"
          />
        </label>
        <label className="text-xs text-slate-600 md:col-span-2">
          Max upload (MB)
          <input
            type="number"
            min={1}
            max={500}
            value={settings.max_upload_mb}
            onChange={(e) => setSettings({ ...settings, max_upload_mb: Number(e.target.value) })}
            className="mt-2 w-full rounded-xl border border-slate-200 bg-white px-3 py-2"
          />
        </label>
        <div className="md:col-span-2">
          <button type="submit" className="rounded-xl bg-cyan-400 px-4 py-2 text-sm font-semibold text-navy-950">
            Save detection settings
          </button>
        </div>
      </form>

      <section className="space-y-3">
        <h2 className="text-sm font-semibold text-slate-900">Safety rules</h2>
        {rules.map((rule) => (
          <article key={rule.id} className="rounded-2xl border border-slate-200 bg-white p-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h3 className="font-medium text-slate-900">{rule.name}</h3>
                <p className="text-xs text-slate-600">{rule.description}</p>
              </div>
              <div className="flex items-center gap-2">
                {rule.class_available === false ? <StatusBadge value="needs_review" /> : null}
                {rule.class_available === true ? <StatusBadge value="cleared" /> : null}
                <button
                  type="button"
                  onClick={() => toggleRule(rule)}
                  className={`rounded-lg px-3 py-1 text-xs ${rule.enabled ? "bg-teal-100 text-teal-800" : "bg-slate-100 text-slate-600"}`}
                >
                  {rule.enabled ? "Enabled" : "Disabled"}
                </button>
              </div>
            </div>
            <label className="mt-3 block text-xs text-slate-600">
              Class aliases (must match the model names)
              <input
                defaultValue={rule.class_aliases.join(", ")}
                onBlur={(e) => saveAliases(rule, e.target.value)}
                className="mt-2 w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm text-slate-900"
              />
            </label>
          </article>
        ))}
      </section>
    </div>
  );
}
