# 06 — Master Upgrade & Harness Guide: Concept Studio UI, Exciting Video Stack, Storage & Self-Improving RL (`U18`–`U24`)

**As of 2026-12-30.** Single-place end-to-end guide covering every new **video creation harness, plugin/skill update, 2026 commercial-safe model, interactive Concept Studio UI, NVMe/Postgres storage layout, and 3-layer Reinforcement Learning self-improvement loop** for **V&I Automation** on **ASUS TUF A15 (`jarvis`, RTX 3060 6 GB VRAM / 16 GB RAM / 167 GB NVMe)** + **MacBook Air M4**.

> **Full Spec Series:** [01_Idea_Monetization_and_Story_Pipeline.md](01_Idea_Monetization_and_Story_Pipeline.md) · [02_Architecture_Security_and_Networking.md](02_Architecture_Security_and_Networking.md) · [03_Media_Tier_Matrix_and_Plugins.md](03_Media_Tier_Matrix_and_Plugins.md) · [04_Upgrades_ZeroCost_and_Tier2.md](04_Upgrades_ZeroCost_and_Tier2.md) · [05_Upgrades_Local_SLM_Studio_Quality.md](05_Upgrades_Local_SLM_Studio_Quality.md) · [Track 4 Primary Research](docs/research/04-harnesses-models-concept-ui-and-self-improving-rl.md)

---

## 0. The Big Picture — How Everything Connects End-to-End

```text
┌─────────────────────────────────────────────────────────────────────────────┐
│  MACBOOK AIR M4  (Private Tailscale HTTPS: https://jarvis.tail3f5210.ts.net:8443) │
│   • /create  (Concept Studio: Pick discovered/custom concept -> Pick Hook)  │
│   • /review  (Stream real 206 MP4s -> Rate A/B or Thumbs -> 2-Step Ticket)  │
│   • /analytics (Retention cliffs, Bandit rewards, Weekly GEPA/RL status)    │
└────────────────────────────────────┬────────────────────────────────────────┘
                                     │ Tailscale WireGuard (Funnel OFF, VSEC-01/24)
                                     ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│  ASUS TUF A15 (`jarvis` — 14 V&I + 21 TechRadarBrain containers live)       │
│                                                                             │
│  1. INGEST & MEMORY (Postgres 18 + pgvector `vi` schema + NVMe Asset Cache) │
│     story_clusters · TechRadar Vault · Lore Bible · Custom URL -> vi-squid  │
│     -> vi-intake-parser (network_mode:none, ClamAV/YARA) -> FactClaims      │
│                                                                             │
│  2. SELF-IMPROVING BRAIN (Sequential 6 GB VRAM Handoff, <= 5.0 GB Peak)     │
│     [RL Layer 1] Contextual Bandit (LinUCB/Thompson) picks hook/visual mix  │
│     [RL Layer 2] Reflexion beat-cliff memory + DSPy GEPA / autoresearch     │
│     [RL Layer 3] Offline 4-bit QLoRA ORPO on qwen3.5:4b -> merged GGUF      │
│     5-Pass Director (`qwen3.5:4b` + `gemma4:e2b-it-qat`) -> Best-of-5 Hooks │
│                                                                             │
│  3. EXCITING 1080p60 HYBRID HARNESS (`vi-voice` + `vi-comfyui` + `vi-renderer`) │
│     • Audio-First (`U12/U14`): Multi-speaker Kokoro / CosyVoice3 / Qwen3-TTS│
│       + Parakeet alignment + ACE-Step 1.5 music + Openverse CC0 micro-foley │
│     • Visuals (`U13/U18`): Semantic pgvector Asset Cache -> Z-Image-Turbo   │
│       humans/objects + Depth Anything V2 Small 2.5D + Three.js/Tripo 3D GLB │
│       + HyperFrames (~450 blocks) + open-design motion-lab (160) & UI cards │
│       + Archify 1080p60 + Manim (MIT) + cleared Pexels/NASA/Smithsonian     │
│     • Optional Tier 2 Hero Shots (`VI_ALLOW_CLOUD_AI=true`): Kling 4.0,     │
│       Higgsfield, gemini-omni-1.2-flash, Veo 3.1 Lite/Fast, lyria-4         │
│     • Render & QA (`U15/U17`): 60fps CFR FFmpeg composite + oil-motion QA   │
│       + Layer 6 VLM Visual Critic -> 720p proxy (review-out) + 1080p master │
│                                                                             │
│  4. SAFE RELEASE (`vi-publisher` Z3-Pub, Single-Use Ticket + SHA-256 Seal)  │
│     YouTube Data v3 + Instagram Graph Path A -> T+24h/7d/28d Retention Sync │
│     -> Loops straight back into RL Layers 1, 2, and 3!                      │
└─────────────────────────────────────────────────────────────────────────────┘
```

### Master Upgrade Index (`U1`–`U24` Across All Specs)

| Track | Upgrades | Status |
|---|---|---|
| **[04_Upgrades_ZeroCost_and_Tier2.md](04_Upgrades_ZeroCost_and_Tier2.md)** | `U1`–`U10` (Maps, 2.5D, Manim, LUTs, Character Sheets, Blended Voice, Beats/Foley, Pacing Linter, A/B Thumbnails, Multi-Lang SRTs) + Higgsfield Tier 2 + `G1`–`G6` | Core foundations shipped in Phases 1–8 |
| **[05_Upgrades_Local_SLM_Studio_Quality.md](05_Upgrades_Local_SLM_Studio_Quality.md)** | `U11`–`U17` (5-Pass SLM Director, Audio-First, Multi-Speaker Cast, Real Humans/Objects + Pro UI Kit, VLM Critic, Weekly Exemplars, 60fps CFR Zero-Lag & 6 GB VRAM Handoff) | Implemented (`8ea71cd`) & deployed live on `jarvis` |
| **This Document (`06`) — Phases `10A`–`10D`** | **`U18`** Harness & Local Asset Wiring · **`U19`** 2026 Model & `VSEC-39` License Updates · **`U20`** Interactive `/create` Concept Studio & Live `206` MP4 Streaming · **`U21`** NVMe & `pgvector` Semantic Asset Storage · **`U22`** RL Layer 1 (Contextual Bandits + Beat Cliffs) · **`U23`** RL Layer 2 (`Reflexion` + `DSPy GEPA` + `autoresearch`) · **`U24`** RL Layer 3 (6 GB Offline 4-Bit `ORPO` Fine-Tuning) | **Next build target (Phases `10A`–`10D`)** |

---

## 1. Video Creation Harness, Skills & Plugins Update (`U18`)

### 1.1 Untapped Free Local Power Already Installed on Disk
Primary-source inspection of installed plugins surfaced high-impact tools **already sitting locally at $0 cost** that aren't wired into `packages/media-runner/` or `vi-renderer` yet:

| Tool / Plugin (Already Installed) | Status & License | What to Wire Next |
|---|---|---|
| **HyperFrames `v0.10.43` CLI** | Free local (`Apache 2.0` engine) | Wire unwired free commands: `measure (face\|hands\|ink\|cuts\|events\|frames)` (framing & jump-cut checks), `timeline (move\|trim\|split\|apply\|undo)` (surgical VLM auto-repair without full HTML regen), `beats --json` (BPM snap), `media-treatment` & `grade-compare`, `catalog --on-device` (33 MB local search across ~450 GSAP blocks), and `render --batch rows.json` (A/B hook variants in one pass). |
| **`open-design`: `motion-lab`** | **160 real MIT HTML/CSS/JS cases** ($0) | Port top 20 kinetic text, click-ripple, card-flip, particle, and counter animations directly into `packages/media-runner/presets/`. |
| **`open-design`: `oil-motion`** | **36 real MIT Python/TS scripts** ($0) | Wire `loop_cleanup.py` (seamless loop seam fixes), `media_edges.py`, `chroma_key.py`, and `production_gate.py` directly into `vi-renderer` QA! |
| **`open-design`: Editorial UI Frames** | **10 real HTML templates** ($0) | Template `frame-macos-notification`, `frame-data-chart-nyt`, `frame-glitch-title`, `frame-light-leak-cinema`, `frame-liquid-bg-hero`, `frame-logo-outro`, `frame-flowchart-sticky`, `social-x-post-card`, `social-reddit-card`, `social-spotify-card`, `vfx-text-cursor` directly inside `packages/media-runner/components/`. |
| **`archify` (`v3.3.0`)** | Free local (28/28 `doctor` pass) | Use all 10 semantic diagram types (`architecture`, `workflow`, `sequence`, `dataflow`, `lifecycle`, `erd`, `class`, `tree`, `timeline`, `waterfall`) + **inline SVG (`story svg`)** for zero-seek-judder 60fps embedding. |
| **`comfyui` + `ComfyUI-GGUF` + `CacheDiT`** | GPL tool / Apache 2.0 nodes ($0) | Add **`CacheDiT`** (intermediate DiT block caching for **1.4–1.6× faster** `Z-Image-Turbo` / `SDXL-Lightning` on RTX 3060 6 GB with zero quality loss). |
| **`autoresearch`** | Free local skill ($0) | Adapt Karpathy's `edit -> eval -> keep/git-revert -> results.tsv` loop to run bounded weekly prompt-policy evolution on `config/director_prompts.yaml` (`U23`). |
| **`blender` (`blender_blender` MCP)** | Free local MCP (user owns renders) | Optional Mac-side hero 3D product/prop renders exported as `.glb` or alpha WebM into `data/asset-cache/`. |

> **Important Primary-Source Catches (Do Not Rely On):**
> - HyperFrames `reverse-any-video` and `style-sampling` are **HyperFrames Pro-gated** (`billing subscribe`). **Free replacement:** Run local `hyperframes measure cuts` + `measure frames` + `qwen3.5:4b` Vision on reference videos to extract cut-cadence histograms and typography presets into our own Channel Style Kits.
> - `open-design`'s `threejs`, `shader-dev`, and `algorithmic-art` are **catalogue stubs** (no local scripts). Bundle pinned `three` (MIT) and seeded GLSL modules directly inside `vi-renderer` (`network_mode: none`).

### 1.2 External Open-Source & Marketplace Plugin Verdicts

| Plugin / Harness | License / Pricing | Pipeline Role | Verdict |
|---|---|---|---|
| **Kling AI** *(Now Installed!)* | Paid Developer API (`~$0.05–$0.23/s`; Kling 4.0 / 4.5 / Image 4.0 / Elements reuse) | **Tier 2 (`VI_ALLOW_CLOUD_AI=true`)** selective 5–10s cinematic hero shots + consistent Elements (`VSEC-28` gated, auto-sets synthetic disclosure). | **ADOPT (Tier 2 Opt-In)** |
| **Tripo 3D** *(Optional Marketplace)* | **Paid API ONLY** (`~$0.15–$0.30/GLB`, full ownership). **Free tier is Non-Commercial (`VSEC-39` BLOCKED!).** | Generates rigged, animated 3D `.glb` props (microchips, spacecraft, artifacts) loaded offline in Three.js inside HyperFrames at crisp 1080p60 and reused across episodes via `reusable_media_assets`. | **ADOPT (Paid API Only)** |
| **Manim Community** | **MIT** ($0, offline CPU) | 3Blue1Brown-grade equations, neural network visuals, and algorithm proofs for Profile 1 (*Tech & AI*). | **ADOPT (Tier 1)** |
| **PySceneDetect** | **BSD 3-Clause** ($0, offline CPU) | Splits fetched Pexels/NASA B-roll into clean single-shot subclips (eliminates jarring mid-clip cuts) + detects flash frames in QA. | **ADOPT (Tier 1)** |
| **OpenTimelineIO (OTIO)** | **Apache 2.0** ($0) | Export `.otio` timeline sidecar so you can open any auto-generated episode directly in DaVinci Resolve for flagship manual polish. | **ADOPT (Phase 10B+)** |
| **Motion Canvas** | **MIT** ($0) | Optional procedural TypeScript vector explainer engine beyond Archify. | **OPTIONAL** |
| **Remotion** | Paid Company License (>3 employees) | Redundant with HyperFrames (`v0.10.43`); heavier React bundle overhead in air-gapped Docker. | **SKIP** |
| **invideo** / **MoneyPrinterTurbo** / **ShortGPT** | SaaS lock-in / `edge-tts` slop pattern | Single-prompt stock-montage factories trigger YouTube's July 15, 2025 ***Inauthentic Content*** demonetization & Instagram's 30-day *Aggregator* penalty. | **REJECT** |

---

## 2. Best 2026 Models & Updated `VSEC-39` Commercial License Matrix (`U19`)

### 2.1 Approved Tier 1 ($0 Local on `jarvis` 6 GB VRAM) vs. Tier 2 (Post-Monetization Cloud)

| Category | Tier 1 Primary ($0 Local on TUF RTX 3060 6 GB) | Tier 1 Alternatives / Mac M4 | Tier 2 Cloud Opt-In (`VI_ALLOW_CLOUD_AI=true`) |
|---|---|---|---|
| **Director & Critic SLMs** | **`qwen3.5:4b`** (Writer/Director, ~3.4 GB) + **`gemma4:e2b-it-qat`** (Cross-Family Judge/Critic, ~3.0 GB) — **both pure Apache 2.0!** | Mac M4 16 GB optional: `gemma4:12b-it-qat`, `qwen3.5:9b` (Apache 2.0) | `gemini-4-neon` + `deep-research-preview-04-2026` |
| **Humans, Objects & Hero Stills** | **`Z-Image-Turbo`** (6B GGUF `Q3_K_S`/`Q4_K_M`, Apache 2.0, 8–10 steps, `CFG=1.0`, ~10–15s, crisp text) + **`SDXL-Lightning`** (OpenRAIL++-M, 3–6s) + standard non-FaceID IP-Adapter (`ViT-H`) | **`FLUX.2 [klein]` 4B** (Apache 2.0, multi-reference character sheets via `mflux` on Mac or Q4 GGUF on TUF) | `gemini-nano-banana-3` (1K–8K native transparent RGBA/layered SVG) + `Kling Image 4.0` |
| **Motion & Video** | **1080p60 Hybrid Motion Stack** (`Z-Image-Turbo` + `Depth Anything V2 Small` Apache 2.0 + Three.js/Tripo `.glb` + `HyperFrames` + `Archify` + `Manim` + cleared Pexels/Smithsonian/NASA footage) | *(Local T2V `Wan 2.2 5B` / `LTX-2` deferred on 6 GB VRAM due to 16 GB RAM swap thrash)* | Selective 5–10s hero clips (**$0.35–$1.00/ep**): **`Kling 4.0/4.5`**, **`Higgsfield` (`api.higgsfield.ai`)**, **`gemini-omni-1.2-flash`** ($0.07–$0.104/s), **`Veo 3.1 Lite/Fast`** ($0.05–$0.12/s) |
| **Multi-Speaker Voice** | **`Kokoro-82M`** (`kokoro-onnx`, CPU, 0 VRAM, blended casts) + **`Fun-CosyVoice3-0.5B`** (~2.2 GB, emotion cues) + **`Qwen3-TTS`** (0.6B/1.7B, voice design) — **all Apache 2.0** | **`Chatterbox`** (MIT), **`VoxCPM` 0.5B** (Apache 2.0) | `gemini-3.8-flash-tts` (~$0.014–$0.027/min, `<sigh>`/`<short pause>`) · ElevenLabs Starter+ |
| **Talking-Head / Lip-Sync** | **`EchoMimic V1–V3`** (`antgroup`, **Apache 2.0**) · **`MuseTalk`** (`TMElyralab`, **MIT**, audit sub-models) | *(Stylized/cleared avatars only; sets synthetic disclosure if realistic)* | Tier 2 avatar APIs if needed |
| **Music & Micro-Foley** | **`ACE-Step 1.5` (2B)** (**MIT**, <4 GB VRAM) + **FreePD (CC0)** + **Openverse (`cc0,pdm,by`)** micro-foley bank | **`Stable Audio Open 1.0`** (optional custom SFX under <$1M rev Stability Community cap) | **`lyria-4`** ($0.10/song, 48 kHz WAV, SynthID + C2PA, 100% claim-free) |
| **Multimodal Visual QA** | **`qwen3.5:4b` Vision** (layout/OCR/safe-zone) + **`gemma4:e2b-it-qat` Vision** (Hook Punch 1–10) | Mac M4: `qwen3.5:9b` / `gemma4:e4b` | **`gemini-decision-2`** ($0.10 / 1M input tok, calibrated video+audio score) |

### 2.2 Newly Verified `VSEC-39` Traps to Add to `src/vi_automation/compliance/licenses.py`

| Newly Audited Trap | Why It Is Blocked (`VSEC-39`) | Action in `licenses.py` |
|---|---|---|
| **`FramePack` (`HunyuanVideo 13B`)** | Code is Apache 2.0, **but** Tencent Hunyuan Community License **explicitly excludes EU, UK, and South Korea** — disqualifying global monetization! | Add `"hunyuanvideo"`, `"framepack-hunyuan"` to `BANNED_MODEL_PATTERNS` |
| **`Sonic` (`jixiaozhong/Sonic`)** | Explicitly Non-Commercial on GitHub | Add `"sonic-lipsync"`, `"jixiaozhong-sonic"` |
| **`Hallo2` (`fudan-generative-vision/hallo2`)** | Research-only / S-Lab non-commercial restrictions | Add `"hallo2"` |
| **`LivePortrait` (default bundle)** | Core is MIT, **but** default repo bundles banned **`InsightFace`** (must swap to MediaPipe before use) | Add `"liveportrait-insightface"` |
| **`Tripo 3D` Free Tier** | Strictly Non-Commercial (public outputs, Tripo owns IP) | Add `"tripo-free"`, `"tripo3d-free"` |
| **`DiffRhythm`** | DiT is Apache 2.0, **but** VAE inherits Stability Community License (<$1M rev); prefer pure MIT `ACE-Step 1.5` | Flag conditional revenue cap |
| **`Gemma 4` Upgrade** | Official Gemma 4 weights transitioned to pure **Apache 2.0** | Upgrade `gemma4` license metadata to `"APACHE-2.0"` |

*(Existing permanent bans remain active: `OmniVoice`, `F5-TTS`, `edge-tts`, `MusicGen`, `Pixabay Audio`, `FLUX.1-dev`, `SDXL Turbo`, `Depth Anything V2 Base+`, `PuLID`, `InsightFace`, `IP-Adapter-FaceID`, `IP-Adapter-FLUX`, `Higgsfield Free/Lite`, `CC BY-SA`, `Sora 2`, `Reddit` free API, `pytrends`.)*

---

## 3. Interactive Concept Studio UI (`/create`) & Real Video Playback (`U20`)

### 3.1 Live Codebase Gaps Closed in Phase 10A
1. **Replace Mock Data With Real Postgres:** Wire `src/vi_automation/api/app.py` directly to PostgreSQL 18 (`vi_db` + `pg_app_pw` are already mounted!) instead of ephemeral in-memory `ApiState`, and have `apps/web/` fetch live state via BFF proxy instead of hardcoded mock arrays in `studio-data.ts`.
2. **Fix Latent Ticket Payload Bug:** Normalize `camelCase` (`episodeId`, `artifactSha256`) in `apps/web/app/api/tickets/mint/route.ts` & `redeem/route.ts` to `snake_case` (`episode_id`, `artifact_sha256`) expected by `vi-api` (`extra="forbid"`).
3. **Activate `vi-worker` Job Loop:** Replace `src/vi_automation/worker/main.py`'s idle `SELECT 1` sleep loop with a real `SELECT ... FOR UPDATE SKIP LOCKED` consumer over `vi.generation_jobs` executing under `SequentialVRAMHandoff`.
4. **Zero-CSP-Weakening Real Video Streaming:** `compose.yaml` already mounts `./data/review-out:/data/review-out:ro` into `vi-api` and `buildStrictCsp` already permits `media-src 'self' blob:` — zero security weakening needed!

### 3.2 The New `/create` (Concept Studio) 4-Step UX Flow
Add a **`Create`** tab to [StudioShell.tsx](apps/web/components/StudioShell.tsx) routing to `apps/web/app/create/page.tsx` (`ConceptStudio.tsx`):

1. **Step 1 — Pick or Enter a Concept (4 Sources):**
   - **Auto-Discovered Feed (`vi.story_clusters`):** Ranked by verified domain count, freshness, and Layer 1 Contextual Bandit predicted reward (`E[R | context]`).
   - **`TechRadarBrain` Vault Bridge:** Live read-only search over `FilesystemVaultReader` (hard-excluding `Clippings/`).
   - **Profile 3 Lore Bible:** Pick canon arcs & character sheets from `vi.lore_entries`.
   - **Custom Concept / URL Box:** Type any topic/thesis or paste primary URLs (URLs never fetched by `vi-web`/`vi-api`; dispatched through `vi-fetcher` → `vi-squid` → `vi-intake-parser` `network_mode: none`).
2. **Step 2 — Configure Production Recipe:**
   - **Channel Profile**, **Format** (`9:16 Short/Reel`, `16:9 Long-Form`, or `16:9 + 3 Derived Shorts`), **Style Kit & Pacing** (`cobalt-studio` / `warm-archival` / `amber-cinema` + rotation cooldown check), **Multi-Speaker Voice Cast**, and **Tier 1 Local ($0) vs. Optional Tier 2 Cloud Hero Shots** (locked off unless `VI_ALLOW_CLOUD_AI=true`).
3. **Step 3 — Interactive Best-of-5 Hook & Beat Picker (Before Spending Render Time):**
   - Runs fast (~20–40s) `U11` Pass 1+2 job → shows all **5 ranked hooks** with Gemma's score & rationale + editable beat cards (`narration`, `speaker_id`, `visual_grammar`, `registry_block_id`, `sfx_cue_type`).
   - Picking 1 hook over the other 4 **automatically logs 4 implicit pairwise preferences (`winner > loser`) into `vi.human_preferences`** for RL!
4. **Step 4 — Live Generation Queue & Real-Time Stage Telemetry:**
   - Calls `POST /api/v1/jobs/generate` → polls `GET /api/v1/jobs/{jobId}` (or same-origin SSE) showing stage checkpoints (`script_compile` → `voice_align` → `art_depth` → `music` → `render_60fps` → `qa_vlm` → `review_ready`), live NVML VRAM usage, `VSEC-40` blackout countdown if queued during TechRadar hours, and a direct **"Open in Review →"** button.

### 3.3 Real Playable `<video>` + Pairwise A/B Feedback in `/review`
- **Authenticated HTTP Range Streaming (`206 Partial Content`):**
  - `vi-api`: `GET /v1/media/{episode_id}/{variant}` (strict regex `^[a-z0-9][a-z0-9_-]{2,127}$`, strict variant allowlist `{short_9x16_proxy, long_16x9_proxy, short_9x16_master, review_beats, review_phone}`, `O_NOFOLLOW`, 256 KiB chunked streaming, RFC 9110 `Content-Range`).
  - `vi-web`: `apps/web/app/api/media/[episodeId]/[variant]/route.ts` verifies `resolveVerifiedRouteOwner`, forwards `Range` + `X-Service-Token`, pipes `ReadableStream` without buffering in `vi-web`'s 512 MB RAM, sets `Cache-Control: private, no-store`.
- **Upgraded [ReviewWorkbench.tsx](apps/web/components/ReviewWorkbench.tsx):**
  - Real HTML5 `<video controls playsInline preload="metadata">` with toggleable Tailwind 9:16 Shorts/Reels safe-zone overlay (zero inline `style`) + expandable `review-beats.jpg` / `review-phone.jpg` QA contact sheet viewer.
  - **RL Signal & Critique Bar:** Quick `1–5` star / Thumbs rating + structured failure tags (`weak_hook`, `slow_pacing`, `caption_overlap`, `visual_mismatch`, `robotic_voice`, `audio_mix`, `banger_keep`) + **Pairwise A/B Compare Mode** when `render --batch` produces 2 hook/style variants → writes directly to `vi.human_preferences`.

---

## 4. Video, Asset & Trajectory Storage Architecture (`U21`)

### 4.1 Hard NVMe Space Budget on `jarvis` (`167 GB` Total / `~64 GB` Free / `G1` `25 GB` Hard Stop)
Usable active headroom above the `25 GB` hard-stop guard (`src/vi_automation/security/disk_guard.py`) is **`~39 GB`**. Enforce a **`<= 37.5 GB` active cap**:

| Bucket | Path on `jarvis` | Cap | Eviction / Lifecycle Rule |
|---|---|---|---|
| **Pinned Local AI Models** | `data/models/` (GGUF/ONNX/safetensors) | **16.0 GB** | Immutable SHA-256 manifest (`VSEC-19`); `Z-Image-Turbo` Q4 (~4.5 GB), `CosyVoice3`/`Kokoro`/`Parakeet` (~2.5 GB), `ACE-Step 1.5` (~4 GB), `Depth V2 Small` + `u2net` (~0.3 GB), headroom (~4.7 GB). |
| **Content-Addressed Asset Cache** | `data/asset-cache/<sha256[:2]>/<sha256>.<ext>` | **8.0 GB** | Mode `0444` immutable; hardlinked (`os.link`) into render bundles (**0 duplicated bytes**); LRU eviction of unpinned items above 8 GB; canon sheets/GLBs/CC0 foley pinned. |
| **Ephemeral Render Scratch** | `data/render-bundles/`, `data/render-out/`, `data/raw-*` | **6.0 GB** | Daily timer purges scratch/intermediates older than **7 days** (`G1`). |
| **Review Proxies + Local Masters** | `data/review-out/` (720p ~3–5 MB/min) + `data/approved-exports/` (1080p60) | **5.0 GB** | Stream lightweight `720p` proxies over Tailscale; archive published `1080p60` masters to encrypted Restic cold storage and prune local copies after **14 days**. |
| **PostgreSQL 18 + Local Dumps** | `vi_pgdata` + `data/backup/pg/` | **2.5 GB** | Nightly `05:05 IST` `pg_dump -Fc` (excluding honeytoken `vi.oauth_master_backup`) + Restic AES-256-CTR+Poly1305 encrypted backup. |

### 4.2 Five New PostgreSQL 18 + `pgvector` Tables (Alembic `0007` & `0008`)

| Table (`vi.*`) | Purpose |
|---|---|
| **`vi.generation_jobs`** | Persistent job queue (`queued` → `awaiting_hook_pick` → `running` → `review_ready` / `failed`), recipe JSON, Best-of-5 `hook_candidates_json`, selected hook, owner overrides, timestamps. |
| **`vi.episode_trajectories`** | Complete RL `(context_vector, action_arm, prompt_messages, proxy_reward, real_reward_24h/7d/28d, reflection_notes, policy_version)` record per episode (sanitized `FactClaim`-only prompts — zero raw untrusted HTML!). |
| **`vi.human_preferences`** | All pairwise `(chosen, rejected)` preference tuples from `/create` hook picks, `/review` A/B comparisons, thumbs + reason tags, and manual Studio thumbnail A/B winners, plus Elo delta. |
| **`vi.beat_retention_curves`** | Per-beat retention analytics aligned from YouTube Analytics API v2 100-bin `elapsedVideoTimeRatio` (`audienceWatchRatio`, `relativeRetentionPerformance`) & IG `3s reels_skip_rate`, tagging `hook_cliff`, `mid_drop`, `rewatch_spike`, or `stable`. |
| **`vi.reusable_media_assets`** | Content-addressed semantic asset bank indexed by **1024-dim `BAAI/bge-m3` HNSW cosine vector** (`asset_kind`: `broll_video`, `hero_still`, `glb_3d`, `foley_sfx`, `bgm_stem`, `character_sheet`). Reuses matching (`cosine >= 0.86`, outside 5-ep cooldown) cleared assets in `0 ms` with `0 bytes` extra disk! |

### 4.3 Optional Zero-Egress Cold Archive (Cloudflare R2)
Point a weekly encrypted Restic repo at `s3:https://<ACCOUNT_ID>.r2.cloudflarestorage.com/vi-cold-archive` to offload published 1080p60 masters before `T+14d` local prune: **10 GB/month Free**, **\$0.00 egress always**, **\$0.015/GB-month** above 10 GB *(adjusting to \$0.0185/GB-mo Jan 2027)* — ~100 GB of archived masters costs ~\$1.35–\$1.65/month.

---

## 5. Self-Improving Video Generation via 3-Layer Reinforcement Learning (`U22`–`U24`)

Standard online RL (PPO/GRPO) fails at solo-creator volume (5–30 videos/week) due to sample starvation, 24h–28d reward delay, and 6 GB VRAM OOMs. Instead, **V&I Automation** uses a **3-Layer Progressive RL Architecture** that starts improving from **Episode 5** and scales cleanly onto `jarvis`'s RTX 3060 6 GB:

### 5.1 Layer 1 (`U22`, Immediate at 5–50 Videos, 0 GPU): Contextual Bandits & Per-Beat Cliff Attribution
- **Contextual Bandits (Neural-Linear Bayesian Thompson Sampling / LinUCB):**
  - Upgrades [src/vi_automation/analytics/optimizer.py](src/vi_automation/analytics/optimizer.py) from context-free scalar EWMA to a **48-dim context vector** (`topic_pca32` from `bge-m3` + channel profile + target format + freshness + fact density + cast size + WPM + trailing baseline).
  - Selects the best `(hook_archetype, visual_grammar_mix, style_kit)` *for that specific topic*, sampling from per-arm Bayesian linear posteriors while enforcing the Rotation Ledger cooldown and a mandatory **20% exploration floor**.
- **Per-Beat Retention Cliff Attribution (Solving Credit Assignment):**
  - Pulls YouTube Analytics API v2 100-bin `elapsedVideoTimeRatio` (`audienceWatchRatio`, `relativeRetentionPerformance`) and aligns each `StoryBeat` window $[t_{\text{start}}, t_{\text{end}}]$ to compute exact **drop velocity per second**:
    - **Hook Cliff (`t <= 3s`):** YouTube `watchRatio(3s/T) < 0.72` OR Instagram `reels_skip_rate > 0.35`.
    - **Mid-Episode Drop:** Beat drop velocity `> median + 2.0σ` AND `relativeRetentionPerformance < 0.40`.
    - **Rewatch Spike (`drop < 0`):** Automatically promoted as a `winner_beat` exemplar!
  - *(Note: YouTube `Test & Compare` thumbnail split-test results are Studio UI only as of 2026 — `/analytics` adds a quick manual form to log Studio A/B winners into `human_preferences`.)*

### 5.2 Layer 2 (`U23`, 10–200 Videos, 0 GPU Training): Dual Rewards, `Reflexion` & `DSPy GEPA` / `autoresearch`
- **Dual Reward Shaping:**
  - **Instant Pre-Publish Proxy Reward (`R_proxy`):** `0.25 * HookJudge + 0.25 * VLMVisualPunch + 0.20 * PacingSync + 0.30 * HumanElo` (instant feedback at render time!).
  - **Delayed Post-Publish Ground Truth (`R_real`, `T+24h / 7d / 28d`):**
    - *Shorts/Reels:* `0.35 * AVP + 0.25 * (1 - skip_3s) + 0.20 * save_share_rate + 0.10 * relRet_30% + 0.10 * sub_conv`
    - *Long-Form:* `0.30 * AVP + 0.20 * AVD + 0.15 * watchRatio_30s + 0.20 * RPM + 0.15 * sub_conv`
  - Proxy weights are recalibrated monthly against `R_real` via Spearman rank correlation.
- **Verbal RL (`Reflexion` Episodic Memory):** When a beat hits `mid_drop` or `hook_cliff`, `gemma4:e2b-it-qat` writes a 2-sentence causal critique stored in `episode_trajectories.reflection_notes`. Future runs on semantically similar topics retrieve the top winning & failing reflections right into `U11` Pass 3 & Pass 4.
- **Reflective Prompt Evolution (`DSPy GEPA`, ICLR 2026 Oral) + `autoresearch`:**
  - **`dspy.GEPA`** (Agrawal et al., arXiv:2507.19457) reads full execution traces + beat-cliff critiques to evolve Pareto-optimal Pass 1–5 prompt rules — outperforming weight-space GRPO by **6–20%** with **35× fewer rollouts**.
  - Runs weekly inside an **`autoresearch`**-style branch loop (`autoresearch/prompts-YYYYMMDD`): a frozen holdout evaluator (`scripts/eval_director.py`) scores proposed edits to `config/director_prompts.yaml` against 20 historical episodes; keeps commit **only** if holdout preference accuracy improves with **0** Anti-Slop or schema regressions, else `git reset --hard`.

### 5.3 Layer 3 (`U24`, 100–300+ Ranked Episodes, RTX 3060 6 GB): Offline 4-Bit QLoRA `ORPO`
Once `vi.human_preferences` + `vi.episode_trajectories` hold **>= 150–300 clean `(prompt, chosen, rejected)` pairs**:
- **Why `ORPO` (Reference-Free) Wins on 6 GB VRAM:** Unlike `DPO` (needs reference model log-probs) or `GRPO` (OOMs on online rollouts), **`ORPO`** (Hong et al., arXiv:2403.07691) merges SFT + odds-ratio preference alignment into a single reference-free loss fitting **`~4.5–5.3 GB` peak VRAM** on `qwen3.5:4b` via Unsloth 4-bit (`max_seq_length=2048`, `r=16`, `paged_adamw_8bit`, `use_gradient_checkpointing="unsloth"`).
- **Safe Offline Execution (`VSEC-16`, `VSEC-19`, `VSEC-40`):**
  - Runs strictly outside TechRadar blackout hours under `/run/gpu-arbiter/gpu.lock` inside `network_mode: none` (`HF_HUB_OFFLINE=1`, `trust_remote_code=False`).
  - Trains **only** on verified `FactClaim`-grounded prompts (zero raw scraped web text → prevents data poisoning).
  - Exports as a **merged `Q4_K_M` GGUF** (avoiding Ollama `ADAPTER` bugs on Qwen3/3.5), pinned in `data/models/manifest.json` (`check_model_files.py`), imported as `qwen3.5-vi-dir:vN`.
- **Holdout Promotion & Auto-Rollback Gate:** Promotes `vN` only if holdout pairwise win rate vs base `qwen3.5:4b` is **`>= 58%`**, **100%** valid JSON `StorySpec`, **0** Anti-Slop hits, and **0** ungrounded claims. Auto-reverts to `v(N-1)` if `T+7d` rolling 5-episode `R_real` drops `> 10%` below baseline.

### 5.4 Five Anti-Reward-Hacking & Monetization Guardrails
1. **Regularization Cap:** `ORPO` `lambda in [0.05, 0.15]`, `epochs <= 2`, `lr <= 5e-5` (prevents linguistic collapse).
2. **Mandatory 20% Exploration Floor:** Contextual Bandits never exceed `80%` exploit (`>= 20%` explore forever).
3. **Visual-Grammar Rotation Ledger:** Hard-blocks repeating the last 2 sequences and rejects frames with `pHash` Hamming `< 8` across the last 30 episodes (stops template collapse → protects YPP July 2025 originality).
4. **Anti-Slop + Grounding + 8-Gram Gates:** Every RL-tuned draft still passes `check_anti_slop_and_cadence()`, cross-family `FactClaim` verification, `<= 15%` 8-gram overlap (`G5`), and `bge-m3` dedup `< 0.82`.
5. **Mandatory HITL Approval (`VSEC-35`, `VSEC-38`):** No RL layer can ever auto-publish; every release requires owner review + single-use SHA-256 confirmation ticket.

---

## 6. Sequenced Implementation Roadmap (`Phase 10A`–`10D`)

| Phase | Priority | Deliverables | Key Files / Tables | Verification Gate |
|---|---|---|---|---|
| **Phase 10A — Concept Studio UI, DB-Backed API/Worker & Real `206` Video Streaming (`U20`)** | **#1 — Ship First** | Postgres-backed `vi-api`, fix ticket `camelCase→snake_case` bug, `generation_jobs` migration `0007`, `/create` Concept Studio (4 sources + Best-of-5 hook picker + live progress), real `vi-worker` job consumer, RFC 9110 `206 Partial Content` streaming (`/api/media/[episodeId]/[variant]`) + real `<video>` player in `/review`. | `db/models.py`, `alembic/versions/0007_*.py`, `api/app.py`, `worker/main.py`, `apps/web/app/create/`, `ConceptStudio.tsx`, `ReviewWorkbench.tsx`, `api/media/[episodeId]/[variant]/route.ts` | Live `206` video scrubbing under strict `VSEC-24` CSP (`0` errors, `401` unauth, `400` traversal), worker job lifecycle tests, `vitest` + `pytest` green. |
| **Phase 10B — Local Visual Harness, Semantic Asset Cache & `VSEC-39` Updates (`U18`, `U19`, `U21`)** | **#2** | Port 10 `open-design` UI frames + top 20 MIT `motion-lab` effects + `oil-motion` QA scripts; wire free HyperFrames `beats`/`measure`/`timeline`/`render --batch`; add `reusable_media_assets` (`bge-m3` HNSW) + hardlinked `data/asset-cache/` + `720p` proxy / `1080p60` master split + `PySceneDetect`; update `licenses.py` bans (`FramePack`/`Hunyuan`, `Sonic`, `Hallo2`, `Tripo Free`, `LivePortrait-InsightFace`) + `gemma4` Apache 2.0; add `CacheDiT` & optional R2 Restic archive. | `packages/media-runner/`, `media/{compiler,visuals,mastering,hyperframes_runner}.py`, `compliance/licenses.py`, `security/disk_guard.py`, `infra/policy/approved_deps.yaml`, `infra/backup/backup.sh` | `make security` (`check_licenses`, `check_deps`, `check_model_files`), hardlink `< 39 GB` budget test, `hyperframes check --strict` (`0` errors), CFR 60fps `ffprobe` test. |
| **Phase 10C — RL Layers 1 & 2: Contextual Bandits, Beat Cliffs & `GEPA`/`autoresearch` (`U22`, `U23`)** | **#3** | Add `episode_trajectories`, `human_preferences`, `beat_retention_curves` (`0008`); add Pairwise A/B & Thumbs/Reason UI in `/review` + Studio A/B form in `/analytics`; pull YouTube 100-bin `elapsedVideoTimeRatio` curves + beat-cliff attribution; upgrade `optimizer.py` to Neural-Linear Thompson Sampling / LinUCB; add `Reflexion` memory + weekly `dspy.GEPA`/`autoresearch` runner on `config/director_prompts.yaml`. | `analytics/{clients,optimizer,cliff_attribution}.py`, `src/vi_automation/rl/{contextual_bandit,reflexion,gepa_runner}.py`, `config/director_prompts.yaml`, `scripts/eval_director.py`, `ReviewWorkbench.tsx` | Bandit regret simulation test, beat-cliff attribution accuracy test, `>= 20%` exploration invariant, `eval_director.py` holdout gate rejecting regressions. |
| **Phase 10D — RL Layer 3 (6 GB QLoRA `ORPO`) & Tier 2 3D/Cinema Opt-Ins (`U24`)** | **#4** *(At >= 150–300 Ranked Episodes)* | Offline Unsloth 4-bit `ORPO` trainer (`<= 5.5 GB` peak VRAM, `network_mode: none`, `gpu.lock`) exporting merged `Q4_K_M` GGUF + SHA-256 pin + holdout win-rate gate + auto-rollback; optional Tier 2 adapters (`KlingVideoAdapter`, `Tripo3DAdapter` paid API, `Veo31Adapter`) strictly behind `VI_ALLOW_CLOUD_AI=true`; `.otio` export. | `src/vi_automation/rl/orpo_trainer.py`, `adapters/cloud/{kling,tripo3d,veo}.py`, `media/otio_export.py`, `infra/docker/Dockerfile.trainer` | Offline ORPO export & SHA-256 check, `VSEC-16` untrusted-data exclusion, `VSEC-28` fail-closed tests, live TUF peak VRAM `<= 5.5 GB` & `< 500 MiB` post-flush. |
