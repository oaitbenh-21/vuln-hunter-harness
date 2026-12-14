"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { apiMutate, ApiClientError } from "@/lib/client/api";
import { useAuth } from "@/components/providers";
import { ErrorState, Field } from "@/components/ui";

export default function SetupPage() {
  const router = useRouter();
  const auth = useAuth();
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (auth.ready && !auth.setupRequired) router.replace("/login");
  }, [auth.ready, auth.setupRequired, router]);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setError("");
    if (password.length < 12) {
      setError("Use at least 12 characters.");
      return;
    }
    if (password !== confirm) {
      setError("Passwords do not match.");
      return;
    }
    setBusy(true);
    try {
      await apiMutate<{ ok: boolean }>("/api/auth/setup", "POST", { password, confirm });
      await auth.refresh();
      router.push("/");
      router.refresh();
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : "Setup failed");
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
      <h1 className="text-xl font-semibold">First-time setup</h1>
      <p className="mt-1 text-sm text-muted">
        Create the operator password. It is stored as a scrypt hash in{" "}
        <span className="font-mono text-xs">config/web-auth.json</span> with owner-only permissions.
      </p>

      <form onSubmit={submit} className="mt-5 flex flex-col gap-4">
        <Field label="Operator password" htmlFor="password" hint="Minimum 12 characters.">
          <input
            id="password"
            type="password"
            autoComplete="new-password"
            className="field"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            required
            autoFocus
          />
        </Field>
        <Field label="Confirm password" htmlFor="confirm">
          <input
            id="confirm"
            type="password"
            autoComplete="new-password"
            className="field"
            value={confirm}
            onChange={(e) => setConfirm(e.target.value)}
            required
          />
        </Field>
        {error ? <ErrorState message={error} /> : null}
        <button type="submit" className="btn btn-primary" disabled={busy}>
          {busy ? "Creating credentials…" : "Create account"}
        </button>
      </form>
    </div>
  );
}
