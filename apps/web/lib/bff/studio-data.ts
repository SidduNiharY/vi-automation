import { randomBytes } from "node:crypto";

export type ChannelProfileId =
  | "tech_ai_explainers"
  | "history_psych_stories"
  | "scifi_original_shorts";

export type PipelineStage =
  | "intake_verified"
  | "story_compiled"
  | "audio_aligned"
  | "rendered"
  | "qa_passed"
  | "awaiting_ticket"
  | "approved_draft"
  | "approved_scheduled"
  | "rejected";

export type TicketAction =
  | "approve_draft"
  | "approve_scheduled"
  | "reject";

export interface QaLayerCheck {
  layer: 1 | 2 | 3 | 4 | 5;
  gateId: string;
  title: string;
  passed: boolean;
  summary: string;
  metrics: string;
}

export interface LicenseLedgerRow {
  assetId: string;
  role: "voice" | "music" | "diagram" | "illustration" | "archival" | "depth";
  sourceOrModel: string;
  licenseCode:
    | "Apache-2.0"
    | "MIT"
    | "CC0"
    | "CC-BY-4.0"
    | "US-GOV-PD"
    | "ORIGINAL";
  commercialCleared: boolean;
  shareAlikeRequired: false;
  sha256Prefix: string;
  attributionLine: string | null;
}

export interface ReviewCandidate {
  episodeId: string;
  title: string;
  profileId: ChannelProfileId;
  profileLabel: string;
  languageCode: string;
  stage: PipelineStage;
  formats: {
    longForm16x9: {
      resolution: "1920x1080";
      fps: number;
      durationSec: number;
      lufs: number;
      truePeakDbtp: number;
    };
    short9x16: {
      resolution: "1080x1920";
      fps: number;
      durationSec: number;
      captionMaxY: number;
      safeZoneStatus: "PASS (y <= 1248, x in [120, 780])";
    };
  };
  artifactSha256: string;
  syntheticMediaDisclosure: {
    containsRealisticSyntheticMedia: boolean;
    youtubeContainsSyntheticMedia: boolean;
    instagramIsAiGenerated: boolean;
    c2paMetadataPreserved: boolean;
    rationale: string;
  };
  visualGrammars: string[];
  qaLayers: QaLayerCheck[];
  licenseLedger: LicenseLedgerRow[];
  scheduledPublishAtIst: string;
}

export interface ChannelProfileSummary {
  profileId: ChannelProfileId;
  displayName: string;
  languageCode: string;
  niche: string;
  sourcingMode: string;
  voiceBlend: string;
  warmupCadence: {
    maxPerDay: number;
    maxPerWeek: number;
    jitterMinutes: string;
    autopublishEnabled: boolean;
  };
  loreBibleStatus: string | null;
  recentGrammarHistory: {
    episodeId: string;
    publishedDate: string;
    sequence: string[];
    pHashMinHamming: number;
  }[];
}

export interface AnalyticsSnapshotData {
  youtubeByContentType: {
    contentType: "VIDEO_ON_DEMAND" | "SHORTS";
    label: string;
    views28d: number;
    avgViewPercentage: number;
    avgViewDurationSec: number;
    rpmUsd: number;
    subscribersGained: number;
    retentionCurvePct: number[];
  }[];
  instagramReelsUnified: {
    episodeId: string;
    title: string;
    views: number;
    reach: number;
    reelsSkipRatePct: number;
    avgWatchTimeSec: number;
    saveShareRatePct: number;
  }[];
  banditRewards: {
    dimensionType: "hook_archetype" | "topic_cluster" | "visual_grammar_mix";
    dimensionKey: string;
    platform: "youtube_long" | "youtube_short" | "instagram_reel";
    sampleCount: number;
    ewmaRetention: number;
    ewmaSaveSharePct: number;
    ewmaSkipRate3sPct: number | null;
    compositeReward: number;
    allocationMode: "80% Exploit" | "20% Explore";
  }[];
}

export interface SecurityControlStatus {
  id: string;
  zone: string;
  title: string;
  status: "ENFORCED" | "FAIL_CLOSED_OFF";
  verification: string;
}

export interface SquidAclSummary {
  service: string;
  staticIp: string;
  allowlistFile: string;
  domainCount: number;
  exampleDomains: string;
  active: boolean;
}

export interface OAuthTokenCountdown {
  provider: "Google YouTube Data/Analytics v3" | "Meta Instagram Graph v27.0";
  secretMount: string;
  mode: string;
  ttlRemainingDays: number;
  autoRefreshThresholdDays: number;
  healthy: boolean;
}

export type ConceptSourceKind =
  | "cluster"
  | "techradar_vault"
  | "lore_bible"
  | "custom_prompt";

export interface ConceptCard {
  conceptId: string;
  sourceKind: ConceptSourceKind;
  channelProfileId: ChannelProfileId;
  title: string;
  summary: string;
  sourceCount: number;
  freshnessLabel: string;
  predictedReward: number;
  sourceUrls: string[];
  tags: string[];
}

export type StudioStyleId =
  | "auto_mix"
  | "explainer_3d"
  | "character_story_3d"
  | "zack_3d"
  | "fern_mystery"
  | "kurzgesagt_visual"
  | "cinematic_thriller";

export type ProductionMode = "preview_first" | "full_autopilot";

export type CastPresetId =
  | "auto"
  | "solo_host"
  | "duo_story"
  | "explainer_mannequin";

export type StartingSetId =
  | "auto"
  | "set_living_room_warm"
  | "set_airplane_cabin"
  | "set_world_map_aerial"
  | "set_office_desk"
  | "set_street_sidewalk"
  | "set_studio_limbo";

export type CaptionStyleId = "shorts_clean" | "karaoke_gold";

export interface ViralCriticBreakdown {
  totalScore: number;
  passed: boolean;
  hookShock: number;
  causalTension: number;
  visualDensity: number;
  audioSfxCraft: number;
  payoffLoop: number;
  hasSlideshowViolation?: boolean;
  summary?: string;
}

export type GenrePackId =
  | "auto"
  | "medical-anatomy"
  | "mechanical-engineering"
  | "space-physics"
  | "cs-systems-ai"
  | "history-diorama";

export interface GenerationRecipe {
  channelProfileId: ChannelProfileId;
  targetFormat: "short_9x16" | "mini_film_16x9" | "long_16x9" | "long_plus_3_shorts";
  studioStyle: StudioStyleId;
  genrePack?: GenrePackId;
  castPreset?: CastPresetId;
  startingSet?: StartingSetId;
  captionStyle?: CaptionStyleId;
  diegeticBrandText?: string;
  productionMode: ProductionMode;
  styleKit: "cobalt-studio" | "warm-archival" | "amber-cinema" | "neutral-studio";
  voiceCast: "multi_speaker_cast" | "blended_solo_narrator";
  tierMode: "free_local" | "pro_monetized";
  seamlessLoop: boolean;
}

export interface HookCandidateOption {
  index: number;
  archetype: string;
  hookText: string;
  judgeScore: number;
  rationale: string;
}

export interface EditableStoryBeatDraft {
  beatId: string;
  narration: string;
  speakerId: "narrator" | "challenger" | "quote";
  visualGrammar: string;
  registryBlockId: string;
  sfxCueType: string;
}

export interface GenerationJobSummary {
  jobId: string;
  episodeId: string | null;
  channelProfileId: ChannelProfileId;
  sourceKind: ConceptSourceKind;
  conceptTitle: string;
  status:
    | "queued"
    | "awaiting_hook_pick"
    | "awaiting_cinema_approval"
    | "running"
    | "review_ready"
    | "failed"
    | "cancelled";
  currentStage: string;
  selectedHookIdx: number | null;
  createdAtIso: string;
  studioStyle?: StudioStyleId;
  productionMode?: ProductionMode;
  viralCriticScore?: number | null;
  viralCriticReport?: ViralCriticBreakdown | null;
  previewReady?: boolean;
}

export interface ReviewFeedbackPayload {
  episodeId: string;
  channelProfileId: ChannelProfileId;
  comparisonKind: "single_rating" | "pairwise_ab";
  rating1To5?: number;
  thumbs?: "up" | "down";
  reasonTags: string[];
  reasonText?: string;
  chosenRef?: string;
  rejectedRef?: string;
}

export interface RlStatusSummary {
  layer1BanditMode: string;
  layer1ExplorationFloorPct: number;
  layer1TrackedArms: number;
  layer2ReflexionMemories: number;
  layer2GepaPolicyVersion: string;
  layer2LastEvalWinRatePct: number;
  layer3PreferencePairs: number;
  layer3OrpoThresholdPairs: number;
  layer3ActiveModelTag: string;
}

export interface StudioSystemSnapshot {
  generatedAtIst: string;
  tierMode: "free_local" | "pro_monetized";
  allowCloudAi: boolean;
  tailscaleServeEndpoint: string;
  tailscaleFunnelEnabled: false;
  gpuStatus: {
    host: "jarvis (ASUS TUF A15 · RTX 3060 6 GB)";
    inBlackoutWindow: boolean;
    hardBlackoutIst: "01:00–05:00 IST";
    softBlackoutIst: "06:20–06:45 IST";
    primaryRenderWindowIst: "05:15–06:15 IST";
    vramUsedMib: number;
    vramCeilingMib: 6144;
    nvmlPreflightLimitMib: 1500;
    flockPath: "/run/gpu-arbiter/gpu.lock";
    executionDefault: "CPU-first (0 MiB VRAM / 0 SEC-64 PIDs)";
  };
  nvmeHealth: {
    freeGb: number;
    totalGb: number;
    hardStopThresholdGb: 25;
    tempPurgeDays: 7;
    status: "HEALTHY" | "HARD_STOP";
  };
  reviewQueue: ReviewCandidate[];
  concepts: ConceptCard[];
  recentJobs: GenerationJobSummary[];
  rlStatus: RlStatusSummary;
  profiles: ChannelProfileSummary[];
  analytics: AnalyticsSnapshotData;
  securityControls: SecurityControlStatus[];
  squidEgress: SquidAclSummary[];
  oauthTokens: OAuthTokenCountdown[];
}

export interface MintedTicketRecord {
  ticketId: string;
  episodeId: string;
  artifactSha256: string;
  action: TicketAction;
  ownerLogin: string;
  issuedAtMs: number;
  expiresAtMs: number;
  consumedAtMs: number | null;
}

const TICKET_TTL_MS = 60_000;
const ticketLedger = new Map<string, MintedTicketRecord>();
const episodeStageOverrides = new Map<string, PipelineStage>();

export function resetTicketLedgerForTests(): void {
  ticketLedger.clear();
  episodeStageOverrides.clear();
}

export function mintStudioConfirmationTicket(params: {
  episodeId: string;
  artifactSha256: string;
  action: TicketAction;
  ownerLogin: string;
  nowMs?: number;
}): MintedTicketRecord {
  const snapshot = getStudioSnapshot();
  const target = snapshot.reviewQueue.find(
    (item) => item.episodeId === params.episodeId,
  );
  if (!target) {
    throw new Error(`Unknown episode_id: ${params.episodeId}`);
  }
  if (target.artifactSha256 !== params.artifactSha256.toLowerCase()) {
    throw new Error(
      "VSEC-38 SHA-256 tamper mismatch: artifact hash does not match QA-sealed export",
    );
  }

  const nowMs = params.nowMs ?? Date.now();
  const ticketId = `tkt_${randomBytes(16).toString("hex")}`;
  const record: MintedTicketRecord = {
    ticketId,
    episodeId: params.episodeId,
    artifactSha256: target.artifactSha256,
    action: params.action,
    ownerLogin: params.ownerLogin,
    issuedAtMs: nowMs,
    expiresAtMs: nowMs + TICKET_TTL_MS,
    consumedAtMs: null,
  };
  ticketLedger.set(ticketId, record);
  return record;
}

export function redeemStudioConfirmationTicket(params: {
  ticketId: string;
  episodeId: string;
  artifactSha256: string;
  action: TicketAction;
  ownerLogin: string;
  nowMs?: number;
}): {
  receiptId: string;
  ticketId: string;
  episodeId: string;
  newStage: PipelineStage;
  consumedAtIso: string;
} {
  const nowMs = params.nowMs ?? Date.now();
  const ticket = ticketLedger.get(params.ticketId);
  if (!ticket) {
    throw new Error("VSEC-35: Confirmation ticket not found");
  }
  if (ticket.consumedAtMs !== null) {
    throw new Error("VSEC-35: Single-use confirmation ticket already consumed");
  }
  if (nowMs > ticket.expiresAtMs) {
    throw new Error("VSEC-35: Confirmation ticket expired");
  }
  if (ticket.ownerLogin !== params.ownerLogin) {
    throw new Error("VSEC-35: Ticket owner mismatch");
  }
  if (
    ticket.episodeId !== params.episodeId ||
    ticket.action !== params.action
  ) {
    throw new Error("VSEC-35: Ticket action or episode binding mismatch");
  }
  if (ticket.artifactSha256 !== params.artifactSha256.toLowerCase()) {
    throw new Error(
      "VSEC-38 CRITICAL: Artifact SHA-256 mismatch at outbox redemption; upload aborted",
    );
  }

  ticket.consumedAtMs = nowMs;
  const newStage: PipelineStage =
    params.action === "approve_draft"
      ? "approved_draft"
      : params.action === "approve_scheduled"
        ? "approved_scheduled"
        : "rejected";

  episodeStageOverrides.set(params.episodeId, newStage);

  return {
    receiptId: `rcpt_${randomBytes(10).toString("hex")}`,
    ticketId: ticket.ticketId,
    episodeId: ticket.episodeId,
    newStage,
    consumedAtIso: new Date(nowMs).toISOString(),
  };
}

export function getStudioSnapshot(
  allowCloudAi = process.env.VI_ALLOW_CLOUD_AI === "true",
): StudioSystemSnapshot {
  const baseReviewQueue: ReviewCandidate[] = [
    {
      episodeId: "ep-2026-1226-zero-trust-sandboxes",
      title: "Why AI Agents Need Network-None Sandboxes & Per-IP Squid Proxies",
      profileId: "tech_ai_explainers",
      profileLabel: "Tech & AI Visual Explainers",
      languageCode: "en-US",
      stage:
        episodeStageOverrides.get("ep-2026-1226-zero-trust-sandboxes") ??
        "awaiting_ticket",
      formats: {
        longForm16x9: {
          resolution: "1920x1080",
          fps: 60,
          durationSec: 468,
          lufs: -14.0,
          truePeakDbtp: -1.3,
        },
        short9x16: {
          resolution: "1080x1920",
          fps: 60,
          durationSec: 44,
          captionMaxY: 1196,
          safeZoneStatus: "PASS (y <= 1248, x in [120, 780])",
        },
      },
      artifactSha256:
        "9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08",
      syntheticMediaDisclosure: {
        containsRealisticSyntheticMedia: false,
        youtubeContainsSyntheticMedia: false,
        instagramIsAiGenerated: false,
        c2paMetadataPreserved: true,
        rationale:
          "Stylized technical diagrams (Archify 1080p60) + abstract 2.5D hardware illustrations; no photorealistic human likeness or altered real event.",
      },
      visualGrammars: [
        "archify_choreography",
        "parallax_25d",
        "hyperframes_kinetic",
      ],
      qaLayers: [
        {
          layer: 1,
          gateId: "GATE-QA-L1",
          title: "HyperFrames Strict DOM, Contrast & Shorts Safe-Zone",
          passed: true,
          summary: "0 runtime JS errors, WCAG AA >= 7.2:1, Frame-0 hook active",
          metrics: "caption_y_max=1196px (<=1248px), x in [136, 764]",
        },
        {
          layer: 2,
          gateId: "GATE-QA-L2",
          title: "Snapshot Visual Sheet & Cut-Seam Inspection",
          passed: true,
          summary: "14 beat sheets + 360px mobile sheet clean, zero occluded labels",
          metrics: "0 blank video frames, 0 dead_stretch (>3s)",
        },
        {
          layer: 3,
          gateId: "GATE-QA-L3",
          title: "FFprobe Container & Two-Pass EBU R128 Mastering",
          passed: true,
          summary: "H.264 yuv420p CFR 60fps + AAC-LC 48kHz 192kbps + moov faststart",
          metrics: "I=-14.0 LUFS, TP=-1.3 dBTP, max_silence=0.22s",
        },
        {
          layer: 4,
          gateId: "GATE-DISCLOSURE",
          title: "Synthetic-Media Rubric & C2PA Metadata Integrity",
          passed: true,
          summary: "Disclosure flags evaluated; -map_metadata -1 verified absent",
          metrics: "containsSyntheticMedia=false, C2PA intact",
        },
        {
          layer: 5,
          gateId: "GATE-ORIGINALITY",
          title: "4-Tier bge-m3 Dedup, 8-Gram Overlap & pHash Rotation",
          passed: true,
          summary: "3 distinct visual grammars; non-repeating template sequence",
          metrics: "L3_cosine=0.41 (<0.82), 8gram=4.2% (<=15%), pHash_min=22",
        },
      ],
      licenseLedger: [
        {
          assetId: "vox-kokoro-blend-01",
          role: "voice",
          sourceOrModel: "Kokoro-82M-ONNX (0.65 af_heart + 0.35 am_michael)",
          licenseCode: "Apache-2.0",
          commercialCleared: true,
          shareAlikeRequired: false,
          sha256Prefix: "4b91e0c4a21f",
          attributionLine: null,
        },
        {
          assetId: "bgm-acestep-pulse-104",
          role: "music",
          sourceOrModel: "ACE-Step 1.5 (2B) — Editorial Pulse 104 BPM",
          licenseCode: "MIT",
          commercialCleared: true,
          shareAlikeRequired: false,
          sha256Prefix: "c83d7190ab5e",
          attributionLine: null,
        },
        {
          assetId: "diag-squid-netns-60fps",
          role: "diagram",
          sourceOrModel: "Archify v3.3.0 story video (dataflow + architecture)",
          licenseCode: "ORIGINAL",
          commercialCleared: true,
          shareAlikeRequired: false,
          sha256Prefix: "7e12a944f08b",
          attributionLine: null,
        },
        {
          assetId: "art-sandbox-cutout-01",
          role: "illustration",
          sourceOrModel: "Antigravity Nano Banana + Depth Anything V2 Small (24.8M)",
          licenseCode: "Apache-2.0",
          commercialCleared: true,
          shareAlikeRequired: false,
          sha256Prefix: "19fa8320de11",
          attributionLine: null,
        },
      ],
      scheduledPublishAtIst: "2026-12-27 18:23 IST (+23m jitter)",
    },
    {
      episodeId: "ep-2026-1226-dead-reckoning-clockmakers",
      title: "How 18th-Century Sea Clocks Solved the Longitude Crisis",
      profileId: "history_psych_stories",
      profileLabel: "Untold History & Psychology Stories",
      languageCode: "en-US",
      stage:
        episodeStageOverrides.get("ep-2026-1226-dead-reckoning-clockmakers") ??
        "awaiting_ticket",
      formats: {
        longForm16x9: {
          resolution: "1920x1080",
          fps: 60,
          durationSec: 612,
          lufs: -14.1,
          truePeakDbtp: -1.4,
        },
        short9x16: {
          resolution: "1080x1920",
          fps: 60,
          durationSec: 56,
          captionMaxY: 1210,
          safeZoneStatus: "PASS (y <= 1248, x in [120, 780])",
        },
      },
      artifactSha256:
        "3c59dc048e8850243be8079a5c74d07978e2c52b58f77e3d65f861f12d4b8c19",
      syntheticMediaDisclosure: {
        containsRealisticSyntheticMedia: true,
        youtubeContainsSyntheticMedia: true,
        instagramIsAiGenerated: true,
        c2paMetadataPreserved: true,
        rationale:
          "Contains dramatic illustrated historical portrait scenes with realistic lighting; auto-flagged containsSyntheticMedia=true & is_ai_generated=true per GATE-DISCLOSURE.",
      },
      visualGrammars: [
        "animated_map",
        "archival_broll",
        "parallax_25d",
        "archify_choreography",
      ],
      qaLayers: [
        {
          layer: 1,
          gateId: "GATE-QA-L1",
          title: "HyperFrames Strict DOM, Contrast & Shorts Safe-Zone",
          passed: true,
          summary: "0 JS errors, WCAG AA >= 8.1:1, Natural Earth offline TopoJSON",
          metrics: "caption_y_max=1210px (<=1248px), 0 external map tile fetches",
        },
        {
          layer: 2,
          gateId: "GATE-QA-L2",
          title: "Snapshot Visual Sheet & Cut-Seam Inspection",
          passed: true,
          summary: "18 beat sheets verified; text-behind-subject cutout clean",
          metrics: "0 seam flashes, 0 clipped archival plates",
        },
        {
          layer: 3,
          gateId: "GATE-QA-L3",
          title: "FFprobe Container & Two-Pass EBU R128 Mastering",
          passed: true,
          summary: "H.264 yuv420p CFR 60fps + AAC-LC 48kHz 192kbps + moov faststart",
          metrics: "I=-14.1 LUFS, TP=-1.4 dBTP, max_silence=0.19s",
        },
        {
          layer: 4,
          gateId: "GATE-DISCLOSURE",
          title: "Synthetic-Media Rubric & C2PA Metadata Integrity",
          passed: true,
          summary: "Auto-enabled YT containsSyntheticMedia & IG is_ai_generated",
          metrics: "containsSyntheticMedia=true, is_ai_generated=true",
        },
        {
          layer: 5,
          gateId: "GATE-ORIGINALITY",
          title: "4-Tier bge-m3 Dedup, 8-Gram Overlap & pHash Rotation",
          passed: true,
          summary: "4 distinct visual grammars; 3 registrable source domains",
          metrics: "L3_cosine=0.33 (<0.82), 8gram=3.1% (<=15%), pHash_min=27",
        },
      ],
      licenseLedger: [
        {
          assetId: "vox-kokoro-hist-02",
          role: "voice",
          sourceOrModel: "Kokoro-82M-ONNX (0.60 bm_george + 0.40 af_bella)",
          licenseCode: "Apache-2.0",
          commercialCleared: true,
          shareAlikeRequired: false,
          sha256Prefix: "a82f1903bc44",
          attributionLine: null,
        },
        {
          assetId: "arch-smithsonian-h4",
          role: "archival",
          sourceOrModel: "Smithsonian Open Access — Marine Chronometer Plate",
          licenseCode: "CC0",
          commercialCleared: true,
          shareAlikeRequired: false,
          sha256Prefix: "f0912bc7782a",
          attributionLine: null,
        },
        {
          assetId: "sfx-openverse-bell",
          role: "music",
          sourceOrModel: "FreePD Maritime Score (CC0) + Openverse Ship Bell (CC-BY-4.0)",
          licenseCode: "CC-BY-4.0",
          commercialCleared: true,
          shareAlikeRequired: false,
          sha256Prefix: "55d81c03ee91",
          attributionLine:
            'SFX: "Ship Brass Bell" via Openverse (CC BY 4.0)',
        },
      ],
      scheduledPublishAtIst: "2026-12-28 20:31 IST (+31m jitter)",
    },
    {
      episodeId: "ep-2026-1226-orbital-elevator-ep04",
      title: "Tether Zero, Ep. 04: The Counterweight Quarantine",
      profileId: "scifi_original_shorts",
      profileLabel: "Original Sci-Fi & Speculative Shorts",
      languageCode: "en-US",
      stage:
        episodeStageOverrides.get("ep-2026-1226-orbital-elevator-ep04") ??
        "rendered",
      formats: {
        longForm16x9: {
          resolution: "1920x1080",
          fps: 60,
          durationSec: 510,
          lufs: -13.9,
          truePeakDbtp: -1.2,
        },
        short9x16: {
          resolution: "1080x1920",
          fps: 60,
          durationSec: 58,
          captionMaxY: 1180,
          safeZoneStatus: "PASS (y <= 1248, x in [120, 780])",
        },
      },
      artifactSha256:
        "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
      syntheticMediaDisclosure: {
        containsRealisticSyntheticMedia: true,
        youtubeContainsSyntheticMedia: true,
        instagramIsAiGenerated: true,
        c2paMetadataPreserved: true,
        rationale:
          "Cinematic sci-fi environments & consistent Character Sheet protagonists; synthetic-media disclosure enabled by default.",
      },
      visualGrammars: [
        "parallax_25d",
        "procedural_3d",
        "hyperframes_kinetic",
      ],
      qaLayers: [
        {
          layer: 1,
          gateId: "GATE-QA-L1",
          title: "HyperFrames Strict DOM, Contrast & Shorts Safe-Zone",
          passed: true,
          summary: "Seamless grammatical loop verified (Beat N -> Beat 0)",
          metrics: "caption_y_max=1180px (<=1248px), seamless_loop=true",
        },
        {
          layer: 2,
          gateId: "GATE-QA-L2",
          title: "Snapshot Visual Sheet & Cut-Seam Inspection",
          passed: true,
          summary: "Character Sheet SHA-256 reference continuity passed",
          metrics: "Lore state: CONTINUITY_AUDIT -> PASS",
        },
        {
          layer: 3,
          gateId: "GATE-QA-L3",
          title: "FFprobe Container & Two-Pass EBU R128 Mastering",
          passed: true,
          summary: "H.264 yuv420p CFR 60fps + AAC-LC 48kHz 192kbps + moov faststart",
          metrics: "I=-13.9 LUFS, TP=-1.2 dBTP",
        },
        {
          layer: 4,
          gateId: "GATE-DISCLOSURE",
          title: "Synthetic-Media Rubric & C2PA Metadata Integrity",
          passed: true,
          summary: "YT containsSyntheticMedia=true & IG is_ai_generated=true",
          metrics: "C2PA metadata preserved",
        },
        {
          layer: 5,
          gateId: "GATE-ORIGINALITY",
          title: "Air-Gapped Lore Bible Originality & Rotation Check",
          passed: true,
          summary: "100% creator-owned Postgres Lore Bible IP (0 scraped feeds)",
          metrics: "L3_cosine=0.29 (<0.82), pHash_min=31",
        },
      ],
      licenseLedger: [
        {
          assetId: "char-sheet-mira-v1",
          role: "illustration",
          sourceOrModel: "Profile 3 Canon Character Sheet (SDXL-Lightning OpenRAIL++-M)",
          licenseCode: "ORIGINAL",
          commercialCleared: true,
          shareAlikeRequired: false,
          sha256Prefix: "91ac0442ef71",
          attributionLine: null,
        },
      ],
      scheduledPublishAtIst: "2026-12-29 21:18 IST (+18m jitter)",
    },
  ];

  return {
    generatedAtIst: "2026-12-26 21:45 IST",
    tierMode: allowCloudAi ? "pro_monetized" : "free_local",
    allowCloudAi,
    tailscaleServeEndpoint: "https://jarvis.tailnet.ts.net:8443",
    tailscaleFunnelEnabled: false,
    gpuStatus: {
      host: "jarvis (ASUS TUF A15 · RTX 3060 6 GB)",
      inBlackoutWindow: false,
      hardBlackoutIst: "01:00–05:00 IST",
      softBlackoutIst: "06:20–06:45 IST",
      primaryRenderWindowIst: "05:15–06:15 IST",
      vramUsedMib: 0,
      vramCeilingMib: 6144,
      nvmlPreflightLimitMib: 1500,
      flockPath: "/run/gpu-arbiter/gpu.lock",
      executionDefault: "CPU-first (0 MiB VRAM / 0 SEC-64 PIDs)",
    },
    nvmeHealth: {
      freeGb: 184.6,
      totalGb: 512.0,
      hardStopThresholdGb: 25,
      tempPurgeDays: 7,
      status: "HEALTHY",
    },
    reviewQueue: baseReviewQueue,
    concepts: [
      {
        conceptId: "cluster-ep-zero-trust-containers",
        sourceKind: "cluster",
        channelProfileId: "tech_ai_explainers",
        title: "Why AI Coding Agents Need Network-None Sandboxes & Per-IP Proxies",
        summary:
          "3 verified engineering sources comparing Docker network_mode: none vs. host-networked agents and Squid source-IP ACL isolation.",
        sourceCount: 3,
        freshnessLabel: "2h ago",
        predictedReward: 0.89,
        sourceUrls: [
          "https://docs.docker.com/engine/network/",
          "https://news.ycombinator.com/",
        ],
        tags: ["docker", "zero-trust", "ai-agents"],
      },
      {
        conceptId: "cluster-nvenc-silicon-vs-cuda",
        sourceKind: "cluster",
        channelProfileId: "tech_ai_explainers",
        title: "The Hidden Fixed-Function Video Silicon Inside a 6 GB Laptop GPU",
        summary:
          "Primary NVIDIA NVENC & Apple VideoToolbox specs explaining why hardware CFR 60fps encoding beats raw shader loops.",
        sourceCount: 4,
        freshnessLabel: "5h ago",
        predictedReward: 0.86,
        sourceUrls: ["https://developer.nvidia.com/"],
        tags: ["gpu", "nvenc", "video-pipeline"],
      },
      {
        conceptId: "vault-2026-gepa-vs-grpo",
        sourceKind: "techradar_vault",
        channelProfileId: "tech_ai_explainers",
        title: "Why Reflective Prompt Evolution (GEPA) Beats Online RL With 35x Fewer Rollouts",
        summary:
          "Verified TechRadarBrain note (excluding Clippings/) analyzing ICLR 2026 GEPA trace optimization vs. weight-space GRPO.",
        sourceCount: 2,
        freshnessLabel: "Vault Verified",
        predictedReward: 0.91,
        sourceUrls: ["https://arxiv.org/abs/2507.19457"],
        tags: ["rl", "gepa", "slm"],
      },
      {
        conceptId: "cluster-harrison-h4-chronometer",
        sourceKind: "cluster",
        channelProfileId: "history_psych_stories",
        title: "How One Self-Taught Carpenter Beat Royal Astronomers to Solve Longitude",
        summary:
          "Smithsonian CC0 plates + Library of Congress maritime logs detailing John Harrison's H4 marine watch.",
        sourceCount: 3,
        freshnessLabel: "6h ago",
        predictedReward: 0.84,
        sourceUrls: ["https://www.si.edu/openaccess"],
        tags: ["history", "engineering", "smithsonian-cc0"],
      },
      {
        conceptId: "lore-tether-zero-ep05",
        sourceKind: "lore_bible",
        channelProfileId: "scifi_original_shorts",
        title: "Tether Zero, Ep. 05: The Silent Climber at 35,786 km",
        summary:
          "Air-gapped Postgres Lore Bible arc continuing Commander Mira's counterweight quarantine (Character Sheet SHA-256 pinned).",
        sourceCount: 1,
        freshnessLabel: "Canon Ready",
        predictedReward: 0.87,
        sourceUrls: [],
        tags: ["tether-zero", "hard-scifi", "air-gapped"],
      },
    ],
    recentJobs: [
      {
        jobId: "job_20261231_01",
        episodeId: "ep-2026-1226-zero-trust-sandboxes",
        channelProfileId: "tech_ai_explainers",
        sourceKind: "cluster",
        conceptTitle:
          "Why AI Agents Need Network-None Sandboxes & Per-IP Squid Proxies",
        status: "review_ready",
        currentStage: "qa_vlm",
        selectedHookIdx: 0,
        createdAtIso: "2026-12-30T19:15:00Z",
      },
      {
        jobId: "job_20261231_02",
        episodeId: "ep-2026-1226-orbital-elevator-ep04",
        channelProfileId: "scifi_original_shorts",
        sourceKind: "lore_bible",
        conceptTitle: "Tether Zero, Ep. 04: The Counterweight Quarantine",
        status: "running",
        currentStage: "render_60fps",
        selectedHookIdx: 2,
        createdAtIso: "2026-12-31T01:40:00Z",
      },
    ],
    rlStatus: {
      layer1BanditMode: "Contextual LinUCB + Thompson Sampling (48-dim)",
      layer1ExplorationFloorPct: 20,
      layer1TrackedArms: 18,
      layer2ReflexionMemories: 34,
      layer2GepaPolicyVersion: "director-prompts-v1.3",
      layer2LastEvalWinRatePct: 64.5,
      layer3PreferencePairs: 48,
      layer3OrpoThresholdPairs: 150,
      layer3ActiveModelTag: "qwen3.5:4b (base · collecting pairs for ORPO v1)",
    },
    profiles: [
      {
        profileId: "tech_ai_explainers",
        displayName: "Tech & AI Visual Explainers",
        languageCode: "en-US",
        niche: "Systems breakdowns, AI architecture deep dives, security & engineering case studies",
        sourcingMode:
          "HN Firebase, GitHub Releases, arXiv (<=1/3s), OpenAlex, Crossref, HF Papers + Read-Only TechRadarBrain Vault (excludes Clippings/)",
        voiceBlend: "0.65 * af_heart + 0.35 * am_michael (Kokoro-82M Apache 2.0)",
        warmupCadence: {
          maxPerDay: 1,
          maxPerWeek: 4,
          jitterMinutes: "±15–45m random offset",
          autopublishEnabled: false,
        },
        loreBibleStatus: null,
        recentGrammarHistory: [
          {
            episodeId: "ep-2026-1226-zero-trust-sandboxes",
            publishedDate: "2026-12-26",
            sequence: ["archify_choreography", "parallax_25d", "hyperframes_kinetic"],
            pHashMinHamming: 22,
          },
          {
            episodeId: "ep-2026-1223-nvenc-silicon-blocks",
            publishedDate: "2026-12-23",
            sequence: ["parallax_25d", "hyperframes_kinetic", "archify_choreography"],
            pHashMinHamming: 25,
          },
          {
            episodeId: "ep-2026-1220-pgvector-hnsw-internals",
            publishedDate: "2026-12-20",
            sequence: ["hyperframes_kinetic", "archify_choreography", "procedural_3d"],
            pHashMinHamming: 29,
          },
        ],
      },
      {
        profileId: "history_psych_stories",
        displayName: "Untold History & Psychology Stories",
        languageCode: "en-US",
        niche: "Forgotten historical engineering crises, behavioral experiments, archival essays",
        sourcingMode:
          "Smithsonian CC0, Library of Congress (<=15/min), PubMed OA Commercial, OWID/World Bank, Wikimedia Core REST leads",
        voiceBlend: "0.60 * bm_george + 0.40 * af_bella (Kokoro-82M Apache 2.0)",
        warmupCadence: {
          maxPerDay: 1,
          maxPerWeek: 3,
          jitterMinutes: "±20–45m random offset",
          autopublishEnabled: false,
        },
        loreBibleStatus: null,
        recentGrammarHistory: [
          {
            episodeId: "ep-2026-1226-dead-reckoning-clockmakers",
            publishedDate: "2026-12-26",
            sequence: ["animated_map", "archival_broll", "parallax_25d", "archify_choreography"],
            pHashMinHamming: 27,
          },
          {
            episodeId: "ep-2026-1222- Hawthorne-effect-myth",
            publishedDate: "2026-12-22",
            sequence: ["archival_broll", "hyperframes_kinetic", "parallax_25d"],
            pHashMinHamming: 24,
          },
        ],
      },
      {
        profileId: "scifi_original_shorts",
        displayName: "Original Sci-Fi & Speculative Shorts",
        languageCode: "en-US",
        niche: "Serialized hard-sci-fi micro-cinema & anthology worldbuilding (Tether Zero canon)",
        sourcingMode:
          "100% Air-Gapped Local Postgres + pgvector Lore Bible (0 external RSS/web feeds)",
        voiceBlend: "0.55 * af_bella + 0.45 * bm_lewis + multi-speaker dialogue",
        warmupCadence: {
          maxPerDay: 1,
          maxPerWeek: 5,
          jitterMinutes: "±15–35m random offset",
          autopublishEnabled: false,
        },
        loreBibleStatus:
          "AIR-GAPPED ACTIVE · 42 Canon Entities · 4 Character Sheets SHA-256 Pinned · State: CONTINUITY_AUDIT PASS",
        recentGrammarHistory: [
          {
            episodeId: "ep-2026-1226-orbital-elevator-ep04",
            publishedDate: "2026-12-26",
            sequence: ["parallax_25d", "procedural_3d", "hyperframes_kinetic"],
            pHashMinHamming: 31,
          },
          {
            episodeId: "ep-2026-1224-orbital-elevator-ep03",
            publishedDate: "2026-12-24",
            sequence: ["hyperframes_kinetic", "parallax_25d", "archify_choreography"],
            pHashMinHamming: 26,
          },
        ],
      },
    ],
    analytics: {
      youtubeByContentType: [
        {
          contentType: "VIDEO_ON_DEMAND",
          label: "YouTube Long-Form (16:9 · 6–15m)",
          views28d: 84_200,
          avgViewPercentage: 54.8,
          avgViewDurationSec: 342,
          rpmUsd: 9.45,
          subscribersGained: 1_290,
          retentionCurvePct: [100, 84, 73, 66, 61, 57, 53, 49],
        },
        {
          contentType: "SHORTS",
          label: "YouTube Shorts (9:16 · <=59s Claim-Free)",
          views28d: 312_500,
          avgViewPercentage: 96.4,
          avgViewDurationSec: 46,
          rpmUsd: 0.19,
          subscribersGained: 2_840,
          retentionCurvePct: [100, 95, 92, 90, 89, 88, 91, 96],
        },
      ],
      instagramReelsUnified: [
        {
          episodeId: "ep-2026-1223-nvenc-silicon-blocks",
          title: "Your Laptop GPU's Hidden Video Silicon Block",
          views: 128_400,
          reach: 94_100,
          reelsSkipRatePct: 16.2,
          avgWatchTimeSec: 41.5,
          saveShareRatePct: 6.8,
        },
        {
          episodeId: "ep-2026-1222-hawthorne-effect-myth",
          title: "The Psychology Textbook Study That Never Happened",
          views: 96_800,
          reach: 75_300,
          reelsSkipRatePct: 18.9,
          avgWatchTimeSec: 48.2,
          saveShareRatePct: 7.4,
        },
        {
          episodeId: "ep-2026-1224-orbital-elevator-ep03",
          title: "Tether Zero Ep. 03 — Geosynchronous Snap",
          views: 74_900,
          reach: 58_600,
          reelsSkipRatePct: 14.5,
          avgWatchTimeSec: 53.0,
          saveShareRatePct: 8.1,
        },
      ],
      banditRewards: [
        {
          dimensionType: "hook_archetype",
          dimensionKey: "contrarian_hardware_benchmark_0_2s",
          platform: "instagram_reel",
          sampleCount: 14,
          ewmaRetention: 0.94,
          ewmaSaveSharePct: 7.2,
          ewmaSkipRate3sPct: 15.8,
          compositeReward: 0.89,
          allocationMode: "80% Exploit",
        },
        {
          dimensionType: "visual_grammar_mix",
          dimensionKey: "archify_60fps + parallax_25d + text_behind_subject",
          platform: "youtube_long",
          sampleCount: 9,
          ewmaRetention: 0.56,
          ewmaSaveSharePct: 5.4,
          ewmaSkipRate3sPct: null,
          compositeReward: 0.85,
          allocationMode: "80% Exploit",
        },
        {
          dimensionType: "topic_cluster",
          dimensionKey: "forgotten_maritime_navigation_engineering",
          platform: "youtube_short",
          sampleCount: 4,
          ewmaRetention: 0.91,
          ewmaSaveSharePct: 6.9,
          ewmaSkipRate3sPct: 17.4,
          compositeReward: 0.81,
          allocationMode: "20% Explore",
        },
      ],
    },
    securityControls: [
      {
        id: "VSEC-01 / VSEC-02",
        zone: "Z0 / Z4",
        title: "Zero Inbound Exposure & Loopback 127.0.0.1:18000–18999 Only",
        status: "ENFORCED",
        verification: "Tailscale Funnel PERMANENTLY OFF; Serve :8443 -> 127.0.0.1:18300",
      },
      {
        id: "VSEC-05 / VSEC-21",
        zone: "Z1",
        title: "Dedicated vi-squid (10.250.20.2) Per-Client ACLs + DNS-Pinned SSRF Guard",
        status: "ENFORCED",
        verification: "Disjoint 10.250.20.0/24; blocks RFC1918, Tailscale CGNAT, metadata",
      },
      {
        id: "VSEC-06 / VSEC-36",
        zone: "Z2",
        title: "No-Network Sandboxes (vi-intake-parser, vi-clamav, vi-renderer)",
        status: "ENFORCED",
        verification: "network_mode: none, 0 host Chrome (check_host.sh #14), fail-closed clamd",
      },
      {
        id: "VSEC-07 / VSEC-08 / VSEC-34",
        zone: "Z2–Z6",
        title: "Non-Root 1000:1000, cap_drop ALL, Read-Only Rootfs, @sha256 Digests, Falco",
        status: "ENFORCED",
        verification: "30/40-vi-rules.yaml + direct /usr/lib/postgresql/18/bin/pg_isready",
      },
      {
        id: "VSEC-10 / VSEC-12",
        zone: "Z3 / Z3-Pub",
        title: "0600 Docker Secrets & Least-Privilege Postgres 18 Roles + pgaudit",
        status: "ENFORCED",
        verification: "OAuth tokens mounted ONLY in vi-publisher (role vi_publisher)",
      },
      {
        id: "VSEC-16 / VSEC-19",
        zone: "Z3",
        title: "CaMeL Tool-Less Reader / Deterministic Writer + Safetensors/ONNX/GGUF Only",
        status: "ENFORCED",
        verification: "import-linter contracts + HF_HUB_OFFLINE=1 + 0 pickle/ckpt",
      },
      {
        id: "VSEC-24",
        zone: "Z4",
        title: "vi-web Host Allowlist (400), CSRF Origin (403), Tailscale Login & Nonce CSP",
        status: "ENFORCED",
        verification: "Per-request 144-bit CSP nonce, no unsafe-eval, constant-time Mac token",
      },
      {
        id: "VSEC-28",
        zone: "Z1 / Z3",
        title: "Tier 2 Cloud AI Gate (VI_ALLOW_CLOUD_AI=false Default)",
        status: allowCloudAi ? "ENFORCED" : "FAIL_CLOSED_OFF",
        verification: allowCloudAi
          ? "Tier 2 cloud-ai profile explicitly enabled with per-episode USD cap"
          : "Cloud adapters unregistered; allow_cloud_ai.txt empty",
      },
      {
        id: "VSEC-30 / VSEC-32",
        zone: "CI / Host",
        title: "Approved Dependency Gate & Semgrep / Gitleaks / Trivy / Hadolint Suite",
        status: "ENFORCED",
        verification: "approved_deps.yaml + .npmrc ignore-scripts=true",
      },
      {
        id: "VSEC-35 / VSEC-38",
        zone: "Z3-Pub",
        title: "Single-Use Confirmation Ticket + Read-Only MP4 SHA-256 Tamper Seal",
        status: "ENFORCED",
        verification: "1-byte MP4 drift aborts upload before opening socket + CRITICAL alert",
      },
      {
        id: "VSEC-39",
        zone: "Z3",
        title: "Commercial License & Zero Content-ID Enforcer",
        status: "ENFORCED",
        verification: "Hard-blocks OmniVoice, F5-TTS, MusicGen, Pixabay Audio, FLUX.1-dev, CC BY-SA",
      },
      {
        id: "VSEC-40",
        zone: "Z6",
        title: "TUF GPU Coexistence Arbiter (Blackout + NVML + flock)",
        status: "ENFORCED",
        verification: "01:00–05:00 & 06:20–06:45 IST blackout; passive Ollama wait",
      },
    ],
    squidEgress: [
      {
        service: "vi-bot",
        staticIp: "10.250.20.10",
        allowlistFile: "allow_telegram.txt",
        domainCount: 1,
        exampleDomains: "api.telegram.org",
        active: true,
      },
      {
        service: "vi-fetcher",
        staticIp: "10.250.20.11",
        allowlistFile: "allow_stories.txt",
        domainCount: 18,
        exampleDomains: "hacker-news.firebaseio.com, export.arxiv.org, api.openalex.org, api.si.edu",
        active: true,
      },
      {
        service: "vi-media-fetch",
        staticIp: "10.250.20.12",
        allowlistFile: "allow_media.txt",
        domainCount: 10,
        exampleDomains: "commons.wikimedia.org, images-api.nasa.gov, api.openverse.org, api.pexels.com",
        active: true,
      },
      {
        service: "vi-publisher",
        staticIp: "10.250.20.13",
        allowlistFile: "allow_publish.txt",
        domainCount: 4,
        exampleDomains: "oauth2.googleapis.com, www.googleapis.com, graph.facebook.com, rupload.facebook.com",
        active: true,
      },
      {
        service: "vi-cloud-ai",
        staticIp: "10.250.20.14",
        allowlistFile: "allow_cloud_ai.txt",
        domainCount: allowCloudAi ? 2 : 0,
        exampleDomains: allowCloudAi
          ? "generativelanguage.googleapis.com, api.higgsfield.ai"
          : "(empty by default — VSEC-28 fail-closed)",
        active: allowCloudAi,
      },
      {
        service: "vi-clamav-update",
        staticIp: "10.250.20.15",
        allowlistFile: "allow_clamav.txt",
        domainCount: 1,
        exampleDomains: "database.clamav.net",
        active: true,
      },
    ],
    oauthTokens: [
      {
        provider: "Google YouTube Data/Analytics v3",
        secretMount: "/run/secrets/yt_refresh_token (vi-publisher ONLY)",
        mode: "Production Verified App (watch 7d expiry if switched to Testing)",
        ttlRemainingDays: 180,
        autoRefreshThresholdDays: 14,
        healthy: true,
      },
      {
        provider: "Meta Instagram Graph v27.0",
        secretMount: "/run/secrets/ig_access_token (vi-publisher ONLY)",
        mode: "Long-Lived 60-Day Token (auto-refresh scheduled at Day 45)",
        ttlRemainingDays: 52,
        autoRefreshThresholdDays: 15,
        healthy: true,
      },
    ],
  };
}
