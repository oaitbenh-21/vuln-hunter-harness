import 'server-only';
import { createHmac, randomBytes, scrypt, timingSafeEqual } from 'node:crypto';
import path from 'node:path';
import { access, mkdir, readFile, writeFile } from 'node:fs/promises';
import { z } from 'zod';
import { CONFIG_DIR, WEB_AUTH } from '@/lib/engine/root';

function derive(password: string, salt: string | Buffer) {
  return new Promise<Buffer>((resolve, reject) => {
    scrypt(password, salt, 64, (error, value) => error ? reject(error) : resolve(value));
  });
}
const key = z.string().regex(/^[a-f0-9]{64}$/);
const credentials = z.object({
  version: z.literal(1), sessionSecret: key,
  password: z.object({ salt: z.string().regex(/^[a-f0-9]{32}$/), hash: z.string().regex(/^[a-f0-9]{128}$/),
    n: z.literal(16384), r: z.literal(8), p: z.literal(1) }),
});

export async function isSetupComplete() {
  try {
    await access(WEB_AUTH);
    return true;
  } catch (error) {
    if ((error as NodeJS.ErrnoException).code === 'ENOENT') return false;
    throw error;
  }
}

export async function createOperator(password: string) {
  const salt = randomBytes(16).toString('hex');
  const hash = (await derive(password, salt)).toString('hex');
  const secret = randomBytes(32).toString('hex');
  await mkdir(CONFIG_DIR, { recursive: true });
  const now = new Date().toISOString();
  await writeFile(WEB_AUTH, JSON.stringify({ version: 1, createdAt: now, updatedAt: now,
    password: { salt, hash, n: 16384, r: 8, p: 1 }, sessionSecret: secret }), { flag: 'wx', mode: 0o600 });
}

async function readCredentials() {
  return credentials.parse(JSON.parse(await readFile(WEB_AUTH, 'utf8')));
}

export async function verifyOperator(password: string) {
  const { password: { salt, hash } } = await readCredentials();
  const expected = Buffer.from(hash, 'hex');
  // Version one stores a hex salt without specifying its input encoding.
  const text = timingSafeEqual(await derive(password, salt), expected);
  const bytes = timingSafeEqual(await derive(password, Buffer.from(salt, 'hex')), expected);
  return text || bytes;
}

export async function sessionKey() {
  // Bind version-one credentials to a private key outside version control.
  const { sessionSecret } = await readCredentials();
  const file = path.join(CONFIG_DIR, 'web-session.key');
  try {
    await access(file);
  } catch (error) {
    if ((error as NodeJS.ErrnoException).code !== 'ENOENT') throw error;
    try {
      await writeFile(file, randomBytes(32), { flag: 'wx', mode: 0o600 });
    } catch (creationError) {
      if ((creationError as NodeJS.ErrnoException).code !== 'EEXIST') throw creationError;
    }
  }
  const localKey = await readFile(file);
  if (localKey.length !== 32) throw new Error('Invalid local session key');
  return createHmac('sha256', localKey).update(sessionSecret).digest('hex');
}
