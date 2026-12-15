import { setSession } from "@/lib/auth/session";
import { ok } from "@/lib/api/response";

export const dynamic = "force-dynamic";

export async function POST() {
  await setSession(false);
  return ok({ ok: true });
}
