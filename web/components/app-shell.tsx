"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { Brand } from './brand';
import {
  Activity,
  Archive,
  Bell,
  BookOpen,
  Boxes,
  ClipboardCheck,
  Crosshair,
  FileText,
  LayoutDashboard, Network, ChevronRight, Radio, Cpu,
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
import { apiMutate } from '@/lib/client/api';

const NAV = [
  {
    heading: "Operations",
    items: [
      { href: "/", label: "Overview", icon: LayoutDashboard },
      { href: "/programs", label: "Programs & scope", icon: Boxes },
      { href: "/assessments", label: "Assessments", icon: ClipboardCheck },
      { href: "/agents", label: "Agents", icon: Layers },
    ],
  },
  {
    heading: "Attack surface",
    items: [
      { href: "/recon", label: "Reconnaissance", icon: Radar },
      { href: "/assets", label: "Assets", icon: Crosshair },
      { href: "/endpoints", label: "Endpoints", icon: Network },
    ],
  }, {
    heading: 'Review',
    items: [
      { href: "/findings", label: "Findings", icon: ShieldAlert },
      { href: "/evidence", label: "Evidence", icon: Archive },
      { href: "/reports", label: "Reports", icon: FileText },
    ],
  },
  {
    heading: "System",
    items: [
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
  const drawer = useRef<HTMLDialogElement>(null);
  const [logoutFailed, setLogoutFailed] = useState(false);
  useEffect(() => {
    if (!open) return;
    const dialog = drawer.current;
    dialog?.showModal();
    const desktop = matchMedia('(min-width: 64rem)');
    const close = () => setOpen(false);
    desktop.addEventListener('change', close);
    return () => { desktop.removeEventListener('change', close); dialog?.close(); };
  }, [open]);

  const { data: programs } = usePrograms();
  const { data: engineStatus } = useEngineStatus();
  const live = useLive();

  async function logout() {
    try {
      await apiMutate('/api/auth/logout', 'POST');
      window.location.replace('/login');
    } catch { setLogoutFailed(true); }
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
        <Brand />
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
                        active ? "bg-[var(--accent-soft)] text-accent font-medium" : "text-muted hover:bg-surface-2 hover:text-text",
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
      {logoutFailed && <p role="alert" className="text-danger text-sm">Sign out failed. Please retry.</p>}
      <button type="button" className="btn btn-ghost justify-start" onClick={logout}>
        <LogOut className="h-4 w-4" aria-hidden />
        Sign out
      </button>
    </nav>
  );

  return (
    <div className="mx-auto flex min-h-dvh w-full max-w-[1600px]">
      <aside className="sticky top-0 hidden h-dvh w-56 shrink-0 border-r border-border bg-raised lg:block">
        {nav}
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        {/* Top bar */}
        <header className="sticky top-0 z-30 border-b border-border bg-raised/95 backdrop-blur lg:static">
          <div className="flex h-16 items-center gap-2 px-4 sm:gap-4 sm:px-6 lg:px-8">
            <button
              type="button"
              className="btn btn-ghost -ml-2 px-2 lg:hidden"
              aria-label="Open navigation"
              aria-expanded={open}
              onClick={() => setOpen(true)}
            >
              <Menu className="h-4 w-4" aria-hidden />
            </button>

            <nav aria-label="Breadcrumb" className="hidden min-w-0 items-center gap-1.5 text-sm sm:flex">
              <span className="text-dim">{NAV.find(g => g.items.some(i => isActive(pathname,i.href)))?.heading}</span>
              <ChevronRight size={14} className="text-dim" aria-hidden />
              <span className="truncate font-medium text-text">{title}</span>
            </nav>
            <span className="text-sm font-semibold text-text sm:hidden">VulnHunter</span>

            <form onSubmit={submitSearch} className="ml-auto flex min-w-0 items-center gap-2">
              <div className="relative hidden min-w-[11rem] xl:block">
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
                className="field hidden h-9 w-36 py-0 text-sm md:block"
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
                  "inline-flex items-center gap-1.5 text-xs whitespace-nowrap sm:ml-2",
                  engineOk === null ? "text-muted" : engineOk ? "text-ok" : "text-danger",
                )}
                title={engineStatus?.version ? `engine ${engineStatus.version}` : "Backend status"}
              >
                <Cpu size={15} aria-hidden />{engineOk === null ? "Checking" : engineOk ? "Engine OK" : "Engine error"}
              </span>
              <span
                className={cn(
                  "badge",
                  live.connected ? "border-accent/40 bg-[var(--accent-soft)] text-accent" : "border-border-strong text-dim",
                )}
                title={live.connected ? "Live updates connected" : "Live updates unavailable; showing last synchronized state"}
              >
                <Radio size={14} aria-hidden />{live.connected ? "Live" : live.lastSync ? relativeTime(live.lastSync) : "Offline"}
              </span>
              <Link href="/activity" className="btn btn-ghost hidden h-9 min-h-0 px-2 sm:flex" aria-label="Activity log">
                <Bell className="h-4 w-4" aria-hidden />
              </Link>
            </form>
          </div>
        </header>

        {open ? (
          <dialog ref={drawer} aria-label="Navigation" onCancel={() => setOpen(false)} className="fixed inset-0 m-0 h-dvh max-h-none w-full max-w-none bg-transparent text-text">
            <button
              type="button"
              className="absolute inset-0 bg-black/60"
              aria-label="Close navigation"
              onClick={() => setOpen(false)}
            />
            <div className="absolute left-0 top-0 h-full w-64 border-r border-border bg-raised">
              <div className="absolute top-1 right-1 p-2">
                <button type="button" className="btn btn-ghost" onClick={() => setOpen(false)} aria-label="Close">
                  <X className="h-4 w-4" aria-hidden />
                </button>
              </div>
              {nav}
            </div>
          </dialog>
        ) : null}

        <main className="mx-auto w-full max-w-[1180px] flex-1 px-4 py-6 sm:px-6 lg:px-8">{children}</main>
      </div>
    </div>
  );
}
