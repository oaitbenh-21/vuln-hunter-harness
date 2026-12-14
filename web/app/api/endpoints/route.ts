import { requireSession } from "@/lib/api/auth";
import { route } from "@/lib/api/response";
import { listEndpoints } from "@/lib/engine/endpoints";

export const dynamic = "force-dynamic";

export async function GET(request: Request) {
  return route(async () => {
    await requireSession();
    const target = new URL(request.url).searchParams.get("target") ?? undefined;
    return { endpoints: await listEndpoints(target) };
  });
}
