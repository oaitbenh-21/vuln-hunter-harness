import path from "node:path";
import { randomUUID } from "node:crypto";
import { LOGS_DIR, RESULTS_DIR, WEB_ACTIVITY, WEB_DATA_DIR } from "./root";
import { appendJsonl, listDir, readJsonl } from "./json";
import type { ActivityEvent } from "@/types";

export async function recordActivity(input: {
  actor: string;
  action: string;
  target?: string;
  assessmentId?: string;
  result: string;
  metadata?: Record<string, unknown>;
}): Promise<ActivityEvent> {
  const event: ActivityEvent = {
    id: randomUUID(),
    ts: new Date().toISOString(),
    actor: input.actor || "system",
    action: input.action,
    target: input.target ?? "",
    assessmentId: input.assessmentId ?? "",
    result: input.result,
    metadata: input.metadata,
  };
  await appendJsonl(WEB_ACTIVITY, event);
  return event;
}

interface AuditRecord {
  ts?: string;
  type?: string;
  method?: string;
  url?: string;
  host?: string;
  allowed?: boolean;
  reason?: string;
  status?: number;
  error?: string;
}

export async function listActivity(limit = 300): Promise<ActivityEvent[]> {
  const web = await readJsonl<ActivityEvent>(WEB_ACTIVITY, limit);
  const auditEvents: ActivityEvent[] = [];
  const targets = await listDir(RESULTS_DIR);
  for (const target of targets) {
    const audit = await readJsonl<AuditRecord>(path.join(LOGS_DIR, `audit-${target}.jsonl`), 200);
    for (const record of audit) {
      if (record.type !== "request") continue;
      auditEvents.push({
        id: `${target}-${record.ts}-${record.method}-${record.url}`.slice(0, 160),
        ts: record.ts ?? new Date(0).toISOString(),
        actor: "engine",
        action: "request",
        target,
        assessmentId: "",
        result: record.allowed ? (record.error ? "error" : "allowed") : "blocked",
        metadata: {
          method: record.method,
          url: record.url,
          host: record.host,
          status: record.status,
          reason: record.reason,
          error: record.error,
        },
      });
    }
  }
  return [...web, ...auditEvents]
    .sort((a, b) => (a.ts < b.ts ? 1 : -1))
    .slice(0, limit);
}

export { WEB_DATA_DIR };
