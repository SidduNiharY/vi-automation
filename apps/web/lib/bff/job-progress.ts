import type { GenerationJobSummary, StudioStyleId } from "@/lib/bff/studio-data";

export interface JobProgressDescriptor {
  headline: string;
  widthClass: string;
  percent: number;
  isActive: boolean;
}

export const STUDIO_STYLE_LABELS: Record<StudioStyleId, string> = {
  auto_mix: "Auto-Mix Studio",
  explainer_3d: "3D Explainer (Zack D. Style)",
  character_story_3d: "3D Character Story (His Story Style)",
  zack_3d: "Zack D. 3D",
  fern_mystery: "Moody Mystery",
  kurzgesagt_visual: "Kurzgesagt Visuals",
  cinematic_thriller: "Animated Short Film",
};

export function formatStudioStyleLabel(style?: string | null): string | null {
  if (!style) return null;
  if (style in STUDIO_STYLE_LABELS) {
    return STUDIO_STYLE_LABELS[style as StudioStyleId];
  }
  return style
    .replace(/[_-]+/g, " ")
    .replace(/\b\w/g, (ch) => ch.toUpperCase());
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
  if (job.status === "awaiting_cinema_approval") {
    return {
      headline: "Preview Ready — Check & Approve",
      widthClass: "w-[45%]",
      percent: 45,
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
      headline:
        job.currentStage === "render_cinema"
          ? "Starting full 3D cinema render on jarvis..."
          : "Starting on jarvis...",
      widthClass: job.currentStage === "render_cinema" ? "w-[48%]" : "w-[8%]",
      percent: job.currentStage === "render_cinema" ? 48 : 8,
      isActive: true,
    };
  }

  switch (job.currentStage) {
    case "script_compile":
      return {
        headline: "Step 1 of 6: Writing your script & Viral Critic check...",
        widthClass: "w-[20%]",
        percent: 20,
        isActive: true,
      };
    case "voice_align":
      return {
        headline: "Step 2 of 6: Recording studio voices...",
        widthClass: "w-[36%]",
        percent: 36,
        isActive: true,
      };
    case "storyboard_preview":
      return {
        headline: "Preview Ready — Check & Approve",
        widthClass: "w-[45%]",
        percent: 45,
        isActive: false,
      };
    case "art_depth":
    case "blender_3d":
    case "render_cinema":
      return {
        headline: "Step 3 of 6: Rendering 3D & illustrated scenes...",
        widthClass: "w-[52%]",
        percent: 52,
        isActive: true,
      };
    case "music":
      return {
        headline: "Step 4 of 6: Mixing music & action sound effects...",
        widthClass: "w-[68%]",
        percent: 68,
        isActive: true,
      };
    case "render_60fps":
      return {
        headline: "Step 5 of 6: Rendering 60fps cinema video...",
        widthClass: "w-[84%]",
        percent: 84,
        isActive: true,
      };
    case "qa_vlm":
      return {
        headline: "Step 6 of 6: Final visual quality check...",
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
