import path from "node:path";
import { RESULTS_DIR, WEB_DATA_DIR, safeSlug } from "./root";
import { appendJsonl, listDir, readJson, readJsonl, writeJsonAtomic } from "./json";
import type { Finding, Severity } from "@/types";
import type { FindingPatchInput } from "@/lib/schemas";

const SEVERITY_ORDER: Record<string, number> = {
  critical: 5,
  high: 4,
  medium: 3,
  low: 2,
  informational: 1,
  info: 1,
};

function normalizeFinding(raw: unknown, target: string): Finding | null {
  if (!raw || typeof raw !== "object") return null;
  const f = raw as Partial<Finding>;
  if (!f.id || !f.title) return null;
  return {
    id: String(f.id),
    target,
    title: String(f.title),
    category: String(f.category ?? ""),
    severity: (String(f.severity ?? "informational").toLowerCase() as Severity) || "informational",
    confidence: Number(f.confidence ?? 0),
    status: String(f.status ?? "candidate"),
    asset: String(f.asset ?? ""),
    endpoint: String(f.endpoint ?? ""),
    method: String(f.method ?? ""),
    parameter: String(f.parameter ?? ""),
    description: String(f.description ?? ""),
    impact: String(f.impact ?? ""),
    preconditions: String(f.preconditions ?? ""),
    remediation: String(f.remediation ?? ""),
    references: Array.isArray(f.references) ? f.references.map(String) : [],
    reproduction: Array.isArray(f.reproduction) ? f.reproduction.map(String) : [],
    evidence: Array.isArray(f.evidence)
      ? f.evidence.map((e) => ({
          kind: String(e.kind ?? "http"),
          title: String(e.title ?? ""),
          request: String(e.request ?? ""),
          response: String(e.response ?? ""),
          notes: String(e.notes ?? ""),
          path: String(e.path ?? ""),
          captured_at: String(e.captured_at ?? ""),
        }))
      : [],
    cvss_vector: String(f.cvss_vector ?? ""),
    cvss_score: Number(f.cvss_score ?? 0),
    agent: String(f.agent ?? ""),
    tags: Array.isArray(f.tags) ? f.tags.map(String) : [],
    validation:
      f.validation && typeof f.validation === "object"
        ? (f.validation as Record<string, unknown>)
        : {},
    created_at: String(f.created_at ?? ""),
    updated_at: String(f.updated_at ?? ""),
  };
}

export async function listFindings(target?: string): Promise<Finding[]> {
  const targets = target ? [safeSlug(target)] : await listDir(RESULTS_DIR);
  const out: Finding[] = [];
  for (const t of targets) {
    if (t.startsWith(".")) continue;
    const raw = await readJson<unknown[]>(path.join(RESULTS_DIR, t, "vulnerabilities", "findings.json"), []);
    for (const item of raw) {
      const f = normalizeFinding(item, t);
      if (f) out.push(f);
    }
  }
  return out.sort(
    (a, b) => (SEVERITY_ORDER[b.severity] ?? 0) - (SEVERITY_ORDER[a.severity] ?? 0) || a.title.localeCompare(b.title),
  );
}

export async function getFinding(target: string, id: string): Promise<Finding | null> {
  const targetSafe = safeSlug(target);
  const all = await listFindings(targetSafe);
  const exact = all.find((f) => f.id === id);
  if (exact) return exact;
  const prefix = all.filter((f) => f.id.startsWith(id));
  return prefix.length === 1 ? prefix[0]! : null;
}

export async function updateFinding(
  target: string,
  id: string,
  patch: FindingPatchInput,
  actor: string,
): Promise<Finding> {
  const targetSafe = safeSlug(target);
  const file = path.join(RESULTS_DIR, targetSafe, "vulnerabilities", "findings.json");
  const raw = await readJson<Array<Record<string, unknown>>>(file, []);
  const idx = raw.findIndex((f) => String(f.id) === id);
  if (idx === -1) throw new Error("Finding not found");
  const current = raw[idx]!;
  if (patch.status) current.status = patch.status;
  if (patch.severity) {
    current.severity = patch.severity;
    if (!current.cvss_vector) current.cvss_score = current.cvss_score ?? 0;
  }
  current.updated_at = new Date().toISOString();
  await writeJsonAtomic(file, raw);
  if (patch.comments || patch.status) {
    await appendJsonl(path.join(WEB_DATA_DIR, "reviews.jsonl"), {
      ts: new Date().toISOString(),
      actor,
      target: targetSafe,
      findingId: id,
      status: patch.status ?? null,
      severity: patch.severity ?? null,
      comments: patch.comments ?? "",
    });
  }
  const updated = await getFinding(targetSafe, id);
  if (!updated) throw new Error("Finding not found after update");
  return updated;
}

export async function listReviews(limit = 200): Promise<Array<Record<string, unknown>>> {
  return readJsonl<Record<string, unknown>>(path.join(WEB_DATA_DIR, "reviews.jsonl"), limit);
}

export function duplicateKey(finding: Finding): string {
  return `${finding.title.trim().toLowerCase()}::${finding.asset.trim().toLowerCase()}::${finding.category
    .trim()
    .toLowerCase()}`;
}

export function duplicateGroups(findings: Finding[]): Map<string, Finding[]> {
  const groups = new Map<string, Finding[]>();
  for (const f of findings) {
    const key = duplicateKey(f);
    const list = groups.get(key) ?? [];
    list.push(f);
    groups.set(key, list);
  }
  return groups;
}

export { SEVERITY_ORDER };
