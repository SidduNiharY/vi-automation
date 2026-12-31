import { headers } from "next/headers";
import { BarChart3, Brain, PlayCircle, Sparkles, TrendingUp } from "lucide-react";
import { StudioAbWinnerForm } from "@/components/StudioAbWinnerForm";
import { StudioShell } from "@/components/StudioShell";
import { getStudioSnapshot } from "@/lib/bff/studio-data";
import { VERIFIED_OWNER_HEADER } from "@/lib/security/constants";

function buildCurvePoints(values: number[]): {
  polyline: string;
  area: string;
  coords: { x: number; y: number; pct: number }[];
} {
  const width = 280;
  const height = 72;
  const padX = 10;
  const padY = 8;
  const usableW = width - padX * 2;
  const usableH = height - padY * 2;
  const step = values.length > 1 ? usableW / (values.length - 1) : usableW;

  const coords = values.map((pct, i) => ({
    x: Math.round(padX + i * step),
    y: Math.round(padY + usableH - (Math.max(0, Math.min(100, pct)) / 100) * usableH),
    pct,
  }));

  const polyline = coords.map((c) => `${c.x},${c.y}`).join(" ");
  const first = coords[0];
  const last = coords[coords.length - 1];
  const area =
    first && last
      ? `${first.x},${height - padY} ${polyline} ${last.x},${height - padY}`
      : "";

  return { polyline, area, coords };
}

export default async function AnalyticsPage() {
  const hdrs = await headers();
  const ownerLogin =
    hdrs.get(VERIFIED_OWNER_HEADER) ??
    hdrs.get("tailscale-user-login") ??
    "owner@tailnet";
  const snapshot = getStudioSnapshot();

  return (
    <StudioShell
      activeNav="analytics"
      tierMode={snapshot.tierMode}
      allowCloudAi={snapshot.allowCloudAi}
      ownerLogin={ownerLogin}
    >
      <div className="space-y-8">
        <div className="space-y-1.5">
          <div className="inline-flex items-center gap-2 text-xs font-medium text-amber-400">
            <BarChart3 className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Performance &amp; Learning</span>
          </div>
          <h1 className="text-2xl sm:text-3xl font-semibold tracking-tight text-zinc-50">
            Retention &amp; Monetization
          </h1>
          <p className="text-sm text-zinc-400 max-w-2xl">
            Weekly YouTube and Instagram performance signals feeding the 80/20
            Thompson Sampling hook &amp; style optimizer.
          </p>
        </div>

        {/* YouTube Retention & RPM Cards */}
        <section aria-labelledby="yt-analytics-heading" className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2
              id="yt-analytics-heading"
              className="inline-flex items-center gap-2 text-sm font-semibold text-zinc-100"
            >
              <PlayCircle className="h-4 w-4 text-rose-400" aria-hidden="true" />
              <span>YouTube Performance (28-Day Rolling)</span>
            </h2>
            <span className="text-xs text-zinc-400">
              Segmented by Long-Form vs. Shorts
            </span>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
            {snapshot.analytics.youtubeByContentType.map((segment) => {
              const curve = buildCurvePoints(segment.retentionCurvePct);
              return (
                <div key={segment.contentType} className="studio-card p-5 space-y-5">
                  <div className="flex items-start justify-between gap-3">
                    <div>
                      <span className="text-xs font-medium text-amber-400">
                        {segment.contentType === "SHORTS" ? "9:16 Shorts" : "16:9 Long-Form"}
                      </span>
                      <h3 className="text-base font-semibold text-zinc-50 mt-0.5">
                        {segment.label}
                      </h3>
                    </div>
                    <div className="text-right tabular-nums">
                      <div className="text-lg font-semibold text-emerald-300">
                        ${segment.rpmUsd.toFixed(2)}{" "}
                        <span className="text-xs font-normal text-zinc-400">RPM</span>
                      </div>
                      <div className="text-xs text-zinc-400">
                        +{segment.subscribersGained.toLocaleString()} subs
                      </div>
                    </div>
                  </div>

                  <div className="grid grid-cols-3 gap-2.5 tabular-nums">
                    <div className="studio-subcard p-3">
                      <span className="text-[11px] text-zinc-400 block">Views</span>
                      <span className="text-sm font-semibold text-zinc-100">
                        {segment.views28d.toLocaleString()}
                      </span>
                    </div>
                    <div className="studio-subcard p-3">
                      <span className="text-[11px] text-zinc-400 block">Avg View %</span>
                      <span className="text-sm font-semibold text-amber-300">
                        {segment.avgViewPercentage.toFixed(1)}%
                      </span>
                    </div>
                    <div className="studio-subcard p-3">
                      <span className="text-[11px] text-zinc-400 block">Avg Watch</span>
                      <span className="text-sm font-semibold text-zinc-100">
                        {segment.avgViewDurationSec}s
                      </span>
                    </div>
                  </div>

                  {/* Smooth SVG Retention Curve */}
                  <div className="space-y-1.5">
                    <div className="flex justify-between text-[11px] text-zinc-400 tabular-nums">
                      <span>Audience Retention</span>
                      <span>100% → {segment.retentionCurvePct.at(-1)}%</span>
                    </div>
                    <svg
                      role="img"
                      aria-label={`${segment.label} audience retention curve`}
                      viewBox="0 0 280 72"
                      className="w-full h-20 rounded-xl bg-studio-bg border border-white/[0.06]"
                    >
                      <line
                        x1="10"
                        y1="22"
                        x2="270"
                        y2="22"
                        className="stroke-white/[0.06]"
                        strokeDasharray="3 3"
                      />
                      <line
                        x1="10"
                        y1="44"
                        x2="270"
                        y2="44"
                        className="stroke-white/[0.06]"
                        strokeDasharray="3 3"
                      />
                      <polygon
                        points={curve.area}
                        className="fill-amber-400/15"
                      />
                      <polyline
                        fill="none"
                        points={curve.polyline}
                        strokeWidth="2"
                        strokeLinecap="round"
                        strokeLinejoin="round"
                        className="stroke-amber-400"
                      />
                      {curve.coords.map((pt, i) => (
                        <circle
                          key={`${segment.contentType}-pt-${i}`}
                          cx={pt.x}
                          cy={pt.y}
                          r={i === curve.coords.length - 1 ? 3.5 : 2}
                          className="fill-amber-300"
                        />
                      ))}
                    </svg>
                  </div>
                </div>
              );
            })}
          </div>
        </section>

        {/* Instagram Reels Unified Insights */}
        <section aria-labelledby="ig-insights-heading" className="studio-card overflow-hidden">
          <div className="px-6 py-4 border-b border-white/[0.06] flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2
                id="ig-insights-heading"
                className="text-sm font-semibold text-zinc-100"
              >
                Instagram Reels Insights
              </h2>
              <p className="text-xs text-zinc-400 mt-0.5">
                Unified views, 3-second skip rate, and save/share engagement
              </p>
            </div>
            <span className="studio-pill text-emerald-300 border-emerald-400/20 bg-emerald-500/10">
              Active Graph v27 Metrics
            </span>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs tabular-nums">
              <thead>
                <tr className="border-b border-white/[0.06] text-zinc-400 bg-white/[0.015]">
                  <th className="py-3 pl-6 pr-4 font-medium">Reel</th>
                  <th className="py-3 pr-4 font-medium">Views</th>
                  <th className="py-3 pr-4 font-medium">Reach</th>
                  <th className="py-3 pr-4 font-medium">3s Skip Rate</th>
                  <th className="py-3 pr-4 font-medium">Avg Watch</th>
                  <th className="py-3 pr-6 font-medium">Save + Share</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-white/[0.05] text-zinc-200">
                {snapshot.analytics.instagramReelsUnified.map((reel) => (
                  <tr key={reel.episodeId} className="hover:bg-white/[0.02] transition-colors">
                    <td className="py-3.5 pl-6 pr-4">
                      <div className="font-medium text-zinc-100">{reel.title}</div>
                      <div className="font-mono text-[11px] text-zinc-400 mt-0.5">
                        {reel.episodeId}
                      </div>
                    </td>
                    <td className="py-3.5 pr-4 font-semibold text-zinc-100">
                      {reel.views.toLocaleString()}
                    </td>
                    <td className="py-3.5 pr-4 text-zinc-300">
                      {reel.reach.toLocaleString()}
                    </td>
                    <td className="py-3.5 pr-4">
                      <span className="rounded-md bg-amber-500/10 border border-amber-400/20 px-2 py-0.5 font-mono text-[11px] text-amber-300">
                        {reel.reelsSkipRatePct.toFixed(1)}%
                      </span>
                    </td>
                    <td className="py-3.5 pr-4 text-zinc-200">
                      {reel.avgWatchTimeSec.toFixed(1)}s
                    </td>
                    <td className="py-3.5 pr-6 font-semibold text-emerald-300">
                      {reel.saveShareRatePct.toFixed(1)}%
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>

        {/* Self-Improving RL Status (Layers 1–3) + Manual Studio A/B Winner Form */}
        <section
          aria-labelledby="rl-status-heading"
          data-testid="rl-status-strip"
          className="space-y-4"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2
              id="rl-status-heading"
              className="inline-flex items-center gap-2 text-sm font-semibold text-zinc-100"
            >
              <Brain className="h-4 w-4 text-amber-400" aria-hidden="true" />
              <span>Self-Improving RL Status (Layers 1–3)</span>
            </h2>
            <span className="text-xs text-zinc-400">
              Mandatory &gt;=20% exploration floor · HITL ticket always required
            </span>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            <div className="studio-card p-4 space-y-1.5">
              <span className="text-[11px] font-mono uppercase tracking-wider text-amber-400">
                Layer 1 · Contextual Bandit
              </span>
              <p className="text-sm font-semibold text-zinc-100">
                {snapshot.rlStatus.layer1BanditMode}
              </p>
              <p className="text-xs text-zinc-400">
                {snapshot.rlStatus.layer1TrackedArms} arms ·{" "}
                {snapshot.rlStatus.layer1ExplorationFloorPct}% explore floor +
                beat-cliff attribution
              </p>
            </div>

            <div className="studio-card p-4 space-y-1.5">
              <span className="text-[11px] font-mono uppercase tracking-wider text-cyan-300">
                Layer 2 · Reflexion + GEPA
              </span>
              <p className="text-sm font-semibold text-zinc-100">
                {snapshot.rlStatus.layer2GepaPolicyVersion} (
                {snapshot.rlStatus.layer2LastEvalWinRatePct.toFixed(1)}% holdout)
              </p>
              <p className="text-xs text-zinc-400">
                {snapshot.rlStatus.layer2ReflexionMemories} beat-cliff causal
                critiques active in Pass 3/4
              </p>
            </div>

            <div className="studio-card p-4 space-y-1.5">
              <span className="text-[11px] font-mono uppercase tracking-wider text-violet-300">
                Layer 3 · 6 GB Offline QLoRA ORPO
              </span>
              <p className="text-sm font-semibold text-zinc-100">
                {snapshot.rlStatus.layer3PreferencePairs} /{" "}
                {snapshot.rlStatus.layer3OrpoThresholdPairs} Preference Pairs
              </p>
              <p className="text-xs text-zinc-400">
                {snapshot.rlStatus.layer3ActiveModelTag}
              </p>
            </div>
          </div>

          <StudioAbWinnerForm />
        </section>

        {/* Weekly Bandit Rewards */}
        <section aria-labelledby="bandit-heading" className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2
              id="bandit-heading"
              className="inline-flex items-center gap-2 text-sm font-semibold text-zinc-100"
            >
              <TrendingUp className="h-4 w-4 text-amber-400" aria-hidden="true" />
              <span>Winning Hook &amp; Style Patterns (80/20 Bandit)</span>
            </h2>
            <span className="inline-flex items-center gap-1.5 text-xs text-zinc-400">
              <Sparkles className="h-3.5 w-3.5 text-amber-400" aria-hidden="true" />
              Promotes top exemplars weekly
            </span>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            {snapshot.analytics.banditRewards.map((row) => (
              <div
                key={`${row.dimensionType}-${row.dimensionKey}`}
                className="studio-card p-4 space-y-3"
              >
                <div className="flex items-center justify-between gap-2 text-[11px]">
                  <span className="uppercase tracking-wider text-zinc-400">
                    {row.dimensionType.replace(/_/g, " ")}
                  </span>
                  <span className="rounded-full bg-white/[0.06] px-2 py-0.5 text-zinc-200 font-medium">
                    {row.allocationMode}
                  </span>
                </div>
                <p className="text-sm font-medium text-zinc-100 break-words">
                  {row.dimensionKey.replace(/_/g, " ")}
                </p>
                <div className="grid grid-cols-2 gap-2 pt-1 text-xs tabular-nums border-t border-white/[0.06]">
                  <div>
                    <span className="text-zinc-400 block text-[11px]">Reward</span>
                    <span className="text-emerald-300 font-semibold">
                      {row.compositeReward.toFixed(2)}
                    </span>
                  </div>
                  <div>
                    <span className="text-zinc-400 block text-[11px]">Save / Share</span>
                    <span className="text-zinc-100 font-semibold">
                      {row.ewmaSaveSharePct.toFixed(1)}%{" "}
                      <span className="text-zinc-400 font-normal">(n={row.sampleCount})</span>
                    </span>
                  </div>
                </div>
              </div>
            ))}
          </div>
        </section>
      </div>
    </StudioShell>
  );
}
