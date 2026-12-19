"use client";

import React, { useEffect, useState } from "react";
import { AppShell } from "@/components/layout/AppShell";
import { useAuth } from "@/components/providers/AuthProvider";
import { apiFetch } from "@/lib/api";

interface HealthResponse {
  status: string;
  environment: string;
  services: Record<string, string | boolean>;
}

export default function SettingsPage() {
  const { user, theme, toggleTheme } = useAuth();
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [name, setName] = useState(user?.name || "");
  const [saved, setSaved] = useState(false);

  useEffect(() => {
    apiFetch<HealthResponse>("/health").then(setHealth).catch(() => {});
  }, []);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaved(false);
    await apiFetch("/auth/me", {
      method: "PUT",
      body: JSON.stringify({ name, theme }),
    });
    setSaved(true);
  };

  return (
    <AppShell title="Settings">
      <div className="max-w-2xl space-y-6">
        <form
          onSubmit={handleSave}
          className="space-y-4 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5"
        >
          <h2 className="text-sm font-semibold">User Profile & Preferences</h2>
          <div>
            <label className="mb-1 block text-xs font-medium text-[var(--text-secondary)]">Display Name</label>
            <input
              type="text"
              value={name}
              onChange={(e) => setName(e.target.value)}
              className="w-full rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-app)] px-3 py-2 text-sm"
            />
          </div>
          <div className="flex items-center justify-between">
            <span className="text-xs text-[var(--text-secondary)]">Appearance Theme ({theme})</span>
            <button
              type="button"
              onClick={toggleTheme}
              className="rounded-lg border border-[var(--border-subtle)] px-3 py-1.5 text-xs font-medium hover:bg-[var(--bg-muted)]"
            >
              Switch to {theme === "dark" ? "Light" : "Dark"} Mode
            </button>
          </div>
          <button
            type="submit"
            className="rounded-lg bg-[var(--accent)] px-4 py-2 text-xs font-medium text-white hover:bg-[var(--accent-hover)]"
          >
            Save Preferences
          </button>
          {saved && <p className="text-xs text-emerald-600">Preferences saved.</p>}
        </form>

        <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5">
          <h2 className="mb-3 text-sm font-semibold">Backend & AI Service Status</h2>
          {health ? (
            <div className="space-y-2 text-xs">
              {Object.entries(health.services).map(([k, v]) => (
                <div key={k} className="flex items-center justify-between border-b border-[var(--border-subtle)] py-1.5 last:border-0">
                  <span className="font-medium capitalize">{k.replace(/_/g, " ")}</span>
                  <span className="rounded bg-[var(--bg-muted)] px-2 py-0.5 font-mono">{String(v)}</span>
                </div>
              ))}
            </div>
          ) : (
            <p className="text-xs text-[var(--text-muted)]">Backend health endpoint unreachable.</p>
          )}
        </div>
      </div>
    </AppShell>
  );
}
