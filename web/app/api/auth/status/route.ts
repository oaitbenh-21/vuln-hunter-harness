import { readSession } from "@/lib/auth/session";
import { isSetupComplete } from "@/lib/auth/store";
import { ok } from "@/lib/api/response";

export const dynamic = "force-dynamic";

export async function GET() {
  const [setupComplete, session] = await Promise.all([isSetupComplete(), readSession()]);
  return ok({
    setupRequired: !setupComplete,
    authenticated: Boolean(session),
    csrf: session?.csrf ?? null,
  });
}
