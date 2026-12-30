"use client";

import { useState } from "react";
import {
  AlertTriangle,
  CalendarClock,
  Check,
  CheckCircle2,
  Copy,
  Eye,
  EyeOff,
  FileCheck2,
  Fingerprint,
  Monitor,
  Play,
  ShieldCheck,
  Smartphone,
  Sparkles,
  XCircle,
} from "lucide-react";
import type {
  PipelineStage,
  ReviewCandidate,
  TicketAction,
} from "@/lib/bff/studio-data";

interface ReviewWorkbenchProps {
  initialCandidates: ReviewCandidate[];
}

interface ArmedTicketState {
  ticketId: string;
  episodeId: string;
  artifactSha256: string;
  action: TicketAction;
  expiresAtIso: string;
}

interface RedeemedReceiptState {
  receiptId: string;
  ticketId: string;
  episodeId: string;
  newStage: PipelineStage;
  consumedAtIso: string;
}

const ACTION_LABELS: Record<TicketAction, string> = {
  approve_draft: "Approve Draft (Private / Outbox)",
  approve_scheduled: "Approve Scheduled (Jittered Window)",
  reject: "Reject & Quarantine Export",
};

const STAGE_LABELS: Record<PipelineStage, string> = {
  intake_verified: "Intake Verified",
  story_compiled: "Story Compiled",
  audio_aligned: "Audio Synced",
  rendered: "Rendered",
  qa_passed: "QA Passed",
  awaiting_ticket: "Ready",
  approved_draft: "Approved Draft",
  approved_scheduled: "Scheduled",
  rejected: "Rejected",
};

function formatGrammar(raw: string): string {
  return raw
    .replace(/_/g, " ")
    .replace(/\b\w/g, (ch) => ch.toUpperCase());
}

export function ReviewWorkbench({ initialCandidates }: ReviewWorkbenchProps) {
  const [candidates, setCandidates] =
    useState<ReviewCandidate[]>(initialCandidates);
  const [selectedId, setSelectedId] = useState<string>(
    initialCandidates[0]?.episodeId ?? "",
  );
  const [aspectMode, setAspectMode] = useState<"16:9" | "9:16">("9:16");
  const [showSafeZone, setShowSafeZone] = useState<boolean>(true);
  const [copiedSha, setCopiedSha] = useState<boolean>(false);
  const [armedTicket, setArmedTicket] = useState<ArmedTicketState | null>(null);
  const [receipt, setReceipt] = useState<RedeemedReceiptState | null>(null);
  const [statusMessage, setStatusMessage] = useState<string | null>(null);
  const [isBusy, setIsBusy] = useState<boolean>(false);

  const active =
    candidates.find((item) => item.episodeId === selectedId) ?? candidates[0];

  if (!active) {
    return (
      <section className="studio-card p-8 text-center">
        <p className="text-sm text-zinc-400">
          No rendered episodes awaiting review in the outbox.
        </p>
      </section>
    );
  }

  async function handleCopySha() {
    if (!active || typeof navigator === "undefined" || !navigator.clipboard) {
      return;
    }
    try {
      await navigator.clipboard.writeText(active.artifactSha256);
      setCopiedSha(true);
      setTimeout(() => setCopiedSha(false), 1800);
    } catch {
      // Ignore clipboard failures in restricted contexts
    }
  }

  async function handleStepOneArmTicket(action: TicketAction) {
    if (!active) return;
    setIsBusy(true);
    setStatusMessage(null);
    setReceipt(null);
    try {
      const res = await fetch("/api/tickets/mint", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          episodeId: active.episodeId,
          artifactSha256: active.artifactSha256,
          action,
        }),
      });
      const payload = (await res.json()) as {
        ticketId?: string;
        episodeId?: string;
        artifactSha256?: string;
        action?: TicketAction;
        expiresAtIso?: string;
        detail?: string;
      };
      if (!res.ok || !payload.ticketId || !payload.expiresAtIso) {
        setStatusMessage(
          payload.detail ?? `Ticket mint failed with HTTP ${res.status}`,
        );
        return;
      }
      setArmedTicket({
        ticketId: payload.ticketId,
        episodeId: active.episodeId,
        artifactSha256: active.artifactSha256,
        action,
        expiresAtIso: payload.expiresAtIso,
      });
    } catch {
      setStatusMessage("Network error communicating with vi-web BFF.");
    } finally {
      setIsBusy(false);
    }
  }

  async function handleStepTwoRedeemTicket() {
    if (!armedTicket) return;
    setIsBusy(true);
    setStatusMessage(null);
    try {
      const res = await fetch("/api/tickets/redeem", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          ticketId: armedTicket.ticketId,
          episodeId: armedTicket.episodeId,
          artifactSha256: armedTicket.artifactSha256,
          action: armedTicket.action,
        }),
      });
      const payload = (await res.json()) as {
        receiptId?: string;
        ticketId?: string;
        episodeId?: string;
        newStage?: PipelineStage;
        consumedAtIso?: string;
        detail?: string;
      };
      if (!res.ok || !payload.receiptId || !payload.newStage) {
        setStatusMessage(
          payload.detail ?? `Ticket redemption rejected (HTTP ${res.status})`,
        );
        return;
      }

      const nextStage = payload.newStage;
      setCandidates((prev) =>
        prev.map((ep) =>
          ep.episodeId === armedTicket.episodeId
            ? { ...ep, stage: nextStage }
            : ep,
        ),
      );
      setReceipt({
        receiptId: payload.receiptId,
        ticketId: armedTicket.ticketId,
        episodeId: armedTicket.episodeId,
        newStage: nextStage,
        consumedAtIso: payload.consumedAtIso ?? new Date().toISOString(),
      });
      setArmedTicket(null);
    } catch {
      setStatusMessage("Network error redeeming confirmation ticket.");
    } finally {
      setIsBusy(false);
    }
  }

  const passedQaCount = active.qaLayers.filter((l) => l.passed).length;

  return (
    <div className="space-y-8">
      {/* Compact Episode Switcher */}
      <section aria-labelledby="inbox-heading" className="space-y-3">
        <div className="flex items-center justify-between">
          <h2
            id="inbox-heading"
            className="text-sm font-medium text-zinc-300"
          >
            Outbox Queue ({candidates.length})
          </h2>
          <span className="text-xs text-zinc-400">
            Select an episode to preview and sign off
          </span>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
          {candidates.map((ep) => {
            const isSelected = ep.episodeId === active.episodeId;
            return (
              <button
                key={ep.episodeId}
                type="button"
                onClick={() => {
                  setSelectedId(ep.episodeId);
                  setArmedTicket(null);
                  setReceipt(null);
                  setStatusMessage(null);
                }}
                className={
                  isSelected
                    ? "text-left rounded-2xl border border-amber-400/50 bg-studio-panel p-4 shadow-panel ring-1 ring-amber-400/20 transition-all focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-400"
                    : "text-left rounded-2xl border border-white/[0.07] bg-studio-panel/60 p-4 hover:bg-studio-panel hover:border-white/[0.14] transition-all focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-400"
                }
              >
                <div className="flex items-center justify-between gap-2 mb-2">
                  <span className="text-xs font-medium text-amber-400 truncate">
                    {ep.profileLabel}
                  </span>
                  <span className="shrink-0 rounded-full bg-white/[0.06] px-2 py-0.5 text-[11px] font-medium text-zinc-200">
                    {STAGE_LABELS[ep.stage]}
                  </span>
                </div>
                <p className="text-sm font-medium text-zinc-100 line-clamp-2 leading-snug">
                  {ep.title}
                </p>
                <div className="mt-3 flex items-center justify-between text-[11px] text-zinc-400 tabular-nums">
                  <span>
                    16:9 ({ep.formats.longForm16x9.durationSec}s) · 9:16 (
                    {ep.formats.short9x16.durationSec}s)
                  </span>
                  <span className="font-mono">{ep.artifactSha256.slice(0, 8)}</span>
                </div>
              </button>
            );
          })}
        </div>
      </section>

      {/* Main Split: Studio Preview Stage (7 cols) + Approval & Trust Panel (5 cols) */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
        {/* Preview Stage */}
        <section
          aria-labelledby="player-heading"
          className="lg:col-span-7 studio-card overflow-hidden"
        >
          <div className="px-5 py-4 border-b border-white/[0.06] flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2
                id="player-heading"
                className="text-sm font-semibold text-zinc-100"
              >
                Master Preview
              </h2>
              <p className="text-xs text-zinc-400">
                Native multi-format composition · 60fps CFR
              </p>
            </div>

            {/* Segmented Aspect Ratio Switch */}
            <div className="inline-flex items-center rounded-xl bg-studio-bg p-1 border border-white/[0.08]">
              <button
                type="button"
                onClick={() => setAspectMode("9:16")}
                aria-pressed={aspectMode === "9:16"}
                className={
                  aspectMode === "9:16"
                    ? "inline-flex items-center gap-1.5 rounded-lg bg-white/[0.1] px-3 py-1.5 text-xs font-medium text-zinc-50 transition-colors"
                    : "inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium text-zinc-400 hover:text-zinc-200 transition-colors"
                }
              >
                <Smartphone className="h-3.5 w-3.5" aria-hidden="true" />
                <span>9:16 Short</span>
              </button>
              <button
                type="button"
                onClick={() => setAspectMode("16:9")}
                aria-pressed={aspectMode === "16:9"}
                className={
                  aspectMode === "16:9"
                    ? "inline-flex items-center gap-1.5 rounded-lg bg-white/[0.1] px-3 py-1.5 text-xs font-medium text-zinc-50 transition-colors"
                    : "inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium text-zinc-400 hover:text-zinc-200 transition-colors"
                }
              >
                <Monitor className="h-3.5 w-3.5" aria-hidden="true" />
                <span>16:9 Long</span>
              </button>
            </div>
          </div>

          {/* Cinema Canvas */}
          <div className="p-6 bg-studio-bg/70 flex flex-col items-center justify-center min-h-[430px]">
            {aspectMode === "16:9" ? (
              <div
                data-testid="studio-player-16x9"
                className="w-full aspect-video rounded-xl border border-white/[0.1] bg-gradient-to-br from-zinc-900 via-zinc-950 to-black relative overflow-hidden flex flex-col justify-between p-5"
              >
                <div className="flex items-center justify-between text-[11px] font-mono text-zinc-400">
                  <span className="inline-flex items-center gap-1.5 text-zinc-200">
                    <span className="h-2 w-2 rounded-full bg-amber-400" aria-hidden="true" />
                    1920×1080 · 60fps
                  </span>
                  <span>
                    {active.formats.longForm16x9.lufs.toFixed(1)} LUFS ·{" "}
                    {active.formats.longForm16x9.truePeakDbtp.toFixed(1)} dBTP
                  </span>
                </div>

                <div className="my-auto text-center space-y-2.5 max-w-lg mx-auto">
                  <span className="inline-block text-[11px] font-medium uppercase tracking-widest text-amber-400">
                    {active.profileLabel}
                  </span>
                  <p className="text-lg sm:text-xl font-semibold text-zinc-50 leading-snug">
                    {active.title}
                  </p>
                  <div className="flex flex-wrap justify-center gap-1.5 pt-1">
                    {active.visualGrammars.map((vg) => (
                      <span
                        key={vg}
                        className="rounded-md bg-white/[0.06] px-2 py-0.5 text-[11px] text-zinc-300"
                      >
                        {formatGrammar(vg)}
                      </span>
                    ))}
                  </div>
                </div>

                {/* Clean Mock Transport Strip */}
                <div className="flex items-center gap-3 rounded-lg bg-black/60 border border-white/[0.08] px-3 py-2">
                  <Play className="h-3.5 w-3.5 text-amber-400 shrink-0" aria-hidden="true" />
                  <div className="h-1 flex-1 rounded-full bg-white/[0.12] overflow-hidden">
                    <div className="h-full w-1/3 rounded-full bg-amber-400" />
                  </div>
                  <span className="font-mono text-[11px] text-zinc-400 tabular-nums">
                    00:00 / 0{Math.floor(active.formats.longForm16x9.durationSec / 60)}:
                    {String(active.formats.longForm16x9.durationSec % 60).padStart(2, "0")}
                  </span>
                </div>
              </div>
            ) : (
              <div
                data-testid="studio-player-9x16"
                className="w-64 sm:w-[272px] aspect-[9/16] rounded-[28px] border-2 border-white/[0.14] bg-gradient-to-b from-zinc-900 via-zinc-950 to-black relative overflow-hidden flex flex-col justify-between p-4 shadow-2xl"
              >
                {/* Top phone notch + specs */}
                <div className="space-y-2">
                  <div className="mx-auto h-1.5 w-14 rounded-full bg-white/[0.15]" />
                  <div className="flex items-center justify-between font-mono text-[10px] text-zinc-400">
                    <span>1080×1920</span>
                    <span>{active.formats.short9x16.durationSec}s · 60fps</span>
                  </div>
                </div>

                {/* Center preview + optional safe-zone overlay */}
                {showSafeZone ? (
                  <div
                    data-testid="vertical-safe-zone-guide"
                    className="rounded-xl border border-dashed border-emerald-400/50 bg-emerald-500/[0.06] p-3 my-auto space-y-2"
                  >
                    <span className="inline-block font-mono text-[10px] text-emerald-300">
                      SAFE ZONE · y ≤ 1248px
                    </span>
                    <p className="text-xs font-semibold text-zinc-100 leading-snug">
                      {active.title}
                    </p>
                    <p className="font-mono text-[10px] text-zinc-400">
                      Caption Y: {active.formats.short9x16.captionMaxY}px (Clear)
                    </p>
                  </div>
                ) : (
                  <div className="my-auto text-center space-y-2 px-2">
                    <span className="text-[10px] uppercase tracking-wider text-amber-400 font-medium">
                      {active.profileLabel}
                    </span>
                    <p className="text-sm font-semibold text-zinc-100 leading-snug">
                      {active.title}
                    </p>
                  </div>
                )}

                {/* Bottom platform UI exclusion zone */}
                <div className="space-y-2">
                  {showSafeZone && (
                    <div className="rounded-lg bg-white/[0.04] border border-white/[0.08] px-2.5 py-1.5 text-center font-mono text-[10px] text-zinc-400">
                      Shorts / Reels UI Zone (&gt; 1248px)
                    </div>
                  )}
                  <div className="flex items-center gap-2 rounded-lg bg-black/70 border border-white/[0.08] px-2.5 py-1.5">
                    <Play className="h-3 w-3 text-amber-400 shrink-0" aria-hidden="true" />
                    <div className="h-1 flex-1 rounded-full bg-white/[0.12] overflow-hidden">
                      <div className="h-full w-2/5 rounded-full bg-amber-400" />
                    </div>
                    <span className="font-mono text-[10px] text-zinc-400">
                      {active.formats.short9x16.durationSec}s
                    </span>
                  </div>
                </div>
              </div>
            )}
          </div>

          {/* Stage Footer Bar */}
          <div className="px-5 py-3.5 border-t border-white/[0.06] flex flex-wrap items-center justify-between gap-2 text-xs">
            <span className="inline-flex items-center gap-1.5 text-emerald-300 font-medium">
              <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
              <span>{active.formats.short9x16.safeZoneStatus}</span>
            </span>
            {aspectMode === "9:16" && (
              <button
                type="button"
                onClick={() => setShowSafeZone((prev) => !prev)}
                className="inline-flex items-center gap-1.5 rounded-lg border border-white/[0.08] bg-studio-elevated px-2.5 py-1 text-xs text-zinc-200 hover:bg-studio-hover transition-colors"
              >
                {showSafeZone ? (
                  <>
                    <EyeOff className="h-3.5 w-3.5 text-zinc-400" aria-hidden="true" />
                    <span>Hide Safe Zone</span>
                  </>
                ) : (
                  <>
                    <Eye className="h-3.5 w-3.5 text-zinc-400" aria-hidden="true" />
                    <span>Show Safe Zone</span>
                  </>
                )}
              </button>
            )}
          </div>
        </section>

        {/* Right Column: Two-Step Approval + Seal + Disclosure */}
        <section
          aria-labelledby="ticket-heading"
          className="lg:col-span-5 studio-card p-5 space-y-5"
        >
          <div>
            <h2
              id="ticket-heading"
              className="text-sm font-semibold text-zinc-100"
            >
              Release &amp; Integrity Sign-Off
            </h2>
            <p className="text-xs text-zinc-400 mt-0.5">
              Requires a single-use confirmation ticket + exact MP4 SHA-256 match
            </p>
          </div>

          {/* Two-Step Approval Actions */}
          <div className="studio-subcard p-4 space-y-3.5">
            <div className="flex items-center justify-between text-xs">
              <span className="font-medium text-zinc-200">
                Step 1 · Choose Action
              </span>
              <span className="font-mono text-[11px] text-zinc-400">
                Ticket TTL 60s
              </span>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
              <button
                type="button"
                disabled={isBusy}
                data-testid="btn-approve-draft"
                onClick={() => handleStepOneArmTicket("approve_draft")}
                className="inline-flex items-center justify-center gap-1.5 rounded-xl border border-emerald-400/35 bg-emerald-500/15 px-3 py-2.5 text-xs font-semibold text-emerald-200 hover:bg-emerald-500/25 disabled:opacity-50 transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald-400"
              >
                <CheckCircle2 className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                <span>Approve Draft</span>
              </button>
              <button
                type="button"
                disabled={isBusy}
                data-testid="btn-approve-scheduled"
                onClick={() => handleStepOneArmTicket("approve_scheduled")}
                className="inline-flex items-center justify-center gap-1.5 rounded-xl border border-amber-400/35 bg-amber-500/15 px-3 py-2.5 text-xs font-semibold text-amber-200 hover:bg-amber-500/25 disabled:opacity-50 transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-400"
              >
                <CalendarClock className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                <span>Approve Scheduled</span>
              </button>
              <button
                type="button"
                disabled={isBusy}
                data-testid="btn-reject"
                onClick={() => handleStepOneArmTicket("reject")}
                className="inline-flex items-center justify-center gap-1.5 rounded-xl border border-rose-400/35 bg-rose-500/15 px-3 py-2.5 text-xs font-semibold text-rose-200 hover:bg-rose-500/25 disabled:opacity-50 transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-rose-400"
              >
                <XCircle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                <span>Reject</span>
              </button>
            </div>

            {armedTicket && (
              <div
                data-testid="step-two-confirmation-box"
                className="rounded-xl border border-amber-400/45 bg-studio-bg p-4 space-y-3"
              >
                <div className="flex items-center justify-between gap-2 text-xs">
                  <span className="font-semibold text-amber-300">
                    Step 2 · Confirm Ticket
                  </span>
                  <span className="font-mono text-[11px] text-zinc-400">
                    {armedTicket.ticketId}
                  </span>
                </div>
                <p className="text-xs text-zinc-200">
                  {ACTION_LABELS[armedTicket.action]}
                </p>
                <div className="flex items-center gap-2 pt-1">
                  <button
                    type="button"
                    disabled={isBusy}
                    data-testid="btn-confirm-ticket"
                    onClick={handleStepTwoRedeemTicket}
                    className="flex-1 rounded-lg bg-amber-500 px-3 py-2 text-xs font-semibold text-zinc-950 hover:bg-amber-400 disabled:opacity-50 transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-300"
                  >
                    Confirm &amp; Execute
                  </button>
                  <button
                    type="button"
                    disabled={isBusy}
                    onClick={() => setArmedTicket(null)}
                    className="rounded-lg border border-white/[0.1] bg-studio-elevated px-3 py-2 text-xs text-zinc-300 hover:bg-studio-hover"
                  >
                    Cancel
                  </button>
                </div>
              </div>
            )}

            {receipt && (
              <div
                data-testid="ticket-receipt-banner"
                className="rounded-xl border border-emerald-400/35 bg-emerald-500/10 p-3 text-xs text-emerald-200 space-y-1"
              >
                <div className="font-semibold flex items-center gap-1.5">
                  <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Committed: {receipt.receiptId}</span>
                </div>
                <div className="font-mono text-[11px] text-emerald-300/90">
                  Ticket {receipt.ticketId} consumed · Stage: {STAGE_LABELS[receipt.newStage]}
                </div>
              </div>
            )}

            {statusMessage && (
              <div
                role="alert"
                className="rounded-xl border border-rose-400/40 bg-rose-500/10 p-3 text-xs text-rose-200 flex items-start gap-2"
              >
                <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5" aria-hidden="true" />
                <span>{statusMessage}</span>
              </div>
            )}
          </div>

          {/* SHA-256 Seal */}
          <div className="studio-subcard p-3.5 space-y-2">
            <div className="flex items-center justify-between text-xs">
              <span className="inline-flex items-center gap-1.5 font-medium text-zinc-200">
                <Fingerprint className="h-3.5 w-3.5 text-amber-400" aria-hidden="true" />
                <span>MP4 SHA-256 Seal</span>
              </span>
              <button
                type="button"
                onClick={handleCopySha}
                className="inline-flex items-center gap-1 text-[11px] text-zinc-400 hover:text-zinc-100 transition-colors"
              >
                {copiedSha ? (
                  <>
                    <Check className="h-3 w-3 text-emerald-400" aria-hidden="true" />
                    <span className="text-emerald-300">Copied</span>
                  </>
                ) : (
                  <>
                    <Copy className="h-3 w-3" aria-hidden="true" />
                    <span>Copy</span>
                  </>
                )}
              </button>
            </div>
            <p
              data-testid="artifact-sha256"
              className="break-all font-mono text-[11px] text-zinc-400 leading-relaxed"
            >
              {active.artifactSha256}
            </p>
          </div>

          {/* Synthetic Media Disclosure */}
          <div className="studio-subcard p-3.5 space-y-2.5">
            <div className="flex items-center justify-between gap-2">
              <span className="inline-flex items-center gap-1.5 text-xs font-medium text-zinc-200">
                <Sparkles className="h-3.5 w-3.5 text-zinc-400" aria-hidden="true" />
                <span>AI Disclosure</span>
              </span>
              <span
                data-testid="synthetic-disclosure-badge"
                className={
                  active.syntheticMediaDisclosure.containsRealisticSyntheticMedia
                    ? "rounded-full bg-amber-500/15 border border-amber-400/30 px-2 py-0.5 text-[11px] font-medium text-amber-300"
                    : "rounded-full bg-emerald-500/15 border border-emerald-400/25 px-2 py-0.5 text-[11px] font-medium text-emerald-300"
                }
              >
                {active.syntheticMediaDisclosure.containsRealisticSyntheticMedia
                  ? "Disclosure Required"
                  : "Stylized / Diagram"}
              </span>
            </div>
            <div className="grid grid-cols-3 gap-2 text-center text-[11px]">
              <div className="rounded-lg bg-studio-bg py-2 px-1 border border-white/[0.05]">
                <span className="text-zinc-400 block">YouTube</span>
                <span className="font-mono text-zinc-100 font-medium">
                  {active.syntheticMediaDisclosure.youtubeContainsSyntheticMedia ? "Flagged" : "Clear"}
                </span>
              </div>
              <div className="rounded-lg bg-studio-bg py-2 px-1 border border-white/[0.05]">
                <span className="text-zinc-400 block">Instagram</span>
                <span className="font-mono text-zinc-100 font-medium">
                  {active.syntheticMediaDisclosure.instagramIsAiGenerated ? "Flagged" : "Clear"}
                </span>
              </div>
              <div className="rounded-lg bg-studio-bg py-2 px-1 border border-white/[0.05]">
                <span className="text-zinc-400 block">C2PA</span>
                <span className="font-mono text-emerald-300 font-medium">
                  {active.syntheticMediaDisclosure.c2paMetadataPreserved ? "Intact" : "Missing"}
                </span>
              </div>
            </div>
            <p className="text-xs text-zinc-400 leading-relaxed">
              {active.syntheticMediaDisclosure.rationale}
            </p>
          </div>
        </section>
      </div>

      {/* Automated QA Summary */}
      <section aria-labelledby="qa-layers-heading" className="studio-card p-6 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2
              id="qa-layers-heading"
              className="text-sm font-semibold text-zinc-100"
            >
              Automated Quality Checks
            </h2>
            <p className="text-xs text-zinc-400 mt-0.5">
              Technical, audio loudness, safe-zone, and originality verification
            </p>
          </div>
          <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-500/10 border border-emerald-400/20 px-2.5 py-1 text-xs font-medium text-emerald-300">
            <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
            {passedQaCount} / {active.qaLayers.length} Passed
          </span>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
          {active.qaLayers.map((layer) => (
            <div
              key={layer.gateId}
              className="studio-subcard p-3.5 flex flex-col justify-between gap-2.5"
            >
              <div className="space-y-1.5">
                <div className="flex items-center justify-between">
                  <span className="font-mono text-[11px] text-zinc-400">
                    Layer {layer.layer}
                  </span>
                  {layer.passed ? (
                    <CheckCircle2 className="h-4 w-4 text-emerald-400" aria-label="Pass" />
                  ) : (
                    <XCircle className="h-4 w-4 text-rose-400" aria-label="Fail" />
                  )}
                </div>
                <h3 className="text-xs font-semibold text-zinc-100">
                  {layer.title}
                </h3>
                <p className="text-xs text-zinc-400 leading-relaxed">
                  {layer.summary}
                </p>
              </div>
              <p className="border-t border-white/[0.06] pt-2 font-mono text-[11px] text-zinc-300">
                {layer.metrics}
              </p>
            </div>
          ))}
        </div>
      </section>

      {/* Commercial License Ledger */}
      <section aria-labelledby="license-ledger-heading" className="studio-card overflow-hidden">
        <div className="px-6 py-4 border-b border-white/[0.06] flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <FileCheck2 className="h-4 w-4 text-emerald-400" aria-hidden="true" />
            <div>
              <h2
                id="license-ledger-heading"
                className="text-sm font-semibold text-zinc-100"
              >
                VSEC-39 Commercial License &amp; Attribution Ledger
              </h2>
              <p className="text-xs text-zinc-400">
                100% cleared commercial assets · Zero Content ID claims
              </p>
            </div>
          </div>
          <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-500/10 border border-emerald-400/20 px-2.5 py-1 text-xs font-medium text-emerald-300">
            <ShieldCheck className="h-3.5 w-3.5" aria-hidden="true" />
            Monetization Safe
          </span>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-white/[0.06] text-zinc-400 bg-white/[0.015]">
                <th className="py-3 pl-6 pr-4 font-medium">Role</th>
                <th className="py-3 pr-4 font-medium">Engine / Source</th>
                <th className="py-3 pr-4 font-medium">License</th>
                <th className="py-3 pr-4 font-medium">SHA-256</th>
                <th className="py-3 pr-6 font-medium">Attribution</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-white/[0.05] text-zinc-200">
              {active.licenseLedger.map((row) => (
                <tr key={row.assetId} className="hover:bg-white/[0.02] transition-colors">
                  <td className="py-3 pl-6 pr-4 capitalize font-medium text-zinc-100">
                    {row.role}
                  </td>
                  <td className="py-3 pr-4 text-zinc-300">{row.sourceOrModel}</td>
                  <td className="py-3 pr-4">
                    <span className="rounded-md bg-emerald-500/10 border border-emerald-400/20 px-2 py-0.5 font-mono text-[11px] text-emerald-300">
                      {row.licenseCode}
                    </span>
                  </td>
                  <td className="py-3 pr-4 font-mono text-[11px] text-zinc-400">
                    {row.sha256Prefix}…
                  </td>
                  <td className="py-3 pr-6 text-zinc-400">
                    {row.attributionLine ?? "None required"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
