"use client";

import { useEffect, useState } from "react";
import { api, type SettingsPayload } from "@/lib/api/client";

export default function SettingsPage() {
  const [form, setForm] = useState<SettingsPayload>({
    default_video_profile: "original",
    default_audio_mode: "original",
    retention_hours: 48,
  });
  const [error, setError] = useState("");
  const [saved, setSaved] = useState(false);

  useEffect(() => {
    api
      .getSettings()
      .then(setForm)
      .catch(() => setError("Sign in at the surface to manage preferences."));
  }, []);

  async function onSave() {
    setSaved(false);
    try {
      const updated = await api.saveSettings(form);
      setForm(updated);
      setSaved(true);
      setError("");
    } catch {
      setError("Could not save preferences. Check your session.");
    }
  }

  return (
    <section className="max-w-lg space-y-4 rounded-xl border border-[var(--border)] bg-[var(--panel)] p-6">
      <h1 className="text-xl font-semibold">Settings</h1>
      {error && <p role="alert">{error}</p>}
      <label className="block text-sm">
        Retention hours (server-capped)
        <input
          type="number"
          min={1}
          max={168}
          value={form.retention_hours}
          onChange={(e) =>
            setForm({ ...form, retention_hours: Number(e.target.value) })
          }
          className="mt-1 w-full rounded-lg border border-[var(--border)] bg-transparent px-3 py-2 text-sm"
        />
      </label>
      <button
        type="button"
        onClick={onSave}
        className="rounded-lg bg-[var(--accent)] px-4 py-2 text-sm font-medium text-white"
      >
        Save preferences
      </button>
      {saved && <p className="text-xs text-[var(--accent)]">Saved.</p>}
    </section>
  );
}
