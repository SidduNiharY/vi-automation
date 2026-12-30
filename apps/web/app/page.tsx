import Link from "next/link";
import { headers } from "next/headers";
import {
  ArrowRight,
  CheckCircle2,
  Cpu,
  HardDrive,
  Inbox,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { StudioShell } from "@/components/StudioShell";
import { getStudioSnapshot } from "@/lib/bff/studio-data";
import { VERIFIED_OWNER_HEADER } from "@/lib/security/constants";

const STAGE_LABELS: Record<string, string> = {
  intake_verified: "Intake Verified",
  story_compiled: "Story Ready",
  audio_aligned: "Audio Synced",
  rendered: "Rendered",
  qa_passed: "QA Passed",
  awaiting_ticket: "Ready to Approve",
  approved_draft: "Approved (Draft)",
  approved_scheduled: "Scheduled",
  rejected: "Rejected",
};

function formatGrammar(raw: string): string {
  return raw
    .replace(/_/g, " ")
    .replace(/\b\w/g, (ch) => ch.toUpperCase());
}

export default async function OverviewPage() {
  const hdrs = await headers();
  const ownerLogin =
    hdrs.get(VERIFIED_OWNER_HEADER) ??
    hdrs.get("tailscale-user-login") ??
    "owner@tailnet";
  const snapshot = getStudioSnapshot();

  const diskUsedPct = Math.round(
    ((snapshot.nvmeHealth.totalGb - snapshot.nvmeHealth.freeGb) /
      snapshot.nvmeHealth.totalGb) *
      100,
  );
  const diskBarBucket = Math.min(100, Math.max(10, Math.round(diskUsedPct / 10) * 10));
  const diskWidthClass: Record<number, string> = {
    10: "w-[10%]",
    20: "w-[20%]",
    30: "w-[30%]",
    40: "w-[40%]",
    50: "w-[50%]",
    60: "w-[60%]",
    70: "w-[70%]",
    80: "w-[80%]",
    90: "w-[90%]",
    100: "w-full",
  };

  return (
    <StudioShell
      activeNav="overview"
      tierMode={snapshot.tierMode}
      allowCloudAi={snapshot.allowCloudAi}
      ownerLogin={ownerLogin}
    >
      <div className="space-y-8">
        {/* Clean Editorial Header */}
        <div className="flex flex-col sm:flex-row sm:items-end sm:justify-between gap-4">
          <div className="space-y-1.5">
            <div className="inline-flex items-center gap-2 text-xs font-medium text-amber-400">
              <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Production Overview</span>
            </div>
            <h1 className="text-2xl sm:text-3xl font-semibold tracking-tight text-zinc-50">
              Video Studio
            </h1>
            <p className="text-sm text-zinc-400 max-w-2xl">
              Autonomous storytelling pipeline running on TUF{" "}
              <span className="text-zinc-200 font-medium">jarvis</span> — compiling
              16:9 YouTube and 9:16 Shorts &amp; Reels at $0 API cost.
            </p>
          </div>

          <div className="flex items-center gap-2.5">
            <Link
              href="/review"
              className="inline-flex items-center gap-2 rounded-xl bg-amber-500 px-4 py-2.5 text-sm font-semibold text-zinc-950 hover:bg-amber-400 transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-300"
            >
              <span>Review Queue ({snapshot.reviewQueue.length})</span>
              <ArrowRight className="h-4 w-4" aria-hidden="true" />
            </Link>
            <Link
              href="/security"
              className="inline-flex items-center gap-1.5 rounded-xl border border-white/[0.08] bg-studio-panel px-4 py-2.5 text-sm font-medium text-zinc-200 hover:bg-studio-elevated transition-colors"
            >
              <ShieldCheck className="h-4 w-4 text-emerald-400" aria-hidden="true" />
              <span>Security</span>
            </Link>
          </div>
        </div>

        {/* 4 Clean Operational KPI Cards */}
        <section
          aria-label="Operational health indicators"
          className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4"
        >
          <div className="studio-card p-5 flex flex-col justify-between gap-3">
            <div className="flex items-center justify-between">
              <span className="text-xs font-medium text-zinc-400">
                Inference Tier
              </span>
              <Sparkles className="h-4 w-4 text-emerald-400" aria-hidden="true" />
            </div>
            <div>
              <p className="text-xl font-semibold tracking-tight text-zinc-50">
                {snapshot.allowCloudAi ? "Tier 2 · Cloud" : "Local Free"}
              </p>
              <p className="mt-1 text-xs text-zinc-400">
                {snapshot.allowCloudAi
                  ? "Isolated cloud gateway active"
                  : "$0 API spend · Cloud AI locked off"}
              </p>
            </div>
          </div>

          <div className="studio-card p-5 flex flex-col justify-between gap-3">
            <div className="flex items-center justify-between">
              <span className="text-xs font-medium text-zinc-400">
                GPU Blackout
              </span>
              <Cpu className="h-4 w-4 text-zinc-400" aria-hidden="true" />
            </div>
            <div>
              <p
                data-testid="gpu-blackout-window"
                className="text-xl font-semibold tracking-tight text-zinc-50 tabular-nums"
              >
                {snapshot.gpuStatus.hardBlackoutIst}
              </p>
              <p className="mt-1 text-xs text-zinc-400">
                Render slot {snapshot.gpuStatus.primaryRenderWindowIst} · RTX 3060 safe
              </p>
            </div>
          </div>

          <div className="studio-card p-5 flex flex-col justify-between gap-3">
            <div className="flex items-center justify-between">
              <span className="text-xs font-medium text-zinc-400">
                NVMe Headroom
              </span>
              <HardDrive className="h-4 w-4 text-emerald-400" aria-hidden="true" />
            </div>
            <div className="space-y-2">
              <p
                data-testid="nvme-free-gb"
                className="text-xl font-semibold tracking-tight text-zinc-50 tabular-nums"
              >
                {snapshot.nvmeHealth.freeGb.toFixed(0)} GB{" "}
                <span className="text-sm font-normal text-zinc-400">
                  / {snapshot.nvmeHealth.totalGb.toFixed(0)} GB
                </span>
              </p>
              <div
                role="progressbar"
                aria-label="NVMe storage usage percentage"
                aria-valuenow={diskUsedPct}
                aria-valuemin={0}
                aria-valuemax={100}
                className="h-1.5 w-full rounded-full bg-white/[0.06] overflow-hidden"
              >
                <div
                  className={`h-full rounded-full bg-emerald-400 ${diskWidthClass[diskBarBucket] ?? "w-[40%]"}`}
                />
              </div>
              <p className="text-xs text-zinc-400">
                Hard stop below {snapshot.nvmeHealth.hardStopThresholdGb} GB free
              </p>
            </div>
          </div>

          <div className="studio-card p-5 flex flex-col justify-between gap-3">
            <div className="flex items-center justify-between">
              <span className="text-xs font-medium text-zinc-400">
                Approval Queue
              </span>
              <Inbox className="h-4 w-4 text-amber-400" aria-hidden="true" />
            </div>
            <div>
              <p className="text-xl font-semibold tracking-tight text-zinc-50 tabular-nums">
                {snapshot.reviewQueue.length} Episodes
              </p>
              <p className="mt-1 text-xs text-zinc-400">
                Single-use owner ticket + SHA-256 sealed
              </p>
            </div>
          </div>
        </section>

        {/* Clean Production Queue */}
        <section
          aria-labelledby="pipeline-queue-heading"
          className="studio-card overflow-hidden"
        >
          <div className="px-6 py-5 border-b border-white/[0.06] flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
            <div>
              <h2
                id="pipeline-queue-heading"
                className="text-base font-semibold text-zinc-100"
              >
                Ready for Review
              </h2>
              <p className="text-xs text-zinc-400 mt-0.5">
                Multi-format renders across your 3 Global English channels
              </p>
            </div>
            <span className="studio-pill font-mono text-[11px]">
              Updated {snapshot.generatedAtIst}
            </span>
          </div>

          <div className="divide-y divide-white/[0.06]">
            {snapshot.reviewQueue.map((ep) => (
              <div
                key={ep.episodeId}
                className="px-6 py-5 flex flex-col lg:flex-row lg:items-center lg:justify-between gap-4 hover:bg-white/[0.02] transition-colors"
              >
                <div className="space-y-1.5 min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-xs font-medium text-amber-400">
                      {ep.profileLabel}
                    </span>
                    <span className="text-zinc-600">·</span>
                    <span className="inline-flex items-center gap-1 rounded-full bg-emerald-500/10 border border-emerald-400/20 px-2 py-0.5 text-[11px] font-medium text-emerald-300">
                      <CheckCircle2 className="h-3 w-3" aria-hidden="true" />
                      {STAGE_LABELS[ep.stage] ?? ep.stage}
                    </span>
                  </div>

                  <h3 className="text-sm sm:text-base font-medium text-zinc-100 leading-snug">
                    {ep.title}
                  </h3>

                  <div className="flex flex-wrap items-center gap-2 pt-0.5">
                    {ep.visualGrammars.map((vg) => (
                      <span
                        key={vg}
                        className="rounded-md bg-white/[0.04] border border-white/[0.07] px-2 py-0.5 text-[11px] text-zinc-300"
                      >
                        {formatGrammar(vg)}
                      </span>
                    ))}
                  </div>
                </div>

                <div className="flex flex-wrap sm:flex-nowrap items-center gap-5 shrink-0">
                  <div className="grid grid-cols-2 gap-4 text-xs tabular-nums">
                    <div>
                      <span className="text-zinc-400 block text-[11px]">
                        Formats (60fps)
                      </span>
                      <span className="text-zinc-200 font-medium">
                        16:9 ({ep.formats.longForm16x9.durationSec}s) · 9:16 (
                        {ep.formats.short9x16.durationSec}s)
                      </span>
                    </div>
                    <div>
                      <span className="text-zinc-400 block text-[11px]">
                        Audio / Safe-Zone
                      </span>
                      <span className="text-emerald-300 font-medium">
                        {ep.formats.longForm16x9.lufs.toFixed(1)} LUFS ·{" "}
                        {ep.formats.short9x16.captionMaxY}px
                      </span>
                    </div>
                  </div>

                  <Link
                    href="/review"
                    className="inline-flex items-center gap-1.5 rounded-lg border border-white/[0.1] bg-studio-elevated px-3.5 py-2 text-xs font-medium text-zinc-100 hover:bg-studio-hover hover:border-amber-400/40 transition-colors"
                  >
                    <span>Inspect</span>
                    <ArrowRight className="h-3.5 w-3.5 text-amber-400" aria-hidden="true" />
                  </Link>
                </div>
              </div>
            ))}
          </div>
        </section>
      </div>
    </StudioShell>
  );
}
