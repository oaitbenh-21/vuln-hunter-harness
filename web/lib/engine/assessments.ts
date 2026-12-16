import { randomUUID } from "node:crypto";
import { WEB_ASSESSMENTS } from "./root";
import { readJson, writeJsonAtomic } from "./json";
import { redact } from "./redact";
import { getProgram } from "./programs";
import { recordActivity } from "./activity";
import {
  AgentRunnerError,
  RUNTIME_LABEL,
  assertKnownAgent,
  describeRuntimeCommand,
  normalizeRuntime,
  resolveRuntime,
  runAgent,
  validateModelId,
} from "./agent-runner";
import { defaultModelForRuntime, getRuntimeDefaults } from "./settings";
import type { Assessment, Program } from "@/types";
import type { AssessmentCreateInput } from "@/lib/schemas";

interface AssessmentStore {
  assessments: Assessment[];
}

const running = new Map<string, { cancelled: boolean; controller: AbortController }>();
const continueGates = new Map<string, () => void>();

function waitForContinue(id: string): Promise<void> {
  return new Promise((resolve) => {
    continueGates.set(id, resolve);
  });
}

const MODE_AGENTS: Record<Assessment["mode"], string[]> = {
  passive: ["goals", "planner", "worker"],
  standard: ["goals", "planner", "worker", "retester", "validator"],
  deep: ["goals", "planner", "worker", "pentest", "retester", "validator", "reporter"],
};

async function load(): Promise<AssessmentStore> {
  const store = await readJson<AssessmentStore>(WEB_ASSESSMENTS, { assessments: [] });
  return { assessments: Array.isArray(store.assessments) ? store.assessments : [] };
}

async function save(store: AssessmentStore): Promise<void> {
  await writeJsonAtomic(WEB_ASSESSMENTS, store);
}

// Serialize store mutations. Every mutating operation is a load → mutate → save
// cycle over a single JSON file; without a lock, concurrent assessments (each with
// its own `patch` loop) race, and a stale read written back silently drops
// assessments that were created or updated in between. See "others removed" bug.
let storeMutation: Promise<unknown> = Promise.resolve();

function mutateStore<T>(fn: () => Promise<T>): Promise<T> {
  const result = storeMutation.then(fn, fn);
  storeMutation = result.then(
    () => undefined,
    () => undefined,
  );
  return result;
}

export async function listAssessments(): Promise<Assessment[]> {
  const store = await load();
  return [...store.assessments].sort((a, b) => (a.createdAt < b.createdAt ? 1 : -1));
}

export async function getAssessment(id: string): Promise<Assessment | null> {
  const store = await load();
  return store.assessments.find((a) => a.id === id) ?? null;
}

export function createAssessment(input: AssessmentCreateInput): Promise<Assessment> {
  return mutateStore(async () => {
    const store = await load();
    const now = new Date().toISOString();
    const agents = input.agents?.length ? input.agents : MODE_AGENTS[input.mode];
    const validatedAgents: string[] = [];
    for (const agent of agents) {
      try {
        validatedAgents.push(await assertKnownAgent(agent));
      } catch (error) {
        const message = error instanceof Error ? error.message : "Invalid agent";
        throw new AgentRunnerError(message);
      }
    }
    const target = input.program;
    const objective = input.objective?.trim() || `Run a ${input.mode} authorized assessment of ${input.program}.`;
    const defaults = await getRuntimeDefaults();
    const runtime = resolveRuntime(input.runtime, defaults.runtime);
    const model = validateModelId(input.model) ?? defaultModelForRuntime(runtime, defaults);
    const assessment: Assessment = {
      id: randomUUID(),
      program: input.program,
      target,
      name: input.name,
      objective,
      agents: validatedAgents,
      mode: input.mode,
      runMode: input.runMode ?? "auto",
      runtime,
      ...(model ? { model } : {}),
      status: "draft",
      createdAt: now,
      startedAt: null,
      finishedAt: null,
      command: describeRuntimeCommand(runtime, validatedAgents[0]!, model),
      exitCode: null,
      summary: "Assessment created. LLM agents not started.",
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
      metadata: { mode: input.mode, agents: validatedAgents, runtime, model },
    });
    return assessment;
  });
}

function patch(id: string, update: Partial<Assessment>): Promise<Assessment> {
  return mutateStore(async () => {
    const store = await load();
    const idx = store.assessments.findIndex((a) => a.id === id);
    if (idx === -1) throw new Error("Assessment not found");
    const next = { ...store.assessments[idx]!, ...update };
    store.assessments[idx] = next;
    await save(store);
    return next;
  });
}

export async function deleteAssessment(id: string): Promise<void> {
  await mutateStore(async () => {
    const store = await load();
    const assessment = store.assessments.find((a) => a.id === id);
    if (!assessment) throw new Error("Assessment not found");
    if (assessment.status === "running" || assessment.status === "awaiting_approval") throw new Error("Cannot delete a running assessment");
    store.assessments = store.assessments.filter((a) => a.id !== id);
    await save(store);
  });
}

function assessmentRuntime(assessment: Assessment): Assessment["runtime"] {
  return normalizeRuntime(assessment.runtime) ?? "opencode";
}

function buildAgentPrompt(agent: string, assessment: Assessment, program: Program): string {
  const runtime = assessmentRuntime(assessment);
  const scope = {
    inScope: program.inScope,
    outOfScope: program.outOfScope,
    forbiddenActions: program.forbiddenActions,
    rules: program.rules,
    rps: program.rps,
    concurrency: program.concurrency,
    maxRequestsPerMinute: program.maxRequestsPerMinute,
  };
  const runtimeLine =
    runtime === "claude"
      ? "Runtime: headless Claude Code launched through ./models/claude_local from the repository root (loads the full project + local harness). Invoke engine/graph operations through Bash: python3 scripts/vh ..."
      : "Runtime: headless OpenCode (`opencode run --agent ...`) from the repository root. Your artex_*/vh_* tools are available natively; the guarded engine also runs via Bash: python3 scripts/vh ...";
  return [
    `You are running as the "${agent}" agent for VulnHunter.`,
    runtimeLine,
    assessment.model ? `Model: ${assessment.model}` : "Model: runtime default.",
    `Program: ${program.name} (slug: ${program.slug})`,
    "Authorization: confirmed by the operator; the program is authorized.",
    `Assessment: ${assessment.name}`,
    `Objective: ${assessment.objective || assessment.name}`,
    `Mode: ${assessment.mode}`,
    "",
    "Authorized scope and hard constraints (do not violate):",
    JSON.stringify(scope, null, 2),
    "",
    "Runtime contract:",
    `- Never send a raw curl/HTTP request. Use the guarded engine: python3 scripts/vh <scope|http|recon|dirs|misconfig|graphql|api|findings|validate|report> --program ${program.slug} ...`,
    `- Use the ARTEX graph tools through the CLI: python3 scripts/vh artex <tool> --program ${program.slug} --agent ${agent} --args '<json>'`,
    `- Start with: python3 scripts/vh artex task_brief --program ${program.slug} --json`,
    `- If programs/${program.slug}/challenges.md exists, read it for the endpoint → technique map; injection payloads are under wordlists/payloads/.`,
    "- Confirmed findings are candidates only; never mark a finding validated yourself.",
    "- Redact secrets, cookies, tokens and personal data from recorded evidence and output.",
    "- You run non-interactively (headless `--print`): you cannot ask the operator questions or wait for a reply mid-run.",
    "- If you hit a decision you cannot make within scope, record it in your final summary as a question/blocker and continue with your best in-scope judgment — do not stall or end your turn just to ask.",
    runtime === "claude"
      ? "- Only the allowlisted tools are available (Read, Glob, Grep, Write, Edit, TodoWrite, Bash `python3 scripts/vh:*`); any other tool or Bash command is auto-denied without consulting anyone."
      : "- Your agent frontmatter tool allow-list governs which tools are available; permissions not explicitly denied are auto-approved for this unattended run.",
    runtime === "claude"
      ? `- Follow your canonical contract in agents/${agent}.md and your wrapper in .claude/agents/${agent}.md.`
      : `- Follow your canonical contract in agents/${agent}.md and your spec in .opencode/agents/${agent}.md.`,
    "",
    "Return a concise summary of what you did, which facts/findings you recorded, and any blockers.",
  ].join("\n");
}

export async function startAssessment(id: string, actor: string): Promise<Assessment> {
  const assessment = await getAssessment(id);
  if (!assessment) throw new Error("Assessment not found");
  if (assessment.status === "running" || assessment.status === "awaiting_approval") throw new Error("Assessment is already running");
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
    summary: `Assessment started with ${RUNTIME_LABEL[assessmentRuntime(assessment)]} LLM agents${assessment.model ? ` (model: ${assessment.model})` : ""}.`,
    output: "",
  });
  await recordActivity({
    actor,
    action: "assessment.start",
    target: assessment.target,
    assessmentId: id,
    result: "ok",
    metadata: { mode: assessment.mode, agents: assessment.agents, runtime: assessmentRuntime(assessment), model: assessment.model },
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
  if (!program) throw new Error("Program not found");
  if (!program.authorized) throw new Error("Program is not authorized. Confirm written permission before running.");

  const runtime = assessmentRuntime(assessment);
  const model = validateModelId(assessment.model);
  const lines: string[] = [
    `[llm] runtime: ${RUNTIME_LABEL[runtime]}${model ? ` (model: ${model})` : ""} (agent per step)`,
  ];
  const outputs: string[] = [];
  let failures = 0;

  for (const agent of assessment.agents) {
    if (state.cancelled || state.controller.signal.aborted) break;

    if (assessment.runMode === "manual") {
      lines.push(`[await] Ready to run "${agent}" — operator approval required.`);
      const gate = waitForContinue(id);
      await patch(id, {
        status: "awaiting_approval",
        summary: lines.join("\n"),
        command: describeRuntimeCommand(runtime, agent, model),
      });
      await gate;
      if (state.cancelled || state.controller.signal.aborted) break;
      lines.push(`[approved] ${agent}: operator continued.`);
      await patch(id, { status: "running", summary: lines.join("\n") });
    }

    const label = `${agent} agent`;
    lines.push(`[run] ${agent}: ${label}`);
    await patch(id, {
      summary: lines.join("\n"),
      command: describeRuntimeCommand(runtime, agent, model),
    });
    let result;
    try {
      result = await runAgent({
        agent,
        prompt: buildAgentPrompt(agent, assessment, program),
        runtime,
        model,
        signal: state.controller.signal,
      });
    } catch (error) {
      const message = error instanceof Error ? error.message : String(error);
      failures += 1;
      lines.push(`[failed] ${agent}: ${message}`);
      await patch(id, { summary: lines.join("\n") });
      continue;
    }
    if (result.aborted || state.cancelled) {
      lines.push(`[cancelled] ${agent}: ${label}`);
      if (result.stdout.trim()) outputs.push(`### ${agent}\n${result.stdout.trim()}`);
      await patch(id, {
        summary: lines.join("\n"),
        output: redact(outputs.join("\n\n").slice(-200_000)),
      });
      break;
    }
    const ok = result.exitCode === 0;
    if (!ok) failures += 1;
    lines.push(
      `[${ok ? "ok" : `exit ${result.exitCode}`}] ${agent} in ${Math.round(result.durationMs / 1000)}s`,
    );
    if (result.timedOut) lines.push(`[timeout] ${agent}: LLM run exceeded its time budget`);
    if (result.stderr.trim()) lines.push(redact(result.stderr.trim().slice(0, 2000)));
    if (result.stdout.trim()) outputs.push(`### ${agent}\n${result.stdout.trim()}`);
    await patch(id, {
      summary: lines.join("\n"),
      output: redact(outputs.join("\n\n").slice(-200_000)),
    });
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
    metadata: { failures, runtime, model },
  });
}

export async function cancelAssessment(id: string, actor = "operator"): Promise<Assessment> {
  const assessment = await getAssessment(id);
  if (!assessment) throw new Error("Assessment not found");

  const state = running.get(id);
  const note = state
    ? "[cancelled] Cancel requested by operator; stopping the current LLM agent step."
    : "[cancelled] Stale running record cleared by operator; no live process remained.";
  if (!state && assessment.status !== "running" && assessment.status !== "awaiting_approval") return assessment;

  if (state) {
    state.cancelled = true;
    state.controller.abort();
    const resolve = continueGates.get(id);
    if (resolve) {
      continueGates.delete(id);
      resolve();
    }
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

export async function continueAssessment(id: string): Promise<Assessment> {
  const resolve = continueGates.get(id);
  if (!resolve) throw new Error("Assessment is not waiting for approval");
  continueGates.delete(id);
  resolve();
  const assessment = await getAssessment(id);
  if (!assessment) throw new Error("Assessment not found");
  return assessment;
}

export function isRunning(id: string): boolean {
  return running.has(id);
}
