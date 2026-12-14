"use client";

import { useState } from "react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useQueryClient } from "@tanstack/react-query";
import { apiMutate, ApiClientError } from "@/lib/client/api";
import { useAssessments, useFindings, useProgram } from "@/hooks/use-api";
import {
  AssessmentStatusBadge,
  Badge,
  EmptyState,
  ErrorState,
  Field,
  PageHeader,
  Panel,
  SeverityBadge,
  Spinner,
  Timestamp,
} from "@/components/ui";
import type { Program } from "@/types";

export default function ProgramDetailPage() {
  const params = useParams<{ slug: string }>();
  const slug = params.slug;
  const router = useRouter();
  const qc = useQueryClient();
  const { data: program, error, isLoading, refetch } = useProgram(slug);
  const { data: assessments } = useAssessments();
  const { data: findings } = useFindings(slug);

  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState("");
  const [checkUrl, setCheckUrl] = useState("");
  const [checkResult, setCheckResult] = useState<{ allowed: boolean; reason: string } | null>(null);
  const [checkBusy, setCheckBusy] = useState(false);

  async function patch(body: Partial<Program>) {
    setActionError("");
    setBusy(true);
    try {
      await apiMutate<{ program: Program }>(`/api/programs/${slug}`, "PATCH", body);
      await qc.invalidateQueries({ queryKey: ["program", slug] });
      await qc.invalidateQueries({ queryKey: ["programs"] });
    } catch (err) {
      setActionError(err instanceof ApiClientError ? err.message : "Update failed");
    } finally {
      setBusy(false);
    }
  }

  async function remove() {
    if (!window.confirm(`Delete program ${slug}? Scope and web metadata are removed. Engine results stay on disk.`)) return;
    setBusy(true);
    try {
      await apiMutate(`/api/programs/${slug}`, "DELETE");
      await qc.invalidateQueries({ queryKey: ["programs"] });
      router.push("/programs");
    } catch (err) {
      setActionError(err instanceof ApiClientError ? err.message : "Delete failed");
      setBusy(false);
    }
  }

  async function checkScope(event: React.FormEvent) {
    event.preventDefault();
    setCheckBusy(true);
    setCheckResult(null);
    setActionError("");
    try {
      const result = await apiMutate<{ allowed: boolean; reason: string }>("/api/scope/check", "POST", {
        target: slug,
        url: checkUrl,
      });
      setCheckResult(result);
    } catch (err) {
      setActionError(err instanceof ApiClientError ? err.message : "Scope check failed");
    } finally {
      setCheckBusy(false);
    }
  }

  if (isLoading) return <Spinner label="Reading program" />;
  if (error) return <ErrorState message={error.message} onRetry={() => void refetch()} />;
  if (!program) return <ErrorState message="Program not found." />;

  const programAssessments = (assessments ?? []).filter((a) => a.program === slug);

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title={program.name}
        description={program.description || "No description on file."}
        actions={
          <>
            <Badge tone={program.authorized ? "ok" : "warn"}>
              {program.authorized ? "authorized" : "not authorized"}
            </Badge>
            <Link href="/programs" className="btn btn-ghost">
              All programs
            </Link>
          </>
        }
      />

      {actionError ? <ErrorState message={actionError} /> : null}

      <div className="grid gap-4 lg:grid-cols-[1.3fr_1fr]">
        <Panel title="Scope">
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <p className="mb-2 text-xs text-muted">In scope</p>
              <ul className="flex flex-col gap-1">
                {program.inScope.map((entry) => (
                  <li key={entry} className="tag w-fit">{entry}</li>
                ))}
              </ul>
            </div>
            <div>
              <p className="mb-2 text-xs text-muted">Out of scope</p>
              {program.outOfScope.length === 0 ? (
                <p className="text-sm text-dim">No exclusions recorded.</p>
              ) : (
                <ul className="flex flex-col gap-1">
                  {program.outOfScope.map((entry) => (
                    <li key={entry} className="tag w-fit line-through">{entry}</li>
                  ))}
                </ul>
              )}
            </div>
          </div>
          {program.forbiddenActions.length > 0 ? (
            <div className="mt-4 border-t border-border pt-3">
              <p className="mb-2 text-xs text-muted">Prohibited actions</p>
              <ul className="list-inside list-disc text-sm text-muted">
                {program.forbiddenActions.map((rule) => (
                  <li key={rule}>{rule}</li>
                ))}
              </ul>
            </div>
          ) : null}
        </Panel>

        <Panel title="Controls">
          <dl className="grid grid-cols-2 gap-3 text-sm">
            <div>
              <dt className="text-xs text-muted">Identifier</dt>
              <dd className="font-mono">{program.slug}</dd>
            </div>
            <div>
              <dt className="text-xs text-muted">Platform</dt>
              <dd>{program.platform}</dd>
            </div>
            <div>
              <dt className="text-xs text-muted">Requests per second</dt>
              <dd className="font-mono">{program.rps}</dd>
            </div>
            <div>
              <dt className="text-xs text-muted">Concurrency</dt>
              <dd className="font-mono">{program.concurrency}</dd>
            </div>
            <div>
              <dt className="text-xs text-muted">Max per minute</dt>
              <dd className="font-mono">{program.maxRequestsPerMinute}</dd>
            </div>
            <div>
              <dt className="text-xs text-muted">Updated</dt>
              <dd><Timestamp value={program.updatedAt} /></dd>
            </div>
          </dl>

          <div className="mt-4 flex flex-col gap-3 border-t border-border pt-4">
            <label className="flex items-start gap-2 text-sm text-muted">
              <input
                type="checkbox"
                className="mt-1 h-4 w-4 accent-[var(--accent)]"
                checked={program.authorized}
                disabled={busy}
                onChange={(e) => void patch({ authorized: e.target.checked })}
              />
              Authorized for engine traffic
            </label>
            <Field label="Program status" htmlFor="status">
              <select
                id="status"
                className="field"
                value={program.status}
                disabled={busy}
                onChange={(e) => void patch({ status: e.target.value as Program["status"] })}
              >
                <option value="active">active</option>
                <option value="paused">paused</option>
                <option value="archived">archived</option>
              </select>
            </Field>
            <button type="button" className="btn btn-danger" onClick={remove} disabled={busy}>
              Delete program
            </button>
          </div>
        </Panel>
      </div>

      <Panel title="Scope check">
        <form onSubmit={checkScope} className="flex flex-wrap items-end gap-3">
          <div className="min-w-[16rem] flex-1">
            <Field label="URL to test" htmlFor="checkUrl" hint="Evaluated against the same guard the engine uses.">
              <input
                id="checkUrl"
                className="field font-mono text-sm"
                value={checkUrl}
                onChange={(e) => setCheckUrl(e.target.value)}
                placeholder="https://api.acme.test/v1/users"
                required
              />
            </Field>
          </div>
          <button type="submit" className="btn" disabled={checkBusy || !checkUrl}>
            {checkBusy ? "Checking…" : "Check scope"}
          </button>
        </form>
        {checkResult ? (
          <div
            className={`mt-3 rounded-[var(--radius-sm)] border px-3 py-2 text-sm ${
              checkResult.allowed
                ? "border-ok/40 bg-[var(--ok-soft)] text-ok"
                : "border-danger/40 bg-[var(--danger-soft)] text-danger"
            }`}
          >
            {checkResult.allowed ? "In scope" : "Blocked"}
            {checkResult.reason ? ` — ${checkResult.reason}` : ""}
          </div>
        ) : null}
      </Panel>

      <Panel title="Assessments" action={<Link className="link text-xs" href="/assessments">All assessments</Link>}>
        {programAssessments.length === 0 ? (
          <EmptyState
            title="No assessments for this program"
            description="Create one from the assessments screen after confirming authorization."
            action={<Link className="btn" href="/assessments">Go to assessments</Link>}
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="table">
              <thead>
                <tr>
                  <th>Name</th>
                  <th>Mode</th>
                  <th>Status</th>
                  <th>Started</th>
                </tr>
              </thead>
              <tbody>
                {programAssessments.map((assessment) => (
                  <tr key={assessment.id}>
                    <td>
                      <Link className="link" href={`/assessments/${assessment.id}`}>{assessment.name}</Link>
                    </td>
                    <td className="text-muted">{assessment.mode}</td>
                    <td><AssessmentStatusBadge status={assessment.status} /></td>
                    <td><Timestamp value={assessment.startedAt} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Panel>

      <Panel title="Findings" action={<Link className="link text-xs" href={`/findings?target=${slug}`}>Open list</Link>}>
        {!findings || findings.findings.length === 0 ? (
          <EmptyState title="No findings yet" description="Candidates appear after recon and validation passes." />
        ) : (
          <div className="overflow-x-auto">
            <table className="table">
              <thead>
                <tr>
                  <th>Severity</th>
                  <th>Title</th>
                  <th>Status</th>
                  <th>Updated</th>
                </tr>
              </thead>
              <tbody>
                {findings.findings.slice(0, 8).map((finding) => (
                  <tr key={finding.id}>
                    <td><SeverityBadge severity={finding.severity} /></td>
                    <td>
                      <Link className="link" href={`/findings/${slug}/${encodeURIComponent(finding.id)}`}>
                        {finding.title}
                      </Link>
                    </td>
                    <td className="text-xs text-muted">{finding.status.replace(/_/g, " ")}</td>
                    <td><Timestamp value={finding.updated_at} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Panel>
    </div>
  );
}
