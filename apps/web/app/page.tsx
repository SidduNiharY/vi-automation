import Link from "next/link";
import {
  ArrowRight,
  CheckCircle2,
  ChevronDown,
  Clock,
  Film,
  PlusCircle,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { LiveActiveRunsBanner } from "@/components/LiveActiveRunsBanner";
import { StudioShell } from "@/components/StudioShell";
import {
  fetchLiveOverview,
  resolveOwnerLogin,
  type LiveEpisode,
} from "@/lib/bff/server-client";
import type { GenerationJobSummary } from "@/lib/bff/studio-data";

const EPISODE_STAGE_LABEL: Record<
  string,
  { text: string; tone: "safe" | "accent" | "muted" | "danger" }
> = {
  awaiting_ticket: { text: "Ready to Review", tone: "accent" },
  qa_passed: { text: "Ready to Review", tone: "accent" },
  rendered: { text: "Ready to Review", tone: "accent" },
  approved_draft: { text: "Saved as Draft", tone: "safe" },
  approved_scheduled: { text: "Scheduled", tone: "safe" },
  rejected: { text: "Rejected", tone: "danger" },
  intake_verified: { text: "In Progress", tone: "muted" },
  story_compiled: { text: "In Progress", tone: "muted" },
  audio_aligned: { text: "In Progress", tone: "muted" },
};

const JOB_STATUS_LABEL: Record<
  GenerationJobSummary["status"],
  { text: string; tone: "safe" | "accent" | "muted" | "danger" }
> = {
  queued: { text: "Generating", tone: "accent" },
  awaiting_hook_pick: { text: "Pick Opening Hook", tone: "muted" },
  awaiting_cinema_approval: {
    text: "Preview Ready — Check & Approve",
    tone: "accent",
  },
  running: { text: "Generating", tone: "accent" },
  review_ready: { text: "Ready to Review", tone: "safe" },
  failed: { text: "Needs Attention", tone: "danger" },
  cancelled: { text: "Cancelled", tone: "muted" },
};

const STAGE_FRIENDLY: Record<string, string> = {
  script_compile: "Writing Script",
  voice_align: "Recording Voices",
  storyboard_preview: "Preview Ready",
  art_depth: "Creating Visuals",
  blender_3d: "Rendering 3D Scenes",
  render_cinema: "Full Cinema Render",
  music: "Adding Music & SFX",
  render_60fps: "Rendering 60fps Video",
  qa_vlm: "Quality Check",
  review_ready: "Ready to Watch",
};

function pillClass(tone: "safe" | "accent" | "muted" | "danger"): string {
  switch (tone) {
    case "safe":
      return "studio-pill-safe";
    case "accent":
      return "studio-pill-accent";
    case "danger":
      return "studio-pill-danger";
    default:
      return "studio-pill";
  }
}

function formatDuration(ep: LiveEpisode): string {
  const shortSec = ep.formats.short9x16.durationSec;
  const longSec = ep.formats.longForm16x9.durationSec;
  if (longSec > 0 && shortSec > 0) {
    return `${shortSec}s Short · ${Math.round(longSec / 60)}m Full`;
  }
  if (longSec > 0) {
    return `${Math.round(longSec / 60)}m Full Video`;
  }
  return `${shortSec || 45}s Short Video`;
}

export default async function HomePage() {
  const ownerLogin = await resolveOwnerLogin();
  const overview = await fetchLiveOverview(ownerLogin);

  const hasContent =
    overview.episodes.length > 0 || overview.recentJobs.length > 0;
  const recentActiveJobs = overview.recentJobs.filter(
    (job) => job.status === "queued" || job.status === "running",
  ).length;
  const currentlyGeneratingCount =
    overview.recentJobs.length < 10
      ? recentActiveJobs
      : overview.activeJobsCount;

  return (
    <StudioShell
      activeNav="home"
      tierMode={overview.tierMode}
      allowCloudAi={overview.allowCloudAi}
      ownerLogin={ownerLogin}
    >
      <div className="space-y-8">
        {/* Welcome Hero */}
        <section className="studio-card p-6 sm:p-8 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-6">
          <div className="space-y-2.5 max-w-xl">
            <div className="inline-flex flex-wrap items-center gap-2">
              <span
                data-testid="home-safe-chip"
                className="studio-pill-safe"
              >
                <ShieldCheck className="h-3.5 w-3.5" aria-hidden="true" />
                <span>
                  {overview.allowCloudAi
                    ? "Cloud AI Enabled · All Safe"
                    : "Free Local AI · $0 · All Safe"}
                </span>
              </span>
              {overview.gpuBlackoutActive && (
                <span className="studio-pill-accent">
                  <Clock className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Quiet GPU Hours · Jobs Queue Automatically</span>
                </span>
              )}
            </div>

            <h1 className="text-2xl sm:text-3xl font-semibold tracking-tight text-studio-ink">
              Welcome to Your Video Studio
            </h1>
            <p className="text-sm text-studio-muted leading-relaxed">
              Turn any idea into a 60fps YouTube video, Short, or Instagram Reel —
              written, voiced, and rendered privately on your own computer.
            </p>
          </div>

          <div className="flex flex-col sm:items-end gap-2 shrink-0">
            <Link
              href="/create"
              data-testid="home-create-cta"
              className="studio-btn-primary px-5 py-3 text-sm"
            >
              <PlusCircle className="h-4 w-4" aria-hidden="true" />
              <span>Create New Video</span>
            </Link>
            <span className="text-xs text-studio-muted">
              Guided 4-step creator · takes ~2 minutes
            </span>
          </div>
        </section>

        {/* Quick Summary Strip */}
        <section
          aria-label="Studio summary"
          className="grid grid-cols-1 sm:grid-cols-3 gap-4"
        >
          <div className="studio-card p-5 space-y-1">
            <span className="text-xs font-medium text-studio-muted">
              Videos Ready to Watch
            </span>
            <p className="text-2xl font-semibold text-studio-ink tabular-nums">
              {overview.episodes.length}
            </p>
            <p className="text-xs text-studio-muted">
              Preview and approve before anything is uploaded
            </p>
          </div>

          <div className="studio-card p-5 space-y-1">
            <span className="text-xs font-medium text-studio-muted">
              Currently Generating
            </span>
            <p
              data-testid="home-generating-count"
              className="text-2xl font-semibold text-studio-ink tabular-nums"
            >
              {currentlyGeneratingCount}
            </p>
            <p className="text-xs text-studio-muted">
              Active local script, voice, and video renders
            </p>
          </div>

          <div className="studio-card p-5 space-y-1">
            <span className="text-xs font-medium text-studio-muted">
              AI Mode &amp; Cost
            </span>
            <p className="text-2xl font-semibold text-studio-ink">
              {overview.allowCloudAi ? "Cloud Mode" : "$0 Local"}
            </p>
            <p className="text-xs text-studio-muted">
              {overview.allowCloudAi
                ? "Optional paid cloud tools enabled in Settings"
                : "Runs on your jarvis laptop — zero cloud bills"}
            </p>
          </div>
        </section>

        {/* Live Generating Progress / Auto-Ready Banner */}
        <LiveActiveRunsBanner initialJobs={overview.recentJobs} />

        {/* Recent Videos & Active Jobs */}
        <section aria-labelledby="recent-videos-heading" className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2
                id="recent-videos-heading"
                className="text-base font-semibold text-studio-ink"
              >
                Your Recent Videos
              </h2>
              <p className="text-xs text-studio-muted mt-0.5">
                Watch finished renders or check on videos currently being created
              </p>
            </div>
            {overview.episodes.length > 0 && (
              <Link
                href="/review"
                className="inline-flex items-center gap-1.5 text-xs font-semibold text-studio-accent-text hover:underline"
              >
                <span>Open Videos</span>
                <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
              </Link>
            )}
          </div>

          {!hasContent ? (
            <div
              data-testid="home-empty-state"
              className="studio-card p-8 sm:p-10 text-center space-y-4"
            >
              <div className="mx-auto h-12 w-12 rounded-2xl bg-studio-accent/15 border border-studio-accent/30 flex items-center justify-center text-studio-accent-text">
                <Film className="h-6 w-6" aria-hidden="true" />
              </div>
              <div className="space-y-1.5 max-w-md mx-auto">
                <h3 className="text-base font-semibold text-studio-ink">
                  No videos created yet
                </h3>
                <p className="text-sm text-studio-muted">
                  Pick a topic or paste a link, choose your favorite opening hook,
                  and let your studio render a 60fps video automatically.
                </p>
              </div>
              <div>
                <Link href="/create" className="studio-btn-primary">
                  <Sparkles className="h-4 w-4" aria-hidden="true" />
                  <span>Create Your First Video</span>
                </Link>
              </div>
            </div>
          ) : (
            <div className="space-y-4">
              {overview.episodes.length > 0 && (
                <div className="studio-card divide-y divide-studio-border overflow-hidden">
                  {overview.episodes.map((ep) => {
                    const badge = EPISODE_STAGE_LABEL[ep.stage] ?? {
                      text: "Ready to Review",
                      tone: "accent" as const,
                    };
                    return (
                      <div
                        key={ep.episodeId}
                        className="p-5 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 hover:bg-studio-hover/40 transition-colors"
                      >
                        <div className="space-y-1.5 min-w-0 flex-1">
                          <div className="flex flex-wrap items-center gap-2">
                            <span className={pillClass(badge.tone)}>
                              <CheckCircle2 className="h-3 w-3" aria-hidden="true" />
                              {badge.text}
                            </span>
                            <span className="text-xs text-studio-muted">
                              {ep.profileLabel}
                            </span>
                          </div>
                          <h3 className="text-sm sm:text-base font-semibold text-studio-ink leading-snug">
                            {ep.title}
                          </h3>
                          <p className="text-xs text-studio-muted">
                            {formatDuration(ep)} · 60fps smooth playback
                          </p>
                        </div>

                        <Link
                          href={`/review?episode=${encodeURIComponent(ep.episodeId)}`}
                          className="studio-btn-secondary shrink-0 text-xs py-2 px-3.5"
                        >
                          <span>Watch &amp; Review</span>
                          <ArrowRight className="h-3.5 w-3.5 text-studio-accent-text" aria-hidden="true" />
                        </Link>
                      </div>
                    );
                  })}
                </div>
              )}

              {overview.recentJobs.length > 0 && (
                <div className="studio-card overflow-hidden">
                  <div className="px-5 py-3.5 border-b border-studio-border">
                    <h3 className="text-xs font-semibold text-studio-ink">
                      Recent Video Generation Runs
                    </h3>
                    <p className="text-xs text-studio-muted">
                      Live progress of videos queued or rendered on jarvis
                    </p>
                  </div>
                  <div className="divide-y divide-studio-border">
                    {overview.recentJobs.slice(0, 6).map((job) => {
                      const badge = JOB_STATUS_LABEL[job.status] ?? {
                        text: "Generating",
                        tone: "accent" as const,
                      };
                      const stageText =
                        STAGE_FRIENDLY[job.currentStage] ?? "Processing";
                      return (
                        <div
                          key={job.jobId}
                          className="px-5 py-4 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3"
                        >
                          <div className="space-y-1 min-w-0">
                            <div className="flex flex-wrap items-center gap-2">
                              <span className={pillClass(badge.tone)}>
                                {badge.text}
                              </span>
                              <span className="text-xs text-studio-muted">
                                Step: {stageText}
                              </span>
                            </div>
                            <p className="text-sm font-medium text-studio-ink truncate">
                              {job.conceptTitle}
                            </p>
                          </div>

                          {job.episodeId && job.status === "review_ready" ? (
                            <Link
                              href={`/review?episode=${encodeURIComponent(job.episodeId)}`}
                              className="studio-btn-secondary shrink-0 text-xs py-2 px-3"
                            >
                              <span>Watch Video</span>
                              <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                            </Link>
                          ) : (
                            <Link
                              href="/create"
                              className="text-xs font-medium text-studio-accent-text hover:underline shrink-0"
                            >
                              Open Creator
                            </Link>
                          )}
                        </div>
                      );
                    })}
                  </div>
                </div>
              )}
            </div>
          )}
        </section>

        {/* Collapsible Technical Details */}
        <details className="studio-card p-5 group">
          <summary className="flex items-center justify-between cursor-pointer list-none text-xs font-semibold text-studio-muted hover:text-studio-ink">
            <span>Technical Details (Storage, GPU Schedule &amp; Connection)</span>
            <ChevronDown
              className="h-4 w-4 transition-transform group-open:rotate-180"
              aria-hidden="true"
            />
          </summary>
          <div className="mt-4 pt-4 border-t border-studio-border grid grid-cols-1 sm:grid-cols-3 gap-4 text-xs">
            <div className="studio-subcard p-3.5 space-y-1">
              <span className="text-studio-muted block">Free Storage Space</span>
              <span
                data-testid="nvme-free-gb"
                className="font-semibold text-studio-ink tabular-nums"
              >
                {overview.nvmeFreeGb.toFixed(1)} GB free /{" "}
                {overview.nvmeTotalGb.toFixed(0)} GB
              </span>
              <span className="text-[11px] text-studio-muted block">
                Auto-pauses below {overview.nvmeHardStopGb} GB free
              </span>
            </div>
            <div className="studio-subcard p-3.5 space-y-1">
              <span className="text-studio-muted block">Quiet GPU Hours</span>
              <span
                data-testid="gpu-blackout-window"
                className="font-semibold text-studio-ink tabular-nums"
              >
                01:00–05:00 IST
              </span>
              <span className="text-[11px] text-studio-muted block">
                Shares GPU safely with TechRadarBrain
              </span>
            </div>
            <div className="studio-subcard p-3.5 space-y-1">
              <span className="text-studio-muted block">Studio Backend</span>
              <span className="font-semibold text-studio-ink">
                {overview.liveConnected ? "Connected to jarvis DB" : "Standalone preview"}
              </span>
              <span className="text-[11px] text-studio-muted block">
                Public internet access: Disabled
              </span>
            </div>
          </div>
        </details>
      </div>
    </StudioShell>
  );
}
