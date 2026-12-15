import path from "node:path";
import { RESULTS_DIR } from "./root";
import { listDir, readJson } from "./json";

export interface StrategyTest {
  id: string;
  category: string;
  endpoint: string;
  why_interesting: string;
  hypothesis: string;
  auth_role: string;
  preconditions: string[];
  method: string;
  secure_behavior: string;
  vulnerable_behavior: string;
  allowed_methods: string[];
  request_budget: number;
  side_effects: string[];
  rule_refs: string[];
  requires_approval: boolean;
  validation_criteria: string;
  priority: number;
  status: string;
}

export interface StrategyTarget {
  target: string;
  tests: StrategyTest[];
}

export async function listStrategies(target?: string): Promise<StrategyTarget[]> {
  const targets = target ? [target] : await listDir(RESULTS_DIR);
  const out: StrategyTarget[] = [];
  for (const t of targets) {
    if (t.startsWith(".")) continue;
    const tests = await readJson<StrategyTest[]>(path.join(RESULTS_DIR, t, "strategy.json"), []);
    if (Array.isArray(tests)) out.push({ target: t, tests });
  }
  return out;
}
