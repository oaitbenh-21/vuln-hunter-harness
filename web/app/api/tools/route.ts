import { requireSession } from "@/lib/api/auth";
import { route } from "@/lib/api/response";
import { listTools } from "@/lib/engine/tools";

export const dynamic = "force-dynamic";

export async function GET(request: Request) {
  return route(async () => {
    await requireSession();
    const refresh = new URL(request.url).searchParams.get("refresh") === "1";
    return { tools: await listTools(refresh) };
  });
}
