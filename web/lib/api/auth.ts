import "server-only";
import { readSession, type Session } from "@/lib/auth/session";
import { isSetupComplete } from "@/lib/auth/store";
import { ApiError } from "./response";
import { clientKey, rateLimit } from "./rate-limit";

export async function requireSession(): Promise<Session> {
  const session = await readSession();
  if (!session) throw new ApiError("unauthenticated", "Sign in to continue", 401);
  return session;
}

function sameOrigin(request: Request): boolean {
  const origin = request.headers.get("origin");
  if (!origin) return true;
  try {
    const originHost = new URL(origin).host;
    const host = request.headers.get("host") ?? "";
    return originHost === host;
  } catch {
    return false;
  }
}

export async function requireMutation(request: Request): Promise<Session> {
  const session = await requireSession();
  if (!sameOrigin(request)) throw new ApiError("invalid_origin", "Cross-origin request blocked", 403);
  const header = request.headers.get("x-vh-csrf") ?? "";
  if (!header || header !== session.csrf) {
    throw new ApiError("invalid_csrf", "Missing or invalid CSRF token", 403);
  }
  const limit = rateLimit(clientKey(request, "mutate"), 60, 60_000);
  if (!limit.allowed) throw new ApiError("rate_limited", "Too many requests", 429);
  return session;
}

export async function setupRequired(): Promise<boolean> {
  return !(await isSetupComplete());
}
