import { requireSession } from "@/lib/api/auth";
import { route } from "@/lib/api/response";
import { getEngineStatus } from "@/lib/engine/status";

export const dynamic = "force-dynamic";

export async function GET() {
  return route(async () => {
    await requireSession();
    return { status: await getEngineStatus() };
  });
}
