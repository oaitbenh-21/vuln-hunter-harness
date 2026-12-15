import { createOperator, isSetupComplete } from "@/lib/auth/store";
import { readSession, setSession } from "@/lib/auth/session";
import { setupSchema } from "@/lib/schemas";
import { fail, ok } from "@/lib/api/response";
import { clientKey, rateLimit } from "@/lib/api/rate-limit";

export const dynamic = "force-dynamic";

export async function POST(request: Request) {
  const limit = rateLimit(clientKey(request, "setup"), 5, 60_000);
  if (!limit.allowed) return fail("rate_limited", "Too many attempts", 429);
  if (await isSetupComplete()) return fail("conflict", "Setup has already been completed", 409);

  let body: unknown;
  try {
    body = await request.json();
  } catch {
    return fail("invalid_json", "Invalid JSON body", 400);
  }
  const parsed = setupSchema.safeParse(body);
  if (!parsed.success) {
    return fail("validation_error", parsed.error.issues[0]?.message ?? "Invalid input", 422);
  }

  try {
    await createOperator(parsed.data.password);
    await setSession(true);
    const session = await readSession();
    return ok({ ok: true, csrf: session?.csrf ?? null });
  } catch (error) {
    const message = error instanceof Error ? error.message : "Setup failed";
    return fail("setup_failed", message, 400);
  }
}
