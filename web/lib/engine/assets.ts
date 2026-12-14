import path from "node:path";
import { RESULTS_DIR, safeSlug } from "./root";
import { listDir, readJson, readText } from "./json";
import type { Asset } from "@/types";

export interface ScopedAsset extends Asset {
  target: string;
}

function normalizeAsset(raw: Record<string, unknown>, target: string): ScopedAsset {
  return {
    target,
    host: String(raw.host ?? ""),
    url: String(raw.url ?? ""),
    status: Number(raw.status ?? 0),
    title: String(raw.title ?? ""),
    server: String(raw.server ?? ""),
    tech: Array.isArray(raw.tech) ? raw.tech.map(String) : [],
    headers:
      raw.headers && typeof raw.headers === "object"
        ? Object.fromEntries(Object.entries(raw.headers as Record<string, unknown>).map(([k, v]) => [k, String(v)]))
        : {},
    source: String(raw.source ?? ""),
    in_scope: raw.in_scope !== false,
    first_seen: String(raw.first_seen ?? ""),
    last_seen: String(raw.last_seen ?? ""),
  };
}

export async function listAssets(target?: string): Promise<ScopedAsset[]> {
  const targets = target ? [safeSlug(target)] : await listDir(RESULTS_DIR);
  const out: ScopedAsset[] = [];
  for (const t of targets) {
    if (t.startsWith(".")) continue;
    const raw = await readJson<Array<Record<string, unknown>>>(
      path.join(RESULTS_DIR, t, "reconnaissance", "assets.json"),
      [],
    );
    for (const item of raw) out.push(normalizeAsset(item, t));
  }
  return out.sort((a, b) => a.host.localeCompare(b.host));
}

export interface ReconSnapshot {
  target: string;
  subdomains: string[];
  dns: Record<string, string[]>;
  assets: ScopedAsset[];
  fingerprints: Array<Record<string, unknown>>;
  summary: Record<string, unknown> | null;
}

export async function getRecon(target?: string): Promise<ReconSnapshot[]> {
  const targets = target ? [safeSlug(target)] : await listDir(RESULTS_DIR);
  const out: ReconSnapshot[] = [];
  for (const t of targets) {
    if (t.startsWith(".")) continue;
    const dir = path.join(RESULTS_DIR, t, "reconnaissance");
    const subdomainsRaw = await readText(path.join(dir, "subdomains.txt"));
    const subdomains = subdomainsRaw
      .split("\n")
      .map((l) => l.trim())
      .filter(Boolean);
    const dns = await readJson<Record<string, string[]>>(path.join(dir, "dns.json"), {});
    const assets = await listAssets(t);
    const fingerprintsPayload = await readJson<{ fingerprints?: Array<Record<string, unknown>> }>(
      path.join(dir, "fingerprints.json"),
      { fingerprints: [] },
    );
    const recon = await readJson<Record<string, unknown> | null>(path.join(dir, "recon.json"), null);
    if (!subdomains.length && !assets.length && !recon) continue;
    out.push({
      target: t,
      subdomains,
      dns,
      assets,
      fingerprints: fingerprintsPayload.fingerprints ?? [],
      summary: recon,
    });
  }
  return out;
}

export interface DnsRecord {
  target: string;
  host: string;
  addresses: string[];
}

export async function listDns(target?: string): Promise<DnsRecord[]> {
  const snapshots = await getRecon(target);
  const out: DnsRecord[] = [];
  for (const snap of snapshots) {
    for (const [host, addresses] of Object.entries(snap.dns)) {
      out.push({ target: snap.target, host, addresses: Array.isArray(addresses) ? addresses : [] });
    }
  }
  return out.sort((a, b) => a.host.localeCompare(b.host));
}
