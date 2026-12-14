"use client";

import { useState } from "react";
import { Download } from 'lucide-react';
import { ViewerDialog } from '@/components/ui';
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { apiGet, apiMutate, ApiClientError } from "@/lib/client/api";
import { usePrograms, useReports } from "@/hooks/use-api";
import { EmptyState, ErrorState, Field, PageHeader, Panel, Spinner, Timestamp } from "@/components/ui";

export default function ReportsPage() {
  const { data: programs } = usePrograms();
  const { data, error, isLoading, refetch } = useReports();
  const qc = useQueryClient();
  const [target, setTarget] = useState("");
  const [busy, setBusy] = useState(false);
  const [generated, setGenerated] = useState(false);
  const [genError, setGenError] = useState("");
  const [open, setOpen] = useState<{ target: string; name: string } | null>(null);

  const reportQuery = useQuery({
    queryKey: ["report", open?.target, open?.name],
    queryFn: () =>
      apiGet<{ content: string; report: { title: string; path: string } }>(
        `/api/reports/${open!.target}/${encodeURIComponent(open!.name)}`,
      ),
    enabled: Boolean(open),
  });

  async function generate(event: React.FormEvent) {
    event.preventDefault();
    if (!target) return;
    setBusy(true);
    setGenerated(false);
    setGenError("");
    try {
      await apiMutate("/api/reports/generate", "POST", { target, all: true, minSeverity: "low" });
      await qc.invalidateQueries({ queryKey: ["reports"] });
      await qc.invalidateQueries({ queryKey: ["overview"] });
      await qc.invalidateQueries({ queryKey: ['report'] });
      setGenerated(true);
    } catch (err) {
      setGenError(err instanceof ApiClientError ? err.message : "Generation failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Reports"
        description="Markdown reports generated from validated findings. Generation runs the engine against an authorized program only."
      />

      {generated && <p className="notice" role="status">Generation finished. The report list has been refreshed.</p>}
      <Panel title="Generate Markdown">
        <form onSubmit={generate} className="flex flex-wrap items-end gap-3">
          <div className="min-w-0 flex-auto basis-64">
            <Field label="Program" htmlFor="report-target" hint="Only authorized programs can generate reports.">
              <select id="report-target" className="field" value={target} onChange={(e) => setTarget(e.target.value)} required>
                <option value="" disabled>Select a program</option>
                {(programs ?? []).filter((p) => p.authorized).map((program) => (
                  <option key={program.slug} value={program.slug}>{program.name}</option>
                ))}
              </select>
            </Field>
          </div>
          <button type="submit" className="btn btn-primary" disabled={busy || !target}>
            {busy ? "Generating…" : "Generate for validated findings"}
          </button>
        </form>
        {genError ? <div className="mt-3"><ErrorState message={genError} /></div> : null}
        {(programs ?? []).filter((p) => p.authorized).length === 0 ? (
          <p className="mt-3 text-sm text-dim">No authorized programs yet. Confirm authorization on a program first.</p>
        ) : null}
      </Panel>

      {isLoading ? <Spinner label="Reading reports" /> : null}
      {error ? <ErrorState message={error.message} onRetry={() => void refetch()} /> : null}

      {data && data.length === 0 ? (
        <EmptyState title="No reports on disk" description="Generate one from validated findings, or write your own under results/<target>/reports/." />
      ) : null}

      {data && data.length > 0 ? (
        <Panel bodyClassName="p-0">
          <div className="overflow-x-auto">
            <table className="table">
              <thead>
                <tr>
                  <th>Title</th>
                  <th>Program</th>
                  <th>File</th>
                  <th>Size</th>
                  <th>Updated</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {data.map((report) => (
                  <tr key={report.id}>
                    <td>{report.title}</td>
                    <td className="font-mono text-xs text-muted">{report.target}</td>
                    <td className="font-mono text-xs text-muted">{report.name}</td>
                    <td className="font-mono text-xs">{report.size} B</td>
                    <td><Timestamp value={report.updatedAt} /></td>
                    <td>
                      <button
                        type="button"
                        className="btn btn-ghost h-7 min-h-0 text-xs"
                        onClick={() => setOpen({ target: report.target, name: report.name })}
                      >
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

      {open ? (
        <ViewerDialog label="Report preview" onClose={()=>setOpen(null)}>
        <Panel
          title={reportQuery.data?.report.title ?? open.name}
          action={<div className="flex gap-2">
            {reportQuery.data && <button type="button" className="btn" onClick={()=>{
              const link = document.createElement('a');
              link.href = URL.createObjectURL(new Blob([reportQuery.data.content], {type:'text/markdown;charset=utf-8'}));
              link.download = open.name.endsWith('.md') ? open.name : `${open.name}.md`;
              link.click();
              setTimeout(()=>URL.revokeObjectURL(link.href),1000);
            }}><Download size={15}/>Download Markdown</button>}
            <button type="button" className="btn btn-ghost" onClick={() => setOpen(null)}>Close</button>
          </div>}
        >
          {reportQuery.isLoading ? <Spinner label="Loading report" /> : null}
          {reportQuery.error ? <ErrorState message={reportQuery.error.message} /> : null}
          {reportQuery.data ? <pre className="code max-h-[32rem] whitespace-pre-wrap">{reportQuery.data.content}</pre> : null}
        </Panel>
        </ViewerDialog>
      ) : null}
    </div>
  );
}
