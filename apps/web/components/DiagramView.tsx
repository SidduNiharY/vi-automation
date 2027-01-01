"use client";

import { useState } from "react";
import { Download, Layers, Sparkles } from "lucide-react";
import {
  computeDiagramLayout,
  serializeDiagramToSvg,
  type DiagramSpec,
} from "@/lib/diagram-layout";

interface DiagramViewProps {
  spec: DiagramSpec;
  className?: string;
}

const KIND_LABELS: Record<DiagramSpec["kind"], string> = {
  flowchart: "Causal Flow",
  tree: "Concept Tree",
  comparison: "Comparison",
  timeline: "Beat Timeline",
};

export function DiagramView({ spec, className = "" }: DiagramViewProps) {
  const layout = computeDiagramLayout(spec);
  const [selectedNodeId, setSelectedNodeId] = useState<string>(
    layout.nodes[0]?.id ?? "",
  );
  const [downloadNotice, setDownloadNotice] = useState<string | null>(null);

  const selectedNode =
    layout.nodes.find((n) => n.id === selectedNodeId) ?? layout.nodes[0] ?? null;

  function handleDownloadSvg() {
    if (typeof window === "undefined" || typeof Blob === "undefined") return;
    try {
      const svgContent = serializeDiagramToSvg(layout);
      const blob = new Blob([svgContent], {
        type: "image/svg+xml;charset=utf-8",
      });
      const blobUrl = URL.createObjectURL(blob);
      const link = document.createElement("a");
      const safeName =
        layout.title
          .toLowerCase()
          .replace(/[^a-z0-9]+/g, "-")
          .replace(/^-|-$/g, "")
          .slice(0, 48) || "story-flow";
      link.href = blobUrl;
      link.download = `${safeName}.svg`;
      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);
      setTimeout(() => URL.revokeObjectURL(blobUrl), 1000);
      setDownloadNotice("Downloaded offline SVG");
      setTimeout(() => setDownloadNotice(null), 2000);
    } catch {
      setDownloadNotice("Unable to export SVG in this browser");
    }
  }

  return (
    <div
      data-testid="diagram-view"
      className={`space-y-4 ${className}`.trim()}
    >
      {/* Header bar */}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <span className="studio-pill-accent text-[11px]">
              <Layers className="h-3 w-3" aria-hidden="true" />
              <span>{KIND_LABELS[layout.kind]}</span>
            </span>
            <h3 className="text-sm font-semibold text-studio-ink truncate">
              {layout.title}
            </h3>
          </div>
          <p className="text-xs text-studio-muted mt-0.5">
            Click any beat node to inspect its narration and 3D motion primitive
          </p>
        </div>

        <div className="flex items-center gap-2 shrink-0">
          {downloadNotice && (
            <span className="text-[11px] text-studio-safe-text font-medium">
              {downloadNotice}
            </span>
          )}
          <button
            type="button"
            data-testid="btn-download-diagram-svg"
            onClick={handleDownloadSvg}
            className="studio-btn-secondary py-1.5 px-3 text-xs"
          >
            <Download className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Download .svg</span>
          </button>
        </div>
      </div>

      {/* Pure escaped React SVG Canvas (zero raw HTML injection, zero inline styles) */}
      <div className="rounded-xl border border-studio-border bg-studio-bg p-3 overflow-x-auto">
        <svg
          role="img"
          aria-label={`Story flow diagram: ${layout.title}`}
          viewBox={`0 0 ${layout.width} ${layout.height}`}
          className="w-full h-auto min-w-[460px] select-none motion-reduce:transition-none"
        >
          <defs>
            <marker
              id="vi-diagram-arrowhead"
              viewBox="0 0 10 10"
              refX="9"
              refY="5"
              markerWidth="6"
              markerHeight="6"
              orient="auto-start-reverse"
            >
              <path
                d="M 0 1 L 10 5 L 0 9 z"
                className="fill-studio-muted"
              />
            </marker>
          </defs>

          {/* Edges */}
          {layout.edges.map((edge) => (
            <g key={edge.id}>
              <path
                d={edge.pathD}
                fill="none"
                strokeWidth="2"
                markerEnd="url(#vi-diagram-arrowhead)"
                className="stroke-studio-border"
              />
              {edge.label && (
                <text
                  x={edge.labelX}
                  y={edge.labelY}
                  textAnchor="middle"
                  className="fill-studio-muted text-[10px] font-medium"
                >
                  {edge.label}
                </text>
              )}
            </g>
          ))}

          {/* Interactive Nodes */}
          {layout.nodes.map((node) => {
            const isSelected = node.id === selectedNode?.id;
            return (
              <g
                key={node.id}
                role="button"
                tabIndex={0}
                aria-label={`Inspect beat ${node.label}`}
                aria-pressed={isSelected}
                data-testid={`diagram-node-${node.id}`}
                onClick={() => setSelectedNodeId(node.id)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" || e.key === " ") {
                    e.preventDefault();
                    setSelectedNodeId(node.id);
                  }
                }}
                className="cursor-pointer focus:outline-none"
              >
                <rect
                  x={node.x}
                  y={node.y}
                  width={node.width}
                  height={node.height}
                  rx="12"
                  strokeWidth={isSelected ? "2" : "1.25"}
                  className={
                    isSelected
                      ? "fill-studio-panel stroke-studio-accent transition-colors motion-reduce:transition-none"
                      : "fill-studio-elevated stroke-studio-border hover:stroke-studio-accent transition-colors motion-reduce:transition-none"
                  }
                />
                {node.group && (
                  <text
                    x={node.x + 12}
                    y={node.y + 18}
                    className="fill-studio-accent-text text-[10px] font-mono font-semibold"
                  >
                    {node.group}
                  </text>
                )}
                {node.lines.map((line, lineIdx) => (
                  <text
                    key={`${node.id}-line-${lineIdx}`}
                    x={node.x + 12}
                    y={node.y + (node.group ? 36 : 30) + lineIdx * 16}
                    className="fill-studio-ink text-[12px] font-semibold"
                  >
                    {line}
                  </text>
                ))}
              </g>
            );
          })}
        </svg>
      </div>

      {/* Selected Node Inspector */}
      {selectedNode && (
        <div
          data-testid="diagram-node-inspector"
          className="studio-subcard p-4 space-y-2 text-xs"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-semibold text-studio-ink">
                {selectedNode.label}
              </span>
              {selectedNode.group && (
                <span className="studio-pill text-[11px]">
                  {selectedNode.group}
                </span>
              )}
            </div>
            {selectedNode.motionPrimitive && (
              <span className="studio-pill-accent text-[11px] font-mono">
                <Sparkles className="h-3 w-3" aria-hidden="true" />
                <span>{selectedNode.motionPrimitive}</span>
              </span>
            )}
          </div>
          {selectedNode.detail && (
            <p className="text-studio-muted leading-relaxed">
              {selectedNode.detail}
            </p>
          )}
          {selectedNode.citations && selectedNode.citations.length > 0 && (
            <div className="flex flex-wrap items-center gap-1.5 pt-1">
              {selectedNode.citations.map((cit) => (
                <span
                  key={`${selectedNode.id}-${cit}`}
                  className="studio-pill text-[10px] font-mono"
                >
                  {cit}
                </span>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
