import { requireMutation, requireSession } from "@/lib/api/auth";
import { route } from "@/lib/api/response";
import { deleteProgram, getProgram, updateProgram } from "@/lib/engine/programs";
import { recordActivity } from "@/lib/engine/activity";
import { programUpdateSchema } from "@/lib/schemas";
import { ApiError } from "@/lib/api/response";

export const dynamic = "force-dynamic";

type Params = { params: Promise<{ slug: string }> };

export async function GET(_request: Request, { params }: Params) {
  return route(async () => {
    await requireSession();
    const { slug } = await params;
    const program = await getProgram(slug);
    if (!program) throw new ApiError("not_found", "Program not found", 404);
    return { program };
  });
}

export async function PATCH(request: Request, { params }: Params) {
  return route(async () => {
    await requireMutation(request);
    const { slug } = await params;
    const input = programUpdateSchema.parse(await request.json());
    const program = await updateProgram(slug, input);
    await recordActivity({
      actor: "operator",
      action: "program.update",
      target: program.slug,
      result: "ok",
      metadata: { authorized: program.authorized },
    });
    return { program };
  });
}

export async function DELETE(request: Request, { params }: Params) {
  return route(async () => {
    await requireMutation(request);
    const { slug } = await params;
    await deleteProgram(slug);
    await recordActivity({ actor: "operator", action: "program.delete", target: slug, result: "ok" });
    return { ok: true };
  });
}
