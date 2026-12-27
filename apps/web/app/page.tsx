import Link from "next/link";
import { headers } from "next/headers";
import { StudioShell } from "@/components/StudioShell";
import { getStudioSnapshot } from "@/lib/bff/studio-data";
import { VERIFIED_OWNER_HEADER } from "@/lib/security/constants";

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

  return (
    <StudioShell
      activeNav="overview"
      tierMode={snapshot.tierMode}
      allowCloudAi={snapshot.allowCloudAi}
      ownerLogin={ownerLogin}
    >
      <div className="space-y-8">
        {/* Editorial Hero Header */}
        <div className="flex flex-col md:flex-row md:items-end md:justify-between gap-4 border-b border-studio-border pb-6">
          <div>
            <p className="font-mono text-xs uppercase tracking-widest text-amber-300">
              01 · Production Overview &amp; Pipeline Queue
            </p>
            <h1 className="mt-1 text-2xl sm:text-3xl font-bold tracking-tight text-slate-50">
              Split MacBook Air M4 &amp; TUF jarvis Control Room
            </h1>
            <p className="mt-1.5 text-sm text-slate-300 max-w-3xl">
              Canonical StorySpec episodes compiled natively to 16:9 YouTube Long-Form and 9:16 Shorts &amp; Instagram Reels with zero inbound exposure.
            </p>
          </div>
          <div className="flex items-center gap-3">
            <Link
              href="/review"
              className="rounded-md bg-amber-500 px-4 py-2 text-xs font-bold text-slate-950 hover:bg-amber-400 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-300"
            >
              Open Approval Inbox ({snapshot.reviewQueue.length})
            </Link>
            <Link
              href="/security"
              className="rounded-md border border-studio-border bg-studio-panel px-4 py-2 text-xs font-semibold text-slate-200 hover:bg-studio-elevated"
            >
              VSEC Posture
            </Link>
          </div>
        </div>

        {/* 4 Key Operational Cards: Tier, GPU Blackout, NVMe Health, Outbox */}
        <section
          aria-label="Operational health indicators"
          className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4"
        >
          <div className="rounded-xl border border-studio-border bg-studio-panel p-4 space-y-2">
            <div className="flex items-center justify-between text-xs">
              <span className="font-mono text-slate-400">DUAL-TIER ENGINE</span>
              <span className="rounded bg-emerald-500/15 px-2 py-0.5 font-mono text-[11px] text-emerald-300">
                VSEC-28
              </span>
            </div>
            <p className="text-lg font-bold text-slate-100">
              {snapshot.allowCloudAi ? "Tier 2 · pro_monetized" : "Tier 1 · free_local"}
            </p>
            <p className="text-xs text-slate-400">
              {snapshot.allowCloudAi
                ? "Isolated vi-cloud-ai (.14) enabled with per-episode USD cap."
                : "VI_ALLOW_CLOUD_AI=false · $0 API spend · cloud adapters unregistered."}
            </p>
          </div>

          <div className="rounded-xl border border-studio-border bg-studio-panel p-4 space-y-2">
            <div className="flex items-center justify-between text-xs">
              <span className="font-mono text-slate-400">TUF GPU BLACKOUT</span>
              <span className="rounded bg-cyan-500/15 px-2 py-0.5 font-mono text-[11px] text-cyan-200">
                VSEC-40
              </span>
            </div>
            <p
              data-testid="gpu-blackout-window"
              className="text-lg font-bold text-slate-100"
            >
              {snapshot.gpuStatus.hardBlackoutIst}
            </p>
            <p className="text-xs text-slate-400">
              Soft blackout {snapshot.gpuStatus.softBlackoutIst} · Primary render{" "}
              {snapshot.gpuStatus.primaryRenderWindowIst} ·{" "}
              {snapshot.gpuStatus.executionDefault}.
            </p>
          </div>

          <div className="rounded-xl border border-studio-border bg-studio-panel p-4 space-y-2">
            <div className="flex items-center justify-between text-xs">
              <span className="font-mono text-slate-400">NVME DISK GUARD</span>
              <span className="rounded bg-emerald-500/15 px-2 py-0.5 font-mono text-[11px] text-emerald-300">
                {snapshot.nvmeHealth.status}
              </span>
            </div>
            <p
              data-testid="nvme-free-gb"
              className="text-lg font-bold text-slate-100"
            >
              {snapshot.nvmeHealth.freeGb.toFixed(1)} GB Free /{" "}
              {snapshot.nvmeHealth.totalGb.toFixed(0)} GB
            </p>
            <progress
              aria-label="NVMe storage usage percentage"
              value={diskUsedPct}
              max={100}
              className="w-full h-1.5 overflow-hidden rounded-full accent-emerald-400"
            />
            <p className="text-xs text-slate-400">
              Hard stop at &lt;{snapshot.nvmeHealth.hardStopThresholdGb} GB free · Auto-purge intermediates after{" "}
              {snapshot.nvmeHealth.tempPurgeDays}d.
            </p>
          </div>

          <div className="rounded-xl border border-studio-border bg-studio-panel p-4 space-y-2">
            <div className="flex items-center justify-between text-xs">
              <span className="font-mono text-slate-400">Z3-PUB OUTBOX</span>
              <span className="rounded bg-amber-500/15 px-2 py-0.5 font-mono text-[11px] text-amber-200">
                VSEC-35 / 38
              </span>
            </div>
            <p className="text-lg font-bold text-slate-100">
              {snapshot.reviewQueue.length} Episodes Queued
            </p>
            <p className="text-xs text-slate-400">
              Requires single-use owner confirmation ticket + exact read-only MP4 SHA-256 verification.
            </p>
          </div>
        </section>

        {/* Active Episodes Pipeline Queue Across All 3 Starter Profiles */}
        <section
          aria-labelledby="pipeline-queue-heading"
          className="rounded-xl border border-studio-border bg-studio-panel p-6"
        >
          <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2 mb-5">
            <div>
              <h2
                id="pipeline-queue-heading"
                className="text-base font-semibold text-slate-100"
              >
                Active Multi-Format Pipeline Queue Across 3 Starter Profiles
              </h2>
              <p className="text-xs text-slate-400">
                Crash-safe stage checkpoints: story -&gt; audio -&gt; assets -&gt; render -&gt; qa -&gt; publish
              </p>
            </div>
            <span className="font-mono text-xs text-slate-400">
              Snapshot: {snapshot.generatedAtIst}
            </span>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-studio-border font-mono text-slate-400">
                  <th className="py-3 pr-4">Episode &amp; Profile</th>
                  <th className="py-3 pr-4">Formats Compiled</th>
                  <th className="py-3 pr-4">Visual Grammars</th>
                  <th className="py-3 pr-4">Loudness / Safe-Zone</th>
                  <th className="py-3 pr-4">Stage</th>
                  <th className="py-3">Scheduled Slot (IST)</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-studio-border/60">
                {snapshot.reviewQueue.map((ep) => (
                  <tr key={ep.episodeId} className="text-slate-200">
                    <td className="py-3.5 pr-4">
                      <div className="font-semibold text-slate-100">
                        {ep.title}
                      </div>
                      <div className="mt-0.5 font-mono text-[11px] text-amber-300">
                        {ep.profileId} · {ep.episodeId}
                      </div>
                    </td>
                    <td className="py-3.5 pr-4 font-mono text-[11px] text-slate-300">
                      <div>16:9 ({ep.formats.longForm16x9.durationSec}s @ 60fps)</div>
                      <div>9:16 ({ep.formats.short9x16.durationSec}s @ 60fps)</div>
                    </td>
                    <td className="py-3.5 pr-4">
                      <div className="flex flex-wrap gap-1">
                        {ep.visualGrammars.map((vg) => (
                          <span
                            key={vg}
                            className="rounded border border-studio-border bg-studio-elevated px-2 py-0.5 font-mono text-[11px] text-cyan-200"
                          >
                            {vg}
                          </span>
                        ))}
                      </div>
                    </td>
                    <td className="py-3.5 pr-4 font-mono text-[11px] text-emerald-300">
                      <div>{ep.formats.longForm16x9.lufs.toFixed(1)} LUFS</div>
                      <div>y_max={ep.formats.short9x16.captionMaxY}px (&lt;=1248)</div>
                    </td>
                    <td className="py-3.5 pr-4">
                      <span className="rounded bg-amber-500/15 border border-amber-400/30 px-2.5 py-1 font-mono text-[11px] text-amber-200">
                        {ep.stage}
                      </span>
                    </td>
                    <td className="py-3.5 font-mono text-[11px] text-slate-300">
                      {ep.scheduledPublishAtIst}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      </div>
    </StudioShell>
  );
}
