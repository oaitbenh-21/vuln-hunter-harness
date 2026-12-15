import path from "node:path";
import { AGENTS_DIR, COMMANDS_DIR, RESULTS_DIR } from "./root";
import { listDir, readJson, readText } from "./json";
import { parseFrontmatter } from "./frontmatter";
import { listFindings } from "./findings";
import { listAssessments } from "./assessments";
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
};

const ORDER = [
  "planner",
  "goals",
  "worker",
  "pentest",
  "mainagent",
  "auto",
  "reporter",
  "retester",
];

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

  const agents: AgentInfo[] = [];
  for (const entry of entries) {
    if (!entry.endsWith(".md")) continue;
    const raw = await readText(path.join(AGENTS_DIR, entry));
    const { attrs, tools } = parseFrontmatter(raw);
    const name = attrs.name || entry.replace(/\.md$/, "");
    const running = assessments.find((a) => a.status === "running" && a.agents.includes(name));
    let done = 0;
    let total = 0;
    for (const plan of plans) {
      for (const task of plan.tasks) {
        if (task.agent !== name) continue;
        total += 1;
        if (task.status === "done" || task.status === "skipped") done += 1;
      }
    }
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
      tasksTotal: total,
      findings: findings.filter((f) => (f.agent || "") === name).length,
      runtime: "claude.sh",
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
