"use client";

import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useQueryClient } from "@tanstack/react-query";
import { apiMutate, ApiClientError } from "@/lib/client/api";
import { useAgents, useAssessments, usePrograms, useSettings } from "@/hooks/use-api";
import { RuntimePicker, runtimeLabel } from "@/components/runtime-picker";
import {
  AssessmentStatusBadge,
  Badge,
  EmptyState,
  ErrorState,
  Field,
  PageHeader,
  Panel,
  Spinner,
  Timestamp,
} from "@/components/ui";
import type { AgentRuntime, Assessment } from "@/types";

const MODES = ["passive", "standard", "deep"] as const;

export default function AssessmentsPage() {
  const { data: assessments, error, isLoading, refetch } = useAssessments();
  const { data: programs } = usePrograms();
  const { data: agentData } = useAgents();
  const qc = useQueryClient();
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [formError, setFormError] = useState("");
  const settings = useSettings();
  const [runtimeSel, setRuntimeSel] = useState<AgentRuntime | undefined>();
  const [model, setModel] = useState("");
  const configuredRuntime = (settings.data?.config as { llm?: { runtime?: string } } | undefined)?.llm?.runtime;
  const runtime: AgentRuntime =
    runtimeSel ?? (configuredRuntime === "claude" || configuredRuntime === "opencode" ? configuredRuntime : "opencode");
  const [form, setForm] = useState<{ program: string; name: string; objective: string; mode: (typeof MODES)[number]; runMode: "auto" | "manual"; agents: string[]; confirm: boolean }>({
    program: "",
    name: "",
    objective: "",
    mode: "passive",
    runMode: "auto",
    agents: [],
    confirm: false,
  });

  const authorized = (programs ?? []).filter((p) => p.authorized);

  function toggleAgent(name: string) {
    setForm((prev) => ({
      ...prev,
      agents: prev.agents.includes(name) ? prev.agents.filter((a) => a !== name) : [...prev.agents, name],
    }));
  }

  async function create(event: React.FormEvent) {
    event.preventDefault();
    setFormError("");
    setBusy(true);
    try {
      const agents = form.agents.length > 0 ? form.agents : ["goals", "planner", "worker"];
      const result = await apiMutate<{ assessment: Assessment }>("/api/assessments", "POST", {
        program: form.program,
        name: form.name,
        objective: form.objective.trim() || form.name,
        mode: form.mode,
        runMode: form.runMode,
        runtime,
        model: model.trim() || undefined,
        agents,
        confirmAuthorization: true,
      });
      await qc.invalidateQueries({ queryKey: ["assessments"] });
      setOpen(false);
      router.push(`/assessments/${result.assessment.id}`);
    } catch (err) {
      setFormError(err instanceof ApiClientError ? err.message : "Could not create assessment");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Assessments"
        description="An assessment is a recorded, scoped LLM agent run on the runtime you pick (OpenCode or Claude Code). It only starts when the program is authorized."
        actions={
          <button type="button" className="btn btn-primary" onClick={() => setOpen((v) => !v)}>
            {open ? "Close form" : "New assessment"}
          </button>
        }
      />

      {open ? (
        <Panel title="New assessment">
          {authorized.length === 0 ? (
            <EmptyState
              title="No authorized programs"
              description="Mark a program authorized first; the engine will refuse to start otherwise."
              action={<Link className="btn" href="/programs">Open programs</Link>}
            />
          ) : (
            <form onSubmit={create} className="grid gap-4 md:grid-cols-2">
              <Field label="Program" htmlFor="program">
                <select
                  id="program"
                  className="field"
                  value={form.program}
                  onChange={(e) => setForm({ ...form, program: e.target.value })}
                  required
                >
                  <option value="" disabled>Select an authorized program</option>
                  {authorized.map((program) => (
                    <option key={program.slug} value={program.slug}>
                      {program.name} ({program.slug})
                    </option>
                  ))}
                </select>
              </Field>
              <Field label="Name" htmlFor="name">
                <input
                  id="name"
                  className="field"
                  value={form.name}
                  onChange={(e) => setForm({ ...form, name: e.target.value })}
                  placeholder="Passive baseline"
                  required
                  minLength={2}
                />
              </Field>
              <Field label="Mode" htmlFor="mode" hint="Deep adds pentest and reporter LLM agents to the step sequence.">
                <select
                  id="mode"
                  className="field"
                  value={form.mode}
                  onChange={(e) => setForm({ ...form, mode: e.target.value as (typeof MODES)[number] })}
                >
                  {MODES.map((mode) => (
                    <option key={mode} value={mode}>{mode}</option>
                  ))}
                </select>
              </Field>
              <Field label="Objective" htmlFor="objective" hint="What the LLM agents should accomplish within scope.">
                <textarea
                  id="objective"
                  className="field min-h-24"
                  value={form.objective}
                  onChange={(e) => setForm({ ...form, objective: e.target.value })}
                  placeholder="Review the authorized surface and record verified findings in the ARTEX graph."
                />
              </Field>
              <RuntimePicker
                idPrefix="assessment"
                runtime={runtime}
                onRuntimeChange={(next) => {
                  setRuntimeSel(next);
                  setModel("");
                }}
                model={model}
                onModelChange={setModel}
              />
              <div className="md:col-span-2">
                <p className="label">Agents</p>
                <div className="flex flex-wrap gap-2">
                  {(agentData?.agents ?? []).map((agent) => {
                    const selected = form.agents.includes(agent.name);
                    return (
                      <button
                        key={agent.name}
                        type="button"
                        onClick={() => toggleAgent(agent.name)}
                        aria-pressed={selected}
                        className={`badge ${
                          selected ? "border-accent/50 bg-[var(--accent-soft)] text-accent" : ""
                        }`}
                        title={`Runs on ${runtimeLabel(runtime)}`}
                      >
                        {agent.name}
                      </button>
                    );
                  })}
                </div>
                <p className="mt-2 text-xs text-dim">
                  Leave empty for the mode default. Each selected agent runs as its own headless session on the selected runtime ({runtimeLabel(runtime)}) and writes results to the ARTEX graph.
                </p>
              </div>
              <label className="flex items-start gap-2 text-sm text-muted md:col-span-2">
                <input
                  type="checkbox"
                  className="mt-1 h-4 w-4 accent-[var(--accent)]"
                  checked={form.runMode === "manual"}
                  onChange={(e) => setForm({ ...form, runMode: e.target.checked ? "manual" : "auto" })}
                />
                <span>Manual mode — pause before each agent and ask me to continue.</span>
              </label>
              <label className="flex items-start gap-2 text-sm text-muted md:col-span-2">
                <input
                  type="checkbox"
                  className="mt-1 h-4 w-4 accent-[var(--accent)]"
                  checked={form.confirm}
                  onChange={(e) => setForm({ ...form, confirm: e.target.checked })}
                  required
                />
                <span>I confirm this assessment is limited to the program scope and its rate limits.</span>
              </label>
              {formError ? <div className="md:col-span-2"><ErrorState message={formError} /></div> : null}
              <div className="md:col-span-2">
                <button type="submit" className="btn btn-primary" disabled={busy || !form.confirm}>
                  {busy ? "Creating…" : "Create assessment"}
                </button>
              </div>
            </form>
          )}
        </Panel>
      ) : null}

      {isLoading ? <Spinner label="Reading assessments" /> : null}
      {error ? <ErrorState message={error.message} onRetry={() => void refetch()} /> : null}

      {assessments && assessments.length === 0 ? (
        <EmptyState
          title="No assessments recorded"
          description="Create one to run the engine against an authorized program."
        />
      ) : null}

      {assessments && assessments.length > 0 ? (
        <Panel bodyClassName="p-0">
          <div className="overflow-x-auto">
            <table className="table">
              <thead>
                <tr>
                  <th>Name</th>
                  <th>Program</th>
                  <th>Mode</th>
                  <th>Runtime / model</th>
                  <th>Status</th>
                  <th>Agents</th>
                  <th>Created</th>
                </tr>
              </thead>
              <tbody>
                {assessments.map((assessment) => (
                  <tr key={assessment.id}>
                    <td>
                      <Link className="link" href={`/assessments/${assessment.id}`}>{assessment.name}</Link>
                    </td>
                    <td><span className="font-mono text-xs text-muted">{assessment.program}</span></td>
                    <td className="text-xs text-muted">{assessment.mode}</td>
                    <td className="text-xs text-muted">
                      {runtimeLabel(assessment.runtime === "claude" ? "claude" : "opencode")}
                      {assessment.model ? <span className="block font-mono text-[11px] text-dim">{assessment.model}</span> : null}
                    </td>
                    <td><AssessmentStatusBadge status={assessment.status} /></td>
                    <td>
                      <div className="flex flex-wrap gap-1">
                        {assessment.agents.slice(0, 3).map((agent) => (
                          <span key={agent} className="tag">{agent}</span>
                        ))}
                        {assessment.agents.length > 3 ? (
                          <Badge tone="neutral">+{assessment.agents.length - 3}</Badge>
                        ) : null}
                      </div>
                    </td>
                    <td><Timestamp value={assessment.createdAt} /></td>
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
