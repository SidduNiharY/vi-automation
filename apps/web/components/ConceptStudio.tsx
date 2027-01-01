"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import {
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  BookOpen,
  Box,
  CheckCircle2,
  ChevronDown,
  Clapperboard,
  Eye,
  Film,
  Flame,
  Loader2,
  Mic,
  Monitor,
  Palette,
  Play,
  Rocket,
  Smartphone,
  Sparkles,
  Users,
  Volume2,
  Wand2,
} from "lucide-react";
import {
  computeElapsedSinceIso,
  describeJobProgress,
  formatElapsedSeconds,
  formatStudioStyleLabel,
} from "@/lib/bff/job-progress";
import type {
  CaptionStyleId,
  CastPresetId,
  ChannelProfileId,
  ConceptCard,
  ConceptSourceKind,
  EditableStoryBeatDraft,
  GenerationJobSummary,
  GenerationRecipe,
  GenrePackId,
  HookCandidateOption,
  ProductionMode,
  StartingSetId,
  StudioStyleId,
  ViralCriticBreakdown,
} from "@/lib/bff/studio-data";

interface ConceptStudioProps {
  initialConcepts: ConceptCard[];
  initialJobs: GenerationJobSummary[];
  allowCloudAi: boolean;
  inGpuBlackout: boolean;
}

type WizardStep = 1 | 2 | 3 | 4;

const WIZARD_STEPS: { step: WizardStep; title: string; shortLabel: string }[] = [
  { step: 1, title: "Pick Your Topic", shortLabel: "1. Topic" },
  { step: 2, title: "Style & Format", shortLabel: "2. Format" },
  { step: 3, title: "Pick Opening Hook", shortLabel: "3. Hook" },
  { step: 4, title: "Generate & Watch", shortLabel: "4. Create" },
];

const SUGGESTION_GROUPS: {
  id: Exclude<ConceptSourceKind, "custom_prompt">;
  label: string;
  helper: string;
  icon: typeof Flame;
}[] = [
  {
    id: "cluster",
    label: "Trending Ideas",
    helper: "Popular stories found automatically",
    icon: Flame,
  },
  {
    id: "techradar_vault",
    label: "TechRadar Vault",
    helper: "Verified notes from your Second Brain vault",
    icon: BookOpen,
  },
  {
    id: "lore_bible",
    label: "Story Ideas",
    helper: "Original short-story chapters",
    icon: Sparkles,
  },
];

const PROGRESS_STAGES: { id: string; label: string }[] = [
  { id: "script_compile", label: "Writing Script" },
  { id: "voice_align", label: "Recording Voices" },
  { id: "art_depth", label: "Creating Visuals" },
  { id: "music", label: "Adding Music" },
  { id: "render_60fps", label: "Rendering 60fps Video" },
  { id: "qa_vlm", label: "Quality Check" },
];

const HOOK_STYLE_LABELS: Record<string, string> = {
  contrarian_stat: "Surprising Fact",
  mystery_reveal: "Curiosity Opener",
  before_after_benchmark: "Before & After",
  direct_challenge: "Bold Challenge",
  visual_paradox: "Unexpected Question",
};

function buildStarterHooks(topic: string): HookCandidateOption[] {
  const cleanTopic = topic.trim() || "this story";
  return [
    {
      index: 0,
      archetype: "contrarian_stat",
      hookText: `Most people get ${cleanTopic} completely backwards — here is what actually happens in the first 3 seconds.`,
      judgeScore: 9.2,
      rationale: "Fast surprise that grabs attention immediately.",
    },
    {
      index: 1,
      archetype: "mystery_reveal",
      hookText: `There is one hidden detail inside ${cleanTopic} that almost nobody notices until it is too late.`,
      judgeScore: 8.9,
      rationale: "Opens a curiosity loop that keeps viewers watching.",
    },
    {
      index: 2,
      archetype: "before_after_benchmark",
      hookText: `Watch how one simple change turned ${cleanTopic} from slow and fragile into smooth 60fps.`,
      judgeScore: 8.6,
      rationale: "Clear contrast between old and new results.",
    },
    {
      index: 3,
      archetype: "direct_challenge",
      hookText: `Stop guessing how ${cleanTopic} works — let's break down the real mechanism step by step.`,
      judgeScore: 8.4,
      rationale: "Direct, confident opening line for short videos.",
    },
    {
      index: 4,
      archetype: "visual_paradox",
      hookText: `How can something as tiny as ${cleanTopic} outperform setups ten times its size?`,
      judgeScore: 8.7,
      rationale: "Strong question that encourages rewatches and saves.",
    },
  ];
}

function buildStarterBeats(topic: string): EditableStoryBeatDraft[] {
  const cleanTopic = topic.trim() || "this story";
  return [
    {
      beatId: "Scene 1 · Opening",
      narration: `Let's jump straight into ${cleanTopic} — no fluff, just the real breakthrough right up front.`,
      speakerId: "narrator",
      visualGrammar: "parallax_25d",
      registryBlockId: "frame-glitch-title",
      sfxCueType: "low_hit",
    },
    {
      beatId: "Scene 2 · The Twist",
      narration:
        "Wait — why does this matter more than the usual approach? Because one hidden bottleneck changes everything.",
      speakerId: "challenger",
      visualGrammar: "archify_choreography",
      registryBlockId: "frame-data-chart-nyt",
      sfxCueType: "whoosh",
    },
    {
      beatId: "Scene 3 · Payoff",
      narration:
        "Put those pieces together and you get a faster, cleaner result anyone can understand in under a minute.",
      speakerId: "narrator",
      visualGrammar: "hyperframes_kinetic",
      registryBlockId: "frame-macos-notification",
      sfxCueType: "riser",
    },
  ];
}

const STUDIO_STYLE_CARDS: {
  id: StudioStyleId;
  title: string;
  desc: string;
  featured?: boolean;
  icon: typeof Sparkles;
}[] = [
  {
    id: "explainer_3d",
    title: "3D Explainer (Zack D. Style)",
    desc: "Full-motion 3D maps, props, ticking branded clocks & animated actors",
    featured: true,
    icon: Box,
  },
  {
    id: "character_story_3d",
    title: "3D Character Story (His Story Style)",
    desc: "2 rigged 3D characters with lip-synced acting, furnished rooms & handoffs",
    featured: true,
    icon: Users,
  },
  {
    id: "auto_mix",
    title: "Auto-Mix Studio",
    desc: "Blends 3D animation, illustrated depth & motion per shot",
    icon: Sparkles,
  },
  {
    id: "zack_3d",
    title: "3D Cutaway Classic",
    desc: "Fast 2s cuts, studio 3D cutaways & punchy sound effects",
    icon: Clapperboard,
  },
  {
    id: "fern_mystery",
    title: "Moody Mystery (Fern / LEMMiNO)",
    desc: "Atmospheric 3D dioramas & suspenseful storytelling",
    icon: Eye,
  },
  {
    id: "kurzgesagt_visual",
    title: "Animated Visuals (Kurzgesagt)",
    desc: "Colorful animated visual metaphors & energetic pacing",
    icon: Palette,
  },
  {
    id: "cinematic_thriller",
    title: "Animated Short Film",
    desc: "Dramatic illustrated 3D parallax & multi-character acting",
    icon: Film,
  },
];

const CAST_PRESET_OPTIONS: { id: CastPresetId; label: string; hint: string }[] = [
  { id: "auto", label: "Auto from Story", hint: "Matches characters to your script" },
  { id: "solo_host", label: "Solo Host", hint: "One stylized 3D host on screen" },
  { id: "duo_story", label: "Couple / Duo", hint: "Two characters talking & acting together" },
  { id: "explainer_mannequin", label: "Explainer Mannequin", hint: "Clean figure for science & what-if demos" },
];

const STARTING_SET_OPTIONS: { id: StartingSetId; label: string }[] = [
  { id: "auto", label: "Auto from Story" },
  { id: "set_living_room_warm", label: "Living Room (Warm)" },
  { id: "set_airplane_cabin", label: "Airplane Cabin" },
  { id: "set_world_map_aerial", label: "3D World Map" },
  { id: "set_office_desk", label: "Office Desk" },
  { id: "set_street_sidewalk", label: "Street Sidewalk" },
  { id: "set_studio_limbo", label: "Clinical Studio" },
];

const CAPTION_STYLE_OPTIONS: { id: CaptionStyleId; label: string; hint: string }[] = [
  { id: "shorts_clean", label: "Clean White Outlined", hint: "Solid bold white text above phone buttons" },
  { id: "karaoke_gold", label: "Karaoke Highlight", hint: "Word-by-word highlighted studio captions" },
];

const GENRE_PACK_OPTIONS: {
  id: GenrePackId;
  label: string;
  hint: string;
}[] = [
  { id: "auto", label: "Auto Detect", hint: "Picks the best 3D rig automatically" },
  {
    id: "medical-anatomy",
    label: "Medical / Anatomy",
    hint: "Clinical lighting, macro lens & organ cutaways",
  },
  {
    id: "mechanical-engineering",
    label: "Engineering / Cutaway",
    hint: "Brushed metal HDRI, exploded parts & gears",
  },
  {
    id: "space-physics",
    label: "Space & Physics",
    hint: "Deep void rim light, orbital sweeps & particles",
  },
  {
    id: "cs-systems-ai",
    label: "CS & AI Systems",
    hint: "Translucent tiers & glowing data packet flows",
  },
  {
    id: "history-diorama",
    label: "History Diorama",
    hint: "Tilt-shift tabletop miniature with warm key light",
  },
];

const CRITIC_WIDTH_CLASS: Record<number, string> = {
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

function criticBarWidth(score: number, maxScore: number): string {
  if (maxScore <= 0 || score <= 0) return "w-0";
  const pct = Math.min(100, Math.max(10, Math.round((score / maxScore) * 10) * 10));
  return CRITIC_WIDTH_CLASS[pct] ?? "w-[50%]";
}

function parseCriticReportFromApi(raw: unknown): ViralCriticBreakdown | null {
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) return null;
  const rec = raw as Record<string, unknown>;
  const totalScore =
    typeof rec.total_score === "number"
      ? rec.total_score
      : typeof rec.totalScore === "number"
        ? rec.totalScore
        : -1;
  if (totalScore < 0) return null;
  return {
    totalScore,
    passed:
      typeof rec.passed === "boolean" ? rec.passed : totalScore >= 82,
    hookShock:
      typeof rec.hook_shock === "number"
        ? rec.hook_shock
        : typeof rec.hookShock === "number"
          ? rec.hookShock
          : 0,
    causalTension:
      typeof rec.causal_tension === "number"
        ? rec.causal_tension
        : typeof rec.causalTension === "number"
          ? rec.causalTension
          : 0,
    visualDensity:
      typeof rec.visual_density === "number"
        ? rec.visual_density
        : typeof rec.visualDensity === "number"
          ? rec.visualDensity
          : 0,
    audioSfxCraft:
      typeof rec.audio_sfx_craft === "number"
        ? rec.audio_sfx_craft
        : typeof rec.audioSfxCraft === "number"
          ? rec.audioSfxCraft
          : 0,
    payoffLoop:
      typeof rec.payoff_loop === "number"
        ? rec.payoff_loop
        : typeof rec.payoffLoop === "number"
          ? rec.payoffLoop
          : 0,
    hasSlideshowViolation: Boolean(
      rec.has_slideshow_violation ?? rec.hasSlideshowViolation ?? false,
    ),
    summary: typeof rec.summary === "string" ? rec.summary : "",
  };
}

function stageIndexOf(stageId: string, status: GenerationJobSummary["status"]): number {
  if (status === "review_ready" || stageId === "review_ready") {
    return PROGRESS_STAGES.length;
  }
  if (status === "awaiting_cinema_approval" || stageId === "storyboard_preview") {
    return 2;
  }
  if (stageId === "blender_3d" || stageId === "render_cinema") {
    return 2;
  }
  const idx = PROGRESS_STAGES.findIndex((s) => s.id === stageId);
  return idx >= 0 ? idx : 0;
}

export function ConceptStudio({
  initialConcepts,
  initialJobs,
  allowCloudAi,
  inGpuBlackout,
}: ConceptStudioProps) {
  const [step, setStep] = useState<WizardStep>(1);

  // Step 1: Topic
  const [topicText, setTopicText] = useState<string>(
    initialConcepts[0]?.title ?? "",
  );
  const [sourceLink, setSourceLink] = useState<string>("");
  const [topicNotes, setTopicNotes] = useState<string>("");
  const [selectedSourceKind, setSelectedSourceKind] =
    useState<ConceptSourceKind>(initialConcepts[0]?.sourceKind ?? "custom_prompt");
  const [selectedConceptId, setSelectedConceptId] = useState<string>(
    initialConcepts[0]?.conceptId ?? "",
  );
  const [suggestionFilter, setSuggestionFilter] = useState<
    Exclude<ConceptSourceKind, "custom_prompt">
  >("cluster");

  // Step 2: Style & Format
  const [recipe, setRecipe] = useState<GenerationRecipe>({
    channelProfileId:
      initialConcepts[0]?.channelProfileId ?? "tech_ai_explainers",
    targetFormat: "short_9x16",
    studioStyle: "explainer_3d",
    genrePack: "auto",
    castPreset: "auto",
    startingSet: "auto",
    captionStyle: "shorts_clean",
    diegeticBrandText: "",
    productionMode: "preview_first",
    styleKit: "cobalt-studio",
    voiceCast: "multi_speaker_cast",
    tierMode: "free_local",
    seamlessLoop: true,
  });

  // Step 3: Opening Hook + Optional Script Edit
  const [hookCandidates, setHookCandidates] = useState<HookCandidateOption[]>(
    () => buildStarterHooks(initialConcepts[0]?.title ?? "your topic"),
  );
  const [selectedHookIdx, setSelectedHookIdx] = useState<number>(0);
  const [hookSourceLabel, setHookSourceLabel] = useState<string | null>(null);
  const [beats, setBeats] = useState<EditableStoryBeatDraft[]>(() =>
    buildStarterBeats(initialConcepts[0]?.title ?? "your topic"),
  );
  const [scriptEdited, setScriptEdited] = useState<boolean>(false);

  // Step 4: Generation & Live Progress Polling
  const [activeJob, setActiveJob] = useState<GenerationJobSummary | null>(
    () =>
      initialJobs.find(
        (j) =>
          j.status === "queued" ||
          j.status === "running" ||
          j.status === "awaiting_cinema_approval",
      ) ?? null,
  );
  const [recentJobs, setRecentJobs] =
    useState<GenerationJobSummary[]>(initialJobs);
  const [isBusy, setIsBusy] = useState<boolean>(false);
  const [nowMs, setNowMs] = useState<number>(() => Date.now());
  const [statusNotice, setStatusNotice] = useState<string | null>(null);
  const [errorNotice, setErrorNotice] = useState<string | null>(null);

  const isGenerating =
    activeJob?.status === "queued" || activeJob?.status === "running";
  const isAwaitingCinemaApproval =
    activeJob?.status === "awaiting_cinema_approval";
  const activeJobId = activeJob?.jobId ?? null;
  const activeJobStatus = activeJob?.status ?? null;

  const effectiveTitle = topicText.trim() || "My New Studio Video";

  const filteredSuggestions = initialConcepts.filter(
    (c) => c.sourceKind === suggestionFilter,
  );

  // Live poll GET /api/v1/jobs/{job_id} immediately and every 2.5s while queued/running
  useEffect(() => {
    if (
      !activeJobId ||
      (activeJobStatus !== "queued" && activeJobStatus !== "running")
    ) {
      return;
    }

    let cancelled = false;

    async function pollActiveJob() {
      try {
        const res = await fetch(
          `/api/v1/jobs/${encodeURIComponent(activeJobId!)}`,
          { cache: "no-store" },
        );
        if (!res.ok || cancelled) return;
        const data = (await res.json()) as {
          job_id?: string;
          episode_id?: string | null;
          status?: GenerationJobSummary["status"];
          current_stage?: string;
          studio_style?: StudioStyleId;
          production_mode?: ProductionMode;
          viral_critic_score?: number | null;
          viral_critic_report?: unknown;
          preview_ready?: boolean;
          error_detail?: string | null;
          error_message?: string | null;
        };
        if (cancelled) return;

        const parsedReport = parseCriticReportFromApi(data.viral_critic_report);
        const parsedScore =
          typeof data.viral_critic_score === "number"
            ? data.viral_critic_score
            : parsedReport?.totalScore ?? undefined;

        setActiveJob((prev) => {
          if (!prev || prev.jobId !== activeJobId) return prev;
          return {
            ...prev,
            episodeId: data.episode_id ?? prev.episodeId,
            status: data.status ?? prev.status,
            currentStage: data.current_stage ?? prev.currentStage,
            studioStyle: data.studio_style ?? prev.studioStyle,
            productionMode: data.production_mode ?? prev.productionMode,
            viralCriticScore: parsedScore ?? prev.viralCriticScore,
            viralCriticReport: parsedReport ?? prev.viralCriticReport,
            previewReady:
              typeof data.preview_ready === "boolean"
                ? data.preview_ready
                : prev.previewReady,
          };
        });
        setRecentJobs((prev) =>
          prev.map((row) =>
            row.jobId === activeJobId
              ? {
                  ...row,
                  episodeId: data.episode_id ?? row.episodeId,
                  status: data.status ?? row.status,
                  currentStage: data.current_stage ?? row.currentStage,
                  studioStyle: data.studio_style ?? row.studioStyle,
                  productionMode: data.production_mode ?? row.productionMode,
                  viralCriticScore: parsedScore ?? row.viralCriticScore,
                  viralCriticReport: parsedReport ?? row.viralCriticReport,
                  previewReady:
                    typeof data.preview_ready === "boolean"
                      ? data.preview_ready
                      : row.previewReady,
                }
              : row,
          ),
        );
        const failureText = data.error_detail ?? data.error_message;
        if (data.status === "failed" && failureText) {
          setErrorNotice(failureText);
        }
      } catch {
        // Keep polling gracefully on transient network blips
      }
    }

    void pollActiveJob();
    const timer = setInterval(() => {
      void pollActiveJob();
    }, 2500);

    return () => {
      cancelled = true;
      clearInterval(timer);
    };
  }, [activeJobId, activeJobStatus]);

  // 1s live elapsed timer while generating
  useEffect(() => {
    if (!isGenerating) return;
    const tick = setInterval(() => setNowMs(Date.now()), 1000);
    return () => clearInterval(tick);
  }, [isGenerating]);

  function handlePickSuggestion(card: ConceptCard) {
    setSelectedConceptId(card.conceptId);
    setSelectedSourceKind(card.sourceKind);
    setTopicText(card.title);
    setTopicNotes(card.summary);
    setSourceLink(card.sourceUrls[0] ?? "");
    setRecipe((prev) => ({
      ...prev,
      channelProfileId: card.channelProfileId,
      styleKit:
        card.channelProfileId === "history_psych_stories"
          ? "warm-archival"
          : card.channelProfileId === "scifi_original_shorts"
            ? "amber-cinema"
            : "cobalt-studio",
    }));
    setHookCandidates(buildStarterHooks(card.title));
    setSelectedHookIdx(0);
    setBeats(buildStarterBeats(card.title));
    setErrorNotice(null);
    setStatusNotice(null);
  }

  function handleNextStep() {
    setErrorNotice(null);
    if (step === 1 && topicText.trim().length < 3) {
      setErrorNotice("Please enter a short video topic or pick one of the ideas below.");
      return;
    }
    if (step === 2) {
      // Refresh starter hooks to match current topic before entering Step 3
      if (!hookSourceLabel) {
        setHookCandidates(buildStarterHooks(effectiveTitle));
        setBeats(buildStarterBeats(effectiveTitle));
      }
    }
    if (step < 4) {
      setStep((prev) => (prev + 1) as WizardStep);
    }
  }

  function handleBackStep() {
    setErrorNotice(null);
    if (step > 1) {
      setStep((prev) => (prev - 1) as WizardStep);
    }
  }

  function buildApiRecipePayload() {
    const resolvedGenrePack =
      recipe.genrePack && recipe.genrePack !== "auto"
        ? recipe.genrePack
        : undefined;
    const isStage3d =
      recipe.studioStyle === "explainer_3d" ||
      recipe.studioStyle === "character_story_3d";
    const resolvedBrand = (recipe.diegeticBrandText ?? "").trim().slice(0, 24);
    return {
      ...recipe,
      studio_style: recipe.studioStyle,
      genre_pack: resolvedGenrePack,
      cast_preset: recipe.castPreset ?? "auto",
      starting_set: recipe.startingSet ?? "auto",
      caption_style:
        recipe.captionStyle ?? (isStage3d ? "shorts_clean" : "karaoke_gold"),
      diegetic_brand_text: resolvedBrand || undefined,
      production_mode: recipe.productionMode,
      target_format: recipe.targetFormat,
      style_kit: recipe.styleKit,
      voice_cast: recipe.voiceCast,
      tier_mode: recipe.tierMode,
      seamless_loop: recipe.seamlessLoop,
    };
  }

  async function handleGenerateHooks() {
    setIsBusy(true);
    setErrorNotice(null);
    setStatusNotice(null);
    try {
      const res = await fetch("/api/v1/jobs/preview-hooks", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          channel_profile_id: recipe.channelProfileId,
          source_kind: selectedSourceKind,
          concept_title: effectiveTitle,
          notes: topicNotes.trim(),
          target_format: recipe.targetFormat,
          studio_style: recipe.studioStyle,
          production_mode: recipe.productionMode,
          recipe: buildApiRecipePayload(),
        }),
      });
      const data = (await res.json()) as {
        hook_source?: string;
        hook_candidates?: {
          index: number;
          archetype: string;
          hook_text: string;
          judge_score: number;
          rationale: string;
        }[];
        detail?: string;
      };
      if (
        res.ok &&
        Array.isArray(data.hook_candidates) &&
        data.hook_candidates.length > 0
      ) {
        setHookCandidates(
          data.hook_candidates.map((item) => ({
            index: item.index,
            archetype: item.archetype,
            hookText: item.hook_text,
            judgeScore: item.judge_score,
            rationale: item.rationale,
          })),
        );
        setSelectedHookIdx(0);
        const isLocalAi = data.hook_source?.startsWith("ollama");
        setHookSourceLabel(
          isLocalAi ? "Written by your local AI" : "Ready-to-use starter hooks",
        );
        setStatusNotice(
          isLocalAi
            ? "Fresh opening hooks generated locally on jarvis. Pick your favorite!"
            : "5 opening hooks are ready. Pick the one that sounds strongest!",
        );
      } else {
        setHookCandidates(buildStarterHooks(effectiveTitle));
        setSelectedHookIdx(0);
        setHookSourceLabel("Starter hooks");
        setStatusNotice(
          data.detail ?? "Loaded 5 starter opening hooks tailored to your topic.",
        );
      }
    } catch {
      setHookCandidates(buildStarterHooks(effectiveTitle));
      setSelectedHookIdx(0);
      setHookSourceLabel("Offline starter hooks");
      setStatusNotice("Loaded 5 offline opening hooks tailored to your topic.");
    } finally {
      setIsBusy(false);
    }
  }

  async function handleCreateVideo() {
    setIsBusy(true);
    setErrorNotice(null);
    setStatusNotice(null);

    const rejectedIndices = hookCandidates
      .filter((h) => h.index !== selectedHookIdx)
      .map((h) => h.index);
    const urls = sourceLink
      .split(/\s+/)
      .map((u) => u.trim())
      .filter(Boolean);

    try {
      const res = await fetch("/api/v1/jobs/generate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          channel_profile_id: recipe.channelProfileId,
          source_kind: selectedSourceKind,
          concept_title: effectiveTitle,
          concept_payload: {
            concept_id: selectedConceptId || "custom",
            notes: topicNotes.trim(),
            source_urls: urls,
          },
          recipe: buildApiRecipePayload(),
          hook_candidates: hookCandidates.map((h) => ({
            index: h.index,
            archetype: h.archetype,
            hook_text: h.hookText,
            judge_score: h.judgeScore,
            rationale: h.rationale,
          })),
          selected_hook_idx: selectedHookIdx,
          owner_overrides: {
            ...(scriptEdited
              ? {
                  beats_edited: true,
                  beats: beats.map((b) => ({
                    beat_id: b.beatId,
                    speaker_id: b.speakerId,
                    narration: b.narration,
                  })),
                }
              : {}),
            implicit_rejected_hook_indices: rejectedIndices,
          },
        }),
      });
      const data = (await res.json()) as {
        job_id?: string;
        episode_id?: string | null;
        status?: GenerationJobSummary["status"];
        current_stage?: string;
        created_at?: string;
        studio_style?: StudioStyleId;
        production_mode?: ProductionMode;
        viral_critic_score?: number | null;
        viral_critic_report?: unknown;
        preview_ready?: boolean;
        detail?: string;
      };
      if (!res.ok || !data.job_id) {
        setErrorNotice(
          data.detail ?? `Could not start video creation (HTTP ${res.status}).`,
        );
        return;
      }

      const createdJob: GenerationJobSummary = {
        jobId: data.job_id,
        episodeId: data.episode_id ?? null,
        channelProfileId: recipe.channelProfileId,
        sourceKind: selectedSourceKind,
        conceptTitle: effectiveTitle,
        status: data.status ?? "queued",
        currentStage: data.current_stage ?? "script_compile",
        selectedHookIdx,
        createdAtIso: data.created_at ?? new Date().toISOString(),
        studioStyle: data.studio_style ?? recipe.studioStyle,
        productionMode: data.production_mode ?? recipe.productionMode,
        viralCriticScore: data.viral_critic_score ?? null,
        viralCriticReport: parseCriticReportFromApi(data.viral_critic_report),
        previewReady: Boolean(data.preview_ready),
      };
      setActiveJob(createdJob);
      setRecentJobs((prev) => [createdJob, ...prev]);
      setStatusNotice(
        recipe.productionMode === "preview_first"
          ? "Creating your ~2-minute Storyboard & Voice Preview now! Stay here to listen and approve."
          : "Full Autopilot Cinema render started! Stay here to watch live progress.",
      );
    } catch {
      setErrorNotice("Could not reach the studio backend to start your video.");
    } finally {
      setIsBusy(false);
    }
  }

  async function handleApproveCinemaRender() {
    if (!activeJob) return;
    setIsBusy(true);
    setErrorNotice(null);
    setStatusNotice(null);
    try {
      const res = await fetch(
        `/api/v1/jobs/${encodeURIComponent(activeJob.jobId)}/approve-cinema`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            owner_overrides: {
              studio_style: activeJob.studioStyle ?? recipe.studioStyle,
              ...(scriptEdited
                ? {
                    beats_edited: true,
                    beats: beats.map((b) => ({
                      beat_id: b.beatId,
                      speaker_id: b.speakerId,
                      narration: b.narration,
                    })),
                  }
                : {}),
            },
          }),
        },
      );
      const data = (await res.json()) as {
        status?: GenerationJobSummary["status"];
        current_stage?: string;
        episode_id?: string | null;
        detail?: string;
      };
      if (!res.ok) {
        setErrorNotice(
          data.detail ??
            `Could not approve full cinema render (HTTP ${res.status}).`,
        );
        return;
      }
      const nextStatus = data.status ?? "queued";
      const nextStage = data.current_stage ?? "render_cinema";
      setActiveJob((prev) =>
        prev
          ? {
              ...prev,
              episodeId: data.episode_id ?? prev.episodeId,
              status: nextStatus,
              currentStage: nextStage,
            }
          : prev,
      );
      setRecentJobs((prev) =>
        prev.map((row) =>
          row.jobId === activeJob.jobId
            ? {
                ...row,
                episodeId: data.episode_id ?? row.episodeId,
                status: nextStatus,
                currentStage: nextStage,
              }
            : row,
        ),
      );
      setStatusNotice(
        "Approved! Full 3D & 60fps cinema rendering has started on jarvis.",
      );
    } catch {
      setErrorNotice("Could not reach the studio backend to start full render.");
    } finally {
      setIsBusy(false);
    }
  }

  const completedStages = activeJob
    ? stageIndexOf(activeJob.currentStage, activeJob.status)
    : 0;
  const activeProgress = activeJob ? describeJobProgress(activeJob) : null;
  const activeElapsedSec = activeJob
    ? computeElapsedSinceIso(activeJob.createdAtIso, nowMs)
    : 0;

  return (
    <div className="space-y-6" data-testid="concept-studio-workbench">
      {/* Compact Live Generating or Preview-Ready Banner visible on Steps 1-3 */}
      {activeJob &&
        (isGenerating || isAwaitingCinemaApproval) &&
        step !== 4 &&
        activeProgress && (
          <div
            data-testid="create-top-generating-banner"
            aria-live="polite"
            className="studio-card border-studio-accent/45 p-4 space-y-2.5"
          >
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex items-center gap-2.5 min-w-0">
                {isGenerating ? (
                  <Loader2
                    className="h-4 w-4 text-studio-accent-text animate-spin shrink-0"
                    aria-hidden="true"
                  />
                ) : (
                  <Clapperboard
                    className="h-4 w-4 text-studio-safe-text shrink-0"
                    aria-hidden="true"
                  />
                )}
                <div className="min-w-0">
                  <p className="text-xs sm:text-sm font-semibold text-studio-ink">
                    {activeProgress.headline}
                  </p>
                  <p className="text-xs text-studio-muted truncate">
                    {activeJob.conceptTitle}
                  </p>
                </div>
              </div>
              <div className="flex items-center gap-2 shrink-0">
                {isGenerating && (
                  <span className="studio-pill tabular-nums">
                    Elapsed: {formatElapsedSeconds(activeElapsedSec)}
                  </span>
                )}
                <button
                  type="button"
                  data-testid="btn-jump-to-progress"
                  onClick={() => setStep(4)}
                  className="studio-btn-secondary py-1.5 px-3 text-xs"
                >
                  <span>
                    {isAwaitingCinemaApproval
                      ? "Review Preview"
                      : "View Progress"}
                  </span>
                  <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                </button>
              </div>
            </div>
            <div
              role="progressbar"
              aria-label="Active video generation progress"
              aria-valuenow={activeProgress.percent}
              aria-valuemin={0}
              aria-valuemax={100}
              className="h-1.5 w-full rounded-full bg-studio-border overflow-hidden"
            >
              <div
                className={`h-full rounded-full bg-studio-accent transition-all duration-500 ${activeProgress.widthClass}`}
              />
            </div>
          </div>
        )}

      {/* 4-Step Progress Bar */}
      <nav
        aria-label="Video creation steps"
        className="studio-card p-3 sm:p-4"
      >
        <ol className="grid grid-cols-4 gap-2">
          {WIZARD_STEPS.map((item) => {
            const isCurrent = item.step === step;
            const isDone = item.step < step;
            return (
              <li key={item.step}>
                <button
                  type="button"
                  onClick={() => {
                    if (item.step <= step || topicText.trim().length >= 3) {
                      setStep(item.step);
                    }
                  }}
                  aria-current={isCurrent ? "step" : undefined}
                  data-testid={`wizard-step-tab-${item.step}`}
                  className={
                    isCurrent
                      ? "w-full rounded-xl bg-studio-accent/15 border border-studio-accent/45 px-2.5 py-2 text-left transition-colors"
                      : isDone
                        ? "w-full rounded-xl bg-studio-safe-bg/10 border border-studio-safe-border/30 px-2.5 py-2 text-left transition-colors"
                        : "w-full rounded-xl bg-studio-elevated border border-studio-border px-2.5 py-2 text-left text-studio-muted hover:text-studio-ink transition-colors"
                  }
                >
                  <span className="block text-[11px] font-semibold text-studio-ink truncate">
                    {item.shortLabel}
                  </span>
                  <span className="hidden sm:block text-[11px] text-studio-muted truncate">
                    {item.title}
                  </span>
                </button>
              </li>
            );
          })}
        </ol>
      </nav>

      {/* STEP 1: Pick Your Topic */}
      {step === 1 && (
        <section
          aria-labelledby="wizard-step-1-heading"
          data-testid="wizard-step-1"
          className="studio-card p-6 space-y-6"
        >
          <div className="space-y-1">
            <span className="text-xs font-semibold text-studio-accent-text">
              Step 1 of 4
            </span>
            <h2
              id="wizard-step-1-heading"
              className="text-lg font-semibold text-studio-ink"
            >
              Pick Your Topic
            </h2>
            <p className="text-xs text-studio-muted">
              Type any idea or paste an article link below, or click one of your
              ready-to-use suggestions.
            </p>
          </div>

          {/* Main Prompt Input Right at the Top */}
          <div className="studio-subcard p-4 sm:p-5 space-y-4">
            <label className="block space-y-1.5">
              <span className="text-sm font-semibold text-studio-ink block">
                What should your video be about?
              </span>
              <span className="text-xs text-studio-muted block">
                Keep it simple — one sentence or headline works best.
              </span>
              <input
                type="text"
                data-testid="topic-input"
                value={topicText}
                onChange={(e) => {
                  setTopicText(e.target.value);
                  setSelectedSourceKind("custom_prompt");
                  setHookSourceLabel(null);
                }}
                placeholder="e.g., How a 6 GB laptop renders 60fps AI videos for free"
                className="studio-input"
              />
            </label>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <label className="block space-y-1">
                <span className="text-xs font-medium text-studio-ink block">
                  Optional Article Link
                </span>
                <span className="text-[11px] text-studio-muted block">
                  Paste a reference URL if you want facts checked automatically
                </span>
                <input
                  type="url"
                  value={sourceLink}
                  onChange={(e) => setSourceLink(e.target.value)}
                  placeholder="https://example.com/article"
                  className="studio-input text-xs py-2"
                />
              </label>

              <label className="block space-y-1">
                <span className="text-xs font-medium text-studio-ink block">
                  Extra Notes (Optional)
                </span>
                <span className="text-[11px] text-studio-muted block">
                  Mention any key point, joke, or angle you want included
                </span>
                <input
                  type="text"
                  value={topicNotes}
                  onChange={(e) => setTopicNotes(e.target.value)}
                  placeholder="Focus on practical takeaways and clear visuals"
                  className="studio-input text-xs py-2"
                />
              </label>
            </div>
          </div>

          {/* Clickable Inspiration Cards Underneath */}
          <div className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h3 className="text-sm font-semibold text-studio-ink">
                  Need inspiration? Pick an idea
                </h3>
                <p className="text-xs text-studio-muted">
                  Clicking any card fills in your topic automatically
                </p>
              </div>
              <div
                role="tablist"
                aria-label="Topic idea categories"
                className="inline-flex flex-wrap gap-1 rounded-xl bg-studio-elevated p-1 border border-studio-border"
              >
                {SUGGESTION_GROUPS.map((group) => {
                  const Icon = group.icon;
                  const active = suggestionFilter === group.id;
                  return (
                    <button
                      key={group.id}
                      type="button"
                      role="tab"
                      aria-selected={active}
                      onClick={() => setSuggestionFilter(group.id)}
                      className={
                        active
                          ? "inline-flex items-center gap-1.5 rounded-lg bg-studio-panel border border-studio-border px-3 py-1.5 text-xs font-semibold text-studio-ink shadow-sm"
                          : "inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium text-studio-muted hover:text-studio-ink"
                      }
                    >
                      <Icon className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>{group.label}</span>
                    </button>
                  );
                })}
              </div>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
              {filteredSuggestions.map((card) => {
                const isSelected =
                  card.conceptId === selectedConceptId &&
                  topicText === card.title;
                return (
                  <button
                    key={card.conceptId}
                    type="button"
                    onClick={() => handlePickSuggestion(card)}
                    className={
                      isSelected
                        ? "text-left rounded-2xl border-2 border-studio-accent bg-studio-accent/10 p-4 space-y-2 transition-all"
                        : "text-left rounded-2xl border border-studio-border bg-studio-elevated p-4 hover:bg-studio-hover space-y-2 transition-all"
                    }
                  >
                    <div className="flex items-center justify-between gap-2 text-[11px]">
                      <div className="flex items-center gap-1.5 min-w-0">
                        <span className="font-medium text-studio-accent-text truncate">
                          {card.freshnessLabel}
                        </span>
                        {card.sourceKind === "techradar_vault" && (
                          <span
                            data-testid="second-brain-badge"
                            className="studio-pill-safe text-[10px] py-0 px-1.5 shrink-0"
                          >
                            Second Brain
                          </span>
                        )}
                      </div>
                      {isSelected && (
                        <CheckCircle2
                          className="h-4 w-4 text-studio-accent-text shrink-0"
                          aria-hidden="true"
                        />
                      )}
                    </div>
                    <p className="text-sm font-semibold text-studio-ink leading-snug">
                      {card.title}
                    </p>
                    <p className="text-xs text-studio-muted line-clamp-2 leading-relaxed">
                      {card.summary}
                    </p>
                  </button>
                );
              })}
              {filteredSuggestions.length === 0 && (
                <div className="md:col-span-2 lg:col-span-3 studio-subcard p-5 text-xs text-studio-muted">
                  No saved ideas in this category yet — type your own topic in
                  the box above!
                </div>
              )}
            </div>
          </div>
        </section>
      )}

      {/* STEP 2: Style & Format */}
      {step === 2 && (
        <section
          aria-labelledby="wizard-step-2-heading"
          data-testid="wizard-step-2"
          className="studio-card p-6 space-y-6"
        >
          <div className="space-y-1">
            <span className="text-xs font-semibold text-studio-accent-text">
              Step 2 of 4
            </span>
            <h2
              id="wizard-step-2-heading"
              className="text-lg font-semibold text-studio-ink"
            >
              Choose Style &amp; Format
            </h2>
            <p className="text-xs text-studio-muted">
              Pick whether you want a vertical Short/Reel or a full widescreen
              YouTube video, plus your voice style.
            </p>
          </div>

          {/* Studio Style Selector */}
          <div className="space-y-2.5">
            <div>
              <h3 className="text-sm font-semibold text-studio-ink">
                Studio Style
              </h3>
              <p className="text-xs text-studio-muted">
                Pick the visual storytelling style — zero static slide templates
              </p>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
              {STUDIO_STYLE_CARDS.map((styleOpt) => {
                const Icon = styleOpt.icon;
                const active = recipe.studioStyle === styleOpt.id;
                return (
                  <button
                    key={styleOpt.id}
                    type="button"
                    aria-pressed={active}
                    data-testid={`studio-style-${styleOpt.id}`}
                    onClick={() => {
                      const nextIsStage3d =
                        styleOpt.id === "explainer_3d" ||
                        styleOpt.id === "character_story_3d";
                      setRecipe((prev) => ({
                        ...prev,
                        studioStyle: styleOpt.id,
                        captionStyle: nextIsStage3d
                          ? "shorts_clean"
                          : prev.captionStyle ?? "karaoke_gold",
                        castPreset:
                          styleOpt.id === "character_story_3d" &&
                          prev.castPreset === "auto"
                            ? "duo_story"
                            : prev.castPreset ?? "auto",
                      }));
                    }}
                    className={
                      active
                        ? "text-left rounded-2xl border-2 border-studio-accent bg-studio-accent/10 p-4 space-y-2 transition-all"
                        : "text-left rounded-2xl border border-studio-border bg-studio-elevated p-4 hover:bg-studio-hover space-y-2 transition-all"
                    }
                  >
                    <div className="flex items-center justify-between gap-2">
                      <Icon
                        className="h-5 w-5 text-studio-accent-text"
                        aria-hidden="true"
                      />
                      <div className="flex items-center gap-1.5">
                        {styleOpt.featured && (
                          <span className="studio-pill-safe text-[10px] py-0 px-1.5">
                            Full 3D CGI
                          </span>
                        )}
                        {active && (
                          <CheckCircle2
                            className="h-4 w-4 text-studio-accent-text"
                            aria-hidden="true"
                          />
                        )}
                      </div>
                    </div>
                    <p className="text-sm font-semibold text-studio-ink">
                      {styleOpt.title}
                    </p>
                    <p className="text-xs text-studio-muted">{styleOpt.desc}</p>
                  </button>
                );
              })}
            </div>
          </div>

          {/* Phase 14 3D Cast, Set, Captions & In-World Logo Quick Selectors */}
          {(recipe.studioStyle === "explainer_3d" ||
            recipe.studioStyle === "character_story_3d") && (
            <div
              data-testid="stage-3d-presets-panel"
              className="studio-subcard p-4 sm:p-5 space-y-4"
            >
              <div>
                <h3 className="text-sm font-semibold text-studio-ink">
                  3D Stage Quick Presets
                </h3>
                <p className="text-xs text-studio-muted">
                  Customize your 3D actors, starting room, caption look, and
                  optional in-world logo
                </p>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <label className="block space-y-1.5 text-xs">
                  <span className="font-semibold text-studio-ink block">
                    Cast
                  </span>
                  <span className="text-[11px] text-studio-muted block">
                    Choose who acts out your story in 3D
                  </span>
                  <select
                    data-testid="cast-preset-selector"
                    value={recipe.castPreset ?? "auto"}
                    onChange={(e) =>
                      setRecipe((prev) => ({
                        ...prev,
                        castPreset: e.target.value as CastPresetId,
                      }))
                    }
                    className="studio-input text-xs py-2"
                  >
                    {CAST_PRESET_OPTIONS.map((opt) => (
                      <option key={opt.id} value={opt.id}>
                        {opt.label} — {opt.hint}
                      </option>
                    ))}
                  </select>
                </label>

                <label className="block space-y-1.5 text-xs">
                  <span className="font-semibold text-studio-ink block">
                    3D Set
                  </span>
                  <span className="text-[11px] text-studio-muted block">
                    Starting room or environment for your first shot
                  </span>
                  <select
                    data-testid="starting-set-selector"
                    value={recipe.startingSet ?? "auto"}
                    onChange={(e) =>
                      setRecipe((prev) => ({
                        ...prev,
                        startingSet: e.target.value as StartingSetId,
                      }))
                    }
                    className="studio-input text-xs py-2"
                  >
                    {STARTING_SET_OPTIONS.map((opt) => (
                      <option key={opt.id} value={opt.id}>
                        {opt.label}
                      </option>
                    ))}
                  </select>
                </label>

                <label className="block space-y-1.5 text-xs">
                  <span className="font-semibold text-studio-ink block">
                    Captions
                  </span>
                  <span className="text-[11px] text-studio-muted block">
                    Clean solid white outlined text is default for 3D Shorts
                  </span>
                  <select
                    data-testid="caption-style-selector"
                    value={recipe.captionStyle ?? "shorts_clean"}
                    onChange={(e) =>
                      setRecipe((prev) => ({
                        ...prev,
                        captionStyle: e.target.value as CaptionStyleId,
                      }))
                    }
                    className="studio-input text-xs py-2"
                  >
                    {CAPTION_STYLE_OPTIONS.map((opt) => (
                      <option key={opt.id} value={opt.id}>
                        {opt.label} — {opt.hint}
                      </option>
                    ))}
                  </select>
                </label>

                <label className="block space-y-1.5 text-xs">
                  <span className="font-semibold text-studio-ink block">
                    In-World Logo Text (Optional)
                  </span>
                  <span className="text-[11px] text-studio-muted block">
                    Subtle text placed on 3D clocks or sweaters (max 24 chars)
                  </span>
                  <input
                    type="text"
                    maxLength={24}
                    data-testid="diegetic-brand-input"
                    value={recipe.diegeticBrandText ?? ""}
                    onChange={(e) =>
                      setRecipe((prev) => ({
                        ...prev,
                        diegeticBrandText: e.target.value,
                      }))
                    }
                    placeholder="e.g., V&I"
                    className="studio-input text-xs py-2"
                  />
                </label>
              </div>
            </div>
          )}

          {/* 3D Scene Pack Selector (shown for 3D / Auto-Mix / Mystery styles) */}
          {(recipe.studioStyle === "auto_mix" ||
            recipe.studioStyle === "zack_3d" ||
            recipe.studioStyle === "fern_mystery") && (
            <div className="space-y-2.5" data-testid="genre-pack-selector">
              <div>
                <h3 className="text-sm font-semibold text-studio-ink">
                  3D Scene Pack (Optional)
                </h3>
                <p className="text-xs text-studio-muted">
                  Choose a Blender 3D lighting, lens, and cutaway kit — or leave
                  on Auto Detect
                </p>
              </div>
              <div className="grid grid-cols-2 sm:grid-cols-3 gap-2.5">
                {GENRE_PACK_OPTIONS.map((pack) => {
                  const active = (recipe.genrePack ?? "auto") === pack.id;
                  return (
                    <button
                      key={pack.id}
                      type="button"
                      aria-pressed={active}
                      data-testid={`genre-pack-${pack.id}`}
                      onClick={() =>
                        setRecipe((prev) => ({ ...prev, genrePack: pack.id }))
                      }
                      className={
                        active
                          ? "text-left rounded-xl border-2 border-studio-accent bg-studio-accent/10 p-3 space-y-1 transition-all"
                          : "text-left rounded-xl border border-studio-border bg-studio-elevated p-3 hover:bg-studio-hover space-y-1 transition-all"
                      }
                    >
                      <p className="text-xs font-semibold text-studio-ink">
                        {pack.label}
                      </p>
                      <p className="text-[11px] text-studio-muted leading-snug">
                        {pack.hint}
                      </p>
                    </button>
                  );
                })}
              </div>
            </div>
          )}

          {/* Video Length Cards */}
          <div className="space-y-2.5">
            <div>
              <h3 className="text-sm font-semibold text-studio-ink">
                Video Length
              </h3>
              <p className="text-xs text-studio-muted">
                Choose the screen shape and runtime for your video
              </p>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              {[
                {
                  id: "short_9x16" as const,
                  title: "Short / Reel · 35–58s",
                  desc: "12–16 rapid visual shots (9:16 vertical for Shorts & Reels)",
                  icon: Smartphone,
                },
                {
                  id: "mini_film_16x9" as const,
                  title: "Mini-Film · 2–5 min",
                  desc: "16:9 horizontal cinema documentary with full chapter pacing",
                  icon: Monitor,
                },
              ].map((opt) => {
                const Icon = opt.icon;
                const active = recipe.targetFormat === opt.id;
                return (
                  <button
                    key={opt.id}
                    type="button"
                    aria-pressed={active}
                    data-testid={`format-card-${opt.id}`}
                    onClick={() =>
                      setRecipe((prev) => ({ ...prev, targetFormat: opt.id }))
                    }
                    className={
                      active
                        ? "text-left rounded-2xl border-2 border-studio-accent bg-studio-accent/10 p-4 space-y-2"
                        : "text-left rounded-2xl border border-studio-border bg-studio-elevated p-4 hover:bg-studio-hover space-y-2"
                    }
                  >
                    <div className="flex items-center justify-between">
                      <Icon
                        className="h-5 w-5 text-studio-accent-text"
                        aria-hidden="true"
                      />
                      {active && (
                        <CheckCircle2
                          className="h-4 w-4 text-studio-accent-text"
                          aria-hidden="true"
                        />
                      )}
                    </div>
                    <p className="text-sm font-semibold text-studio-ink">
                      {opt.title}
                    </p>
                    <p className="text-xs text-studio-muted">{opt.desc}</p>
                  </button>
                );
              })}
            </div>
          </div>

          {/* Creation Mode */}
          <div className="space-y-2.5">
            <div>
              <h3 className="text-sm font-semibold text-studio-ink">
                Creation Mode
              </h3>
              <p className="text-xs text-studio-muted">
                Preview the storyboard and voice first, or let jarvis render
                end-to-end automatically
              </p>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              {[
                {
                  id: "preview_first" as const,
                  title: "Preview First (~2 min)",
                  desc: "Check storyboard frames, hear the real voice & Viral Score before full render",
                  icon: Clapperboard,
                },
                {
                  id: "full_autopilot" as const,
                  title: "Full Autopilot Cinema",
                  desc: "Runs unattended until your finished 60fps cinema video is ready",
                  icon: Rocket,
                },
              ].map((modeOpt) => {
                const Icon = modeOpt.icon;
                const active = recipe.productionMode === modeOpt.id;
                return (
                  <button
                    key={modeOpt.id}
                    type="button"
                    aria-pressed={active}
                    data-testid={`production-mode-${modeOpt.id}`}
                    onClick={() =>
                      setRecipe((prev) => ({
                        ...prev,
                        productionMode: modeOpt.id,
                      }))
                    }
                    className={
                      active
                        ? "text-left rounded-2xl border-2 border-studio-accent bg-studio-accent/10 p-4 flex items-start gap-3"
                        : "text-left rounded-2xl border border-studio-border bg-studio-elevated p-4 hover:bg-studio-hover flex items-start gap-3"
                    }
                  >
                    <Icon
                      className="h-5 w-5 text-studio-accent-text shrink-0 mt-0.5"
                      aria-hidden="true"
                    />
                    <div className="space-y-1">
                      <p className="text-sm font-semibold text-studio-ink">
                        {modeOpt.title}
                      </p>
                      <p className="text-xs text-studio-muted">
                        {modeOpt.desc}
                      </p>
                    </div>
                  </button>
                );
              })}
            </div>
          </div>

          {/* Channel Style */}
          <div className="space-y-2.5">
            <div>
              <h3 className="text-sm font-semibold text-studio-ink">
                Channel Style
              </h3>
              <p className="text-xs text-studio-muted">
                Sets the visual look, pacing, and tone for your audience
              </p>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
              {[
                {
                  id: "tech_ai_explainers" as ChannelProfileId,
                  title: "Tech & AI Explainers",
                  desc: "Crisp diagrams, charts, and modern studio visuals",
                  kit: "cobalt-studio" as const,
                },
                {
                  id: "history_psych_stories" as ChannelProfileId,
                  title: "History & Psychology",
                  desc: "Warm archival storytelling with dramatic pacing",
                  kit: "warm-archival" as const,
                },
                {
                  id: "scifi_original_shorts" as ChannelProfileId,
                  title: "Original Sci-Fi Stories",
                  desc: "Cinematic amber scenes and serialized short fiction",
                  kit: "amber-cinema" as const,
                },
              ].map((ch) => {
                const active = recipe.channelProfileId === ch.id;
                return (
                  <button
                    key={ch.id}
                    type="button"
                    aria-pressed={active}
                    onClick={() =>
                      setRecipe((prev) => ({
                        ...prev,
                        channelProfileId: ch.id,
                        styleKit: ch.kit,
                      }))
                    }
                    className={
                      active
                        ? "text-left rounded-2xl border-2 border-studio-accent bg-studio-accent/10 p-4 space-y-1.5"
                        : "text-left rounded-2xl border border-studio-border bg-studio-elevated p-4 hover:bg-studio-hover space-y-1.5"
                    }
                  >
                    <p className="text-sm font-semibold text-studio-ink">
                      {ch.title}
                    </p>
                    <p className="text-xs text-studio-muted">{ch.desc}</p>
                  </button>
                );
              })}
            </div>
          </div>

          {/* Voice Style */}
          <div className="space-y-2.5">
            <div>
              <h3 className="text-sm font-semibold text-studio-ink">
                Voice Style
              </h3>
              <p className="text-xs text-studio-muted">
                Two voices debating keeps viewers engaged longer than a single
                monologue
              </p>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              {[
                {
                  id: "multi_speaker_cast" as const,
                  title: "Multi-Speaker Cast",
                  desc: "Main host + curious co-host trading quick back-and-forth lines",
                  icon: Users,
                },
                {
                  id: "blended_solo_narrator" as const,
                  title: "Solo Narrator",
                  desc: "One calm, clear storyteller from opening to finale",
                  icon: Mic,
                },
              ].map((voice) => {
                const Icon = voice.icon;
                const active = recipe.voiceCast === voice.id;
                return (
                  <button
                    key={voice.id}
                    type="button"
                    aria-pressed={active}
                    data-testid={`voice-card-${voice.id}`}
                    onClick={() =>
                      setRecipe((prev) => ({ ...prev, voiceCast: voice.id }))
                    }
                    className={
                      active
                        ? "text-left rounded-2xl border-2 border-studio-accent bg-studio-accent/10 p-4 flex items-start gap-3"
                        : "text-left rounded-2xl border border-studio-border bg-studio-elevated p-4 hover:bg-studio-hover flex items-start gap-3"
                    }
                  >
                    <Icon
                      className="h-5 w-5 text-studio-accent-text shrink-0 mt-0.5"
                      aria-hidden="true"
                    />
                    <div className="space-y-1">
                      <p className="text-sm font-semibold text-studio-ink">
                        {voice.title}
                      </p>
                      <p className="text-xs text-studio-muted">{voice.desc}</p>
                    </div>
                  </button>
                );
              })}
            </div>
          </div>
        </section>
      )}

      {/* STEP 3: Pick Opening Hook */}
      {step === 3 && (
        <section
          aria-labelledby="wizard-step-3-heading"
          data-testid="wizard-step-3"
          className="studio-card p-6 space-y-6"
        >
          <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
            <div className="space-y-1">
              <span className="text-xs font-semibold text-studio-accent-text">
                Step 3 of 4
              </span>
              <h2
                id="wizard-step-3-heading"
                className="text-lg font-semibold text-studio-ink"
              >
                Pick Your Opening Hook
              </h2>
              <p className="text-xs text-studio-muted">
                AI writes 5 catchy first lines so you can pick the one that best
                stops people from scrolling.
              </p>
            </div>

            <button
              type="button"
              disabled={isBusy}
              data-testid="btn-generate-hooks"
              onClick={handleGenerateHooks}
              className="studio-btn-secondary shrink-0 text-xs py-2.5 px-4"
            >
              {isBusy ? (
                <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
              ) : (
                <Wand2 className="h-4 w-4 text-studio-accent-text" aria-hidden="true" />
              )}
              <span>Generate 5 Opening Hooks</span>
            </button>
          </div>

          {hookSourceLabel && (
            <div className="studio-pill-safe w-fit">{hookSourceLabel}</div>
          )}

          {/* 5 Clear Clickable Hook Cards */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            {hookCandidates.map((candidate) => {
              const isPicked = candidate.index === selectedHookIdx;
              const styleLabel =
                HOOK_STYLE_LABELS[candidate.archetype] ?? "Opening Hook";
              return (
                <button
                  key={candidate.index}
                  type="button"
                  aria-pressed={isPicked}
                  data-testid={`hook-candidate-${candidate.index}`}
                  onClick={() => setSelectedHookIdx(candidate.index)}
                  className={
                    isPicked
                      ? "text-left rounded-2xl border-2 border-studio-accent bg-studio-accent/10 p-4 space-y-2 transition-all"
                      : "text-left rounded-2xl border border-studio-border bg-studio-elevated p-4 hover:bg-studio-hover space-y-2 transition-all"
                  }
                >
                  <div className="flex items-center justify-between gap-2 text-xs">
                    <span className="font-semibold text-studio-accent-text">
                      Option {candidate.index + 1} · {styleLabel}
                    </span>
                    {isPicked && (
                      <CheckCircle2
                        className="h-4 w-4 text-studio-accent-text shrink-0"
                        aria-hidden="true"
                      />
                    )}
                  </div>
                  <p className="text-sm font-medium text-studio-ink leading-relaxed">
                    &ldquo;{candidate.hookText}&rdquo;
                  </p>
                  <p className="text-xs text-studio-muted">
                    {candidate.rationale}
                  </p>
                </button>
              );
            })}
          </div>

          {/* Collapsed Edit Script (Optional) Disclosure */}
          <details
            data-testid="edit-script-disclosure"
            className="studio-subcard p-4 group"
          >
            <summary className="flex items-center justify-between cursor-pointer list-none text-xs font-semibold text-studio-ink">
              <span>Edit Script (Optional)</span>
              <ChevronDown
                className="h-4 w-4 text-studio-muted transition-transform group-open:rotate-180"
                aria-hidden="true"
              />
            </summary>
            <p className="text-xs text-studio-muted mt-1.5 mb-3">
              Want to tweak what the narrator says? Edit any scene below before
              creating your video.
            </p>
            <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
              {beats.map((beat, idx) => (
                <div
                  key={beat.beatId}
                  className="rounded-xl border border-studio-border bg-studio-panel p-3 space-y-2"
                >
                  <div className="flex items-center justify-between text-xs">
                    <span className="font-semibold text-studio-ink">
                      {beat.beatId}
                    </span>
                    <span className="text-[11px] text-studio-muted capitalize">
                      {beat.speakerId}
                    </span>
                  </div>
                  <textarea
                    aria-label={`Script lines for ${beat.beatId}`}
                    rows={3}
                    value={beat.narration}
                    onChange={(e) => {
                      const nextVal = e.target.value;
                      setScriptEdited(true);
                      setBeats((prev) =>
                        prev.map((row, rowIdx) =>
                          rowIdx === idx ? { ...row, narration: nextVal } : row,
                        ),
                      );
                    }}
                    className="studio-input text-xs py-2"
                  />
                </div>
              ))}
            </div>
          </details>
        </section>
      )}

      {/* STEP 4: Generate & Watch Progress */}
      {step === 4 && (
        <section
          aria-labelledby="wizard-step-4-heading"
          data-testid="wizard-step-4"
          className="studio-card p-6 space-y-6"
        >
          <div className="space-y-1">
            <span className="text-xs font-semibold text-studio-accent-text">
              Step 4 of 4
            </span>
            <h2
              id="wizard-step-4-heading"
              className="text-lg font-semibold text-studio-ink"
            >
              Create Video &amp; Watch Progress
            </h2>
            <p className="text-xs text-studio-muted">
              Review your choices below, then click Create Video to start
              writing, voicing, and rendering at 60fps.
            </p>
          </div>

          {/* Clean Choice Summary */}
          <div className="studio-subcard p-4 grid grid-cols-1 sm:grid-cols-4 gap-3 text-xs">
            <div>
              <span className="text-studio-muted block">Topic</span>
              <span className="font-semibold text-studio-ink">
                {effectiveTitle}
              </span>
            </div>
            <div>
              <span className="text-studio-muted block">Studio Style</span>
              <span className="font-semibold text-studio-ink">
                {formatStudioStyleLabel(recipe.studioStyle) ?? "Auto-Mix Studio"}
              </span>
            </div>
            <div>
              <span className="text-studio-muted block">Length &amp; Mode</span>
              <span className="font-semibold text-studio-ink">
                {recipe.targetFormat === "mini_film_16x9" ||
                recipe.targetFormat === "long_16x9"
                  ? "Mini-Film (16:9)"
                  : "Short / Reel (9:16)"}{" "}
                ·{" "}
                {recipe.productionMode === "preview_first"
                  ? "Preview First"
                  : "Full Autopilot"}
              </span>
            </div>
            <div>
              <span className="text-studio-muted block">AI Mode</span>
              <span className="font-semibold text-studio-safe-text">
                {allowCloudAi && recipe.tierMode === "pro_monetized"
                  ? "Cloud AI Mode"
                  : "Free Local AI ($0)"}
              </span>
            </div>
          </div>

          {inGpuBlackout && (
            <div className="rounded-xl border border-studio-accent/35 bg-studio-accent/10 p-3.5 text-xs text-studio-ink flex items-center gap-2.5">
              <AlertTriangle
                className="h-4 w-4 text-studio-accent-text shrink-0"
                aria-hidden="true"
              />
              <span>
                Quiet GPU hours are active right now (01:00–05:00 IST). Your
                video will queue safely and render automatically right afterward.
              </span>
            </div>
          )}

          {/* Big Create Video CTA */}
          <div className="flex flex-wrap items-center gap-3">
            <button
              type="button"
              disabled={isBusy || isGenerating}
              data-testid="btn-launch-generation"
              onClick={handleCreateVideo}
              className="studio-btn-primary px-6 py-3 text-sm"
            >
              {isBusy || isGenerating ? (
                <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
              ) : (
                <Play className="h-4 w-4" aria-hidden="true" />
              )}
              <span>
                {isGenerating
                  ? "Creating Your Video..."
                  : isBusy
                    ? "Starting..."
                    : "Create Video"}
              </span>
            </button>
            <span className="text-xs text-studio-muted">
              Nothing is published automatically — you always watch and approve
              first.
            </span>
          </div>

          {/* Live 6-Stage Plain-English Progress Tracker */}
          {activeJob && activeProgress && (
            <div
              data-testid="live-job-progress"
              aria-live="polite"
              className="studio-subcard border-studio-accent/40 p-5 space-y-4"
            >
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="flex items-start gap-3 min-w-0">
                  {isGenerating ? (
                    <div className="h-9 w-9 rounded-xl bg-studio-accent/15 border border-studio-accent/35 flex items-center justify-center text-studio-accent-text shrink-0">
                      <Loader2
                        className="h-4 w-4 animate-spin"
                        aria-hidden="true"
                      />
                    </div>
                  ) : activeJob.status === "review_ready" ? (
                    <div className="h-9 w-9 rounded-xl bg-studio-safe-bg/15 border border-studio-safe-border/35 flex items-center justify-center text-studio-safe-text shrink-0">
                      <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
                    </div>
                  ) : isAwaitingCinemaApproval ? (
                    <div className="h-9 w-9 rounded-xl bg-studio-accent/15 border border-studio-accent/35 flex items-center justify-center text-studio-accent-text shrink-0">
                      <Clapperboard className="h-4 w-4" aria-hidden="true" />
                    </div>
                  ) : (
                    <div className="h-9 w-9 rounded-xl bg-studio-danger-bg/15 border border-studio-danger-border/35 flex items-center justify-center text-studio-danger-text shrink-0">
                      <AlertTriangle className="h-4 w-4" aria-hidden="true" />
                    </div>
                  )}
                  <div className="min-w-0">
                    <h3
                      data-testid="live-job-headline"
                      className="text-sm sm:text-base font-semibold text-studio-ink"
                    >
                      {activeProgress.headline}
                    </h3>
                    <p className="text-xs text-studio-muted truncate">
                      {activeJob.conceptTitle}
                    </p>
                  </div>
                </div>

                <div className="flex items-center gap-2.5 shrink-0">
                  {isGenerating && (
                    <span
                      data-testid="live-job-elapsed"
                      className="studio-pill tabular-nums"
                    >
                      Elapsed: {formatElapsedSeconds(activeElapsedSec)}
                    </span>
                  )}

                  {activeJob.status === "review_ready" && (
                    <Link
                      href={
                        activeJob.episodeId
                          ? `/review?episode=${encodeURIComponent(activeJob.episodeId)}`
                          : "/review"
                      }
                      data-testid="btn-watch-video"
                      className="studio-btn-primary py-2 px-4 text-xs"
                    >
                      <span>Watch Video</span>
                      <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                    </Link>
                  )}
                </div>
              </div>

              {/* Visual Progress Bar (discrete Tailwind widths, zero inline styles) */}
              <div
                role="progressbar"
                aria-label="Video generation progress"
                aria-valuenow={activeProgress.percent}
                aria-valuemin={0}
                aria-valuemax={100}
                className="h-2 w-full rounded-full bg-studio-border overflow-hidden"
              >
                <div
                  className={`h-full rounded-full transition-all duration-500 ${
                    activeJob.status === "review_ready"
                      ? "bg-studio-safe-text"
                      : activeJob.status === "failed"
                        ? "bg-studio-danger-text"
                        : "bg-studio-accent"
                  } ${activeProgress.widthClass}`}
                />
              </div>

              <ol className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-2">
                {PROGRESS_STAGES.map((stage, idx) => {
                  const isComplete = idx < completedStages;
                  const isActive =
                    idx === completedStages &&
                    activeJob.status !== "review_ready" &&
                    activeJob.status !== "failed";
                  return (
                    <li
                      key={stage.id}
                      className={
                        isComplete
                          ? "rounded-xl border border-studio-safe-border/35 bg-studio-safe-bg/10 p-2.5 text-xs"
                          : isActive
                            ? "rounded-xl border border-studio-accent/45 bg-studio-accent/10 p-2.5 text-xs"
                            : "rounded-xl border border-studio-border bg-studio-panel p-2.5 text-xs text-studio-muted"
                      }
                    >
                      <div className="flex items-center gap-1.5 font-medium text-studio-ink">
                        {isComplete ? (
                          <CheckCircle2
                            className="h-3.5 w-3.5 text-studio-safe-text shrink-0"
                            aria-hidden="true"
                          />
                        ) : isActive ? (
                          <Loader2
                            className="h-3.5 w-3.5 text-studio-accent-text animate-spin shrink-0"
                            aria-hidden="true"
                          />
                        ) : (
                          <span className="h-2 w-2 rounded-full bg-studio-border shrink-0" />
                        )}
                        <span className="leading-tight">{stage.label}</span>
                      </div>
                    </li>
                  );
                })}
              </ol>

              {/* Storyboard + Studio Voice Preview & Viral Critic Card (Mode A Gate) */}
              {isAwaitingCinemaApproval && (
                <div
                  data-testid="cinema-preview-approval-card"
                  className="rounded-2xl border-2 border-studio-accent/50 bg-studio-panel p-5 space-y-5"
                >
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div className="space-y-1">
                      <h4 className="text-base font-semibold text-studio-ink">
                        Storyboard &amp; Voice Preview Ready
                      </h4>
                      <p className="text-xs text-studio-muted">
                        Check the quality score, inspect the keyframes, and
                        listen to the real studio voice before starting the full
                        3D cinema render.
                      </p>
                    </div>
                    {typeof (
                      activeJob.viralCriticScore ??
                      activeJob.viralCriticReport?.totalScore
                    ) === "number" && (
                      <span
                        data-testid="viral-quality-score-badge"
                        className="studio-pill-safe text-xs font-semibold py-1 px-3 shrink-0"
                      >
                        {Math.round(
                          activeJob.viralCriticScore ??
                            activeJob.viralCriticReport?.totalScore ??
                            85,
                        )}
                        /100 · Studio Grade
                      </span>
                    )}
                  </div>

                  {/* Viral Critic 5-Dimension Plain-English Breakdown */}
                  {activeJob.viralCriticReport && (
                    <div className="grid grid-cols-1 sm:grid-cols-5 gap-2.5 text-xs">
                      {[
                        {
                          label: "Opening Hook",
                          score: activeJob.viralCriticReport.hookShock,
                          max: 25,
                        },
                        {
                          label: "Story Tension",
                          score: activeJob.viralCriticReport.causalTension,
                          max: 25,
                        },
                        {
                          label: "Visual Motion",
                          score: activeJob.viralCriticReport.visualDensity,
                          max: 25,
                        },
                        {
                          label: "Sound & SFX",
                          score: activeJob.viralCriticReport.audioSfxCraft,
                          max: 15,
                        },
                        {
                          label: "Twist Ending",
                          score: activeJob.viralCriticReport.payoffLoop,
                          max: 10,
                        },
                      ].map((dim) => (
                        <div
                          key={dim.label}
                          className="studio-subcard p-3 space-y-1.5"
                        >
                          <div className="flex items-center justify-between text-[11px]">
                            <span className="text-studio-muted">
                              {dim.label}
                            </span>
                            <span className="font-semibold text-studio-ink tabular-nums">
                              {dim.score}/{dim.max}
                            </span>
                          </div>
                          <div className="h-1.5 w-full rounded-full bg-studio-border overflow-hidden">
                            <div
                              className={`h-full rounded-full bg-studio-safe-text ${criticBarWidth(
                                dim.score,
                                dim.max,
                              )}`}
                            />
                          </div>
                        </div>
                      ))}
                    </div>
                  )}

                  {/* Preview Voice Audio Player + Storyboard Keyframes */}
                  {activeJob.episodeId && activeJob.previewReady && (
                    <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-start">
                      <div className="lg:col-span-5 studio-subcard p-4 space-y-2.5">
                        <div className="flex items-center gap-2 text-xs font-semibold text-studio-ink">
                          <Volume2
                            className="h-4 w-4 text-studio-accent-text"
                            aria-hidden="true"
                          />
                          <span>Studio Voice Preview</span>
                        </div>
                        <p className="text-xs text-studio-muted">
                          Listen to the real local voice narration before
                          committing 3D render time.
                        </p>
                        <audio
                          controls
                          preload="metadata"
                          data-testid="preview-voice-audio"
                          src={`/api/media/${encodeURIComponent(activeJob.episodeId)}/preview_voice`}
                          className="w-full"
                        />
                      </div>

                      <div className="lg:col-span-7 studio-subcard p-4 space-y-2">
                        <span className="text-xs font-semibold text-studio-ink block">
                          Storyboard Keyframes
                        </span>
                        <img
                          data-testid="storyboard-grid-image"
                          src={`/api/media/${encodeURIComponent(activeJob.episodeId)}/storyboard_grid`}
                          alt={`Storyboard preview frames for ${activeJob.conceptTitle}`}
                          className="w-full rounded-xl border border-studio-border bg-black"
                        />
                      </div>
                    </div>
                  )}

                  <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
                    <span className="text-xs text-studio-muted">
                      Approving unlocks full Blender 3D animation, sound mixing,
                      and 60fps cinema rendering on jarvis.
                    </span>
                    <button
                      type="button"
                      disabled={isBusy}
                      data-testid="btn-approve-cinema"
                      onClick={handleApproveCinemaRender}
                      className="studio-btn-primary px-5 py-2.5 text-xs"
                    >
                      {isBusy ? (
                        <Loader2
                          className="h-4 w-4 animate-spin"
                          aria-hidden="true"
                        />
                      ) : (
                        <Clapperboard className="h-4 w-4" aria-hidden="true" />
                      )}
                      <span>Approve &amp; Render Full Cinema Video</span>
                    </button>
                  </div>
                </div>
              )}
            </div>
          )}

          {/* Recent Runs List */}
          {recentJobs.length > 0 && (
            <div className="space-y-2.5 pt-2 border-t border-studio-border">
              <h3 className="text-xs font-semibold text-studio-muted">
                Recent Runs
              </h3>
              <div className="space-y-2">
                {recentJobs.slice(0, 4).map((job) => (
                  <div
                    key={job.jobId}
                    className="studio-subcard px-4 py-3 flex flex-wrap items-center justify-between gap-2 text-xs"
                  >
                    <span className="font-medium text-studio-ink">
                      {job.conceptTitle}
                    </span>
                    <div className="flex items-center gap-2">
                      <span
                        className={
                          job.status === "review_ready"
                            ? "studio-pill-safe"
                            : job.status === "failed"
                              ? "studio-pill-danger"
                              : job.status === "awaiting_cinema_approval"
                                ? "studio-pill-accent"
                                : job.status === "awaiting_hook_pick" ||
                                    job.status === "cancelled"
                                  ? "studio-pill"
                                  : "studio-pill-accent"
                        }
                      >
                        {job.status === "review_ready"
                          ? "Ready to Watch"
                          : job.status === "failed"
                            ? "Needs Attention"
                            : job.status === "awaiting_cinema_approval"
                              ? "Preview Ready — Check & Approve"
                              : job.status === "awaiting_hook_pick"
                                ? "Pick Opening Hook"
                                : job.status === "cancelled"
                                  ? "Cancelled"
                                  : "Generating"}
                      </span>
                      {job.status === "review_ready" && (
                        <Link
                          href={
                            job.episodeId
                              ? `/review?episode=${encodeURIComponent(job.episodeId)}`
                              : "/review"
                          }
                          className="font-semibold text-studio-accent-text hover:underline"
                        >
                          Watch Video
                        </Link>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </section>
      )}

      {/* Notices */}
      {statusNotice && (
        <div className="rounded-xl border border-studio-safe-border/35 bg-studio-safe-bg/10 p-3.5 text-xs text-studio-safe-text flex items-center gap-2">
          <CheckCircle2 className="h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{statusNotice}</span>
        </div>
      )}
      {errorNotice && (
        <div
          role="alert"
          className="rounded-xl border border-studio-danger-border/35 bg-studio-danger-bg/10 p-3.5 text-xs text-studio-danger-text flex items-center gap-2"
        >
          <AlertTriangle className="h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{errorNotice}</span>
        </div>
      )}

      {/* Back / Next Footer Controls */}
      <div className="flex items-center justify-between gap-3">
        <button
          type="button"
          disabled={step === 1}
          data-testid="wizard-btn-back"
          onClick={handleBackStep}
          className="studio-btn-secondary"
        >
          <ArrowLeft className="h-4 w-4" aria-hidden="true" />
          <span>Back</span>
        </button>

        {step < 4 ? (
          <button
            type="button"
            data-testid="wizard-btn-next"
            onClick={handleNextStep}
            className="studio-btn-primary"
          >
            <span>Next Step</span>
            <ArrowRight className="h-4 w-4" aria-hidden="true" />
          </button>
        ) : (
          <Link href="/review" className="studio-btn-secondary">
            <span>Go to Videos</span>
            <ArrowRight className="h-4 w-4" aria-hidden="true" />
          </Link>
        )}
      </div>
    </div>
  );
}
