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
    return rows;
  }, [data, severity, status, query]);

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Findings"
        description="Candidates produced by the engine and manual testing. Validation is a separate, human-confirmed step — nothing here is submitted anywhere."
      />

      <div className="flex flex-wrap items-end gap-3">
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
        <div className="min-w-[14rem] flex-1">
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
          description="Run an assessment or clear the filters. Findings are written by the engine to results/<target>/vulnerabilities/findings.json."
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

export default function FindingsPage() {
  return (
    <Suspense fallback={<Spinner />}>
      <FindingsView />
    </Suspense>
  );
}
