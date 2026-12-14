import { requireMutation, requireSession } from "@/lib/api/auth";
import { route } from "@/lib/api/response";
import { createProgram } from "@/lib/engine/programs";
import { getProgramsWithCounts } from "@/lib/engine/overview";
import { recordActivity } from "@/lib/engine/activity";
import { programCreateSchema } from "@/lib/schemas";

export const dynamic = "force-dynamic";

export async function GET() {
  return route(async () => {
    await requireSession();
    return { programs: await getProgramsWithCounts() };
  });
}

export async function POST(request: Request) {
  return route(async () => {
    await requireMutation(request);
    const input = programCreateSchema.parse(await request.json());
    const program = await createProgram(input);
    await recordActivity({
      actor: "operator",
      action: "program.create",
      target: program.slug,
      result: "ok",
      metadata: { authorized: program.authorized, inScope: program.inScope.length },
    });
    return { program };
  });
}
