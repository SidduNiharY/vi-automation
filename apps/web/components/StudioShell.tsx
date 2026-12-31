import Link from "next/link";
import type { ReactNode } from "react";
import {
  BarChart3,
  Clapperboard,
  Film,
  Layers,
  LayoutDashboard,
  Lock,
  ShieldCheck,
  User,
  Wand2,
} from "lucide-react";

export type NavKey =
  | "overview"
  | "create"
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

const NAV_ITEMS: {
  key: NavKey;
  href: string;
  label: string;
  icon: typeof LayoutDashboard;
}[] = [
  { key: "overview", href: "/", label: "Overview", icon: LayoutDashboard },
  { key: "create", href: "/create", label: "Create", icon: Wand2 },
  { key: "review", href: "/review", label: "Review", icon: Clapperboard },
  { key: "profiles", href: "/profiles", label: "Channels", icon: Layers },
  { key: "analytics", href: "/analytics", label: "Analytics", icon: BarChart3 },
  { key: "security", href: "/security", label: "Security", icon: ShieldCheck },
];

export function StudioShell({
  activeNav,
  tierMode,
  allowCloudAi,
  ownerLogin,
  children,
}: StudioShellProps) {
  const shortOwner = ownerLogin.includes("@")
    ? ownerLogin.split("@")[0]
    : ownerLogin;

  return (
    <div className="min-h-screen bg-studio-bg text-studio-ink flex flex-col">
      {/* Sticky Minimal Top Bar */}
      <header className="sticky top-0 z-30 border-b border-white/[0.08] bg-studio-bg/90 backdrop-blur-md">
        <div className="mx-auto max-w-6xl px-4 sm:px-6 lg:px-8 h-16 flex items-center justify-between gap-4">
          {/* Brand */}
          <Link
            href="/"
            className="flex items-center gap-2.5 group focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-400 rounded-lg"
          >
            <div className="h-8 w-8 rounded-lg bg-amber-500/15 border border-amber-400/30 flex items-center justify-center text-amber-400 transition-colors group-hover:bg-amber-500/20">
              <Film className="h-4 w-4" aria-hidden="true" />
            </div>
            <div className="leading-tight">
              <span className="text-sm font-semibold tracking-tight text-zinc-100 block">
                V&amp;I Studio
              </span>
              <span className="text-[11px] text-zinc-400 hidden sm:block">
                jarvis · Tailscale Private
              </span>
            </div>
          </Link>

          {/* Primary Navigation */}
          <nav
            aria-label="Studio primary navigation"
            className="flex items-center gap-1 overflow-x-auto"
          >
            {NAV_ITEMS.map((item) => {
              const Icon = item.icon;
              const isActive = item.key === activeNav;
              return (
                <Link
                  key={item.key}
                  href={item.href}
                  aria-current={isActive ? "page" : undefined}
                  className={
                    isActive
                      ? "inline-flex items-center gap-2 rounded-lg bg-white/[0.09] px-3 py-1.5 text-sm font-medium text-zinc-50 shadow-sm transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-400"
                      : "inline-flex items-center gap-2 rounded-lg px-3 py-1.5 text-sm font-medium text-zinc-400 hover:bg-white/[0.04] hover:text-zinc-100 transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-400"
                  }
                >
                  <Icon
                    className={
                      isActive
                        ? "h-3.5 w-3.5 text-amber-400"
                        : "h-3.5 w-3.5 text-zinc-400"
                    }
                    aria-hidden="true"
                  />
                  <span>{item.label}</span>
                </Link>
              );
            })}
          </nav>

          {/* Compact Status & Owner */}
          <div className="hidden md:flex items-center gap-2">
            <span
              data-testid="tier-status-badge"
              title={
                tierMode === "pro_monetized"
                  ? "TIER 2 · pro_monetized (CLOUD OPT-IN)"
                  : "TIER 1 · free_local ($0 API · CLOUD OFF)"
              }
              className={
                allowCloudAi
                  ? "inline-flex items-center gap-1.5 rounded-full border border-violet-400/30 bg-violet-500/10 px-2.5 py-1 text-xs font-medium text-violet-200"
                  : "inline-flex items-center gap-1.5 rounded-full border border-emerald-400/25 bg-emerald-500/10 px-2.5 py-1 text-xs font-medium text-emerald-300"
              }
            >
              <span
                className={
                  allowCloudAi
                    ? "h-1.5 w-1.5 rounded-full bg-violet-400"
                    : "h-1.5 w-1.5 rounded-full bg-emerald-400"
                }
                aria-hidden="true"
              />
              <span className="sr-only">
                {tierMode === "pro_monetized"
                  ? "TIER 2 · pro_monetized (CLOUD OPT-IN)"
                  : "TIER 1 · free_local ($0 API · CLOUD OFF)"}
              </span>
              <span aria-hidden="true">
                {allowCloudAi ? "Tier 2 · Cloud" : "Local · $0"}
              </span>
            </span>

            <span
              title={ownerLogin}
              className="inline-flex items-center gap-1.5 rounded-full border border-white/[0.08] bg-white/[0.03] px-2.5 py-1 text-xs text-zinc-300"
            >
              <User className="h-3 w-3 text-zinc-400" aria-hidden="true" />
              <span className="max-w-[120px] truncate">{shortOwner}</span>
            </span>
          </div>
        </div>
      </header>

      {/* Main Content */}
      <main className="mx-auto w-full max-w-6xl flex-1 px-4 sm:px-6 lg:px-8 py-8 sm:py-10">
        {children}
      </main>

      {/* Quiet, Informative Footer */}
      <footer className="border-t border-white/[0.06] py-5">
        <div className="mx-auto max-w-6xl px-4 sm:px-6 lg:px-8 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-2 text-xs text-zinc-400">
          <div className="flex flex-wrap items-center gap-3">
            <span className="inline-flex items-center gap-1.5 text-zinc-300">
              <Lock className="h-3 w-3 text-emerald-400" aria-hidden="true" />
              Funnel: OFF (VSEC-01)
            </span>
            <span className="text-zinc-600">·</span>
            <span>Tailscale Serve :8443</span>
            <span className="text-zinc-600">·</span>
            <span className="font-mono text-[11px] text-zinc-400">
              Owner: {ownerLogin}
            </span>
          </div>
          <span className="text-[11px] text-zinc-400">
            Coexisting cleanly with TechRadarBrain (:443)
          </span>
        </div>
      </footer>
    </div>
  );
}
