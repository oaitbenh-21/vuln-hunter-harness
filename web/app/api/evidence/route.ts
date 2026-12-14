import { requireSession } from "@/lib/api/auth";
import { route } from "@/lib/api/response";
import { listEvidence } from "@/lib/engine/evidence";

export const dynamic = "force-dynamic";

export async function GET(request: Request) {
  return route(async () => {
    await requireSession();
    const target = new URL(request.url).searchParams.get("target") ?? undefined;
    return { evidence: await listEvidence(target) };
  });
}
