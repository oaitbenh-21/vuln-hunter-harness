"use client";

import { useEffect, useRef, useState } from "react";
import { AlertTriangle, Check, Copy, Inbox, Loader2, ShieldCheck, ShieldX } from "lucide-react";
import { cn } from "@/lib/utils";
import type { AgentTask } from "@/types";

export function PageHeader({
  title,
  description,
  actions,
}: {
  title: string;
  description?: string;
  actions?: React.ReactNode;
}) {
  return (
    <header className="flex flex-wrap items-center justify-between gap-4">
      <div className="min-w-0 flex-auto basis-80">
        <h1 className="text-2xl font-semibold">{title}</h1>
        {description ? <p className="mt-2 max-w-[70ch] text-sm text-muted">{description}</p> : null}
      </div>
      {actions ? <div className="flex flex-wrap items-center gap-2">{actions}</div> : null}
    </header>
  );
}

export function Panel({
  title,
  action,
  children,
  className,
  bodyClassName,
}: {
  title?: string;
  action?: React.ReactNode;
  children: React.ReactNode;
  className?: string;
  bodyClassName?: string;
}) {
  return (
    <section className={cn("panel min-w-0", className)}>
      {title ? (
        <div className="flex items-center justify-between gap-3 border-b border-border px-4 py-3">
          <h2 className="text-sm font-medium text-text">{title}</h2>
          {action}
        </div>
      ) : null}
      <div className={cn("p-5", bodyClassName)}>{children}</div>
    </section>
  );
}

export function Stat({
  label,
  value,
  hint,
}: {
  label: string;
  value: number | string;
  hint?: string;
}) {
  return (
    <div className="panel px-4 py-3">
      <div className="text-xs text-muted">{label}</div>
      <div className="stat-value mt-1">{value}</div>
      {hint ? <div className="mt-1 text-xs text-dim">{hint}</div> : null}
    </div>
  );
}

const TONES = {
  neutral: "border-border-strong text-muted",
  accent: "border-accent/40 text-accent bg-[var(--accent-soft)]",
  ok: "border-ok/40 text-ok bg-[var(--ok-soft)]",
  warn: "border-warn/40 text-warn bg-[var(--warn-soft)]",
  danger: "border-danger/40 text-danger bg-[var(--danger-soft)]",
  critical: "border-critical/50 text-critical bg-[var(--critical-soft)]",
  info: "border-info/40 text-info bg-[var(--info-soft)]",
} as const;

export type Tone = keyof typeof TONES;

export function Badge({ children, tone = "neutral" }: { children: React.ReactNode; tone?: Tone }) {
  return <span className={cn("badge", TONES[tone])}>{children}</span>;
}

export function Authorization({ authorized }: { authorized:boolean }) {
  const Icon = authorized ? ShieldCheck : ShieldX;
  return <Badge tone={authorized ? 'ok' : 'warn'}><Icon size={15} aria-hidden/>{authorized ? 'Authorized' : 'Not authorized'}</Badge>;
}

export function ViewerDialog({label, children, onClose}: {label:string; children:React.ReactNode; onClose:()=>void}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const dialog = ref.current;
    dialog?.showModal();
    return () => dialog?.close();
  }, []);
  return <dialog className="viewer" ref={ref} aria-label={label} onCancel={onClose} onClick={e=>{if(e.target===e.currentTarget) onClose();}}>{children}</dialog>;
}

const SEVERITY_TONE: Record<string, Tone> = {
  critical: "critical",
  high: "danger",
  medium: "warn",
  low: "info",
  informational: "neutral",
};

export function SeverityBadge({ severity }: { severity: string }) {
  return <Badge tone={SEVERITY_TONE[severity] ?? "neutral"}>{severity || "unrated"}</Badge>;
}

const FINDING_STATUS_TONE: Record<string, Tone> = {
  candidate: "info",
  needs_review: "warn",
  validated: "ok",
  rejected: "neutral",
  duplicate: "neutral",
  informational: "neutral",
};

export function FindingStatusBadge({ status }: { status: string }) {
  return <Badge tone={FINDING_STATUS_TONE[status] ?? "neutral"}>{status.replace(/_/g, " ")}</Badge>;
}

const ASSESSMENT_TONE: Record<string, Tone> = {
  draft: "neutral",
  running: "accent",
  awaiting_approval: "warn",
  completed: "ok",
  failed: "danger",
  cancelled: "neutral",
};

export function AssessmentStatusBadge({ status }: { status: string }) {
  return (
    <Badge tone={ASSESSMENT_TONE[status] ?? "neutral"}>
      {status === "running" ? <Loader2 className="h-3 w-3 animate-spin" aria-hidden /> : null}
      {status.replace(/_/g, " ")}
    </Badge>
  );
}

const TASK_MARK: Record<AgentTask["status"], { mark: string; cls: string }> = {
  done: { mark: "✓", cls: "text-ok" },
  skipped: { mark: "−", cls: "text-dim" },
  in_progress: { mark: "▶", cls: "text-info" },
  pending: { mark: "○", cls: "text-dim" },
  blocked: { mark: "⛔", cls: "text-danger" },
};

export function AgentTaskList({ tasks, compact = false }: { tasks: AgentTask[]; compact?: boolean }) {
  if (!tasks.length) return null;
  return (
    <ul className={compact ? "mt-2 flex flex-col gap-1" : "mt-3 flex flex-col gap-1.5"}>
      {tasks.map((task) => {
        const { mark, cls } = TASK_MARK[task.status] ?? TASK_MARK.pending;
        const closed = task.status === "done" || task.status === "skipped";
        return (
          <li key={task.id} className="flex items-start gap-2 text-xs leading-snug" title={task.description}>
            <span className={cn("mt-px w-3 shrink-0 text-center", cls)} aria-hidden>{mark}</span>
            <span className={cn("min-w-0", closed ? "text-dim line-through" : "text-muted")}>{task.description}</span>
          </li>
        );
      })}
    </ul>
  );
}

export function EmptyState({
  title,
  description,
  action,
}: {
  title: string;
  description: string;
  action?: React.ReactNode;
}) {
  return (
    <div className="empty">
      <Inbox size={25} strokeWidth={1.5} aria-hidden className="mb-1 text-dim"/>
      <p className="text-sm font-medium text-text">{title}</p>
      <p className="max-w-[48ch] text-[13px] text-muted">{description}</p>
      {action ? <div className="mt-2">{action}</div> : null}
    </div>
  );
}

export function ErrorState({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div role="alert" className="flex items-start gap-2 rounded-[var(--radius-sm)] border border-danger/40 bg-[var(--danger-soft)] px-4 py-3 text-sm text-danger">
      <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden />
      <div className="min-w-0">
        <p className="break-words">{message}</p>
        {onRetry ? (
          <button type="button" className="link mt-1 text-xs" onClick={onRetry}>
            Try again
          </button>
        ) : null}
      </div>
    </div>
  );
}

export function Spinner({ label = "Loading" }: { label?: string }) {
  return (
    <div role="status" className="flex items-center justify-center gap-2 px-1 py-10 text-sm text-muted">
      <Loader2 className="h-4 w-4 animate-spin text-accent" aria-hidden />
      {label}
    </div>
  );
}

export function CopyButton({ value, label = "Copy" }: { value: string; label?: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <button
      type="button"
      className="btn btn-ghost h-7 min-h-0 px-2 text-xs"
      onClick={async () => {
        try {
          await navigator.clipboard.writeText(value);
          setCopied(true);
          setTimeout(() => setCopied(false), 1500);
        } catch {
          setCopied(false);
        }
      }}
    >
      {copied ? <Check className="h-3.5 w-3.5" aria-hidden /> : <Copy className="h-3.5 w-3.5" aria-hidden />}
      {copied ? "Copied" : label}
    </button>
  );
}

export function Field({
  label,
  hint,
  htmlFor,
  children,
}: {
  label: string;
  hint?: string;
  htmlFor?: string;
  children: React.ReactNode;
}) {
  return (
    <div className="min-w-0">
      <label className="label" htmlFor={htmlFor}>
        {label}
      </label>
      {children}
      {hint ? <p className="mt-1 text-xs text-dim">{hint}</p> : null}
    </div>
  );
}

export function Mono({ children }: { children: React.ReactNode }) {
  return <span className="font-mono text-[0.82rem] text-muted">{children}</span>;
}

export function Timestamp({ value }: { value?: string | null }) {
  if (!value) return <span className="text-dim">—</span>;
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return <span className="text-dim">—</span>;
  return (
    <time dateTime={value} title={date.toISOString()} className="font-mono text-xs text-muted">
      {date.toLocaleString(undefined, { month: "short", day: "2-digit", hour: "2-digit", minute: "2-digit" })}
    </time>
  );
}
