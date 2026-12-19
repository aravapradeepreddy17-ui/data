"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Download, FileSpreadsheet, RefreshCw, Trash2, Upload } from "lucide-react";
import { AppShell } from "@/components/layout/AppShell";
import { useAuth } from "@/components/providers/AuthProvider";
import { DataTable } from "@/components/tables/DataTable";
import { apiDownload, apiFetch } from "@/lib/api";
import { DatasetMetadata, DatasetPreview, DatasetProfile } from "@/types";

export default function DatasetsPage() {
  const { datasets, activeDatasetId, setActiveDatasetId, refreshDatasets } = useAuth();
  const [uploading, setUploading] = useState(false);
  const [dragActive, setDragActive] = useState(false);
  const [error, setError] = useState("");
  const [preview, setPreview] = useState<DatasetPreview | null>(null);
  const [profile, setProfile] = useState<DatasetProfile | null>(null);
  const [page, setPage] = useState(1);
  const [loadingDetail, setLoadingDetail] = useState(false);

  const selectedDataset: DatasetMetadata | undefined = datasets.find(
    (d) => d.dataset_id === activeDatasetId
  );

  const loadDatasetDetails = useCallback(async (dsId: string, pageNum: number) => {
    setLoadingDetail(true);
    try {
      const [prev, prof] = await Promise.all([
        apiFetch<DatasetPreview>(`/datasets/${dsId}/preview?page=${pageNum}&page_size=25`),
        apiFetch<DatasetProfile>(`/datasets/${dsId}/statistics`),
      ]);
      setPreview(prev);
      setProfile(prof);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load dataset preview.");
    } finally {
      setLoadingDetail(false);
    }
  }, []);

  useEffect(() => {
    if (activeDatasetId) {
      loadDatasetDetails(activeDatasetId, page);
    } else {
      setPreview(null);
      setProfile(null);
    }
  }, [activeDatasetId, page, loadDatasetDetails]);

  const handleUpload = async (file: File) => {
    if (uploading) return;
    setError("");
    setUploading(true);
    try {
      const formData = new FormData();
      formData.append("file", file);
      const created = await apiFetch<DatasetMetadata>("/datasets/upload", {
        method: "POST",
        body: formData,
      });
      await refreshDatasets();
      setActiveDatasetId(created.dataset_id);
      setPage(1);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Upload failed.");
    } finally {
      setUploading(false);
    }
  };

  const handleWorksheetChange = async (sheet: string) => {
    if (!selectedDataset) return;
    setError("");
    try {
      await apiFetch(`/datasets/${selectedDataset.dataset_id}/worksheet`, {
        method: "POST",
        body: JSON.stringify({ worksheet_name: sheet }),
      });
      await refreshDatasets();
      await loadDatasetDetails(selectedDataset.dataset_id, 1);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to switch worksheet.");
    }
  };

  const handleDelete = async (dsId: string) => {
    setError("");
    try {
      await apiFetch(`/datasets/${dsId}`, { method: "DELETE" });
      await refreshDatasets();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to delete dataset.");
    }
  };

  return (
    <AppShell title="My Datasets">
      <div className="space-y-6">
        {/* Upload Dropzone */}
        <div
          onDragOver={(e) => {
            e.preventDefault();
            setDragActive(true);
          }}
          onDragLeave={() => setDragActive(false)}
          onDrop={(e) => {
            e.preventDefault();
            setDragActive(false);
            const f = e.dataTransfer.files?.[0];
            if (f) handleUpload(f);
          }}
          className={`flex flex-col items-center justify-center rounded-xl border-2 border-dashed p-8 text-center transition-colors ${
            dragActive
              ? "border-[var(--accent)] bg-[var(--accent)]/5"
              : "border-[var(--border-subtle)] bg-[var(--bg-surface)]"
          }`}
        >
          <Upload className="mb-3 h-8 w-8 text-[var(--accent)]" />
          <p className="text-sm font-medium">
            {uploading ? "Uploading, profiling & generating RAG context..." : "Drag & drop your Excel (.xlsx, .xls) or CSV file"}
          </p>
          <p className="mt-1 text-xs text-[var(--text-muted)]">Max 50 MB · Automatically profiles columns & builds RAG context</p>
          <label className={`mt-4 rounded-lg bg-[var(--accent)] px-4 py-2 text-xs font-medium text-white ${uploading ? "cursor-not-allowed opacity-60" : "cursor-pointer hover:bg-[var(--accent-hover)]"}`}>
            {uploading ? "Processing..." : "Browse File"}
            <input
              type="file"
              accept=".csv,.xlsx,.xls"
              className="hidden"
              disabled={uploading}
              onChange={(e) => {
                const f = e.target.files?.[0];
                e.target.value = "";
                if (f) handleUpload(f);
              }}
            />
          </label>
        </div>

        {error && (
          <div className="rounded-xl border border-red-300 bg-red-50 p-3 text-xs text-red-700">
            {error}
          </div>
        )}

        {/* Dataset List */}
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
          {datasets.map((d) => {
            const isSelected = d.dataset_id === activeDatasetId;
            return (
              <div
                key={d.dataset_id}
                onClick={() => {
                  setActiveDatasetId(d.dataset_id);
                  setPage(1);
                }}
                className={`cursor-pointer rounded-xl border p-4 transition-all ${
                  isSelected
                    ? "border-[var(--accent)] bg-[var(--accent)]/5"
                    : "border-[var(--border-subtle)] bg-[var(--bg-surface)] hover:border-[var(--text-muted)]"
                }`}
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="flex items-center gap-2.5 min-w-0">
                    <FileSpreadsheet className="h-5 w-5 shrink-0 text-[var(--accent)]" />
                    <div className="min-w-0">
                      <p className="truncate text-sm font-semibold">{d.name}</p>
                      <p className="truncate text-xs text-[var(--text-muted)]">{d.original_filename}</p>
                    </div>
                  </div>
                  <div className="flex items-center gap-1" onClick={(e) => e.stopPropagation()}>
                    <button
                      onClick={() => apiDownload(`/datasets/${d.dataset_id}/download?version=${d.active_version}&fmt=csv`, `${d.name}.csv`)}
                      className="rounded p-1.5 text-[var(--text-muted)] hover:bg-[var(--bg-muted)] hover:text-[var(--text-primary)]"
                      title="Download CSV"
                    >
                      <Download className="h-3.5 w-3.5" />
                    </button>
                    <button
                      onClick={() => handleDelete(d.dataset_id)}
                      className="rounded p-1.5 text-[var(--text-muted)] hover:bg-red-500/10 hover:text-red-600"
                      title="Delete dataset"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                </div>
                <div className="mt-3 flex flex-wrap gap-2 text-[11px] text-[var(--text-secondary)]">
                  <span className="rounded bg-[var(--bg-muted)] px-2 py-0.5">{d.file_format.toUpperCase()}</span>
                  <span className="rounded bg-[var(--bg-muted)] px-2 py-0.5">{d.row_count.toLocaleString()} rows</span>
                  <span className="rounded bg-[var(--bg-muted)] px-2 py-0.5">{d.column_count} cols</span>
                  <span className="rounded bg-emerald-500/10 px-2 py-0.5 text-emerald-600">RAG: {d.rag_status}</span>
                </div>
              </div>
            );
          })}
        </div>

        {/* Selected Dataset Explorer & Profile */}
        {selectedDataset && (
          <div className="space-y-4 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h2 className="text-base font-semibold">{selectedDataset.name} — Explorer & Profile</h2>
                <p className="text-xs text-[var(--text-muted)]">
                  Active version: {selectedDataset.active_version} · Quality Score:{" "}
                  <strong className="text-[var(--text-primary)]">{profile?.quality_score ?? "—"}/100</strong>
                </p>
              </div>
              <div className="flex items-center gap-2">
                {selectedDataset.available_worksheets.length > 1 && (
                  <select
                    value={selectedDataset.worksheet_name || ""}
                    onChange={(e) => handleWorksheetChange(e.target.value)}
                    className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-app)] px-2.5 py-1.5 text-xs"
                  >
                    {selectedDataset.available_worksheets.map((ws) => (
                      <option key={ws} value={ws}>
                        Sheet: {ws}
                      </option>
                    ))}
                  </select>
                )}
                <button
                  onClick={() => loadDatasetDetails(selectedDataset.dataset_id, page)}
                  className="inline-flex items-center gap-1 rounded-lg border border-[var(--border-subtle)] px-3 py-1.5 text-xs hover:bg-[var(--bg-muted)]"
                >
                  <RefreshCw className="h-3.5 w-3.5" /> Refresh
                </button>
              </div>
            </div>

            {profile && (
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                <div className="rounded-lg bg-[var(--bg-muted)]/60 p-3">
                  <div className="text-[11px] text-[var(--text-muted)]">Missing Cells</div>
                  <div className="text-base font-semibold">
                    {profile.total_missing_cells} ({profile.missing_cell_percentage}%)
                  </div>
                </div>
                <div className="rounded-lg bg-[var(--bg-muted)]/60 p-3">
                  <div className="text-[11px] text-[var(--text-muted)]">Duplicate Rows</div>
                  <div className="text-base font-semibold">{profile.duplicate_row_count}</div>
                </div>
                <div className="rounded-lg bg-[var(--bg-muted)]/60 p-3">
                  <div className="text-[11px] text-[var(--text-muted)]">Empty Columns</div>
                  <div className="text-base font-semibold">{profile.empty_column_names.length}</div>
                </div>
                <div className="rounded-lg bg-[var(--bg-muted)]/60 p-3">
                  <div className="text-[11px] text-[var(--text-muted)]">Quality Issues</div>
                  <div className="text-base font-semibold">{profile.issues.length}</div>
                </div>
              </div>
            )}

            {loadingDetail ? (
              <p className="text-xs text-[var(--text-muted)]">Loading preview...</p>
            ) : (
              preview && (
                <div className="space-y-3">
                  <DataTable columns={preview.columns} rows={preview.rows} />
                  <div className="flex items-center justify-between text-xs text-[var(--text-muted)]">
                    <span>
                      Page {preview.page} of {preview.total_pages} ({preview.total_rows.toLocaleString()} total rows)
                    </span>
                    <div className="flex gap-2">
                      <button
                        disabled={page <= 1}
                        onClick={() => setPage((p) => Math.max(1, p - 1))}
                        className="rounded border border-[var(--border-subtle)] px-3 py-1 disabled:opacity-40"
                      >
                        Previous
                      </button>
                      <button
                        disabled={page >= preview.total_pages}
                        onClick={() => setPage((p) => p + 1)}
                        className="rounded border border-[var(--border-subtle)] px-3 py-1 disabled:opacity-40"
                      >
                        Next
                      </button>
                    </div>
                  </div>
                </div>
              )
            )}
          </div>
        )}
      </div>
    </AppShell>
  );
}
