"use client";

import React, { useCallback, useEffect, useState } from "react";
import { ArrowDown, ArrowUp, Plus, Save, Trash2 } from "lucide-react";
import { AppShell } from "@/components/layout/AppShell";
import { useAuth } from "@/components/providers/AuthProvider";
import { EChartBox } from "@/components/charts/EChartBox";
import { DataTable } from "@/components/tables/DataTable";
import { apiFetch } from "@/lib/api";
import { DashboardCard, DashboardRecord, VisualizationSpec } from "@/types";

export default function DashboardsPage() {
  const { datasets, activeDatasetId } = useAuth();
  const activeDataset = datasets.find((d) => d.dataset_id === activeDatasetId);

  const [dashboards, setDashboards] = useState<DashboardRecord[]>([]);
  const [selected, setSelected] = useState<DashboardRecord | null>(null);
  const [newTitle, setNewTitle] = useState("");
  const [error, setError] = useState("");

  const loadDashboards = useCallback(async () => {
    try {
      const res = await apiFetch<{ dashboards: DashboardRecord[] }>("/dashboards");
      setDashboards(res.dashboards || []);
      if (!selected && res.dashboards?.length) {
        setSelected(res.dashboards[0]);
      }
    } catch {
      // ignore
    }
  }, [selected]);

  useEffect(() => {
    loadDashboards();
  }, [loadDashboards]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeDatasetId || !newTitle.trim()) return;
    setError("");
    try {
      const initialCards: DashboardCard[] = activeDataset
        ? [
            {
              card_id: `kpi_${Date.now()}`,
              title: "Dataset Rows",
              card_type: "kpi",
              w: 4,
              h: 2,
              order: 0,
              config: { value: activeDataset.row_count.toLocaleString(), subtitle: activeDataset.name },
            },
            {
              card_id: `kpi2_${Date.now()}`,
              title: "Columns",
              card_type: "kpi",
              w: 4,
              h: 2,
              order: 1,
              config: { value: activeDataset.column_count, subtitle: "Schema fields" },
            },
          ]
        : [];
      const created = await apiFetch<DashboardRecord>("/dashboards", {
        method: "POST",
        body: JSON.stringify({
          dataset_id: activeDatasetId,
          title: newTitle.trim(),
          cards: initialCards,
        }),
      });
      setNewTitle("");
      setSelected(created);
      await loadDashboards();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create dashboard.");
    }
  };

  const handleAddChartCard = async () => {
    if (!selected || !activeDataset) return;
    const catCol = activeDataset.schema_columns.find((c) => c.semantic_type === "categorical")?.name || activeDataset.schema_columns[0]?.name;
    const numCol = activeDataset.schema_columns.find((c) => c.semantic_type === "numerical")?.name;
    try {
      const res = await apiFetch<{ spec: VisualizationSpec }>("/visualizations/generate", {
        method: "POST",
        body: JSON.stringify({
          dataset_id: activeDataset.dataset_id,
          chart_type: "bar",
          x_column: catCol,
          y_column: numCol,
          aggregation: "sum",
        }),
      });
      const newCard: DashboardCard = {
        card_id: `chart_${Date.now()}`,
        title: res.spec.title,
        card_type: "chart",
        w: 6,
        h: 4,
        order: selected.cards.length,
        config: { spec: res.spec },
      };
      const updated = { ...selected, cards: [...selected.cards, newCard] };
      setSelected(updated);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not add chart card.");
    }
  };

  const handleSaveLayout = async () => {
    if (!selected) return;
    try {
      const updated = await apiFetch<DashboardRecord>(`/dashboards/${selected.dashboard_id}`, {
        method: "PUT",
        body: JSON.stringify({ title: selected.title, cards: selected.cards }),
      });
      setSelected(updated);
      await loadDashboards();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save layout.");
    }
  };

  const moveCard = (index: number, dir: -1 | 1) => {
    if (!selected) return;
    const next = [...selected.cards];
    const target = index + dir;
    if (target < 0 || target >= next.length) return;
    [next[index], next[target]] = [next[target], next[index]];
    setSelected({ ...selected, cards: next.map((c, i) => ({ ...c, order: i })) });
  };

  const removeCard = (cardId: string) => {
    if (!selected) return;
    setSelected({ ...selected, cards: selected.cards.filter((c) => c.card_id !== cardId) });
  };

  const handleDeleteDashboard = async (id: string) => {
    await apiFetch(`/dashboards/${id}`, { method: "DELETE" });
    setSelected(null);
    await loadDashboards();
  };

  return (
    <AppShell title="Dashboards">
      <div className="space-y-6">
        <form
          onSubmit={handleCreate}
          className="flex flex-wrap items-center gap-3 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4"
        >
          <input
            type="text"
            value={newTitle}
            onChange={(e) => setNewTitle(e.target.value)}
            placeholder="New dashboard title..."
            className="flex-1 min-w-[200px] rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-app)] px-3 py-2 text-sm outline-none focus:border-[var(--accent)]"
          />
          <button
            type="submit"
            disabled={!activeDatasetId || !newTitle.trim()}
            className="inline-flex items-center gap-1.5 rounded-lg bg-[var(--accent)] px-4 py-2 text-xs font-medium text-white hover:bg-[var(--accent-hover)] disabled:opacity-50"
          >
            <Plus className="h-3.5 w-3.5" /> Create Dashboard
          </button>
        </form>

        {error && <div className="rounded-lg bg-red-50 p-3 text-xs text-red-700">{error}</div>}

        <div className="flex flex-wrap gap-2">
          {dashboards.map((d) => (
            <button
              key={d.dashboard_id}
              onClick={() => setSelected(d)}
              className={`rounded-lg border px-3 py-1.5 text-xs font-medium ${
                selected?.dashboard_id === d.dashboard_id
                  ? "border-[var(--accent)] bg-[var(--accent)]/10 text-[var(--accent)]"
                  : "border-[var(--border-subtle)] bg-[var(--bg-surface)]"
              }`}
            >
              {d.title}
            </button>
          ))}
        </div>

        {selected ? (
          <div className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4">
              <h2 className="text-base font-semibold">{selected.title}</h2>
              <div className="flex flex-wrap gap-2">
                <button
                  onClick={handleAddChartCard}
                  className="inline-flex items-center gap-1 rounded-lg border border-[var(--border-subtle)] px-3 py-1.5 text-xs hover:bg-[var(--bg-muted)]"
                >
                  <Plus className="h-3.5 w-3.5" /> Add Chart Card
                </button>
                <button
                  onClick={handleSaveLayout}
                  className="inline-flex items-center gap-1 rounded-lg bg-[var(--accent)] px-3 py-1.5 text-xs font-medium text-white hover:bg-[var(--accent-hover)]"
                >
                  <Save className="h-3.5 w-3.5" /> Save Layout
                </button>
                <button
                  onClick={() => handleDeleteDashboard(selected.dashboard_id)}
                  className="inline-flex items-center gap-1 rounded-lg border border-red-300 px-3 py-1.5 text-xs text-red-600 hover:bg-red-50"
                >
                  <Trash2 className="h-3.5 w-3.5" /> Delete
                </button>
              </div>
            </div>

            <div className="grid grid-cols-1 gap-4 md:grid-cols-12">
              {selected.cards.map((card, idx) => (
                <div
                  key={card.card_id}
                  className={`rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4 ${
                    card.w >= 6 ? "md:col-span-6" : "md:col-span-4"
                  }`}
                >
                  <div className="mb-3 flex items-center justify-between">
                    <span className="text-xs font-semibold text-[var(--text-secondary)]">{card.title}</span>
                    <div className="flex items-center gap-1">
                      <button onClick={() => moveCard(idx, -1)} className="rounded p-1 hover:bg-[var(--bg-muted)]">
                        <ArrowUp className="h-3 w-3" />
                      </button>
                      <button onClick={() => moveCard(idx, 1)} className="rounded p-1 hover:bg-[var(--bg-muted)]">
                        <ArrowDown className="h-3 w-3" />
                      </button>
                      <button onClick={() => removeCard(card.card_id)} className="rounded p-1 text-red-500 hover:bg-red-500/10">
                        <Trash2 className="h-3 w-3" />
                      </button>
                    </div>
                  </div>
                  {card.card_type === "kpi" && (
                    <div>
                      <div className="text-2xl font-bold">{String(card.config.value ?? "—")}</div>
                      <div className="text-xs text-[var(--text-muted)]">{String(card.config.subtitle ?? "")}</div>
                    </div>
                  )}
                  {card.card_type === "chart" && Boolean(card.config.spec) && (
                    <EChartBox spec={card.config.spec as VisualizationSpec} height={260} />
                  )}
                  {card.card_type === "table" && Array.isArray(card.config.columns) && Array.isArray(card.config.rows) && (
                    <DataTable
                      columns={card.config.columns as string[]}
                      rows={card.config.rows as Record<string, unknown>[]}
                      maxHeight="260px"
                    />
                  )}
                  {card.card_type === "text" && (
                    <p className="text-xs leading-relaxed text-[var(--text-secondary)]">
                      {String(card.config.text ?? "")}
                    </p>
                  )}
                </div>
              ))}
            </div>
          </div>
        ) : (
          <div className="rounded-xl border border-dashed border-[var(--border-subtle)] p-10 text-center text-xs text-[var(--text-muted)]">
            Create a dashboard above to organize KPIs and charts for your dataset.
          </div>
        )}
      </div>
    </AppShell>
  );
}
