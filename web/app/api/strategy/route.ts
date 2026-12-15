import { requireSession } from "@/lib/api/auth";
import { route } from "@/lib/api/response";
import { listStrategies } from "@/lib/engine/strategy";

export const dynamic = "force-dynamic";

export async function GET(request: Request) {
  return route(async () => {
    await requireSession();
    const { searchParams } = new URL(request.url);
    const target = searchParams.get("target") ?? undefined;
    return { strategies: await listStrategies(target) };
  });
}
