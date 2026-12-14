import { requireSession } from "@/lib/api/auth";
import { route } from "@/lib/api/response";
import { listActivity } from "@/lib/engine/activity";

export const dynamic = "force-dynamic";

export async function GET(request: Request) {
  return route(async () => {
    await requireSession();
    const limit = Number(new URL(request.url).searchParams.get("limit") ?? 300);
    return { activity: await listActivity(Number.isFinite(limit) ? Math.min(Math.max(limit, 1), 1000) : 300) };
  });
}
