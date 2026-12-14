import { requireSession } from "@/lib/api/auth";
import { route } from "@/lib/api/response";
import { duplicateGroups, listFindings } from "@/lib/engine/findings";

export const dynamic = "force-dynamic";

export async function GET(request: Request) {
  return route(async () => {
    await requireSession();
    const target = new URL(request.url).searchParams.get("target") ?? undefined;
    const findings = await listFindings(target);
    const duplicates = [...duplicateGroups(findings).values()]
      .filter((group) => group.length > 1)
      .map((group) => group.map((f) => f.id));
    return { findings, duplicates };
  });
}
