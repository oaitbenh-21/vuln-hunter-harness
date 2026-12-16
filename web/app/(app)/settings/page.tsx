"use client";

import { useState } from "react";
import { apiMutate, ApiClientError } from "@/lib/client/api";
import { useEngineStatus, useSettings } from "@/hooks/use-api";
import { useQueryClient } from "@tanstack/react-query";
import { Badge, ErrorState, Field, PageHeader, Panel, Spinner } from "@/components/ui";
import { ModelField, RUNTIME_OPTIONS, runtimeLabel } from "@/components/runtime-picker";
import type { AgentRuntime } from "@/types";

interface HttpConfig {
  timeout_seconds?: number;
  max_retries?: number;
  max_redirects?: number;
}
interface SafetyConfig {
  max_requests_per_minute?: number;
  global_concurrency?: number;
}
interface LlmConfig {
  base_url?: string;
  api_key?: string;
  model?: string;
  runtime?: AgentRuntime;
  opencode_model?: string;
}

export default function SettingsPage() {
  const { data, error, isLoading, refetch } = useSettings();
  const status = useEngineStatus();
  const qc = useQueryClient();
  const [httpDraft, setHttp] = useState<HttpConfig>();
  const [safetyDraft, setSafety] = useState<SafetyConfig>();
  const [llmDraft, setLlm] = useState<LlmConfig>();
  const [busy, setBusy] = useState(false);
  const [saveError, setSaveError] = useState("");
  const [saved, setSaved] = useState(false);

  const config = data?.config as { http?: HttpConfig; safety?: SafetyConfig; llm?: LlmConfig } | undefined;
  const http = httpDraft ?? config?.http ?? {};
  const safety = safetyDraft ?? config?.safety ?? {};
  const llm = llmDraft ?? config?.llm ?? {};
  const llmBaseUrl = llm.base_url ?? "";
  const llmModel = llm.model ?? "";
  const defaultRuntime: AgentRuntime = llm.runtime === "claude" ? "claude" : "opencode";
  const llmOpencodeModel = llm.opencode_model ?? "";
  const llmApiKey = llmDraft?.api_key ?? "";
  const llmKeyConfigured = Boolean(config?.llm?.api_key);

  async function save(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    setSaveError("");
    setSaved(false);
    try {
      await apiMutate("/api/settings", "PATCH", {
        http: {
          timeout_seconds: Number(http.timeout_seconds ?? 15),
          max_retries: Number(http.max_retries ?? 2),
          max_redirects: Number(http.max_redirects ?? 5),
        },
        safety: {
          max_requests_per_minute: Number(safety.max_requests_per_minute ?? 120),
          global_concurrency: Number(safety.global_concurrency ?? 3),
        },
        llm: {
          base_url: llmBaseUrl.trim() || undefined,
          model: llmModel.trim() || undefined,
          runtime: defaultRuntime,
          opencode_model: llmOpencodeModel.trim() || undefined,
          api_key: llmApiKey.trim() || undefined,
        },
      });
      await qc.invalidateQueries({ queryKey: ["settings"] });
      setSaved(true);
    } catch (err) {
      setSaveError(err instanceof ApiClientError ? err.message : "Could not save settings");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Settings"
        description="Changes apply to new assessments. Running assessments keep their original limits."
      />

      {isLoading ? <Spinner label="Reading configuration" /> : null}
      {error ? <ErrorState message={error.message} onRetry={() => void refetch()} /> : null}

      {data ? (
        <>
          <div className="grid gap-4 lg:grid-cols-[1.4fr_1fr]">
            <Panel title="HTTP and safety">
              <form onSubmit={save} onChange={()=>setSaved(false)} className="flex flex-col gap-4">
                <div className="grid gap-3 sm:grid-cols-3">
                  <Field label="Timeout (s)" htmlFor="timeout">
                    <input
                      id="timeout"
                      type="number"
                      className="field"
                      min={1}
                      max={120}
                      value={http.timeout_seconds ?? 15}
                      onChange={(e) => setHttp({ ...http, timeout_seconds: Number(e.target.value) })}
                    />
                  </Field>
                  <Field label="Max retries" htmlFor="retries">
                    <input
                      id="retries"
                      type="number"
                      className="field"
                      min={0}
                      max={10}
                      value={http.max_retries ?? 2}
                      onChange={(e) => setHttp({ ...http, max_retries: Number(e.target.value) })}
                    />
                  </Field>
                  <Field label="Max redirects" htmlFor="redirects">
                    <input
                      id="redirects"
                      type="number"
                      className="field"
                      min={0}
                      max={20}
                      value={http.max_redirects ?? 5}
                      onChange={(e) => setHttp({ ...http, max_redirects: Number(e.target.value) })}
                    />
                  </Field>
                  <Field label="Requests per minute" htmlFor="rpm" hint="Global cap across the engine.">
                    <input
                      id="rpm"
                      type="number"
                      className="field"
                      min={1}
                      max={10000}
                      value={safety.max_requests_per_minute ?? 120}
                      onChange={(e) => setSafety({ ...safety, max_requests_per_minute: Number(e.target.value) })}
                    />
                  </Field>
                  <Field label="Global concurrency" htmlFor="concurrency">
                    <input
                      id="concurrency"
                      type="number"
                      className="field"
                      min={1}
                      max={50}
                      value={safety.global_concurrency ?? 3}
                      onChange={(e) => setSafety({ ...safety, global_concurrency: Number(e.target.value) })}
                    />
                  </Field>
                </div>
                {saveError ? <ErrorState message={saveError} /> : null}
                {saved ? <p className="notice" role="status">Saved to config/vulnhunter.json.</p> : null}
                <button type="submit" className="btn btn-primary w-fit" disabled={busy}>
                  {busy ? "Saving…" : "Save settings"}
                </button>
              </form>
            </Panel>

            <Panel title="Engine runtime">
              {status.isLoading ? <Spinner label="Probing engine" /> : null}
              {status.error && <ErrorState message={status.error.message} onRetry={()=>void status.refetch()}/>}
              {status.data ? (
                <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-2 text-sm">
                  <dt className="text-muted">Engine</dt>
                  <dd><Badge tone={status.data.ok ? "ok" : "danger"}>{status.data.version}</Badge></dd>
                  <dt className="text-muted">Python</dt>
                  <dd className="font-mono text-xs">{status.data.pythonVersion || status.data.python}</dd>
                  <dt className="text-muted">Node</dt>
                  <dd className="font-mono text-xs">{status.data.node}</dd>
                  <dt className="text-muted">OpenCode</dt>
                  <dd className="font-mono text-xs">{status.data.opencodeVersion}</dd>
                  <dt className="text-muted">Claude Code</dt>
                  <dd className="font-mono text-xs">{status.data.claudeVersion}</dd>
                  <dt className="text-muted">Root</dt>
                  <dd className="break-all font-mono text-xs">{status.data.root}</dd>
                  <dt className="text-muted">Config file</dt>
                  <dd><Badge tone={status.data.configPresent ? "ok" : "warn"}>{status.data.configPresent ? "present" : "missing"}</Badge></dd>
                </dl>
              ) : null}
              {status.data?.error ? <p className="mt-3 text-sm text-danger">{status.data.error}</p> : null}
            </Panel>
          </div>

          <Panel title="LLM runtime" action={<span className="tag">{runtimeLabel(defaultRuntime)}</span>}>
            <form onSubmit={save} onChange={() => setSaved(false)} className="flex flex-col gap-4">
              <div className="grid gap-3 sm:grid-cols-2">
                <Field label="Default runtime" htmlFor="llm-runtime" hint="Used when a run does not pick one. OpenCode runs agents from .opencode/agents/; Claude via models/claude_local (.claude/agents/).">
                  <select
                    id="llm-runtime"
                    className="field"
                    value={defaultRuntime}
                    onChange={(e) => setLlm({ ...llm, runtime: e.target.value as AgentRuntime })}
                  >
                    {RUNTIME_OPTIONS.map((option) => (
                      <option key={option.value} value={option.value}>{option.label}</option>
                    ))}
                  </select>
                </Field>
                <Field label="Base URL (Claude only)" htmlFor="llm-base-url" hint="Not used by models/claude_local (the launcher supplies its own endpoint); kept for reference.">
                  <input
                    id="llm-base-url"
                    className="field"
                    value={llmBaseUrl}
                    onChange={(e) => setLlm({ ...llm, base_url: e.target.value })}
                    placeholder="https://agentrouter.org"
                  />
                </Field>
                <ModelField
                  runtime="claude"
                  idPrefix="llm-claude"
                  label="Claude model (default)"
                  hintText="Bare model id override passed to models/claude_local; empty = launcher default."
                  model={llmModel}
                  onModelChange={(value) => setLlm({ ...llm, model: value })}
                />
                <ModelField
                  runtime="opencode"
                  idPrefix="llm-opencode"
                  label="OpenCode model (default)"
                  hintText="provider/model passed to opencode run --model (groups: Available now, OpenCode free, Gemini — all, Codex — all). Empty = OpenCode's default."
                  model={llmOpencodeModel}
                  onModelChange={(value) => setLlm({ ...llm, opencode_model: value })}
                />
                <div className="sm:col-span-2">
                  <Field label="API key (Claude only)" htmlFor="llm-api-key" hint={llmKeyConfigured ? "A key is configured — leave blank to keep it." : "No key configured yet."}>
                    <input
                      id="llm-api-key"
                      type="password"
                      className="field"
                      autoComplete="off"
                      value={llmApiKey}
                      onChange={(e) => setLlm({ ...llm, api_key: e.target.value })}
                      placeholder={llmKeyConfigured ? "•••••••• (unchanged)" : "sk-…"}
                    />
                  </Field>
                </div>
              </div>
              {saveError ? <ErrorState message={saveError} /> : null}
              {saved ? <p className="notice" role="status">Saved LLM runtime config to config/local.json.</p> : null}
              <button type="submit" className="btn btn-primary w-fit" disabled={busy}>
                {busy ? "Saving…" : "Save LLM config"}
              </button>
            </form>
          </Panel>

          <Panel title="Environment">
            <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-2 text-sm">
              {Object.entries(data.environment).map(([key, value]) => (
                <div key={key} className="contents">
                  <dt className="font-mono text-xs text-muted">{key}</dt>
                  <dd className="break-all font-mono text-xs">{value || "—"}</dd>
                </div>
              ))}
            </dl>
          </Panel>

          <Panel>
            <details><summary>Configuration preview</summary>
            <pre className="code max-h-[28rem]">{JSON.stringify(data.config, null, 2)}</pre>
            </details>
          </Panel>
        </>
      ) : null}
    </div>
  );
}
