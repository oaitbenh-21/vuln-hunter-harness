"use client";

import { useIntegrations } from "@/hooks/use-api";
import { Badge, EmptyState, ErrorState, PageHeader, Panel, Spinner } from "@/components/ui";
import type { Integration } from "@/types";

const STATUS_TONE: Record<Integration["status"], "ok" | "accent" | "warn" | "danger" | "neutral"> = {
  connected: "ok",
  not_configured: "neutral",
  unknown: "warn",
  error: "danger",
};

export default function IntegrationsPage() {
  const { data, error, isLoading, refetch, isFetching } = useIntegrations();

  const integrations = data ?? [];

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Integrations"
        description="MCP servers and external systems the agent runtime can use. Status is derived from the real opencode.json configuration and PATH, never assumed."
        actions={
          <button type="button" className="btn" onClick={() => void refetch()} disabled={isFetching}>
            {isFetching ? "Refreshing…" : "Refresh"}
          </button>
        }
      />

      {isLoading ? <Spinner label="Checking integrations" /> : null}
      {error ? <ErrorState message={error.message} onRetry={() => void refetch()} /> : null}

      {!isLoading && integrations.length === 0 ? (
        <EmptyState
          title="No integrations detected"
          description="Configure MCP servers under mcp.servers in opencode.json to make Burp Suite and browser automation available."
        />
      ) : null}

      {integrations.length > 0 ? (
        <div className="grid gap-3 md:grid-cols-2">
          {integrations.map((integration) => (
            <Panel key={integration.name} className="flex flex-col gap-3">
              <div className="flex items-center justify-between gap-3">
                <div className="min-w-0">
                  <p className="truncate text-sm font-medium text-text">{integration.name}</p>
                  <p className="text-xs text-dim">{integration.type}</p>
                </div>
                <Badge tone={STATUS_TONE[integration.status]}>{integration.status.replace(/_/g, " ")}</Badge>
              </div>
              <p className="text-sm text-muted">{integration.detail}</p>
              <div className="flex flex-wrap gap-2 border-t border-border pt-3 text-xs">
                <Badge tone={integration.configured ? "ok" : "neutral"}>
                  {integration.configured ? "configured" : "not configured"}
                </Badge>
                <Badge tone={integration.enabled ? "accent" : "neutral"}>{integration.enabled ? "enabled" : "disabled"}</Badge>
              </div>
            </Panel>
          ))}
        </div>
      ) : null}

      <Panel title="How to enable an MCP server">
        <p className="text-sm text-muted">
          Edit <code className="code inline-block px-1 py-0">mcp.servers</code> in <code>opencode.json</code> and restart the
          agent runtime. Burp Suite requires the official PortSwigger MCP server and a running Burp Suite Professional
          instance; browser automation uses the Playwright or Chrome DevTools MCP server. See{" "}
          <code>tools/mcp/</code> for setup details. Secrets are never exposed to the panel.
        </p>
      </Panel>
    </div>
  );
}
