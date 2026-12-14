"use client";

import { useAgents } from "@/hooks/use-api";
import { Badge, EmptyState, ErrorState, PageHeader, Panel, Spinner } from "@/components/ui";

export default function AgentsPage() {
  const { data, error, isLoading, refetch } = useAgents();

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Agents"
        description="Canonical agent specs in agents/, mirrored to .opencode/agents/. Engine bindings show which steps run automatically in an assessment."
      />

      {isLoading ? <Spinner label="Reading agent catalog" /> : null}
      {error ? <ErrorState message={error.message} onRetry={() => void refetch()} /> : null}

      {data ? (
        <>
          <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
            {data.agents.map((agent) => (
              <Panel key={agent.name} className="flex flex-col gap-3">
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <h2 className="font-mono text-sm">{agent.name}</h2>
                    <p className="text-xs text-dim">mode {agent.mode}</p>
                  </div>
                  <Badge tone={agent.status === "working" ? "accent" : "neutral"}>{agent.status}</Badge>
                </div>
                <p className="line-clamp-3 text-sm text-muted">{agent.description}</p>
                <div className="flex flex-wrap gap-1">
                  {(agent.engine ?? []).length > 0 ? (
                    agent.engine!.map((cmd) => <span key={cmd} className="tag">vh {cmd}</span>)
                  ) : (
                    <span className="tag">manual</span>
                  )}
                </div>
                <div className="mt-auto flex items-center justify-between border-t border-border pt-2 text-xs text-muted">
                  <span>{agent.tasksTotal ? `${agent.tasksDone}/${agent.tasksTotal} tasks` : "no plan tasks"}</span>
                  <span>{agent.findings} findings</span>
                </div>
                <details>
                  <summary className="cursor-pointer text-xs text-muted">Tools granted ({agent.tools.length})</summary>
                  <div className="mt-2 flex flex-wrap gap-1">
                    {agent.tools.map((tool) => <span key={tool} className="tag">{tool}</span>)}
                  </div>
                </details>
              </Panel>
            ))}
          </div>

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
