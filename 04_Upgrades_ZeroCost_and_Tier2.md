# 04 — Upgradation Plan: Zero-Cost Studio Upgrades & Tier 2 Monetized Adapters

**As of 2026-12-25.** Dedicated upgradation roadmap capturing:
- **Part A — Tier 1 (\$0 API Cost) Studio-Grade Upgrades:** Ten verified, commercial-safe (`VSEC-39`) upgrades running strictly on **MacBook Air M4 (16 GB)** + **ASUS TUF A15 (`jarvis`, RTX 3060 6 GB / 16 GB RAM)** + **Antigravity** to maximize 3-second retention, visual craft, audio feel, and distribution reach before spending a dollar on cloud APIs.
- **Part B — Tier 2 (`pro_monetized`, `VI_ALLOW_CLOUD_AI=true`) Upgrades:** Post-monetization cloud adapters — including **Higgsfield AI (`api.higgsfield.ai`)** — wired behind our existing adapter `Protocol`s and isolated inside `vi-cloud-ai` (`10.250.20.14`).

> **Companion Specs:** [01_Idea_Monetization_and_Story_Pipeline.md](01_Idea_Monetization_and_Story_Pipeline.md) · [02_Architecture_Security_and_Networking.md](02_Architecture_Security_and_Networking.md) · [03_Media_Tier_Matrix_and_Plugins.md](03_Media_Tier_Matrix_and_Plugins.md) · [05_Upgrades_Local_SLM_Studio_Quality.md](05_Upgrades_Local_SLM_Studio_Quality.md) · [2026-12-25-vi-automation-00-overview.md](docs/superpowers/plans/2026-12-25-vi-automation-00-overview.md)

---

## Part A — Tier 1 (\$0 API Cost) Studio-Grade Upgrades

Every item below is **\$0 variable API cost**, verified **commercial-safe (`VSEC-39`)**, offline-capable inside `network_mode: none` (`vi-renderer` / `vi-voice`), and sized for 16 GB RAM / 6 GB VRAM coexistence with `TechRadarBrain`.

### A.1 Visual Production Upgrades

| # | Upgrade | Engines / Libraries (Verified Licenses) | Target Profiles | Target Phase | Concrete Implementation Hook |
|---|---|---|---|---|---|
| **U1** | **Vox / Johnny Harris Animated Maps** | **Natural Earth** vector geodata (**Public Domain / CC0**) + **D3-Geo** (**ISC**) / **MapLibre GL** (**BSD 3-Clause**) bundled offline inside HyperFrames HTML+GSAP | *Untold History & Psych*, *Tech & AI Explainers* | Phase 4 | Add `VisualGrammar.ANIMATED_MAP` + offline TopoJSON bundle under `packages/media-runner/assets/geo/`; zero map-tile network fetches (`VSEC-06` safe). |
| **U2** | **Text-Behind-Subject & Magazine Depth Layering** | HyperFrames built-in **`remove-background`** (`u2net` 168 MB local matte) + **Depth Anything V2 Small (24.8M, Apache 2.0 ONLY)** 2.5D WebGL parallax | All 3 Profiles | Phase 4 | Sandwich giant kinetic typography/glow behind foreground cutouts over depth-displaced backgrounds; hard-block `Depth Anything V2 Base/Large/Giant` (`CC-BY-NC`). |
| **U3** | **3Blue1Brown / Veritasium Procedural Visuals** | **Manim Community** (**MIT**) + **Three.js / GLSL Shaders** (**MIT**, existing `threejs` & `shader-dev` skills) | *Tech & AI Explainers*, *Original Sci-Fi Shorts* | Phase 4 | Render mathematical/neural/physics/HUD animations as lossless ProRes/MP4 clips and mount inside HyperFrames via `<video class="clip">` (runs CPU-safe in Docker or Metal GPU on M4). |
| **U4** | **Per-Channel Cinematic Film Look & Visual Unification** | HyperFrames built-in **`media-treatment`** + **`grade-compare`** + **`style-sampling`** | All 3 Profiles | Phase 4 | Apply a consistent per-profile color LUT, subtle film grain, vignette, and light-leak pass across mixed Nano Banana, Smithsonian archival, and Archify clips so every episode shares cohesive brand color grading. |
| **U5** | **Commercial-Safe Character & Prop Consistency** | **Mac:** Antigravity **Nano Banana (`image-generator`)** multi-reference editing from a canonical 3-angle Character Sheet PNG<br>**TUF opt-in GPU:** Standard **IP-Adapter (non-FaceID)** on **SDXL-Lightning** (**OpenRAIL++-M + MIT/Apache 2.0**) | *Original Sci-Fi Shorts*, recurring *History* figures | Phase 3 & 6 | Store immutable character sheet SHA-256 paths in the Profile 3 Postgres Lore Bible. **Permanently ban** `PuLID`, `InsightFace`, `IP-Adapter-FaceID`, and `IP-Adapter-FLUX` (`VSEC-39` Non-Commercial traps!). |

---

### A.2 Audio & Pacing Upgrades (Eliminate "AI Slop" Audio Tells)

| # | Upgrade | Engines / Libraries (Verified Licenses) | Target Profiles | Target Phase | Concrete Implementation Hook |
|---|---|---|---|---|---|
| **U6** | **Signature Blended Channel Voice & Multi-Speaker Dialogue** | **`kokoro-onnx` (Kokoro-82M, Apache 2.0)** voice-embedding blending + opt-in TUF **Chatterbox TTS (MIT)** emotion control (`exaggeration` / `cfg_weight`) | All 3 Profiles | Phase 1 & 4 | Blend two Kokoro voice embeddings per channel profile (e.g., `0.65 * af_heart + 0.35 * af_bella`) so the channel has a unique non-stock narrator voice; assign distinct speaker voices to dialogue/historical quotes via `StoryBeat.speaker_id`. |
| **U7** | **Beat-Synced Cuts, Tight Silence Trimming & Procedural Foley Bus** | HyperFrames built-in **`beats`** analyzer + **Openverse (`cc0,by`)** / curated **CC0** micro-SFX library + FFmpeg silence compression | All 3 Profiles | Phase 4 | Snap scene cuts, Archify transitions, and emphasis captions to detected musical downbeats on FreePD / `ACE-Step 1.5` (MIT) scores; auto-tighten dead narration pauses (`> 0.35s` → `0.15–0.25s`); layer subtle whooshes/risers/hits ducked under narration prior to two-pass `-14 LUFS` mastering. |

---

### A.3 Retention, Packaging & Free Distribution Multipliers

| # | Upgrade | Mechanism / Plugin | Target Platforms | Target Phase | Concrete Implementation Hook |
|---|---|---|---|---|---|
| **U8** | **Automated 3-Second Hook, Pattern-Interrupt & Seamless Loop Linter** | Deterministic `StorySpec` pre-render validator in `src/vi_automation/compliance/pacing.py` | YouTube Shorts, Instagram Reels, YouTube Long-Form | Phase 1 & 3 | Enforce before rendering: **(a)** `0.0–1.5s` mandatory visual motion + curiosity gap (reject filler intros), **(b)** mandatory visual-grammar or camera/SFX pattern interrupt every `4–7s` (Shorts) / `15–25s` (Long-Form), and **(c)** optional `seamless_loop: true` ending line for Shorts/Reels that grammatically loops straight into Beat 0 word 1 (boosts >100% AVP). |
| **U9** | **Multi-Variant Thumbnail A/B Pack (YouTube Test & Compare)** | FFmpeg sharpness/contrast keyframe scorer + **Canva MCP (`canva-thumbnail-maker`)** | YouTube Long-Form & Shorts | Phase 4 | Auto-extract top keyframes from rendered MP4 and generate **3 distinct thumbnail variants** (*Curiosity Gap*, *Bold Stat/Diagram*, *Dramatic Contrast*) ready for YouTube's free native **Test & Compare** A/B testing. |
| **U10** | **Zero-Cost Distribution Multipliers (Chapters, Multi-Lang SRTs, IG Carousels)** | `StorySpec` beat timestamps + local Ollama/Antigravity `.srt` translation + **Canva MCP (`canva-instagram-post`)** + Archify still SVGs | YouTube + Instagram | Phase 5 & 7 | **(a)** Auto-emit YouTube timestamped Chapters + `VSEC-39` attribution lines in descriptions; **(b)** translate English `.srt` into Spanish/Portuguese/Hindi/Telugu offline and upload via YouTube Captions API (global discovery with zero video re-render); **(c)** auto-generate a companion Instagram **Carousel** from Archify `.still.svg` + Nano Banana keyframes for every Long-Form episode. |

---

## Part B — Tier 2 (`pro_monetized`) Cloud Upgradation Pack (Post-Monetization)

All Tier 2 adapters remain **disabled and unregistered by default (`VI_ALLOW_CLOUD_AI=false`, `VSEC-28`)**, run strictly inside the isolated **`vi-cloud-ai` (`10.250.20.14`)** container under Compose profile `--profile cloud-ai`, and enforce per-episode USD spend caps.

### B.1 Higgsfield AI (`HiggsfieldMotionClipAdapter`) — New Tier 2 Cinema Video Option

Primary-source verified (`docs.higgsfield.ai` / `open.higgsfield.ai` / `higgsfield.ai`):

| Dimension | Verified Specification & Integration Design |
|---|---|
| **Role in Pipeline** | Optional drop-in `MotionClipEngine` adapter (`HiggsfieldMotionClipAdapter`) for **2–4 selective 5-second cinematic hero shots per video** (especially *Original Sci-Fi Shorts* camera motion & *Untold History* dramatic recreations), composited inside HyperFrames alongside Archify + kinetic typography. |
| **API Endpoint & Auth** | Base URL **`https://api.higgsfield.ai`** (`POST /{provider}/{model-version}/text-to-video` & image-to-video, `Authorization: Key <key>` stored exclusively in `secrets/higgsfield_api_key`, `0600`, mounted ONLY in `vi-cloud-ai`). |
| **Squid Egress Rule (`VSEC-05`)** | Add single exact hostname **`api.higgsfield.ai`** to `infra/squid/allow_cloud_ai.txt` (reachable ONLY from `vi-cloud-ai` IP `10.250.20.14`, disabled while `VI_ALLOW_CLOUD_AI=false`). |
| **Billing & Safety Cap** | Standalone **prepaid USD pay-as-you-go balance** (separate from web subscription credits, zero monthly commitment, hard-stops automatically at \$0). Rates: ~**\$0.023–\$0.05/s** (Happy Wan, Kling Preview) up to **\$0.08–\$0.15+/s** (Seedance 2.5/2.6 1080p–4K). |
| **Commercial Rights & Guardrails (`VSEC-39`)** | **Developer API outputs are owned by the user with commercial rights** for monetized YouTube/Instagram channels (verify underlying third-party model clauses per selected endpoint). **Permanently block Free/Lite web tiers** (watermarked + non-commercial). Automatically triggers `status.containsSyntheticMedia: true` (YouTube) and `is_ai_generated: true` (Instagram) on photorealistic shots. **Privacy rule:** never send private `TechRadarBrain` personal notes to Higgsfield (standard non-enterprise terms permit model-improvement use). |

### B.2 Full Tier 2 Monetized Adapter Lineup (Phase 8 Switch)

| Stage | Tier 1 (\$0 Default) | Tier 2 (`VI_ALLOW_CLOUD_AI=true`) | Est. Cost / 60s Short |
|---|---|---|---|
| **Scripting & Deep Research** | Antigravity / TUF `qwen3.5:4b` | `gemini-4-neon` + `deep-research-preview-04-2026` | \$0.02–\$0.08 |
| **Voiceover** | `kokoro-onnx` (blended) / `Chatterbox` (MIT) | `gemini-3.8-flash-tts` OR ElevenLabs Starter+ | \$0.02–\$0.10 |
| **Music** | `ACE-Step 1.5` (MIT) / FreePD CC0 | `lyria-4` (48 kHz WAV, SynthID + C2PA, claim-free) | \$0.10 / song |
| **Hero Stills & RGBA Cutouts** | Antigravity Nano Banana / TUF `SDXL-Lightning` & `FLUX.1-schnell` | `gemini-nano-banana-3` (1K–8K transparent RGBA / layered SVG) | \$0.05–\$0.20 |
| **Selective Cinematic Hero Clips (2–4 shots × 5s)** | Depth Anything V2 Small (2.5D parallax) + Archify + Manim | **`HiggsfieldMotionClipAdapter`** (`api.higgsfield.ai`, \$0.023–\$0.15/s) OR `gemini-omni-1.2-flash` (\$0.07–\$0.104/s) OR `fal.ai` Kling O3 / Veo 3.1 | \$0.35–\$1.50 |
| **Multimodal QA & Disclosure** | Antigravity Vision / TUF `qwen3.5:4b` vision | `gemini-decision-2` (\$0.10 / 1M input tokens) | < \$0.01 |

---

## Part C — Upgrade Rollout Alignment With Phases 1–8

- **Phase 1 (Immediate):** `U6` (Kokoro blended voice schema field in `ChannelProfile`), `U8` (`StorySpec` 3-second hook / pattern-interrupt / seamless-loop validation rules), `VSEC-39` denylist updated to explicitly block `PuLID`, `InsightFace`, `IP-Adapter-FLUX`, and `Higgsfield Free/Lite` web outputs.
- **Phase 3 (Story & Lore Engine):** `U5` (Character & Prop Reference Sheet SHA-256 slots in Profile 3 Postgres Lore Bible).
- **Phase 4 (Multi-Format Render & QA):** `U1` (Natural Earth + D3-Geo/MapLibre animated maps), `U2` (HyperFrames `remove-background` text-behind-subject + Depth Anything V2 Small 2.5D), `U3` (Manim MIT + Three.js/GLSL clips), `U4` (`media-treatment` per-channel color grading LUT/grain), `U7` (`hyperframes beats` cut-snapping + pause trimmer + CC0 foley bus), `U9` (Canva MCP 3-variant A/B thumbnail pack).
- **Phase 5 & 7 (Publishing & Growth):** `U10` (auto YouTube Chapters, offline multi-language `.srt` upload via Captions API, companion Instagram Carousels via `canva-instagram-post`).
- **Phase 8 (Post-Monetization Tier 2):** `HiggsfieldMotionClipAdapter` (`api.higgsfield.ai` in `allow_cloud_ai.txt`) alongside `gemini-omni-1.2-flash`, `lyria-4`, `gemini-3.8-flash-tts`, `gemini-nano-banana-3`, and `gemini-decision-2`.

---

## Part D — Operational \$0 Reliability & Safety Guardrails

Six zero-cost operational guardrails enforced in code, schemas, and container builds alongside `U1`–`U10`:

| # | Guardrail | Concrete Rule & Implementation Hook |
|---|---|---|
| **G1** | **NVMe Disk-Space Hard Stop & Temp Purge** | Pre-flight disk check aborts fetch/render/export jobs when free space drops below **25 GB** (`VI_MIN_FREE_DISK_GB=25`, `src/vi_automation/settings.py`) and alerts via `vi-bot`; automated daily purge removes temporary render caches, scratch frames, and expired intake staging files older than **7 days** (preserving `data/approved-exports/` and backups). |
| **G2** | **OAuth Token Expiry Monitor** | `vi-publisher` tracks token issued/expiry timestamps (`oauth_token_status`): warns **48 h before** Google Cloud OAuth *Testing* mode **7-day** refresh-token expiration and automatically refreshes Meta long-lived **60-day** Instagram/Facebook tokens at **day 45** (`refresh_at_day=45`, alerting immediately on failure). |
| **G3** | **Upload Idempotency & Crash-Safe Checkpoints** | Database enforces `UNIQUE(episode_id, platform, artifact_sha256)` on publish outbox/receipts (`PublishOutboxEntry.idempotency_key`) so retries after network drops never double-post. Every pipeline stage (`intake`, `story`, `voice`, `render`, `qa`, `publish`) persists an atomic checkpoint before advancing so crashes resume cleanly without re-running completed stages. |
| **G4** | **Channel Warm-Up Cadence & Jitter** | `ChannelProfile` enforces `warmup_cadence` weekly/daily publish caps (ramping safely for new YouTube/Instagram accounts to avoid spam flags) and applies deterministic randomized **`±15–45 minute` publish jitter** (`jitter_minutes_min=15`, `jitter_minutes_max=45`) around scheduled slots. |
| **G5** | **Script Anti-Plagiarism 8-Gram Check** | Pre-render compliance check in `src/vi_automation/compliance/pacing.py` compares normalized narration against all source corpus excerpts and recent episode scripts; rejects any draft with **`> 15%` 8-gram overlap** (`max_8gram_overlap=0.15`) to prevent scraped-text regurgitation and YPP *Reused Content* strikes. |
| **G6** | **Bundled Offline SIL OFL Fonts** | `vi-renderer` (`network_mode: none`) bundles verified commercial-safe **SIL OFL** fonts directly inside the image / `packages/media-runner/assets/fonts/`. Zero Google Fonts or external CDN font fetches are permitted during headless Chromium rendering (`VSEC-06`, `VSEC-39`). |
