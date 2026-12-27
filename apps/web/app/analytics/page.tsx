import { headers } from "next/headers";
import { StudioShell } from "@/components/StudioShell";
import { getStudioSnapshot } from "@/lib/bff/studio-data";
import { VERIFIED_OWNER_HEADER } from "@/lib/security/constants";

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
        <div className="border-b border-studio-border pb-5">
          <p className="font-mono text-xs uppercase tracking-widest text-amber-300">
            04 · Monetization &amp; Closed-Loop Retention Optimizer
          </p>
          <h1 className="mt-1 text-2xl sm:text-3xl font-bold tracking-tight text-slate-50">
            YouTube creatorContentType, Unified IG Views &amp; EWMA Bandit
          </h1>
          <p className="mt-1.5 text-sm text-slate-300 max-w-3xl">
            Weekly official API sync at T+24h, T+7d, and T+28d steering next week&apos;s hooks and topics via 80% exploit / 20% explore Thompson Sampling. Deprecated IG plays/impressions metrics are permanently excluded.
          </p>
        </div>

        {/* YouTube Long-Form vs Shorts Retention & RPM */}
        <section
          aria-labelledby="yt-analytics-heading"
          className="rounded-xl border border-studio-border bg-studio-panel p-6 space-y-4"
        >
          <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
            <div>
              <h2
                id="yt-analytics-heading"
                className="text-base font-semibold text-slate-100"
              >
                YouTube Analytics v2 · Segmented by creatorContentType (28-Day Rolling)
              </h2>
              <p className="text-xs text-slate-400">
                VIDEO_ON_DEMAND (Long-Form 16:9) vs. SHORTS (9:16 100% Claim-Free Creator Pool)
              </p>
            </div>
            <span className="font-mono text-xs text-cyan-200">
              Scopes: yt-analytics.readonly + yt-analytics-monetary.readonly
            </span>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
            {snapshot.analytics.youtubeByContentType.map((segment) => (
              <div
                key={segment.contentType}
                className="rounded-lg border border-studio-border bg-studio-elevated/60 p-4 space-y-4"
              >
                <div className="flex items-center justify-between">
                  <div>
                    <span className="font-mono text-xs text-amber-300">
                      {segment.contentType}
                    </span>
                    <h3 className="text-sm font-bold text-slate-100">
                      {segment.label}
                    </h3>
                  </div>
                  <div className="text-right font-mono">
                    <div className="text-base font-bold text-emerald-300">
                      ${segment.rpmUsd.toFixed(2)} RPM
                    </div>
                    <div className="text-[11px] text-slate-400">
                      +{segment.subscribersGained.toLocaleString()} subs
                    </div>
                  </div>
                </div>

                <div className="grid grid-cols-3 gap-2 font-mono text-xs">
                  <div className="rounded bg-studio-bg p-2.5 border border-studio-border">
                    <div className="text-[11px] text-slate-400">Views</div>
                    <div className="font-semibold text-slate-100">
                      {segment.views28d.toLocaleString()}
                    </div>
                  </div>
                  <div className="rounded bg-studio-bg p-2.5 border border-studio-border">
                    <div className="text-[11px] text-slate-400">Avg View %</div>
                    <div className="font-semibold text-cyan-200">
                      {segment.avgViewPercentage.toFixed(1)}%
                    </div>
                  </div>
                  <div className="rounded bg-studio-bg p-2.5 border border-studio-border">
                    <div className="text-[11px] text-slate-400">Avg Watch</div>
                    <div className="font-semibold text-slate-100">
                      {segment.avgViewDurationSec}s
                    </div>
                  </div>
                </div>

                {/* Accessible SVG/Bar Retention Curve (zero external CDNs, zero inline style CSP violations) */}
                <div>
                  <div className="flex justify-between font-mono text-[11px] text-slate-400 mb-1.5">
                    <span>Retention Curve (elapsedVideoTimeRatio)</span>
                    <span>Start 100% -&gt; End {segment.retentionCurvePct.at(-1)}%</span>
                  </div>
                  <svg
                    role="img"
                    aria-label={`${segment.label} audience retention curve`}
                    viewBox="0 0 240 56"
                    className="w-full h-14 rounded bg-studio-bg border border-studio-border p-1.5"
                  >
                    {segment.retentionCurvePct.map((pct, idx) => {
                      const barHeight = Math.max(4, Math.round((pct / 100) * 44));
                      const x = idx * 30 + 4;
                      const y = 50 - barHeight;
                      return (
                        <rect
                          key={`${segment.contentType}-${idx}`}
                          x={x}
                          y={y}
                          width={22}
                          height={barHeight}
                          rx={3}
                          className="fill-cyan-400/75"
                        />
                      );
                    })}
                  </svg>
                </div>
              </div>
            ))}
          </div>
        </section>

        {/* Instagram Reels Unified `views` + `reels_skip_rate` + Save/Share */}
        <section
          aria-labelledby="ig-insights-heading"
          className="rounded-xl border border-studio-border bg-studio-panel p-6 space-y-4"
        >
          <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
            <div>
              <h2
                id="ig-insights-heading"
                className="text-base font-semibold text-slate-100"
              >
                Instagram Graph Insights · Unified views &amp; 3-Second reels_skip_rate
              </h2>
              <p className="text-xs text-slate-400">
                Uses active v22+/v27 metrics (views, reach, reels_skip_rate, ig_reels_avg_watch_time, saved, shares).
              </p>
            </div>
            <span className="rounded border border-emerald-400/30 bg-emerald-500/10 px-2.5 py-1 font-mono text-xs text-emerald-200">
              0 Deprecated plays / impressions Calls
            </span>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-studio-border font-mono text-slate-400">
                  <th className="py-2.5 pr-4">Reel Episode</th>
                  <th className="py-2.5 pr-4">Unified views</th>
                  <th className="py-2.5 pr-4">Reach</th>
                  <th className="py-2.5 pr-4">reels_skip_rate (3s)</th>
                  <th className="py-2.5 pr-4">Avg Watch Time</th>
                  <th className="py-2.5">Save + Share Rate</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-studio-border/60 text-slate-200">
                {snapshot.analytics.instagramReelsUnified.map((reel) => (
                  <tr key={reel.episodeId}>
                    <td className="py-3 pr-4">
                      <div className="font-semibold text-slate-100">
                        {reel.title}
                      </div>
                      <div className="font-mono text-[11px] text-slate-400">
                        {reel.episodeId}
                      </div>
                    </td>
                    <td className="py-3 pr-4 font-mono font-semibold text-slate-100">
                      {reel.views.toLocaleString()}
                    </td>
                    <td className="py-3 pr-4 font-mono text-slate-300">
                      {reel.reach.toLocaleString()}
                    </td>
                    <td className="py-3 pr-4 font-mono text-amber-200">
                      {reel.reelsSkipRatePct.toFixed(1)}%
                    </td>
                    <td className="py-3 pr-4 font-mono text-cyan-200">
                      {reel.avgWatchTimeSec.toFixed(1)}s
                    </td>
                    <td className="py-3 font-mono font-semibold text-emerald-300">
                      {reel.saveShareRatePct.toFixed(1)}%
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>

        {/* Weekly EWMA Thompson Sampling Bandit Rewards */}
        <section
          aria-labelledby="bandit-heading"
          className="rounded-xl border border-studio-border bg-studio-panel p-6 space-y-4"
        >
          <div>
            <h2
              id="bandit-heading"
              className="text-base font-semibold text-slate-100"
            >
              Weekly EWMA Thompson Sampling Feature Attribution (80% Exploit / 20% Explore)
            </h2>
            <p className="text-xs text-slate-400">
              Composite rewards bounded by anti-template visual diversity so top hooks scale without collapsing channel originality.
            </p>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            {snapshot.analytics.banditRewards.map((row) => (
              <div
                key={`${row.dimensionType}-${row.dimensionKey}`}
                className="rounded-lg border border-studio-border bg-studio-elevated/60 p-4 space-y-2.5"
              >
                <div className="flex items-center justify-between font-mono text-[11px]">
                  <span className="uppercase text-slate-400">
                    {row.dimensionType} · {row.platform}
                  </span>
                  <span className="rounded bg-amber-500/15 px-2 py-0.5 text-amber-200">
                    {row.allocationMode}
                  </span>
                </div>
                <p className="font-mono text-xs font-semibold text-slate-100 break-words">
                  {row.dimensionKey}
                </p>
                <div className="grid grid-cols-2 gap-2 pt-1 font-mono text-xs">
                  <div>
                    <span className="text-slate-400 block text-[10px]">
                      Composite Reward
                    </span>
                    <span className="text-emerald-300 font-bold">
                      {row.compositeReward.toFixed(2)}
                    </span>
                  </div>
                  <div>
                    <span className="text-slate-400 block text-[10px]">
                      EWMA Save/Share
                    </span>
                    <span className="text-cyan-200 font-semibold">
                      {row.ewmaSaveSharePct.toFixed(1)}% (n={row.sampleCount})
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
