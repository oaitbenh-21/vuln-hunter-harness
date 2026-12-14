"use client";

import { Suspense, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { apiMutate, ApiClientError } from "@/lib/client/api";
import { useAuth } from "@/components/providers";
import { ErrorState, Field } from "@/components/ui";

function LoginForm() {
  const router = useRouter();
  const params = useSearchParams();
  const auth = useAuth();
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setError("");
    setBusy(true);
    try {
      await apiMutate<{ ok: boolean }>("/api/auth/login", "POST", { password });
      await auth.refresh();
      const next = params.get("next");
      router.push(next && next.startsWith("/") ? next : "/");
      router.refresh();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Could not sign in");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="fade-in">
      <div className="mb-6 flex items-center gap-2">
        <span className="grid h-8 w-8 place-items-center rounded-[var(--radius-sm)] bg-accent font-mono text-xs font-bold text-accent-ink">
          VH
        </span>
        <span className="font-semibold">VulnHunter</span>
      </div>
      <h1 className="text-xl font-semibold">Sign in</h1>
      <p className="mt-1 text-sm text-muted">
        Authorized assessments only. Every action is written to the audit log.
      </p>

      {auth.ready && auth.setupRequired ? (
        <div className="mt-5 rounded-[var(--radius-sm)] border border-warn/40 bg-[var(--warn-soft)] px-4 py-3 text-sm text-warn">
          No operator credentials exist yet.{" "}
          <Link className="link" href="/setup">
            Run first-time setup
          </Link>
          .
        </div>
      ) : null}

      <form onSubmit={submit} className="mt-5 flex flex-col gap-4">
        <Field label="Operator password" htmlFor="password">
          <input
            id="password"
            name="password"
            type="password"
            autoComplete="current-password"
            className="field"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            required
            autoFocus
          />
        </Field>
        {error ? <ErrorState message={error} /> : null}
        <button type="submit" className="btn btn-primary" disabled={busy || !password}>
          {busy ? "Signing in…" : "Sign in"}
        </button>
      </form>
    </div>
  );
}

export default function LoginPage() {
  return (
    <Suspense fallback={null}>
      <LoginForm />
    </Suspense>
  );
}
