import {
  ChevronDown,
  PlayCircle,
  Sparkles,
  TrendingUp,
} from "lucide-react";
import { StudioAbWinnerForm } from "@/components/StudioAbWinnerForm";
import { StudioShell } from "@/components/StudioShell";
import {
  fetchLiveAnalytics,
  resolveOwnerLogin,
} from "@/lib/bff/server-client";

const TAG_FRIENDLY: Record<string, string> = {
  banger_keep: "Great video!",
  weak_hook: "Weak opening",
  slow_pacing: "Too slow",
  caption_overlap: "Captions overlap",
  robotic_voice: "Fix voice",
  visual_mismatch: "Visuals off",
  audio_mix: "Audio balance",
};

const WIDTH_BUCKET_CLASS: Record<number, string> = {
  0: "w-0",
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

function widthClassFor(current: number, target: number): string {
  if (target <= 0 || current <= 0) return "w-0";
  const pct = Math.min(100, Math.max(10, Math.round((current / target) * 10) * 10));
  return WIDTH_BUCKET_CLASS[pct] ?? "w-[10%]";
}

export default async function AnalyticsPage() {
  const ownerLogin = await resolveOwnerLogin();
  const data = await fetchLiveAnalytics(ownerLogin);
  const { rlProgress } = data;
  const tagEntries = Object.entries(rlProgress.recentFeedbackTags);

  return (
    <StudioShell
      activeNav="performance"
      tierMode={data.tierMode}
      allowCloudAi={data.allowCloudAi}
      ownerLogin={ownerLogin}
    >
      <div className="space-y-8">
        {/* Plain-English Header */}
        <div className="space-y-1">
          <h1 className="text-2xl sm:text-3xl font-semibold tracking-tight text-studio-ink">
            How Your Videos Are Doing
          </h1>
          <p className="text-sm text-studio-muted max-w-2xl">
            Track watch-through performance, see how your ratings teach the AI,
            and log winning YouTube thumbnails.
          </p>
        </div>

        {/* Visual AI Self-Improvement Progress */}
        <section
          aria-labelledby="ai-learning-heading"
          data-testid="rl-status-strip"
          className="studio-card p-6 space-y-5"
        >
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <h2
                id="ai-learning-heading"
                className="text-base font-semibold text-studio-ink flex items-center gap-2"
              >
                <Sparkles
                  className="h-4 w-4 text-studio-accent-text"
                  aria-hidden="true"
                />
                <span>AI Self-Improvement Progress</span>
              </h2>
              <p className="text-xs text-studio-muted mt-0.5">
                Your ratings automatically teach the AI better hooks and pacing
                over time.
              </p>
            </div>
            <span className="studio-pill-safe tabular-nums">
              {rlProgress.ratingsCollected} Ratings Collected
            </span>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {/* Milestone 1: Smart Prompt Tuning (25 ratings) */}
            <div className="studio-subcard p-4 space-y-2.5">
              <div className="flex items-center justify-between text-xs">
                <span className="font-semibold text-studio-ink">
                  Automatic Script &amp; Hook Tuning
                </span>
                <span
                  data-testid="rl-gepa-progress"
                  className="font-semibold text-studio-accent-text tabular-nums"
                >
                  {rlProgress.ratingsCollected} / {rlProgress.gepaTarget}
                </span>
              </div>
              <div
                role="progressbar"
                aria-label="Ratings collected toward automatic script tuning"
                aria-valuenow={Math.min(
                  rlProgress.ratingsCollected,
                  rlProgress.gepaTarget,
                )}
                aria-valuemin={0}
                aria-valuemax={rlProgress.gepaTarget}
                className="h-2 w-full rounded-full bg-studio-border overflow-hidden"
              >
                <div
                  className={`h-full rounded-full bg-studio-accent transition-all ${widthClassFor(
                    rlProgress.ratingsCollected,
                    rlProgress.gepaTarget,
                  )}`}
                />
              </div>
              <p className="text-xs text-studio-muted">
                {rlProgress.layer2Ready
                  ? "Ready! The studio has enough ratings to automatically refine prompts."
                  : `Rate ${Math.max(0, rlProgress.gepaTarget - rlProgress.ratingsCollected)} more videos to unlock automatic prompt improvements.`}
              </p>
            </div>

            {/* Milestone 2: Custom Local Model Training (100 ratings) */}
            <div className="studio-subcard p-4 space-y-2.5">
              <div className="flex items-center justify-between text-xs">
                <span className="font-semibold text-studio-ink">
                  Personal Style Training (Local)
                </span>
                <span
                  data-testid="rl-orpo-progress"
                  className="font-semibold text-studio-safe-text tabular-nums"
                >
                  {rlProgress.ratingsCollected} / {rlProgress.orpoTarget}
                </span>
              </div>
              <div
                role="progressbar"
                aria-label="Ratings collected toward personal local AI training"
                aria-valuenow={Math.min(
                  rlProgress.ratingsCollected,
                  rlProgress.orpoTarget,
                )}
                aria-valuemin={0}
                aria-valuemax={rlProgress.orpoTarget}
                className="h-2 w-full rounded-full bg-studio-border overflow-hidden"
              >
                <div
                  className={`h-full rounded-full bg-studio-safe-text transition-all ${widthClassFor(
                    rlProgress.ratingsCollected,
                    rlProgress.orpoTarget,
                  )}`}
                />
              </div>
              <p className="text-xs text-studio-muted">
                {rlProgress.layer3Ready
                  ? "Ready! You have enough ratings to fine-tune your local story writer."
                  : `Collect ${Math.max(0, rlProgress.orpoTarget - rlProgress.ratingsCollected)} more ratings to train a personalized local writer on jarvis.`}
              </p>
            </div>
          </div>

          {tagEntries.length > 0 && (
            <div className="space-y-2 pt-2 border-t border-studio-border">
              <span className="text-xs font-medium text-studio-muted block">
                Most common notes you have shared:
              </span>
              <div className="flex flex-wrap gap-2">
                {tagEntries.map(([tag, count]) => (
                  <span key={tag} className="studio-pill tabular-nums">
                    <span>{TAG_FRIENDLY[tag] ?? tag.replace(/_/g, " ")}</span>
                    <span className="font-semibold text-studio-ink">
                      ×{count}
                    </span>
                  </span>
                ))}
              </div>
            </div>
          )}
        </section>

        {/* Record YouTube A/B Winner Form */}
        <StudioAbWinnerForm />

        {/* Channel Performance Overview */}
        <section aria-labelledby="channel-perf-heading" className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2
                id="channel-perf-heading"
                className="text-base font-semibold text-studio-ink flex items-center gap-2"
              >
                <PlayCircle
                  className="h-4 w-4 text-studio-accent-text"
                  aria-hidden="true"
                />
                <span>YouTube &amp; Instagram Benchmarks</span>
              </h2>
              <p className="text-xs text-studio-muted mt-0.5">
                {data.snapshotsCount > 0
                  ? `${data.snapshotsCount} live performance snapshots synced from your channels.`
                  : "Sample goals shown until your first published videos gather 48-hour metrics."}
              </p>
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {data.baseline.youtubeByContentType.map((segment) => (
              <div key={segment.contentType} className="studio-card p-5 space-y-4">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <span className="text-xs font-semibold text-studio-accent-text">
                      {segment.contentType === "SHORTS"
                        ? "Vertical Shorts (9:16)"
                        : "Full YouTube Videos (16:9)"}
                    </span>
                    <h3 className="text-base font-semibold text-studio-ink mt-0.5">
                      {segment.label}
                    </h3>
                  </div>
                  <span className="studio-pill-safe tabular-nums">
                    ${segment.rpmUsd.toFixed(2)} / 1k views
                  </span>
                </div>

                <div className="grid grid-cols-3 gap-2.5 tabular-nums">
                  <div className="studio-subcard p-3">
                    <span className="text-[11px] text-studio-muted block">
                      Views
                    </span>
                    <span className="text-sm font-semibold text-studio-ink">
                      {segment.views28d.toLocaleString()}
                    </span>
                  </div>
                  <div className="studio-subcard p-3">
                    <span className="text-[11px] text-studio-muted block">
                      Watched %
                    </span>
                    <span className="text-sm font-semibold text-studio-accent-text">
                      {segment.avgViewPercentage.toFixed(1)}%
                    </span>
                  </div>
                  <div className="studio-subcard p-3">
                    <span className="text-[11px] text-studio-muted block">
                      Avg Time
                    </span>
                    <span className="text-sm font-semibold text-studio-ink">
                      {segment.avgViewDurationSec}s
                    </span>
                  </div>
                </div>
              </div>
            ))}
          </div>
        </section>

        {/* Collapsible Technical AI Learning Details Drawer */}
        <details
          data-testid="technical-rl-drawer"
          className="studio-card p-5 group"
        >
          <summary className="flex items-center justify-between cursor-pointer list-none text-xs font-semibold text-studio-muted hover:text-studio-ink">
            <span className="inline-flex items-center gap-2">
              <TrendingUp className="h-4 w-4 text-studio-accent-text" aria-hidden="true" />
              <span>Technical AI Learning Details</span>
            </span>
            <ChevronDown
              className="h-4 w-4 transition-transform group-open:rotate-180"
              aria-hidden="true"
            />
          </summary>

          <div className="mt-4 pt-4 border-t border-studio-border space-y-4 text-xs">
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
              <div className="studio-subcard p-3.5 space-y-1">
                <span className="text-studio-muted block">
                  Layer 1 · Hook &amp; Style Explorer
                </span>
                <span className="font-semibold text-studio-ink">
                  {rlProgress.layer1Active ? "Active (80/20 split)" : "Idle"}
                </span>
                <span className="text-[11px] text-studio-muted block">
                  Balances top-performing styles with 20% fresh experiments
                </span>
              </div>
              <div className="studio-subcard p-3.5 space-y-1">
                <span className="text-studio-muted block">
                  Saved Video Trajectories
                </span>
                <span className="font-semibold text-studio-ink tabular-nums">
                  {rlProgress.trajectoriesCount} episodes ·{" "}
                  {rlProgress.retentionCurvesCount} retention curves
                </span>
                <span className="text-[11px] text-studio-muted block">
                  Used to spot exact moments where viewers drop off
                </span>
              </div>
              <div className="studio-subcard p-3.5 space-y-1">
                <span className="text-studio-muted block">
                  Human Approval Safeguard
                </span>
                <span className="font-semibold text-studio-safe-text">
                  Always Required
                </span>
                <span className="text-[11px] text-studio-muted block">
                  AI learning adjusts drafts only; never auto-publishes
                </span>
              </div>
            </div>
          </div>
        </details>
      </div>
    </StudioShell>
  );
}
