import path from "node:path";
import { RESULTS_DIR, safeSlug } from "./root";
import { listDir, readText, statSafe } from "./json";
import { listFindings } from "./findings";
import { redact } from "./redact";
import type { EvidenceRecord } from "@/types";

export async function listEvidence(target?: string): Promise<EvidenceRecord[]> {
  const findings = await listFindings(target);
  const out: EvidenceRecord[] = [];
  for (const f of findings) {
    f.evidence.forEach((ev, index) => {
      out.push({
        id: `${f.id}:${index}`,
        target: f.target ?? "",
        findingId: f.id,
        findingTitle: f.title,
        kind: ev.kind || "note",
        title: ev.title || `${ev.kind} evidence`,
        capturedAt: ev.captured_at || f.created_at,
        size: (ev.request?.length ?? 0) + (ev.response?.length ?? 0) + (ev.notes?.length ?? 0),
        hasRequest: Boolean(ev.request),
        hasResponse: Boolean(ev.response),
        path: ev.path,
      });
    });
  }

  const targets = target ? [safeSlug(target)] : await listDir(RESULTS_DIR);
  for (const t of targets) {
    if (t.startsWith(".")) continue;
    const dir = path.join(RESULTS_DIR, t, "evidence");
    const entries = await listDir(dir);
    for (const entry of entries) {
      const full = path.join(dir, entry);
      const stat = await statSafe(full);
      if (!stat?.isFile()) continue;
      out.push({
        id: `file:${t}:${entry}`,
        target: t,
        findingId: "",
        findingTitle: "Artifact",
        kind: "file",
        title: entry,
        capturedAt: stat.mtime.toISOString(),
        size: stat.size,
        hasRequest: false,
        hasResponse: false,
        path: path.posix.join("results", t, "evidence", entry),
      });
    }
  }
  return out.sort((a, b) => (a.capturedAt < b.capturedAt ? 1 : -1));
}

export interface EvidenceDetail {
  record: EvidenceRecord;
  request: string;
  response: string;
  notes: string;
  rawFile?: string;
}

export async function getEvidence(target: string, id: string): Promise<EvidenceDetail | null> {
  const targetSafe = safeSlug(target);
  if (id.startsWith("file:")) {
    const [, t, ...rest] = id.split(":");
    if (t !== targetSafe) return null;
    const name = rest.join(":");
    if (!name || name.includes("..") || name.includes("/")) return null;
    const rel = path.posix.join("results", targetSafe, "evidence", name);
    const raw = await readText(path.join(RESULTS_DIR, targetSafe, "evidence", name));
    return {
      record: {
        id,
        target: targetSafe,
        findingId: "",
        findingTitle: "Artifact",
        kind: "file",
        title: name,
        capturedAt: "",
        size: raw.length,
        hasRequest: false,
        hasResponse: false,
        path: rel,
      },
      request: "",
      response: "",
      notes: "",
      rawFile: redact(raw),
    };
  }

  const [findingId, indexRaw] = id.split(":");
  if (!findingId || indexRaw === undefined) return null;
  const index = Number(indexRaw);
  if (!Number.isInteger(index) || index < 0) return null;
  const findings = await listFindings(targetSafe);
  const finding = findings.find((f) => f.id === findingId);
  if (!finding) return null;
  const ev = finding.evidence[index];
  if (!ev) return null;
  return {
    record: {
      id,
      target: targetSafe,
      findingId,
      findingTitle: finding.title,
      kind: ev.kind,
      title: ev.title,
      capturedAt: ev.captured_at,
      size: (ev.request?.length ?? 0) + (ev.response?.length ?? 0) + (ev.notes?.length ?? 0),
      hasRequest: Boolean(ev.request),
      hasResponse: Boolean(ev.response),
      path: ev.path,
    },
    request: redact(ev.request),
    response: redact(ev.response),
    notes: redact(ev.notes),
  };
}
