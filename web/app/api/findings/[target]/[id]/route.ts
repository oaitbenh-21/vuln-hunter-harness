import { requireMutation, requireSession } from "@/lib/api/auth";
import { ApiError, route } from "@/lib/api/response";
import { getFinding, updateFinding } from "@/lib/engine/findings";
import { recordActivity } from "@/lib/engine/activity";
import { findingPatchSchema } from "@/lib/schemas";

export const dynamic = "force-dynamic";

type Params = { params: Promise<{ target: string; id: string }> };

export async function GET(_request: Request, { params }: Params) {
  return route(async () => {
    await requireSession();
    const { target, id } = await params;
    const finding = await getFinding(target, id);
    if (!finding) throw new ApiError("not_found", "Finding not found", 404);
    return { finding };
  });
}

export async function PATCH(request: Request, { params }: Params) {
  return route(async () => {
    const session = await requireMutation(request);
    const { target, id } = await params;
    const patch = findingPatchSchema.parse(await request.json());
    const finding = await updateFinding(target, id, patch, session.payload.sub);
    await recordActivity({
      actor: "operator",
      action: "finding.update",
      target,
      result: "ok",
      metadata: { findingId: finding.id, status: finding.status, severity: finding.severity },
    });
    return { finding };
  });
}
