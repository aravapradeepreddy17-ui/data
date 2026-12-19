"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Search, Trash2 } from "lucide-react";
import { AppShell } from "@/components/layout/AppShell";
import { DataTable } from "@/components/tables/DataTable";
import { EChartBox } from "@/components/charts/EChartBox";
import { apiFetch } from "@/lib/api";
import { AnalysisResult } from "@/types";

export default function HistoryPage() {
  const [analyses, setAnalyses] = useState<AnalysisResult[]>([]);
  const [query, setQuery] = useState("");
  const [selected, setSelected] = useState<AnalysisResult | null>(null);

  const loadHistory = useCallback(async () => {
    try {
      const res = await apiFetch<{ analyses: AnalysisResult[] }>("/analysis/history");
      setAnalyses(res.analyses || []);
    } catch {
      // ignore
    }
  }, []);

  useEffect(() => {
    loadHistory();
  }, [loadHistory]);

  const handleDelete = async (id: string) => {
    await apiFetch(`/analysis/${id}`, { method: "DELETE" });
    if (selected?.analysis_id === id) setSelected(null);
    loadHistory();
  };

  const filtered = analyses.filter((a) =>
    a.question.toLowerCase().includes(query.toLowerCase()) ||
    a.intent.toLowerCase().includes(query.toLowerCase())
  );

  return (
    <AppShell title="Analysis History">
      <div className="space-y-5">
        <div className="relative">
          <Search className="absolute left-3 top-2.5 h-4 w-4 text-[var(--text-muted)]" />
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search past questions or analysis intents..."
            className="w-full rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] py-2 pl-9 pr-4 text-sm outline-none focus:border-[var(--accent)]"
          />
        </div>

        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          <div className="space-y-2.5 lg:col-span-5">
            {filtered.length === 0 ? (
              <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-6 text-center text-xs text-[var(--text-muted)]">
                No analysis records found.
              </div>
            ) : (
              filtered.map((a) => (
                <div
                  key={a.analysis_id}
                  onClick={() => setSelected(a)}
                  className={`cursor-pointer rounded-xl border p-4 transition-colors ${
                    selected?.analysis_id === a.analysis_id
                      ? "border-[var(--accent)] bg-[var(--accent)]/5"
                      : "border-[var(--border-subtle)] bg-[var(--bg-surface)] hover:border-[var(--text-muted)]"
                  }`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <p className="text-sm font-medium">{a.question}</p>
                    <button
                      onClick={(e) => {
                        e.stopPropagation();
                        handleDelete(a.analysis_id);
                      }}
                      className="rounded p-1 text-[var(--text-muted)] hover:text-red-600"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                  <p className="mt-1 text-xs text-[var(--text-muted)]">
                    {a.intent} · {a.status} · {new Date(a.created_at).toLocaleString()}
                  </p>
                </div>
              ))
            )}
          </div>

          <div className="lg:col-span-7">
            {selected ? (
              <div className="space-y-4 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5">
                <h2 className="text-base font-semibold">{selected.question}</h2>
                <p className="text-sm text-[var(--text-secondary)]">{selected.direct_answer}</p>
                {selected.visualization && <EChartBox spec={selected.visualization} height={300} />}
                {selected.data.length > 0 && selected.columns.length > 0 && (
                  <DataTable columns={selected.columns} rows={selected.data} maxHeight="280px" />
                )}
              </div>
            ) : (
              <div className="rounded-xl border border-dashed border-[var(--border-subtle)] p-10 text-center text-xs text-[var(--text-muted)]">
                Select an analysis from the left to inspect its results and chart.
              </div>
            )}
          </div>
        </div>
      </div>
    </AppShell>
  );
}
