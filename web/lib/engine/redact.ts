const PATTERNS: Array<[RegExp, string]> = [
  [/(authorization:\s*(?:bearer|basic|token)\s+)([A-Za-z0-9._~+/=-]{8,})/gi, "$1<redacted>"],
  [/(cookie:\s*)([^\n]+)/gi, "$1<redacted>"],
  [/(set-cookie:\s*)([^\n]+)/gi, "$1<redacted>"],
  [/(x-api-key:\s*)([^\s]+)/gi, "$1<redacted>"],
  [/((?:password|passwd|secret|api[_-]?key|token|authorization)"\s*:\s*")([^"]{4,})(")/gi, "$1<redacted>$3"],
  [/([?&](?:password|passwd|secret|api[_-]?key|token|access_token|id_token)=)([^&\s]{4,})/gi, "$1<redacted>"],
];

export function redact(input: string): string {
  let out = input ?? "";
  for (const [pattern, replacement] of PATTERNS) {
    out = out.replace(pattern, replacement);
  }
  return out;
}

const SECRET_KEYS =
  /^(authorization|cookie|set-cookie|x-api-key|password|passwd|secret|api[-_]?key|token|access_token|id_token|session)$/i;

export function redactObject<T>(value: T): T {
  if (typeof value === "string") return redact(value) as unknown as T;
  if (Array.isArray(value)) return value.map((v) => redactObject(v)) as unknown as T;
  if (value && typeof value === "object") {
    const out: Record<string, unknown> = {};
    for (const [k, v] of Object.entries(value as Record<string, unknown>)) {
      if (SECRET_KEYS.test(k) && typeof v === "string") {
        out[k] = "<redacted>";
      } else {
        out[k] = redactObject(v);
      }
    }
    return out as T;
  }
  return value;
}
