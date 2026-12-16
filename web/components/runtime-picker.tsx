"use client";

import { useRuntimeModels } from "@/hooks/use-api";
import { Field } from "@/components/ui";
import type { AgentRuntime } from "@/types";

export const RUNTIME_OPTIONS: Array<{ value: AgentRuntime; label: string; hint: string }> = [
  { value: "opencode", label: "OpenCode", hint: "opencode run --agent <agent>" },
  { value: "claude", label: "Claude Code (models/claude_local)", hint: "./models/claude_local --print --agent <agent>" },
];

export function runtimeLabel(runtime: AgentRuntime): string {
  return RUNTIME_OPTIONS.find((o) => o.value === runtime)?.label ?? runtime;
}

export function ModelField({
  runtime,
  model,
  onModelChange,
  idPrefix,
  label = "Model",
  hintText,
}: {
  runtime: AgentRuntime;
  model: string;
  onModelChange: (model: string) => void;
  idPrefix: string;
  label?: string;
  hintText?: string;
}) {
  const { data, isLoading } = useRuntimeModels(runtime);
  const listId = `${idPrefix}-model-options`;
  const suggestions = data?.models ?? [];
  const hint =
    runtime === "opencode"
      ? data && !data.installed
        ? "opencode binary not found on PATH — install it or the run will fail."
        : "provider/model — pick from Available now, OpenCode free, Gemini (all), or Codex (all). Empty = OpenCode default."
      : data && !data.installed
        ? "models/claude_local not found — Claude runs will fail until it is restored."
        : "Bare model id passed to models/claude_local. Empty = Settings default.";

  return (
    <Field label={label} htmlFor={`${idPrefix}-model`} hint={hintText ?? (isLoading ? "Loading models…" : hint)}>
      <input
        id={`${idPrefix}-model`}
        className="field"
        list={listId}
        value={model}
        onChange={(e) => onModelChange(e.target.value)}
        placeholder={runtime === "opencode" ? "opencode/muse-ember-1.1-free" : "deepseek-v4.1-flash"}
        autoComplete="off"
        spellCheck={false}
      />
      <datalist id={listId}>
        {suggestions.length > 0 ? (
          <optgroup label={`Available now (${suggestions.length})`}>
            {suggestions.slice(0, 300).map((candidate) => (
              <option key={candidate} value={candidate} />
            ))}
          </optgroup>
        ) : null}
        {data?.catalog?.free?.length ? (
          <optgroup label={`OpenCode free (${data.catalog.free.length})`}>
            {data.catalog.free.map((entry) => (
              <option key={entry.id} value={entry.id} label={entry.name ?? entry.id} />
            ))}
          </optgroup>
        ) : null}
        {data?.catalog?.gemini?.length ? (
          <optgroup label={`Gemini — all (${data.catalog.gemini.length})`}>
            {data.catalog.gemini.map((entry) => (
              <option key={entry.id} value={entry.id} label={entry.name ?? entry.id} />
            ))}
          </optgroup>
        ) : null}
        {data?.catalog?.codex?.length ? (
          <optgroup label={`Codex — all (${data.catalog.codex.length})`}>
            {data.catalog.codex.map((entry) => (
              <option key={entry.id} value={entry.id} label={entry.name ?? entry.id} />
            ))}
          </optgroup>
        ) : null}
      </datalist>
    </Field>
  );
}

/**
 * Dashboard runtime + model picker: choose OpenCode or Claude Code and the
 * model for that runtime. Used by the overview quick-run, the new-assessment
 * form, and (via ModelField) Settings.
 */
export function RuntimePicker({
  runtime,
  onRuntimeChange,
  model,
  onModelChange,
  idPrefix,
}: {
  runtime: AgentRuntime;
  onRuntimeChange: (runtime: AgentRuntime) => void;
  model: string;
  onModelChange: (model: string) => void;
  idPrefix: string;
}) {
  return (
    <>
      <Field
        label="Runtime"
        htmlFor={`${idPrefix}-runtime`}
        hint={
          runtime === "opencode"
            ? "Runs agents from agents/ via OpenCode (.opencode/agents/)."
            : "Runs agents from agents/ via Claude Code (.claude/agents/)."
        }
      >
        <select
          id={`${idPrefix}-runtime`}
          className="field"
          value={runtime}
          onChange={(e) => onRuntimeChange(e.target.value as AgentRuntime)}
        >
          {RUNTIME_OPTIONS.map((option) => (
            <option key={option.value} value={option.value}>
              {option.label}
            </option>
          ))}
        </select>
      </Field>
      <ModelField runtime={runtime} model={model} onModelChange={onModelChange} idPrefix={idPrefix} />
    </>
  );
}
