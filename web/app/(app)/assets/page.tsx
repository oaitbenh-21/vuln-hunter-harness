"use client";

import { useMemo, useState } from "react";
import { useAssets, usePrograms } from "@/hooks/use-api";
import {
  Badge,
  EmptyState,
  ErrorState,
  PageHeader,
  Panel,
  Spinner,
  Timestamp,
} from "@/components/ui";

function ipFor(host: string, dns: Array<{ host: string; addresses: string[] }>): string {
  const match = dns.find((r) => r.host === host);
  return match?.addresses[0] ?? "";
}

function csvCell(value: string | number | boolean): string {
  const s = String(value ?? "");
  return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
}

function exportCsv(assets: ReturnType<typeof useAssets>["data"]): void {
  if (!assets?.assets.length) return;
  const header = ["host", "ip", "status", "title", "server", "tech", "source", "in_scope", "last_seen"];
  const rows = assets.assets.map((a) => [
    a.host,
    ipFor(a.host, assets.dns),
    a.status,
    a.title,
    a.server,
    a.tech.join(" "),
    a.source,
    a.in_scope,
    a.last_seen,
  ]);
  const text = [header, ...rows].map((r) => r.map(csvCell).join(",")).join("\n");
  const blob = new Blob([text], { type: "text/csv" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = "vulnhunter-assets.csv";
  a.click();
  URL.revokeObjectURL(url);
}

export default function AssetsPage() {
  const [target, setTarget] = useState("");
  const [query, setQuery] = useState("");
  const [sort, setSort] = useState<"host" | "status" | "last_seen">("host");
  const { data: programs } = usePrograms();
  const { data, error, isLoading, refetch } = useAssets(target || undefined);

  const rows = useMemo(() => {
    const assets = data?.assets ?? [];
    const q = query.trim().toLowerCase();
    const filtered = q
      ? assets.filter(
          (a) =>
            a.host.toLowerCase().includes(q) ||
            a.title.toLowerCase().includes(q) ||
            a.server.toLowerCase().includes(q) ||
            a.tech.some((t) => t.toLowerCase().includes(q)),
        )
      : assets;
    return [...filtered].sort((a, b) => {
      if (sort === "status") return (a.status ?? 0) - (b.status ?? 0);
      if (sort === "last_seen") return (a.last_seen ?? "").localeCompare(b.last_seen ?? "");
      return a.host.localeCompare(b.host);
    });
  }, [data, query, sort]);

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Assets"
        description="Hosts, services and scope recorded by the engine."
        actions={
          <button type="button" className="btn" onClick={() => exportCsv(data)} disabled={!data?.assets.length}>
            Export CSV
          </button>
        }
      />

      <div className="flex flex-wrap items-end gap-3">
        <div>
          <label className="label" htmlFor="asset-target">Program</label>
          <select id="asset-target" className="field" value={target} onChange={(e) => setTarget(e.target.value)}>
            <option value="">All programs</option>
            {(programs ?? []).map((program) => (
              <option key={program.slug} value={program.slug}>{program.name}</option>
            ))}
          </select>
        </div>
        <div>
          <label className="label" htmlFor="asset-sort">Sort</label>
          <select id="asset-sort" className="field" value={sort} onChange={(e) => setSort(e.target.value as typeof sort)}>
            <option value="host">Host</option>
            <option value="status">Status</option>
            <option value="last_seen">Last seen</option>
          </select>
        </div>
        <div className="min-w-[14rem] flex-1">
          <label className="label" htmlFor="asset-query">Search</label>
          <input
            id="asset-query"
            className="field"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Host, title, server, technology"
          />
        </div>
      </div>

      {isLoading ? <Spinner label="Reading assets" /> : null}
      {error ? <ErrorState message={error.message} onRetry={() => void refetch()} /> : null}

      {data && rows.length === 0 ? (
        <EmptyState
          title="No assets discovered"
          description="Assets appear after a recon run or assessment. Run the recon agent against an authorized program to populate this inventory."
        />
      ) : null}

      {rows.length > 0 ? (
        <Panel title={`Assets (${rows.length})`} bodyClassName="p-0">
          <div className="overflow-x-auto">
            <table className="table">
              <thead>
                <tr>
                  <th>Host</th>
                  <th>IP</th>
                  <th>Status</th>
                  <th>Server</th>
                  <th>Tech</th>
                  <th>Source</th>
                  <th>Scope</th>
                  <th>First seen</th>
                  <th>Last seen</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((asset) => {
                  const ip = ipFor(asset.host, data!.dns);
                  return (
                    <tr key={`${asset.target}-${asset.host}-${asset.url}`}>
                      <td>
                        {asset.url ? (
                          <a className="link font-mono text-xs" href={asset.url} target="_blank" rel="noreferrer noopener">
                            {asset.host}
                          </a>
                        ) : (
                          <span className="font-mono text-xs">{asset.host}</span>
                        )}
                        <p className="mt-1 text-xs text-dim">{asset.target}{asset.title ? ` / ${asset.title}` : ''}</p>
                      </td>
                      <td className="font-mono text-xs text-muted">{ip || "—"}</td>
                      <td className="font-mono text-xs">{asset.status || "—"}</td>
                      <td className="font-mono text-xs text-muted">{asset.server || "—"}</td>
                      <td>
                        <div className="flex flex-wrap gap-1">
                          {asset.tech.map((tech) => <span key={tech} className="tag">{tech}</span>)}
                        </div>
                      </td>
                      <td className="text-xs text-muted">{asset.source || "—"}</td>
                      <td><Badge tone={asset.in_scope ? "ok" : "neutral"}>{asset.in_scope ? "in scope" : "excluded"}</Badge></td>
                      <td><Timestamp value={asset.first_seen} /></td>
                      <td><Timestamp value={asset.last_seen} /></td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </Panel>
      ) : null}
    </div>
  );
}
