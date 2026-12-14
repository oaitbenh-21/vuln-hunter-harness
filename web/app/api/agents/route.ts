import { requireSession } from "@/lib/api/auth";
import { route } from "@/lib/api/response";
import { listAgents, listCommands } from "@/lib/engine/agents";

export const dynamic = "force-dynamic";

export async function GET() {
  return route(async () => {
    await requireSession();
    return { agents: await listAgents(), commands: await listCommands() };
  });
}
