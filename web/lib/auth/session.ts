import 'server-only';
import { cookies } from 'next/headers';
import { createHmac, randomBytes, timingSafeEqual } from 'node:crypto';
import { isSetupComplete, sessionKey } from './store';

export interface Session { payload: { sub: 'admin' }; csrf: string }
const lifetime = 8 * 3600;
const name = 'vh_session';
const sign = (key: string, value: string) => createHmac('sha256', key).update(value).digest('hex');

export async function setSession(active: boolean) {
  const id = `${Date.now() + lifetime * 1000}.${randomBytes(32).toString('hex')}`;
  const token = active ? `${id}.${sign(await sessionKey(), id)}` : '';
  (await cookies()).set(name, token, {
    httpOnly: true, secure: process.env.NODE_ENV === 'production', sameSite: 'strict',
    path: '/', maxAge: active ? lifetime : 0,
  });
}

export async function readSession(): Promise<Session | null> {
  const token = (await cookies()).get(name)?.value;
  if (!token || !/^\d{13}\.[a-f0-9]{64}\.[a-f0-9]{64}$/.test(token)) return null;
  const [expires, nonce, signature] = token.split('.');
  if (!signature || Number(expires) <= Date.now() || !(await isSetupComplete())) return null;
  const key = await sessionKey();
  if (!timingSafeEqual(Buffer.from(signature), Buffer.from(sign(key, `${expires}.${nonce}`)))) return null;
  return { payload: { sub: 'admin' }, csrf: sign(key, `csrf:${token}`) };
}
