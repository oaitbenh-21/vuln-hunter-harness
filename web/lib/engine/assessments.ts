import { randomUUID } from "node:crypto";
import { WEB_ASSESSMENTS } from "./root";
import { readJson, writeJsonAtomic } from "./json";
import { runEngine, type EngineCommand } from "./exec";
import { redact } from "./redact";
import { getProgram } from "./programs";
import { recordActivity } from "./activity";
import type { Assessment } from "@/types";
import type { AssessmentCreateInput } from "@/lib/schemas";

interface AssessmentStore {
  assessments: Assessment[];
}

const running = new Map<string, { cancelled: boolean; controller: AbortController }>();

const MODE_AGENTS: Record<Assessment["mode"], string[]> = {
  passive: ["recon", "misconfiguration"],
  standard: ["recon", "misconfiguration", "api_hunter", "graphql_hunter"],
  deep: [
    "recon",
    "dir_finder",
    "misconfiguration",
    "api_hunter",
    "graphql_hunter",
    "web_hunter",
    "code_review",
    "reports",
  ],
};

async function load(): Promise<AssessmentStore> {
  const store = await readJson<AssessmentStore>(WEB_ASSESSMENTS, { assessments: [] });
  return { assessments: Array.isArray(store.assessments) ? store.assessments : [] };
}

async function save(store: AssessmentStore): Promise<void> {
  await writeJsonAtomic(WEB_ASSESSMENTS, store);
}

export async function listAssessments(): Promise<Assessment[]> {
  const store = await load();
  return [...store.assessments].sort((a, b) => (a.createdAt < b.createdAt ? 1 : -1));
}

export async function getAssessment(id: string): Promise<Assessment | null> {
  const store = await load();
  return store.assessments.find((a) => a.id === id) ?? null;
}

export async function createAssessment(input: AssessmentCreateInput): Promise<Assessment> {
  const store = await load();
  const now = new Date().toISOString();
  const agents = input.agents?.length ? input.agents : MODE_AGENTS[input.mode];
  const target = input.program;
  const assessment: Assessment = {
    id: randomUUID(),
    program: input.program,
    target,
    name: input.name,
    agents,
    mode: input.mode,
    status: "draft",
    createdAt: now,
    startedAt: null,
    finishedAt: null,
    command: `python3 scripts/vh plan --target ${target}`,
    exitCode: null,
    summary: "Assessment created. Not started.",
    output: "",
  };
  store.assessments.push(assessment);
  await save(store);
  await recordActivity({
    actor: "operator",
    action: "assessment.create",
    target,
    assessmentId: assessment.id,
    result: "ok",
    metadata: { mode: input.mode, agents },
  });
  return assessment;
}

async function patch(id: string, update: Partial<Assessment>): Promise<Assessment> {
  const store = await load();
  const idx = store.assessments.findIndex((a) => a.id === id);
  if (idx === -1) throw new Error("Assessment not found");
  const next = { ...store.assessments[idx]!, ...update };
  store.assessments[idx] = next;
  await save(store);
  return next;
}

export async function deleteAssessment(id: string): Promise<void> {
  const store = await load();
  const assessment = store.assessments.find((a) => a.id === id);
  if (!assessment) throw new Error("Assessment not found");
  if (assessment.status === "running") throw new Error("Cannot delete a running assessment");
  store.assessments = store.assessments.filter((a) => a.id !== id);
  await save(store);
}

interface StepPlan {
  agent: string;
  label: string;
  command: EngineCommand | null;
  note?: string;
}

function firstInScopeUrl(inScope: string[]): string | null {
  for (const entry of inScope) {
    const candidate = entry.replace(/^\*\./, "https://");
    const normalized = /^https?:\/\//i.test(candidate)
      ? candidate
      : entry.includes(".") && !entry.includes("*") && !entry.includes("/")
        ? `https://${entry}`
        : null;
    if (!normalized) continue;
    try {
      const url = new URL(normalized);
      if (url.protocol === "http:" || url.protocol === "https:") return url.toString();
    } catch {
      continue;
    }
  }
  return null;
}

function planStep(agent: string, assessment: Assessment, seedUrl: string | null): StepPlan {
  const target = assessment.target;
  const deep = assessment.mode === "deep";
  switch (agent) {
    case "planner":
      return { agent, label: "Refresh plan", command: { kind: "plan", target } };
    case "recon":
      return {
        agent,
        label: deep ? "Recon (active probing)" : "Recon (passive)",
        command: { kind: "recon", target, active: deep },
      };
    case "misconfiguration":
      return { agent, label: "Misconfiguration review", command: { kind: "misconfig", target, all: true } };
    case "api_hunter":
      return { agent, label: "API surface review", command: { kind: "api", target, all: true } };
    case "graphql_hunter":
      return { agent, label: "GraphQL review", command: { kind: "graphql", target, all: true } };
    case "dir_finder":
      return seedUrl
        ? { agent, label: `Content discovery (${seedUrl})`, command: { kind: "dirs", target, url: seedUrl } }
        : {
            agent,
            label: "Content discovery",
            command: null,
            note: "Skipped: no in-scope HTTP URL to seed discovery.",
          };
    case "reports":
      return {
        agent,
        label: "Generate reports for validated findings",
        command: { kind: "report", target, all: true, minSeverity: "low" },
      };
    case "web_hunter":
      return {
        agent,
        label: "Manual web testing",
        command: null,
        note: "Manual agent: run targeted checks against the ingested endpoints. Not automated.",
      };
    case "code_review":
      return {
        agent,
        label: "Validation pass",
        command: { kind: "validate", target, all: true },
      };
    default:
      return { agent, label: agent, command: null, note: "No engine binding for this agent." };
  }
}

export async function startAssessment(id: string, actor: string): Promise<Assessment> {
  const assessment = await getAssessment(id);
  if (!assessment) throw new Error("Assessment not found");
  if (assessment.status === "running") throw new Error("Assessment is already running");
  if (running.has(id)) throw new Error("Assessment is already running");

  const program = await getProgram(assessment.program);
  if (!program) throw new Error("Program not found");
  if (!program.authorized) {
    throw new Error("Program is not authorized. Confirm written permission before running.");
  }

  const state = { cancelled: false, controller: new AbortController() };
  running.set(id, state);
  const startedAt = new Date().toISOString();
  await patch(id, {
    status: "running",
    startedAt,
    finishedAt: null,
    exitCode: null,
    summary: "Assessment started.",
    output: "",
  });
  await recordActivity({
    actor,
    action: "assessment.start",
    target: assessment.target,
    assessmentId: id,
    result: "ok",
    metadata: { mode: assessment.mode, agents: assessment.agents },
  });

  void execute(id, assessment, state, actor).catch(async (error: unknown) => {
    running.delete(id);
    const message = error instanceof Error ? error.message : String(error);
    await patch(id, {
      status: "failed",
      finishedAt: new Date().toISOString(),
      summary: `Assessment failed: ${message}`,
    });
    await recordActivity({
      actor,
      action: "assessment.error",
      target: assessment.target,
      assessmentId: id,
      result: "error",
      metadata: { message },
    });
  });

  return (await getAssessment(id))!;
}

async function execute(
  id: string,
  assessment: Assessment,
  state: { cancelled: boolean; controller: AbortController },
  actor: string,
): Promise<void> {
  const program = await getProgram(assessment.program);
  const seedUrl = program ? firstInScopeUrl(program.inScope) : null;
  const steps = assessment.agents.map((agent) => planStep(agent, assessment, seedUrl));
  const lines: string[] = [];
  let failures = 0;

  for (const step of steps) {
    if (state.cancelled || state.controller.signal.aborted) break;
    if (!step.command) {
      lines.push(`[skip] ${step.agent}: ${step.note ?? "no engine command"}`);
      await patch(id, { summary: lines.join("\n") });
      continue;
    }
    lines.push(`[run] ${step.agent}: ${step.label}`);
    await patch(id, { summary: lines.join("\n"), command: [step.command.kind, step.command.target].join(" ") });
    const result = await runEngine(step.command, undefined, state.controller.signal);
    if (result.aborted || state.cancelled) {
      lines.push(`[cancelled] ${step.agent}: ${step.label}`);
      if (result.stdout) {
        await patch(id, { output: redact(result.stdout.slice(0, 200_000)) });
      }
      break;
    }
    const ok = result.exitCode === 0;
    if (!ok) failures += 1;
    lines.push(
      `[${ok ? "ok" : `exit ${result.exitCode}`}] ${step.agent} in ${Math.round(result.durationMs / 1000)}s`,
    );
    if (result.stderr.trim()) lines.push(redact(result.stderr.trim().slice(0, 2000)));
    await patch(id, { summary: lines.join("\n"), output: redact(result.stdout.slice(0, 200_000)) });
  }

  running.delete(id);
  const cancelled = state.cancelled || state.controller.signal.aborted;
  const finishedAt = new Date().toISOString();
  const status: Assessment["status"] = cancelled ? "cancelled" : failures > 0 ? "failed" : "completed";
  lines.push(
    cancelled
      ? "[cancelled] Assessment cancelled by operator."
      : failures > 0
        ? `[failed] ${failures} step(s) failed.`
        : "[done] Assessment completed.",
  );
  await patch(id, {
    status,
    finishedAt,
    exitCode: cancelled ? null : failures > 0 ? 1 : 0,
    summary: lines.join("\n"),
  });
  await recordActivity({
    actor,
    action: "assessment.finish",
    target: assessment.target,
    assessmentId: id,
    result: status,
    metadata: { failures },
  });
}

export async function cancelAssessment(id: string, actor = "operator"): Promise<Assessment> {
  const assessment = await getAssessment(id);
  if (!assessment) throw new Error("Assessment not found");

  const state = running.get(id);
  const note = state
    ? "[cancelled] Cancel requested by operator; stopping the current engine step."
    : "[cancelled] Stale running record cleared by operator; no live process remained.";
  if (!state && assessment.status !== "running") return assessment;

  if (state) {
    state.cancelled = true;
    state.controller.abort();
  }

  const updated = await patch(id, {
    status: "cancelled",
    finishedAt: new Date().toISOString(),
    exitCode: null,
    summary: assessment.summary ? `${assessment.summary}\n${note}` : note,
  });
  await recordActivity({
    actor,
    action: "assessment.cancel",
    target: assessment.target,
    assessmentId: id,
    result: state ? "cancelled" : "cancelled_stale",
    metadata: { program: assessment.program },
  });
  return updated;
}

export function isRunning(id: string): boolean {
  return running.has(id);
}
