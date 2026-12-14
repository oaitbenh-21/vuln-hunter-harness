import { z } from "zod";
import { requireMutation } from "@/lib/api/auth";
import { ApiError, route } from "@/lib/api/response";
import { runEngine } from "@/lib/engine/exec";
import { listReports } from "@/lib/engine/reports";
import { recordActivity } from "@/lib/engine/activity";
import { getProgram } from "@/lib/engine/programs";
import { redact } from "@/lib/engine/redact";

export const dynamic = "force-dynamic";

const bodySchema = z.object({
  target: z.string().trim().min(2).max(64),
  all: z.boolean().default(true),
  findingId: z.string().trim().max(80).optional(),
  minSeverity: z.enum(["critical", "high", "medium", "low", "informational"]).default("low"),
});

export async function POST(request: Request) {
  return route(async () => {
    await requireMutation(request);
    const input = bodySchema.parse(await request.json());
    const program = await getProgram(input.target);
    if (!program) throw new ApiError("not_found", "Program not found", 404);
    if (!program.authorized) {
      throw new ApiError("unauthorized_program", "Program is not authorized", 403);
    }
    const result = await runEngine({
      kind: "report",
      target: input.target,
      all: input.all,
      findingId: input.findingId,
      minSeverity: input.minSeverity,
    });
    await recordActivity({
      actor: "operator",
      action: "report.generate",
      target: input.target,
      result: result.exitCode === 0 ? "ok" : "error",
      metadata: { exitCode: result.exitCode },
    });
    if (result.exitCode !== 0) {
      throw new ApiError(
        "engine_error",
        redact(result.stderr.trim() || "Report generation failed"),
        502,
      );
    }
    return { reports: await listReports(input.target), output: redact(result.stdout.slice(-8000)) };
  });
}
