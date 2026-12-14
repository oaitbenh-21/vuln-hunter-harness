"use client";

import { useState } from "react";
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

export default function ReconPage() {
  const [target, setTarget] = useState("");
  const { data: programs } = usePrograms();
  const { data, error, isLoading, refetch } = useAssets(target || undefined);

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Recon"
        description="Assets, DNS answers and subdomains recorded by the recon step. Empty until an assessment or recon command has run."
        actions={
          <select className="field w-56" value={target} onChange={(e) => setTarget(e.target.value)} aria-label="Filter by program">
            <option value="">All programs</option>
            {(programs ?? []).map((program) => (
              <option key={program.slug} value={program.slug}>{program.name}</option>
            ))}
          </select>
        }
      />

      {isLoading ? <Spinner label="Reading assets" /> : null}
      {error ? <ErrorState message={error.message} onRetry={() => void refetch()} /> : null}

      {data && data.assets.length === 0 && data.recon.length === 0 ? (
        <EmptyState
          title="No recon data"
          description="Run an assessment with the recon agent, or use the vh-recon command. Results land in results/<target>/reconnaissance/."
        />
      ) : null}

      {data?.assets.length ? (
        <Panel title={`Assets (${data.assets.length})`} bodyClassName="p-0">
          <div className="overflow-x-auto">
            <table className="table">
              <thead>
                <tr>
                  <th>Host</th>
                  <th>Status</th>
                  <th>Title</th>
                  <th>Server</th>
                  <th>Tech</th>
                  <th>Program</th>
                  <th>Seen</th>
                </tr>
              </thead>
              <tbody>
                {data.assets.map((asset) => (
                  <tr key={`${asset.target}-${asset.host}-${asset.url}`}>
                    <td>
                      {asset.url ? (
                        <a className="link font-mono text-xs" href={asset.url} target="_blank" rel="noreferrer noopener">
                          {asset.host}
                        </a>
                      ) : (
                        <span className="font-mono text-xs">{asset.host}</span>
                      )}
                    </td>
                    <td className="font-mono text-xs">{asset.status || "—"}</td>
                    <td className="max-w-[20rem] truncate text-muted">{asset.title || "—"}</td>
                    <td className="font-mono text-xs text-muted">{asset.server || "—"}</td>
                    <td>
                      <div className="flex flex-wrap gap-1">
                        {asset.tech.slice(0, 3).map((tech) => <span key={tech} className="tag">{tech}</span>)}
                      </div>
                    </td>
                    <td className="font-mono text-xs text-muted">{asset.target}</td>
                    <td><Timestamp value={asset.last_seen} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Panel>
      ) : null}

      <div className="grid gap-4 lg:grid-cols-2">
        {data?.recon.map((snapshot) => (
          <Panel key={snapshot.target} title={`Subdomains / ${snapshot.target}`}>
            {snapshot.subdomains.length === 0 ? (
              <p className="text-sm text-dim">No subdomains recorded.</p>
            ) : (
              <>
                <div className="mb-2 flex flex-wrap gap-1">
                  <Badge tone="neutral">{snapshot.subdomains.length} hosts</Badge>
                  {snapshot.summary?.active ? <Badge tone="info">active run</Badge> : <Badge tone="neutral">passive</Badge>}
                </div>
                <ul className="flex max-h-64 flex-col gap-1 overflow-y-auto">
                  {snapshot.subdomains.map((sub) => (
                    <li key={sub} className="font-mono text-xs text-muted">{sub}</li>
                  ))}
                </ul>
              </>
            )}
          </Panel>
        ))}
        {data?.dns.length ? (
          <Panel title="DNS answers">
            <ul className="flex max-h-64 flex-col gap-1 overflow-y-auto">
              {data.dns.map((record) => (
                <li key={`${record.target}-${record.host}`} className="flex items-baseline justify-between gap-2 border-b border-border pb-1 last:border-0 last:pb-0">
                  <span className="font-mono text-xs">{record.host}</span>
                  <span className="font-mono text-xs text-dim">{record.addresses.join(", ")}</span>
                </li>
              ))}
            </ul>
          </Panel>
        ) : null}
      </div>
    </div>
  );
}
