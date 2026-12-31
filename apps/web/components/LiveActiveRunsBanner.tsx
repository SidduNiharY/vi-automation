"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { ArrowRight, CheckCircle2, Clapperboard, Loader2 } from "lucide-react";
import {
  computeElapsedSinceIso,
  describeJobProgress,
  formatElapsedSeconds,
} from "@/lib/bff/job-progress";
import type { GenerationJobSummary } from "@/lib/bff/studio-data";

interface LiveActiveRunsBannerProps {
  initialJobs: GenerationJobSummary[];
}

interface RawApiJob {
  job_id?: string;
  episode_id?: string | null;
  channel_profile_id?: GenerationJobSummary["channelProfileId"];
  source_kind?: GenerationJobSummary["sourceKind"];
  concept_title?: string;
  status?: GenerationJobSummary["status"];
  current_stage?: string;
  selected_hook_idx?: number | null;
  created_at?: string;
}

function normalizePolledJob(raw: RawApiJob): GenerationJobSummary | null {
  if (!raw.job_id) return null;
  return {
    jobId: raw.job_id,
    episodeId: raw.episode_id ?? null,
    channelProfileId: raw.channel_profile_id ?? "tech_ai_explainers",
    sourceKind: raw.source_kind ?? "custom_prompt",
    conceptTitle: raw.concept_title ?? "Untitled Video",
    status: raw.status ?? "queued",
    currentStage: raw.current_stage ?? "script_compile",
    selectedHookIdx:
      typeof raw.selected_hook_idx === "number" ? raw.selected_hook_idx : null,
    createdAtIso: raw.created_at ?? new Date().toISOString(),
  };
}

export function LiveActiveRunsBanner({
  initialJobs,
}: LiveActiveRunsBannerProps) {
  const [jobs, setJobs] = useState<GenerationJobSummary[]>(initialJobs);
  const [justFinishedJob, setJustFinishedJob] =
    useState<GenerationJobSummary | null>(null);
  const [nowMs, setNowMs] = useState<number>(() => Date.now());

  const watchedIdsRef = useRef<Set<string>>(
    new Set(
      initialJobs
        .filter((j) => j.status === "queued" || j.status === "running")
        .map((j) => j.jobId),
    ),
  );

  const activeJobs = jobs.filter(
    (j) => j.status === "queued" || j.status === "running",
  );
  const previewReadyJobs = jobs.filter(
    (j) => j.status === "awaiting_cinema_approval",
  );
  const hasActive = activeJobs.length > 0;

  // Poll GET /api/v1/jobs immediately and every 3s while any job is queued/running
  useEffect(() => {
    if (!hasActive) return;

    let cancelled = false;

    async function pollJobs() {
      try {
        const res = await fetch("/api/v1/jobs", { cache: "no-store" });
        if (!res.ok || cancelled) return;
        const payload = (await res.json()) as { jobs?: RawApiJob[] };
        if (cancelled || !Array.isArray(payload.jobs)) return;

        const nextJobs = payload.jobs
          .map(normalizePolledJob)
          .filter((item): item is GenerationJobSummary => item !== null);

        for (const item of nextJobs) {
          if (item.status === "queued" || item.status === "running") {
            watchedIdsRef.current.add(item.jobId);
          } else if (
            item.status === "review_ready" &&
            watchedIdsRef.current.has(item.jobId)
          ) {
            setJustFinishedJob(item);
            watchedIdsRef.current.delete(item.jobId);
          }
        }

        setJobs(nextJobs);
      } catch {
        // Keep current state on transient network blips
      }
    }

    void pollJobs();
    const pollTimer = setInterval(() => {
      void pollJobs();
    }, 3000);

    return () => {
      cancelled = true;
      clearInterval(pollTimer);
    };
  }, [hasActive]);

  // 1s tick for smooth elapsed time display while generating
  useEffect(() => {
    if (!hasActive) return;
    const tick = setInterval(() => setNowMs(Date.now()), 1000);
    return () => clearInterval(tick);
  }, [hasActive]);

  if (!hasActive && previewReadyJobs.length === 0 && !justFinishedJob) {
    return null;
  }

  return (
    <div className="space-y-3" aria-live="polite">
      {previewReadyJobs.map((job) => (
        <section
          key={`preview-${job.jobId}`}
          data-testid="home-preview-ready-banner"
          className="studio-card border-studio-accent/50 bg-studio-accent/10 p-5 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4"
        >
          <div className="flex items-center gap-3 min-w-0">
            <Clapperboard
              className="h-5 w-5 text-studio-accent-text shrink-0"
              aria-hidden="true"
            />
            <div className="min-w-0">
              <p className="text-sm font-semibold text-studio-ink">
                Preview Ready — Review Storyboard &amp; Voice
              </p>
              <p className="text-xs text-studio-muted truncate">
                {job.conceptTitle}
                {typeof job.viralCriticScore === "number"
                  ? ` · Viral Score ${Math.round(job.viralCriticScore)}/100`
                  : ""}
              </p>
            </div>
          </div>

          <Link
            href="/create"
            className="studio-btn-primary py-2 px-4 text-xs shrink-0"
          >
            <span>Preview Ready — Review Storyboard</span>
            <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
          </Link>
        </section>
      ))}
      {activeJobs.map((job) => {
        const progress = describeJobProgress(job);
        const elapsedSec = computeElapsedSinceIso(job.createdAtIso, nowMs);

        return (
          <section
            key={job.jobId}
            data-testid="home-live-generating-banner"
            className="studio-card border-studio-accent/45 p-5 space-y-3"
          >
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex items-start gap-3 min-w-0">
                <div className="h-9 w-9 rounded-xl bg-studio-accent/15 border border-studio-accent/35 flex items-center justify-center text-studio-accent-text shrink-0">
                  <Loader2
                    className="h-4 w-4 animate-spin"
                    aria-hidden="true"
                  />
                </div>
                <div className="min-w-0">
                  <p className="text-sm font-semibold text-studio-ink">
                    {progress.headline}
                  </p>
                  <p className="text-xs text-studio-muted truncate">
                    {job.conceptTitle}
                  </p>
                </div>
              </div>

              <div className="flex items-center gap-3 shrink-0">
                <span className="studio-pill tabular-nums">
                  Elapsed: {formatElapsedSeconds(elapsedSec)}
                </span>
                <Link
                  href="/create"
                  className="studio-btn-secondary py-1.5 px-3 text-xs"
                >
                  <span>View Progress</span>
                  <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                </Link>
              </div>
            </div>

            <div
              role="progressbar"
              aria-label={`Progress creating ${job.conceptTitle}`}
              aria-valuenow={progress.percent}
              aria-valuemin={0}
              aria-valuemax={100}
              className="h-2 w-full rounded-full bg-studio-border overflow-hidden"
            >
              <div
                className={`h-full rounded-full bg-studio-accent transition-all duration-500 ${progress.widthClass}`}
              />
            </div>
          </section>
        );
      })}

      {justFinishedJob && (
        <section
          data-testid="home-video-ready-banner"
          className="studio-card border-studio-safe-border/45 bg-studio-safe-bg/10 p-5 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4"
        >
          <div className="flex items-center gap-3 min-w-0">
            <CheckCircle2
              className="h-5 w-5 text-studio-safe-text shrink-0"
              aria-hidden="true"
            />
            <div className="min-w-0">
              <p className="text-sm font-semibold text-studio-ink">
                Your video is ready!
              </p>
              <p className="text-xs text-studio-muted truncate">
                {justFinishedJob.conceptTitle}
              </p>
            </div>
          </div>

          <Link
            href={
              justFinishedJob.episodeId
                ? `/review?episode=${encodeURIComponent(justFinishedJob.episodeId)}`
                : "/review"
            }
            className="studio-btn-primary py-2 px-4 text-xs shrink-0"
          >
            <span>Watch Video</span>
            <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
          </Link>
        </section>
      )}
    </div>
  );
}
