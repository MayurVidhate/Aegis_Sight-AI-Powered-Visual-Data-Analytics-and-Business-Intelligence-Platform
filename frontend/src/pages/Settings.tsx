import { type FormEvent, useEffect, useState } from "react";
import { api } from "../api";
import { ErrorBanner, LoadingBlock } from "../components/EmptyState";
import { StatusBadge } from "../components/StatusBadge";
import type { AppSettings, SafetyRule } from "../types";

export function SettingsPage() {
  const [settings, setSettings] = useState<AppSettings | null>(null);
  const [rules, setRules] = useState<SafetyRule[]>([]);
  const [error, setError] = useState("");
  const [saved, setSaved] = useState("");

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
        <p className="text-xs uppercase tracking-[0.25em] text-teal-300">Configuration</p>
        <h1 className="mt-1 text-3xl font-semibold text-white">Model and rules</h1>
      </header>
      {error ? <ErrorBanner message={error} /> : null}
      {saved ? <p className="text-sm text-teal-300">{saved}</p> : null}

      <section className="rounded-2xl border border-white/10 bg-navy-800/70 p-5 shadow-panel">
        <h2 className="text-sm font-semibold text-white">Configured model</h2>
        <p className="mt-2 text-sm text-slate-300">{settings.model.message}</p>
        <div className="mt-3 flex flex-wrap gap-2">
          <StatusBadge value={settings.model.ready ? "completed" : "failed"} />
          <StatusBadge value={settings.model.ppe_capable ? "cleared" : "needs_review"} />
        </div>
        {settings.model.class_names.length ? (
          <p className="mt-3 text-xs leading-6 text-slate-400">Classes: {settings.model.class_names.join(", ")}</p>
        ) : (
          <p className="mt-3 text-xs text-slate-400">
            Place a PPE-trained <code>ppe.pt</code> under <code>backend/models</code> or set a full path below.
            Generic COCO weights usually include <code>person</code> only, not helmets or vests.
          </p>
        )}
      </section>

      <form onSubmit={saveSettings} className="grid gap-4 rounded-2xl border border-white/10 bg-navy-800/70 p-5 md:grid-cols-2">
        <label className="text-sm md:col-span-2">
          Model path
          <input
            value={settings.model_path}
            onChange={(e) => setSettings({ ...settings, model_path: e.target.value })}
            className="mt-2 w-full rounded-xl border border-white/10 bg-navy-900 px-3 py-2"
          />
        </label>
        <label className="text-sm">
          Confidence threshold
          <input
            type="number"
            step="0.01"
            min={0.05}
            max={0.95}
            value={settings.confidence_threshold}
            onChange={(e) => setSettings({ ...settings, confidence_threshold: Number(e.target.value) })}
            className="mt-2 w-full rounded-xl border border-white/10 bg-navy-900 px-3 py-2"
          />
        </label>
        <label className="text-sm">
          IoU threshold
          <input
            type="number"
            step="0.01"
            min={0.05}
            max={0.95}
            value={settings.iou_threshold}
            onChange={(e) => setSettings({ ...settings, iou_threshold: Number(e.target.value) })}
            className="mt-2 w-full rounded-xl border border-white/10 bg-navy-900 px-3 py-2"
          />
        </label>
        <label className="text-sm">
          Video sample FPS
          <input
            type="number"
            step="0.1"
            value={settings.video_sample_fps}
            onChange={(e) => setSettings({ ...settings, video_sample_fps: Number(e.target.value) })}
            className="mt-2 w-full rounded-xl border border-white/10 bg-navy-900 px-3 py-2"
          />
        </label>
        <label className="text-sm">
          Max video frames
          <input
            type="number"
            value={settings.max_video_frames}
            onChange={(e) => setSettings({ ...settings, max_video_frames: Number(e.target.value) })}
            className="mt-2 w-full rounded-xl border border-white/10 bg-navy-900 px-3 py-2"
          />
        </label>
        <label className="text-sm">
          Max upload (MB)
          <input
            type="number"
            value={settings.max_upload_mb}
            onChange={(e) => setSettings({ ...settings, max_upload_mb: Number(e.target.value) })}
            className="mt-2 w-full rounded-xl border border-white/10 bg-navy-900 px-3 py-2"
          />
        </label>
        <div className="md:col-span-2">
          <button type="submit" className="rounded-xl bg-cyan-400 px-4 py-2 text-sm font-semibold text-navy-950">
            Save detection settings
          </button>
        </div>
      </form>

      <section className="space-y-3">
        <h2 className="text-sm font-semibold text-white">Safety rules</h2>
        {rules.map((rule) => (
          <article key={rule.id} className="rounded-2xl border border-white/10 bg-navy-800/70 p-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h3 className="font-medium text-white">{rule.name}</h3>
                <p className="text-xs text-slate-400">{rule.description}</p>
              </div>
              <div className="flex items-center gap-2">
                {rule.class_available === false ? <StatusBadge value="needs_review" /> : null}
                {rule.class_available === true ? <StatusBadge value="cleared" /> : null}
                <button
                  type="button"
                  onClick={() => toggleRule(rule)}
                  className={`rounded-lg px-3 py-1 text-xs ${rule.enabled ? "bg-teal-500/20 text-teal-200" : "bg-white/10 text-slate-400"}`}
                >
                  {rule.enabled ? "Enabled" : "Disabled"}
                </button>
              </div>
            </div>
            <label className="mt-3 block text-xs text-slate-400">
              Class aliases (must match the model names)
              <input
                defaultValue={rule.class_aliases.join(", ")}
                onBlur={(e) => saveAliases(rule, e.target.value)}
                className="mt-2 w-full rounded-xl border border-white/10 bg-navy-900 px-3 py-2 text-sm text-white"
              />
            </label>
          </article>
        ))}
      </section>
    </div>
  );
}
