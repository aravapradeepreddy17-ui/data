"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Download, FileText, Plus } from "lucide-react";
import { AppShell } from "@/components/layout/AppShell";
import { useAuth } from "@/components/providers/AuthProvider";
import { apiDownload, apiFetch } from "@/lib/api";
import { ReportRecord } from "@/types";

export default function ReportsPage() {
  const { activeDatasetId } = useAuth();
  const [reports, setReports] = useState<ReportRecord[]>([]);
  const [title, setTitle] = useState("");
  const [format, setFormat] = useState<"pdf" | "csv" | "xlsx">("pdf");
  const [generating, setGenerating] = useState(false);
  const [error, setError] = useState("");

  const loadReports = useCallback(async () => {
    try {
      const res = await apiFetch<{ reports: ReportRecord[] }>("/reports");
      setReports(res.reports || []);
    } catch {
      // ignore
    }
  }, []);

  useEffect(() => {
    loadReports();
  }, [loadReports]);

  const handleGenerate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeDatasetId) return;
    setGenerating(true);
    setError("");
    try {
      await apiFetch("/reports/generate", {
        method: "POST",
        body: JSON.stringify({
          dataset_id: activeDatasetId,
          format,
          title: title.trim() || undefined,
        }),
      });
      setTitle("");
      await loadReports();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to generate report.");
    } finally {
      setGenerating(false);
    }
  };

  return (
    <AppShell title="Reports & Exports">
      <div className="space-y-6">
        <form
          onSubmit={handleGenerate}
          className="flex flex-wrap items-end gap-3 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5"
        >
          <div className="flex-1 min-w-[220px]">
            <label className="mb-1 block text-xs font-medium text-[var(--text-secondary)]">Report Title</label>
            <input
              type="text"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="e.g., Q1 Sales Executive Summary"
              className="w-full rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-app)] px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-[var(--text-secondary)]">Format</label>
            <select
              value={format}
              onChange={(e) => setFormat(e.target.value as "pdf" | "csv" | "xlsx")}
              className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-app)] px-3 py-2 text-sm"
            >
              <option value="pdf">PDF Report</option>
              <option value="xlsx">Excel (.xlsx)</option>
              <option value="csv">CSV (.csv)</option>
            </select>
          </div>
          <button
            type="submit"
            disabled={!activeDatasetId || generating}
            className="inline-flex items-center gap-1.5 rounded-lg bg-[var(--accent)] px-4 py-2 text-sm font-medium text-white hover:bg-[var(--accent-hover)] disabled:opacity-50"
          >
            <Plus className="h-4 w-4" />
            {generating ? "Generating..." : "Generate Report"}
          </button>
        </form>

        {error && <div className="rounded-lg bg-red-50 p-3 text-xs text-red-700">{error}</div>}

        <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5">
          <h2 className="mb-4 text-sm font-semibold">Generated Reports</h2>
          {reports.length === 0 ? (
            <p className="text-xs text-[var(--text-muted)]">No reports generated yet.</p>
          ) : (
            <div className="space-y-2.5">
              {reports.map((r) => (
                <div
                  key={r.report_id}
                  className="flex items-center justify-between rounded-lg border border-[var(--border-subtle)] px-4 py-3"
                >
                  <div className="flex items-center gap-3">
                    <FileText className="h-5 w-5 text-[var(--accent)]" />
                    <div>
                      <p className="text-sm font-medium">{r.title}</p>
                      <p className="text-xs text-[var(--text-muted)]">
                        {r.format.toUpperCase()} · {new Date(r.created_at).toLocaleString()}
                      </p>
                    </div>
                  </div>
                  <button
                    onClick={() => apiDownload(`/reports/${r.report_id}/download`, `${r.title.replace(/\s+/g, "_")}.${r.format}`)}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--border-subtle)] px-3 py-1.5 text-xs font-medium hover:bg-[var(--bg-muted)]"
                  >
                    <Download className="h-3.5 w-3.5" /> Download
                  </button>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </AppShell>
  );
}
