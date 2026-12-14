import { requireMutation, setupRequired } from '@/lib/api/auth';
import { rateLimit } from '@/lib/api/rate-limit';
import { fail, ok, ApiError, fromError } from '@/lib/api/response';
import { readSession, setSession } from '@/lib/auth/session';
import { createOperator, verifyOperator } from '@/lib/auth/store';
import { recordActivity } from '@/lib/engine/activity';
import { loginSchema, setupSchema } from '@/lib/schemas';

type Context = { params: Promise<{ action: string }> };

export async function GET(_: Request, context: Context) {
  if ((await context.params).action !== 'status') return fail('not_found', 'Unknown action', 404);
  const session = await readSession();
  return ok({ authenticated: !!session, csrf: session?.csrf ?? null, setupRequired: await setupRequired() });
}

export async function POST(request: Request, context: Context) {
  const { action } = await context.params;
  if (!['setup', 'login', 'logout'].includes(action)) return fail('not_found', 'Unknown action', 404);
  const origin = request.headers.get('origin');
  if (!origin || new URL(request.url).protocol + '//' + request.headers.get('host') !== origin) {
    return fail('invalid_origin', 'Cross-origin request blocked', 403);
  }
  const audit = (result: string) => recordActivity({ actor: 'operator', action: `auth.${action}`, result });
  try {
    if (action === 'logout') {
      await requireMutation(request);
    } else {
      if (!rateLimit(`operator:${action}`, 6, 60000).allowed) return fail('rate_limited', 'Try again in a minute', 429);
      const setup = action === 'setup';
      if (setup !== await setupRequired()) return fail('setup_state', setup ? 'Already configured' : 'Complete setup first', 409);
      const body = await request.json().catch(() => null);
      const input = (setup ? setupSchema : loginSchema).safeParse(body);
      if (!input.success) return fromError(input.error);
      if (setup) await createOperator(input.data.password);
      else if (!(await verifyOperator(input.data.password))) {
        await audit('denied');
        return fail('invalid_login', 'Incorrect operator password', 401);
      }
    }
    await audit('success');
    await setSession(action !== 'logout');
    return ok({ ok: true });
  } catch (error) {
    return error instanceof ApiError ? fromError(error) : fail('auth_error', 'Could not complete authentication', 500);
  }
}
