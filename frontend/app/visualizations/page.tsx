"use client";

import React, { useState } from "react";
import Link from "next/link";
import {
  AlertCircle,
  BarChart3,
  BookmarkPlus,
  Calendar,
  CheckCircle2,
  Database,
  Download,
  Filter,
  Send,
  Sparkles,
} from "lucide-react";
import { AppShell } from "@/components/layout/AppShell";
import { useAuth } from "@/components/providers/AuthProvider";
import { EChartBox } from "@/components/charts/EChartBox";
import { DataTable } from "@/components/tables/DataTable";
import { apiFetch } from "@/lib/api";
import { AutoDashboardResponse, DashboardCard, VisualizationSpec } from "@/types";

const CHART_TYPES = [
  { value: "bar", label: "Bar Chart" },
  { value: "horizontal_bar", label: "Horizontal Bar" },
  { value: "line", label: "Line Chart" },
  { value: "area", label: "Area Chart" },
  { value: "pie", label: "Pie Chart" },
  { value: "donut", label: "Donut Chart" },
  { value: "scatter", label: "Scatter Plot" },
  { value: "histogram", label: "Histogram" },
  { value: "box", label: "Box Plot" },
  { value: "correlation", label: "Correlation Matrix" },
  { value: "grouped_bar", label: "Grouped Bar Chart" },
  { value: "stacked_bar", label: "Stacked Bar Chart" },
];

const SUGGESTED_DASHBOARD_QUESTIONS = [
  "Show this week's book sales, revenue, stock inflow and outflow.",
  "Compare sales and revenue across categories with top 5 products.",
  "Show monthly sales trend and transaction breakdown.",
  "Summarize this month's performance with key KPIs and charts.",
];

function formatKpiValue(val: number | string | null, hint: string): string {
  if (val === null || val === undefined) return "—";
  if (typeof val === "number") {
    if (hint === "currency") {
      return val.toLocaleString(undefined, { maximumFractionDigits: 2 });
    }
    if (hint === "percentage") {
      return `${val.toFixed(1)}%`;
    }
    return val.toLocaleString(undefined, { maximumFractionDigits: 2 });
  }
  return String(val);
}

function downloadTableCsv(title: string, columns: string[], rows: Record<string, unknown>[]) {
  const escape = (v: unknown) => {
    const s = v === null || v === undefined ? "" : String(v);
    return `"${s.replace(/"/g, '""')}"`;
  };
  const csv = [columns.map(escape).join(","), ...rows.map((r) => columns.map((c) => escape(r[c])).join(","))].join("\n");
  const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `${title.toLowerCase().replace(/\s+/g, "_")}.csv`;
  a.click();
  URL.revokeObjectURL(url);
}

export default function VisualizationsPage() {
  const { datasets, activeDatasetId } = useAuth();
  const activeDataset = datasets.find((d) => d.dataset_id === activeDatasetId);

  // --- AI Auto-Dashboard State ---
  const [aiQuestion, setAiQuestion] = useState("");
  const [followupQuestion, setFollowupQuestion] = useState("");
  const [aiLoading, setAiLoading] = useState(false);
  const [aiError, setAiError] = useState("");
  const [autoDashboard, setAutoDashboard] = useState<AutoDashboardResponse | null>(null);
  const [history, setHistory] = useState<Array<{ role: string; message: string }>>([]);
  const [savingDash, setSavingDash] = useState(false);
  const [savedDashId, setSavedDashId] = useState<string | null>(null);

  // --- Manual Advanced Chart Builder State (Preserved) ---
  const [chartType, setChartType] = useState("bar");
  const [xColumn, setXColumn] = useState("");
  const [yColumn, setYColumn] = useState("");
  const [seriesColumn, setSeriesColumn] = useState("");
  const [aggregation, setAggregation] = useState("sum");
  const [title, setTitle] = useState("");
  const [spec, setSpec] = useState<VisualizationSpec | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const runAutoDashboard = async (questionText: string, isFollowup = false) => {
    const q = questionText.trim();
    if (!q || !activeDatasetId) return;
    setAiLoading(true);
    setAiError("");
    setSavedDashId(null);

    const userTz = Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC";

    try {
      const res = await apiFetch<AutoDashboardResponse>("/visualizations/auto-dashboard", {
        method: "POST",
        body: JSON.stringify({
          dataset_id: activeDatasetId,
          question: q,
          timezone: userTz,
          previous_plan: isFollowup && autoDashboard ? autoDashboard.plan : undefined,
          conversation_history: isFollowup ? history : [],
        }),
      });
      setAutoDashboard(res);
      setHistory((prev) => [
        ...(isFollowup ? prev : []),
        { role: "user", message: q },
        { role: "assistant", message: res.summary_explanation },
      ]);
      if (isFollowup) setFollowupQuestion("");
    } catch (err) {
      setAiError(err instanceof Error ? err.message : "Failed to generate AI dashboard.");
    } finally {
      setAiLoading(false);
    }
  };

  const handleSaveDashboard = async () => {
    if (!autoDashboard || !activeDatasetId) return;
    setSavingDash(true);
    setAiError("");
    try {
      const cards: DashboardCard[] = [];
      let order = 0;

      for (const k of autoDashboard.kpis) {
        cards.push({
          card_id: `kpi_${Date.now()}_${order}`,
          title: k.label,
          card_type: "kpi",
          w: 4,
          h: 2,
          order: order++,
          config: { value: formatKpiValue(k.value, k.format_hint), subtitle: `${k.column} (${k.aggregation})` },
        });
      }
      for (const c of autoDashboard.charts) {
        cards.push({
          card_id: `chart_${Date.now()}_${order}`,
          title: c.title,
          card_type: "chart",
          w: 6,
          h: 4,
          order: order++,
          config: { spec: c.spec },
        });
      }
      for (const t of autoDashboard.tables) {
        cards.push({
          card_id: `table_${Date.now()}_${order}`,
          title: t.title,
          card_type: "table",
          w: 6,
          h: 4,
          order: order++,
          config: { columns: t.columns, rows: t.rows },
        });
      }
      if (autoDashboard.summary_explanation) {
        cards.push({
          card_id: `text_${Date.now()}_${order}`,
          title: "AI Insights",
          card_type: "text",
          w: 12,
          h: 2,
          order: order++,
          config: { text: autoDashboard.summary_explanation },
        });
      }

      const saved = await apiFetch<{ dashboard_id: string }>("/dashboards", {
        method: "POST",
        body: JSON.stringify({
          dataset_id: activeDatasetId,
          title: autoDashboard.title,
          description: autoDashboard.description,
          cards,
        }),
      });
      setSavedDashId(saved.dashboard_id);
    } catch (err) {
      setAiError(err instanceof Error ? err.message : "Failed to save dashboard.");
    } finally {
      setSavingDash(false);
    }
  };

  const handleGenerate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeDatasetId) return;
    setLoading(true);
    setError("");
    try {
      const res = await apiFetch<{ spec: VisualizationSpec }>("/visualizations/generate", {
        method: "POST",
        body: JSON.stringify({
          dataset_id: activeDatasetId,
          chart_type: chartType,
          x_column: xColumn || undefined,
          y_column: yColumn || undefined,
          series_column: seriesColumn || undefined,
          aggregation,
          title: title || undefined,
        }),
      });
      setSpec(res.spec);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to generate chart.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <AppShell title="Visualizations">
      {!activeDataset ? (
        <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-8 text-center text-sm text-[var(--text-muted)]">
          Select or upload a dataset first.
        </div>
      ) : (
        <div className="space-y-8">
          {/* SECTION 1: Ask AI to Build Your Dashboard */}
          <section className="space-y-5 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex items-center gap-2.5">
                <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-[var(--accent)]/10 text-[var(--accent)]">
                  <Sparkles className="h-5 w-5" />
                </div>
                <div>
                  <h2 className="text-base font-semibold">Ask AI to Build Your Dashboard</h2>
                  <p className="text-xs text-[var(--text-muted)]">
                    Describe what you want to see in plain English. Calculations run deterministically in Python/Pandas.
                  </p>
                </div>
              </div>
              <div className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-app)] px-3 py-1.5 text-xs">
                <Database className="h-3.5 w-3.5 text-[var(--accent)]" />
                <span className="font-medium">{activeDataset.name}</span>
                <span className="text-[var(--text-muted)]">
                  ({activeDataset.row_count.toLocaleString()} rows)
                </span>
              </div>
            </div>

            <form
              onSubmit={(e) => {
                e.preventDefault();
                runAutoDashboard(aiQuestion, false);
              }}
              className="flex flex-col gap-3 sm:flex-row"
            >
              <input
                type="text"
                value={aiQuestion}
                onChange={(e) => setAiQuestion(e.target.value)}
                placeholder="e.g., Show this week's book sales, revenue, stock inflow and outflow."
                className="flex-1 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-app)] px-3.5 py-2.5 text-sm outline-none focus:border-[var(--accent)]"
              />
              <button
                type="submit"
                disabled={aiLoading || !aiQuestion.trim()}
                className="inline-flex items-center justify-center gap-2 rounded-lg bg-[var(--accent)] px-5 py-2.5 text-sm font-medium text-white hover:bg-[var(--accent-hover)] disabled:opacity-50"
              >
                <Sparkles className="h-4 w-4" />
                {aiLoading ? "Building Dashboard..." : "Generate Dashboard"}
              </button>
            </form>

            <div className="flex flex-wrap gap-2">
              {SUGGESTED_DASHBOARD_QUESTIONS.map((q) => (
                <button
                  key={q}
                  type="button"
                  disabled={aiLoading}
                  onClick={() => {
                    setAiQuestion(q);
                    runAutoDashboard(q, false);
                  }}
                  className="rounded-lg border border-[var(--border-subtle)] px-3 py-1.5 text-xs text-[var(--text-secondary)] hover:border-[var(--accent)] hover:text-[var(--accent)] disabled:opacity-50"
                >
                  {q}
                </button>
              ))}
            </div>

            {aiError && (
              <div className="rounded-lg border border-red-300 bg-red-50 p-3 text-xs text-red-700 dark:border-red-900 dark:bg-red-950/40 dark:text-red-300">
                {aiError}
              </div>
            )}

            {/* Generated Dashboard Output */}
            {autoDashboard && (
              <div className="space-y-6 border-t border-[var(--border-subtle)] pt-5">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <h3 className="text-lg font-semibold">{autoDashboard.title}</h3>
                    {autoDashboard.description && (
                      <p className="text-xs text-[var(--text-muted)]">{autoDashboard.description}</p>
                    )}
                    <div className="mt-2 flex flex-wrap items-center gap-2 text-xs">
                      {autoDashboard.resolved_date_range && (
                        <span className="inline-flex items-center gap-1 rounded-md bg-[var(--accent)]/10 px-2.5 py-1 font-medium text-[var(--accent)]">
                          <Calendar className="h-3.5 w-3.5" />
                          {autoDashboard.resolved_date_range.label}:{" "}
                          {autoDashboard.resolved_date_range.start_date} to{" "}
                          {autoDashboard.resolved_date_range.end_date}
                        </span>
                      )}
                      {autoDashboard.applied_filters.map((f, i) => (
                        <span
                          key={i}
                          className="inline-flex items-center gap-1 rounded-md bg-[var(--bg-muted)] px-2.5 py-1 text-[var(--text-secondary)]"
                        >
                          <Filter className="h-3 w-3" />
                          {f.column} {f.operator} {String(f.value ?? "")}
                        </span>
                      ))}
                      <span className="rounded-md bg-[var(--bg-muted)] px-2.5 py-1 text-[var(--text-muted)]">
                        {autoDashboard.matched_rows.toLocaleString()} / {autoDashboard.total_rows.toLocaleString()} rows
                      </span>
                    </div>
                  </div>

                  <div className="flex items-center gap-2">
                    {savedDashId ? (
                      <Link
                        href="/dashboards"
                        className="inline-flex items-center gap-1.5 rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-3 py-2 text-xs font-medium text-emerald-600"
                      >
                        <CheckCircle2 className="h-3.5 w-3.5" /> Saved! Open in Dashboards
                      </Link>
                    ) : (
                      <button
                        type="button"
                        disabled={savingDash}
                        onClick={handleSaveDashboard}
                        className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--border-subtle)] px-3 py-2 text-xs font-medium hover:bg-[var(--bg-muted)]"
                      >
                        <BookmarkPlus className="h-3.5 w-3.5" />
                        {savingDash ? "Saving..." : "Save Dashboard"}
                      </button>
                    )}
                  </div>
                </div>

                {autoDashboard.matched_rows === 0 && (
                  <div className="rounded-xl border border-amber-300 bg-amber-50 p-4 text-xs text-amber-800 dark:border-amber-900 dark:bg-amber-950/40 dark:text-amber-200">
                    No matching records were found for the selected date range or filters. Try expanding your date range or asking a follow-up question.
                  </div>
                )}

                {autoDashboard.unsupported_notes.length > 0 && (
                  <div className="rounded-xl border border-amber-300 bg-amber-50 p-3 text-xs text-amber-800 dark:border-amber-900 dark:bg-amber-950/40 dark:text-amber-200">
                    <div className="flex items-center gap-1.5 font-semibold mb-1">
                      <AlertCircle className="h-3.5 w-3.5" /> Data Limitations
                    </div>
                    <ul className="list-disc pl-4 space-y-0.5">
                      {autoDashboard.unsupported_notes.map((n, i) => (
                        <li key={i}>{n}</li>
                      ))}
                    </ul>
                  </div>
                )}

                {/* KPI Cards */}
                {autoDashboard.kpis.length > 0 && (
                  <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
                    {autoDashboard.kpis.map((k, idx) => (
                      <div
                        key={idx}
                        className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-app)] p-4"
                      >
                        <div className="text-xs font-medium text-[var(--text-muted)]">{k.label}</div>
                        <div className="mt-1.5 text-xl font-bold tracking-tight">
                          {formatKpiValue(k.value, k.format_hint)}
                        </div>
                        <div className="mt-1 text-[11px] text-[var(--text-muted)]">
                          {k.column} · {k.aggregation}
                        </div>
                      </div>
                    ))}
                  </div>
                )}

                {/* Charts Grid */}
                {autoDashboard.charts.length > 0 && (
                  <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                    {autoDashboard.charts.map((c, idx) => (
                      <div key={idx} className="space-y-1">
                        <EChartBox spec={c.spec} height={330} />
                      </div>
                    ))}
                  </div>
                )}

                {/* Analytical Tables */}
                {autoDashboard.tables.length > 0 && (
                  <div className="space-y-4">
                    {autoDashboard.tables.map((t, idx) => (
                      <div key={idx} className="space-y-2">
                        <div className="flex items-center justify-between">
                          <h4 className="text-sm font-semibold">{t.title}</h4>
                          <button
                            type="button"
                            onClick={() => downloadTableCsv(t.title, t.columns, t.rows)}
                            className="inline-flex items-center gap-1 rounded-lg border border-[var(--border-subtle)] px-2.5 py-1 text-xs hover:bg-[var(--bg-muted)]"
                          >
                            <Download className="h-3 w-3" /> CSV
                          </button>
                        </div>
                        <DataTable columns={t.columns} rows={t.rows} maxHeight="280px" />
                      </div>
                    ))}
                  </div>
                )}

                {/* AI Insights */}
                <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-app)] p-4 space-y-2">
                  <h4 className="text-xs font-semibold uppercase tracking-wider text-[var(--text-muted)]">
                    AI Analytical Insights
                  </h4>
                  <p className="text-sm text-[var(--text-primary)]">{autoDashboard.summary_explanation}</p>
                  {autoDashboard.insights.length > 0 && (
                    <ul className="list-disc space-y-1 pl-4 text-xs text-[var(--text-secondary)]">
                      {autoDashboard.insights.map((ins, i) => (
                        <li key={i}>{ins}</li>
                      ))}
                    </ul>
                  )}
                </div>

                {/* Contextual Follow-up */}
                <div className="space-y-2.5 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-app)] p-4">
                  <h4 className="text-xs font-semibold uppercase tracking-wider text-[var(--text-muted)]">
                    Refine Dashboard with a Follow-Up Question
                  </h4>
                  <form
                    onSubmit={(e) => {
                      e.preventDefault();
                      runAutoDashboard(followupQuestion, true);
                    }}
                    className="flex gap-2"
                  >
                    <input
                      type="text"
                      value={followupQuestion}
                      onChange={(e) => setFollowupQuestion(e.target.value)}
                      placeholder="e.g., Show only mathematics books / Compare it with last week / Show top 5 books..."
                      className="flex-1 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 py-2 text-xs outline-none focus:border-[var(--accent)]"
                    />
                    <button
                      type="submit"
                      disabled={aiLoading || !followupQuestion.trim()}
                      className="inline-flex items-center gap-1.5 rounded-lg bg-[var(--accent)] px-3.5 py-2 text-xs font-medium text-white hover:bg-[var(--accent-hover)] disabled:opacity-50"
                    >
                      <Send className="h-3.5 w-3.5" /> Update
                    </button>
                  </form>
                  {autoDashboard.suggested_followups.length > 0 && (
                    <div className="flex flex-wrap gap-1.5">
                      {autoDashboard.suggested_followups.map((fq, i) => (
                        <button
                          key={i}
                          type="button"
                          disabled={aiLoading}
                          onClick={() => runAutoDashboard(fq, true)}
                          className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2.5 py-1 text-[11px] text-[var(--accent)] hover:border-[var(--accent)]"
                        >
                          {fq}
                        </button>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            )}
          </section>

          {/* SECTION 2: Advanced Chart Builder (Preserved) */}
          <section className="space-y-4">
            <div>
              <h2 className="text-base font-semibold">Advanced Chart Builder</h2>
              <p className="text-xs text-[var(--text-muted)]">
                Manually configure chart type, axes, and aggregations for custom visualizations.
              </p>
            </div>

            <form
              onSubmit={handleGenerate}
              className="grid grid-cols-1 gap-4 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5 md:grid-cols-3"
            >
              <div>
                <label className="mb-1 block text-xs font-medium text-[var(--text-secondary)]">Chart Type</label>
                <select
                  value={chartType}
                  onChange={(e) => setChartType(e.target.value)}
                  className="w-full rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-app)] px-3 py-2 text-sm"
                >
                  {CHART_TYPES.map((c) => (
                    <option key={c.value} value={c.value}>
                      {c.label}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="mb-1 block text-xs font-medium text-[var(--text-secondary)]">X-Axis / Category</label>
                <select
                  value={xColumn}
                  onChange={(e) => setXColumn(e.target.value)}
                  className="w-full rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-app)] px-3 py-2 text-sm"
                >
                  <option value="">Auto / Select column</option>
                  {activeDataset.schema_columns.map((c) => (
                    <option key={c.name} value={c.name}>
                      {c.name} ({c.semantic_type})
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="mb-1 block text-xs font-medium text-[var(--text-secondary)]">Y-Axis / Metric</label>
                <select
                  value={yColumn}
                  onChange={(e) => setYColumn(e.target.value)}
                  className="w-full rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-app)] px-3 py-2 text-sm"
                >
                  <option value="">Count / Auto</option>
                  {activeDataset.schema_columns.map((c) => (
                    <option key={c.name} value={c.name}>
                      {c.name} ({c.semantic_type})
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="mb-1 block text-xs font-medium text-[var(--text-secondary)]">Aggregation</label>
                <select
                  value={aggregation}
                  onChange={(e) => setAggregation(e.target.value)}
                  className="w-full rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-app)] px-3 py-2 text-sm"
                >
                  <option value="sum">Sum</option>
                  <option value="mean">Average (Mean)</option>
                  <option value="median">Median</option>
                  <option value="count">Count</option>
                  <option value="min">Min</option>
                  <option value="max">Max</option>
                </select>
              </div>

              {(chartType === "stacked_bar" || chartType === "grouped_bar") && (
                <div>
                  <label className="mb-1 block text-xs font-medium text-[var(--text-secondary)]">
                    Series / Group Column
                  </label>
                  <select
                    value={seriesColumn}
                    onChange={(e) => setSeriesColumn(e.target.value)}
                    className="w-full rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-app)] px-3 py-2 text-sm"
                  >
                    <option value="">Select series column</option>
                    {activeDataset.schema_columns.map((c) => (
                      <option key={c.name} value={c.name}>
                        {c.name}
                      </option>
                    ))}
                  </select>
                </div>
              )}

              <div>
                <label className="mb-1 block text-xs font-medium text-[var(--text-secondary)]">
                  Chart Title (Optional)
                </label>
                <input
                  type="text"
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                  placeholder="e.g., Revenue by Region"
                  className="w-full rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-app)] px-3 py-2 text-sm"
                />
              </div>

              <div className="flex items-end">
                <button
                  type="submit"
                  disabled={loading}
                  className="inline-flex items-center gap-2 rounded-lg bg-[var(--accent)] px-4 py-2 text-sm font-medium text-white hover:bg-[var(--accent-hover)] disabled:opacity-50"
                >
                  <BarChart3 className="h-4 w-4" />
                  {loading ? "Generating..." : "Generate Chart"}
                </button>
              </div>
            </form>

            {error && <div className="rounded-xl bg-red-50 p-3 text-xs text-red-700">{error}</div>}
            {spec && <EChartBox spec={spec} height={420} />}
          </section>
        </div>
      )}
    </AppShell>
  );
}
