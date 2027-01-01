import { NextRequest } from "next/server";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import { GET as diagramProxyGet } from "@/app/api/v1/episodes/[episodeId]/diagram/route";
import { GET as graphProxyGet } from "@/app/api/v1/graph/route";
import {
  CommandPalette,
  filterCommandItems,
  type CommandPaletteItem,
} from "@/components/CommandPalette";
import { DiagramView } from "@/components/DiagramView";
import {
  buildClientFallbackDiagram,
  computeDiagramLayout,
  normalizeDiagramSpec,
  sanitizeDiagramText,
  serializeDiagramToSvg,
  type DiagramSpec,
} from "@/lib/diagram-layout";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn() }),
}));

describe("Phase 13 Pure-SVG Diagram Engine, Cmd+K Command Palette & Graph BFF Routes", () => {
  it("computes deterministic layouts across flowchart, tree, comparison, and timeline kinds", () => {
    const kinds: DiagramSpec["kind"][] = [
      "flowchart",
      "tree",
      "comparison",
      "timeline",
    ];

    for (const kind of kinds) {
      const spec: DiagramSpec = {
        kind,
        title: `Test ${kind} diagram`,
        nodes: [
          {
            id: "n1",
            label: "Hook Frame",
            group: "Act 1",
            detail: "Immediate visual tension",
            motionPrimitive: "dolly_dive",
            citations: ["B1"],
          },
          {
            id: "n2",
            label: "Cutaway Reveal",
            group: "Act 2",
            detail: "Animated shell slice",
            motionPrimitive: "boolean_cutaway",
            citations: ["B2"],
          },
          {
            id: "n3",
            label: "Final Payoff",
            group: "Act 3",
            detail: "Seamless loop closure",
            motionPrimitive: "orbit_reveal",
            citations: ["B3"],
          },
        ],
        edges: [
          { src: "n1", dst: "n2", label: "therefore" },
          { src: "n2", dst: "n3", label: "until" },
        ],
      };

      const layout = computeDiagramLayout(spec);
      expect(layout.width).toBeGreaterThanOrEqual(480);
      expect(layout.height).toBeGreaterThanOrEqual(200);
      expect(layout.nodes).toHaveLength(3);
      expect(layout.edges).toHaveLength(2);
      for (const node of layout.nodes) {
        expect(Number.isFinite(node.x)).toBe(true);
        expect(Number.isFinite(node.y)).toBe(true);
      }
      for (const edge of layout.edges) {
        expect(edge.pathD).toMatch(/^M \d+/);
      }

      const svgText = serializeDiagramToSvg(layout);
      expect(svgText).toContain('<svg xmlns="http://www.w3.org/2000/svg"');
      expect(svgText).not.toContain("https://");
      expect(svgText).not.toContain("<script");
    }
  });

  it("sanitizes untrusted HTML/XSS/URLs in DiagramSpec and escapes all React SVG output", () => {
    const rawMalicious = {
      kind: "flowchart",
      title: `<script>alert(1)</script>How Cutaways Work https://evil.example/x`,
      nodes: [
        {
          id: "b1",
          label: `<img src=x onerror=alert(1)>Beat One`,
          group: "<b>Hook</b>",
          detail: `javascript:alert(2) Explains cutaway`,
          motion_primitive: "boolean_cutaway",
          citations: ["B1"],
        },
        {
          id: "b2",
          label: "Beat Two & Payoff",
          group: "Payoff",
          detail: "Clean causal payoff",
        },
      ],
      edges: [{ src: "b1", dst: "b2", label: "<svg>causes" }],
    };

    const normalized = normalizeDiagramSpec(rawMalicious);
    expect(normalized).not.toBeNull();
    expect(normalized!.title).not.toContain("<script>");
    expect(normalized!.title).not.toContain("https://");
    expect(normalized!.nodes[0]!.label).not.toContain("<img");
    expect(normalized!.nodes[0]!.detail).not.toContain("javascript:");
    expect(sanitizeDiagramText("<script>x</script>hello", 40)).toBe("xhello");

    const html = renderToStaticMarkup(
      createElement(DiagramView, { spec: normalized! }),
    );
    expect(html).toContain("<svg");
    expect(html).toContain("Download .svg");
    expect(html).toContain("boolean_cutaway");
    expect(html).not.toContain("<script>");
    expect(html).not.toContain("onerror=");
    expect(html).not.toContain("style=");

    const fallback = buildClientFallbackDiagram({
      title: "Why Jet Engines Stay Cool",
      visualGrammars: ["exploded_assembly", "boolean_cutaway"],
    });
    expect(fallback.nodes.length).toBeGreaterThanOrEqual(4);
    expect(fallback.edges.length).toBe(fallback.nodes.length - 1);
  });

  it("filters CommandPalette items and renders accessible Cmd+K trigger without inline styles", () => {
    const sampleItems: CommandPaletteItem[] = [
      {
        id: "nav-create",
        label: "Create New Video",
        subtitle: "Guided 4-step creator",
        category: "Navigate",
        href: "/create",
      },
      {
        id: "vault-gpu",
        label: "RTX 3060 VRAM Budgeting",
        subtitle: "Second Brain · TechRadar Vault note",
        category: "Second Brain",
        href: "/create",
      },
      {
        id: "act-theme",
        label: "Toggle Light / Dark Theme",
        subtitle: "Switch appearance",
        category: "Actions",
        action: "toggle-theme",
      },
    ];

    expect(filterCommandItems(sampleItems, "")).toHaveLength(3);
    expect(filterCommandItems(sampleItems, "second brain")).toHaveLength(1);
    expect(filterCommandItems(sampleItems, "rtx 3060")[0]?.id).toBe("vault-gpu");
    expect(filterCommandItems(sampleItems, "dark")[0]?.id).toBe("act-theme");

    const html = renderToStaticMarkup(
      createElement(CommandPalette, { extraItems: sampleItems }),
    );
    expect(html).toContain('data-testid="cmdk-trigger"');
    expect(html).toContain("Quick Search...");
    expect(html).not.toContain("style=");
  });

  it("enforces auth & episodeId allowlist on /api/v1/episodes/[id]/diagram and /api/v1/graph", async () => {
    vi.stubEnv("VI_OWNER_LOGIN", "siddu@tailnet.ts.net");
    vi.stubEnv("VI_DEV_ALLOW_LOCAL_AUTH", "false");

    const unauthDiagram = new NextRequest(
      "http://127.0.0.1:18300/api/v1/episodes/ep-123/diagram",
    );
    expect(
      (
        await diagramProxyGet(unauthDiagram, {
          params: Promise.resolve({ episodeId: "ep-123" }),
        })
      ).status,
    ).toBe(401);

    const badIdDiagram = new NextRequest(
      "http://127.0.0.1:18300/api/v1/episodes/..evil/diagram",
      { headers: { "tailscale-user-login": "siddu@tailnet.ts.net" } },
    );
    expect(
      (
        await diagramProxyGet(badIdDiagram, {
          params: Promise.resolve({ episodeId: "..evil" }),
        })
      ).status,
    ).toBe(400);

    const unauthGraph = new NextRequest(
      "http://127.0.0.1:18300/api/v1/graph?q=heart",
    );
    expect((await graphProxyGet(unauthGraph)).status).toBe(401);

    vi.unstubAllEnvs();
  });
});
