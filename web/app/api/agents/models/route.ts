import { requireSession } from "@/lib/api/auth";
import { route } from "@/lib/api/response";
import { listRuntimeModels, resolveRuntime } from "@/lib/engine/agent-runner";
import { defaultModelForRuntime, getRuntimeDefaults } from "@/lib/engine/settings";

export const dynamic = "force-dynamic";

/**
 * Model catalogue for the dashboard model picker.
 * GET /api/agents/models?runtime=opencode|claude
 * (runtime omitted -> the configured default runtime)
 */
export async function GET(request: Request) {
  return route(async () => {
    await requireSession();
    const defaults = await getRuntimeDefaults();
    const runtime = resolveRuntime(new URL(request.url).searchParams.get("runtime") ?? undefined, defaults.runtime);
    const current = defaultModelForRuntime(runtime, defaults);
    const result = await listRuntimeModels(runtime, current);
    return { ...result, defaultRuntime: defaults.runtime };
  });
}
