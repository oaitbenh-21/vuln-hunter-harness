"use client";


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

export function SeverityChart({ data }: { data: Record<string, number> }) {
  const rows = SEVERITY_ORDER.map((s) => ({ ...s, count: data[s.key] ?? 0 }));
  const total = rows.reduce((sum, row) => sum + row.count, 0);
  return (
    <ul className="grid h-[164px] gap-2 pb-3">
      {rows.map(({key,label,count,color}) => (
        <li key={key} className="grid grid-cols-[5rem_1fr_3ch] items-center gap-3 text-[13px] text-muted">
          <span className="border-l-2 pl-2" style={{borderColor:color}}>{label}</span>
          <div aria-hidden className="meter"><i style={{background:color,width:`${100*count/(total||1)}%`}}/></div>
          <span className="text-right font-mono text-text">{count}</span>
        </li>
      ))}
    </ul>
  );
}

const TASK_STATES: Array<{ key: keyof TaskProgress; label: string; color: string }> = [
  { key: "done", label: "Closed", color: "var(--ok)" },
  { key: "inProgress", label: "In progress", color: "var(--info)" },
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
  const active = TASK_STATES.map((s) => ({ ...s, count: data[s.key] }));
  const total = active.reduce((sum, s) => sum + s.count, 0);

  return (
    <div className="flex h-[164px] items-center justify-evenly gap-4">
      <div className="relative grid w-32 max-w-[45%] place-items-center">
        <svg aria-hidden viewBox="0 0 120 120" className="w-full -rotate-90" fill="none" strokeWidth="10">
          <circle cx="60" cy="60" r="51" stroke="var(--border)"/>
          {total > 0 && active.map((s,i) => <circle key={s.key} cx="60" cy="60" r="51" stroke={s.color} pathLength={total} strokeDasharray={`${s.count} ${total}`} strokeDashoffset={-active.slice(0,i).reduce((sum,item)=>sum+item.count,0)}/>)}
        </svg>
        <strong className="absolute text-xl font-medium">{total ? `${Math.round(data.done*100/total)}%` : '—'}</strong>
      </div>
      <ul className="flex w-40 flex-col gap-3">
        {active.map((s) => (
          <li key={s.key} className="flex items-center gap-1.5 text-xs text-muted">
            <span className="inline-block h-2 w-2 rounded-[3px]" style={{ background: s.color }} aria-hidden />
            {s.label}
            <span className="ml-auto font-mono tabular-nums text-text">{s.count}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}
