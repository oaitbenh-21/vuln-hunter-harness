"use client";

import Link from "next/link";
import { useOverview } from "@/hooks/use-api";
import {
  AssessmentStatusBadge,
  EmptyState,
  ErrorState,
  PageHeader,
  Panel,
  SeverityBadge,
  Spinner,
  Stat,
  Timestamp,
} from "@/components/ui";
import { SeverityChart, TaskProgressChart } from "@/components/charts/overview-charts";

export default function OverviewPage() {
  const { data, error, isLoading, refetch } = useOverview();

  const severity = data?.severity;
  const hasFindings = severity ? Object.values(severity).some((v) => v > 0) : false;

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Overview"
        description="Live state of programs, automated assessments and confirmed findings. Numbers reflect local engine output only."
        actions={
          <Link href="/assessments" className="btn btn-primary">
            New assessment
          </Link>
        }
      />

      {isLoading ? <Spinner label="Reading engine state" /> : null}
      {error ? <ErrorState message={error.message} onRetry={() => void refetch()} /> : null}

      {data ? (
        <>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4">
            <Stat label="Programs" value={data.metrics.programs} />
            <Stat label="Assessments running" value={data.metrics.activeAssessments} />
            <Stat label="Assets seen" value={data.metrics.assets} />
            <Stat label="Endpoints mapped" value={data.metrics.endpoints} />
            <Stat label="Candidates to review" value={data.metrics.candidateFindings} />
            <Stat label="Validated findings" value={data.metrics.confirmedFindings} />
            <Stat label="Reports on disk" value={data.metrics.reports} />
            <Stat
              label="Plan progress"
              value={`${data.taskProgress.done}/${data.taskProgress.total}`}
              hint={`${data.taskProgress.inProgress} in progress, ${data.taskProgress.blocked} blocked`}
            />
          </div>

          <div className="grid gap-4 lg:grid-cols-2">
            <Panel title="Severity distribution" bodyClassName="p-4">
              {!hasFindings ? (
                <EmptyState
                  title="No findings recorded"
                  description="Automated checks write candidates here after an assessment runs. Validation stays human-reviewed."
                />
              ) : (
                <SeverityChart data={data.severity} />
              )}
            </Panel>

            <Panel title="Plan task progress" bodyClassName="p-4">
              <TaskProgressChart
                data={{
                  done: data.taskProgress.done,
                  inProgress: data.taskProgress.inProgress,
                  pending: data.taskProgress.pending,
                  blocked: data.taskProgress.blocked,
                }}
              />
            </Panel>
          </div>

          <div className="grid gap-4 lg:grid-cols-2">
            <Panel title="Recent activity" action={<Link className="link text-xs" href="/activity">All</Link>}>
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

            <Panel title="Assessments" action={<Link className="link text-xs" href="/assessments">All</Link>}>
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
                            {assessment.target} · {assessment.mode}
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

          <Panel title="Agents" action={<Link className="link text-xs" href="/agents">Details</Link>}>
            <ul className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
              {data.agentStatus.map((agent) => (
                <li key={agent.name} className="flex items-center justify-between gap-3 rounded-[var(--radius-sm)] border border-border px-3 py-2">
                  <div className="min-w-0">
                    <p className="font-mono text-sm">{agent.name}</p>
                    <p className="truncate text-xs text-dim">
                      {agent.tasksTotal ? `${agent.tasksDone}/${agent.tasksTotal} tasks` : "no plan tasks"} · {agent.findings} findings
                    </p>
                  </div>
                  <span className="text-xs text-muted">{agent.status}</span>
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
                        <td><span className="text-xs text-muted">{finding.status.replace(/_/g, " ")}</span></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Panel>
        </>
      ) : null}
    </div>
  );
}
