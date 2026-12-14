"use client";

import { useState } from "react";
import Link from "next/link";
import { useQueryClient } from "@tanstack/react-query";
import { apiMutate, ApiClientError } from "@/lib/client/api";
import { usePrograms } from "@/hooks/use-api";
import {
  Badge,
  EmptyState,
  ErrorState,
  Field,
  PageHeader,
  Panel,
  Spinner,
  Timestamp,
} from "@/components/ui";
import type { Program } from "@/types";

function splitLines(value: string): string[] {
  return value
    .split("\n")
    .map((line) => line.trim())
    .filter(Boolean);
}

export default function ProgramsPage() {
  const { data: programs, error, isLoading, refetch } = usePrograms();
  const qc = useQueryClient();
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [formError, setFormError] = useState("");
  const [form, setForm] = useState({
    slug: "",
    name: "",
    platform: "private",
    description: "",
    authorized: false,
    authorizationReference: "",
    inScope: "",
    outOfScope: "",
    rps: 5,
    concurrency: 3,
    maxRequestsPerMinute: 120,
  });

  async function create(event: React.FormEvent) {
    event.preventDefault();
    setFormError("");
    setBusy(true);
    try {
      const inScope = splitLines(form.inScope);
      if (inScope.length === 0) throw new Error("Add at least one in-scope asset.");
      await apiMutate<{ program: Program }>("/api/programs", "POST", {
        slug: form.slug,
        name: form.name,
        platform: form.platform,
        description: form.description,
        authorized: form.authorized,
        authorizationReference: form.authorizationReference,
        inScope,
        outOfScope: splitLines(form.outOfScope),
        rps: form.rps,
        concurrency: form.concurrency,
        maxRequestsPerMinute: form.maxRequestsPerMinute,
      });
      await qc.invalidateQueries({ queryKey: ["programs"] });
      await qc.invalidateQueries({ queryKey: ["overview"] });
      setOpen(false);
      setForm({ ...form, slug: "", name: "", description: "", inScope: "", outOfScope: "", authorizationReference: "" });
    } catch (err) {
      setFormError(err instanceof ApiClientError ? err.message : err instanceof Error ? err.message : "Could not create program");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Programs"
        description="Each program is a directory under programs/ with a written scope. The engine refuses to send traffic unless the program is marked authorized."
        actions={
          <button type="button" className="btn btn-primary" onClick={() => setOpen((v) => !v)}>
            {open ? "Close form" : "New program"}
          </button>
        }
      />

      {open ? (
        <Panel title="New program">
          <form onSubmit={create} className="grid gap-4 md:grid-cols-2">
            <Field label="Identifier" htmlFor="slug" hint="Lowercase, used as the directory and engine target.">
              <input
                id="slug"
                className="field"
                value={form.slug}
                onChange={(e) => setForm({ ...form, slug: e.target.value.toLowerCase() })}
                placeholder="acme"
                required
                minLength={2}
                maxLength={64}
              />
            </Field>
            <Field label="Name" htmlFor="name">
              <input
                id="name"
                className="field"
                value={form.name}
                onChange={(e) => setForm({ ...form, name: e.target.value })}
                placeholder="Acme public bug bounty"
                required
                minLength={2}
              />
            </Field>
            <Field label="Platform" htmlFor="platform" hint="HackerOne, Bugcrowd, private engagement, or a label of your own.">
              <input
                id="platform"
                className="field"
                value={form.platform}
                onChange={(e) => setForm({ ...form, platform: e.target.value })}
              />
            </Field>
            <Field label="Authorization reference" htmlFor="authRef" hint="Program URL or engagement identifier.">
              <input
                id="authRef"
                className="field"
                value={form.authorizationReference}
                onChange={(e) => setForm({ ...form, authorizationReference: e.target.value })}
                placeholder="https://hackerone.com/acme"
              />
            </Field>
            <div className="md:col-span-2">
              <Field label="Description" htmlFor="description">
                <textarea
                  id="description"
                  className="field min-h-20"
                  value={form.description}
                  onChange={(e) => setForm({ ...form, description: e.target.value })}
                  maxLength={4000}
                />
              </Field>
            </div>
            <Field label="In scope" htmlFor="inScope" hint="One host, wildcard or URL per line.">
              <textarea
                id="inScope"
                className="field min-h-32 font-mono text-sm"
                value={form.inScope}
                onChange={(e) => setForm({ ...form, inScope: e.target.value })}
                placeholder={"*.acme.test\napi.acme.test\nhttps://app.acme.test"}
                required
              />
            </Field>
            <Field label="Out of scope" htmlFor="outOfScope" hint="Exclusions win over inclusions.">
              <textarea
                id="outOfScope"
                className="field min-h-32 font-mono text-sm"
                value={form.outOfScope}
                onChange={(e) => setForm({ ...form, outOfScope: e.target.value })}
                placeholder={"billing.acme.test\n*.internal.acme.test"}
              />
            </Field>
            <div className="grid grid-cols-3 gap-3 md:col-span-2">
              <Field label="Requests per second">
                <input
                  type="number"
                  className="field"
                  min={0.1}
                  max={100}
                  step={0.1}
                  value={form.rps}
                  onChange={(e) => setForm({ ...form, rps: Number(e.target.value) })}
                />
              </Field>
              <Field label="Concurrency">
                <input
                  type="number"
                  className="field"
                  min={1}
                  max={50}
                  value={form.concurrency}
                  onChange={(e) => setForm({ ...form, concurrency: Number(e.target.value) })}
                />
              </Field>
              <Field label="Max per minute">
                <input
                  type="number"
                  className="field"
                  min={1}
                  max={10000}
                  value={form.maxRequestsPerMinute}
                  onChange={(e) => setForm({ ...form, maxRequestsPerMinute: Number(e.target.value) })}
                />
              </Field>
            </div>
            <label className="flex items-start gap-2 text-sm text-muted md:col-span-2">
              <input
                type="checkbox"
                className="mt-1 h-4 w-4 accent-[var(--accent)]"
                checked={form.authorized}
                onChange={(e) => setForm({ ...form, authorized: e.target.checked })}
              />
              <span>
                I have written permission to test every in-scope asset under these rules. Marking this authorized unlocks
                engine traffic.
              </span>
            </label>
            {formError ? <div className="md:col-span-2"><ErrorState message={formError} /></div> : null}
            <div className="md:col-span-2">
              <button type="submit" className="btn btn-primary" disabled={busy}>
                {busy ? "Creating…" : "Create program"}
              </button>
            </div>
          </form>
        </Panel>
      ) : null}

      {isLoading ? <Spinner label="Reading programs" /> : null}
      {error ? <ErrorState message={error.message} onRetry={() => void refetch()} /> : null}

      {programs && programs.length === 0 ? (
        <EmptyState
          title="No programs yet"
          description="Create a program to define scope, authorization and rate limits before any traffic is sent."
        />
      ) : null}

      {programs && programs.length > 0 ? (
        <div className="grid gap-4 md:grid-cols-2">
          {programs.map((program) => (
            <Panel key={program.slug} className="flex flex-col">
              <div className="flex items-start justify-between gap-3">
                <div className="min-w-0">
                  <Link href={`/programs/${program.slug}`} className="text-base font-semibold hover:underline">
                    {program.name}
                  </Link>
                  <p className="font-mono text-xs text-dim">
                    {program.slug} · {program.platform}
                  </p>
                </div>
                <Badge tone={program.authorized ? "ok" : "warn"}>
                  {program.authorized ? "authorized" : "not authorized"}
                </Badge>
              </div>
              <p className="mt-3 line-clamp-2 text-sm text-muted">
                {program.description || "No description."}
              </p>
              <div className="mt-4 flex flex-wrap gap-2 text-xs">
                <span className="tag">{program.inScope.length} in scope</span>
                <span className="tag">{program.outOfScope.length} excluded</span>
                <span className="tag">{program.rps} rps</span>
                <span className="tag">{program.assessmentCount ?? 0} assessments</span>
                <span className="tag">{program.findingCount ?? 0} findings</span>
              </div>
              <div className="mt-4 flex items-center justify-between border-t border-border pt-3 text-xs text-dim">
                <span className="capitalize">{program.status}</span>
                <span>
                  updated <Timestamp value={program.updatedAt} />
                </span>
              </div>
            </Panel>
          ))}
        </div>
      ) : null}
    </div>
  );
}
