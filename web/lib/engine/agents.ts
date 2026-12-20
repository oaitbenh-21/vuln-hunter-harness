import path from "node:path";
import { AGENTS_DIR, COMMANDS_DIR, RESULTS_DIR } from "./root";
import { listDir, readJson, readText } from "./json";
import { parseFrontmatter } from "./frontmatter";
import { listFindings } from "./findings";
import { listAssessments } from "./assessments";
import { getRuntimeDefaults } from "./settings";
import type { AgentInfo, PlanTask } from "@/types";

export const AGENT_ENGINE: Record<string, string[]> = {
  planner: ["artex graph_overview", "artex add_intent", "artex prove_goal"],
  goals: ["artex set_goals", "artex set_constraints"],
  worker: ["artex task_brief", "artex record_fact", "artex insert_assets", "artex report_finding"],
  pentest: ["artex record_fact", "artex report_finding", "scope/http"],
  mainagent: ["artex add_hint", "artex add_intent", "artex set_goals"],
  auto: ["artex set_goals", "artex add_intent", "artex set_constraints"],
  reporter: ["findings", "artex list_findings"],
  retester: ["artex get_finding_retest_context", "artex record_finding_retest_result"],
  validator: ["artex list_findings", "artex get_finding_validation_context", "artex record_validation", "validate"],
};

const ORDER = [
  "planner",
  "goals",
  "worker",
  "pentest",
  "mainagent",
  "auto",
  "retester",
  "validator",
  "reporter",
];

// Legacy plan.json tasks still carry the pre-ARTEX hunter agent names. Map them
// onto the current ARTEX specialists so each agent's todo list is attributed
// correctly in the dashboard.
const LEGACY_AGENT_MAP: Record<string, string> = {
  planner: "planner",
  recon: "worker",
  dir_finder: "worker",
  misconfiguration: "worker",
  web_hunter: "pentest",
  api_hunter: "pentest",
  graphql_hunter: "pentest",
  code_review: "validator",
  reports: "reporter",
};

function attributedAgent(taskAgent: string): string {
  return LEGACY_AGENT_MAP[taskAgent] ?? taskAgent;
}

export async function listPlans(target?: string): Promise<Array<{ target: string; tasks: PlanTask[] }>> {
  const targets = target ? [target] : await listDir(RESULTS_DIR);
  const out: Array<{ target: string; tasks: PlanTask[] }> = [];
  for (const t of targets) {
    if (t.startsWith(".")) continue;
    const raw = await readJson<PlanTask[]>(path.join(RESULTS_DIR, t, "plan.json"), []);
    out.push({ target: t, tasks: raw });
  }
  return out;
}

export async function listAgents(): Promise<AgentInfo[]> {
  const entries = await listDir(AGENTS_DIR);
  const findings = await listFindings();
  const assessments = await listAssessments();
  const plans = await listPlans();
  const runtimeDefaults = await getRuntimeDefaults();
  // Every spec in agents/ is synced to both runtimes; `runtime` reports the
  // configured default, `runtimes` the full choice available per run.
  const defaultRuntimeLabel = runtimeDefaults.runtime === "claude" ? "models/claude_local" : "opencode";

  const tasksByAgent = new Map<string, PlanTask[]>();
  for (const plan of plans) {
    for (const task of plan.tasks) {
      const owner = attributedAgent(task.agent);
      const list = tasksByAgent.get(owner) ?? [];
      list.push(task);
      tasksByAgent.set(owner, list);
    }
  }

  const agents: AgentInfo[] = [];
  for (const entry of entries) {
    if (!entry.endsWith(".md")) continue;
    const raw = await readText(path.join(AGENTS_DIR, entry));
    const { attrs, tools } = parseFrontmatter(raw);
    const name = attrs.name || entry.replace(/\.md$/, "");
    const running = assessments.find((a) => (a.status === "running" || a.status === "awaiting_approval") && a.agents.includes(name));
    const tasks = tasksByAgent.get(name) ?? [];
    const done = tasks.filter((t) => t.status === "done" || t.status === "skipped").length;
    agents.push({
      name,
      description: attrs.description || "",
      mode: attrs.mode || "all",
      tools: Object.entries(tools)
        .filter(([, on]) => on)
        .map(([tool]) => tool),
      color: attrs.color || "secondary",
      status: running ? "working" : "idle",
      lastExecution: running?.startedAt ?? null,
      currentTask: running ? `${running.name} (${running.mode})` : null,
      tasksDone: done,
      tasksTotal: tasks.length,
      tasks: tasks.map((t) => ({
        id: t.id,
        description: t.description,
        status: t.status,
        priority: t.priority,
        command: t.command,
      })),
      findings: findings.filter((f) => (f.agent || "") === name).length,
      runtime: defaultRuntimeLabel,
      runtimes: ["opencode", "models/claude_local"],
      engine: AGENT_ENGINE[name] ?? [],
    });
  }
  return agents.sort((a, b) => ORDER.indexOf(a.name) - ORDER.indexOf(b.name));
}

export interface CommandInfo {
  name: string;
  description: string;
  agent: string;
  invocation: string;
  source: string;
}

export async function listCommands(): Promise<CommandInfo[]> {
  const entries = await listDir(COMMANDS_DIR);
  const out: CommandInfo[] = [];
  for (const entry of entries) {
    if (!entry.endsWith(".md")) continue;
    const raw = await readText(path.join(COMMANDS_DIR, entry));
    const { attrs } = parseFrontmatter(raw);
    const name = attrs.name || entry.replace(/\.md$/, "");
    out.push({
      name,
      description: attrs.description || "",
      agent: attrs.agent || "build",
      invocation: `/${name}`,
      source: `.opencode/commands/${entry}`,
    });
  }
  return out.sort((a, b) => a.name.localeCompare(b.name));
}

export async function getAgent(name: string): Promise<AgentInfo | null> {
  const agents = await listAgents();
  return agents.find((a) => a.name === name) ?? null;
}
