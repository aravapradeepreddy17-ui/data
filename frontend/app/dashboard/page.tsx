"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { ArrowRight, BarChart3, Bot, Database, MessageSquare, Plus, Table2, Upload } from "lucide-react";
import { AppShell } from "@/components/layout/AppShell";
import { apiFetch } from "@/lib/api";

interface OverviewData {
  metrics: {
    total_datasets: number;
    total_rows: number;
    total_columns: number;
    total_conversations: number;
    total_charts: number;
    total_analyses: number;
    total_dashboards: number;
  };
  recent_datasets: Array<{
    dataset_id: string;
    name: string;
    file_format: string;
    row_count: number;
    column_count: number;
    processing_status: string;
    created_at: string;
  }>;
  recent_analyses: Array<{
    analysis_id: string;
    dataset_id: string;
    question: string;
    intent: string;
    status: string;
    created_at: string;
  }>;
}

export default function DashboardOverviewPage() {
  const [data, setData] = useState<OverviewData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    apiFetch<OverviewData>("/overview")
      .then(setData)
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false));
  }, []);

  const m = data?.metrics;

  const statCards = [
    { label: "Total Datasets", value: m?.total_datasets ?? 0, icon: Database },
    { label: "Total Uploaded Rows", value: (m?.total_rows ?? 0).toLocaleString(), icon: Table2 },
    { label: "Columns Analyzed", value: m?.total_columns ?? 0, icon: BarChart3 },
    { label: "AI Conversations", value: m?.total_conversations ?? 0, icon: MessageSquare },
    { label: "Generated Charts", value: m?.total_charts ?? 0, icon: BarChart3 },
  ];

  return (
    <AppShell title="Overview">
      <div className="space-y-6">
        {/* Quick Actions */}
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4">
          <div>
            <h2 className="text-sm font-semibold">Analytics Workspace</h2>
            <p className="text-xs text-[var(--text-muted)]">
              Upload Excel or CSV files, clean data, and query insights using RAG + Gemini.
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <Link
              href="/datasets"
              className="inline-flex items-center gap-1.5 rounded-lg bg-[var(--accent)] px-3.5 py-2 text-xs font-medium text-white hover:bg-[var(--accent-hover)]"
            >
              <Upload className="h-3.5 w-3.5" />
              Upload Dataset
            </Link>
            <Link
              href="/analyst"
              className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--border-subtle)] px-3.5 py-2 text-xs font-medium hover:bg-[var(--bg-muted)]"
            >
              <Bot className="h-3.5 w-3.5" />
              Start AI Analysis
            </Link>
            <Link
              href="/dashboards"
              className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--border-subtle)] px-3.5 py-2 text-xs font-medium hover:bg-[var(--bg-muted)]"
            >
              <Plus className="h-3.5 w-3.5" />
              Create Dashboard
            </Link>
          </div>
        </div>

        {error && (
          <div className="rounded-xl border border-red-300 bg-red-50 p-4 text-sm text-red-700">
            {error}
          </div>
        )}

        {/* KPI Cards */}
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-5">
          {statCards.map((card) => {
            const Icon = card.icon;
            return (
              <div
                key={card.label}
                className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4"
              >
                <div className="flex items-center justify-between">
                  <span className="text-xs font-medium text-[var(--text-muted)]">{card.label}</span>
                  <Icon className="h-4 w-4 text-[var(--accent)]" />
                </div>
                <div className="mt-2 text-2xl font-semibold tracking-tight">
                  {loading ? "—" : card.value}
                </div>
              </div>
            );
          })}
        </div>

        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          {/* Recent Datasets */}
          <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5">
            <div className="mb-4 flex items-center justify-between">
              <h3 className="text-sm font-semibold">Recent Datasets</h3>
              <Link href="/datasets" className="inline-flex items-center gap-1 text-xs text-[var(--accent)] hover:underline">
                View all <ArrowRight className="h-3 w-3" />
              </Link>
            </div>
            {loading ? (
              <p className="text-xs text-[var(--text-muted)]">Loading datasets...</p>
            ) : !data?.recent_datasets.length ? (
              <div className="rounded-lg border border-dashed border-[var(--border-subtle)] p-6 text-center">
                <p className="text-xs text-[var(--text-muted)]">No datasets uploaded yet.</p>
                <Link href="/datasets" className="mt-2 inline-block text-xs font-medium text-[var(--accent)] hover:underline">
                  Upload your first Excel or CSV file
                </Link>
              </div>
            ) : (
              <div className="space-y-2.5">
                {data.recent_datasets.map((d) => (
                  <div
                    key={d.dataset_id}
                    className="flex items-center justify-between rounded-lg border border-[var(--border-subtle)] px-3.5 py-2.5"
                  >
                    <div>
                      <p className="text-sm font-medium">{d.name}</p>
                      <p className="text-xs text-[var(--text-muted)]">
                        {d.file_format.toUpperCase()} · {d.row_count.toLocaleString()} rows · {d.column_count} cols
                      </p>
                    </div>
                    <span className="rounded-full bg-emerald-500/10 px-2.5 py-0.5 text-[11px] font-medium text-emerald-600">
                      {d.processing_status}
                    </span>
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Recent Analyses */}
          <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5">
            <div className="mb-4 flex items-center justify-between">
              <h3 className="text-sm font-semibold">Recent Analyses</h3>
              <Link href="/history" className="inline-flex items-center gap-1 text-xs text-[var(--accent)] hover:underline">
                View history <ArrowRight className="h-3 w-3" />
              </Link>
            </div>
            {loading ? (
              <p className="text-xs text-[var(--text-muted)]">Loading analyses...</p>
            ) : !data?.recent_analyses.length ? (
              <div className="rounded-lg border border-dashed border-[var(--border-subtle)] p-6 text-center">
                <p className="text-xs text-[var(--text-muted)]">No analyses run yet.</p>
                <Link href="/analyst" className="mt-2 inline-block text-xs font-medium text-[var(--accent)] hover:underline">
                  Ask the AI Data Analyst
                </Link>
              </div>
            ) : (
              <div className="space-y-2.5">
                {data.recent_analyses.map((a) => (
                  <div
                    key={a.analysis_id}
                    className="flex items-center justify-between rounded-lg border border-[var(--border-subtle)] px-3.5 py-2.5"
                  >
                    <div className="min-w-0 pr-3">
                      <p className="truncate text-sm font-medium">{a.question}</p>
                      <p className="text-xs text-[var(--text-muted)]">
                        {a.intent} · {new Date(a.created_at).toLocaleDateString()}
                      </p>
                    </div>
                    <span className="shrink-0 rounded-full bg-[var(--accent)]/10 px-2.5 py-0.5 text-[11px] font-medium text-[var(--accent)]">
                      {a.status}
                    </span>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>
    </AppShell>
  );
}
