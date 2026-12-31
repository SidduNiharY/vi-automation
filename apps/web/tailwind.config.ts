import type { Config } from "tailwindcss";

const config: Config = {
  content: [
    "./app/**/*.{ts,tsx}",
    "./components/**/*.{ts,tsx}",
    "./lib/**/*.{ts,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        studio: {
          bg: "rgb(var(--studio-bg) / <alpha-value>)",
          panel: "rgb(var(--studio-panel) / <alpha-value>)",
          elevated: "rgb(var(--studio-elevated) / <alpha-value>)",
          hover: "rgb(var(--studio-hover) / <alpha-value>)",
          border: "rgb(var(--studio-border) / <alpha-value>)",
          ink: "rgb(var(--studio-ink) / <alpha-value>)",
          muted: "rgb(var(--studio-muted) / <alpha-value>)",
          subtle: "rgb(var(--studio-subtle) / <alpha-value>)",
          accent: "rgb(var(--studio-accent) / <alpha-value>)",
          "accent-hover": "rgb(var(--studio-accent-hover) / <alpha-value>)",
          "accent-ink": "rgb(var(--studio-accent-ink) / <alpha-value>)",
          "accent-text": "rgb(var(--studio-accent-text) / <alpha-value>)",
          "safe-text": "rgb(var(--studio-safe-text) / <alpha-value>)",
          "safe-bg": "rgb(var(--studio-safe-bg) / <alpha-value>)",
          "safe-border": "rgb(var(--studio-safe-border) / <alpha-value>)",
          "danger-text": "rgb(var(--studio-danger-text) / <alpha-value>)",
          "danger-bg": "rgb(var(--studio-danger-bg) / <alpha-value>)",
          "danger-border": "rgb(var(--studio-danger-border) / <alpha-value>)",
          "info-text": "rgb(var(--studio-info-text) / <alpha-value>)",
          "info-bg": "rgb(var(--studio-info-bg) / <alpha-value>)",
          "info-border": "rgb(var(--studio-info-border) / <alpha-value>)",
        },
      },
      fontFamily: {
        sans: [
          "Inter",
          "ui-sans-serif",
          "-apple-system",
          "BlinkMacSystemFont",
          "Segoe UI",
          "Roboto",
          "sans-serif",
        ],
        mono: [
          "ui-monospace",
          "SFMono-Regular",
          "Menlo",
          "Monaco",
          "Consolas",
          "monospace",
        ],
      },
      boxShadow: {
        panel: "var(--studio-shadow)",
      },
    },
  },
  plugins: [],
};

export default config;
