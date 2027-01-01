/**
 * Pure deterministic layout engine for DiagramSpec (`flowchart`, `tree`, `comparison`, `timeline`).
 * Zero external npm dependencies; safe text sanitization; pure geometry output for React `<svg>`.
 */

export type DiagramKind = "flowchart" | "tree" | "comparison" | "timeline";

export interface DiagramNodeInput {
  id: string;
  label: string;
  group?: string | null;
  detail?: string | null;
  motionPrimitive?: string | null;
  citations?: string[];
}

export interface DiagramEdgeInput {
  src: string;
  dst: string;
  label?: string | null;
}

export interface DiagramSpec {
  kind: DiagramKind;
  title: string;
  nodes: DiagramNodeInput[];
  edges: DiagramEdgeInput[];
}

export interface PositionedDiagramNode extends DiagramNodeInput {
  x: number;
  y: number;
  width: number;
  height: number;
  cx: number;
  cy: number;
  lines: string[];
  layer: number;
}

export interface PositionedDiagramEdge extends DiagramEdgeInput {
  id: string;
  pathD: string;
  labelX: number;
  labelY: number;
}

export interface DiagramLayout {
  kind: DiagramKind;
  title: string;
  width: number;
  height: number;
  nodes: PositionedDiagramNode[];
  edges: PositionedDiagramEdge[];
}

const NODE_WIDTH = 176;
const NODE_HEIGHT = 68;
const COL_GAP = 56;
const ROW_GAP = 44;
const PAD_X = 36;
const PAD_Y = 36;

const URL_PATTERN = /https?:\/\/|javascript:|data:/i;
const HTML_TAG_PATTERN = /<[^>]*>/g;

export function sanitizeDiagramText(raw: unknown, maxLen: number): string {
  if (typeof raw !== "string") return "";
  const cleaned = raw
    .replace(HTML_TAG_PATTERN, "")
    .replace(URL_PATTERN, "")
    .replace(/[\x00-\x1f\x7f]/g, " ")
    .replace(/\s+/g, " ")
    .trim();
  return cleaned.slice(0, maxLen);
}

export function wrapLabelLines(label: string, maxCharsPerLine = 22): string[] {
  const safe = sanitizeDiagramText(label, 64);
  if (!safe) return ["Step"];
  const words = safe.split(" ");
  const lines: string[] = [];
  let current = "";
  for (const word of words) {
    const candidate = current ? `${current} ${word}` : word;
    if (candidate.length <= maxCharsPerLine) {
      current = candidate;
    } else {
      if (current) lines.push(current);
      current = word.slice(0, maxCharsPerLine);
    }
    if (lines.length >= 2) break;
  }
  if (current && lines.length < 2) {
    lines.push(current);
  }
  return lines.length > 0 ? lines : [safe.slice(0, maxCharsPerLine)];
}

export function normalizeDiagramSpec(raw: unknown): DiagramSpec | null {
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) return null;
  const obj = raw as Record<string, unknown>;
  const rawKind = typeof obj.kind === "string" ? obj.kind : "flowchart";
  const kind: DiagramKind =
    rawKind === "flowchart" ||
    rawKind === "tree" ||
    rawKind === "comparison" ||
    rawKind === "timeline"
      ? rawKind
      : "flowchart";

  const title =
    sanitizeDiagramText(obj.title, 80) || "Story Flow & 3D Beat Map";

  const rawNodes = Array.isArray(obj.nodes) ? obj.nodes : [];
  const seenIds = new Set<string>();
  const nodes: DiagramNodeInput[] = [];
  for (let i = 0; i < rawNodes.length && nodes.length < 12; i++) {
    const item = rawNodes[i];
    if (!item || typeof item !== "object" || Array.isArray(item)) continue;
    const rec = item as Record<string, unknown>;
    const rawId =
      typeof rec.id === "string"
        ? rec.id.toLowerCase().replace(/[^a-z0-9_]/g, "_").slice(0, 24)
        : `n_${i + 1}`;
    const id = rawId || `n_${i + 1}`;
    if (seenIds.has(id)) continue;
    seenIds.add(id);

    const label = sanitizeDiagramText(rec.label, 48) || `Beat ${i + 1}`;
    const group = sanitizeDiagramText(rec.group, 24) || null;
    const detail = sanitizeDiagramText(rec.detail ?? rec.narration, 220) || null;
    const motionPrimitive =
      sanitizeDiagramText(rec.motion_primitive ?? rec.motionPrimitive, 32) ||
      null;
    const citations = Array.isArray(rec.citations)
      ? rec.citations
          .filter((c): c is string => typeof c === "string")
          .map((c) => sanitizeDiagramText(c, 16))
          .filter(Boolean)
          .slice(0, 6)
      : [];

    nodes.push({ id, label, group, detail, motionPrimitive, citations });
  }

  if (nodes.length < 2) return null;

  const rawEdges = Array.isArray(obj.edges) ? obj.edges : [];
  const edges: DiagramEdgeInput[] = [];
  for (let i = 0; i < rawEdges.length && edges.length < 18; i++) {
    const item = rawEdges[i];
    if (!item || typeof item !== "object" || Array.isArray(item)) continue;
    const rec = item as Record<string, unknown>;
    const src =
      typeof rec.src === "string"
        ? rec.src.toLowerCase().replace(/[^a-z0-9_]/g, "_").slice(0, 24)
        : "";
    const dst =
      typeof rec.dst === "string"
        ? rec.dst.toLowerCase().replace(/[^a-z0-9_]/g, "_").slice(0, 24)
        : "";
    if (!src || !dst || src === dst || !seenIds.has(src) || !seenIds.has(dst)) {
      continue;
    }
    edges.push({
      src,
      dst,
      label: sanitizeDiagramText(rec.label, 24) || null,
    });
  }

  // Fallback linear chain if no valid edges were supplied
  if (edges.length === 0) {
    for (let i = 0; i < nodes.length - 1; i++) {
      edges.push({
        src: nodes[i]!.id,
        dst: nodes[i + 1]!.id,
        label: null,
      });
    }
  }

  return { kind, title, nodes, edges };
}

/**
 * Deterministic client fallback builder turning any episode's title, visual grammars,
 * or beats into a valid causal DiagramSpec when the API has no stored beat diagram yet.
 */
export function buildClientFallbackDiagram(params: {
  title: string;
  visualGrammars?: string[];
  beats?: {
    beatId?: string;
    label?: string;
    narration?: string;
    act?: string;
    motionPrimitive?: string;
  }[];
}): DiagramSpec {
  const safeTitle =
    sanitizeDiagramText(params.title, 72) || "Episode Story Flow";

  if (params.beats && params.beats.length >= 2) {
    const capped = params.beats.slice(0, 10);
    const nodes: DiagramNodeInput[] = capped.map((beat, idx) => ({
      id: `b_${idx + 1}`,
      label: sanitizeDiagramText(
        beat.label ?? beat.beatId ?? `Beat ${idx + 1}`,
        44,
      ),
      group: sanitizeDiagramText(beat.act ?? `Act ${Math.min(4, idx + 1)}`, 24),
      detail: sanitizeDiagramText(beat.narration ?? "", 220) || null,
      motionPrimitive: sanitizeDiagramText(beat.motionPrimitive ?? "", 32) || null,
      citations: [`B${idx + 1}`],
    }));
    const edges: DiagramEdgeInput[] = nodes.slice(0, -1).map((n, idx) => ({
      src: n.id,
      dst: nodes[idx + 1]!.id,
      label: idx === 0 ? "hook" : idx === nodes.length - 2 ? "payoff" : "causes",
    }));
    return { kind: "flowchart", title: safeTitle, nodes, edges };
  }

  const grammars =
    params.visualGrammars && params.visualGrammars.length > 0
      ? params.visualGrammars
      : ["dolly_dive", "boolean_cutaway", "orbit_reveal"];

  const defaultSteps: {
    id: string;
    label: string;
    group: string;
    detail: string;
    edgeLabel?: string;
  }[] = [
    {
      id: "hook",
      label: "0-2s Hook & Tension",
      group: "Hook",
      detail: `Immediate visual premise introducing ${safeTitle}.`,
      edgeLabel: "therefore",
    },
    {
      id: "mechanism",
      label: "3D Cutaway Reveal",
      group: "Mechanism",
      detail: "Animated shell reveal exposes internal cause-and-effect motion.",
      edgeLabel: "but",
    },
    {
      id: "escalation",
      label: "Causal Escalation",
      group: "Escalation",
      detail: "Visual pattern shift raises stakes with synced micro-Foley cues.",
      edgeLabel: "until",
    },
    {
      id: "payoff",
      label: "Twist & Seamless Loop",
      group: "Payoff",
      detail: "Pre-twist silence drop resolves the story and loops back to frame 0.",
    },
  ];

  const nodes: DiagramNodeInput[] = defaultSteps.map((step, idx) => ({
    id: step.id,
    label: step.label,
    group: step.group,
    detail: step.detail,
    motionPrimitive: sanitizeDiagramText(
      grammars[idx % grammars.length] ?? "orbit_reveal",
      32,
    ),
    citations: [`B${idx + 1}`],
  }));

  const edges: DiagramEdgeInput[] = defaultSteps.slice(0, -1).map((step, idx) => ({
    src: step.id,
    dst: defaultSteps[idx + 1]!.id,
    label: step.edgeLabel ?? null,
  }));

  return {
    kind: "flowchart",
    title: safeTitle,
    nodes,
    edges,
  };
}

function assignTopologicalLayers(
  nodes: DiagramNodeInput[],
  edges: DiagramEdgeInput[],
): Map<string, number> {
  const inDegree = new Map<string, number>();
  const outgoing = new Map<string, string[]>();
  for (const n of nodes) {
    inDegree.set(n.id, 0);
    outgoing.set(n.id, []);
  }
  for (const e of edges) {
    outgoing.get(e.src)?.push(e.dst);
    inDegree.set(e.dst, (inDegree.get(e.dst) ?? 0) + 1);
  }

  const layers = new Map<string, number>();
  const queue: string[] = [];
  for (const n of nodes) {
    if ((inDegree.get(n.id) ?? 0) === 0) {
      queue.push(n.id);
      layers.set(n.id, 0);
    }
  }
  if (queue.length === 0 && nodes[0]) {
    queue.push(nodes[0].id);
    layers.set(nodes[0].id, 0);
  }

  let head = 0;
  const maxSteps = nodes.length * 4;
  while (head < queue.length && head < maxSteps) {
    const curr = queue[head++]!;
    const currLayer = layers.get(curr) ?? 0;
    for (const next of outgoing.get(curr) ?? []) {
      const candidate = Math.min(nodes.length - 1, currLayer + 1);
      if (!layers.has(next) || candidate > (layers.get(next) ?? 0)) {
        layers.set(next, candidate);
        queue.push(next);
      }
    }
  }

  // Ensure any unreachable nodes still get deterministic layers
  let fallbackLayer = 0;
  for (const n of nodes) {
    if (!layers.has(n.id)) {
      layers.set(n.id, fallbackLayer++);
    }
  }
  return layers;
}

export function computeDiagramLayout(spec: DiagramSpec): DiagramLayout {
  const positions = new Map<string, PositionedDiagramNode>();
  let totalWidth = 720;
  let totalHeight = 260;

  if (spec.kind === "timeline") {
    // Horizontal milestone track (wraps into 2 rows if > 6 nodes)
    const perRow = Math.min(6, Math.max(2, spec.nodes.length));
    const rows = Math.ceil(spec.nodes.length / perRow);
    spec.nodes.forEach((node, idx) => {
      const row = Math.floor(idx / perRow);
      const col = idx % perRow;
      const x = PAD_X + col * (NODE_WIDTH + COL_GAP);
      const y = PAD_Y + row * (NODE_HEIGHT + ROW_GAP + 24);
      positions.set(node.id, {
        ...node,
        x,
        y,
        width: NODE_WIDTH,
        height: NODE_HEIGHT,
        cx: x + NODE_WIDTH / 2,
        cy: y + NODE_HEIGHT / 2,
        lines: wrapLabelLines(node.label),
        layer: col,
      });
    });
    totalWidth = PAD_X * 2 + perRow * NODE_WIDTH + (perRow - 1) * COL_GAP;
    totalHeight =
      PAD_Y * 2 + rows * NODE_HEIGHT + Math.max(0, rows - 1) * (ROW_GAP + 24);
  } else if (spec.kind === "comparison") {
    // Group into 2 or 3 aligned columns
    const groups = new Map<string, DiagramNodeInput[]>();
    spec.nodes.forEach((node, idx) => {
      const key = node.group || (idx % 2 === 0 ? "Option A" : "Option B");
      const bucket = groups.get(key) ?? [];
      bucket.push(node);
      groups.set(key, bucket);
    });
    const colKeys = Array.from(groups.keys());
    let maxRows = 1;
    colKeys.forEach((key, colIdx) => {
      const bucket = groups.get(key) ?? [];
      maxRows = Math.max(maxRows, bucket.length);
      bucket.forEach((node, rowIdx) => {
        const x = PAD_X + colIdx * (NODE_WIDTH + COL_GAP + 20);
        const y = PAD_Y + rowIdx * (NODE_HEIGHT + ROW_GAP);
        positions.set(node.id, {
          ...node,
          x,
          y,
          width: NODE_WIDTH,
          height: NODE_HEIGHT,
          cx: x + NODE_WIDTH / 2,
          cy: y + NODE_HEIGHT / 2,
          lines: wrapLabelLines(node.label),
          layer: colIdx,
        });
      });
    });
    totalWidth =
      PAD_X * 2 +
      colKeys.length * NODE_WIDTH +
      Math.max(0, colKeys.length - 1) * (COL_GAP + 20);
    totalHeight =
      PAD_Y * 2 + maxRows * NODE_HEIGHT + Math.max(0, maxRows - 1) * ROW_GAP;
  } else if (spec.kind === "tree") {
    // Top-down hierarchical layers
    const layerMap = assignTopologicalLayers(spec.nodes, spec.edges);
    const byLayer = new Map<number, DiagramNodeInput[]>();
    for (const node of spec.nodes) {
      const layer = layerMap.get(node.id) ?? 0;
      const bucket = byLayer.get(layer) ?? [];
      bucket.push(node);
      byLayer.set(layer, bucket);
    }
    const maxCols = Math.max(
      1,
      ...Array.from(byLayer.values()).map((b) => b.length),
    );
    const maxLayer = Math.max(0, ...Array.from(byLayer.keys()));
    totalWidth =
      PAD_X * 2 + maxCols * NODE_WIDTH + Math.max(0, maxCols - 1) * COL_GAP;
    totalHeight =
      PAD_Y * 2 +
      (maxLayer + 1) * NODE_HEIGHT +
      Math.max(0, maxLayer) * (ROW_GAP + 14);

    for (let layer = 0; layer <= maxLayer; layer++) {
      const bucket = byLayer.get(layer) ?? [];
      const rowWidth =
        bucket.length * NODE_WIDTH + Math.max(0, bucket.length - 1) * COL_GAP;
      const startX = Math.max(PAD_X, (totalWidth - rowWidth) / 2);
      bucket.forEach((node, colIdx) => {
        const x = Math.round(startX + colIdx * (NODE_WIDTH + COL_GAP));
        const y = PAD_Y + layer * (NODE_HEIGHT + ROW_GAP + 14);
        positions.set(node.id, {
          ...node,
          x,
          y,
          width: NODE_WIDTH,
          height: NODE_HEIGHT,
          cx: x + NODE_WIDTH / 2,
          cy: y + NODE_HEIGHT / 2,
          lines: wrapLabelLines(node.label),
          layer,
        });
      });
    }
  } else {
    // Default flowchart: compact left-to-right layered DAG (wraps gracefully if > 4 columns)
    const layerMap = assignTopologicalLayers(spec.nodes, spec.edges);
    const maxRawLayer = Math.max(0, ...Array.from(layerMap.values()));
    const isLongChain =
      maxRawLayer >= 4 && spec.nodes.length === maxRawLayer + 1;

    if (isLongChain) {
      const cols = 4;
      const rows = Math.ceil(spec.nodes.length / cols);
      spec.nodes.forEach((node, idx) => {
        const row = Math.floor(idx / cols);
        const col = idx % cols;
        const x = PAD_X + col * (NODE_WIDTH + COL_GAP);
        const y = PAD_Y + row * (NODE_HEIGHT + ROW_GAP + 16);
        positions.set(node.id, {
          ...node,
          x,
          y,
          width: NODE_WIDTH,
          height: NODE_HEIGHT,
          cx: x + NODE_WIDTH / 2,
          cy: y + NODE_HEIGHT / 2,
          lines: wrapLabelLines(node.label),
          layer: idx,
        });
      });
      totalWidth = PAD_X * 2 + cols * NODE_WIDTH + (cols - 1) * COL_GAP;
      totalHeight =
        PAD_Y * 2 +
        rows * NODE_HEIGHT +
        Math.max(0, rows - 1) * (ROW_GAP + 16);
    } else {
      const byLayer = new Map<number, DiagramNodeInput[]>();
      for (const node of spec.nodes) {
        const layer = layerMap.get(node.id) ?? 0;
        const bucket = byLayer.get(layer) ?? [];
        bucket.push(node);
        byLayer.set(layer, bucket);
      }
      const layerCount = maxRawLayer + 1;
      const maxRows = Math.max(
        1,
        ...Array.from(byLayer.values()).map((b) => b.length),
      );
      totalWidth =
        PAD_X * 2 +
        layerCount * NODE_WIDTH +
        Math.max(0, layerCount - 1) * COL_GAP;
      totalHeight =
        PAD_Y * 2 + maxRows * NODE_HEIGHT + Math.max(0, maxRows - 1) * ROW_GAP;

      for (let layer = 0; layer <= maxRawLayer; layer++) {
        const bucket = byLayer.get(layer) ?? [];
        const colHeight =
          bucket.length * NODE_HEIGHT + Math.max(0, bucket.length - 1) * ROW_GAP;
        const startY = Math.max(PAD_Y, (totalHeight - colHeight) / 2);
        bucket.forEach((node, rowIdx) => {
          const x = PAD_X + layer * (NODE_WIDTH + COL_GAP);
          const y = Math.round(startY + rowIdx * (NODE_HEIGHT + ROW_GAP));
          positions.set(node.id, {
            ...node,
            x,
            y,
            width: NODE_WIDTH,
            height: NODE_HEIGHT,
            cx: x + NODE_WIDTH / 2,
            cy: y + NODE_HEIGHT / 2,
            lines: wrapLabelLines(node.label),
            layer,
          });
        });
      }
    }
  }

  const positionedNodes = spec.nodes
    .map((n) => positions.get(n.id))
    .filter((n): n is PositionedDiagramNode => Boolean(n));

  const positionedEdges: PositionedDiagramEdge[] = [];
  for (let i = 0; i < spec.edges.length; i++) {
    const edge = spec.edges[i]!;
    const src = positions.get(edge.src);
    const dst = positions.get(edge.dst);
    if (!src || !dst) continue;

    let pathD: string;
    let labelX: number;
    let labelY: number;

    if (spec.kind === "tree") {
      const startX = src.cx;
      const startY = src.y + src.height;
      const endX = dst.cx;
      const endY = dst.y;
      const midY = Math.round((startY + endY) / 2);
      pathD = `M ${startX} ${startY} C ${startX} ${midY}, ${endX} ${midY}, ${endX} ${endY}`;
      labelX = Math.round((startX + endX) / 2);
      labelY = midY - 6;
    } else if (dst.x > src.x) {
      const startX = src.x + src.width;
      const startY = src.cy;
      const endX = dst.x;
      const endY = dst.cy;
      const midX = Math.round((startX + endX) / 2);
      pathD = `M ${startX} ${startY} C ${midX} ${startY}, ${midX} ${endY}, ${endX} ${endY}`;
      labelX = midX;
      labelY = Math.round((startY + endY) / 2) - 8;
    } else {
      // Wrapped row connector (bottom of src to top of dst)
      const startX = src.cx;
      const startY = src.y + src.height;
      const endX = dst.cx;
      const endY = dst.y;
      const midY = Math.round((startY + endY) / 2);
      pathD = `M ${startX} ${startY} C ${startX} ${midY}, ${endX} ${midY}, ${endX} ${endY}`;
      labelX = Math.round((startX + endX) / 2);
      labelY = midY - 6;
    }

    positionedEdges.push({
      ...edge,
      id: `e_${i}_${edge.src}_${edge.dst}`,
      pathD,
      labelX,
      labelY,
    });
  }

  return {
    kind: spec.kind,
    title: spec.title,
    width: Math.max(480, Math.round(totalWidth)),
    height: Math.max(200, Math.round(totalHeight)),
    nodes: positionedNodes,
    edges: positionedEdges,
  };
}

function escapeXml(value: string): string {
  return value
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&apos;");
}

/**
 * Serialize a pure offline standalone `.svg` file for local Blob download (zero external URLs).
 */
export function serializeDiagramToSvg(layout: DiagramLayout): string {
  const edgeMarkup = layout.edges
    .map((e) => {
      const labelEl = e.label
        ? `<text x="${e.labelX}" y="${e.labelY}" text-anchor="middle" font-family="ui-sans-serif, system-ui, sans-serif" font-size="11" fill="#94a3b8">${escapeXml(e.label)}</text>`
        : "";
      return `<path d="${e.pathD}" fill="none" stroke="#64748b" stroke-width="2" marker-end="url(#vi-arrow)" />${labelEl}`;
    })
    .join("");

  const nodeMarkup = layout.nodes
    .map((n) => {
      const groupBadge = n.group
        ? `<text x="${n.x + 12}" y="${n.y + 18}" font-family="ui-monospace, monospace" font-size="10" fill="#f59e0b">${escapeXml(n.group)}</text>`
        : "";
      const textLines = n.lines
        .map(
          (line, idx) =>
            `<text x="${n.x + 12}" y="${n.y + (n.group ? 36 : 30) + idx * 16}" font-family="ui-sans-serif, system-ui, sans-serif" font-size="12" font-weight="600" fill="#f8fafc">${escapeXml(line)}</text>`,
        )
        .join("");
      return `<g><rect x="${n.x}" y="${n.y}" width="${n.width}" height="${n.height}" rx="12" fill="#161922" stroke="#334155" stroke-width="1.5" />${groupBadge}${textLines}</g>`;
    })
    .join("");

  return [
    `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${layout.width} ${layout.height}" width="${layout.width}" height="${layout.height}">`,
    `<title>${escapeXml(layout.title)}</title>`,
    `<defs><marker id="vi-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M 0 1 L 10 5 L 0 9 z" fill="#64748b" /></marker></defs>`,
    `<rect width="${layout.width}" height="${layout.height}" rx="16" fill="#0e1014" />`,
    edgeMarkup,
    nodeMarkup,
    `</svg>`,
  ].join("");
}
