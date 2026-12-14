"use client";

import { Bar, BarChart, Cell, LabelList, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

// Severity is a *status* scale in this system: each level maps to the existing
// status tokens declared in app/globals.css. Identity is carried by the label and
// the mark together, never by color alone.
const SEVERITY_ORDER: Array<{ key: string; label: string; color: string }> = [
  { key: "critical", label: "Critical", color: "var(--critical)" },
  { key: "high", label: "High", color: "var(--danger)" },
  { key: "medium", label: "Medium", color: "var(--warn)" },
  { key: "low", label: "Low", color: "var(--info)" },
  { key: "informational", label: "Info", color: "var(--text-dim)" },
];

const TOOLTIP_STYLE = {
  background: "var(--surface-2)",
  border: "1px solid var(--border-strong)",
  borderRadius: "var(--radius-sm)",
  fontSize: 12,
  color: "var(--text)",
} as const;

export function SeverityChart({ data }: { data: Record<string, number> }) {
  const rows = SEVERITY_ORDER.map((s) => ({ ...s, count: data[s.key] ?? 0 }));
  return (
    <ResponsiveContainer width="100%" height={200}>
      <BarChart data={rows} layout="vertical" margin={{ top: 0, right: 32, bottom: 0, left: 0 }}>
        <XAxis type="number" hide />
        <YAxis
          type="category"
          dataKey="label"
          width={78}
          tickLine={false}
          axisLine={false}
          tick={{ fill: "var(--text-muted)", fontSize: 12 }}
        />
        <Tooltip
          cursor={{ fill: "var(--surface-2)" }}
          contentStyle={TOOLTIP_STYLE}
          formatter={(value) => [`${value} finding${value === 1 ? "" : "s"}`, "count"]}
        />
        <Bar dataKey="count" radius={4} barSize={14} isAnimationActive={false}>
          <LabelList dataKey="count" position="right" fill="var(--text-muted)" fontSize={12} />
          {rows.map((r) => (
            <Cell key={r.key} fill={r.color} />
          ))}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}

const TASK_STATES: Array<{ key: keyof TaskProgress; label: string; color: string }> = [
  { key: "done", label: "Done", color: "var(--ok)" },
  { key: "inProgress", label: "In progress", color: "var(--accent)" },
  { key: "pending", label: "Pending", color: "var(--text-dim)" },
  { key: "blocked", label: "Blocked", color: "var(--danger)" },
];

export interface TaskProgress {
  done: number;
  inProgress: number;
  pending: number;
  blocked: number;
}

export function TaskProgressChart({ data }: { data: TaskProgress }) {
  const active = TASK_STATES.map((s) => ({ ...s, count: data[s.key] })).filter((s) => s.count > 0);
  if (active.length === 0) return null;

  const row = Object.fromEntries(active.map((s) => [s.key, s.count]));
  const total = active.reduce((sum, s) => sum + s.count, 0);

  return (
    <div className="flex flex-col gap-3">
      <ResponsiveContainer width="100%" height={36}>
        <BarChart data={[row]} layout="vertical" margin={{ top: 0, right: 0, bottom: 0, left: 0 }}>
          <XAxis type="number" hide domain={[0, total]} />
          <YAxis type="category" dataKey="name" hide />
          <Tooltip
            cursor={false}
            contentStyle={TOOLTIP_STYLE}
            formatter={(value) => [`${value} task${value === 1 ? "" : "s"}`, "count"]}
          />
          {active.map((s) => (
            <Bar key={s.key} dataKey={s.key} stackId="tasks" fill={s.color} isAnimationActive={false} />
          ))}
        </BarChart>
      </ResponsiveContainer>
      <ul className="flex flex-wrap gap-x-4 gap-y-1">
        {active.map((s) => (
          <li key={s.key} className="flex items-center gap-1.5 text-xs text-muted">
            <span className="inline-block h-2 w-2 rounded-[3px]" style={{ background: s.color }} aria-hidden />
            {s.label}
            <span className="font-mono tabular-nums text-dim">{s.count}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}
