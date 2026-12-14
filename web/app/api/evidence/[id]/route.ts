import { requireSession } from "@/lib/api/auth";
import { ApiError, route } from "@/lib/api/response";
import { getEvidence } from "@/lib/engine/evidence";

export const dynamic = "force-dynamic";

type Params = { params: Promise<{ id: string }> };

export async function GET(request: Request, { params }: Params) {
  return route(async () => {
    await requireSession();
    const { id } = await params;
    const target = new URL(request.url).searchParams.get("target") ?? "";
    if (!target) throw new ApiError("validation_error", "target is required", 422);
    const detail = await getEvidence(target, decodeURIComponent(id));
    if (!detail) throw new ApiError("not_found", "Evidence not found", 404);
    return detail;
  });
}
