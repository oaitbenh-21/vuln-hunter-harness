import path from "node:path";
import { WORDLISTS_DIR } from "./root";
import { listDir, readText, statSafe, writeTextAtomic } from "./json";
import type { Wordlist } from "@/types";

function categoryFor(name: string): string {
  if (/direct|dirs|content/i.test(name)) return "content-discovery";
  if (/param/i.test(name)) return "parameters";
  if (/graphql/i.test(name)) return "graphql";
  if (/sub|domain/i.test(name)) return "subdomains";
  return "custom";
}

function countEntries(text: string): number {
  return text.split("\n").filter((line) => line.trim() && !line.startsWith("#")).length;
}

export async function listWordlists(): Promise<Wordlist[]> {
  const out: Wordlist[] = [];
  for (const entry of await listDir(WORDLISTS_DIR)) {
    if (!entry.endsWith(".txt")) continue;
    const full = path.join(WORDLISTS_DIR, entry);
    const stat = await statSafe(full);
    if (!stat?.isFile()) continue;
    const text = await readText(full);
    out.push({
      name: entry,
      path: path.posix.join("wordlists", entry),
      category: categoryFor(entry),
      sizeBytes: stat.size,
      entries: countEntries(text),
      updatedAt: stat.mtime.toISOString(),
    });
  }
  return out.sort((a, b) => a.name.localeCompare(b.name));
}

export async function getWordlist(name: string): Promise<{ wordlist: Wordlist; content: string } | null> {
  if (!/^[A-Za-z0-9._-]+\.txt$/.test(name)) return null;
  const full = path.join(WORDLISTS_DIR, name);
  const stat = await statSafe(full);
  if (!stat?.isFile()) return null;
  const content = await readText(full);
  return {
    wordlist: {
      name,
      path: path.posix.join("wordlists", name),
      category: categoryFor(name),
      sizeBytes: stat.size,
      entries: countEntries(content),
      updatedAt: stat.mtime.toISOString(),
    },
    content,
  };
}

export async function saveWordlist(name: string, content: string): Promise<Wordlist> {
  if (!/^[A-Za-z0-9._-]+\.txt$/.test(name)) throw new Error("Wordlist name must end in .txt");
  if (content.length > 5_000_000) throw new Error("Wordlist is too large (max 5 MB)");
  const lines = content.split("\n");
  if (lines.length > 200_000) throw new Error("Wordlist has too many lines");
  const full = path.join(WORDLISTS_DIR, name);
  await writeTextAtomic(full, content.endsWith("\n") || !content ? content : `${content}\n`);
  const stat = await statSafe(full);
  return {
    name,
    path: path.posix.join("wordlists", name),
    category: categoryFor(name),
    sizeBytes: stat?.size ?? content.length,
    entries: countEntries(content),
    updatedAt: stat?.mtime.toISOString() ?? new Date().toISOString(),
  };
}
