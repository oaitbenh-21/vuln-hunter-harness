"use client";

import { Suspense, useMemo, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useFindings, usePrograms } from "@/hooks/use-api";
import {
  Badge,
  EmptyState,
  ErrorState,
  FindingStatusBadge,
  PageHeader,
  Panel,
  SeverityBadge,
  Spinner,
  Timestamp,
} from "@/components/ui";
import type { Finding } from "@/types";

const SEVERITIES = ["all", "critical", "high", "medium", "low", "informational"] as const;
const STATUSES = ["all", "candidate", "needs_review", "validated", "rejected", "duplicate", "informational"] as const;

function FindingsView() {
  const params = useSearchParams();
  const initialTarget = params.get("target") ?? "";
  const [target, setTarget] = useState(initialTarget);
  const [severity, setSeverity] = useState<(typeof SEVERITIES)[number]>("all");
  const [status, setStatus] = useState<(typeof STATUSES)[number]>("all");
  const [query, setQuery] = useState(params.get("q") ?? "");
  const [sort,setSort] = useState('default');

  const { data: programs } = usePrograms();
  const { data, error, isLoading, refetch } = useFindings(target || undefined);

  const duplicates = useMemo(() => new Set((data?.duplicates ?? []).flat()), [data]);
  const filtered = useMemo(() => {
    let rows: Finding[] = data?.findings ?? [];
    if (severity !== "all") rows = rows.filter((f) => f.severity === severity);
    if (status !== "all") rows = rows.filter((f) => f.status === status);
    if (query.trim()) {
      const q = query.trim().toLowerCase();
      rows = rows.filter(
        (f) =>
          f.title.toLowerCase().includes(q) ||
          f.asset.toLowerCase().includes(q) ||
          f.endpoint.toLowerCase().includes(q) ||
          f.category.toLowerCase().includes(q),
      );
    }
    if (sort === 'severity') {
      const rank = (value:string) => {
        const index = SEVERITIES.findIndex(level=>level===value);
        return index > 0 ? index : SEVERITIES.length;
      };
      return [...rows].sort((a,b)=>rank(a.severity)-rank(b.severity));
    }
    if (sort === 'confidence') return [...rows].sort((a,b)=>b.confidence-a.confidence);
    if (sort === 'title') return [...rows].sort((a,b)=>a.title.localeCompare(b.title));
    return rows;
  }, [data, severity, status, query, sort]);

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Findings"
        description="Review engine and manual findings. Validation requires human review. Nothing is submitted externally."
      />

      <div className="grid grid-cols-2 items-end gap-3 md:flex md:flex-wrap">
        <div>
          <label className="label" htmlFor="filter-target">Program</label>
          <select id="filter-target" className="field" value={target} onChange={(e) => setTarget(e.target.value)}>
            <option value="">All programs</option>
            {(programs ?? []).map((program) => (
              <option key={program.slug} value={program.slug}>{program.name}</option>
            ))}
          </select>
        </div>
        <div>
          <label className="label" htmlFor="filter-severity">Severity</label>
          <select id="filter-severity" className="field" value={severity} onChange={(e) => setSeverity(e.target.value as typeof severity)}>
            {SEVERITIES.map((value) => <option key={value} value={value}>{value}</option>)}
          </select>
        </div>
        <div>
          <label className="label" htmlFor="filter-status">Status</label>
          <select id="filter-status" className="field" value={status} onChange={(e) => setStatus(e.target.value as typeof status)}>
            {STATUSES.map((value) => <option key={value} value={value}>{value.replace(/_/g, " ")}</option>)}
          </select>
        </div>
        <div>
          <label className="label" htmlFor="order">Sort by</label>
          <select id="order" className="field" value={sort} onChange={e=>setSort(e.target.value)}>
            <option value="default">Default order</option>
            <option value="severity">Highest severity</option>
            <option value="confidence">Highest confidence</option>
            <option value="title">Title A–Z</option>
          </select>
        </div>
        <div className="col-span-2 flex-1 md:min-w-[14rem]">
          <label className="label" htmlFor="filter-query">Search</label>
          <input
            id="filter-query"
            className="field"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Title, asset, endpoint, category"
          />
        </div>
      </div>

      {isLoading ? <Spinner label="Reading findings" /> : null}
      {error ? <ErrorState message={error.message} onRetry={() => void refetch()} /> : null}

      {data && filtered.length === 0 ? (
        <EmptyState
          title="No findings match"
          description="Findings appear here when they are recorded for a program."
          action={target || query || status !== 'all' || severity !== 'all' ? <button className="btn" onClick={()=>{setTarget(''); setQuery(''); setStatus('all'); setSeverity('all');}}>Clear filters</button> : null}
        />
      ) : null}

      {filtered.length > 0 ? (
        <Panel bodyClassName="p-0">
          <div className="overflow-x-auto">
            <table className="table">
              <thead>
                <tr>
                  <th>Severity</th>
                  <th>Title</th>
                  <th>Program</th>
                  <th>Asset</th>
                  <th>Confidence</th>
                  <th>Status</th>
                  <th>Updated</th>
                </tr>
              </thead>
              <tbody>
                {filtered.map((finding) => (
                  <tr key={`${finding.target}-${finding.id}`}>
                    <td><SeverityBadge severity={finding.severity} /></td>
                    <td className="max-w-[26rem]">
                      <Link
                        className="link"
                        href={`/findings/${finding.target}/${encodeURIComponent(finding.id)}`}
                      >
                        {finding.title}
                      </Link>
                      {duplicates.has(finding.id) ? (
                        <span className="ml-2"><Badge tone="warn">duplicate group</Badge></span>
                      ) : null}
                    </td>
                    <td><span className="font-mono text-xs text-muted">{finding.target}</span></td>
                    <td><span className="font-mono text-xs text-muted">{finding.asset || "—"}</span></td>
                    <td className="font-mono text-xs">{finding.confidence}</td>
                    <td><FindingStatusBadge status={finding.status} /></td>
                    <td><Timestamp value={finding.updated_at || finding.created_at} /></td>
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

function SearchResults() {
  const params = useSearchParams();
  return <FindingsView key={params.toString()}/>;
}

export default function FindingsPage() {
  return (
    <Suspense fallback={<Spinner />}>
      <SearchResults />
    </Suspense>
  );
}
