"use client";

import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useAssessmentAction, useAgents, useCreateAssessment, useOverview, usePrograms, useSettings, useStrategies } from "@/hooks/use-api";
import { RuntimePicker, runtimeLabel } from "@/components/runtime-picker";
import { ApiClientError } from "@/lib/client/api";
import { Boxes, Crosshair, ShieldAlert, ClipboardCheck, Plus, RefreshCw } from 'lucide-react';
import {
  AssessmentStatusBadge,
  AgentTaskList,
  EmptyState,
  ErrorState,
  Field,
  PageHeader,
  Panel,
  SeverityBadge,
  Spinner,
  Badge, FindingStatusBadge,
  Timestamp,
} from "@/components/ui";
import { SeverityChart, TaskProgressChart } from "@/components/charts/overview-charts";
import type { AgentRuntime } from "@/types";

export default function OverviewPage() {
  const { data, error, isLoading, isFetching, refetch } = useOverview();
  const programs = usePrograms();
  const agentData = useAgents();
  const strategy = useStrategies();
  const createAssessment = useCreateAssessment();
  const assessmentAction = useAssessmentAction();
  const router = useRouter();
  const [llmProgram, setLlmProgram] = useState("");
  const [llmAgent, setLlmAgent] = useState("pentest");
  const [llmObjective, setLlmObjective] = useState("");
  const [llmConfirm, setLlmConfirm] = useState(false);
  const [llmManual, setLlmManual] = useState(false);
  const [llmError, setLlmError] = useState("");
  const settings = useSettings();
  const [llmRuntimeSel, setLlmRuntimeSel] = useState<AgentRuntime | undefined>();
  const [llmModel, setLlmModel] = useState("");
  const configuredRuntime = (settings.data?.config as { llm?: { runtime?: string } } | undefined)?.llm?.runtime;
  const llmRuntime: AgentRuntime =
    llmRuntimeSel ?? (configuredRuntime === "claude" || configuredRuntime === "opencode" ? configuredRuntime : "opencode");

  const severity = data?.severity;
  const total = severity ? Object.values(severity).reduce((a,b) => a+b,0) : 0;
  const authorizedPrograms = (programs.data ?? []).filter((p) => p.authorized);
  const llmAgents = agentData.data?.agents ?? [];
  const llmBusy = createAssessment.isPending || assessmentAction.isPending;

  async function runLlmAgent(event: React.FormEvent) {
    event.preventDefault();
    setLlmError("");
    const objective = llmObjective.trim();
    try {
      const { assessment } = await createAssessment.mutateAsync({
        program: llmProgram,
        name: objective ? objective.slice(0, 80) : `${llmAgent} run`,
        objective: objective || `Run the ${llmAgent} agent within the authorized scope of ${llmProgram}.`,
        agents: [llmAgent],
        mode: "standard",
        runMode: llmManual ? "manual" : "auto",
        runtime: llmRuntime,
        model: llmModel.trim() || undefined,
        confirmAuthorization: true,
      });
      await assessmentAction.mutateAsync({ id: assessment.id, action: "start" });
      router.push(`/assessments/${assessment.id}`);
    } catch (err) {
      setLlmError(err instanceof ApiClientError ? err.message : "Could not start the LLM agent");
    }
  }

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Overview"
        description="Assessment progress and findings from the local engine and LLM agents."
        actions={
          <>
          <button className="btn" aria-label="Refresh overview" disabled={isFetching} onClick={() => { void refetch(); void programs.refetch(); }}><RefreshCw size={16} className={isFetching ? 'spin' : ''}/></button>
          <Link href="/assessments" className="btn btn-primary">
            <Plus size={17}/> New assessment
          </Link>
          </>
        }
      />

      {isLoading ? <Spinner label="Reading engine state" /> : null}
      {error ? <ErrorState message={error.message} onRetry={() => void refetch()} /> : null}

      {data ? (
        <>
          <div className="panel metrics">
            <Link href="/programs"><span><Boxes size={16}/>Programs</span><strong>{data.metrics.programs}</strong><small>{programs.error ? 'Scope unavailable' : programs.data ? `${programs.data.filter(p=>p.authorized).length} authorized` : 'Checking scope…'}</small></Link>
            <Link href="/assessments"><span><ClipboardCheck size={16}/>Running</span><strong>{data.metrics.activeAssessments}</strong><small>Active assessments</small></Link>
            <Link href="/assets"><span><Crosshair size={16}/>Assets</span><strong>{data.metrics.assets}</strong><small>{data.metrics.endpoints} endpoints</small></Link>
            <Link href="/findings"><span><ShieldAlert size={16}/>Findings</span><strong>{total}</strong><small>{data.metrics.candidateFindings} to review</small></Link>
          </div>

          <Panel title="Run LLM agent" action={<span className="tag">{runtimeLabel(llmRuntime)}{llmModel.trim() ? ` · ${llmModel.trim()}` : ""}</span>}>
            {authorizedPrograms.length === 0 ? (
              <p className="text-sm text-muted">
                Mark a program authorized first. The LLM runner refuses to start otherwise.
              </p>
            ) : (
              <form onSubmit={runLlmAgent} className="grid gap-4 md:grid-cols-3">
                <Field label="Program" htmlFor="llm-program">
                  <select
                    id="llm-program"
                    className="field"
                    value={llmProgram}
                    onChange={(e) => setLlmProgram(e.target.value)}
                    required
                  >
                    <option value="" disabled>Select an authorized program</option>
                    {authorizedPrograms.map((program) => (
                      <option key={program.slug} value={program.slug}>{program.name} ({program.slug})</option>
                    ))}
                  </select>
                </Field>
                <Field label="Agent" htmlFor="llm-agent">
                  <select
                    id="llm-agent"
                    className="field"
                    value={llmAgent}
                    onChange={(e) => setLlmAgent(e.target.value)}
                    required
                  >
                    {llmAgents.map((agent) => (
                      <option key={agent.name} value={agent.name}>{agent.name}</option>
                    ))}
                  </select>
                </Field>
                <Field label="Objective" htmlFor="llm-objective">
                  <input
                    id="llm-objective"
                    className="field"
                    value={llmObjective}
                    onChange={(e) => setLlmObjective(e.target.value)}
                    placeholder="Assess the authorized surface and record verified findings"
                  />
                </Field>
                <RuntimePicker
                  idPrefix="llm"
                  runtime={llmRuntime}
                  onRuntimeChange={(runtime) => {
                    setLlmRuntimeSel(runtime);
                    setLlmModel("");
                  }}
                  model={llmModel}
                  onModelChange={setLlmModel}
                />
                <label className="flex items-start gap-2 text-sm text-muted md:col-span-3">
                  <input
                    type="checkbox"
                    className="mt-1 h-4 w-4 accent-[var(--accent)]"
                    checked={llmManual}
                    onChange={(e) => setLlmManual(e.target.checked)}
                  />
                  <span>Manual mode — pause before each agent and ask me to continue.</span>
                </label>
                <label className="flex items-start gap-2 text-sm text-muted md:col-span-3">
                  <input
                    type="checkbox"
                    className="mt-1 h-4 w-4 accent-[var(--accent)]"
                    checked={llmConfirm}
                    onChange={(e) => setLlmConfirm(e.target.checked)}
                    required
                  />
                  <span>I confirm this LLM agent run is limited to the program scope and its rate limits.</span>
                </label>
                {llmError ? <div className="md:col-span-3"><ErrorState message={llmError} /></div> : null}
                <div className="md:col-span-3">
                  <button type="submit" className="btn btn-primary" disabled={llmBusy || !llmConfirm || !llmProgram}>
                    {llmBusy ? "Starting LLM agent…" : "Run LLM agent"}
                  </button>
                </div>
              </form>
            )}
          </Panel>

          <div className="grid gap-4 lg:grid-cols-2">
            <Panel title="Findings by severity" action={<Link href="/reports" className="link text-xs">Reports ({data.metrics.reports})</Link>}>
              <SeverityChart data={data.severity} />
              <p className="text-xs text-muted">{total ? `${data.metrics.confirmedFindings} validated` : 'No findings recorded'}</p>
            </Panel>

            <Panel title="Plan progress" action={<Link href="/agents" className="link text-xs">View agents</Link>}>
              <TaskProgressChart data={data.taskProgress} />
              <p className="text-xs text-muted">{data.taskProgress.total ? `${data.taskProgress.done} of ${data.taskProgress.total} tasks closed, including skipped tasks` : 'No planned tasks yet'}</p>
            </Panel>
          </div>

          <div className="grid gap-4 lg:grid-cols-2">
            <Panel title="Recent activity" action={<Link className="link text-xs" href="/activity">View log</Link>}>
              {data.recentActivity.length === 0 ? (
                <EmptyState title="Nothing logged yet" description="Operator actions and engine requests appear here." />
              ) : (
                <ul className="flex flex-col gap-2.5">
                  {data.recentActivity.slice(0, 6).map((event) => (
                    <li key={event.id} className="flex items-baseline justify-between gap-3 border-b border-border pb-2 last:border-0 last:pb-0">
                      <div className="min-w-0">
                        <p className="truncate text-sm">
                          <span className="text-muted">{event.actor}</span> {event.action.replace(/\./g, " ")}
                        </p>
                        <p className="truncate font-mono text-xs text-dim">{event.target || "system"}</p>
                      </div>
                      <Timestamp value={event.ts} />
                    </li>
                  ))}
                </ul>
              )}
            </Panel>

            <Panel title="Assessments" action={<Link className="link text-xs" href="/assessments">View all</Link>}>
              {data.recentAssessments.length === 0 ? (
                <EmptyState
                  title="No assessments yet"
                  description="Create a program, confirm authorization, then launch an assessment."
                  action={<Link className="btn" href="/programs">Set up a program</Link>}
                />
              ) : (
                <ul className="flex flex-col gap-2">
                  {data.recentAssessments.map((assessment) => (
                    <li key={assessment.id}>
                      <Link
                        href={`/assessments/${assessment.id}`}
                        className="flex items-center justify-between gap-3 rounded-[var(--radius-sm)] px-2 py-2 hover:bg-surface-2"
                      >
                        <div className="min-w-0">
                          <p className="truncate text-sm">{assessment.name}</p>
                          <p className="font-mono text-xs text-dim">
                            {assessment.target} / {assessment.mode}
                          </p>
                        </div>
                        <AssessmentStatusBadge status={assessment.status} />
                      </Link>
                    </li>
                  ))}
                </ul>
              )}
            </Panel>
          </div>

          <Panel title="Agent logs" action={<Link className="link text-xs" href="/assessments">All runs</Link>}>
            {data.recentAssessments.filter((a) => a.status !== "draft").length === 0 ? (
              <EmptyState title="No agent runs yet" description="Launch an LLM agent above to see its run log here." />
            ) : (
              <div className="flex flex-col">
                {data.recentAssessments
                  .filter((a) => a.status !== "draft")
                  .map((assessment) => (
                    <details key={assessment.id} className="agent-row">
                      <summary>
                        <span className="font-mono">{assessment.agents.join(", ") || "—"}</span>
                        <span><AssessmentStatusBadge status={assessment.status} /></span>
                        <span className="text-xs text-muted">{assessment.target} · {assessment.mode}</span>
                        <span className="text-right text-xs text-muted"><Timestamp value={assessment.startedAt ?? assessment.createdAt} /></span>
                      </summary>
                      <div className="px-5 pb-4">
                        <pre className="code max-h-64">{assessment.summary || "No step log yet."}</pre>
                      </div>
                    </details>
                  ))}
              </div>
            )}
          </Panel>

          <Panel title="Program authorization" action={<Link className="link text-xs" href="/programs">Manage scope</Link>}>
            {programs.isLoading && <Spinner/>}
            {programs.error ? <ErrorState message={programs.error.message} onRetry={()=>void programs.refetch()}/> : programs.data?.length === 0 ? <p className="text-sm text-muted">No programs configured.</p> : programs.data?.map(p=><Link key={p.slug} href={`/programs/${encodeURIComponent(p.slug)}`} className="flex flex-wrap items-center justify-between gap-3 border-b border-border p-2 text-sm last:border-0 hover:bg-surface-2">{p.name}<Badge tone={p.authorized?'ok':'warn'}>{p.authorized?'Authorized':'Not authorized'}</Badge></Link>)}
          </Panel>
          <Panel title="Agents" action={<Link className="link text-xs" href="/agents">Details</Link>}>
            {!data.agentStatus.length && <p className="text-sm text-muted">No agents available.</p>}
            <ul className="grid gap-x-6 sm:grid-cols-2 xl:grid-cols-3">
              {data.agentStatus.map((agent) => (
                <li key={agent.name} className="border-b border-border py-3">
                  <div className="flex items-center justify-between gap-3">
                    <div className="min-w-0">
                      <p className="font-mono text-sm">{agent.name}</p>
                      <p className="truncate text-xs text-dim">
                        {agent.tasksTotal ? `${agent.tasksDone}/${agent.tasksTotal} tasks` : "No plan tasks"}, {agent.findings} findings
                      </p>
                    </div>
                    <span className="text-xs text-muted">{agent.status}</span>
                  </div>
                  <AgentTaskList tasks={agent.tasks} compact />
                </li>
              ))}
            </ul>
          </Panel>

          <Panel title="Recent findings" action={<Link className="link text-xs" href="/findings">All findings</Link>}>
            {data.recentFindings.length === 0 ? (
              <EmptyState title="No findings to review" description="Candidates appear here after recon and reviews complete." />
            ) : (
              <div className="overflow-x-auto">
                <table className="table">
                  <thead>
                    <tr>
                      <th>Severity</th>
                      <th>Title</th>
                      <th>Target</th>
                      <th>Status</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.recentFindings.map((finding) => (
                      <tr key={`${finding.target}-${finding.id}`}>
                        <td><SeverityBadge severity={finding.severity} /></td>
                        <td>
                          <Link className="link" href={`/findings/${finding.target}/${encodeURIComponent(finding.id)}`}>
                            {finding.title}
                          </Link>
                        </td>
                        <td><span className="font-mono text-xs text-muted">{finding.target}</span></td>
                        <td><FindingStatusBadge status={finding.status}/></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Panel>

          <Panel title="Testing strategy" action={<Link className="link text-xs" href="/assessments">Run agents</Link>}>
            {(() => {
              const tests = (strategy.data?.strategies ?? [])
                .flatMap((s) => s.tests.map((t) => ({ ...t, target: s.target })))
                .sort((a, b) => b.priority - a.priority);
              if (tests.length === 0) {
                return <EmptyState title="No testing plan yet" description="Run `python3 scripts/vh strategy generate` to produce a hypothesis-driven plan." />;
              }
              return (
                <div className="flex flex-col gap-2">
                  <p className="text-xs text-muted">{tests.length} proposed tests · hypothesis-driven, prioritized by impact and evidence.</p>
                  <ul className="flex flex-col gap-2">
                    {tests.slice(0, 8).map((t) => (
                      <li key={`${t.target}-${t.id}`} className="border-b border-border pb-2 last:border-0 last:pb-0">
                        <div className="flex items-center justify-between gap-2">
                          <p className="truncate text-sm">
                            <span className="font-mono text-xs text-dim">[{t.priority}]</span> {t.category}
                          </p>
                          {t.requires_approval ? <Badge tone="warn">approval</Badge> : <Badge tone="ok">authorized</Badge>}
                        </div>
                        <p className="truncate font-mono text-xs text-muted" title={t.endpoint}>{t.endpoint}</p>
                        <p className="truncate text-xs text-dim" title={t.hypothesis}>{t.hypothesis}</p>
                      </li>
                    ))}
                  </ul>
                </div>
              );
            })()}
          </Panel>
        </>
      ) : null}
    </div>
  );
}
