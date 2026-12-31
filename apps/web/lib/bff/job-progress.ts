import type { GenerationJobSummary } from "@/lib/bff/studio-data";

export interface JobProgressDescriptor {
  headline: string;
  widthClass: string;
  percent: number;
  isActive: boolean;
}

export function describeJobProgress(
  job: Pick<GenerationJobSummary, "status" | "currentStage">,
): JobProgressDescriptor {
  if (job.status === "review_ready" || job.currentStage === "review_ready") {
    return {
      headline: "Your video is ready!",
      widthClass: "w-full",
      percent: 100,
      isActive: false,
    };
  }
  if (job.status === "failed") {
    return {
      headline: "Video creation paused — needs attention",
      widthClass: "w-[20%]",
      percent: 20,
      isActive: false,
    };
  }
  if (job.status === "queued") {
    return {
      headline: "Starting on jarvis...",
      widthClass: "w-[8%]",
      percent: 8,
      isActive: true,
    };
  }

  switch (job.currentStage) {
    case "script_compile":
      return {
        headline: "Step 1 of 6: Writing your script...",
        widthClass: "w-[20%]",
        percent: 20,
        isActive: true,
      };
    case "voice_align":
      return {
        headline: "Step 2 of 6: Recording voices...",
        widthClass: "w-[36%]",
        percent: 36,
        isActive: true,
      };
    case "art_depth":
      return {
        headline: "Step 3 of 6: Creating visuals...",
        widthClass: "w-[52%]",
        percent: 52,
        isActive: true,
      };
    case "music":
      return {
        headline: "Step 4 of 6: Adding music...",
        widthClass: "w-[68%]",
        percent: 68,
        isActive: true,
      };
    case "render_60fps":
      return {
        headline: "Step 5 of 6: Rendering 60fps video (~60–90s)...",
        widthClass: "w-[84%]",
        percent: 84,
        isActive: true,
      };
    case "qa_vlm":
      return {
        headline: "Step 6 of 6: Final quality check...",
        widthClass: "w-[95%]",
        percent: 95,
        isActive: true,
      };
    default:
      return {
        headline: "Working on your video...",
        widthClass: "w-[20%]",
        percent: 20,
        isActive: true,
      };
  }
}

export function formatElapsedSeconds(totalSec: number): string {
  const safe = Math.max(0, Math.floor(totalSec));
  const mins = Math.floor(safe / 60);
  const secs = safe % 60;
  return `${mins}:${secs.toString().padStart(2, "0")}`;
}

export function computeElapsedSinceIso(
  createdAtIso: string | undefined,
  nowMs: number,
): number {
  if (!createdAtIso) return 0;
  const parsed = Date.parse(createdAtIso);
  if (!Number.isFinite(parsed)) return 0;
  return Math.max(0, Math.floor((nowMs - parsed) / 1000));
}
