"use client";

import { useMemo, useState } from "react";
import { useActivity } from "@/hooks/use-api";
import { Badge, EmptyState, ErrorState, PageHeader, Panel, Spinner, Timestamp } from "@/components/ui";

const RESULT_TONE: Record<string, "ok" | "warn" | "danger" | "accent" | "neutral"> = {
  ok: "ok",
  allowed: "ok",
  completed: "ok",
  blocked: "warn",
  error: "danger",
  failed: "danger",
  cancelled: "neutral",
};

export default function ActivityPage() {
  const { data, error, isLoading, refetch } = useActivity(400);
  const [filter, setFilter] = useState("all");
  const [query, setQuery] = useState("");

  const rows = useMemo(() => {
    let list = data ?? [];
    if (filter !== "all") list = list.filter((event) => event.actor === filter || event.action === filter);
    if (query.trim()) {
      const q = query.trim().toLowerCase();
      list = list.filter((event) =>
        `${event.actor} ${event.action} ${event.target} ${event.result}`.toLowerCase().includes(q),
      );
    }
    return list;
  }, [data, filter, query]);

  const actors = ["all", ...new Set((data ?? []).map((event) => event.actor))];

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Activity"
        description="Operator actions, assessment lifecycle and scope-guarded engine requests. Engine request entries are read from the audit log."
        actions={
          <button type="button" className="btn" onClick={() => void refetch()}>Refresh</button>
        }
      />

      <div className="flex flex-wrap items-end gap-3">
        <div>
          <label className="label" htmlFor="actor-filter">Actor</label>
          <select id="actor-filter" className="field w-44" value={filter} onChange={(e) => setFilter(e.target.value)}>
            {actors.map((actor) => <option key={actor} value={actor}>{actor}</option>)}
          </select>
        </div>
        <div className="min-w-[14rem] flex-1">
          <label className="label" htmlFor="activity-search">Search</label>
          <input
            id="activity-search"
            className="field"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Action, target or result"
          />
        </div>
      </div>

      {isLoading ? <Spinner label="Reading audit log" /> : null}
      {error ? <ErrorState message={error.message} onRetry={() => void refetch()} /> : null}

      {data && rows.length === 0 ? (
        <EmptyState title="No matching events" description="Change the filter, or run an assessment to produce activity." />
      ) : null}

      {rows.length > 0 ? (
        <Panel bodyClassName="p-0">
          <div className="overflow-x-auto">
            <table className="table stack-table">
              <thead>
                <tr>
                  <th>Time</th>
                  <th>Actor</th>
                  <th>Action</th>
                  <th>Target</th>
                  <th>Result</th>
                  <th>Detail</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((event) => (
                  <tr key={event.id}>
                    <td data-label="Time"><Timestamp value={event.ts} /></td>
                    <td data-label="Actor" className="text-xs text-muted">{event.actor}</td>
                    <td data-label="Action" className="font-mono text-xs">{event.action}</td>
                    <td data-label="Target" className="font-mono text-xs text-muted">{event.target || "—"}</td>
                    <td data-label="Result"><Badge tone={RESULT_TONE[event.result] ?? "neutral"}>{event.result}</Badge></td>
                    <td data-label="Detail">
                      {event.metadata ? (
                        <span className="break-all font-mono text-xs text-dim">
                          {Object.entries(event.metadata)
                            .filter(([, value]) => value !== undefined && value !== null && value !== "")
                            .slice(0, 4)
                            .map(([key, value]) => `${key}=${String(value)}`)
                            .join(" ")}
                        </span>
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
