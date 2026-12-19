"use client";

import React, { useMemo, useState } from "react";
import {
  ColumnDef,
  SortingState,
  flexRender,
  getCoreRowModel,
  getSortedRowModel,
  useReactTable,
} from "@tanstack/react-table";
import { ArrowUpDown } from "lucide-react";

interface DataTableProps {
  columns: string[];
  rows: Record<string, unknown>[];
  maxHeight?: string;
}

export function DataTable({ columns, rows, maxHeight = "440px" }: DataTableProps) {
  const [sorting, setSorting] = useState<SortingState>([]);

  const colDefs = useMemo<ColumnDef<Record<string, unknown>>[]>(
    () =>
      columns.map((col) => ({
        accessorKey: col,
        header: ({ column }) => (
          <button
            type="button"
            onClick={() => column.toggleSorting(column.getIsSorted() === "asc")}
            className="inline-flex max-w-[220px] items-center gap-1 text-left font-semibold text-xs uppercase tracking-wider text-[var(--text-secondary)] hover:text-[var(--text-primary)] whitespace-normal break-words [overflow-wrap:anywhere]"
          >
            {col}
            <ArrowUpDown className="h-3 w-3 shrink-0 opacity-60" />
          </button>
        ),
        cell: ({ getValue }) => {
          const val = getValue();
          if (val === null || val === undefined || val === "") {
            return <span className="text-[var(--text-muted)] italic">null</span>;
          }
          return <span className="block max-w-[260px] break-words [overflow-wrap:anywhere]">{String(val)}</span>;
        },
      })),
    [columns]
  );

  const table = useReactTable({
    data: rows,
    columns: colDefs,
    state: { sorting },
    onSortingChange: setSorting,
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
  });

  if (!columns.length) {
    return (
      <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-8 text-center text-sm text-[var(--text-muted)]">
        No columns to display.
      </div>
    );
  }

  return (
    <div
      className="w-full max-w-full min-w-0 overflow-auto rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)]"
      style={{ maxHeight }}
    >
      <table className="w-full border-collapse text-left text-sm">
        <thead className="sticky top-0 z-10 bg-[var(--bg-muted)] border-b border-[var(--border-subtle)]">
          {table.getHeaderGroups().map((hg) => (
            <tr key={hg.id}>
              {hg.headers.map((header) => (
                <th key={header.id} className="px-4 py-2.5">
                  {header.isPlaceholder
                    ? null
                    : flexRender(header.column.columnDef.header, header.getContext())}
                </th>
              ))}
            </tr>
          ))}
        </thead>
        <tbody className="divide-y divide-[var(--border-subtle)]">
          {table.getRowModel().rows.length === 0 ? (
            <tr>
              <td colSpan={columns.length} className="px-4 py-8 text-center text-[var(--text-muted)]">
                No rows available.
              </td>
            </tr>
          ) : (
            table.getRowModel().rows.map((row) => (
              <tr key={row.id} className="hover:bg-[var(--bg-muted)]/50 transition-colors">
                {row.getVisibleCells().map((cell) => (
                  <td key={cell.id} className="px-4 py-2 text-[var(--text-primary)]">
                    {flexRender(cell.column.columnDef.cell, cell.getContext())}
                  </td>
                ))}
              </tr>
            ))
          )}
        </tbody>
      </table>
    </div>
  );
}
