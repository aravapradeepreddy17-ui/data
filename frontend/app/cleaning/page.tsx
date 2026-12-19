"use client";

import React, { useCallback, useEffect, useState } from "react";
import { AlertTriangle, CheckCircle2, Play, Sparkles } from "lucide-react";
import { AppShell } from "@/components/layout/AppShell";
import { useAuth } from "@/components/providers/AuthProvider";
import { DataTable } from "@/components/tables/DataTable";
import { apiFetch } from "@/lib/api";
import { DatasetProfile } from "@/types";

interface CleaningPreview {
  preview_only: boolean;
  rows_before: number;
  rows_after: number;
  columns_before: number;
  columns_after: number;
  operations_applied: string[];
  preview_columns: string[];
  preview_rows: Record<string, unknown>[];
  version_saved?: string | null;
}

interface CleaningHistoryItem {
  history_id: string;
  summary: string[];
  rows_before: number;
  rows_after: number;
  created_at: string;
}

const OPERATIONS = [
  { value: "remove_duplicates", label: "Remove Duplicate Rows" },
  { value: "drop_missing_rows", label: "Drop Rows with Missing Values" },
  { value: "drop_missing_columns", label: "Drop Empty / High-Missing Columns" },
  { value: "impute_mean", label: "Impute Missing (Mean)" },
  { value: "impute_median", label: "Impute Missing (Median)" },
  { value: "impute_mode", label: "Impute Missing (Mode)" },
  { value: "ffill", label: "Forward Fill Missing" },
  { value: "bfill", label: "Backward Fill Missing" },
  { value: "interpolate", label: "Linear Interpolation" },
  { value: "standardize_categorical", label: "Standardize Text / Categories" },
  { value: "parse_dates", label: "Parse Date Columns" },
  { value: "minmax_scale", label: "Min-Max Scaling (0-1)" },
  { value: "standardize_scale", label: "Z-Score Standardization" },
  { value: "remove_columns", label: "Remove Selected Columns" },
];

export default function CleaningPage() {
  const { datasets, activeDatasetId, refreshDatasets } = useAuth();
  const activeDataset = datasets.find((d) => d.dataset_id === activeDatasetId);

  const [profile, setProfile] = useState<DatasetProfile | null>(null);
  const [history, setHistory] = useState<CleaningHistoryItem[]>([]);
  const [operation, setOperation] = useState("remove_duplicates");
  const [selectedCols, setSelectedCols] = useState<string[]>([]);
  const [preview, setPreview] = useState<CleaningPreview | null>(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  const loadData = useCallback(async () => {
    if (!activeDatasetId) return;
    try {
      const [prof, hist] = await Promise.all([
        apiFetch<DatasetProfile>(`/datasets/${activeDatasetId}/statistics`),
        apiFetch<{ history: CleaningHistoryItem[] }>(`/datasets/${activeDatasetId}/cleaning-history`),
      ]);
      setProfile(prof);
      setHistory(hist.history || []);
    } catch {
      // ignore
    }
  }, [activeDatasetId]);

  useEffect(() => {
    setPreview(null);
    setSelectedCols([]);
    loadData();
  }, [activeDatasetId, loadData]);

  const runClean = async (previewOnly: boolean) => {
    if (!activeDatasetId) return;
    setBusy(true);
    setError("");
    setMessage("");
    try {
      const res = await apiFetch<CleaningPreview>(`/datasets/${activeDatasetId}/clean`, {
        method: "POST",
        body: JSON.stringify({
          preview_only: previewOnly,
          save_as_cleaned: !previewOnly,
          operations: [{ operation, columns: selectedCols, params: {} }],
        }),
      });
      setPreview(res);
      if (!previewOnly) {
        setMessage("Cleaned version saved separately. Original file remains preserved.");
        await refreshDatasets();
        await loadData();
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "Cleaning failed.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <AppShell title="Data Cleaning & Preprocessing">
      {!activeDataset ? (
        <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-8 text-center text-sm text-[var(--text-muted)]">
          Select or upload a dataset first.
        </div>
      ) : (
        <div className="space-y-6">
          {/* Detected Issues */}
          <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5">
            <h2 className="mb-3 text-sm font-semibold">
              Detected Quality Issues — {activeDataset.name} (Score: {profile?.quality_score ?? "—"}/100)
            </h2>
            {!profile?.issues.length ? (
              <div className="flex items-center gap-2 text-xs text-emerald-600">
                <CheckCircle2 className="h-4 w-4" /> No major quality issues detected.
              </div>
            ) : (
              <div className="grid grid-cols-1 gap-2.5 md:grid-cols-2">
                {profile.issues.map((iss, idx) => (
                  <div
                    key={idx}
                    className="flex items-start gap-2.5 rounded-lg border border-[var(--border-subtle)] p-3 text-xs"
                  >
                    <AlertTriangle
                      className={`mt-0.5 h-4 w-4 shrink-0 ${
                        iss.severity === "critical"
                          ? "text-red-500"
                          : iss.severity === "warning"
                          ? "text-amber-500"
                          : "text-blue-500"
                      }`}
                    />
                    <div>
                      <p className="font-medium">{iss.description}</p>
                      {iss.suggested_action && (
                        <button
                          onClick={() => {
                            setOperation(iss.suggested_action!);
                            setSelectedCols(iss.column ? [iss.column] : []);
                          }}
                          className="mt-1 text-[11px] font-medium text-[var(--accent)] hover:underline"
                        >
                          Use suggested fix ({iss.suggested_action})
                        </button>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Operation Builder */}
          <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5 space-y-4">
            <h2 className="text-sm font-semibold">Configure Cleaning Operation</h2>
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
              <div>
                <label className="mb-1 block text-xs font-medium text-[var(--text-secondary)]">Operation</label>
                <select
                  value={operation}
                  onChange={(e) => setOperation(e.target.value)}
                  className="w-full rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-app)] px-3 py-2 text-sm"
                >
                  {OPERATIONS.map((op) => (
                    <option key={op.value} value={op.value}>
                      {op.label}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-[var(--text-secondary)]">
                  Target Columns (optional for row-level ops)
                </label>
                <div className="flex flex-wrap gap-1.5 max-h-28 overflow-y-auto rounded-lg border border-[var(--border-subtle)] p-2">
                  {activeDataset.schema_columns.map((c) => {
                    const checked = selectedCols.includes(c.name);
                    return (
                      <button
                        type="button"
                        key={c.name}
                        onClick={() =>
                          setSelectedCols((prev) =>
                            checked ? prev.filter((x) => x !== c.name) : [...prev, c.name]
                          )
                        }
                        className={`rounded px-2 py-1 text-xs ${
                          checked
                            ? "bg-[var(--accent)] text-white"
                            : "bg-[var(--bg-muted)] text-[var(--text-secondary)]"
                        }`}
                      >
                        {c.name}
                      </button>
                    );
                  })}
                </div>
              </div>
            </div>

            {error && <div className="rounded-lg bg-red-50 p-3 text-xs text-red-700">{error}</div>}
            {message && <div className="rounded-lg bg-emerald-50 p-3 text-xs text-emerald-700">{message}</div>}

            <div className="flex flex-wrap gap-2">
              <button
                disabled={busy}
                onClick={() => runClean(true)}
                className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--border-subtle)] px-4 py-2 text-xs font-medium hover:bg-[var(--bg-muted)]"
              >
                <Play className="h-3.5 w-3.5" /> Preview Changes
              </button>
              <button
                disabled={busy}
                onClick={() => runClean(false)}
                className="inline-flex items-center gap-1.5 rounded-lg bg-[var(--accent)] px-4 py-2 text-xs font-medium text-white hover:bg-[var(--accent-hover)]"
              >
                <Sparkles className="h-3.5 w-3.5" /> Apply & Save Cleaned Version
              </button>
            </div>
          </div>

          {preview && (
            <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                <span className="font-semibold">
                  {preview.preview_only ? "Preview Result (Not Saved Yet)" : "Applied Result"}
                </span>
                <span className="text-[var(--text-muted)]">
                  Rows: {preview.rows_before} → {preview.rows_after} · Columns: {preview.columns_before} →{" "}
                  {preview.columns_after}
                </span>
              </div>
              <DataTable columns={preview.preview_columns} rows={preview.preview_rows} maxHeight="320px" />
            </div>
          )}

          {/* Cleaning History */}
          <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5">
            <h3 className="mb-3 text-sm font-semibold">Cleaning History</h3>
            {history.length === 0 ? (
              <p className="text-xs text-[var(--text-muted)]">No cleaning operations applied yet.</p>
            ) : (
              <div className="space-y-2">
                {history.map((h) => (
                  <div
                    key={h.history_id}
                    className="flex items-center justify-between rounded-lg border border-[var(--border-subtle)] px-3.5 py-2.5 text-xs"
                  >
                    <div>
                      <p className="font-medium">{h.summary.join("; ")}</p>
                      <p className="text-[var(--text-muted)]">
                        Rows: {h.rows_before} → {h.rows_after}
                      </p>
                    </div>
                    <span className="text-[var(--text-muted)]">{new Date(h.created_at).toLocaleString()}</span>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}
    </AppShell>
  );
}
