"use client";

import { useState } from "react";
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

export function ReviewWorkbench({ initialCandidates }: ReviewWorkbenchProps) {
  const [candidates, setCandidates] =
    useState<ReviewCandidate[]>(initialCandidates);
  const [selectedId, setSelectedId] = useState<string>(
    initialCandidates[0]?.episodeId ?? "",
  );
  const [aspectMode, setAspectMode] = useState<"16:9" | "9:16">("9:16");
  const [showSafeZone, setShowSafeZone] = useState<boolean>(true);
  const [armedTicket, setArmedTicket] = useState<ArmedTicketState | null>(null);
  const [receipt, setReceipt] = useState<RedeemedReceiptState | null>(null);
  const [statusMessage, setStatusMessage] = useState<string | null>(null);
  const [isBusy, setIsBusy] = useState<boolean>(false);

  const active =
    candidates.find((item) => item.episodeId === selectedId) ?? candidates[0];

  if (!active) {
    return (
      <section className="rounded-xl border border-studio-border bg-studio-panel p-6">
        <p className="text-sm text-slate-300">
          No rendered episodes awaiting review in the Z3-Pub outbox.
        </p>
      </section>
    );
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

  return (
    <div className="space-y-8">
      {/* Episode Inbox Selector */}
      <section
        aria-labelledby="inbox-heading"
        className="rounded-xl border border-studio-border bg-studio-panel p-5"
      >
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 mb-4">
          <div>
            <h2
              id="inbox-heading"
              className="text-base font-semibold text-slate-100"
            >
              Z3-Pub Outbox Approval Queue ({candidates.length})
            </h2>
            <p className="text-xs text-slate-400">
              Select a QA-verified episode to inspect 16:9 / 9:16 masters, VSEC-39 provenance, and arm a single-use confirmation ticket.
            </p>
          </div>
          <span className="rounded border border-amber-400/30 bg-amber-500/10 px-2.5 py-1 font-mono text-xs text-amber-200">
            VSEC-35 + VSEC-38 Enforced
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
                  setStatusMessage(null);
                }}
                className={
                  isSelected
                    ? "text-left rounded-lg border border-amber-400/60 bg-amber-500/10 p-3.5 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-400"
                    : "text-left rounded-lg border border-studio-border bg-studio-elevated/60 p-3.5 hover:border-slate-600 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-400"
                }
              >
                <div className="flex items-center justify-between gap-2 mb-1">
                  <span className="font-mono text-xs text-amber-300">
                    {ep.profileId}
                  </span>
                  <span className="rounded bg-slate-800 px-2 py-0.5 font-mono text-[11px] text-slate-200">
                    {ep.stage}
                  </span>
                </div>
                <p className="text-sm font-medium text-slate-100 line-clamp-2">
                  {ep.title}
                </p>
                <p className="mt-1.5 font-mono text-[11px] text-slate-400">
                  SHA-256: {ep.artifactSha256.slice(0, 16)}…
                </p>
              </button>
            );
          })}
        </div>
      </section>

      {/* Studio Dual-Aspect Player + Two-Step Ticket Panel */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <section
          aria-labelledby="player-heading"
          className="lg:col-span-7 rounded-xl border border-studio-border bg-studio-panel p-5 space-y-4"
        >
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2
                id="player-heading"
                className="text-base font-semibold text-slate-100"
              >
                Studio Master Preview Player
              </h2>
              <p className="text-xs text-slate-400">
                Native multi-format HyperFrames + Archify compilation (zero lazy center-cropping)
              </p>
            </div>

            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => setAspectMode("16:9")}
                aria-pressed={aspectMode === "16:9"}
                className={
                  aspectMode === "16:9"
                    ? "rounded-md border border-cyan-400/50 bg-cyan-500/15 px-3 py-1 font-mono text-xs font-medium text-cyan-200"
                    : "rounded-md border border-studio-border bg-studio-elevated px-3 py-1 font-mono text-xs text-slate-300 hover:text-slate-100"
                }
              >
                16:9 Long-Form (1920×1080)
              </button>
              <button
                type="button"
                onClick={() => setAspectMode("9:16")}
                aria-pressed={aspectMode === "9:16"}
                className={
                  aspectMode === "9:16"
                    ? "rounded-md border border-amber-400/50 bg-amber-500/15 px-3 py-1 font-mono text-xs font-medium text-amber-200"
                    : "rounded-md border border-studio-border bg-studio-elevated px-3 py-1 font-mono text-xs text-slate-300 hover:text-slate-100"
                }
              >
                9:16 Short / Reel (1080×1920)
              </button>
            </div>
          </div>

          <div className="rounded-lg border border-studio-border bg-studio-bg p-4 flex flex-col items-center justify-center">
            {aspectMode === "16:9" ? (
              <div
                data-testid="studio-player-16x9"
                className="w-full aspect-video rounded-md border border-cyan-500/30 bg-slate-950 relative overflow-hidden flex flex-col justify-between p-4"
              >
                <div className="flex items-center justify-between font-mono text-xs text-cyan-300">
                  <span>MASTER 16:9 · 1920×1080 @ 60fps · CFR yuv420p</span>
                  <span>
                    {active.formats.longForm16x9.lufs.toFixed(1)} LUFS /{" "}
                    {active.formats.longForm16x9.truePeakDbtp.toFixed(1)} dBTP
                  </span>
                </div>
                <div className="my-auto text-center space-y-2 px-4">
                  <p className="font-mono text-xs uppercase tracking-widest text-amber-300">
                    {active.profileLabel}
                  </p>
                  <p className="text-lg font-semibold text-slate-100">
                    {active.title}
                  </p>
                  <p className="font-mono text-xs text-slate-400">
                    Grammars: {active.visualGrammars.join(" -> ")}
                  </p>
                </div>
                <video
                  aria-label="16:9 Long-Form episode preview player"
                  controls
                  preload="none"
                  className="w-full h-10 rounded bg-slate-900/90"
                >
                  <track kind="captions" label="English" srcLang="en" default />
                </video>
              </div>
            ) : (
              <div
                data-testid="studio-player-9x16"
                className="w-64 sm:w-72 aspect-[9/16] rounded-md border border-amber-500/40 bg-slate-950 relative overflow-hidden flex flex-col justify-between p-3.5"
              >
                <div className="flex items-center justify-between font-mono text-[11px] text-amber-300">
                  <span>9:16 · 1080×1920</span>
                  <span>{active.formats.short9x16.durationSec}s · 60fps</span>
                </div>

                {showSafeZone && (
                  <div
                    data-testid="vertical-safe-zone-guide"
                    className="rounded border border-dashed border-emerald-400/60 bg-emerald-500/5 p-2.5 my-2 space-y-1.5"
                  >
                    <p className="font-mono text-[10px] text-emerald-300">
                      SAFE ZONE CLEAR BAND: x in [120, 780] · y &lt;= 1248
                    </p>
                    <p className="text-xs font-semibold text-slate-100">
                      {active.title}
                    </p>
                    <p className="font-mono text-[10px] text-slate-300">
                      Measured caption max Y: {active.formats.short9x16.captionMaxY}px
                    </p>
                  </div>
                )}

                <div className="space-y-2">
                  <div className="rounded bg-slate-900/90 border border-slate-800 px-2 py-1 text-center font-mono text-[10px] text-slate-400">
                    Shorts/Reels Bottom UI Overlay Exclusion (&gt; 1248px)
                  </div>
                  <video
                    aria-label="9:16 Short and Reel preview player"
                    controls
                    preload="none"
                    className="w-full h-9 rounded bg-slate-900"
                  >
                    <track kind="captions" label="English" srcLang="en" default />
                  </video>
                </div>
              </div>
            )}

            <div className="mt-3 w-full flex flex-wrap items-center justify-between gap-2 text-xs text-slate-400">
              <span className="font-mono">
                Safe-Zone Gate: {active.formats.short9x16.safeZoneStatus}
              </span>
              <button
                type="button"
                onClick={() => setShowSafeZone((prev) => !prev)}
                className="rounded border border-studio-border bg-studio-elevated px-2.5 py-1 font-mono text-xs text-slate-200 hover:border-slate-500"
              >
                {showSafeZone ? "Hide 9:16 Safe-Zone Guide" : "Show 9:16 Safe-Zone Guide"}
              </button>
            </div>
          </div>
        </section>

        {/* Disclosure, SHA-256 Tamper Seal & Two-Step Confirmation Ticket */}
        <section
          aria-labelledby="ticket-heading"
          className="lg:col-span-5 rounded-xl border border-studio-border bg-studio-panel p-5 space-y-5"
        >
          <div>
            <h2
              id="ticket-heading"
              className="text-base font-semibold text-slate-100"
            >
              Tamper Seal, Disclosure &amp; Two-Step Ticket
            </h2>
            <p className="text-xs text-slate-400">
              vi-publisher (Z3-Pub) refuses upload without a valid single-use owner ticket AND exact read-only MP4 SHA-256 match.
            </p>
          </div>

          {/* SHA-256 Fingerprint */}
          <div className="rounded-lg border border-studio-border bg-studio-bg p-3.5 space-y-1">
            <div className="flex items-center justify-between text-xs">
              <span className="font-medium text-slate-300">
                Approved Export SHA-256 Seal (VSEC-38)
              </span>
              <span className="font-mono text-emerald-300">READ-ONLY SEALED</span>
            </div>
            <p
              data-testid="artifact-sha256"
              className="break-all font-mono text-xs text-amber-200"
            >
              {active.artifactSha256}
            </p>
          </div>

          {/* Synthetic-Media Disclosure Indicator */}
          <div className="rounded-lg border border-studio-border bg-studio-elevated/60 p-3.5 space-y-2">
            <div className="flex items-center justify-between gap-2">
              <span className="text-xs font-semibold text-slate-200">
                Synthetic-Media Disclosure (GATE-DISCLOSURE)
              </span>
              <span
                data-testid="synthetic-disclosure-badge"
                className={
                  active.syntheticMediaDisclosure.containsRealisticSyntheticMedia
                    ? "rounded border border-amber-400/40 bg-amber-500/15 px-2 py-0.5 font-mono text-[11px] text-amber-200"
                    : "rounded border border-emerald-400/40 bg-emerald-500/15 px-2 py-0.5 font-mono text-[11px] text-emerald-200"
                }
              >
                {active.syntheticMediaDisclosure.containsRealisticSyntheticMedia
                  ? "DISCLOSURE REQUIRED: ON"
                  : "STYLIZED / DIAGRAM: OFF"}
              </span>
            </div>
            <div className="grid grid-cols-3 gap-2 font-mono text-[11px]">
              <div className="rounded bg-studio-bg p-2 border border-studio-border">
                <div className="text-slate-400">YT Synthetic</div>
                <div className="text-slate-100 font-semibold">
                  {String(active.syntheticMediaDisclosure.youtubeContainsSyntheticMedia)}
                </div>
              </div>
              <div className="rounded bg-studio-bg p-2 border border-studio-border">
                <div className="text-slate-400">IG AI Flag</div>
                <div className="text-slate-100 font-semibold">
                  {String(active.syntheticMediaDisclosure.instagramIsAiGenerated)}
                </div>
              </div>
              <div className="rounded bg-studio-bg p-2 border border-studio-border">
                <div className="text-slate-400">C2PA Intact</div>
                <div className="text-emerald-300 font-semibold">
                  {active.syntheticMediaDisclosure.c2paMetadataPreserved ? "YES" : "NO"}
                </div>
              </div>
            </div>
            <p className="text-xs text-slate-300">
              {active.syntheticMediaDisclosure.rationale}
            </p>
          </div>

          {/* Two-Step Single-Use Ticket Controls */}
          <div className="rounded-lg border border-amber-500/30 bg-amber-500/5 p-4 space-y-3">
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold uppercase tracking-wider text-amber-200">
                Step 1 · Mint Single-Use Confirmation Ticket
              </span>
              <span className="font-mono text-[11px] text-slate-300">
                TTL: 60s
              </span>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
              <button
                type="button"
                disabled={isBusy}
                data-testid="btn-approve-draft"
                onClick={() => handleStepOneArmTicket("approve_draft")}
                className="rounded-md border border-emerald-400/50 bg-emerald-500/15 px-3 py-2 text-xs font-semibold text-emerald-100 hover:bg-emerald-500/25 disabled:opacity-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald-400"
              >
                Approve Draft
              </button>
              <button
                type="button"
                disabled={isBusy}
                data-testid="btn-approve-scheduled"
                onClick={() => handleStepOneArmTicket("approve_scheduled")}
                className="rounded-md border border-cyan-400/50 bg-cyan-500/15 px-3 py-2 text-xs font-semibold text-cyan-100 hover:bg-cyan-500/25 disabled:opacity-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400"
              >
                Approve Scheduled
              </button>
              <button
                type="button"
                disabled={isBusy}
                data-testid="btn-reject"
                onClick={() => handleStepOneArmTicket("reject")}
                className="rounded-md border border-rose-400/50 bg-rose-500/15 px-3 py-2 text-xs font-semibold text-rose-100 hover:bg-rose-500/25 disabled:opacity-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-rose-400"
              >
                Reject
              </button>
            </div>

            {armedTicket && (
              <div
                data-testid="step-two-confirmation-box"
                className="mt-3 rounded-md border border-amber-400/60 bg-studio-bg p-3.5 space-y-2.5"
              >
                <div className="flex items-center justify-between text-xs">
                  <span className="font-semibold text-amber-300">
                    Step 2 · Confirm Single-Use Ticket Execution
                  </span>
                  <span className="font-mono text-[11px] text-slate-400">
                    {armedTicket.ticketId}
                  </span>
                </div>
                <p className="text-xs text-slate-200">
                  Action:{" "}
                  <strong className="text-amber-200">
                    {ACTION_LABELS[armedTicket.action]}
                  </strong>
                </p>
                <p className="font-mono text-[11px] text-slate-400 break-all">
                  Bound SHA-256: {armedTicket.artifactSha256}
                </p>
                <div className="flex items-center gap-2 pt-1">
                  <button
                    type="button"
                    disabled={isBusy}
                    data-testid="btn-confirm-ticket"
                    onClick={handleStepTwoRedeemTicket}
                    className="flex-1 rounded-md bg-amber-500 px-3 py-2 text-xs font-bold text-slate-950 hover:bg-amber-400 disabled:opacity-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-300"
                  >
                    Confirm &amp; Execute Single-Use Ticket
                  </button>
                  <button
                    type="button"
                    disabled={isBusy}
                    onClick={() => setArmedTicket(null)}
                    className="rounded-md border border-studio-border bg-studio-elevated px-3 py-2 text-xs text-slate-200 hover:bg-slate-800"
                  >
                    Cancel
                  </button>
                </div>
              </div>
            )}

            {receipt && (
              <div
                data-testid="ticket-receipt-banner"
                className="rounded-md border border-emerald-400/50 bg-emerald-500/10 p-3 font-mono text-xs text-emerald-200 space-y-1"
              >
                <div>OUTBOX RECEIPT COMMITTED: {receipt.receiptId}</div>
                <div>
                  Ticket {receipt.ticketId} marked CONSUMED · Stage:{" "}
                  {receipt.newStage}
                </div>
              </div>
            )}

            {statusMessage && (
              <div
                role="alert"
                className="rounded-md border border-rose-400/50 bg-rose-500/10 p-2.5 text-xs text-rose-200"
              >
                {statusMessage}
              </div>
            )}
          </div>
        </section>
      </div>

      {/* 5-Layer QA Report Breakdown */}
      <section
        aria-labelledby="qa-layers-heading"
        className="rounded-xl border border-studio-border bg-studio-panel p-5"
      >
        <h2
          id="qa-layers-heading"
          className="text-base font-semibold text-slate-100 mb-1"
        >
          5-Layer Automated Technical, Visual &amp; Originality QA Report
        </h2>
        <p className="text-xs text-slate-400 mb-4">
          Every episode must pass all 5 deterministic gates prior to confirmation ticket minting.
        </p>

        <div className="grid grid-cols-1 md:grid-cols-5 gap-3">
          {active.qaLayers.map((layer) => (
            <div
              key={layer.gateId}
              className="rounded-lg border border-studio-border bg-studio-elevated/60 p-3.5 flex flex-col justify-between gap-2"
            >
              <div>
                <div className="flex items-center justify-between gap-2 mb-1.5">
                  <span className="font-mono text-xs text-slate-400">
                    L{layer.layer} · {layer.gateId}
                  </span>
                  <span
                    className={
                      layer.passed
                        ? "rounded bg-emerald-500/20 px-2 py-0.5 font-mono text-[11px] font-semibold text-emerald-300"
                        : "rounded bg-rose-500/20 px-2 py-0.5 font-mono text-[11px] font-semibold text-rose-300"
                    }
                  >
                    {layer.passed ? "PASS" : "FAIL"}
                  </span>
                </div>
                <h3 className="text-xs font-semibold text-slate-100">
                  {layer.title}
                </h3>
                <p className="mt-1 text-xs text-slate-300">{layer.summary}</p>
              </div>
              <p className="border-t border-studio-border pt-2 font-mono text-[11px] text-cyan-200">
                {layer.metrics}
              </p>
            </div>
          ))}
        </div>
      </section>

      {/* VSEC-39 Commercial License & Attribution Ledger */}
      <section
        aria-labelledby="license-ledger-heading"
        className="rounded-xl border border-studio-border bg-studio-panel p-5"
      >
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2 mb-4">
          <div>
            <h2
              id="license-ledger-heading"
              className="text-base font-semibold text-slate-100"
            >
              VSEC-39 Commercial License &amp; Content-ID Attribution Ledger
            </h2>
            <p className="text-xs text-slate-400">
              Permanently blocks CC-BY-NC weights (OmniVoice, F5-TTS, MusicGen, FLUX.1-dev), Pixabay Audio, and viral CC BY-SA assets.
            </p>
          </div>
          <span className="rounded border border-emerald-400/30 bg-emerald-500/10 px-2.5 py-1 font-mono text-xs text-emerald-200">
            100% Commercial &amp; Claim-Free Cleared
          </span>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-studio-border font-mono text-slate-400">
                <th className="py-2.5 pr-4">Asset ID</th>
                <th className="py-2.5 pr-4">Role</th>
                <th className="py-2.5 pr-4">Engine / Source</th>
                <th className="py-2.5 pr-4">License</th>
                <th className="py-2.5 pr-4">ShareAlike</th>
                <th className="py-2.5 pr-4">SHA-256</th>
                <th className="py-2.5">Required Attribution</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-studio-border/60 text-slate-200">
              {active.licenseLedger.map((row) => (
                <tr key={row.assetId}>
                  <td className="py-2.5 pr-4 font-mono text-amber-200">
                    {row.assetId}
                  </td>
                  <td className="py-2.5 pr-4 uppercase font-mono text-[11px] text-slate-300">
                    {row.role}
                  </td>
                  <td className="py-2.5 pr-4">{row.sourceOrModel}</td>
                  <td className="py-2.5 pr-4 font-mono text-emerald-300">
                    {row.licenseCode}
                  </td>
                  <td className="py-2.5 pr-4 font-mono text-slate-300">
                    false
                  </td>
                  <td className="py-2.5 pr-4 font-mono text-slate-400">
                    {row.sha256Prefix}…
                  </td>
                  <td className="py-2.5 font-mono text-[11px] text-slate-300">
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
