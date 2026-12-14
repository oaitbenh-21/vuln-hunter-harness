"use client";

import { useMemo, useState } from "react";
import { useEndpoints, usePrograms } from "@/hooks/use-api";
import { Badge, EmptyState, ErrorState, PageHeader, Panel, Spinner } from "@/components/ui";

export default function EndpointsPage() {
  const [target, setTarget] = useState("");
  const [query, setQuery] = useState("");
  const { data: programs } = usePrograms();
  const { data, error, isLoading, refetch } = useEndpoints(target || undefined);

  const rows = useMemo(() => {
    let list = data ?? [];
    if (query.trim()) {
      const q = query.trim().toLowerCase();
      list = list.filter(
        (endpoint) => endpoint.url.toLowerCase().includes(q) || endpoint.source.toLowerCase().includes(q) || endpoint.method.toLowerCase().includes(q),
      );
    }
    return list;
  }, [data, query]);

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Endpoints"
        description="URLs recorded by discovery, OpenAPI, GraphQL and finding records."
        actions={
          <select className="field w-56" value={target} onChange={(e) => setTarget(e.target.value)} aria-label="Filter by program">
            <option value="">All programs</option>
            {(programs ?? []).map((program) => (
              <option key={program.slug} value={program.slug}>{program.name}</option>
            ))}
          </select>
        }
      />

      <div className="max-w-md">
        <label className="label" htmlFor="endpoint-search">Search</label>
        <input
          id="endpoint-search"
          className="field"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Filter by URL, method or source"
        />
      </div>

      {isLoading ? <Spinner label="Reading endpoints" /> : null}
      {error ? <ErrorState message={error.message} onRetry={() => void refetch()} /> : null}

      {data && rows.length === 0 ? (
        <EmptyState
          title="No endpoints mapped"
          description="Run content discovery, API review or GraphQL review against an authorized program, or ingest findings that name an endpoint."
        />
      ) : null}

      {rows.length > 0 ? (
        <Panel title={`Endpoints (${rows.length})`} bodyClassName="p-0">
          <div className="overflow-x-auto">
            <table className="table">
              <thead>
                <tr>
                  <th>Method</th>
                  <th>URL</th>
                  <th>Status</th>
                  <th>Source</th>
                  <th>Program</th>
                  <th>Findings</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((endpoint) => (
                  <tr key={endpoint.id}>
                    <td className="font-mono text-xs">{endpoint.method}</td>
                    <td className="max-w-[34rem]"><span className="break-all font-mono text-xs">{endpoint.url}</span><p className="mt-1 text-xs text-dim">{[endpoint.asset,endpoint.contentType].filter(Boolean).join(' / ')}</p></td>
                    <td className="font-mono text-xs">{endpoint.status || "—"}</td>
                    <td className="text-xs text-muted">{endpoint.source}</td>
                    <td className="font-mono text-xs text-muted">{endpoint.target}</td>
                    <td>
                      {endpoint.findings.length > 0 ? (
                        <Badge tone="warn">{endpoint.findings.length}</Badge>
                      ) : (
                        <span className="text-xs text-dim">—</span>
                      )}
                    </td>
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
