"use client";

import { useState } from "react";
import Link from 'next/link';
import { ViewerDialog } from '@/components/ui';
import { useQuery } from "@tanstack/react-query";
import { apiGet } from "@/lib/client/api";
import { useEvidence, usePrograms } from "@/hooks/use-api";
import { Badge, EmptyState, ErrorState, PageHeader, Panel, Spinner, Timestamp } from "@/components/ui";

function Viewer({ target, id, onClose }: { target: string; id: string; onClose: () => void }) {
  const { data, error, isLoading } = useQuery({
    queryKey: ["evidence-view", target, id],
    queryFn: () =>
      apiGet<{ request: string; response: string; notes: string; rawFile?: string; record: { title: string } }>(
        `/api/evidence/${encodeURIComponent(id)}?target=${encodeURIComponent(target)}`,
      ),
  });
  return (
    <Panel title={data?.record.title ?? "Evidence"} action={<button type="button" className="btn btn-ghost h-7 min-h-0 text-xs" onClick={onClose}>Close</button>}>
      {isLoading ? <Spinner label="Loading capture" /> : null}
      {error ? <ErrorState message={error.message} /> : null}
      {data?.request ? (<><p className="mb-1 text-xs text-muted">Request</p><pre className="code mb-3 max-h-64">{data.request}</pre></>) : null}
      {data?.response ? (<><p className="mb-1 text-xs text-muted">Response</p><pre className="code mb-3 max-h-64">{data.response}</pre></>) : null}
      {data?.notes ? (<><p className="mb-1 text-xs text-muted">Notes</p><pre className="code mb-3 max-h-64">{data.notes}</pre></>) : null}
      {data?.rawFile ? (<><p className="mb-1 text-xs text-muted">Artifact</p><pre className="code max-h-64">{data.rawFile}</pre></>) : null}
    </Panel>
  );
}

export default function EvidencePage() {
  const [target, setTarget] = useState("");
  const [selected, setSelected] = useState<{ target: string; id: string } | null>(null);
  const { data: programs } = usePrograms();
  const { data, error, isLoading, refetch } = useEvidence(target || undefined);

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Evidence"
        description="Review redacted requests, responses and files alongside their source findings."
        actions={
          <select className="field w-56" value={target} onChange={(e) => setTarget(e.target.value)} aria-label="Filter by program">
            <option value="">All programs</option>
            {(programs ?? []).map((program) => (
              <option key={program.slug} value={program.slug}>{program.name}</option>
            ))}
          </select>
        }
      />

      {isLoading ? <Spinner label="Reading evidence" /> : null}
      {error ? <ErrorState message={error.message} onRetry={() => void refetch()} /> : null}

      {data && data.length === 0 ? (
        <EmptyState
          title="No evidence recorded"
          description="Evidence is captured with findings and stored artifacts. Nothing is fetched from third parties."
        />
      ) : null}

      {data && data.length > 0 ? (
        <Panel bodyClassName="p-0">
          <div className="overflow-x-auto">
            <table className="table">
              <thead>
                <tr>
                  <th>Kind</th>
                  <th>Title</th>
                  <th>Finding</th>
                  <th>Program</th>
                  <th>Size</th>
                  <th>Captured</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {data.map((item) => (
                  <tr key={`${item.target}-${item.id}`}>
                    <td><Badge tone="neutral">{item.kind}</Badge></td>
                    <td className="max-w-[22rem] truncate">{item.title}</td>
                    <td className="text-xs text-muted">{item.findingId ? <Link className="link" href={`/findings/${encodeURIComponent(item.target)}/${encodeURIComponent(item.findingId)}`}>{item.findingTitle}</Link>:item.findingTitle}</td>
                    <td className="font-mono text-xs text-muted">{item.target}</td>
                    <td className="font-mono text-xs">{item.size ? `${item.size} B` : "—"}</td>
                    <td><Timestamp value={item.capturedAt} /></td>
                    <td>
                      <button type="button" className="btn btn-ghost h-7 min-h-0 text-xs" onClick={() => setSelected({ target: item.target, id: item.id })}>
                        View
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Panel>
      ) : null}

      {selected ? <ViewerDialog label="Evidence preview" onClose={()=>setSelected(null)}><Viewer target={selected.target} id={selected.id} onClose={() => setSelected(null)} /></ViewerDialog> : null}
    </div>
  );
}
