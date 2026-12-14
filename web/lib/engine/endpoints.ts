import path from "node:path";
import { createHash } from "node:crypto";
import { RESULTS_DIR, safeSlug } from "./root";
import { listDir, readJson } from "./json";
import { listFindings } from "./findings";
import type { EndpointRecord } from "@/types";

function idFor(target: string, method: string, url: string): string {
  return createHash("sha1").update(`${target}|${method}|${url}`).digest("hex").slice(0, 14);
}

function hostOf(url: string): string {
  try {
    return new URL(url).hostname;
  } catch {
    return "";
  }
}

export async function listEndpoints(target?: string): Promise<EndpointRecord[]> {
  const targets = target ? [safeSlug(target)] : await listDir(RESULTS_DIR);
  const records = new Map<string, EndpointRecord>();

  for (const t of targets) {
    if (t.startsWith(".")) continue;
    const dir = path.join(RESULTS_DIR, t, "endpoints");
    const files = await listDir(dir);

    for (const file of files) {
      if (!file.endsWith(".json")) continue;
      const abs = path.join(dir, file);
      if (file.startsWith("dirs-")) {
        const data = await readJson<{ base_url?: string; hits?: Array<Record<string, unknown>> }>(abs, {});
        for (const hit of data.hits ?? []) {
          const url = String(hit.url ?? "");
          if (!url) continue;
          const method = "GET";
          const id = idFor(t, method, url);
          records.set(id, {
            id,
            target: t,
            url,
            method,
            status: Number(hit.status ?? 0),
            contentType: String(hit.content_type ?? ""),
            source: String(hit.interesting ? `content-discovery: ${hit.interesting}` : "content-discovery"),
            asset: hostOf(url),
            findings: [],
          });
        }
      } else if (file === "openapi.json") {
        const data = await readJson<{
          found?: boolean;
          spec_url?: string;
          operations?: Array<{ path?: string; method?: string; summary?: string }>;
        }>(abs, {});
        if (!data.found || !data.spec_url) continue;
        let origin = "";
        try {
          origin = new URL(data.spec_url).origin;
        } catch {
          continue;
        }
        for (const op of data.operations ?? []) {
          const url = `${origin}${op.path ?? ""}`;
          const method = (op.method ?? "GET").toUpperCase();
          const id = idFor(t, method, url);
          records.set(id, {
            id,
            target: t,
            url,
            method,
            status: 0,
            contentType: "application/json",
            source: "openapi",
            asset: hostOf(url),
            findings: [],
          });
        }
      } else if (file.startsWith("graphql-")) {
        const data = await readJson<{ endpoint?: string }>(abs, {});
        if (!data.endpoint) continue;
        const method = "POST";
        const id = idFor(t, method, data.endpoint);
        records.set(id, {
          id,
          target: t,
          url: data.endpoint,
          method,
          status: 0,
          contentType: "application/json",
          source: "graphql",
          asset: hostOf(data.endpoint),
          findings: [],
        });
      }
    }
  }

  // attach findings by endpoint URL
  const findings = await listFindings(target);
  for (const f of findings) {
    if (!f.endpoint) continue;
    for (const rec of records.values()) {
      if (rec.target === f.target && rec.url === f.endpoint) rec.findings.push(f.id);
    }
    if (![...records.values()].some((r) => r.target === f.target && r.url === f.endpoint)) {
      const method = (f.method || "GET").toUpperCase();
      const id = idFor(f.target ?? "", method, f.endpoint);
      records.set(id, {
        id,
        target: f.target ?? "",
        url: f.endpoint,
        method,
        status: 0,
        contentType: "",
        source: `finding:${f.agent || "manual"}`,
        asset: f.asset || hostOf(f.endpoint),
        findings: [f.id],
      });
    }
  }

  return [...records.values()].sort((a, b) => a.url.localeCompare(b.url));
}
