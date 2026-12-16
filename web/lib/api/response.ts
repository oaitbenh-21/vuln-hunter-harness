import { NextResponse } from "next/server";
import { ZodError } from "zod";

export class ApiError extends Error {
  constructor(
    public readonly code: string,
    message: string,
    public readonly status = 400,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

export function ok<T>(data: T, init?: ResponseInit): NextResponse<T> {
  return NextResponse.json(data, {
    ...init,
    headers: { "Cache-Control": "no-store", ...(init?.headers ?? {}) },
  });
}

export function fail(code: string, message: string, status = 400): NextResponse {
  return NextResponse.json({ error: { code, message } }, { status, headers: { "Cache-Control": "no-store" } });
}

export function fromError(error: unknown): NextResponse {
  if (error instanceof ApiError) return fail(error.code, error.message, error.status);
  if (error instanceof ZodError) {
    const first = error.issues[0];
    return fail("validation_error", first?.message ?? "Invalid request", 422);
  }
  const message = error instanceof Error ? error.message : "Unexpected error";
  if (/Invalid identifier|escapes the project root/.test(message)) {
    return fail("invalid_identifier", "Invalid identifier", 400);
  }
  if (/Unknown agent|Invalid agent name|Agent prompt/i.test(message)) return fail("invalid_agent", message, 400);
  if (/claude\.sh is missing|opencode binary not found|claude binary not found|Invalid model/i.test(message)) {
    return /Invalid model/i.test(message) ? fail("invalid_model", message, 400) : fail("llm_unavailable", message, 503);
  }
  if (/not found/i.test(message)) return fail("not_found", message, 404);
  if (/already exists/i.test(message)) return fail("conflict", message, 409);
  if (/not authorized/i.test(message)) return fail("unauthorized_program", message, 403);
  return fail("internal_error", message, 500);
}

export async function route<T>(handler: () => Promise<T>): Promise<NextResponse> {
  try {
    return ok(await handler());
  } catch (error) {
    return fromError(error);
  }
}
