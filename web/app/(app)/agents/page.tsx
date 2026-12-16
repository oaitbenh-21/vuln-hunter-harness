"use client";

import Link from 'next/link';
import { useAgents, useAssessments } from "@/hooks/use-api";
import { AgentTaskList, Badge, EmptyState, ErrorState, PageHeader, Panel, Spinner } from "@/components/ui";

export default function AgentsPage() {
  const { data, error, isLoading, refetch } = useAgents();
  const runs = useAssessments();

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Agents"
        description="ARTEX-style specialists from agents/ (synced to both runtimes) run headless on OpenCode or Claude Code, with guarded engine and graph tools."
        actions={<Link className="btn" href="/activity">Activity log</Link>}
      />

      {isLoading ? <Spinner label="Reading agent catalog" /> : null}
      {error ? <ErrorState message={error.message} onRetry={() => void refetch()} /> : null}

      {data ? (
        <>
          <Panel title={`Specialists (${data.agents.length})`} bodyClassName="p-0">
            {!data.agents.length && <EmptyState title="No agents found" description="Check the local agent catalog."/>}
            {data.agents.map(agent => {
              const assigned = runs.data?.filter(run=>run.agents.includes(agent.name));
              return <details className="agent-row" key={agent.name}>
                <summary>
                  <span className="font-mono">{agent.name}</span>
                  <span><Badge tone={agent.status === 'working' ? 'accent' : 'neutral'}>{agent.status}</Badge></span>
                  <span className="text-xs text-muted">
                    {agent.tasksTotal ? `${agent.tasksDone}/${agent.tasksTotal} tasks` : 'No plan tasks'}
                    <span className="meter mt-1 block"><i style={{width:`${100*agent.tasksDone/(agent.tasksTotal||1)}%`}}/></span>
                  </span>
                  <span className="text-right text-xs text-muted">{agent.findings} findings</span>
                </summary>
                <div className="grid gap-3 px-5 pb-5 text-sm text-muted">
                  <p>{agent.description}</p>
                  <div className="flex flex-wrap gap-2">Mode: {agent.mode}
                    <span className="tag">runtimes: OpenCode · Claude Code (default: {agent.runtime ?? "opencode"})</span>
                    {agent.engine?.length ? agent.engine.map((cmd) => <span key={cmd} className="tag">{cmd}</span>) : null}
                  </div>
                  <div className="flex flex-wrap gap-2">Tools granted ({agent.tools.length})
                    {agent.tools.map(tool=><span key={tool} className="tag">{tool}</span>)}
                  </div>
                  <div>
                    <p className="text-xs font-medium text-text">
                      Todo ({agent.tasksDone}/{agent.tasksTotal} completed)
                    </p>
                    {agent.tasks.length ? (
                      <AgentTaskList tasks={agent.tasks} />
                    ) : (
                      <p className="mt-1 text-xs text-dim">No plan tasks assigned to this agent.</p>
                    )}
                  </div>
                  {runs.isLoading && <Spinner label="Reading assignments"/>}
                  {runs.error && <ErrorState message={runs.error.message} onRetry={()=>void runs.refetch()}/>}
                  {assigned?.length===0 && <p>No recorded assignments.</p>}
                  {assigned?.map(run=><Link key={run.id} className="link" href={`/assessments/${run.id}`}>{run.name} / {run.status}</Link>)}
                </div>
              </details>;
            })}
          </Panel>

          <Panel title={`OpenCode commands (${data.commands.length})`} bodyClassName="p-0">
            {data.commands.length === 0 ? (
              <div className="p-4"><EmptyState title="No commands found" description="Add markdown files under .opencode/commands/." /></div>
            ) : (
              <div className="overflow-x-auto">
                <table className="table">
                  <thead>
                    <tr>
                      <th>Command</th>
                      <th>Description</th>
                      <th>Agent</th>
                      <th>Source</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.commands.map((command) => (
                      <tr key={command.name}>
                        <td className="font-mono text-xs">{command.invocation}</td>
                        <td className="max-w-[30rem] text-muted">{command.description}</td>
                        <td className="font-mono text-xs text-muted">{command.agent}</td>
                        <td className="font-mono text-xs text-dim">{command.source}</td>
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
