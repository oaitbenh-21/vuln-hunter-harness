"use client";

import { Suspense, useState } from "react";
import Link from "next/link";
import { ArrowRight } from 'lucide-react';
import { PasswordField } from '@/components/password-field';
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
      router.push(next && /^\/[a-zA-Z0-9_-][a-zA-Z0-9_/-]*$/.test(next) ? next : "/");
      router.refresh();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Could not sign in");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div>
      <h1>Operator sign in</h1>
      <p className="mt-1 text-sm text-muted">
        Enter your password to access the control panel.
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
          <PasswordField
            id="password"
            placeholder="Enter password"
            name="password"
            type="password"
            autoComplete="current-password"
            className="field"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            required
          />
        </Field>
        {error ? <ErrorState message={error} /> : null}
        <button type="submit" className="btn btn-primary" disabled={busy || !password}>
          {busy ? "Signing in…" : <>Sign in <ArrowRight size={17} aria-hidden/></>}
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
