"use client";

import { useRouter } from "next/navigation";
import { useEffect, useMemo, useRef, useState } from "react";
import { createPortal } from "react-dom";
import {
  BarChart3,
  BookOpen,
  Film,
  Home,
  Moon,
  PlaySquare,
  PlusCircle,
  Search,
  Settings,
  Sun,
  X,
} from "lucide-react";
import { useStudioTheme } from "@/components/ThemeProvider";

export interface CommandPaletteItem {
  id: string;
  label: string;
  subtitle: string;
  category: "Navigate" | "Actions" | "Videos" | "Second Brain";
  href?: string;
  action?: "toggle-theme";
  keywords?: string;
}

interface CommandPaletteProps {
  extraItems?: CommandPaletteItem[];
}

const STATIC_ITEMS: CommandPaletteItem[] = [
  {
    id: "nav-home",
    label: "Home",
    subtitle: "Overview, active renders, and recent videos",
    category: "Navigate",
    href: "/",
    keywords: "overview dashboard home",
  },
  {
    id: "nav-create",
    label: "Create New Video",
    subtitle: "Guided 4-step creator with 3D scene packs & hooks",
    category: "Navigate",
    href: "/create",
    keywords: "wizard new topic studio 3d blender",
  },
  {
    id: "nav-videos",
    label: "Videos & Review",
    subtitle: "Watch finished 60fps videos, story flow maps & approve",
    category: "Navigate",
    href: "/review",
    keywords: "review player approval diagram beats",
  },
  {
    id: "nav-performance",
    label: "Performance",
    subtitle: "Retention metrics, AI self-improvement & A/B winners",
    category: "Navigate",
    href: "/analytics",
    keywords: "analytics retention metrics rl",
  },
  {
    id: "nav-settings",
    label: "Settings",
    subtitle: "Channels, local AI models, GPU schedule & security checks",
    category: "Navigate",
    href: "/settings",
    keywords: "models security channels gpu ollama",
  },
  {
    id: "act-toggle-theme",
    label: "Toggle Light / Dark Theme",
    subtitle: "Switch between daylight and dark studio mode",
    category: "Actions",
    action: "toggle-theme",
    keywords: "theme dark light appearance color",
  },
];

export function filterCommandItems(
  items: CommandPaletteItem[],
  query: string,
): CommandPaletteItem[] {
  const q = query.trim().toLowerCase();
  if (!q) return items;
  return items.filter((item) => {
    const haystack =
      `${item.label} ${item.subtitle} ${item.category} ${item.keywords ?? ""}`.toLowerCase();
    return haystack.includes(q);
  });
}

function iconForItem(item: CommandPaletteItem, isDark: boolean) {
  if (item.action === "toggle-theme") {
    return isDark ? Sun : Moon;
  }
  switch (item.id) {
    case "nav-home":
      return Home;
    case "nav-create":
      return PlusCircle;
    case "nav-videos":
      return PlaySquare;
    case "nav-performance":
      return BarChart3;
    case "nav-settings":
      return Settings;
    default:
      return item.category === "Second Brain" ? BookOpen : Film;
  }
}

export function CommandPalette({ extraItems = [] }: CommandPaletteProps) {
  const router = useRouter();
  const { theme, toggleTheme } = useStudioTheme();
  const [open, setOpen] = useState<boolean>(false);
  const [query, setQuery] = useState<string>("");
  const [selectedIndex, setSelectedIndex] = useState<number>(0);
  const [dynamicItems, setDynamicItems] = useState<CommandPaletteItem[]>([]);
  const [fetchedDynamic, setFetchedDynamic] = useState<boolean>(false);
  const inputRef = useRef<HTMLInputElement | null>(null);

  // Global Cmd+K / Ctrl+K shortcut & Escape close
  useEffect(() => {
    function handleKeyDown(e: KeyboardEvent) {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setOpen((prev) => !prev);
      } else if (e.key === "Escape") {
        setOpen(false);
      }
    }
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, []);

  // Focus input and lazily load recent episodes & Second Brain vault notes when opened
  useEffect(() => {
    if (!open) return;
    setSelectedIndex(0);
    requestAnimationFrame(() => {
      inputRef.current?.focus();
    });

    if (fetchedDynamic) return;
    setFetchedDynamic(true);

    let cancelled = false;
    async function loadSuggestions() {
      const nextItems: CommandPaletteItem[] = [];
      try {
        const [epRes, conceptsRes] = await Promise.all([
          fetch("/api/v1/episodes", { cache: "no-store" }).catch(() => null),
          fetch("/api/v1/concepts", { cache: "no-store" }).catch(() => null),
        ]);

        if (epRes?.ok) {
          const epData = (await epRes.json()) as {
            episodes?: { episode_id?: string; title?: string; stage?: string }[];
          };
          for (const ep of (epData.episodes ?? []).slice(0, 6)) {
            if (!ep.episode_id || !ep.title) continue;
            nextItems.push({
              id: `ep-${ep.episode_id}`,
              label: ep.title,
              subtitle: `Open video in Review (${ep.stage ?? "ready"})`,
              category: "Videos",
              href: `/review?episode=${encodeURIComponent(ep.episode_id)}`,
              keywords: `episode video ${ep.episode_id}`,
            });
          }
        }

        if (conceptsRes?.ok) {
          const cData = (await conceptsRes.json()) as {
            concepts?: {
              concept_id?: string;
              title?: string;
              source_kind?: string;
              summary?: string;
            }[];
          };
          for (const c of (cData.concepts ?? []).slice(0, 8)) {
            if (!c.title) continue;
            if (c.source_kind === "techradar_vault") {
              nextItems.push({
                id: `vault-${c.concept_id ?? c.title}`,
                label: c.title,
                subtitle: "Second Brain · TechRadar Vault note",
                category: "Second Brain",
                href: "/create",
                keywords: `second brain techradar vault note ${c.summary ?? ""}`,
              });
            }
          }
        }
      } catch {
        // Fail soft when offline or in standalone unit tests
      }

      if (!cancelled && nextItems.length > 0) {
        setDynamicItems(nextItems);
      }
    }

    void loadSuggestions();
    return () => {
      cancelled = true;
    };
  }, [open, fetchedDynamic]);

  const allItems = useMemo(
    () => [...STATIC_ITEMS, ...extraItems, ...dynamicItems],
    [extraItems, dynamicItems],
  );
  const filtered = useMemo(
    () => filterCommandItems(allItems, query),
    [allItems, query],
  );

  function executeItem(item: CommandPaletteItem) {
    setOpen(false);
    setQuery("");
    if (item.action === "toggle-theme") {
      toggleTheme();
      return;
    }
    if (item.href) {
      router.push(item.href);
    }
  }

  function handleListKeyDown(e: React.KeyboardEvent<HTMLInputElement>) {
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setSelectedIndex((prev) =>
        filtered.length > 0 ? (prev + 1) % filtered.length : 0,
      );
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setSelectedIndex((prev) =>
        filtered.length > 0
          ? (prev - 1 + filtered.length) % filtered.length
          : 0,
      );
    } else if (e.key === "Enter" && filtered[selectedIndex]) {
      e.preventDefault();
      executeItem(filtered[selectedIndex]!);
    } else if (e.key === "Escape") {
      e.preventDefault();
      setOpen(false);
    }
  }

  return (
    <>
      {/* Sidebar trigger button */}
      <button
        type="button"
        data-testid="cmdk-trigger"
        onClick={() => setOpen(true)}
        aria-label="Open quick command palette (Command K)"
        className="w-full inline-flex items-center justify-between gap-2 rounded-xl border border-studio-border bg-studio-elevated px-3 py-2 text-xs font-medium text-studio-muted hover:bg-studio-hover hover:text-studio-ink transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-studio-accent"
      >
        <span className="inline-flex items-center gap-2 truncate">
          <Search className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
          <span className="truncate">Quick Search...</span>
        </span>
        <kbd className="rounded border border-studio-border bg-studio-panel px-1.5 py-0.5 font-mono text-[10px] text-studio-muted shrink-0">
          ⌘K
        </kbd>
      </button>

      {/* Modal Dialog (portaled to body so mobile/hidden sidebar never hides it) */}
      {open &&
        typeof document !== "undefined" &&
        createPortal(
          <div
            data-testid="cmdk-backdrop"
            className="fixed inset-0 z-50 flex items-start justify-center bg-black/60 backdrop-blur-sm p-4 pt-16 sm:pt-24"
            onClick={(e) => {
              if (e.target === e.currentTarget) setOpen(false);
            }}
          >
          <div
            role="dialog"
            aria-modal="true"
            aria-label="Studio command palette"
            data-testid="cmdk-dialog"
            className="w-full max-w-lg rounded-2xl border border-studio-border bg-studio-panel shadow-2xl overflow-hidden"
          >
            {/* Search input header */}
            <div className="flex items-center gap-2.5 px-4 py-3 border-b border-studio-border">
              <Search
                className="h-4 w-4 text-studio-muted shrink-0"
                aria-hidden="true"
              />
              <input
                ref={inputRef}
                type="text"
                role="combobox"
                aria-expanded="true"
                aria-controls="cmdk-listbox"
                aria-label="Search pages, videos, Second Brain notes, or actions"
                data-testid="cmdk-input"
                value={query}
                onChange={(e) => {
                  setQuery(e.target.value);
                  setSelectedIndex(0);
                }}
                onKeyDown={handleListKeyDown}
                placeholder="Jump to page, video, Second Brain note, or toggle theme..."
                className="w-full bg-transparent text-sm text-studio-ink placeholder:text-studio-subtle focus:outline-none"
              />
              <button
                type="button"
                aria-label="Close command palette"
                data-testid="cmdk-close"
                onClick={() => setOpen(false)}
                className="rounded-lg p-1 text-studio-muted hover:bg-studio-hover hover:text-studio-ink"
              >
                <X className="h-4 w-4" aria-hidden="true" />
              </button>
            </div>

            {/* Results List */}
            <ul
              id="cmdk-listbox"
              role="listbox"
              aria-label="Command palette suggestions"
              className="max-h-80 overflow-y-auto p-2 space-y-1"
            >
              {filtered.length === 0 ? (
                <li className="px-3 py-6 text-center text-xs text-studio-muted">
                  No matching pages, videos, or Second Brain notes.
                </li>
              ) : (
                filtered.map((item, idx) => {
                  const Icon = iconForItem(item, theme === "dark");
                  const isActive = idx === selectedIndex;
                  return (
                    <li
                      key={item.id}
                      role="option"
                      aria-selected={isActive}
                    >
                      <button
                        type="button"
                        data-testid={`cmdk-item-${item.id}`}
                        onMouseEnter={() => setSelectedIndex(idx)}
                        onClick={() => executeItem(item)}
                        className={
                          isActive
                            ? "w-full flex items-center justify-between gap-3 rounded-xl bg-studio-accent/15 border border-studio-accent/40 px-3 py-2.5 text-left"
                            : "w-full flex items-center justify-between gap-3 rounded-xl border border-transparent px-3 py-2.5 text-left hover:bg-studio-hover"
                        }
                      >
                        <div className="flex items-center gap-3 min-w-0">
                          <Icon
                            className={
                              isActive
                                ? "h-4 w-4 text-studio-accent-text shrink-0"
                                : "h-4 w-4 text-studio-muted shrink-0"
                            }
                            aria-hidden="true"
                          />
                          <div className="min-w-0">
                            <p className="text-sm font-medium text-studio-ink truncate">
                              {item.label}
                            </p>
                            <p className="text-xs text-studio-muted truncate">
                              {item.subtitle}
                            </p>
                          </div>
                        </div>
                        <span className="studio-pill text-[10px] shrink-0">
                          {item.category}
                        </span>
                      </button>
                    </li>
                  );
                })
              )}
            </ul>

            {/* Keyboard hint footer */}
            <div className="px-4 py-2 border-t border-studio-border bg-studio-elevated/60 flex items-center justify-between text-[11px] text-studio-muted">
              <span>Use ↑ ↓ and Enter to select</span>
              <span>Esc to close</span>
            </div>
          </div>
          </div>,
          document.body,
        )}
    </>
  );
}
