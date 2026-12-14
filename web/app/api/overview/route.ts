import { requireSession } from "@/lib/api/auth";
import { route } from "@/lib/api/response";
import { getOverview } from "@/lib/engine/overview";

export const dynamic = "force-dynamic";

export async function GET() {
  return route(async () => {
    await requireSession();
    return getOverview();
  });
}
