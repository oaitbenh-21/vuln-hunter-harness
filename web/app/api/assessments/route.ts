import { requireMutation, requireSession } from "@/lib/api/auth";
import { route } from "@/lib/api/response";
import { createAssessment, listAssessments } from "@/lib/engine/assessments";
import { assessmentCreateSchema } from "@/lib/schemas";

export const dynamic = "force-dynamic";

export async function GET() {
  return route(async () => {
    await requireSession();
    return { assessments: await listAssessments() };
  });
}

export async function POST(request: Request) {
  return route(async () => {
    await requireMutation(request);
    const input = assessmentCreateSchema.parse(await request.json());
    return { assessment: await createAssessment(input) };
  });
}
