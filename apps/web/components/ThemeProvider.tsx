"use client";

import { Moon, Sun } from "lucide-react";
import {
  createContext,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from "react";

export type StudioTheme = "dark" | "light";

const STORAGE_KEY = "vi-studio-theme";

interface ThemeContextValue {
  theme: StudioTheme;
  setTheme: (next: StudioTheme) => void;
  toggleTheme: () => void;
}

const ThemeContext = createContext<ThemeContextValue>({
  theme: "dark",
  setTheme: () => undefined,
  toggleTheme: () => undefined,
});

function applyDocumentTheme(next: StudioTheme): void {
  if (typeof document === "undefined") {
    return;
  }
  document.documentElement.dataset.theme = next;
  if (next === "dark") {
    document.documentElement.classList.add("dark");
    document.documentElement.classList.remove("light");
  } else {
    document.documentElement.classList.add("light");
    document.documentElement.classList.remove("dark");
  }
}

export function ThemeProvider({
  children,
  initialTheme = "dark",
}: {
  children: ReactNode;
  initialTheme?: StudioTheme;
}) {
  const [theme, setThemeState] = useState<StudioTheme>(initialTheme);

  useEffect(() => {
    let resolved: StudioTheme = initialTheme;
    try {
      const saved = window.localStorage.getItem(STORAGE_KEY);
      if (saved === "light" || saved === "dark") {
        resolved = saved;
      }
    } catch {
      // Ignore storage access errors in private browsing modes
    }
    setThemeState(resolved);
    applyDocumentTheme(resolved);
  }, [initialTheme]);

  function setTheme(next: StudioTheme) {
    setThemeState(next);
    applyDocumentTheme(next);
    try {
      window.localStorage.setItem(STORAGE_KEY, next);
    } catch {
      // Ignore storage quota or private mode failures
    }
  }

  function toggleTheme() {
    setTheme(theme === "dark" ? "light" : "dark");
  }

  return (
    <ThemeContext.Provider value={{ theme, setTheme, toggleTheme }}>
      {children}
    </ThemeContext.Provider>
  );
}

export function useStudioTheme(): ThemeContextValue {
  return useContext(ThemeContext);
}

export function ThemeToggleButton({ compact = false }: { compact?: boolean }) {
  const { theme, toggleTheme } = useStudioTheme();
  const isDark = theme === "dark";
  const nextLabel = isDark ? "Light mode" : "Dark mode";

  return (
    <button
      type="button"
      onClick={toggleTheme}
      data-testid={compact ? "theme-toggle-mobile" : "theme-toggle-desktop"}
      aria-label={`Switch to ${nextLabel}`}
      aria-pressed={!isDark}
      className={
        compact
          ? "inline-flex min-h-[40px] items-center gap-1.5 rounded-xl border border-studio-border bg-studio-panel px-3 py-2 text-xs font-medium text-studio-ink hover:bg-studio-hover transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-studio-accent"
          : "w-full inline-flex items-center justify-between gap-2 rounded-xl border border-studio-border bg-studio-elevated px-3 py-2.5 text-xs font-medium text-studio-ink hover:bg-studio-hover transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-studio-accent"
      }
    >
      <span className="inline-flex items-center gap-2">
        {isDark ? (
          <Sun className="h-4 w-4 text-studio-accent-text" aria-hidden="true" />
        ) : (
          <Moon className="h-4 w-4 text-studio-accent-text" aria-hidden="true" />
        )}
        <span>{isDark ? "Switch to Light" : "Switch to Dark"}</span>
      </span>
      {!compact && (
        <span className="rounded-md bg-studio-panel border border-studio-border px-1.5 py-0.5 text-[10px] text-studio-muted">
          {isDark ? "Dark" : "Light"}
        </span>
      )}
    </button>
  );
}
