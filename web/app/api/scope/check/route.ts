import { z } from "zod";
import { requireMutation } from "@/lib/api/auth";
import { route } from "@/lib/api/response";
import { runEngine, parseJsonOutput } from "@/lib/engine/exec";

export const dynamic = "force-dynamic";

const bodySchema = z.object({
  target: z.string().trim().min(2).max(64),
  url: z.string().trim().url().max(2048),
});

export async function POST(request: Request) {
  return route(async () => {
    await requireMutation(request);
    const input = bodySchema.parse(await request.json());
    const result = await runEngine({ kind: "scopeCheck", target: input.target, url: input.url });
    const parsed = parseJsonOutput<Record<string, unknown>>(result);
    return {
      allowed: Boolean(parsed?.allowed ?? parsed?.in_scope),
      reason: String(parsed?.reason ?? ""),
      result: parsed,
      exitCode: result.exitCode,
    };
  });
}
