"use client";

import Link from "next/link";
import { useState } from "react";
import {
  AlertTriangle,
  ArrowRight,
  BookOpen,
  CheckCircle2,
  Cpu,
  Flame,
  Layers,
  Lock,
  Play,
  Radio,
  Sparkles,
  Wand2,
} from "lucide-react";
import type {
  ChannelProfileId,
  ConceptCard,
  ConceptSourceKind,
  EditableStoryBeatDraft,
  GenerationJobSummary,
  GenerationRecipe,
  HookCandidateOption,
} from "@/lib/bff/studio-data";

interface ConceptStudioProps {
  initialConcepts: ConceptCard[];
  initialJobs: GenerationJobSummary[];
  allowCloudAi: boolean;
  inGpuBlackout: boolean;
}

const SOURCE_TABS: {
  id: ConceptSourceKind;
  label: string;
  icon: typeof Flame;
}[] = [
  { id: "cluster", label: "Trending Clusters", icon: Flame },
  { id: "techradar_vault", label: "TechRadar Vault", icon: BookOpen },
  { id: "lore_bible", label: "Sci-Fi Lore", icon: Sparkles },
  { id: "custom_prompt", label: "Custom Prompt & URL", icon: Wand2 },
];

const PIPELINE_STAGES: { id: string; label: string }[] = [
  { id: "script_compile", label: "5-Pass Script" },
  { id: "voice_align", label: "Voice + Align" },
  { id: "art_depth", label: "Art + 2.5D" },
  { id: "music", label: "Music + Foley" },
  { id: "render_60fps", label: "60fps Render" },
  { id: "qa_vlm", label: "QA + VLM" },
  { id: "review_ready", label: "Review Ready" },
];

function buildDefaultHookCandidates(title: string): HookCandidateOption[] {
  return [
    {
      index: 0,
      archetype: "contrarian_stat",
      hookText: `90% of AI video pipelines leak secrets or crawl on CPU — ${title} flips that rule in 45 seconds.`,
      judgeScore: 9.2,
      rationale: "Sharp numeric tension + immediate concrete stakes inside 1.5s.",
    },
    {
      index: 1,
      archetype: "mystery_reveal",
      hookText: `There is one hidden architectural line behind ${title} that most engineers overlook.`,
      judgeScore: 8.8,
      rationale: "Strong curiosity gap suited for Shorts retention.",
    },
    {
      index: 2,
      archetype: "before_after_benchmark",
      hookText: `Before this switch, renders stuttered at 24fps. Watch what changed with ${title}.`,
      judgeScore: 8.5,
      rationale: "Clear contrast framing ideal for Archify morphs.",
    },
    {
      index: 3,
      archetype: "direct_challenge",
      hookText: `Stop running untrusted scripts on host networks — here is how ${title} isolates every byte.`,
      judgeScore: 8.3,
      rationale: "Imperative opener with punchy cadence.",
    },
    {
      index: 4,
      archetype: "visual_paradox",
      hookText: `How does a 6 GB laptop outperform a noisy cloud cluster on ${title}?`,
      judgeScore: 8.6,
      rationale: "Hardware paradox drives high rewatch & save rates.",
    },
  ];
}

function buildDefaultBeats(title: string): EditableStoryBeatDraft[] {
  return [
    {
      beatId: "b0_hook",
      narration: `Every second counts in ${title}: zero filler, instant visual proof on frame zero.`,
      speakerId: "narrator",
      visualGrammar: "parallax_25d",
      registryBlockId: "frame-glitch-title",
      sfxCueType: "low_hit",
    },
    {
      beatId: "b1_mechanism",
      narration:
        "Wait — why not let the renderer call the internet directly? Because one poisoned SVG would escape the sandbox.",
      speakerId: "challenger",
      visualGrammar: "archify_choreography",
      registryBlockId: "frame-data-chart-nyt",
      sfxCueType: "whoosh",
    },
    {
      beatId: "b2_payoff",
      narration:
        "Locking network_mode to none and sealing every export with SHA-256 turns a laptop into a studio.",
      speakerId: "narrator",
      visualGrammar: "hyperframes_kinetic",
      registryBlockId: "frame-macos-notification",
      sfxCueType: "riser",
    },
  ];
}

export function ConceptStudio({
  initialConcepts,
  initialJobs,
  allowCloudAi,
  inGpuBlackout,
}: ConceptStudioProps) {
  const [activeTab, setActiveTab] = useState<ConceptSourceKind>("cluster");
  const [concepts, setConcepts] = useState<ConceptCard[]>(initialConcepts);
  const [selectedConceptId, setSelectedConceptId] = useState<string>(
    initialConcepts[0]?.conceptId ?? "",
  );
  const [customTitle, setCustomTitle] = useState<string>("");
  const [customNotes, setCustomNotes] = useState<string>("");
  const [customUrls, setCustomUrls] = useState<string>("");

  const [recipe, setRecipe] = useState<GenerationRecipe>({
    channelProfileId:
      initialConcepts[0]?.channelProfileId ?? "tech_ai_explainers",
    targetFormat: "short_9x16",
    styleKit: "cobalt-studio",
    voiceCast: "multi_speaker_cast",
    tierMode: "free_local",
    seamlessLoop: true,
  });

  const [hookCandidates, setHookCandidates] = useState<HookCandidateOption[]>(
    () => buildDefaultHookCandidates(initialConcepts[0]?.title ?? "this episode"),
  );
  const [selectedHookIdx, setSelectedHookIdx] = useState<number>(0);
  const [beats, setBeats] = useState<EditableStoryBeatDraft[]>(() =>
    buildDefaultBeats(initialConcepts[0]?.title ?? "this episode"),
  );
  const [jobs, setJobs] = useState<GenerationJobSummary[]>(initialJobs);
  const [isBusy, setIsBusy] = useState<boolean>(false);
  const [statusNotice, setStatusNotice] = useState<string | null>(null);
  const [errorNotice, setErrorNotice] = useState<string | null>(null);

  const filteredConcepts = concepts.filter((c) => c.sourceKind === activeTab);
  const activeConcept =
    concepts.find((c) => c.conceptId === selectedConceptId) ??
    filteredConcepts[0] ??
    null;

  const effectiveTitle =
    activeTab === "custom_prompt"
      ? customTitle.trim() || "Custom Studio Concept"
      : activeConcept?.title ?? "Untitled Concept";

  function handleSelectConcept(card: ConceptCard) {
    setSelectedConceptId(card.conceptId);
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
    setHookCandidates(buildDefaultHookCandidates(card.title));
    setSelectedHookIdx(0);
    setBeats(buildDefaultBeats(card.title));
    setStatusNotice(null);
    setErrorNotice(null);
  }

  async function handleSubmitCustomConcept() {
    if (customTitle.trim().length < 4) {
      setErrorNotice("Enter a concept title of at least 4 characters.");
      return;
    }
    setIsBusy(true);
    setErrorNotice(null);
    setStatusNotice(null);
    const urls = customUrls
      .split(/\s+/)
      .map((u) => u.trim())
      .filter((u) => u.length > 0);
    try {
      const res = await fetch("/api/v1/concepts/custom", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          channel_profile_id: recipe.channelProfileId,
          title: customTitle.trim(),
          notes: customNotes.trim(),
          source_urls: urls,
        }),
      });
      const data = (await res.json()) as {
        concept_id?: string;
        detail?: string;
      };
      if (!res.ok) {
        setErrorNotice(
          data.detail ?? `Custom concept submission failed (HTTP ${res.status}).`,
        );
        return;
      }
      const created: ConceptCard = {
        conceptId: data.concept_id ?? `custom-${Date.now()}`,
        sourceKind: "custom_prompt",
        channelProfileId: recipe.channelProfileId,
        title: customTitle.trim(),
        summary:
          customNotes.trim() ||
          "Queued for vi-fetcher -> vi-squid -> vi-intake-parser verification.",
        sourceCount: Math.max(1, urls.length),
        freshnessLabel: "Queued Intake",
        predictedReward: 0.85,
        sourceUrls: urls,
        tags: ["custom", "intake-queued"],
      };
      setConcepts((prev) => [created, ...prev]);
      setSelectedConceptId(created.conceptId);
      setHookCandidates(buildDefaultHookCandidates(created.title));
      setBeats(buildDefaultBeats(created.title));
      setStatusNotice(
        "Custom concept queued cleanly. URLs are never fetched by vi-web or vi-api (VSEC-06).",
      );
    } catch {
      setErrorNotice("Could not reach vi-api to register custom concept.");
    } finally {
      setIsBusy(false);
    }
  }

  async function handleGenerateHookTournament() {
    setIsBusy(true);
    setErrorNotice(null);
    setStatusNotice(null);
    try {
      const res = await fetch("/api/v1/jobs/preview-hooks", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          channel_profile_id: recipe.channelProfileId,
          source_kind: activeTab,
          concept_title: effectiveTitle,
          recipe,
        }),
      });
      const data = (await res.json()) as {
        hook_candidates?: {
          index: number;
          archetype: string;
          hook_text: string;
          judge_score: number;
          rationale: string;
        }[];
        detail?: string;
      };
      if (res.ok && Array.isArray(data.hook_candidates) && data.hook_candidates.length > 0) {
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
        setStatusNotice(
          "Best-of-5 cross-family hook tournament refreshed from vi-api.",
        );
      } else {
        setHookCandidates(buildDefaultHookCandidates(effectiveTitle));
        setSelectedHookIdx(0);
        setStatusNotice(
          data.detail ??
            "Loaded local Best-of-5 hook tournament preview (ready to pick).",
        );
      }
    } catch {
      setHookCandidates(buildDefaultHookCandidates(effectiveTitle));
      setSelectedHookIdx(0);
      setStatusNotice(
        "Loaded offline Best-of-5 hook tournament candidates.",
      );
    } finally {
      setIsBusy(false);
    }
  }

  async function handleLaunchGenerationJob() {
    setIsBusy(true);
    setErrorNotice(null);
    setStatusNotice(null);
    const rejectedIndices = hookCandidates
      .filter((h) => h.index !== selectedHookIdx)
      .map((h) => h.index);
    try {
      const res = await fetch("/api/v1/jobs/generate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          channel_profile_id: recipe.channelProfileId,
          source_kind: activeTab,
          concept_title: effectiveTitle,
          concept_payload: {
            concept_id: activeConcept?.conceptId ?? "custom",
            source_urls:
              activeTab === "custom_prompt"
                ? customUrls
                    .split(/\s+/)
                    .map((u) => u.trim())
                    .filter(Boolean)
                : activeConcept?.sourceUrls ?? [],
          },
          recipe,
          hook_candidates: hookCandidates.map((h) => ({
            index: h.index,
            archetype: h.archetype,
            hook_text: h.hookText,
            judge_score: h.judgeScore,
            rationale: h.rationale,
          })),
          selected_hook_idx: selectedHookIdx,
          owner_overrides: {
            beats,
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
        detail?: string;
      };
      if (!res.ok || !data.job_id) {
        setErrorNotice(
          data.detail ?? `Could not launch generation job (HTTP ${res.status}).`,
        );
        return;
      }

      const newJob: GenerationJobSummary = {
        jobId: data.job_id,
        episodeId: data.episode_id ?? null,
        channelProfileId: recipe.channelProfileId,
        sourceKind: activeTab,
        conceptTitle: effectiveTitle,
        status: data.status ?? "queued",
        currentStage: data.current_stage ?? "script_compile",
        selectedHookIdx,
        createdAtIso: data.created_at ?? new Date().toISOString(),
      };
      setJobs((prev) => [newJob, ...prev]);
      setStatusNotice(
        `Queued ${newJob.jobId} (logged ${rejectedIndices.length} implicit pairwise hook preferences for RL).`,
      );
    } catch {
      setErrorNotice("Network error queueing generation job to vi-api.");
    } finally {
      setIsBusy(false);
    }
  }

  return (
    <div className="space-y-8" data-testid="concept-studio-workbench">
      {/* Step 1: 4-Tab Concept Discovery */}
      <section aria-labelledby="step1-heading" className="studio-card p-6 space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <span className="text-xs font-medium text-amber-400">Step 1 of 4</span>
            <h2 id="step1-heading" className="text-base font-semibold text-zinc-100">
              Discover or Enter a Concept
            </h2>
          </div>
          <div
            role="tablist"
            aria-label="Concept discovery sources"
            className="inline-flex flex-wrap items-center gap-1 rounded-xl bg-studio-bg p-1 border border-white/[0.08]"
          >
            {SOURCE_TABS.map((tab) => {
              const Icon = tab.icon;
              const isSelected = tab.id === activeTab;
              return (
                <button
                  key={tab.id}
                  type="button"
                  role="tab"
                  aria-selected={isSelected}
                  onClick={() => setActiveTab(tab.id)}
                  className={
                    isSelected
                      ? "inline-flex items-center gap-1.5 rounded-lg bg-white/[0.1] px-3 py-1.5 text-xs font-medium text-zinc-50"
                      : "inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium text-zinc-400 hover:text-zinc-200"
                  }
                >
                  <Icon className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>{tab.label}</span>
                </button>
              );
            })}
          </div>
        </div>

        {activeTab === "custom_prompt" ? (
          <div className="studio-subcard p-4 space-y-4">
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <label className="block space-y-1.5 text-xs">
                <span className="text-zinc-300 font-medium">Concept Title / Thesis</span>
                <input
                  type="text"
                  value={customTitle}
                  onChange={(e) => setCustomTitle(e.target.value)}
                  placeholder="e.g., How PostgreSQL pgvector HNSW Indexes Scale on 16 GB RAM"
                  className="w-full rounded-xl border border-white/[0.1] bg-studio-bg px-3 py-2 text-xs text-zinc-100 placeholder:text-zinc-500 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-400"
                />
              </label>
              <label className="block space-y-1.5 text-xs">
                <span className="text-zinc-300 font-medium">
                  Primary Source URLs (optional · verified by vi-fetcher + Squid)
                </span>
                <input
                  type="text"
                  value={customUrls}
                  onChange={(e) => setCustomUrls(e.target.value)}
                  placeholder="https://arxiv.org/abs/... https://github.com/..."
                  className="w-full rounded-xl border border-white/[0.1] bg-studio-bg px-3 py-2 text-xs text-zinc-100 placeholder:text-zinc-500 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-400"
                />
              </label>
            </div>
            <label className="block space-y-1.5 text-xs">
              <span className="text-zinc-300 font-medium">Editorial Angle / Notes</span>
              <textarea
                rows={2}
                value={customNotes}
                onChange={(e) => setCustomNotes(e.target.value)}
                placeholder="Key technical claim, visual metaphor, or target audience takeaway..."
                className="w-full rounded-xl border border-white/[0.1] bg-studio-bg px-3 py-2 text-xs text-zinc-100 placeholder:text-zinc-500 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-400"
              />
            </label>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="text-[11px] text-zinc-400">
                VSEC-06: vi-web and vi-api never fetch URLs directly — dispatched through vi-squid &amp; vi-intake-parser.
              </span>
              <button
                type="button"
                disabled={isBusy}
                onClick={handleSubmitCustomConcept}
                className="rounded-xl bg-amber-500 px-3.5 py-2 text-xs font-semibold text-zinc-950 hover:bg-amber-400 disabled:opacity-50"
              >
                Queue Custom Concept
              </button>
            </div>
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3.5">
            {filteredConcepts.map((card) => {
              const isSelected = card.conceptId === activeConcept?.conceptId;
              return (
                <button
                  key={card.conceptId}
                  type="button"
                  onClick={() => handleSelectConcept(card)}
                  className={
                    isSelected
                      ? "text-left rounded-2xl border border-amber-400/50 bg-studio-elevated p-4 ring-1 ring-amber-400/20 space-y-2.5 transition-all"
                      : "text-left rounded-2xl border border-white/[0.07] bg-studio-elevated/50 p-4 hover:border-white/[0.15] space-y-2.5 transition-all"
                  }
                >
                  <div className="flex items-center justify-between gap-2 text-[11px]">
                    <span className="font-mono text-amber-300">
                      E[R] {(card.predictedReward * 100).toFixed(0)}%
                    </span>
                    <span className="text-zinc-400">
                      {card.sourceCount} src · {card.freshnessLabel}
                    </span>
                  </div>
                  <p className="text-sm font-semibold text-zinc-100 leading-snug">
                    {card.title}
                  </p>
                  <p className="text-xs text-zinc-400 line-clamp-2 leading-relaxed">
                    {card.summary}
                  </p>
                  <div className="flex flex-wrap gap-1.5 pt-1">
                    {card.tags.map((tag) => (
                      <span
                        key={tag}
                        className="rounded-md bg-white/[0.05] px-2 py-0.5 font-mono text-[10px] text-zinc-300"
                      >
                        #{tag}
                      </span>
                    ))}
                  </div>
                </button>
              );
            })}
          </div>
        )}
      </section>

      {/* Step 2: Production Recipe */}
      <section aria-labelledby="step2-heading" className="studio-card p-6 space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <span className="text-xs font-medium text-amber-400">Step 2 of 4</span>
            <h2 id="step2-heading" className="text-base font-semibold text-zinc-100">
              Configure Production Recipe
            </h2>
          </div>
          <span className="studio-pill">
            <Layers className="h-3 w-3 text-amber-400" aria-hidden="true" />
            Rotation Ledger Cooldown Enforced
          </span>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3.5 text-xs">
          <label className="studio-subcard p-3 space-y-1.5 block">
            <span className="text-zinc-400 font-medium block">Channel Profile</span>
            <select
              value={recipe.channelProfileId}
              onChange={(e) =>
                setRecipe((prev) => ({
                  ...prev,
                  channelProfileId: e.target.value as ChannelProfileId,
                }))
              }
              className="w-full rounded-lg border border-white/[0.1] bg-studio-bg px-2.5 py-1.5 text-xs text-zinc-100"
            >
              <option value="tech_ai_explainers">Tech &amp; AI Explainers</option>
              <option value="history_psych_stories">History &amp; Psych Stories</option>
              <option value="scifi_original_shorts">Sci-Fi Original Shorts</option>
            </select>
          </label>

          <label className="studio-subcard p-3 space-y-1.5 block">
            <span className="text-zinc-400 font-medium block">Target Format</span>
            <select
              value={recipe.targetFormat}
              onChange={(e) =>
                setRecipe((prev) => ({
                  ...prev,
                  targetFormat: e.target.value as GenerationRecipe["targetFormat"],
                }))
              }
              className="w-full rounded-lg border border-white/[0.1] bg-studio-bg px-2.5 py-1.5 text-xs text-zinc-100"
            >
              <option value="short_9x16">9:16 Short / Reel (60fps)</option>
              <option value="long_16x9">16:9 Long-Form (6–12m)</option>
              <option value="long_plus_3_shorts">16:9 + 3 Derived Shorts</option>
            </select>
          </label>

          <label className="studio-subcard p-3 space-y-1.5 block">
            <span className="text-zinc-400 font-medium block">Style DNA / LUT</span>
            <select
              value={recipe.styleKit}
              onChange={(e) =>
                setRecipe((prev) => ({
                  ...prev,
                  styleKit: e.target.value as GenerationRecipe["styleKit"],
                }))
              }
              className="w-full rounded-lg border border-white/[0.1] bg-studio-bg px-2.5 py-1.5 text-xs text-zinc-100"
            >
              <option value="cobalt-studio">Cobalt Studio</option>
              <option value="warm-archival">Warm Archival</option>
              <option value="amber-cinema">Amber Cinema</option>
              <option value="neutral-studio">Neutral Studio</option>
            </select>
          </label>

          <label className="studio-subcard p-3 space-y-1.5 block">
            <span className="text-zinc-400 font-medium block">Voice Cast (U14)</span>
            <select
              value={recipe.voiceCast}
              onChange={(e) =>
                setRecipe((prev) => ({
                  ...prev,
                  voiceCast: e.target.value as GenerationRecipe["voiceCast"],
                }))
              }
              className="w-full rounded-lg border border-white/[0.1] bg-studio-bg px-2.5 py-1.5 text-xs text-zinc-100"
            >
              <option value="multi_speaker_cast">Multi-Speaker Cast (Apache 2.0)</option>
              <option value="blended_solo_narrator">Blended Solo Narrator</option>
            </select>
          </label>

          <div className="studio-subcard p-3 space-y-1.5">
            <span className="text-zinc-400 font-medium block">Compute Tier (VSEC-28)</span>
            <button
              type="button"
              disabled={!allowCloudAi}
              onClick={() =>
                setRecipe((prev) => ({
                  ...prev,
                  tierMode:
                    prev.tierMode === "free_local"
                      ? "pro_monetized"
                      : "free_local",
                }))
              }
              className="w-full inline-flex items-center justify-between rounded-lg border border-white/[0.1] bg-studio-bg px-2.5 py-1.5 text-xs text-zinc-200 disabled:opacity-65"
            >
              <span>
                {recipe.tierMode === "pro_monetized" && allowCloudAi
                  ? "Tier 2 · Cloud Hero"
                  : "Tier 1 · Local ($0)"}
              </span>
              {!allowCloudAi && (
                <Lock className="h-3 w-3 text-emerald-400" aria-label="Locked to Tier 1" />
              )}
            </button>
          </div>
        </div>
      </section>

      {/* Step 3: Best-of-5 Hook Tournament Picker & Editable Beat Storyboard */}
      <section aria-labelledby="step3-heading" className="studio-card p-6 space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <span className="text-xs font-medium text-amber-400">Step 3 of 4</span>
            <h2 id="step3-heading" className="text-base font-semibold text-zinc-100">
              Best-of-5 Hook Picker &amp; Editable Storyboard
            </h2>
            <p className="text-xs text-zinc-400 mt-0.5">
              Selecting 1 hook automatically logs 4 implicit pairwise preferences into vi.human_preferences for RL.
            </p>
          </div>
          <button
            type="button"
            disabled={isBusy}
            onClick={handleGenerateHookTournament}
            className="inline-flex items-center gap-1.5 rounded-xl border border-white/[0.1] bg-studio-elevated px-3.5 py-2 text-xs font-medium text-zinc-100 hover:bg-studio-hover disabled:opacity-50"
          >
            <Sparkles className="h-3.5 w-3.5 text-amber-400" aria-hidden="true" />
            <span>Run Pass 1+2 Hook Tournament</span>
          </button>
        </div>

        {/* 5 Hook Candidates */}
        <div className="grid grid-cols-1 md:grid-cols-5 gap-3">
          {hookCandidates.map((candidate) => {
            const isPicked = candidate.index === selectedHookIdx;
            return (
              <button
                key={candidate.index}
                type="button"
                aria-pressed={isPicked}
                data-testid={`hook-candidate-${candidate.index}`}
                onClick={() => setSelectedHookIdx(candidate.index)}
                className={
                  isPicked
                    ? "text-left rounded-2xl border border-amber-400/55 bg-amber-500/[0.08] p-3.5 space-y-2 transition-all"
                    : "text-left rounded-2xl border border-white/[0.07] bg-studio-elevated/60 p-3.5 hover:border-white/[0.15] space-y-2 transition-all"
                }
              >
                <div className="flex items-center justify-between text-[11px]">
                  <span className="font-mono text-amber-300">
                    #{candidate.index + 1} · {candidate.judgeScore.toFixed(1)}/10
                  </span>
                  {isPicked && (
                    <CheckCircle2 className="h-3.5 w-3.5 text-amber-400" aria-hidden="true" />
                  )}
                </div>
                <div className="text-[10px] font-mono uppercase tracking-wider text-zinc-400">
                  {candidate.archetype.replace(/_/g, " ")}
                </div>
                <p className="text-xs text-zinc-100 leading-relaxed">
                  {candidate.hookText}
                </p>
                <p className="text-[11px] text-zinc-400 border-t border-white/[0.06] pt-2">
                  {candidate.rationale}
                </p>
              </button>
            );
          })}
        </div>

        {/* Editable Beat Storyboard */}
        <div className="space-y-2.5">
          <div className="flex items-center justify-between text-xs">
            <span className="font-medium text-zinc-200">
              Editable Story Beats ({beats.length})
            </span>
            <span className="text-zinc-400">
              Curated hyperframes-registry blocks · Audio-first 60fps timing
            </span>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
            {beats.map((beat, idx) => (
              <div key={beat.beatId} className="studio-subcard p-3.5 space-y-2.5">
                <div className="flex items-center justify-between text-[11px] font-mono">
                  <span className="text-amber-300">{beat.beatId}</span>
                  <span className="text-zinc-400">
                    {beat.speakerId} · {beat.sfxCueType}
                  </span>
                </div>
                <textarea
                  aria-label={`Narration for ${beat.beatId}`}
                  rows={3}
                  value={beat.narration}
                  onChange={(e) => {
                    const nextVal = e.target.value;
                    setBeats((prev) =>
                      prev.map((row, rowIdx) =>
                        rowIdx === idx ? { ...row, narration: nextVal } : row,
                      ),
                    );
                  }}
                  className="w-full rounded-lg border border-white/[0.08] bg-studio-bg px-2.5 py-2 text-xs text-zinc-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-400"
                />
                <div className="flex items-center justify-between text-[11px] font-mono text-zinc-400">
                  <span>{beat.visualGrammar}</span>
                  <span className="text-cyan-300">{beat.registryBlockId}</span>
                </div>
              </div>
            ))}
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3 pt-2 border-t border-white/[0.06]">
          <div className="flex items-center gap-2 text-xs text-zinc-400">
            <Cpu className="h-4 w-4 text-emerald-400" aria-hidden="true" />
            <span>
              {inGpuBlackout
                ? "TUF GPU Blackout active (01:00–05:00 IST) — job queues safely for 05:15 IST."
                : "Sequential 6 GB VRAM Handoff ready (<= 5.0 GB peak · VSEC-40 compliant)."}
            </span>
          </div>
          <button
            type="button"
            disabled={isBusy}
            data-testid="btn-launch-generation"
            onClick={handleLaunchGenerationJob}
            className="inline-flex items-center gap-2 rounded-xl bg-amber-500 px-4 py-2.5 text-xs font-semibold text-zinc-950 hover:bg-amber-400 disabled:opacity-50"
          >
            <Play className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Launch 60fps Generation Job</span>
          </button>
        </div>

        {statusNotice && (
          <div className="rounded-xl border border-emerald-400/30 bg-emerald-500/10 p-3 text-xs text-emerald-200 flex items-center gap-2">
            <CheckCircle2 className="h-4 w-4 shrink-0" aria-hidden="true" />
            <span>{statusNotice}</span>
          </div>
        )}
        {errorNotice && (
          <div
            role="alert"
            className="rounded-xl border border-rose-400/35 bg-rose-500/10 p-3 text-xs text-rose-200 flex items-center gap-2"
          >
            <AlertTriangle className="h-4 w-4 shrink-0" aria-hidden="true" />
            <span>{errorNotice}</span>
          </div>
        )}
      </section>

      {/* Step 4: Live Generation Queue & Stage Telemetry */}
      <section aria-labelledby="step4-heading" className="studio-card p-6 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <span className="text-xs font-medium text-amber-400">Step 4 of 4</span>
            <h2 id="step4-heading" className="text-base font-semibold text-zinc-100">
              Live Generation Queue &amp; Stage Checkpoints
            </h2>
          </div>
          <span className="studio-pill">
            <Radio className="h-3 w-3 text-emerald-400" aria-hidden="true" />
            vi.generation_jobs ({jobs.length})
          </span>
        </div>

        <div className="space-y-3">
          {jobs.map((job) => {
            const activeStageIdx = Math.max(
              0,
              PIPELINE_STAGES.findIndex((s) => s.id === job.currentStage),
            );
            return (
              <div key={job.jobId} className="studio-subcard p-4 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <div className="flex items-center gap-2 text-xs">
                      <span className="font-mono text-amber-300">{job.jobId}</span>
                      <span className="rounded-full bg-white/[0.07] px-2 py-0.5 text-[11px] text-zinc-200">
                        {job.status}
                      </span>
                      <span className="font-mono text-[11px] text-zinc-400">
                        {job.channelProfileId}
                      </span>
                    </div>
                    <p className="text-sm font-medium text-zinc-100 mt-1">
                      {job.conceptTitle}
                    </p>
                  </div>
                  {job.status === "review_ready" && (
                    <Link
                      href="/review"
                      className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-500/15 border border-emerald-400/35 px-3 py-1.5 text-xs font-medium text-emerald-200 hover:bg-emerald-500/25"
                    >
                      <span>Open in Review</span>
                      <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                    </Link>
                  )}
                </div>

                <div className="grid grid-cols-2 sm:grid-cols-7 gap-1.5">
                  {PIPELINE_STAGES.map((stage, sIdx) => {
                    const done = sIdx < activeStageIdx || job.status === "review_ready";
                    const current = sIdx === activeStageIdx && job.status !== "review_ready";
                    return (
                      <div
                        key={stage.id}
                        className={
                          done
                            ? "rounded-lg border border-emerald-400/30 bg-emerald-500/10 px-2 py-1.5 text-center font-mono text-[10px] text-emerald-200"
                            : current
                              ? "rounded-lg border border-amber-400/45 bg-amber-500/15 px-2 py-1.5 text-center font-mono text-[10px] text-amber-200"
                              : "rounded-lg border border-white/[0.06] bg-studio-bg px-2 py-1.5 text-center font-mono text-[10px] text-zinc-500"
                        }
                      >
                        {stage.label}
                      </div>
                    );
                  })}
                </div>
              </div>
            );
          })}
        </div>
      </section>
    </div>
  );
}
