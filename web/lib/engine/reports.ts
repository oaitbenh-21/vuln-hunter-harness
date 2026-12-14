import path from "node:path";
import { RESULTS_DIR, safeSlug } from "./root";
import { listDir, readText, statSafe, writeTextAtomic } from "./json";
import { listFindings } from "./findings";
import { redact } from "./redact";
import type { Finding } from "@/types";

export interface ReportFile {
  id: string;
  target: string;
  name: string;
  path: string;
  size: number;
  updatedAt: string;
  title: string;
}

function titleFrom(markdown: string, fallback: string): string {
  const m = markdown.match(/^#\s+(.+)$/m);
  return m?.[1]?.trim() || fallback;
}

export async function listReports(target?: string): Promise<ReportFile[]> {
  const targets = target ? [safeSlug(target)] : await listDir(RESULTS_DIR);
  const out: ReportFile[] = [];
  for (const t of targets) {
    if (t.startsWith(".")) continue;
    const dir = path.join(RESULTS_DIR, t, "reports");
    for (const entry of await listDir(dir)) {
      if (!entry.endsWith(".md")) continue;
      const full = path.join(dir, entry);
      const stat = await statSafe(full);
      if (!stat?.isFile()) continue;
      const content = await readText(full);
      out.push({
        id: `${t}/${entry}`,
        target: t,
        name: entry,
        path: path.posix.join("results", t, "reports", entry),
        size: stat.size,
        updatedAt: stat.mtime.toISOString(),
        title: titleFrom(content, entry.replace(/\.md$/, "")),
      });
    }
  }
  return out.sort((a, b) => (a.updatedAt < b.updatedAt ? 1 : -1));
}

export async function getReport(target: string, name: string): Promise<{ content: string; report: ReportFile } | null> {
  const t = safeSlug(target);
  if (!/^[A-Za-z0-9._-]+\.md$/.test(name)) return null;
  const full = path.join(RESULTS_DIR, t, "reports", name);
  const stat = await statSafe(full);
  if (!stat?.isFile()) return null;
  const raw = await readText(full);
  return {
    content: redact(raw),
    report: {
      id: `${t}/${name}`,
      target: t,
      name,
      path: path.posix.join("results", t, "reports", name),
      size: stat.size,
      updatedAt: stat.mtime.toISOString(),
      title: titleFrom(raw, name),
    },
  };
}

export async function exportFindingsJson(target?: string): Promise<string> {
  const findings = await listFindings(target);
  return JSON.stringify(findings, null, 2);
}

export async function saveReportDraft(target: string, name: string, content: string): Promise<ReportFile> {
  const t = safeSlug(target);
  if (!/^[A-Za-z0-9._-]+\.md$/.test(name)) throw new Error("Invalid report name");
  if (content.length > 2_000_000) throw new Error("Report is too large");
  const full = path.join(RESULTS_DIR, t, "reports", name);
  await writeTextAtomic(full, content);
  const stat = await statSafe(full);
  return {
    id: `${t}/${name}`,
    target: t,
    name,
    path: path.posix.join("results", t, "reports", name),
    size: stat?.size ?? content.length,
    updatedAt: stat?.mtime.toISOString() ?? new Date().toISOString(),
    title: titleFrom(content, name),
  };
}

export function reportableFindings(findings: Finding[]): Finding[] {
  return findings.filter((f) => f.status === "validated");
}
