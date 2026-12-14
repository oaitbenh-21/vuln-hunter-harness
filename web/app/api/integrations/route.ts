import { requireSession } from "@/lib/api/auth";
import { route } from "@/lib/api/response";
import { listIntegrations } from "@/lib/engine/integrations";

export const dynamic = "force-dynamic";

export async function GET() {
  return route(async () => {
    await requireSession();
    return { integrations: await listIntegrations() };
  });
}
