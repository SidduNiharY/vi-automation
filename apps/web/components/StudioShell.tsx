import Link from "next/link";
import type { ReactNode } from "react";
import {
  BarChart3,
  Film,
  Home,
  Lock,
  PlaySquare,
  Settings,
  User,
} from "lucide-react";
import { CommandPalette } from "@/components/CommandPalette";
import { ThemeToggleButton } from "@/components/ThemeProvider";

export type NavKey =
  | "home"
  | "videos"
  | "performance"
  | "settings"
  | "overview"
  | "create"
  | "review"
  | "profiles"
  | "analytics"
  | "security";

type PrimaryTabKey = "home" | "videos" | "performance" | "settings";

interface StudioShellProps {
  activeNav: NavKey;
  tierMode: "free_local" | "pro_monetized";
  allowCloudAi: boolean;
  ownerLogin: string;
  children: ReactNode;
}

const PRIMARY_TABS: {
  key: PrimaryTabKey;
  href: string;
  label: string;
  icon: typeof Home;
}[] = [
  { key: "home", href: "/", label: "Home", icon: Home },
  { key: "videos", href: "/review", label: "Videos", icon: PlaySquare },
  { key: "performance", href: "/analytics", label: "Performance", icon: BarChart3 },
  { key: "settings", href: "/settings", label: "Settings", icon: Settings },
];

function resolvePrimaryTab(activeNav: NavKey): PrimaryTabKey {
  switch (activeNav) {
    case "home":
    case "overview":
    case "create":
      return "home";
    case "videos":
    case "review":
      return "videos";
    case "performance":
    case "analytics":
      return "performance";
    case "settings":
    case "profiles":
    case "security":
      return "settings";
  }
}

export function StudioShell({
  activeNav,
  tierMode,
  allowCloudAi,
  ownerLogin,
  children,
}: StudioShellProps) {
  const activePrimary = resolvePrimaryTab(activeNav);
  const shortOwner = ownerLogin.includes("@")
    ? ownerLogin.split("@")[0]
    : ownerLogin;

  const statusPillLabel = allowCloudAi
    ? "Cloud AI Active"
    : "Free Local AI · $0";

  return (
    <div className="min-h-screen bg-studio-bg text-studio-ink flex flex-col md:flex-row">
      {/* Desktop Left Sidebar (240px) */}
      <aside
        aria-label="Studio sidebar"
        className="hidden md:flex md:w-60 md:shrink-0 md:flex-col md:justify-between border-r border-studio-border bg-studio-panel sticky top-0 h-screen p-5"
      >
        <div className="space-y-6">
          {/* Brand */}
          <Link
            href="/"
            className="flex items-center gap-3 group rounded-xl p-1 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-studio-accent"
          >
            <div className="h-10 w-10 rounded-xl bg-studio-accent/15 border border-studio-accent/35 flex items-center justify-center text-studio-accent-text transition-colors group-hover:bg-studio-accent/20">
              <Film className="h-5 w-5" aria-hidden="true" />
            </div>
            <div className="leading-tight min-w-0">
              <span className="text-base font-semibold tracking-tight text-studio-ink block">
                V&amp;I Studio
              </span>
              <span className="text-xs text-studio-muted block truncate">
                Private Local Creator
              </span>
            </div>
          </Link>

          {/* Global Cmd+K Quick Search Trigger */}
          <CommandPalette />

          {/* 4 Simple Primary Tabs */}
          <nav
            aria-label="Studio primary navigation"
            className="space-y-1.5"
          >
            {PRIMARY_TABS.map((item) => {
              const Icon = item.icon;
              const isActive = item.key === activePrimary;
              return (
                <Link
                  key={item.key}
                  href={item.href}
                  aria-current={isActive ? "page" : undefined}
                  className={
                    isActive
                      ? "flex items-center gap-3 rounded-xl bg-studio-elevated border border-studio-border px-3.5 py-2.5 text-sm font-semibold text-studio-ink shadow-sm transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-studio-accent"
                      : "flex items-center gap-3 rounded-xl border border-transparent px-3.5 py-2.5 text-sm font-medium text-studio-muted hover:bg-studio-hover hover:text-studio-ink transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-studio-accent"
                  }
                >
                  <Icon
                    className={
                      isActive
                        ? "h-4 w-4 text-studio-accent-text shrink-0"
                        : "h-4 w-4 text-studio-muted shrink-0"
                    }
                    aria-hidden="true"
                  />
                  <span>{item.label}</span>
                </Link>
              );
            })}
          </nav>
        </div>

        {/* Sidebar Bottom Controls: Theme Switcher + Quiet Status Badge */}
        <div className="space-y-3 pt-4 border-t border-studio-border">
          <ThemeToggleButton />

          <div
            data-testid="tier-status-badge"
            className={
              allowCloudAi
                ? "rounded-xl border border-studio-info-border/35 bg-studio-info-bg/10 px-3 py-2 text-xs font-medium text-studio-info-text flex items-center gap-2"
                : "rounded-xl border border-studio-safe-border/30 bg-studio-safe-bg/10 px-3 py-2 text-xs font-medium text-studio-safe-text flex items-center gap-2"
            }
          >
            <span
              className={
                allowCloudAi
                  ? "h-2 w-2 rounded-full bg-studio-info-text shrink-0"
                  : "h-2 w-2 rounded-full bg-studio-safe-text shrink-0"
              }
              aria-hidden="true"
            />
            <span className="truncate">{statusPillLabel}</span>
            <span className="sr-only">
              {tierMode === "pro_monetized"
                ? "Cloud AI opt-in enabled"
                : "Free local AI mode active, zero cloud cost"}
            </span>
          </div>

          <div className="flex items-center justify-between gap-2 px-1 text-xs text-studio-muted">
            <span className="inline-flex items-center gap-1.5 truncate" title={ownerLogin}>
              <User className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
              <span className="truncate">{shortOwner}</span>
            </span>
            <span
              className="inline-flex items-center gap-1 text-[11px] text-studio-safe-text shrink-0"
              title="Private Tailscale access only — public Funnel is off"
            >
              <Lock className="h-3 w-3" aria-hidden="true" />
              <span>Private</span>
            </span>
          </div>
        </div>
      </aside>

      {/* Mobile Compact Top Bar (< md) */}
      <header className="md:hidden sticky top-0 z-30 border-b border-studio-border bg-studio-panel/95 backdrop-blur-md">
        <div className="px-4 h-14 flex items-center justify-between gap-3">
          <Link
            href="/"
            className="flex items-center gap-2.5 min-w-0 rounded-lg focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-studio-accent"
          >
            <div className="h-8 w-8 rounded-lg bg-studio-accent/15 border border-studio-accent/35 flex items-center justify-center text-studio-accent-text shrink-0">
              <Film className="h-4 w-4" aria-hidden="true" />
            </div>
            <div className="leading-tight min-w-0">
              <span className="text-sm font-semibold tracking-tight text-studio-ink block truncate">
                V&amp;I Studio
              </span>
              <span className="text-[11px] text-studio-safe-text block truncate">
                {statusPillLabel}
              </span>
            </div>
          </Link>

          <ThemeToggleButton compact />
        </div>
      </header>

      {/* Main Content Area */}
      <div className="flex-1 min-w-0 flex flex-col">
        <main className="mx-auto w-full max-w-5xl flex-1 px-4 sm:px-6 lg:px-8 py-6 sm:py-8 pb-24 md:pb-10">
          {children}
        </main>

        {/* Quiet Desktop Footer */}
        <footer className="hidden md:block border-t border-studio-border/70 py-4 px-8 text-xs text-studio-muted">
          <div className="mx-auto max-w-5xl flex items-center justify-between gap-4">
            <span className="inline-flex items-center gap-1.5">
              <Lock className="h-3.5 w-3.5 text-studio-safe-text" aria-hidden="true" />
              <span>Private Tailscale Studio · Public access disabled</span>
            </span>
            <span>Running locally on jarvis</span>
          </div>
        </footer>
      </div>

      {/* Mobile Sticky 4-Tab Bottom Navigation (< md) */}
      <nav
        aria-label="Mobile studio navigation"
        className="md:hidden fixed bottom-0 inset-x-0 z-30 border-t border-studio-border bg-studio-panel/95 backdrop-blur-md"
      >
        <div className="grid grid-cols-4 h-16 px-1">
          {PRIMARY_TABS.map((item) => {
            const Icon = item.icon;
            const isActive = item.key === activePrimary;
            return (
              <Link
                key={`mobile-${item.key}`}
                href={item.href}
                aria-current={isActive ? "page" : undefined}
                className={
                  isActive
                    ? "flex flex-col items-center justify-center gap-1 min-h-[44px] min-w-[44px] rounded-xl text-studio-accent-text font-semibold text-[11px] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-studio-accent"
                    : "flex flex-col items-center justify-center gap-1 min-h-[44px] min-w-[44px] rounded-xl text-studio-muted hover:text-studio-ink font-medium text-[11px] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-studio-accent"
                }
              >
                <Icon className="h-5 w-5" aria-hidden="true" />
                <span>{item.label}</span>
              </Link>
            );
          })}
        </div>
      </nav>
    </div>
  );
}
