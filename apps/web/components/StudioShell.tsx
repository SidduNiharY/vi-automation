import Link from "next/link";
import type { ReactNode } from "react";

export type NavKey =
  | "overview"
  | "review"
  | "profiles"
  | "analytics"
  | "security";

interface StudioShellProps {
  activeNav: NavKey;
  tierMode: "free_local" | "pro_monetized";
  allowCloudAi: boolean;
  ownerLogin: string;
  children: ReactNode;
}

const NAV_ITEMS: { key: NavKey; href: string; label: string; code: string }[] = [
  { key: "overview", href: "/", label: "Overview & Queue", code: "01" },
  { key: "review", href: "/review", label: "Approval & Player", code: "02" },
  { key: "profiles", href: "/profiles", label: "Profiles & Rotation", code: "03" },
  { key: "analytics", href: "/analytics", label: "Retention & Bandit", code: "04" },
  { key: "security", href: "/security", label: "Security & VSEC", code: "05" },
];

export function StudioShell({
  activeNav,
  tierMode,
  allowCloudAi,
  ownerLogin,
  children,
}: StudioShellProps) {
  return (
    <div className="min-h-screen bg-studio-bg text-studio-ink flex flex-col">
      <header className="border-b border-studio-border bg-studio-panel/95">
        <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8 py-4 flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
          <div className="flex items-center gap-4">
            <div className="h-10 w-10 rounded-lg border border-amber-500/40 bg-amber-500/10 flex items-center justify-center font-mono text-sm font-bold text-amber-300">
              V&amp;I
            </div>
            <div>
              <div className="flex items-center gap-2.5">
                <span className="text-base font-semibold tracking-tight text-slate-100">
                  V&amp;I Automation Studio BFF
                </span>
                <span className="rounded border border-slate-700 bg-studio-elevated px-2 py-0.5 font-mono text-xs text-slate-300">
                  127.0.0.1:18300 · Serve :8443
                </span>
              </div>
              <p className="text-xs text-slate-400">
                Zero-Trust Dual-Tier Storytelling Control Plane · MacBook Air M4 + TUF jarvis
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2.5 text-xs">
            <span
              data-testid="tier-status-badge"
              className={
                allowCloudAi
                  ? "rounded-full border border-violet-400/40 bg-violet-500/15 px-3 py-1 font-mono font-medium text-violet-200"
                  : "rounded-full border border-emerald-400/40 bg-emerald-500/15 px-3 py-1 font-mono font-medium text-emerald-200"
              }
            >
              {tierMode === "pro_monetized"
                ? "TIER 2 · pro_monetized (CLOUD OPT-IN)"
                : "TIER 1 · free_local ($0 API · CLOUD OFF)"}
            </span>
            <span className="rounded-full border border-cyan-400/30 bg-cyan-500/10 px-3 py-1 font-mono text-cyan-200">
              Funnel: OFF (VSEC-01)
            </span>
            <span className="rounded-full border border-studio-border bg-studio-elevated px-3 py-1 font-mono text-slate-300">
              Owner: {ownerLogin}
            </span>
          </div>
        </div>

        <nav
          aria-label="Studio primary navigation"
          className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8 flex flex-wrap gap-1 border-t border-studio-border/70 py-2"
        >
          {NAV_ITEMS.map((item) => {
            const isActive = item.key === activeNav;
            return (
              <Link
                key={item.key}
                href={item.href}
                aria-current={isActive ? "page" : undefined}
                className={
                  isActive
                    ? "rounded-md border border-amber-400/40 bg-amber-500/15 px-3.5 py-1.5 text-sm font-medium text-amber-200 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-400"
                    : "rounded-md border border-transparent px-3.5 py-1.5 text-sm font-medium text-slate-300 hover:border-studio-border hover:bg-studio-elevated hover:text-slate-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-400"
                }
              >
                <span className="mr-1.5 font-mono text-xs text-slate-400">
                  {item.code}
                </span>
                {item.label}
              </Link>
            );
          })}
        </nav>
      </header>

      <main className="mx-auto w-full max-w-7xl flex-1 px-4 sm:px-6 lg:px-8 py-8">
        {children}
      </main>

      <footer className="border-t border-studio-border bg-studio-panel/70 py-4">
        <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-2 text-xs text-slate-400 font-mono">
          <span>
            Z4 Hardened Next.js 16 BFF · VSEC-01..VSEC-40 · Per-Request Nonce CSP
          </span>
          <span>
            Coexistence: TechRadarBrain (:443 / 10.250.10.0/24) || V&amp;I (:8443 / 10.250.20.0/24)
          </span>
        </div>
      </footer>
    </div>
  );
}
