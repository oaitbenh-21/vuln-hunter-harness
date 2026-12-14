import { requireSession } from "@/lib/api/auth";
import { ApiError, route } from "@/lib/api/response";
import { getReport } from "@/lib/engine/reports";

export const dynamic = "force-dynamic";

type Params = { params: Promise<{ target: string; name: string }> };

export async function GET(_request: Request, { params }: Params) {
  return route(async () => {
    await requireSession();
    const { target, name } = await params;
    const report = await getReport(target, decodeURIComponent(name));
    if (!report) throw new ApiError("not_found", "Report not found", 404);
    return report;
  });
}
