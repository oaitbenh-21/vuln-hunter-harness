"use client";

import { useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { apiMutate, ApiClientError } from "@/lib/client/api";
import { useWordlists } from "@/hooks/use-api";
import { Badge, EmptyState, ErrorState, Field, PageHeader, Panel, Spinner, Timestamp } from "@/components/ui";

export default function WordlistsPage() {
  const { data, error, isLoading, refetch } = useWordlists();
  const qc = useQueryClient();
  const [open, setOpen] = useState(false);
  const [name, setName] = useState("");
  const [content, setContent] = useState("");
  const [busy, setBusy] = useState(false);
  const [formError, setFormError] = useState("");

  async function save(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    setFormError("");
    try {
      await apiMutate("/api/wordlists", "POST", { name, content });
      await qc.invalidateQueries({ queryKey: ["wordlists"] });
      setOpen(false);
      setName("");
      setContent("");
    } catch (err) {
      setFormError(err instanceof ApiClientError ? err.message : "Upload failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Wordlists"
        description="Wordlists available to content discovery. Files live in wordlists/ and are referenced by name, never by arbitrary path."
        actions={
          <button type="button" className="btn btn-primary" onClick={() => setOpen((v) => !v)}>
            {open ? "Close form" : "Add wordlist"}
          </button>
        }
      />

      {open ? (
        <Panel title="Add or replace wordlist">
          <form onSubmit={save} className="flex flex-col gap-4">
            <Field label="File name" htmlFor="wl-name" hint="Must end in .txt; only letters, numbers, dots, dashes and underscores.">
              <input
                id="wl-name"
                className="field font-mono text-sm"
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="custom-dirs.txt"
                required
              />
            </Field>
            <Field label="Entries" htmlFor="wl-content" hint="One entry per line. Comments starting with # are ignored when counting.">
              <textarea
                id="wl-content"
                className="field min-h-48 font-mono text-sm"
                value={content}
                onChange={(e) => setContent(e.target.value)}
                required
              />
            </Field>
            {formError ? <ErrorState message={formError} /> : null}
            <button type="submit" className="btn btn-primary w-fit" disabled={busy}>
              {busy ? "Saving…" : "Save wordlist"}
            </button>
          </form>
        </Panel>
      ) : null}

      {isLoading ? <Spinner label="Reading wordlists" /> : null}
      {error ? <ErrorState message={error.message} onRetry={() => void refetch()} /> : null}

      {data && data.length === 0 ? (
        <EmptyState title="No wordlists" description="Add a .txt wordlist to use it with content discovery." />
      ) : null}

      {data && data.length > 0 ? (
        <Panel bodyClassName="p-0">
          <div className="overflow-x-auto">
            <table className="table">
              <thead>
                <tr>
                  <th>Name</th>
                  <th>Category</th>
                  <th>Entries</th>
                  <th>Size</th>
                  <th>Updated</th>
                </tr>
              </thead>
              <tbody>
                {data.map((wordlist) => (
                  <tr key={wordlist.name}>
                    <td className="font-mono text-xs">{wordlist.name}</td>
                    <td><Badge tone="neutral">{wordlist.category}</Badge></td>
                    <td className="font-mono text-xs">{wordlist.entries}</td>
                    <td className="font-mono text-xs text-muted">{Math.round(wordlist.sizeBytes / 1024)} KB</td>
                    <td><Timestamp value={wordlist.updatedAt} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Panel>
      ) : null}
    </div>
  );
}
