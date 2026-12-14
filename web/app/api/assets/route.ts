import { requireSession } from "@/lib/api/auth";
import { route } from "@/lib/api/response";
import { listAssets, getRecon, listDns } from "@/lib/engine/assets";

export const dynamic = "force-dynamic";

export async function GET(request: Request) {
  return route(async () => {
    await requireSession();
    const target = new URL(request.url).searchParams.get("target") ?? undefined;
    return {
      assets: await listAssets(target),
      recon: await getRecon(target),
      dns: await listDns(target),
    };
  });
}
