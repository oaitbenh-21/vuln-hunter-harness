"use client";

import { useState } from "react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useQueryClient } from "@tanstack/react-query";
import { apiMutate, ApiClientError } from "@/lib/client/api";
import { useAssessment, useAssessmentAction } from "@/hooks/use-api";
import { runtimeLabel } from "@/components/runtime-picker";
import {
  AssessmentStatusBadge,
  EmptyState,
  ErrorState,
  PageHeader,
  Panel,
  Spinner,
  Timestamp,
} from "@/components/ui";

export default function AssessmentDetailPage() {
  const params = useParams<{ id: string }>();
  const id = params.id;
  const router = useRouter();
  const qc = useQueryClient();
  const { data: assessment, error, isLoading, refetch } = useAssessment(id);
  const action = useAssessmentAction();
  const [uiError, setUiError] = useState("");
  const [deleting, setDeleting] = useState(false);

  async function run(next: "start" | "cancel" | "rerun" | "continue") {
    setUiError("");
    try {
      await action.mutateAsync({ id, action: next });
      await qc.invalidateQueries({ queryKey: ["assessment", id] });
    } catch (err) {
      setUiError(err instanceof ApiClientError ? err.message : "Action failed");
    }
  }

  async function remove() {
    if (!window.confirm("Delete this assessment record? Engine results on disk are kept.")) return;
    setDeleting(true);
    try {
      await apiMutate(`/api/assessments/${id}`, "DELETE");
      await qc.invalidateQueries({ queryKey: ["assessments"] });
      router.push("/assessments");
    } catch (err) {
      setUiError(err instanceof ApiClientError ? err.message : "Delete failed");
      setDeleting(false);
    }
  }

  if (isLoading) return <Spinner label="Reading assessment" />;
  if (error) return <ErrorState message={error.message} onRetry={() => void refetch()} />;
  if (!assessment) return <ErrorState message="Assessment not found." />;

  const running = assessment.status === "running";
  const awaiting = assessment.status === "awaiting_approval";

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title={assessment.name}
        description={`${assessment.program} / ${assessment.mode} / ${assessment.agents.length} agents`}
        actions={
          <>
            <AssessmentStatusBadge status={assessment.status} />
            {awaiting ? (
              <>
                <button type="button" className="btn btn-primary" onClick={() => void run("continue")} disabled={action.isPending}>
                  {action.isPending ? "Continuing…" : "Continue run"}
                </button>
                <button type="button" className="btn btn-danger" onClick={() => void run("cancel")} disabled={action.isPending}>
                  Cancel run
                </button>
              </>
            ) : running ? (
              <button type="button" className="btn btn-danger" onClick={() => void run("cancel")} disabled={action.isPending}>
                Cancel run
              </button>
            ) : (
              <button type="button" className="btn btn-primary" onClick={() => void run(assessment.status === "draft" ? "start" : "rerun")} disabled={action.isPending}>
                {action.isPending ? "Starting…" : assessment.status === "draft" ? "Start assessment" : "Run again"}
              </button>
            )}
            <Link href="/assessments" className="btn btn-ghost">All assessments</Link>
          </>
        }
      />

      {uiError ? <ErrorState message={uiError} /> : null}

      <div className="grid gap-4 lg:grid-cols-[1fr_1fr]">
        <Panel title="Run">
          <p className="mb-3 text-xs text-muted">
            LLM runtime: {runtimeLabel(assessment.runtime === "claude" ? "claude" : "opencode")}
            {assessment.model ? <> · model <span className="font-mono">{assessment.model}</span></> : null}
            {" · "}{assessment.runMode === "manual" ? "manual approval" : "auto"}
          </p>
          {assessment.objective ? (
            <p className="mb-3 rounded-[var(--radius-sm)] border border-border p-3 text-sm text-muted">
              {assessment.objective}
            </p>
          ) : null}
          <dl className="grid grid-cols-2 gap-3 text-sm">
            <div>
              <dt className="text-xs text-muted">Identifier</dt>
              <dd className="break-all font-mono text-xs">{assessment.id}</dd>
            </div>
            <div>
              <dt className="text-xs text-muted">Runtime</dt>
              <dd className="text-xs">{runtimeLabel(assessment.runtime === "claude" ? "claude" : "opencode")}</dd>
            </div>
            <div>
              <dt className="text-xs text-muted">Model</dt>
              <dd className="font-mono text-xs">{assessment.model ?? "runtime default"}</dd>
            </div>
            <div>
              <dt className="text-xs text-muted">Last command</dt>
              <dd className="font-mono text-xs">{assessment.command}</dd>
            </div>
            <div>
              <dt className="text-xs text-muted">Started</dt>
              <dd><Timestamp value={assessment.startedAt} /></dd>
            </div>
            <div>
              <dt className="text-xs text-muted">Finished</dt>
              <dd><Timestamp value={assessment.finishedAt} /></dd>
            </div>
            <div>
              <dt className="text-xs text-muted">Created</dt>
              <dd><Timestamp value={assessment.createdAt} /></dd>
            </div>
            <div>
              <dt className="text-xs text-muted">Exit code</dt>
              <dd className="font-mono">{assessment.exitCode ?? "—"}</dd>
            </div>
          </dl>
          <div className="mt-3 flex flex-wrap gap-1">
            {assessment.agents.map((agent) => (
              <span key={agent} className="tag">{agent}</span>
            ))}
          </div>
          <div className="mt-4 border-t border-border pt-3">
            <button type="button" className="btn btn-danger" onClick={remove} disabled={deleting || running}>
              Delete record
            </button>
          </div>
        </Panel>

        <Panel title="Step log">
          {assessment.summary ? (
            <pre className="code max-h-80">{assessment.summary}</pre>
          ) : (
            <EmptyState title="No steps yet" description={`Start the assessment to run its LLM agents on ${runtimeLabel(assessment.runtime === "claude" ? "claude" : "opencode")}.`} />
          )}
        </Panel>
      </div>

      <Panel title="LLM agent output">
        {assessment.output ? (
          <pre className="code max-h-[28rem]">{assessment.output}</pre>
        ) : (
          <p className="text-sm text-dim">No output captured yet. Output is redacted for secrets before display.</p>
        )}
      </Panel>
    </div>
  );
}
