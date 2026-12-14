"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useState } from "react";
import {
  Activity,
  Archive,
  Bell,
  BookOpen,
  Boxes,
  ClipboardCheck,
  Crosshair,
  FileText,
  Gauge,
  Layers,
  LogOut,
  Menu,
  Plug,
  Radar,
  Search,
  Settings,
  ShieldAlert,
  Wrench,
  X,
} from "lucide-react";
import { cn, relativeTime } from "@/lib/utils";
import { useEngineStatus, usePrograms } from "@/hooks/use-api";
import { useLive } from "@/hooks/use-live";

const NAV = [
  {
    heading: "Operations",
    items: [
      { href: "/", label: "Overview", icon: Gauge },
      { href: "/programs", label: "Programs", icon: Boxes },
      { href: "/assessments", label: "Assessments", icon: ClipboardCheck },
      { href: "/findings", label: "Vulnerabilities", icon: ShieldAlert },
      { href: "/reports", label: "Reports", icon: FileText },
    ],
  },
  {
    heading: "Surface",
    items: [
      { href: "/recon", label: "Reconnaissance", icon: Radar },
      { href: "/assets", label: "Assets", icon: Crosshair },
      { href: "/endpoints", label: "Endpoints", icon: Crosshair },
      { href: "/evidence", label: "Evidence", icon: Archive },
    ],
  },
  {
    heading: "System",
    items: [
      { href: "/agents", label: "Agents", icon: Layers },
      { href: "/tools", label: "Tools", icon: Wrench },
      { href: "/integrations", label: "Integrations", icon: Plug },
      { href: "/wordlists", label: "Wordlists", icon: BookOpen },
      { href: "/activity", label: "Activity Logs", icon: Activity },
      { href: "/settings", label: "Settings", icon: Settings },
    ],
  },
];

const TITLES: Record<string, string> = {
  "/": "Overview",
  "/dashboard": "Overview",
  "/programs": "Programs",
  "/assessments": "Assessments",
  "/recon": "Reconnaissance",
  "/reconnaissance": "Reconnaissance",
  "/assets": "Assets",
  "/endpoints": "Endpoints",
  "/findings": "Findings",
  "/evidence": "Evidence",
  "/reports": "Reports",
  "/agents": "Agents",
  "/tools": "Tools",
  "/integrations": "Integrations",
  "/wordlists": "Wordlists",
  "/activity": "Activity Logs",
  "/settings": "Settings",
};

function titleForPath(pathname: string): string {
  if (TITLES[pathname]) return TITLES[pathname];
  const seg = pathname.split("/").filter(Boolean)[0] ?? "";
  return TITLES[`/${seg}`] ?? (seg || "Overview");
}

function isActive(pathname: string, href: string): boolean {
  if (href === "/") return pathname === "/";
  return pathname === href || pathname.startsWith(`${href}/`);
}

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const [search, setSearch] = useState("");

  const { data: programs } = usePrograms();
  const { data: engineStatus } = useEngineStatus();
  const live = useLive();

  async function logout() {
    await fetch("/api/auth/logout", { method: "POST", credentials: "same-origin" });
    router.push("/login");
    router.refresh();
  }

  function submitSearch(event: React.FormEvent) {
    event.preventDefault();
    const q = search.trim();
    router.push(q ? `/findings?q=${encodeURIComponent(q)}` : "/findings");
  }

  const title = titleForPath(pathname);
  const engineOk = engineStatus?.ok ?? null;

  const nav = (
    <nav className="flex h-full flex-col gap-6 overflow-y-auto px-3 py-4" aria-label="Main">
      <Link href="/" className="flex items-center gap-2 px-2" onClick={() => setOpen(false)}>
        <span className="grid h-7 w-7 place-items-center rounded-[var(--radius-sm)] bg-accent font-mono text-xs font-bold text-accent-ink">
          VH
        </span>
        <span className="text-sm font-semibold">VulnHunter</span>
      </Link>
      <div className="flex flex-1 flex-col gap-5">
        {NAV.map((group) => (
          <div key={group.heading}>
            <p className="px-2 pb-1 text-xs text-dim">{group.heading}</p>
            <ul className="flex flex-col gap-0.5">
              {group.items.map((item) => {
                const Icon = item.icon;
                const active = isActive(pathname, item.href);
                return (
                  <li key={item.href}>
                    <Link
                      href={item.href}
                      onClick={() => setOpen(false)}
                      aria-current={active ? "page" : undefined}
                      className={cn(
                        "flex items-center gap-2.5 rounded-[var(--radius-sm)] px-2 py-1.5 text-sm",
                        active ? "bg-surface-2 text-text" : "text-muted hover:bg-surface-2 hover:text-text",
                      )}
                    >
                      <Icon className={cn("h-4 w-4", active ? "text-accent" : "text-dim")} aria-hidden />
                      {item.label}
                    </Link>
                  </li>
                );
              })}
            </ul>
          </div>
        ))}
      </div>
      <button type="button" className="btn btn-ghost justify-start" onClick={logout}>
        <LogOut className="h-4 w-4" aria-hidden />
        Sign out
      </button>
    </nav>
  );

  return (
    <div className="mx-auto flex min-h-dvh w-full max-w-[1600px]">
      <aside className="sticky top-0 hidden h-dvh w-56 shrink-0 border-r border-border bg-raised md:block">
        {nav}
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        {/* Top bar */}
        <header className="sticky top-0 z-30 border-b border-border bg-raised/95 backdrop-blur">
          <div className="flex h-14 items-center gap-3 px-4 sm:px-6">
            <button
              type="button"
              className="btn btn-ghost -ml-2 md:hidden"
              aria-label="Open navigation"
              aria-expanded={open}
              onClick={() => setOpen(true)}
            >
              <Menu className="h-4 w-4" aria-hidden />
            </button>

            <nav aria-label="Breadcrumb" className="hidden min-w-0 items-center gap-1.5 text-sm sm:flex">
              <span className="text-dim">VulnHunter</span>
              <span className="text-dim" aria-hidden>/</span>
              <span className="truncate font-medium text-text">{title}</span>
            </nav>
            <span className="text-sm font-semibold text-text md:hidden">VulnHunter</span>

            <form onSubmit={submitSearch} className="ml-auto flex min-w-0 items-center gap-2">
              <div className="relative hidden min-w-[12rem] lg:block">
                <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-dim" aria-hidden />
                <input
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  placeholder="Search findings"
                  aria-label="Search findings"
                  className="field h-9 pl-8 text-sm"
                />
              </div>
              <select
                aria-label="Open program"
                className="field hidden h-9 w-40 text-sm sm:block"
                value=""
                onChange={(e) => e.target.value && router.push(`/programs/${encodeURIComponent(e.target.value)}`)}
              >
                <option value="">Programs…</option>
                {(programs ?? []).map((program) => (
                  <option key={program.slug} value={program.slug}>{program.name}</option>
                ))}
              </select>
              <span
                className={cn(
                  "badge",
                  engineOk === null ? "" : engineOk ? "border-ok/40 bg-[var(--ok-soft)] text-ok" : "border-danger/40 bg-[var(--danger-soft)] text-danger",
                )}
                title={engineStatus?.version ? `engine ${engineStatus.version}` : "Backend status"}
              >
                {engineOk === null ? "checking" : engineOk ? "engine ok" : "engine error"}
              </span>
              <span
                className={cn(
                  "badge",
                  live.connected ? "border-accent/40 bg-[var(--accent-soft)] text-accent" : "border-border-strong text-dim",
                )}
                title={live.connected ? "Live updates connected" : "Live updates unavailable; showing last synchronized state"}
              >
                {live.connected ? "live" : live.lastSync ? `synced ${relativeTime(live.lastSync)}` : "offline"}
              </span>
              <Link href="/activity" className="btn btn-ghost h-9 min-h-0 px-2" aria-label="Activity log">
                <Bell className="h-4 w-4" aria-hidden />
              </Link>
              <button type="button" className="btn btn-ghost h-9 min-h-0 px-2" onClick={logout} aria-label="Sign out">
                <LogOut className="h-4 w-4" aria-hidden />
              </button>
            </form>
          </div>
        </header>

        {open ? (
          <div className="fixed inset-0 z-40 md:hidden">
            <button
              type="button"
              className="absolute inset-0 bg-black/60"
              aria-label="Close navigation"
              onClick={() => setOpen(false)}
            />
            <div className="absolute left-0 top-0 h-full w-64 border-r border-border bg-raised">
              <div className="flex justify-end p-2">
                <button type="button" className="btn btn-ghost" onClick={() => setOpen(false)} aria-label="Close">
                  <X className="h-4 w-4" aria-hidden />
                </button>
              </div>
              {nav}
            </div>
          </div>
        ) : null}

        <main className="mx-auto w-full max-w-[1180px] flex-1 px-4 py-6 sm:px-6 lg:px-8">{children}</main>
      </div>
    </div>
  );
}
