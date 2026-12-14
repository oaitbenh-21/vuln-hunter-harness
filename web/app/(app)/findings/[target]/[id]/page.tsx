"use client";

import { useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { apiGet, ApiClientError } from "@/lib/client/api";
import { useFinding, useUpdateFinding } from "@/hooks/use-api";
import {
  Badge,
  CopyButton,
  EmptyState,
  ErrorState,
  Field,
  FindingStatusBadge,
  PageHeader,
  Panel,
  SeverityBadge,
  Spinner,
  Timestamp,
} from "@/components/ui";
import type { ValidationCheck } from "@/types";

function EvidenceItem({ target, id }: { target: string; id: string }) {
  const [open, setOpen] = useState(false);
  const { data, error, isLoading } = useQuery({
    queryKey: ["evidence-detail", target, id],
    queryFn: () =>
      apiGet<{
        request: string;
        response: string;
        notes: string;
        rawFile?: string;
        record: { kind: string; title: string };
      }>(`/api/evidence/${encodeURIComponent(id)}?target=${encodeURIComponent(target)}`),
    enabled: open,
  });

  return (
    <div className="rounded-[var(--radius-sm)] border border-border">
      <button
        type="button"
        className="flex w-full items-center justify-between gap-3 px-3 py-2 text-left"
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
      >
        <span className="min-w-0">
          <span className="mr-2"><Badge tone="neutral">{id.split(":")[0] === "file" ? "file" : "capture"}</Badge></span>
          <span className="text-sm">{data?.record.title ?? id}</span>
        </span>
        <span className="text-xs text-muted">{open ? "Hide" : "Show"}</span>
      </button>
      {open ? (
        <div className="border-t border-border p-3">
          {isLoading ? <Spinner label="Loading evidence" /> : null}
          {error ? <ErrorState message={error.message} /> : null}
          {data?.request ? (
            <div className="mb-3">
              <div className="mb-1 flex items-center justify-between">
                <p className="text-xs text-muted">Request</p>
                <CopyButton value={data.request} />
              </div>
              <pre className="code max-h-64">{data.request}</pre>
            </div>
          ) : null}
          {data?.response ? (
            <div className="mb-3">
              <div className="mb-1 flex items-center justify-between">
                <p className="text-xs text-muted">Response</p>
                <CopyButton value={data.response} />
              </div>
              <pre className="code max-h-64">{data.response}</pre>
            </div>
          ) : null}
          {data?.notes ? (
            <div className="mb-3">
              <p className="mb-1 text-xs text-muted">Notes</p>
              <pre className="code max-h-64">{data.notes}</pre>
            </div>
          ) : null}
          {data?.rawFile ? (
            <div>
              <p className="mb-1 text-xs text-muted">Artifact</p>
              <pre className="code max-h-64">{data.rawFile}</pre>
            </div>
          ) : null}
          {!isLoading && !data?.request && !data?.response && !data?.notes && !data?.rawFile ? (
            <p className="text-sm text-dim">No captured payload for this item.</p>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}

export default function FindingDetailPage() {
  const params = useParams<{ target: string; id: string }>();
  const target = params.target;
  const id = decodeURIComponent(params.id);
  const { data: finding, error, isLoading, refetch } = useFinding(target, id);
  const update = useUpdateFinding(target, id);
  const [status, setStatus] = useState<string>("");
  const [severity, setSeverity] = useState<string>("");
  const [comments, setComments] = useState("");
  const [uiError, setUiError] = useState("");
  const [saved, setSaved] = useState(false);

  async function save(event: React.FormEvent) {
    event.preventDefault();
    setUiError("");
    setSaved(false);
    try {
      await update.mutateAsync({
        status: status || undefined,
        severity: severity || undefined,
        comments: comments || undefined,
      });
      setSaved(true);
      setComments("");
      setStatus("");
      setSeverity("");
    } catch (err) {
      setUiError(err instanceof ApiClientError ? err.message : "Update failed");
    }
  }

  if (isLoading) return <Spinner label="Reading finding" />;
  if (error) return <ErrorState message={error.message} onRetry={() => void refetch()} />;
  if (!finding) return <ErrorState message="Finding not found." />;

  const validation = finding.validation as { checks?: ValidationCheck[]; decision?: string; notes?: string[] };
  const checks = Array.isArray(validation?.checks) ? validation.checks : [];

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title={finding.title}
        description={`${finding.category || "uncategorized"} / ${finding.asset || "no asset"}${finding.endpoint ? ` / ${finding.endpoint}` : ""}`}
        actions={
          <>
            <SeverityBadge severity={finding.severity} />
            <FindingStatusBadge status={finding.status} />
            <Link href={`/findings?target=${target}`} className="btn btn-ghost">All findings</Link>
          </>
        }
      />

      <div className="grid gap-4 lg:grid-cols-[1.5fr_1fr]">
        <div className="flex flex-col gap-4">
          <Panel title="Summary">
            <dl className="grid grid-cols-2 gap-3 text-sm sm:grid-cols-3">
              <div><dt className="text-xs text-muted">Program</dt><dd className="font-mono">{target}</dd></div>
              <div><dt className="text-xs text-muted">Agent</dt><dd className="font-mono">{finding.agent || "—"}</dd></div>
              <div><dt className="text-xs text-muted">Confidence</dt><dd className="font-mono">{finding.confidence || 0}</dd></div>
              <div><dt className="text-xs text-muted">Method</dt><dd className="font-mono">{finding.method || "—"}</dd></div>
              <div><dt className="text-xs text-muted">Parameter</dt><dd className="font-mono">{finding.parameter || "—"}</dd></div>
              <div><dt className="text-xs text-muted">CVSS</dt><dd className="font-mono">{finding.cvss_score ? `${finding.cvss_score} ${finding.cvss_vector}` : "—"}</dd></div>
            </dl>
            {finding.description ? <p className="mt-4 text-sm text-muted">{finding.description}</p> : null}
            {finding.impact ? (
              <div className="mt-4">
                <p className="text-xs text-muted">Impact</p>
                <p className="mt-1 text-sm">{finding.impact}</p>
              </div>
            ) : null}
          </Panel>

          <Panel title="Reproduction">
            {finding.reproduction.length === 0 ? (
              <p className="text-sm text-dim">No reproduction steps recorded.</p>
            ) : (
              <ol className="list-inside list-decimal space-y-1 text-sm">
                {finding.reproduction.map((step, index) => (
                  <li key={index}>{step}</li>
                ))}
              </ol>
            )}
          </Panel>

          <Panel title={`Evidence (${finding.evidence.length})`}>
            {finding.evidence.length === 0 ? (
              <EmptyState title="No evidence captured" description="Evidence is redacted before it is shown in the browser." />
            ) : (
              <div className="flex flex-col gap-2">
                {finding.evidence.map((_, index) => (
                  <EvidenceItem key={index} target={target} id={`${finding.id}:${index}`} />
                ))}
              </div>
            )}
          </Panel>
        </div>

        <div className="flex flex-col gap-4">
          <Panel title="Review">
            <form onSubmit={save} className="flex flex-col gap-3">
              <Field label="Decision" htmlFor="status">
                <select id="status" className="field" value={status} onChange={(e) => setStatus(e.target.value)}>
                  <option value="">Keep current ({finding.status})</option>
                  <option value="candidate">candidate</option>
                  <option value="needs_review">needs review</option>
                  <option value="validated">validated</option>
                  <option value="rejected">rejected</option>
                  <option value="duplicate">duplicate</option>
                  <option value="informational">informational</option>
                </select>
              </Field>
              <Field label="Severity override" htmlFor="severity">
                <select id="severity" className="field" value={severity} onChange={(e) => setSeverity(e.target.value)}>
                  <option value="">Keep current ({finding.severity})</option>
                  <option value="critical">critical</option>
                  <option value="high">high</option>
                  <option value="medium">medium</option>
                  <option value="low">low</option>
                  <option value="informational">informational</option>
                </select>
              </Field>
              <Field label="Reviewer notes" htmlFor="comments">
                <textarea
                  id="comments"
                  className="field min-h-20"
                  value={comments}
                  onChange={(e) => setComments(e.target.value)}
                  maxLength={4000}
                  placeholder="Reproduced against staging with a second account."
                />
              </Field>
              {uiError ? <ErrorState message={uiError} /> : null}
              {saved ? <p role="status" className="notice">Review recorded.</p> : null}
              <button type="submit" className="btn btn-primary" disabled={update.isPending}>
                {update.isPending ? "Saving…" : "Save review"}
              </button>
            </form>
          </Panel>

          <Panel title="Seven-question gate">
            {checks.length === 0 ? (
              <p className="text-sm text-dim">Validation has not run on this finding yet.</p>
            ) : (
              <ul className="flex flex-col gap-2">
                {checks.map((check) => (
                  <li key={check.id} className="border-b border-border pb-2 last:border-0 last:pb-0">
                    <div className="flex items-start justify-between gap-2">
                      <p className="text-sm">{check.question}</p>
                      <Badge tone={check.pass ? "ok" : "danger"}>{check.pass ? "pass" : "fail"}</Badge>
                    </div>
                    {check.reason ? <p className="mt-1 text-xs text-dim">{check.reason}</p> : null}
                  </li>
                ))}
              </ul>
            )}
          </Panel>

          <Panel title="Record">
            <dl className="grid grid-cols-2 gap-3 text-sm">
              <div><dt className="text-xs text-muted">Created</dt><dd><Timestamp value={finding.created_at} /></dd></div>
              <div><dt className="text-xs text-muted">Updated</dt><dd><Timestamp value={finding.updated_at} /></dd></div>
            </dl>
            {finding.tags.length > 0 ? (
              <div className="mt-3 flex flex-wrap gap-1">
                {finding.tags.map((tag) => <span key={tag} className="tag">{tag}</span>)}
              </div>
            ) : null}
            {finding.remediation ? (
              <div className="mt-4 border-t border-border pt-3">
                <p className="text-xs text-muted">Remediation</p>
                <p className="mt-1 text-sm">{finding.remediation}</p>
              </div>
            ) : null}
          </Panel>
        </div>
      </div>
    </div>
  );
}
