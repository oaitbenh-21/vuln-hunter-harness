import { randomBytes, scryptSync, timingSafeEqual } from "node:crypto";

const N = 16384;
const R = 8;
const P = 1;
const KEYLEN = 64;

export interface PasswordRecord {
  salt: string;
  hash: string;
  n: number;
  r: number;
  p: number;
}

export function hashPassword(password: string): PasswordRecord {
  const salt = randomBytes(16).toString("hex");
  const hash = scryptSync(password, salt, KEYLEN, { N, r: R, p: P }).toString("hex");
  return { salt, hash, n: N, r: R, p: P };
}

export function verifyPassword(password: string, record: PasswordRecord): boolean {
  try {
    const expected = Buffer.from(record.hash, "hex");
    const actual = scryptSync(password, record.salt, expected.length, {
      N: record.n || N,
      r: record.r || R,
      p: record.p || P,
    });
    return actual.length === expected.length && timingSafeEqual(actual, expected);
  } catch {
    return false;
  }
}

export function randomSecret(): string {
  return randomBytes(32).toString("hex");
}
