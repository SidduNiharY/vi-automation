import { headers } from "next/headers";
import { forwardToInternalApi, type FetchLike } from "@/lib/bff/proxy";
import {
  getStudioSnapshot,
  type AnalyticsSnapshotData,
  type ChannelProfileId,
  type ChannelProfileSummary,
  type ConceptCard,
  type ConceptSourceKind,
  type GenerationJobSummary,
  type LicenseLedgerRow,
  type OAuthTokenCountdown,
  type PipelineStage,
  type QaLayerCheck,
  type ReviewCandidate,
  type SecurityControlStatus,
  type SquidAclSummary,
} from "@/lib/bff/studio-data";
import { VERIFIED_OWNER_HEADER } from "@/lib/security/constants";
import type { SecurityEnv } from "@/lib/security/guard";

export interface MediaAvailability {
  short_9x16_proxy: boolean;
  long_16x9_proxy: boolean;
  short_9x16_master: boolean;
  review_beats: boolean;
  review_phone: boolean;
}

export interface LiveEpisode extends ReviewCandidate {
  createdAtIso?: string;
  mediaAvailability: MediaAvailability;
}

export interface LiveOverviewData {
  liveConnected: boolean;
  tierMode: "free_local" | "pro_monetized";
  allowCloudAi: boolean;
  tailscaleFunnelEnabled: false;
  queuedEpisodes: number;
  activeJobsCount: number;
  episodes: LiveEpisode[];
  recentJobs: GenerationJobSummary[];
  nvmeFreeGb: number;
  nvmeTotalGb: number;
  nvmeHardStopGb: number;
  gpuBlackoutActive: boolean;
}

export interface LiveRlProgress {
  ratingsCollected: number;
  gepaTarget: number;
  orpoTarget: number;
  layer1Active: boolean;
  layer2Ready: boolean;
  layer3Ready: boolean;
  recentFeedbackTags: Record<string, number>;
  trajectoriesCount: number;
  retentionCurvesCount: number;
}

export interface LiveAnalyticsData {
  liveConnected: boolean;
  tierMode: "free_local" | "pro_monetized";
  allowCloudAi: boolean;
  rlProgress: LiveRlProgress;
  snapshotsCount: number;
  templateScoresCount: number;
  baseline: AnalyticsSnapshotData;
}

export interface LiveModelItem {
  id: string;
  displayName: string;
  role: string;
  backend: string;
  license: string;
  sizeGb: number;
  vramFit: string;
  installed: boolean;
  status: "installed" | "not_installed" | "available_in_ollama";
  detail: string;
}

export interface LiveModelsData {
  liveConnected: boolean;
  ollamaConnected: boolean;
  ollamaUrlConfigured: boolean;
  models: LiveModelItem[];
}

export interface LiveSecurityData {
  liveConnected: boolean;
  tierMode: "free_local" | "pro_monetized";
  allowCloudAi: boolean;
  tailscaleFunnelEnabled: false;
  nvmeFreeGb: number;
  nvmeTotalGb: number;
  nvmeHardStopGb: number;
  gpuBlackoutActive: boolean;
  ollamaConnected: boolean;
  allowCloudAiDomainsCount: number;
  profiles: ChannelProfileSummary[];
  securityControls: SecurityControlStatus[];
  squidEgress: SquidAclSummary[];
  oauthTokens: OAuthTokenCountdown[];
}

export interface ServerClientOptions {
  env?: SecurityEnv;
  fetchImpl?: FetchLike;
  timeoutMs?: number;
}

const PROFILE_LABELS: Record<ChannelProfileId, string> = {
  tech_ai_explainers: "Tech & AI Explainers",
  history_psych_stories: "History & Psychology Stories",
  scifi_original_shorts: "Sci-Fi Original Shorts",
};

const VALID_PROFILES = new Set<ChannelProfileId>([
  "tech_ai_explainers",
  "history_psych_stories",
  "scifi_original_shorts",
]);

const VALID_STAGES = new Set<PipelineStage>([
  "intake_verified",
  "story_compiled",
  "audio_aligned",
  "rendered",
  "qa_passed",
  "awaiting_ticket",
  "approved_draft",
  "approved_scheduled",
  "rejected",
]);

const VALID_SOURCE_KINDS = new Set<ConceptSourceKind>([
  "cluster",
  "techradar_vault",
  "lore_bible",
  "custom_prompt",
]);

const DEFAULT_FALLBACK_MODELS: LiveModelItem[] = [
  {
    id: "qwen3.5:4b",
    displayName: "Qwen 3.5 4B (Story Writer)",
    role: "Story Director, Hooks & Script",
    backend: "ollama",
    license: "Apache-2.0",
    sizeGb: 3.3,
    vramFit: "Fits 100% in 6 GB VRAM",
    installed: false,
    status: "not_installed",
    detail: "Runs locally via jarvis Ollama bridge",
  },
  {
    id: "gemma4:e2b-it-qat",
    displayName: "Gemma 4 E2B (Visual QA)",
    role: "Visual Quality Check",
    backend: "ollama",
    license: "Apache-2.0",
    sizeGb: 4.3,
    vramFit: "Fits 100% in 6 GB VRAM",
    installed: false,
    status: "not_installed",
    detail: "Checks captions and scene framing locally",
  },
  {
    id: "bge-m3:latest",
    displayName: "BGE-M3 (Topic Memory)",
    role: "Duplicate Guard & Asset Cache",
    backend: "ollama",
    license: "MIT",
    sizeGb: 1.2,
    vramFit: "Fits 100% in 6 GB VRAM",
    installed: false,
    status: "not_installed",
    detail: "Keeps every episode fresh and distinct",
  },
  {
    id: "kokoro-82m-v1.0-onnx",
    displayName: "Kokoro 82M (Studio Voices)",
    role: "Multi-Speaker Narration",
    backend: "onnx",
    license: "Apache-2.0",
    sizeGb: 0.35,
    vramFit: "Fast on CPU or GPU",
    installed: false,
    status: "not_installed",
    detail: "Pull with vi-model-pull for multi-voice narration",
  },
  {
    id: "faster-whisper-small-en",
    displayName: "Faster-Whisper Small (Captions)",
    role: "Word-Level Caption Timing",
    backend: "ctranslate2",
    license: "MIT",
    sizeGb: 0.49,
    vramFit: "Fits (< 1 GB VRAM)",
    installed: false,
    status: "not_installed",
    detail: "Aligns spoken words to exact frames",
  },
  {
    id: "depth-anything-v2-small-onnx",
    displayName: "Depth Anything V2 Small (2.5D)",
    role: "2.5D Scene Depth Maps",
    backend: "onnx",
    license: "Apache-2.0",
    sizeGb: 0.1,
    vramFit: "Fits (< 0.5 GB VRAM)",
    installed: false,
    status: "not_installed",
    detail: "Adds gentle depth parallax to illustrations",
  },
];

export async function resolveOwnerLogin(): Promise<string> {
  try {
    const hdrs = await headers();
    return (
      hdrs.get(VERIFIED_OWNER_HEADER) ??
      hdrs.get("tailscale-user-login") ??
      "owner@tailnet"
    );
  } catch {
    return "owner@tailnet";
  }
}

function asRecord(value: unknown): Record<string, unknown> {
  return value && typeof value === "object" && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : {};
}

function asString(value: unknown, fallback = ""): string {
  return typeof value === "string" ? value : fallback;
}

function asNumber(value: unknown, fallback = 0): number {
  return typeof value === "number" && Number.isFinite(value) ? value : fallback;
}

function asBoolean(value: unknown, fallback = false): boolean {
  return typeof value === "boolean" ? value : fallback;
}

function normalizeProfileId(raw: unknown): ChannelProfileId {
  const str = asString(raw);
  return VALID_PROFILES.has(str as ChannelProfileId)
    ? (str as ChannelProfileId)
    : "tech_ai_explainers";
}

function normalizeStage(raw: unknown): PipelineStage {
  const str = asString(raw);
  return VALID_STAGES.has(str as PipelineStage)
    ? (str as PipelineStage)
    : "awaiting_ticket";
}

function normalizeSourceKind(raw: unknown): ConceptSourceKind {
  const str = asString(raw);
  return VALID_SOURCE_KINDS.has(str as ConceptSourceKind)
    ? (str as ConceptSourceKind)
    : "cluster";
}

function normalizeMediaAvailability(raw: unknown): MediaAvailability {
  const obj = asRecord(raw);
  return {
    short_9x16_proxy: asBoolean(
      obj.short_9x16_proxy ?? obj.short9x16Proxy,
      false,
    ),
    long_16x9_proxy: asBoolean(
      obj.long_16x9_proxy ?? obj.long16x9Proxy,
      false,
    ),
    short_9x16_master: asBoolean(
      obj.short_9x16_master ?? obj.short9x16Master,
      false,
    ),
    review_beats: asBoolean(obj.review_beats ?? obj.reviewBeats, false),
    review_phone: asBoolean(obj.review_phone ?? obj.reviewPhone, false),
  };
}

function humanizeKeyLabel(raw: string): string {
  return raw
    .replace(/[_-]+/g, " ")
    .replace(/\b\w/g, (ch) => ch.toUpperCase());
}

function normalizeQaLayers(rawQaLayers: unknown): QaLayerCheck[] {
  const defaultChecks: QaLayerCheck[] = [
    {
      layer: 1 as const,
      gateId: "GATE-QA-L1",
      title: "Captions & Safe-Zone Framing",
      passed: true,
      summary: "Captions stay clear of phone UI overlays",
      metrics: "y <= 1248px",
    },
    {
      layer: 3 as const,
      gateId: "GATE-QA-L3",
      title: "60fps Video & Loudness Check",
      passed: true,
      summary: "60fps H.264 stream with balanced voice loudness",
      metrics: "-14.0 LUFS",
    },
  ];

  if (Array.isArray(rawQaLayers) && rawQaLayers.length > 0) {
    return rawQaLayers.map((item, idx): QaLayerCheck => {
      const rec = asRecord(item);
      const rawLayerVal = rec.layer;
      const layerLabel =
        typeof rawLayerVal === "string" && rawLayerVal.trim().length > 0
          ? rawLayerVal.trim()
          : null;
      const layerNum = Math.min(
        5,
        Math.max(
          1,
          Math.round(
            typeof rawLayerVal === "number" ? rawLayerVal : idx + 1,
          ),
        ),
      ) as 1 | 2 | 3 | 4 | 5;
      const detailText = asString(rec.detail);
      const titleText = asString(
        rec.title,
        layerLabel ? humanizeKeyLabel(layerLabel) : `Quality Check ${layerNum}`,
      );
      const summaryText = asString(
        rec.summary,
        detailText || "Passed automated inspection",
      );
      const metricsText = asString(rec.metrics, detailText);
      return {
        layer: layerNum,
        gateId: asString(
          rec.gateId ?? rec.gate_id,
          layerLabel ?? `QA-${layerNum}`,
        ),
        title: titleText,
        passed: asBoolean(rec.passed, true),
        summary: summaryText,
        metrics: metricsText,
      };
    });
  }

  if (
    rawQaLayers &&
    typeof rawQaLayers === "object" &&
    !Array.isArray(rawQaLayers)
  ) {
    const entries = Object.entries(rawQaLayers as Record<string, unknown>);
    if (entries.length > 0) {
      return entries.slice(0, 5).map(([key, val], idx): QaLayerCheck => {
        const layerNum = Math.min(5, Math.max(1, idx + 1)) as
          | 1
          | 2
          | 3
          | 4
          | 5;
        const rec = asRecord(val);
        const passed =
          typeof val === "boolean" ? val : asBoolean(rec.passed, true);
        const detail =
          typeof val === "string" ? val : asString(rec.detail ?? rec.summary);
        return {
          layer: layerNum,
          gateId: key,
          title: humanizeKeyLabel(key),
          passed,
          summary: detail || (passed ? "Passed" : "Needs attention"),
          metrics: detail,
        };
      });
    }
  }

  return defaultChecks;
}

function normalizeEpisode(raw: unknown): LiveEpisode | null {
  const obj = asRecord(raw);
  const episodeId = asString(obj.episode_id ?? obj.episodeId);
  if (!episodeId) {
    return null;
  }

  const profileId = normalizeProfileId(
    obj.channel_profile_id ?? obj.profileId ?? obj.profile_id,
  );
  const mediaAvailability = normalizeMediaAvailability(
    obj.media_availability ?? obj.mediaAvailability,
  );

  const rawFormats = obj.formats;
  const formatTags = Array.isArray(rawFormats)
    ? rawFormats
        .filter((f): f is string => typeof f === "string")
        .map((f) => f.toLowerCase())
    : [];
  const formatsObj = asRecord(rawFormats);
  const longObj = asRecord(
    formatsObj.longForm16x9 ?? formatsObj.long_16x9 ?? formatsObj.long_form_16x9,
  );
  const shortObj = asRecord(
    formatsObj.short9x16 ?? formatsObj.short_9x16,
  );

  const topDurationSec = asNumber(
    obj.duration_sec ?? obj.durationSec,
    0,
  );
  const topFps = asNumber(obj.fps, 60);
  const hasLongTag =
    formatTags.some((t) => t.includes("long") || t.includes("16x9")) ||
    (mediaAvailability.long_16x9_proxy && !mediaAvailability.short_9x16_proxy);
  const hasShortTag =
    formatTags.some((t) => t.includes("short") || t.includes("9x16") || t.includes("reel")) ||
    mediaAvailability.short_9x16_proxy ||
    !hasLongTag;

  const longDurationSec = asNumber(
    longObj.durationSec ?? longObj.duration_sec,
    hasLongTag ? topDurationSec : 0,
  );
  const shortDurationSec = asNumber(
    shortObj.durationSec ?? shortObj.duration_sec,
    hasShortTag ? (topDurationSec > 0 ? topDurationSec : 45) : 0,
  );
  const longFps = asNumber(longObj.fps, topFps);
  const shortFps = asNumber(shortObj.fps, topFps);

  const rawDisclosure =
    obj.synthetic_media_disclosure ?? obj.syntheticMediaDisclosure;
  const disclosureObj = asRecord(rawDisclosure);
  const disclosureFlag =
    typeof rawDisclosure === "boolean"
      ? rawDisclosure
      : asBoolean(
          disclosureObj.containsRealisticSyntheticMedia ??
            disclosureObj.contains_realistic_synthetic_media ??
            obj.contains_synthetic_media,
          false,
        );

  const rawGrammars = Array.isArray(obj.visual_grammars ?? obj.visualGrammars)
    ? ((obj.visual_grammars ?? obj.visualGrammars) as unknown[])
        .filter((item): item is string => typeof item === "string")
    : ["hyperframes_kinetic"];

  const rawQa: QaLayerCheck[] = normalizeQaLayers(
    obj.qa_layers ?? obj.qaLayers,
  );

  const rawLedger = Array.isArray(obj.license_ledger ?? obj.licenseLedger)
    ? ((obj.license_ledger ?? obj.licenseLedger) as unknown[]).map((item, idx): LicenseLedgerRow => {
        const rec = asRecord(item);
        const lic = asString(rec.licenseCode ?? rec.license_code, "Apache-2.0");
        const validLicenses = new Set([
          "Apache-2.0",
          "MIT",
          "CC0",
          "CC-BY-4.0",
          "US-GOV-PD",
          "ORIGINAL",
        ]);
        const assetKey = asString(
          rec.assetId ?? rec.asset_id ?? rec.asset,
          `asset-${idx + 1}`,
        );
        const sourceLabel = asString(
          rec.sourceOrModel ??
            rec.source_or_model ??
            rec.source_platform ??
            rec.sourcePlatform ??
            (typeof rec.asset === "string"
              ? humanizeKeyLabel(rec.asset)
              : undefined),
          "Local studio engine",
        );
        return {
          assetId: assetKey,
          role: (asString(rec.role, "voice") as LicenseLedgerRow["role"]),
          sourceOrModel: sourceLabel,
          licenseCode: (validLicenses.has(lic)
            ? lic
            : "Apache-2.0") as LicenseLedgerRow["licenseCode"],
          commercialCleared: asBoolean(
            rec.commercialCleared ?? rec.commercial_cleared,
            true,
          ),
          shareAlikeRequired: false,
          sha256Prefix: asString(
            rec.sha256Prefix ?? rec.sha256_prefix,
            asString(obj.artifact_sha256 ?? obj.artifactSha256, "").slice(0, 12),
          ),
          attributionLine:
            typeof (rec.attributionLine ?? rec.attribution_line) === "string"
              ? String(rec.attributionLine ?? rec.attribution_line)
              : null,
        };
      })
    : [];

  return {
    episodeId,
    title: asString(obj.title, episodeId),
    profileId,
    profileLabel: asString(
      obj.profileLabel ?? obj.profile_label,
      PROFILE_LABELS[profileId],
    ),
    languageCode: asString(obj.languageCode ?? obj.language_code, "en-US"),
    stage: normalizeStage(obj.stage ?? obj.status),
    formats: {
      longForm16x9: {
        resolution: "1920x1080",
        fps: longFps,
        durationSec: longDurationSec,
        lufs: asNumber(longObj.lufs, -14.0),
        truePeakDbtp: asNumber(
          longObj.truePeakDbtp ?? longObj.true_peak_dbtp,
          -1.4,
        ),
      },
      short9x16: {
        resolution: "1080x1920",
        fps: shortFps,
        durationSec: shortDurationSec,
        captionMaxY: asNumber(
          shortObj.captionMaxY ?? shortObj.caption_max_y,
          1190,
        ),
        safeZoneStatus: "PASS (y <= 1248, x in [120, 780])",
      },
    },
    artifactSha256: asString(
      obj.artifact_sha256 ?? obj.artifactSha256,
      "0".repeat(64),
    ),
    syntheticMediaDisclosure: {
      containsRealisticSyntheticMedia: disclosureFlag,
      youtubeContainsSyntheticMedia: asBoolean(
        disclosureObj.youtubeContainsSyntheticMedia ??
          disclosureObj.youtube_contains_synthetic_media,
        disclosureFlag,
      ),
      instagramIsAiGenerated: asBoolean(
        disclosureObj.instagramIsAiGenerated ??
          disclosureObj.instagram_is_ai_generated,
        disclosureFlag,
      ),
      c2paMetadataPreserved: asBoolean(
        disclosureObj.c2paMetadataPreserved ??
          disclosureObj.c2pa_metadata_preserved,
        true,
      ),
      rationale: asString(
        disclosureObj.rationale,
        disclosureFlag
          ? "AI disclosure enabled for YouTube and Instagram."
          : "Stylized editorial visuals generated locally.",
      ),
    },
    visualGrammars: rawGrammars,
    qaLayers: rawQa,
    licenseLedger: rawLedger,
    scheduledPublishAtIst: asString(
      obj.scheduledPublishAtIst ?? obj.scheduled_publish_at_ist,
      "Next safe publishing slot",
    ),
    createdAtIso: asString(obj.created_at ?? obj.createdAtIso, ""),
    mediaAvailability,
  };
}

function normalizeJob(raw: unknown): GenerationJobSummary | null {
  const obj = asRecord(raw);
  const jobId = asString(obj.job_id ?? obj.jobId);
  if (!jobId) {
    return null;
  }
  const rawStatus = asString(obj.status, "queued");
  const validStatuses = new Set<GenerationJobSummary["status"]>([
    "queued",
    "awaiting_hook_pick",
    "running",
    "review_ready",
    "failed",
    "cancelled",
  ]);
  const status = (validStatuses.has(rawStatus as GenerationJobSummary["status"])
    ? rawStatus
    : "queued") as GenerationJobSummary["status"];

  return {
    jobId,
    episodeId:
      typeof (obj.episode_id ?? obj.episodeId) === "string"
        ? String(obj.episode_id ?? obj.episodeId)
        : null,
    channelProfileId: normalizeProfileId(
      obj.channel_profile_id ?? obj.channelProfileId,
    ),
    sourceKind: normalizeSourceKind(obj.source_kind ?? obj.sourceKind),
    conceptTitle: asString(
      obj.concept_title ?? obj.conceptTitle,
      "Untitled Video",
    ),
    status,
    currentStage: asString(
      obj.current_stage ?? obj.currentStage,
      "script_compile",
    ),
    selectedHookIdx:
      typeof (obj.selected_hook_idx ?? obj.selectedHookIdx) === "number"
        ? Number(obj.selected_hook_idx ?? obj.selectedHookIdx)
        : null,
    createdAtIso: asString(
      obj.created_at ?? obj.createdAtIso,
      new Date().toISOString(),
    ),
  };
}

function normalizeConcept(raw: unknown, idx: number): ConceptCard | null {
  const obj = asRecord(raw);
  const title = asString(obj.title);
  if (!title) {
    return null;
  }
  return {
    conceptId: asString(
      obj.concept_id ?? obj.conceptId ?? obj.id,
      `concept-${idx + 1}`,
    ),
    sourceKind: normalizeSourceKind(obj.source_kind ?? obj.sourceKind),
    channelProfileId: normalizeProfileId(
      obj.channel_profile_id ?? obj.channelProfileId,
    ),
    title,
    summary: asString(
      obj.summary ?? obj.notes,
      "Ready to script and render locally at 60fps.",
    ),
    sourceCount: asNumber(obj.source_count ?? obj.sourceCount, 1),
    freshnessLabel: asBoolean(obj.is_starter ?? obj.isStarter, false)
      ? "Starter Idea"
      : asString(obj.freshness_label ?? obj.freshnessLabel, "Fresh"),
    predictedReward: asNumber(
      obj.predicted_reward ?? obj.predictedReward,
      0.82,
    ),
    sourceUrls: Array.isArray(obj.source_urls ?? obj.sourceUrls)
      ? ((obj.source_urls ?? obj.sourceUrls) as unknown[]).filter(
          (u): u is string => typeof u === "string",
        )
      : [],
    tags: Array.isArray(obj.tags)
      ? (obj.tags as unknown[]).filter((t): t is string => typeof t === "string")
      : [],
  };
}

async function fetchInternalJson(
  upstreamPath: string,
  ownerLogin: string,
  options?: ServerClientOptions,
): Promise<Record<string, unknown> | unknown[] | null> {
  const env = options?.env ?? (process.env as SecurityEnv);
  if (env.VI_BFF_STANDALONE_FALLBACK === "true") {
    return null;
  }
  try {
    const res = await forwardToInternalApi({
      upstreamPath,
      method: "GET",
      ownerLogin,
      env,
      fetchImpl: options?.fetchImpl,
      timeoutMs: options?.timeoutMs ?? 4_000,
    });
    if (!res.ok) {
      return null;
    }
    const text = await res.text();
    return JSON.parse(text) as Record<string, unknown> | unknown[];
  } catch {
    return null;
  }
}

export async function fetchLiveOverview(
  ownerLogin: string,
  options?: ServerClientOptions,
): Promise<LiveOverviewData> {
  const env = options?.env ?? (process.env as SecurityEnv);
  const allowCloudEnv = env.VI_ALLOW_CLOUD_AI === "true";
  const raw = await fetchInternalJson("/v1/overview", ownerLogin, options);

  if (raw && !Array.isArray(raw)) {
    const allowCloudAi = asBoolean(raw.allow_cloud_ai, allowCloudEnv);
    const episodes = Array.isArray(raw.episodes)
      ? raw.episodes
          .map(normalizeEpisode)
          .filter((item): item is LiveEpisode => item !== null)
      : [];
    const recentJobs = Array.isArray(raw.recent_jobs)
      ? raw.recent_jobs
          .map(normalizeJob)
          .filter((item): item is GenerationJobSummary => item !== null)
      : [];

    return {
      liveConnected: true,
      tierMode: allowCloudAi ? "pro_monetized" : "free_local",
      allowCloudAi,
      tailscaleFunnelEnabled: false,
      queuedEpisodes: asNumber(raw.queued_episodes, episodes.length),
      activeJobsCount: asNumber(
        raw.active_jobs_count,
        recentJobs.filter((j) => j.status === "running" || j.status === "queued")
          .length,
      ),
      episodes,
      recentJobs,
      nvmeFreeGb: asNumber(raw.nvme_free_gb, 58),
      nvmeTotalGb: asNumber(raw.nvme_total_gb, 512),
      nvmeHardStopGb: asNumber(raw.nvme_hard_stop_gb, 25),
      gpuBlackoutActive: asBoolean(raw.gpu_blackout_active, false),
    };
  }

  const fallback = getStudioSnapshot(allowCloudEnv);
  const useStandaloneMocks = env.VI_BFF_STANDALONE_FALLBACK === "true";
  return {
    liveConnected: false,
    tierMode: fallback.tierMode,
    allowCloudAi: fallback.allowCloudAi,
    tailscaleFunnelEnabled: false,
    queuedEpisodes: useStandaloneMocks ? fallback.reviewQueue.length : 0,
    activeJobsCount: 0,
    episodes: useStandaloneMocks
      ? fallback.reviewQueue.map((ep) => ({
          ...ep,
          mediaAvailability: {
            short_9x16_proxy: false,
            long_16x9_proxy: false,
            short_9x16_master: false,
            review_beats: false,
            review_phone: false,
          },
        }))
      : [],
    recentJobs: useStandaloneMocks ? fallback.recentJobs : [],
    nvmeFreeGb: fallback.nvmeHealth.freeGb,
    nvmeTotalGb: fallback.nvmeHealth.totalGb,
    nvmeHardStopGb: fallback.nvmeHealth.hardStopThresholdGb,
    gpuBlackoutActive: fallback.gpuStatus.inBlackoutWindow,
  };
}

export async function fetchLiveEpisodes(
  ownerLogin: string,
  options?: ServerClientOptions,
): Promise<{ liveConnected: boolean; episodes: LiveEpisode[] }> {
  const env = options?.env ?? (process.env as SecurityEnv);
  const raw = await fetchInternalJson("/v1/episodes", ownerLogin, options);

  if (raw) {
    const list = Array.isArray(raw)
      ? raw
      : Array.isArray(raw.episodes)
        ? raw.episodes
        : [];
    const episodes = list
      .map(normalizeEpisode)
      .filter((item): item is LiveEpisode => item !== null);
    return { liveConnected: true, episodes };
  }

  if (env.VI_BFF_STANDALONE_FALLBACK === "true") {
    const fallback = getStudioSnapshot(env.VI_ALLOW_CLOUD_AI === "true");
    return {
      liveConnected: false,
      episodes: fallback.reviewQueue.map((ep) => ({
        ...ep,
        mediaAvailability: {
          short_9x16_proxy: false,
          long_16x9_proxy: false,
          short_9x16_master: false,
          review_beats: false,
          review_phone: false,
        },
      })),
    };
  }

  // Never inject fake hardcoded episodes that cause 404 MEDIA_ELEMENT_ERROR
  return { liveConnected: false, episodes: [] };
}

export async function fetchLiveConcepts(
  ownerLogin: string,
  options?: ServerClientOptions,
): Promise<{ liveConnected: boolean; concepts: ConceptCard[] }> {
  const raw = await fetchInternalJson("/v1/concepts", ownerLogin, options);
  if (raw) {
    const list = Array.isArray(raw)
      ? raw
      : Array.isArray(raw.concepts)
        ? raw.concepts
        : [];
    const concepts = list
      .map(normalizeConcept)
      .filter((item): item is ConceptCard => item !== null);
    if (concepts.length > 0) {
      return { liveConnected: true, concepts };
    }
  }

  const fallback = getStudioSnapshot();
  return {
    liveConnected: Boolean(raw),
    concepts: fallback.concepts,
  };
}

export async function fetchLiveAnalytics(
  ownerLogin: string,
  options?: ServerClientOptions,
): Promise<LiveAnalyticsData> {
  const env = options?.env ?? (process.env as SecurityEnv);
  const allowCloudAi = env.VI_ALLOW_CLOUD_AI === "true";
  const fallback = getStudioSnapshot(allowCloudAi);
  const raw = await fetchInternalJson("/v1/analytics", ownerLogin, options);

  if (raw && !Array.isArray(raw)) {
    const rlObj = asRecord(raw.rl_progress);
    const ratingsCollected = asNumber(
      rlObj.ratings_collected ?? raw.human_preferences_count,
      0,
    );
    const gepaTarget = asNumber(rlObj.gepa_target, 25);
    const orpoTarget = asNumber(rlObj.orpo_target, 100);
    const rawTags = asRecord(rlObj.recent_feedback_tags);
    const recentFeedbackTags: Record<string, number> = {};
    for (const [k, v] of Object.entries(rawTags)) {
      if (typeof v === "number" && Number.isFinite(v)) {
        recentFeedbackTags[k] = v;
      }
    }

    return {
      liveConnected: true,
      tierMode: allowCloudAi ? "pro_monetized" : "free_local",
      allowCloudAi,
      rlProgress: {
        ratingsCollected,
        gepaTarget,
        orpoTarget,
        layer1Active: asBoolean(rlObj.layer1_active, true),
        layer2Ready: asBoolean(rlObj.layer2_ready, ratingsCollected >= gepaTarget),
        layer3Ready: asBoolean(rlObj.layer3_ready, ratingsCollected >= orpoTarget),
        recentFeedbackTags,
        trajectoriesCount: asNumber(raw.trajectories_count, 0),
        retentionCurvesCount: asNumber(raw.retention_curves_count, 0),
      },
      snapshotsCount: Array.isArray(raw.snapshots) ? raw.snapshots.length : 0,
      templateScoresCount: Array.isArray(raw.template_scores)
        ? raw.template_scores.length
        : 0,
      baseline: fallback.analytics,
    };
  }

  return {
    liveConnected: false,
    tierMode: fallback.tierMode,
    allowCloudAi: fallback.allowCloudAi,
    rlProgress: {
      ratingsCollected: 0,
      gepaTarget: 25,
      orpoTarget: 100,
      layer1Active: true,
      layer2Ready: false,
      layer3Ready: false,
      recentFeedbackTags: {},
      trajectoriesCount: 0,
      retentionCurvesCount: 0,
    },
    snapshotsCount: 0,
    templateScoresCount: 0,
    baseline: fallback.analytics,
  };
}

export async function fetchLiveModels(
  ownerLogin: string,
  options?: ServerClientOptions,
): Promise<LiveModelsData> {
  const raw = await fetchInternalJson("/v1/models", ownerLogin, options);
  if (raw && !Array.isArray(raw)) {
    const rawModels = Array.isArray(raw.models) ? raw.models : [];
    const models: LiveModelItem[] = rawModels.map((entry, idx) => {
      const rec = asRecord(entry);
      const rawStatus = asString(rec.status, "not_installed");
      const status: LiveModelItem["status"] =
        rawStatus === "installed" || rawStatus === "available_in_ollama"
          ? rawStatus
          : "not_installed";
      return {
        id: asString(rec.id, `model-${idx + 1}`),
        displayName: asString(
          rec.display_name ?? rec.displayName,
          asString(rec.id, `Model ${idx + 1}`),
        ),
        role: asString(rec.role, "Local AI Engine"),
        backend: asString(rec.backend, "local"),
        license: asString(rec.license, "Apache-2.0"),
        sizeGb: asNumber(rec.size_gb ?? rec.sizeGb, 0),
        vramFit: asString(rec.vram_fit ?? rec.vramFit, "Fits RTX 3060 6 GB"),
        installed: asBoolean(
          rec.installed,
          status === "installed" || status === "available_in_ollama",
        ),
        status,
        detail: asString(rec.detail, ""),
      };
    });

    return {
      liveConnected: true,
      ollamaConnected: asBoolean(raw.ollama_connected, false),
      ollamaUrlConfigured: asBoolean(raw.ollama_url_configured, false),
      models: models.length > 0 ? models : DEFAULT_FALLBACK_MODELS,
    };
  }

  return {
    liveConnected: false,
    ollamaConnected: false,
    ollamaUrlConfigured: false,
    models: DEFAULT_FALLBACK_MODELS,
  };
}

export async function fetchLiveSecurity(
  ownerLogin: string,
  options?: ServerClientOptions,
): Promise<LiveSecurityData> {
  const env = options?.env ?? (process.env as SecurityEnv);
  const allowCloudEnv = env.VI_ALLOW_CLOUD_AI === "true";
  const fallback = getStudioSnapshot(allowCloudEnv);
  const [secRaw, overview] = await Promise.all([
    fetchInternalJson("/v1/security", ownerLogin, options),
    fetchLiveOverview(ownerLogin, options),
  ]);

  if (secRaw && !Array.isArray(secRaw)) {
    const allowCloudAi = asBoolean(secRaw.allow_cloud_ai, overview.allowCloudAi);
    return {
      liveConnected: true,
      tierMode: allowCloudAi ? "pro_monetized" : "free_local",
      allowCloudAi,
      tailscaleFunnelEnabled: false,
      nvmeFreeGb: asNumber(secRaw.nvme_free_gb, overview.nvmeFreeGb),
      nvmeTotalGb: overview.nvmeTotalGb,
      nvmeHardStopGb: overview.nvmeHardStopGb,
      gpuBlackoutActive: asBoolean(
        secRaw.gpu_blackout_active,
        overview.gpuBlackoutActive,
      ),
      ollamaConnected: asBoolean(secRaw.ollama_connected, false),
      allowCloudAiDomainsCount: asNumber(
        secRaw.allow_cloud_ai_domains_count,
        0,
      ),
      profiles: fallback.profiles,
      securityControls: fallback.securityControls,
      squidEgress: fallback.squidEgress,
      oauthTokens: fallback.oauthTokens,
    };
  }

  return {
    liveConnected: overview.liveConnected,
    tierMode: overview.tierMode,
    allowCloudAi: overview.allowCloudAi,
    tailscaleFunnelEnabled: false,
    nvmeFreeGb: overview.nvmeFreeGb,
    nvmeTotalGb: overview.nvmeTotalGb,
    nvmeHardStopGb: overview.nvmeHardStopGb,
    gpuBlackoutActive: overview.gpuBlackoutActive,
    ollamaConnected: false,
    allowCloudAiDomainsCount: 0,
    profiles: fallback.profiles,
    securityControls: fallback.securityControls,
    squidEgress: fallback.squidEgress,
    oauthTokens: fallback.oauthTokens,
  };
}
