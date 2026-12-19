"use client";

import React, { useEffect, useRef } from "react";
import * as echarts from "echarts";
import { Download } from "lucide-react";
import { VisualizationSpec } from "@/types";
import { useAuth } from "@/components/providers/AuthProvider";

interface EChartBoxProps {
  spec: VisualizationSpec;
  height?: number;
}

export function EChartBox({ spec, height = 360 }: EChartBoxProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const chartRef = useRef<echarts.ECharts | null>(null);
  const { theme } = useAuth();

  useEffect(() => {
    if (!containerRef.current) return;
    if (chartRef.current) {
      chartRef.current.dispose();
    }
    const instance = echarts.init(containerRef.current, theme === "dark" ? "dark" : undefined);
    chartRef.current = instance;

    const baseOption = (spec.option || {}) as Record<string, unknown>;
    const existingGrid = (baseOption.grid as Record<string, unknown>) || {};
    const existingTooltip = (baseOption.tooltip as Record<string, unknown>) || {};
    const opt = {
      backgroundColor: "transparent",
      ...baseOption,
      grid: {
        containLabel: true,
        left: 12,
        right: 16,
        ...existingGrid,
      },
      tooltip: {
        confine: true,
        ...existingTooltip,
      },
    };
    instance.setOption(opt as echarts.EChartsOption);

    const handleResize = () => instance.resize();
    window.addEventListener("resize", handleResize);
    const ro = typeof ResizeObserver !== "undefined" ? new ResizeObserver(handleResize) : null;
    if (ro && containerRef.current) {
      ro.observe(containerRef.current);
    }
    return () => {
      window.removeEventListener("resize", handleResize);
      ro?.disconnect();
      instance.dispose();
      chartRef.current = null;
    };
  }, [spec, theme]);

  const handleDownloadPng = () => {
    if (!chartRef.current) return;
    const url = chartRef.current.getDataURL({
      type: "png",
      pixelRatio: 2,
      backgroundColor: theme === "dark" ? "#111827" : "#ffffff",
    });
    const a = document.createElement("a");
    a.href = url;
    a.download = `${(spec.title || "chart").toLowerCase().replace(/\s+/g, "_")}.png`;
    a.click();
  };

  const hasChartData =
    Boolean(spec?.option) &&
    (!Array.isArray(spec?.data) || spec.data.length > 0);

  if (!hasChartData) {
    return (
      <div className="w-full max-w-full min-w-0 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-6 text-center text-xs text-[var(--text-muted)]">
        No chart data available for this result.
      </div>
    );
  }

  return (
    <div className="w-full max-w-full min-w-0 overflow-hidden rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4">
      <div className="mb-2 flex items-center justify-end gap-2">
        <button
          onClick={handleDownloadPng}
          className="inline-flex shrink-0 items-center gap-1.5 rounded-lg border border-[var(--border-subtle)] px-2.5 py-1 text-xs font-medium text-[var(--text-secondary)] hover:bg-[var(--bg-muted)]"
          title="Export chart as PNG"
        >
          <Download className="h-3.5 w-3.5" />
          PNG
        </button>
      </div>
      <div ref={containerRef} className="w-full min-w-0" style={{ width: "100%", height }} />
    </div>
  );
}
