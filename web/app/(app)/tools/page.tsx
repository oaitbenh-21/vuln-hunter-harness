"use client";

import { useState } from "react";
import { useTools } from "@/hooks/use-api";
import { Badge, EmptyState, ErrorState, PageHeader, Panel, Spinner } from "@/components/ui";

export default function ToolsPage() {
  const { data, error, isLoading, refetch, isFetching } = useTools();
  const [filter, setFilter] = useState("all");

  const categories = ["all", ...new Set((data ?? []).map((tool) => tool.category))];
  const rows = (data ?? []).filter((tool) => filter === "all" || tool.category === filter);
  const missing = (data ?? []).filter((tool) => !tool.installed).length;

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Tools"
        description="Command-line tools detected on the engine PATH."
        actions={
          <button type="button" className="btn" onClick={() => void refetch()} disabled={isFetching}>
            {isFetching ? "Refreshing…" : "Refresh"}
          </button>
        }
      />

      {data ? (
        <div className="flex flex-wrap items-center gap-2">
          {categories.map((category) => (
            <button
              key={category}
              type="button"
              onClick={() => setFilter(category)}
              aria-pressed={filter === category}
              className={`badge ${filter === category ? "border-accent/50 bg-[var(--accent-soft)] text-accent" : ""}`}
            >
              {category}
            </button>
          ))}
          <span className="ml-auto text-sm text-muted">{data.length - missing} installed / <span className={missing ? 'text-warn' : 'text-ok'}>{missing} missing</span></span>
        </div>
      ) : null}

      {isLoading ? <Spinner label="Probing installed tools" /> : null}
      {error ? <ErrorState message={error.message} onRetry={() => void refetch()} /> : null}

      {data && rows.length === 0 ? (
        <EmptyState title="No tools in this category" description="Choose another category." />
      ) : null}

      {rows.length > 0 ? (
        <Panel bodyClassName="p-0">
          <div className="overflow-x-auto">
            <table className="table stack-table">
              <thead>
                <tr>
                  <th>Tool</th>
                  <th>Category</th>
                  <th>Status</th>
                  <th>Version</th>
                  <th>Path</th>
                  <th>Role</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((tool) => (
                  <tr key={tool.name}>
                    <td data-label="Tool" className="font-mono text-xs">{tool.name}</td>
                    <td data-label="Category" className="text-xs text-muted">{tool.category}</td>
                    <td data-label="Status"><Badge tone={tool.installed ? "ok" : "warn"}>{tool.installed ? "installed" : "missing"}</Badge></td>
                    <td data-label="Version" className="font-mono text-xs text-muted">{tool.version || "—"}</td>
                    <td data-label="Path" className="font-mono text-xs text-dim">{tool.path || "—"}</td>
                    <td data-label="Role" className="text-xs text-muted">{tool.description}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Panel>
      ) : null}
    </div>
  );
}
