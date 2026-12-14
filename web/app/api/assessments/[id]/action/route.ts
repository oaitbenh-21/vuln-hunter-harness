import { requireMutation } from "@/lib/api/auth";
import { ApiError, route } from "@/lib/api/response";
import { cancelAssessment, getAssessment, startAssessment } from "@/lib/engine/assessments";
import { assessmentActionSchema } from "@/lib/schemas";

export const dynamic = "force-dynamic";

type Params = { params: Promise<{ id: string }> };

export async function POST(request: Request, { params }: Params) {
  return route(async () => {
    const session = await requireMutation(request);
    const { id } = await params;
    const { action } = assessmentActionSchema.parse(await request.json());
    const assessment = await getAssessment(id);
    if (!assessment) throw new ApiError("not_found", "Assessment not found", 404);

    if (action === "cancel") {
      return { assessment: await cancelAssessment(id, session.payload.sub === "admin" ? "operator" : "user") };
    }
    if (assessment.status === "running") {
      throw new ApiError("conflict", "Assessment is already running", 409);
    }
    return { assessment: await startAssessment(id, session.payload.sub === "admin" ? "operator" : "user") };
  });
}
