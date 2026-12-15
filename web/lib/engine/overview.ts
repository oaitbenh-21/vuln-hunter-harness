import { listPrograms } from "./programs";
import { listAssessments } from "./assessments";
import { listFindings } from "./findings";
import { listAssets } from "./assets";
import { listEndpoints } from "./endpoints";
import { listReports } from "./reports";
import { listAgents, listPlans } from "./agents";
import { listActivity } from "./activity";
import type { Overview, Severity } from "@/types";

export async function getOverview(): Promise<Overview> {
  const [programs, assessments, findings, assets, endpoints, reports, agents, plans, activity] =
    await Promise.all([
      listPrograms(),
      listAssessments(),
      listFindings(),
      listAssets(),
      listEndpoints(),
      listReports(),
      listAgents(),
      listPlans(),
      listActivity(40),
    ]);

  const severity: Record<Severity, number> = {
    critical: 0,
    high: 0,
    medium: 0,
    low: 0,
    informational: 0,
  };
  for (const finding of findings) {
    const key = (finding.severity in severity ? finding.severity : "informational") as Severity;
    severity[key] += 1;
  }

  let done = 0;
  let total = 0;
  let pending = 0;
  let inProgress = 0;
  let blocked = 0;
  for (const plan of plans) {
    for (const task of plan.tasks) {
      total += 1;
      if (task.status === "done" || task.status === "skipped") done += 1;
      else if (task.status === "in_progress") inProgress += 1;
      else if (task.status === "blocked") blocked += 1;
      else pending += 1;
    }
  }

  // Live LLM agent runs are not reflected in plan.json (ARTEX agents write to the
  // graph, not to plan task statuses). Surface running / operator-gated assessments
  // as in-progress work so the overview never shows "In progress: 0" while an agent
  // is actively running.
  const activeRuns = assessments.filter(
    (a) => a.status === "running" || a.status === "awaiting_approval",
  ).length;
  if (activeRuns > 0) {
    if (total === 0) {
      // No plan yet (e.g. the planner is still building it): the runs are the only work.
      total += activeRuns;
      inProgress += activeRuns;
    } else {
      const shifted = Math.min(activeRuns, pending);
      pending -= shifted;
      inProgress += shifted;
    }
  }

  return {
    metrics: {
      programs: programs.length,
      activeAssessments: assessments.filter((a) => a.status === "running" || a.status === "awaiting_approval").length,
      assets: assets.length,
      endpoints: endpoints.length,
      candidateFindings: findings.filter((f) => f.status === "candidate" || f.status === "needs_review").length,
      confirmedFindings: findings.filter((f) => f.status === "validated").length,
      reports: reports.length,
    },
    severity,
    recentAssessments: assessments.slice(0, 6),
    agentStatus: agents,
    recentFindings: findings.slice(0, 6),
    recentActivity: activity,
    taskProgress: { done, total, pending, inProgress, blocked },
    generatedAt: new Date().toISOString(),
  };
}

export async function getProgramsWithCounts() {
  const [programs, assessments, findings] = await Promise.all([
    listPrograms(),
    listAssessments(),
    listFindings(),
  ]);
  return programs.map((program) => ({
    ...program,
    assessmentCount: assessments.filter((a) => a.program === program.slug).length,
    findingCount: findings.filter((f) => f.target === program.slug).length,
  }));
}
