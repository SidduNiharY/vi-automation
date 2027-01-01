"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import {
  AlertTriangle,
  CalendarClock,
  Check,
  CheckCircle2,
  ChevronDown,
  Copy,
  Eye,
  EyeOff,
  Film,
  GitBranch,
  Image as ImageIcon,
  Monitor,
  PlusCircle,
  ShieldCheck,
  Smartphone,
  Sparkles,
  ThumbsDown,
  ThumbsUp,
  XCircle,
} from "lucide-react";
import { DiagramView } from "@/components/DiagramView";
import {
  fetchEpisodeStageBlocking,
  formatBlockingToken,
  type EpisodeStageBlocking,
} from "@/lib/api-client";
import type { LiveEpisode } from "@/lib/bff/server-client";
import { formatStudioStyleLabel } from "@/lib/bff/job-progress";
import {
  buildClientFallbackDiagram,
  normalizeDiagramSpec,
  type DiagramSpec,
} from "@/lib/diagram-layout";
import type {
  PipelineStage,
  ReviewCandidate,
  StudioStyleId,
  TicketAction,
} from "@/lib/bff/studio-data";

export type ReviewWorkbenchCandidate = ReviewCandidate & {
  studioStyle?: StudioStyleId | null;
  viralCriticScore?: number | null;
  mediaAvailability?: LiveEpisode["mediaAvailability"];
};

interface ReviewWorkbenchProps {
  initialCandidates: ReviewWorkbenchCandidate[];
  initialSelectedEpisodeId?: string;
  initialBlockingByEpisode?: Record<string, EpisodeStageBlocking>;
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

const STAGE_BADGES: Record<PipelineStage, string> = {
  intake_verified: "Preparing",
  story_compiled: "Script Ready",
  audio_aligned: "Voice Ready",
  rendered: "Ready to Review",
  qa_passed: "Ready to Review",
  awaiting_ticket: "Ready to Review",
  approved_draft: "Saved as Draft",
  approved_scheduled: "Scheduled",
  rejected: "Rejected",
};

const ACTION_CONFIRM_COPY: Record<
  TicketAction,
  { heading: string; detail: string; button: string }
> = {
  approve_draft: {
    heading: "Save this video as a private YouTube Draft?",
    detail:
      "It will stay private in your YouTube Studio drafts so you can make final tweaks before going public.",
    button: "Yes, Confirm Upload",
  },
  approve_scheduled: {
    heading: "Schedule this video for automatic posting?",
    detail:
      "It will be queued for your channel's next safe posting time window.",
    button: "Yes, Confirm Upload",
  },
  reject: {
    heading: "Reject and discard this video?",
    detail:
      "This render will be discarded and permanently blocked from uploading.",
    button: "Yes, Reject Video",
  },
};

const PLAIN_FEEDBACK_CHIPS: { tag: string; label: string }[] = [
  { tag: "banger_keep", label: "Great video!" },
  { tag: "weak_hook", label: "Weak opening" },
  { tag: "slow_pacing", label: "Too slow" },
  { tag: "caption_overlap", label: "Captions overlap" },
  { tag: "robotic_voice", label: "Fix voice" },
  { tag: "visual_mismatch", label: "Visuals off" },
];

export function ReviewWorkbench({
  initialCandidates,
  initialSelectedEpisodeId,
  initialBlockingByEpisode = {},
}: ReviewWorkbenchProps) {
  const [candidates, setCandidates] =
    useState<ReviewWorkbenchCandidate[]>(initialCandidates);
  const initialMatch = initialSelectedEpisodeId
    ? initialCandidates.find((ep) => ep.episodeId === initialSelectedEpisodeId)
    : undefined;
  const [selectedId, setSelectedId] = useState<string>(
    initialMatch?.episodeId ?? initialCandidates[0]?.episodeId ?? "",
  );
  const [aspectMode, setAspectMode] = useState<"9:16" | "16:9">(() => {
    const first = initialMatch ?? initialCandidates[0];
    if (
      first?.mediaAvailability &&
      !first.mediaAvailability.short_9x16_proxy &&
      first.mediaAvailability.long_16x9_proxy
    ) {
      return "16:9";
    }
    return "9:16";
  });

  useEffect(() => {
    if (!initialSelectedEpisodeId) return;
    const match = candidates.find(
      (ep) => ep.episodeId === initialSelectedEpisodeId,
    );
    if (match) {
      setSelectedId(match.episodeId);
      if (
        match.mediaAvailability &&
        !match.mediaAvailability.short_9x16_proxy &&
        match.mediaAvailability.long_16x9_proxy
      ) {
        setAspectMode("16:9");
      }
    }
  }, [initialSelectedEpisodeId, candidates]);
  const [showSafeZone, setShowSafeZone] = useState<boolean>(false);
  const [copiedSha, setCopiedSha] = useState<boolean>(false);
  const [armedTicket, setArmedTicket] = useState<ArmedTicketState | null>(null);
  const [receipt, setReceipt] = useState<RedeemedReceiptState | null>(null);
  const [statusMessage, setStatusMessage] = useState<string | null>(null);
  const [isBusy, setIsBusy] = useState<boolean>(false);

  // Help AI Improve (RL Feedback) state
  const [feedbackMode, setFeedbackMode] = useState<
    "single_rating" | "pairwise_ab"
  >("single_rating");
  const [rating1To5, setRating1To5] = useState<number>(5);
  const [thumbs, setThumbs] = useState<"up" | "down" | null>(null);
  const [selectedReasons, setSelectedReasons] = useState<string[]>([]);
  const [pairwiseWinner, setPairwiseWinner] = useState<
    "variant_a" | "variant_b"
  >("variant_a");
  const [feedbackNotice, setFeedbackNotice] = useState<string | null>(null);
  const [episodeDiagrams, setEpisodeDiagrams] = useState<
    Record<string, DiagramSpec>
  >({});
  const [episodeBlocking, setEpisodeBlocking] = useState<
    Record<string, EpisodeStageBlocking | null>
  >(initialBlockingByEpisode);

  const active =
    candidates.find((item) => item.episodeId === selectedId) ?? candidates[0];
  const activeEpisodeId = active?.episodeId ?? null;

  useEffect(() => {
    if (!activeEpisodeId) return;
    if (Object.prototype.hasOwnProperty.call(episodeBlocking, activeEpisodeId)) {
      return;
    }

    let cancelled = false;
    async function loadBlocking() {
      const blocking = await fetchEpisodeStageBlocking(activeEpisodeId!);
      if (!cancelled) {
        setEpisodeBlocking((prev) => ({
          ...prev,
          [activeEpisodeId!]: blocking,
        }));
      }
    }
    void loadBlocking();
    return () => {
      cancelled = true;
    };
  }, [activeEpisodeId, episodeBlocking]);

  useEffect(() => {
    if (!activeEpisodeId) return;
    if (episodeDiagrams[activeEpisodeId]) return;

    let cancelled = false;
    async function loadDiagram() {
      try {
        const res = await fetch(
          `/api/v1/episodes/${encodeURIComponent(activeEpisodeId!)}/diagram`,
          { cache: "no-store" },
        );
        if (!res.ok || cancelled) return;
        const payload: unknown = await res.json();
        const spec = normalizeDiagramSpec(payload);
        if (!cancelled && spec) {
          setEpisodeDiagrams((prev) => ({ ...prev, [activeEpisodeId!]: spec }));
        }
      } catch {
        // Gracefully use deterministic client fallback diagram
      }
    }
    void loadDiagram();
    return () => {
      cancelled = true;
    };
  }, [activeEpisodeId, episodeDiagrams]);

  if (!active) {
    return (
      <section
        data-testid="review-empty-state"
        className="studio-card p-8 sm:p-12 text-center space-y-5"
      >
        <div className="mx-auto h-14 w-14 rounded-2xl bg-studio-accent/15 border border-studio-accent/30 flex items-center justify-center text-studio-accent-text">
          <Film className="h-7 w-7" aria-hidden="true" />
        </div>
        <div className="space-y-1.5 max-w-md mx-auto">
          <h2 className="text-lg font-semibold text-studio-ink">
            No finished videos yet
          </h2>
          <p className="text-sm text-studio-muted leading-relaxed">
            Once you create a video, it will appear right here so you can watch
            it, rate it, and approve it for YouTube or Instagram.
          </p>
        </div>
        <div>
          <Link
            href="/create"
            data-testid="review-empty-create-btn"
            className="studio-btn-primary px-5 py-3"
          >
            <PlusCircle className="h-4 w-4" aria-hidden="true" />
            <span>Create Your First Video</span>
          </Link>
        </div>
      </section>
    );
  }

  const availability = active.mediaAvailability ?? {
    short_9x16_proxy: false,
    long_16x9_proxy: false,
    short_9x16_master: false,
    review_beats: false,
    review_phone: false,
  };

  const hasSelectedVideo =
    aspectMode === "9:16"
      ? availability.short_9x16_proxy
      : availability.long_16x9_proxy;

  const mediaBase = `/api/media/${encodeURIComponent(active.episodeId)}`;
  const videoSrc =
    aspectMode === "16:9"
      ? `${mediaBase}/long_16x9_proxy`
      : `${mediaBase}/short_9x16_proxy`;
  const posterSrc =
    aspectMode === "16:9"
      ? availability.review_beats
        ? `${mediaBase}/review_beats`
        : undefined
      : availability.review_phone
        ? `${mediaBase}/review_phone`
        : undefined;
  const beatsContactSheetSrc = `${mediaBase}/review_beats`;

  async function handleCopySha() {
    if (!active || typeof navigator === "undefined" || !navigator.clipboard) {
      return;
    }
    try {
      await navigator.clipboard.writeText(active.artifactSha256);
      setCopiedSha(true);
      setTimeout(() => setCopiedSha(false), 1800);
    } catch {
      // Ignore clipboard failures in restricted contexts
    }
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
          payload.detail ??
            `Could not prepare confirmation (HTTP ${res.status}).`,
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
      setStatusMessage("Could not reach the studio server. Please try again.");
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
          payload.detail ??
            `Approval could not be completed (HTTP ${res.status}).`,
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
      setStatusMessage("Could not complete approval. Please try again.");
    } finally {
      setIsBusy(false);
    }
  }

  function toggleReasonTag(tag: string) {
    setSelectedReasons((prev) =>
      prev.includes(tag) ? prev.filter((item) => item !== tag) : [...prev, tag],
    );
  }

  async function handleSubmitFeedback() {
    if (!active) return;
    setIsBusy(true);
    setFeedbackNotice(null);
    try {
      const payload =
        feedbackMode === "pairwise_ab"
          ? {
              episode_id: active.episodeId,
              channel_profile_id: active.profileId,
              comparison_kind: "pairwise_ab",
              chosen_ref: `${active.episodeId}:${pairwiseWinner}`,
              rejected_ref: `${active.episodeId}:${pairwiseWinner === "variant_a" ? "variant_b" : "variant_a"}`,
              reason_tags: selectedReasons,
            }
          : {
              episode_id: active.episodeId,
              channel_profile_id: active.profileId,
              comparison_kind: "single_rating",
              rating_1_to_5: rating1To5,
              thumbs: thumbs ?? (rating1To5 >= 4 ? "up" : "down"),
              reason_tags: selectedReasons,
            };
      const res = await fetch("/api/v1/reviews/feedback", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const data = (await res.json()) as { pref_id?: string; detail?: string };
      if (!res.ok) {
        setFeedbackNotice(
          data.detail ?? `Could not save your rating (HTTP ${res.status}).`,
        );
        return;
      }
      setFeedbackNotice(
        "Thanks! Your rating has been saved and will help improve your next videos.",
      );
    } catch {
      setFeedbackNotice("Could not save your rating right now. Please try again.");
    } finally {
      setIsBusy(false);
    }
  }

  const passedQaCount = active.qaLayers.filter((l) => l.passed).length;

  return (
    <div className="space-y-6">
      {/* Video Selector Strip (when multiple episodes exist) */}
      {candidates.length > 1 && (
        <section aria-labelledby="video-list-heading" className="space-y-2.5">
          <div className="flex items-center justify-between">
            <h2
              id="video-list-heading"
              className="text-xs font-semibold text-studio-muted"
            >
              Choose a Video ({candidates.length})
            </h2>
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
                    setReceipt(null);
                    setStatusMessage(null);
                    setFeedbackNotice(null);
                  }}
                  className={
                    isSelected
                      ? "text-left rounded-2xl border-2 border-studio-accent bg-studio-accent/10 p-4 space-y-1.5 transition-all"
                      : "text-left rounded-2xl border border-studio-border bg-studio-panel p-4 hover:bg-studio-hover space-y-1.5 transition-all"
                  }
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-medium text-studio-accent-text truncate">
                      {ep.profileLabel}
                    </span>
                    <span className="studio-pill text-[11px] shrink-0">
                      {STAGE_BADGES[ep.stage]}
                    </span>
                  </div>
                  <p className="text-sm font-semibold text-studio-ink line-clamp-2 leading-snug">
                    {ep.title}
                  </p>
                </button>
              );
            })}
          </div>
        </section>
      )}

      {/* Main Split View: Left Video Player (7 cols) + Right 2 Simple Cards (5 cols) */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
        {/* LEFT: Video Player */}
        <section
          aria-labelledby="player-heading"
          className="lg:col-span-7 studio-card overflow-hidden"
        >
          <div className="px-5 py-4 border-b border-studio-border flex flex-wrap items-center justify-between gap-3">
            <div className="min-w-0">
              <div className="flex flex-wrap items-center gap-2">
                <h2
                  id="player-heading"
                  className="text-sm font-semibold text-studio-ink truncate"
                >
                  {active.title}
                </h2>
                <span className="studio-pill-safe text-[11px]">
                  {STAGE_BADGES[active.stage]}
                </span>
                {formatStudioStyleLabel(active.studioStyle) && (
                  <span
                    data-testid="review-studio-style-pill"
                    className="studio-pill-accent text-[11px]"
                  >
                    {formatStudioStyleLabel(active.studioStyle)}
                  </span>
                )}
                {typeof active.viralCriticScore === "number" && (
                  <span
                    data-testid="review-viral-score-pill"
                    className="studio-pill-safe text-[11px] tabular-nums"
                  >
                    Viral Score {Math.round(active.viralCriticScore)}/100
                  </span>
                )}
              </div>
              <p className="text-xs text-studio-muted mt-0.5">
                {active.profileLabel} · Smooth 60fps preview
              </p>
            </div>

            {/* Short (9:16) / Full (16:9) Switch */}
            <div className="inline-flex items-center rounded-xl bg-studio-elevated p-1 border border-studio-border">
              <button
                type="button"
                onClick={() => setAspectMode("9:16")}
                aria-pressed={aspectMode === "9:16"}
                className={
                  aspectMode === "9:16"
                    ? "inline-flex items-center gap-1.5 rounded-lg bg-studio-panel border border-studio-border px-3 py-1.5 text-xs font-semibold text-studio-ink shadow-sm"
                    : "inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium text-studio-muted hover:text-studio-ink"
                }
              >
                <Smartphone className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Short (9:16)</span>
              </button>
              <button
                type="button"
                onClick={() => setAspectMode("16:9")}
                aria-pressed={aspectMode === "16:9"}
                className={
                  aspectMode === "16:9"
                    ? "inline-flex items-center gap-1.5 rounded-lg bg-studio-panel border border-studio-border px-3 py-1.5 text-xs font-semibold text-studio-ink shadow-sm"
                    : "inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium text-studio-muted hover:text-studio-ink"
                }
              >
                <Monitor className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Full (16:9)</span>
              </button>
            </div>
          </div>

          {/* Video Stage */}
          <div className="p-5 sm:p-6 bg-studio-elevated/60 flex flex-col items-center justify-center min-h-[380px] gap-4">
            {hasSelectedVideo ? (
              aspectMode === "16:9" ? (
                <div
                  data-testid="studio-player-16x9"
                  className="w-full aspect-video rounded-xl border border-studio-border bg-black relative overflow-hidden"
                >
                  <video
                    data-testid="html5-video-player"
                    aria-label="Full widescreen video preview"
                    controls
                    playsInline
                    preload="metadata"
                    poster={posterSrc}
                    src={videoSrc}
                    className="w-full h-full object-contain bg-black"
                  >
                    <track kind="captions" label="English" srcLang="en" default />
                  </video>
                </div>
              ) : (
                <div
                  data-testid="studio-player-9x16"
                  className="w-64 sm:w-[276px] aspect-[9/16] rounded-[28px] border-2 border-studio-border bg-black relative overflow-hidden shadow-xl"
                >
                  <video
                    data-testid="html5-video-player"
                    aria-label="Short vertical video preview"
                    controls
                    playsInline
                    preload="metadata"
                    poster={posterSrc}
                    src={videoSrc}
                    className="w-full h-full object-cover bg-black"
                  >
                    <track kind="captions" label="English" srcLang="en" default />
                  </video>

                  {showSafeZone && (
                    <div
                      data-testid="vertical-safe-zone-guide"
                      className="pointer-events-none absolute inset-x-3 top-14 bottom-24 rounded-xl border border-dashed border-emerald-400/80 bg-emerald-500/10 p-2.5 flex flex-col justify-between"
                    >
                      <span className="inline-block w-fit rounded bg-black/75 px-1.5 py-0.5 text-[10px] font-medium text-emerald-300">
                        Phone Safe Zone
                      </span>
                      <span className="inline-block w-fit rounded bg-black/75 px-1.5 py-0.5 text-[10px] text-white">
                        Captions clear of Like &amp; Share buttons
                      </span>
                    </div>
                  )}
                </div>
              )
            ) : (
              <div
                data-testid="video-preview-unavailable"
                className="w-full rounded-2xl border border-dashed border-studio-border bg-studio-panel p-8 text-center space-y-3"
              >
                <div className="mx-auto h-11 w-11 rounded-xl bg-studio-elevated flex items-center justify-center text-studio-muted">
                  <Film className="h-5 w-5" aria-hidden="true" />
                </div>
                <div className="space-y-1 max-w-sm mx-auto">
                  <p className="text-sm font-semibold text-studio-ink">
                    {aspectMode === "9:16"
                      ? "Short (9:16) preview unavailable"
                      : "Full (16:9) preview unavailable"}
                  </p>
                  <p className="text-xs text-studio-muted">
                    This format is still rendering or was not generated for this
                    episode. Try switching formats or check back in a moment.
                  </p>
                </div>
              </div>
            )}

            {/* Player Helper Bar */}
            <div className="w-full flex flex-wrap items-center justify-between gap-2 text-xs">
              <span className="inline-flex items-center gap-1.5 text-studio-safe-text font-medium">
                <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                <span>
                  {passedQaCount}/{active.qaLayers.length} quality checks passed
                </span>
              </span>

              {aspectMode === "9:16" && hasSelectedVideo && (
                <button
                  type="button"
                  data-testid="btn-toggle-safe-zone"
                  onClick={() => setShowSafeZone((prev) => !prev)}
                  className="studio-btn-secondary py-1.5 px-3 text-xs"
                >
                  {showSafeZone ? (
                    <>
                      <EyeOff className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>Hide Phone Safe-Zone</span>
                    </>
                  ) : (
                    <>
                      <Eye className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>Show Phone Safe-Zone</span>
                    </>
                  )}
                </button>
              )}
            </div>

            {/* Collapsible Scene Thumbnails */}
            {availability.review_beats && (
              <details
                data-testid="scene-thumbnails-drawer"
                className="w-full studio-subcard p-3.5 group"
              >
                <summary className="flex items-center justify-between cursor-pointer list-none text-xs font-semibold text-studio-ink">
                  <span className="inline-flex items-center gap-1.5">
                    <ImageIcon
                      className="h-3.5 w-3.5 text-studio-accent-text"
                      aria-hidden="true"
                    />
                    <span>Scene Thumbnails</span>
                  </span>
                  <ChevronDown
                    className="h-4 w-4 text-studio-muted transition-transform group-open:rotate-180"
                    aria-hidden="true"
                  />
                </summary>
                <div className="mt-3">
                  <img
                    src={beatsContactSheetSrc}
                    alt={`Scene thumbnails for ${active.title}`}
                    className="w-full rounded-xl border border-studio-border bg-black"
                  />
                </div>
              </details>
            )}

            {/* Collapsible Pure-SVG Story Flow & 3D Beat Map */}
            <details
              data-testid="story-flow-diagram-drawer"
              className="w-full studio-subcard p-3.5 group"
            >
              <summary className="flex items-center justify-between cursor-pointer list-none text-xs font-semibold text-studio-ink">
                <span className="inline-flex items-center gap-1.5">
                  <GitBranch
                    className="h-3.5 w-3.5 text-studio-accent-text"
                    aria-hidden="true"
                  />
                  <span>Story Flow &amp; 3D Beat Map</span>
                </span>
                <ChevronDown
                  className="h-4 w-4 text-studio-muted transition-transform group-open:rotate-180"
                  aria-hidden="true"
                />
              </summary>
              <div className="mt-3 pt-3 border-t border-studio-border space-y-5">
                <DiagramView
                  spec={
                    episodeDiagrams[active.episodeId] ??
                    buildClientFallbackDiagram({
                      title: active.title,
                      visualGrammars: active.visualGrammars,
                    })
                  }
                />

                {/* Shot-by-Shot 3D Blocking Table (Phase 14) */}
                {episodeBlocking[active.episodeId] &&
                  episodeBlocking[active.episodeId]!.shots.length > 0 && (
                    <div
                      data-testid="stage-blocking-table"
                      className="space-y-2.5 pt-3 border-t border-studio-border"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div>
                          <h3 className="text-xs font-semibold text-studio-ink">
                            Shot-by-Shot 3D Blocking
                          </h3>
                          <p className="text-[11px] text-studio-muted">
                            Camera coverage, 3D sets, actor actions, and automated
                            lip-sync per shot
                          </p>
                        </div>
                        <span className="studio-pill-safe text-[11px]">
                          {episodeBlocking[active.episodeId]!.shots.length} 3D Shots
                        </span>
                      </div>

                      <div className="overflow-x-auto rounded-xl border border-studio-border bg-studio-panel">
                        <table className="w-full text-left text-xs">
                          <thead>
                            <tr className="border-b border-studio-border text-studio-muted bg-studio-elevated/60">
                              <th className="py-2 pl-3 pr-2 font-medium">Shot</th>
                              <th className="py-2 pr-3 font-medium">3D Set</th>
                              <th className="py-2 pr-3 font-medium">Camera Angle</th>
                              <th className="py-2 pr-3 font-medium">Character Action</th>
                              <th className="py-2 pr-3 font-medium">Lip-Sync</th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-studio-border text-studio-ink">
                            {episodeBlocking[active.episodeId]!.shots.map((shot) => {
                              const actionsSummary =
                                shot.characters.length > 0
                                  ? shot.characters
                                      .map(
                                        (ch) =>
                                          `${formatBlockingToken(ch.rig)}: ${formatBlockingToken(ch.actionClip)}`,
                                      )
                                      .join(" · ")
                                  : shot.props.length > 0
                                    ? shot.props
                                        .map((p) => formatBlockingToken(p.assetType))
                                        .join(", ")
                                    : "Establishing motion";
                              return (
                                <tr key={`${shot.beatId}-${shot.shotIndex}`}>
                                  <td className="py-2 pl-3 pr-2 font-mono text-[11px] text-studio-muted whitespace-nowrap">
                                    #{shot.shotIndex}
                                  </td>
                                  <td className="py-2 pr-3 font-medium whitespace-nowrap">
                                    {formatBlockingToken(shot.setId)}
                                  </td>
                                  <td className="py-2 pr-3 text-studio-muted whitespace-nowrap">
                                    {formatBlockingToken(shot.cameraShotType)}
                                  </td>
                                  <td className="py-2 pr-3 text-studio-muted">
                                    {actionsSummary}
                                  </td>
                                  <td className="py-2 pr-3 whitespace-nowrap">
                                    {shot.lipSyncActive ? (
                                      <span className="studio-pill-safe text-[10px]">
                                        Lip-Sync On
                                      </span>
                                    ) : (
                                      <span className="studio-pill text-[10px]">
                                        Action
                                      </span>
                                    )}
                                  </td>
                                </tr>
                              );
                            })}
                          </tbody>
                        </table>
                      </div>
                    </div>
                  )}
              </div>
            </details>
          </div>
        </section>

        {/* RIGHT: 2 Simple Cards (1. Help AI Improve, 2. Approve & Publish) */}
        <div className="lg:col-span-5 space-y-5">
          {/* Card 1: Help AI Improve */}
          <section
            aria-labelledby="help-ai-heading"
            data-testid="rl-feedback-bar"
            className="studio-card p-5 space-y-4"
          >
            <div className="flex items-start justify-between gap-2">
              <div>
                <h2
                  id="help-ai-heading"
                  className="text-base font-semibold text-studio-ink flex items-center gap-2"
                >
                  <Sparkles
                    className="h-4 w-4 text-studio-accent-text"
                    aria-hidden="true"
                  />
                  <span>Help AI Improve</span>
                </h2>
                <p className="text-xs text-studio-muted mt-0.5">
                  Your quick rating teaches the AI better hooks and pacing next
                  time.
                </p>
              </div>
              <button
                type="button"
                onClick={() =>
                  setFeedbackMode((m) =>
                    m === "single_rating" ? "pairwise_ab" : "single_rating",
                  )
                }
                className="text-xs font-medium text-studio-accent-text hover:underline shrink-0"
              >
                {feedbackMode === "single_rating"
                  ? "Compare A vs B"
                  : "Back to Rating"}
              </button>
            </div>

            {feedbackMode === "single_rating" ? (
              <div className="space-y-3">
                {/* Thumbs Up / Down + 1-5 Stars */}
                <div className="flex flex-wrap items-center gap-2.5">
                  <div className="inline-flex items-center gap-1.5">
                    <button
                      type="button"
                      aria-pressed={thumbs === "up"}
                      data-testid="btn-thumbs-up"
                      onClick={() => {
                        setThumbs("up");
                        if (rating1To5 < 4) setRating1To5(5);
                      }}
                      className={
                        thumbs === "up"
                          ? "inline-flex items-center gap-1.5 rounded-xl border border-studio-safe-border/45 bg-studio-safe-bg/15 px-3 py-2 text-xs font-semibold text-studio-safe-text"
                          : "inline-flex items-center gap-1.5 rounded-xl border border-studio-border bg-studio-elevated px-3 py-2 text-xs font-medium text-studio-ink hover:bg-studio-hover"
                      }
                    >
                      <ThumbsUp className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>Like</span>
                    </button>
                    <button
                      type="button"
                      aria-pressed={thumbs === "down"}
                      data-testid="btn-thumbs-down"
                      onClick={() => {
                        setThumbs("down");
                        if (rating1To5 > 2) setRating1To5(2);
                      }}
                      className={
                        thumbs === "down"
                          ? "inline-flex items-center gap-1.5 rounded-xl border border-studio-danger-border/45 bg-studio-danger-bg/15 px-3 py-2 text-xs font-semibold text-studio-danger-text"
                          : "inline-flex items-center gap-1.5 rounded-xl border border-studio-border bg-studio-elevated px-3 py-2 text-xs font-medium text-studio-ink hover:bg-studio-hover"
                      }
                    >
                      <ThumbsDown className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>Needs Work</span>
                    </button>
                  </div>

                  <div
                    role="group"
                    aria-label="Star rating from 1 to 5"
                    className="inline-flex items-center gap-1 rounded-xl border border-studio-border bg-studio-elevated p-1"
                  >
                    {[1, 2, 3, 4, 5].map((star) => (
                      <button
                        key={star}
                        type="button"
                        aria-pressed={rating1To5 === star}
                        onClick={() => setRating1To5(star)}
                        className={
                          rating1To5 === star
                            ? "rounded-lg bg-studio-accent text-studio-accent-ink px-2 py-1 text-xs font-semibold"
                            : "rounded-lg px-2 py-1 text-xs font-medium text-studio-muted hover:text-studio-ink"
                        }
                      >
                        {star}★
                      </button>
                    ))}
                  </div>
                </div>
              </div>
            ) : (
              <div className="grid grid-cols-2 gap-2">
                <button
                  type="button"
                  aria-pressed={pairwiseWinner === "variant_a"}
                  onClick={() => setPairwiseWinner("variant_a")}
                  className={
                    pairwiseWinner === "variant_a"
                      ? "rounded-xl border-2 border-studio-accent bg-studio-accent/10 p-3 text-xs font-semibold text-studio-ink"
                      : "rounded-xl border border-studio-border bg-studio-elevated p-3 text-xs font-medium text-studio-muted"
                  }
                >
                  Version A is Better
                </button>
                <button
                  type="button"
                  aria-pressed={pairwiseWinner === "variant_b"}
                  onClick={() => setPairwiseWinner("variant_b")}
                  className={
                    pairwiseWinner === "variant_b"
                      ? "rounded-xl border-2 border-studio-accent bg-studio-accent/10 p-3 text-xs font-semibold text-studio-ink"
                      : "rounded-xl border border-studio-border bg-studio-elevated p-3 text-xs font-medium text-studio-muted"
                  }
                >
                  Version B is Better
                </button>
              </div>
            )}

            {/* Plain-English Feedback Chips */}
            <div className="flex flex-wrap gap-1.5">
              {PLAIN_FEEDBACK_CHIPS.map((chip) => {
                const activeChip = selectedReasons.includes(chip.tag);
                return (
                  <button
                    key={chip.tag}
                    type="button"
                    aria-pressed={activeChip}
                    onClick={() => toggleReasonTag(chip.tag)}
                    className={
                      activeChip
                        ? "rounded-full border border-studio-accent bg-studio-accent/15 px-3 py-1 text-xs font-semibold text-studio-accent-text"
                        : "rounded-full border border-studio-border bg-studio-elevated px-3 py-1 text-xs font-medium text-studio-muted hover:text-studio-ink"
                    }
                  >
                    {chip.label}
                  </button>
                );
              })}
            </div>

            <button
              type="button"
              disabled={isBusy}
              data-testid="btn-save-feedback"
              onClick={handleSubmitFeedback}
              className="w-full studio-btn-secondary py-2 text-xs"
            >
              Save Rating
            </button>

            {feedbackNotice && (
              <div className="rounded-xl border border-studio-safe-border/35 bg-studio-safe-bg/10 p-3 text-xs text-studio-safe-text flex items-center gap-2">
                <CheckCircle2 className="h-4 w-4 shrink-0" aria-hidden="true" />
                <span>{feedbackNotice}</span>
              </div>
            )}
          </section>

          {/* Card 2: Approve & Publish */}
          <section
            aria-labelledby="approve-publish-heading"
            className="studio-card p-5 space-y-4"
          >
            <div>
              <h2
                id="approve-publish-heading"
                className="text-base font-semibold text-studio-ink flex items-center gap-2"
              >
                <ShieldCheck
                  className="h-4 w-4 text-studio-safe-text"
                  aria-hidden="true"
                />
                <span>Approve &amp; Publish</span>
              </h2>
              <p className="text-xs text-studio-muted mt-0.5">
                Two-step confirmation protects your channels — nothing uploads
                until you confirm.
              </p>
            </div>

            <div className="space-y-2.5">
              <button
                type="button"
                disabled={isBusy}
                data-testid="btn-approve-draft"
                onClick={() => handleStepOneArmTicket("approve_draft")}
                className="w-full studio-btn-primary py-2.5 text-xs justify-between px-4"
              >
                <span className="inline-flex items-center gap-2">
                  <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
                  <span>Save as YouTube Draft</span>
                </span>
                <span className="text-[11px] opacity-85">Private</span>
              </button>

              <button
                type="button"
                disabled={isBusy}
                data-testid="btn-approve-scheduled"
                onClick={() => handleStepOneArmTicket("approve_scheduled")}
                className="w-full studio-btn-secondary py-2.5 text-xs justify-between px-4"
              >
                <span className="inline-flex items-center gap-2">
                  <CalendarClock
                    className="h-4 w-4 text-studio-accent-text"
                    aria-hidden="true"
                  />
                  <span>Schedule Auto-Post</span>
                </span>
                <span className="text-[11px] text-studio-muted">Next slot</span>
              </button>

              <button
                type="button"
                disabled={isBusy}
                data-testid="btn-reject"
                onClick={() => handleStepOneArmTicket("reject")}
                className="w-full inline-flex items-center justify-between rounded-xl border border-studio-danger-border/35 bg-studio-danger-bg/10 px-4 py-2.5 text-xs font-semibold text-studio-danger-text hover:bg-studio-danger-bg/20 disabled:opacity-50 transition-colors"
              >
                <span className="inline-flex items-center gap-2">
                  <XCircle className="h-4 w-4" aria-hidden="true" />
                  <span>Reject Video</span>
                </span>
                <span className="text-[11px] opacity-85">Discard</span>
              </button>
            </div>

            {/* Step 2 Confirmation Drawer */}
            {armedTicket && (
              <div
                data-testid="step-two-confirmation-box"
                className="rounded-xl border-2 border-studio-accent bg-studio-elevated p-4 space-y-3"
              >
                <p className="text-sm font-semibold text-studio-ink">
                  {ACTION_CONFIRM_COPY[armedTicket.action].heading}
                </p>
                <p className="text-xs text-studio-muted">
                  {ACTION_CONFIRM_COPY[armedTicket.action].detail}
                </p>
                <div className="flex items-center gap-2 pt-1">
                  <button
                    type="button"
                    disabled={isBusy}
                    data-testid="btn-confirm-ticket"
                    onClick={handleStepTwoRedeemTicket}
                    className="flex-1 studio-btn-primary py-2 text-xs"
                  >
                    {ACTION_CONFIRM_COPY[armedTicket.action].button}
                  </button>
                  <button
                    type="button"
                    disabled={isBusy}
                    onClick={() => setArmedTicket(null)}
                    className="studio-btn-secondary py-2 px-3 text-xs"
                  >
                    Cancel
                  </button>
                </div>
              </div>
            )}

            {receipt && (
              <div
                data-testid="ticket-receipt-banner"
                className="rounded-xl border border-studio-safe-border/35 bg-studio-safe-bg/10 p-3.5 text-xs text-studio-safe-text space-y-1"
              >
                <div className="font-semibold flex items-center gap-1.5">
                  <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
                  <span>Confirmed · Status: {STAGE_BADGES[receipt.newStage]}</span>
                </div>
                <p className="text-[11px] opacity-90">
                  Your single-use approval was verified and applied cleanly.
                </p>
              </div>
            )}

            {statusMessage && (
              <div
                role="alert"
                className="rounded-xl border border-studio-danger-border/40 bg-studio-danger-bg/10 p-3 text-xs text-studio-danger-text flex items-start gap-2"
              >
                <AlertTriangle
                  className="h-4 w-4 shrink-0 mt-0.5"
                  aria-hidden="true"
                />
                <span>{statusMessage}</span>
              </div>
            )}

            {/* Collapsible Security Details (SHA-256, Disclosure, QA Layers, License Ledger, Receipt) */}
            <details
              data-testid="security-details-drawer"
              className="studio-subcard p-3.5 group"
            >
              <summary className="flex items-center justify-between cursor-pointer list-none text-xs font-semibold text-studio-muted hover:text-studio-ink">
                <span>Security Details (File Seal, Licenses &amp; QA Checks)</span>
                <ChevronDown
                  className="h-4 w-4 transition-transform group-open:rotate-180"
                  aria-hidden="true"
                />
              </summary>

              <div className="mt-3 pt-3 border-t border-studio-border space-y-3 text-xs">
                {/* SHA-256 Fingerprint */}
                <div className="space-y-1">
                  <div className="flex items-center justify-between">
                    <span className="font-medium text-studio-ink">
                      Video File Seal (SHA-256)
                    </span>
                    <button
                      type="button"
                      onClick={handleCopySha}
                      className="inline-flex items-center gap-1 text-[11px] text-studio-muted hover:text-studio-ink"
                    >
                      {copiedSha ? (
                        <>
                          <Check className="h-3 w-3 text-studio-safe-text" aria-hidden="true" />
                          <span>Copied</span>
                        </>
                      ) : (
                        <>
                          <Copy className="h-3 w-3" aria-hidden="true" />
                          <span>Copy</span>
                        </>
                      )}
                    </button>
                  </div>
                  <p
                    data-testid="artifact-sha256"
                    className="break-all font-mono text-[11px] text-studio-muted"
                  >
                    {active.artifactSha256}
                  </p>
                </div>

                {/* AI Disclosure */}
                <div className="space-y-1">
                  <span className="font-medium text-studio-ink block">
                    AI Content Disclosure
                  </span>
                  <p
                    data-testid="synthetic-disclosure-badge"
                    className="text-studio-muted"
                  >
                    {active.syntheticMediaDisclosure
                      .containsRealisticSyntheticMedia
                      ? "AI disclosure automatically enabled for YouTube & Instagram."
                      : "Stylized diagrams and graphics — standard disclosure clear."}
                  </p>
                </div>

                {/* QA Breakdown */}
                <div className="space-y-1.5">
                  <span className="font-medium text-studio-ink block">
                    Automated Quality Checks
                  </span>
                  <ul className="space-y-1">
                    {active.qaLayers.map((layer) => (
                      <li
                        key={layer.gateId}
                        className="flex items-start justify-between gap-2 text-[11px]"
                      >
                        <span className="text-studio-muted">{layer.title}</span>
                        <span
                          className={
                            layer.passed
                              ? "text-studio-safe-text font-semibold shrink-0"
                              : "text-studio-danger-text font-semibold shrink-0"
                          }
                        >
                          {layer.passed ? "Pass" : "Fail"}
                        </span>
                      </li>
                    ))}
                  </ul>
                </div>

                {/* Commercial License Ledger */}
                {active.licenseLedger.length > 0 && (
                  <div className="space-y-1.5">
                    <span className="font-medium text-studio-ink block">
                      Commercial License Check
                    </span>
                    <ul className="space-y-1">
                      {active.licenseLedger.map((row) => (
                        <li
                          key={row.assetId}
                          className="flex items-center justify-between gap-2 text-[11px]"
                        >
                          <span className="text-studio-muted truncate">
                            {row.sourceOrModel}
                          </span>
                          <span className="font-mono text-studio-safe-text shrink-0">
                            {row.licenseCode}
                          </span>
                        </li>
                      ))}
                    </ul>
                  </div>
                )}

                {receipt && (
                  <div className="pt-2 border-t border-studio-border font-mono text-[11px] text-studio-muted">
                    Receipt: {receipt.receiptId} · Ticket: {receipt.ticketId}
                  </div>
                )}
              </div>
            </details>
          </section>
        </div>
      </div>
    </div>
  );
}
