import { requireMutation, requireSession } from "@/lib/api/auth";
import { ApiError, route } from "@/lib/api/response";
import { deleteAssessment, getAssessment } from "@/lib/engine/assessments";

export const dynamic = "force-dynamic";

type Params = { params: Promise<{ id: string }> };

export async function GET(_request: Request, { params }: Params) {
  return route(async () => {
    await requireSession();
    const { id } = await params;
    const assessment = await getAssessment(id);
    if (!assessment) throw new ApiError("not_found", "Assessment not found", 404);
    return { assessment };
  });
}

export async function DELETE(request: Request, { params }: Params) {
  return route(async () => {
    await requireMutation(request);
    const { id } = await params;
    await deleteAssessment(id);
    return { ok: true };
  });
}
