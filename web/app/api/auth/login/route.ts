import { isSetupComplete, verifyOperator } from "@/lib/auth/store";
import { readSession, setSession } from "@/lib/auth/session";
import { loginSchema } from "@/lib/schemas";
import { fail, ok } from "@/lib/api/response";
import { clientKey, rateLimit } from "@/lib/api/rate-limit";

export const dynamic = "force-dynamic";

export async function POST(request: Request) {
  const limit = rateLimit(clientKey(request, "login"), 10, 60_000);
  if (!limit.allowed) return fail("rate_limited", "Too many attempts. Try again shortly.", 429);
  if (!(await isSetupComplete())) return fail("setup_required", "Complete setup first", 409);

  let body: unknown;
  try {
    body = await request.json();
  } catch {
    return fail("invalid_json", "Invalid JSON body", 400);
  }
  const parsed = loginSchema.safeParse(body);
  if (!parsed.success) return fail("validation_error", "Password is required", 422);
  if (!(await verifyOperator(parsed.data.password))) {
    return fail("invalid_credentials", "Incorrect password", 401);
  }

  await setSession(true);
  const session = await readSession();
  return ok({ ok: true, csrf: session?.csrf ?? null });
}
