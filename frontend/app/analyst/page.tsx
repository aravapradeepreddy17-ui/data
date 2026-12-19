"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import { Bot, Copy, FileDown, MessageSquarePlus, Send, Sparkles, User } from "lucide-react";
import { AppShell } from "@/components/layout/AppShell";
import { useAuth } from "@/components/providers/AuthProvider";
import { EChartBox } from "@/components/charts/EChartBox";
import { DataTable } from "@/components/tables/DataTable";
import { apiDownload, apiFetch } from "@/lib/api";
import { AnalysisResult } from "@/types";

function formatKpiVal(val: unknown, hint?: string): string {
  if (val === null || val === undefined) return "—";
  const num = Number(val);
  if (Number.isNaN(num)) return String(val);
  if (hint === "currency") {
    return num.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  }
  if (hint === "percentage") {
    return `${num.toFixed(2)}%`;
  }
  return num.toLocaleString(undefined, { maximumFractionDigits: 2 });
}

interface ConversationItem {
  conversation_id: string;
  dataset_id: string;
  title: string;
  created_at: string;
}

interface ChatMessage {
  role: "user" | "assistant";
  text: string;
  analysis?: AnalysisResult;
}

const SUGGESTED_QUESTIONS = [
  "What are the columns and data types in this dataset?",
  "Summarize missing values and data quality issues.",
  "Show a statistical summary of all numerical columns.",
  "Compare top categories by total value with a bar chart.",
  "Calculate correlation between numerical columns.",
];

export default function AnalystPage() {
  const { datasets, activeDatasetId } = useAuth();
  const activeDataset = datasets.find((d) => d.dataset_id === activeDatasetId);

  const [conversations, setConversations] = useState<ConversationItem[]>([]);
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  const [error, setError] = useState("");
  const [expandedTables, setExpandedTables] = useState<Record<string, boolean>>({});
  const messagesEndRef = useRef<HTMLDivElement | null>(null);
  const sendingRef = useRef(false);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages, sending]);

  const loadConversations = useCallback(async () => {
    if (!activeDatasetId) return;
    try {
      const res = await apiFetch<{ conversations: ConversationItem[] }>(
        `/analysis/conversations?dataset_id=${activeDatasetId}`
      );
      setConversations(res.conversations || []);
    } catch {
      // ignore
    }
  }, [activeDatasetId]);

  useEffect(() => {
    setConversationId(null);
    setMessages([]);
    loadConversations();
  }, [activeDatasetId, loadConversations]);

  const openConversation = async (convId: string) => {
    setError("");
    try {
      const res = await apiFetch<{
        messages: Array<{ role: "user" | "assistant"; message: string; analysis?: AnalysisResult }>;
      }>(`/analysis/conversations/${convId}`);
      setConversationId(convId);
      setMessages(
        res.messages.map((m) => ({
          role: m.role,
          text: m.message,
          analysis: m.analysis,
        }))
      );
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load conversation.");
    }
  };

  const handleSend = async (questionText?: string) => {
    const q = (questionText ?? input).trim();
    if (!q || !activeDatasetId || sending || sendingRef.current) return;

    sendingRef.current = true;
    const requestId =
      typeof crypto !== "undefined" && typeof crypto.randomUUID === "function"
        ? crypto.randomUUID()
        : `req_${Date.now()}_${Math.random().toString(36).slice(2)}`;

    setError("");
    setInput("");
    setMessages((prev) => [...prev, { role: "user", text: q }]);
    setSending(true);

    try {
      const res = await apiFetch<AnalysisResult>("/analysis/chat", {
        method: "POST",
        body: JSON.stringify({
          dataset_id: activeDatasetId,
          question: q,
          conversation_id: conversationId,
          request_id: requestId,
        }),
      });
      if (res.conversation_id) setConversationId(res.conversation_id);
      setMessages((prev) => [
        ...prev,
        { role: "assistant", text: res.direct_answer, analysis: res },
      ]);
      loadConversations();
    } catch (e) {
      setError(e instanceof Error ? e.message : "AI analysis request failed.");
    } finally {
      sendingRef.current = false;
      setSending(false);
    }
  };

  const handleExportPdf = async (analysisId: string) => {
    if (!activeDatasetId) return;
    try {
      const rep = await apiFetch<{ report_id: string }>("/reports/generate", {
        method: "POST",
        body: JSON.stringify({
          dataset_id: activeDatasetId,
          analysis_id: analysisId,
          format: "pdf",
        }),
      });
      await apiDownload(`/reports/${rep.report_id}/download`, `analysis_${analysisId}.pdf`);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to export report.");
    }
  };

  return (
    <AppShell title="AI Data Analyst">
      <div className="grid grid-cols-1 gap-5 lg:h-[calc(100vh-7rem)] lg:min-h-[540px] lg:grid-cols-12">
        {/* Left Panel: Schema & Conversations */}
        <div className="min-w-0 space-y-4 lg:col-span-3 lg:h-full lg:overflow-y-auto lg:pr-1">
          <div className="min-w-0 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4">
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-xs font-semibold uppercase tracking-wider text-[var(--text-muted)]">
                Active Dataset
              </h2>
              <button
                onClick={() => {
                  setConversationId(null);
                  setMessages([]);
                }}
                className="inline-flex shrink-0 items-center gap-1 rounded-md bg-[var(--accent)]/10 px-2 py-1 text-[11px] font-medium text-[var(--accent)] hover:bg-[var(--accent)]/20"
              >
                <MessageSquarePlus className="h-3 w-3" /> New Chat
              </button>
            </div>
            {activeDataset ? (
              <div className="min-w-0 space-y-2">
                <p
                  className="truncate text-sm font-semibold"
                  title={activeDataset.name}
                >
                  {activeDataset.name}
                </p>
                <p className="text-xs text-[var(--text-muted)]">
                  {activeDataset.row_count.toLocaleString()} rows · {activeDataset.column_count} columns
                </p>
                <div className="max-h-48 space-y-1 overflow-y-auto pt-2">
                  {activeDataset.schema_columns.map((c) => (
                    <div
                      key={c.name}
                      className="flex min-w-0 items-center justify-between gap-2 rounded bg-[var(--bg-muted)]/60 px-2 py-1 text-[11px]"
                    >
                      <span className="min-w-0 truncate font-medium" title={c.name}>
                        {c.name}
                      </span>
                      <span className="shrink-0 text-[var(--text-muted)]">{c.semantic_type}</span>
                    </div>
                  ))}
                </div>
              </div>
            ) : (
              <p className="text-xs text-[var(--text-muted)]">Upload a dataset first to start analyzing.</p>
            )}
          </div>

          <div className="min-w-0 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4">
            <h3 className="mb-2 text-xs font-semibold uppercase tracking-wider text-[var(--text-muted)]">
              Recent Conversations
            </h3>
            {conversations.length === 0 ? (
              <p className="text-xs text-[var(--text-muted)]">No conversations yet.</p>
            ) : (
              <div className="space-y-1.5">
                {conversations.map((c) => (
                  <button
                    key={c.conversation_id}
                    onClick={() => openConversation(c.conversation_id)}
                    title={c.title}
                    className={`w-full truncate rounded-lg px-2.5 py-2 text-left text-xs transition-colors ${
                      c.conversation_id === conversationId
                        ? "bg-[var(--accent)]/10 font-medium text-[var(--accent)]"
                        : "hover:bg-[var(--bg-muted)] text-[var(--text-secondary)]"
                    }`}
                  >
                    {c.title}
                  </button>
                ))}
              </div>
            )}
          </div>
        </div>

        {/* Main Chat Panel */}
        <div className="flex h-[calc(100vh-8.5rem)] min-h-[520px] min-w-0 flex-col overflow-hidden rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] lg:col-span-9 lg:h-full">
          <div className="flex-1 min-h-0 min-w-0 space-y-5 overflow-y-auto overflow-x-hidden p-4 pb-6 sm:p-5 sm:pb-6">
            {messages.length === 0 ? (
              <div className="flex h-full min-w-0 flex-col items-center justify-center py-8 text-center">
                <div className="mb-3 flex h-12 w-12 items-center justify-center rounded-2xl bg-[var(--accent)]/10 text-[var(--accent)]">
                  <Sparkles className="h-6 w-6" />
                </div>
                <h2 className="text-base font-semibold">Ask anything about your spreadsheet</h2>
                <p className="mt-1 max-w-md text-xs text-[var(--text-muted)] break-words [overflow-wrap:anywhere]">
                  Your question is grounded via dataset RAG, planned by Gemini, and computed deterministically with Python & Pandas.
                </p>
                <div className="mt-6 flex max-w-xl w-full flex-wrap justify-center gap-2">
                  {SUGGESTED_QUESTIONS.map((q) => (
                    <button
                      key={q}
                      disabled={!activeDatasetId}
                      onClick={() => handleSend(q)}
                      className="max-w-full rounded-lg border border-[var(--border-subtle)] px-3 py-1.5 text-left text-xs text-[var(--text-secondary)] whitespace-normal break-words [overflow-wrap:anywhere] hover:border-[var(--accent)] hover:text-[var(--accent)] disabled:opacity-40"
                    >
                      {q}
                    </button>
                  ))}
                </div>
              </div>
            ) : (
              messages.map((m, idx) => (
                <div key={idx} className={`flex min-w-0 gap-3 ${m.role === "user" ? "justify-end" : "justify-start"}`}>
                  {m.role === "assistant" && (
                    <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-[var(--accent)]/10 text-[var(--accent)]">
                      <Bot className="h-4 w-4" />
                    </div>
                  )}
                  <div
                    className={`min-w-0 max-w-full space-y-3 rounded-xl p-4 box-border ${
                      m.role === "user"
                        ? "max-w-[85%] sm:max-w-2xl bg-[var(--accent)] text-white text-sm"
                        : "flex-1 border border-[var(--border-subtle)] bg-[var(--bg-app)]/60"
                    }`}
                  >
                    <p className="text-sm leading-relaxed whitespace-pre-wrap break-words [overflow-wrap:anywhere]">{m.text}</p>

                    {m.analysis && (
                      <div className="min-w-0 max-w-full space-y-4 pt-2">
                        {m.analysis.key_findings.length > 0 && (
                          <div className="min-w-0">
                            <h4 className="mb-1.5 text-xs font-semibold uppercase tracking-wider text-[var(--text-muted)]">
                              Key Findings
                            </h4>
                            <ul className="list-disc space-y-1 pl-4 text-xs text-[var(--text-secondary)]">
                              {m.analysis.key_findings.map((f, i) => (
                                <li key={i} className="break-words [overflow-wrap:anywhere]">{f}</li>
                              ))}
                            </ul>
                          </div>
                        )}

                        {m.analysis.methodology && (
                          <div className="rounded-lg bg-[var(--bg-muted)]/60 px-3 py-2 text-xs text-[var(--text-secondary)] break-words [overflow-wrap:anywhere]">
                            <strong>Methodology:</strong> {m.analysis.methodology}
                          </div>
                        )}

                        {m.analysis.dashboard && (
                          <div className="space-y-1 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 py-2.5">
                            <div className="flex flex-wrap items-center justify-between gap-2">
                              <h4 className="text-sm font-semibold break-words [overflow-wrap:anywhere]">
                                {m.analysis.dashboard.title || "Generated Dashboard"}
                              </h4>
                              {m.analysis.dashboard.resolved_date_range?.label && (
                                <span className="rounded-full bg-[var(--accent)]/10 px-2.5 py-0.5 text-[11px] font-medium text-[var(--accent)]">
                                  {m.analysis.dashboard.resolved_date_range.label}
                                  {m.analysis.dashboard.resolved_date_range.start_date
                                    ? ` (${m.analysis.dashboard.resolved_date_range.start_date} – ${m.analysis.dashboard.resolved_date_range.end_date})`
                                    : ""}
                                </span>
                              )}
                            </div>
                            {m.analysis.dashboard.description && (
                              <p className="text-xs text-[var(--text-muted)] break-words [overflow-wrap:anywhere]">
                                {m.analysis.dashboard.description}
                              </p>
                            )}
                          </div>
                        )}

                        {m.analysis.kpis && m.analysis.kpis.length > 0 && (
                          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
                            {m.analysis.kpis.map((kpi, ki) => (
                              <div
                                key={ki}
                                className="min-w-0 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-3.5"
                              >
                                <p className="text-[11px] font-medium uppercase tracking-wider text-[var(--text-muted)] break-words [overflow-wrap:anywhere]">
                                  {kpi.label}
                                </p>
                                <p className="mt-1 text-lg font-bold tracking-tight text-[var(--text-primary)]">
                                  {formatKpiVal(kpi.value, kpi.format_hint)}
                                </p>
                              </div>
                            ))}
                          </div>
                        )}

                        {m.analysis.charts && m.analysis.charts.length > 0 ? (
                          <div
                            className={`grid grid-cols-1 gap-4 ${
                              m.analysis.charts.length > 1 ? "xl:grid-cols-2" : ""
                            }`}
                          >
                            {m.analysis.charts.map((ch, ci) => (
                              <div key={ci} className="min-w-0">
                                <EChartBox
                                  spec={ch.spec}
                                  height={m.analysis!.charts!.length > 1 ? 300 : 320}
                                />
                              </div>
                            ))}
                          </div>
                        ) : (
                          m.analysis.visualization && (
                            <EChartBox spec={m.analysis.visualization} height={320} />
                          )
                        )}

                        {m.analysis.dashboard?.tables && m.analysis.dashboard.tables.length > 0 && (
                          <div className="space-y-3">
                            {m.analysis.dashboard.tables.map((tbl, ti) => (
                              <div key={ti} className="min-w-0 space-y-1.5">
                                <h5 className="text-xs font-semibold text-[var(--text-secondary)] break-words [overflow-wrap:anywhere]">
                                  {tbl.title}
                                </h5>
                                <DataTable columns={tbl.columns} rows={tbl.rows} maxHeight="260px" />
                              </div>
                            ))}
                          </div>
                        )}

                        {m.analysis.data.length > 0 &&
                          m.analysis.columns.length > 0 &&
                          (m.analysis.show_table !== false ||
                            expandedTables[m.analysis.analysis_id]) && (
                            <DataTable
                              columns={m.analysis.columns}
                              rows={m.analysis.data}
                              maxHeight="280px"
                            />
                          )}

                        <div className="flex flex-wrap items-center gap-2 pt-1">
                          {m.analysis.data.length > 0 &&
                            m.analysis.columns.length > 0 &&
                            m.analysis.show_table === false && (
                              <button
                                onClick={() =>
                                  setExpandedTables((prev) => ({
                                    ...prev,
                                    [m.analysis!.analysis_id]: !prev[m.analysis!.analysis_id],
                                  }))
                                }
                                className="inline-flex shrink-0 items-center gap-1 rounded border border-[var(--border-subtle)] px-2.5 py-1 text-[11px] hover:bg-[var(--bg-muted)]"
                              >
                                {expandedTables[m.analysis.analysis_id] ? "Hide Table" : "Show Table"}
                              </button>
                            )}
                          <button
                            onClick={() => navigator.clipboard.writeText(m.text)}
                            className="inline-flex shrink-0 items-center gap-1 rounded border border-[var(--border-subtle)] px-2.5 py-1 text-[11px] hover:bg-[var(--bg-muted)]"
                          >
                            <Copy className="h-3 w-3" /> Copy
                          </button>
                          <button
                            onClick={() => handleExportPdf(m.analysis!.analysis_id)}
                            className="inline-flex shrink-0 items-center gap-1 rounded border border-[var(--border-subtle)] px-2.5 py-1 text-[11px] hover:bg-[var(--bg-muted)]"
                          >
                            <FileDown className="h-3 w-3" /> Export PDF
                          </button>
                        </div>

                        {m.analysis.suggested_followups.length > 0 && (
                          <div className="flex max-w-full flex-wrap gap-1.5 pt-1">
                            {m.analysis.suggested_followups.map((fq, i) => (
                              <button
                                key={i}
                                onClick={() => handleSend(fq)}
                                className="max-w-full rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2.5 py-1 text-left text-[11px] text-[var(--accent)] whitespace-normal break-words [overflow-wrap:anywhere] hover:border-[var(--accent)]"
                              >
                                {fq}
                              </button>
                            ))}
                          </div>
                        )}
                      </div>
                    )}
                  </div>
                  {m.role === "user" && (
                    <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-[var(--bg-muted)]">
                      <User className="h-4 w-4" />
                    </div>
                  )}
                </div>
              ))
            )}
            {sending && (
              <div className="flex items-center gap-2 text-xs text-[var(--text-muted)]">
                <div className="h-4 w-4 shrink-0 animate-spin rounded-full border-2 border-[var(--accent)] border-t-transparent" />
                <span className="break-words [overflow-wrap:anywhere]">
                  Retrieving RAG context, planning with Gemini, and executing Pandas...
                </span>
              </div>
            )}
            {error && (
              <div className="rounded-lg border border-red-300 bg-red-50 p-3 text-xs text-red-700 break-words [overflow-wrap:anywhere] dark:border-red-900 dark:bg-red-950/40 dark:text-red-300">
                {error}
              </div>
            )}
            <div ref={messagesEndRef} />
          </div>

          <form
            onSubmit={(e) => {
              e.preventDefault();
              handleSend();
            }}
            className="relative z-10 flex w-full shrink-0 items-center gap-2 border-t border-[var(--border-subtle)] bg-[var(--bg-surface)] p-3 sm:p-4"
          >
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              disabled={!activeDatasetId || sending}
              placeholder={
                activeDatasetId
                  ? "Ask a question about your dataset (e.g., 'Show monthly sales trend')..."
                  : "Select or upload a dataset first..."
              }
              className="min-w-0 flex-1 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-app)] px-3.5 py-2.5 text-sm outline-none focus:border-[var(--accent)]"
            />
            <button
              type="submit"
              disabled={!activeDatasetId || !input.trim() || sending}
              className="inline-flex shrink-0 items-center gap-1.5 rounded-lg bg-[var(--accent)] px-4 py-2.5 text-sm font-medium text-white hover:bg-[var(--accent-hover)] disabled:opacity-50"
            >
              <Send className="h-4 w-4" />
              <span>Analyze</span>
            </button>
          </form>
        </div>
      </div>
    </AppShell>
  );
}
