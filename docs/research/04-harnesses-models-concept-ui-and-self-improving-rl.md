# Track 4 Research Report: Video Creation Harnesses, 2026 Verified Model Matrix, Concept Studio UI, NVMe/Postgres Storage & Self-Improving RL on 6 GB VRAM

> **Workspace:** `/Users/siddumanju/Desktop/Resume Projects/V&I automation`  
> **Live Production Target:** `jarvis` — ASUS TUF A15 (Ubuntu 26.04.1 LTS, NVIDIA RTX 3060 Laptop **6 GB VRAM**, **16 GB System RAM**, **167 GB NVMe** with `~64 GB` free and `G1` **25 GB hard stop**), coexisting with `TechRadarBrain` (`VSEC-40` blackout `01:00–05:00` & `06:20–06:45 IST`, `/run/gpu-arbiter/gpu.lock`, zero host Chrome).  
> **Client Console:** MacBook Air M4 (16 GB unified memory) via private Tailscale Serve (`https://jarvis.tail3f5210.ts.net:8443`, Funnel permanently OFF, `VSEC-01` / `VSEC-24`).  
> **Live Application Stack:** Next.js 16 BFF (`apps/web/`), model-free FastAPI `vi-api` (`src/vi_automation/api/app.py`), PostgreSQL 18 + `pgvector` (`vi` schema, 18 tables), `vi-renderer` (`network_mode: none`), `vi-squid` (`10.250.20.0/24`).  
> **Verification Standard:** Primary sources only — local plugin `SKILL.md` manifests, actual repository files (`compose.yaml`, `models.py`, `app.py`, `optimizer.py`, `licenses.py`, `gpu_arbiter.py`, `ReviewWorkbench.tsx`), official GitHub/Hugging Face model cards & licenses, Google/Meta developer docs, and peer-reviewed arXiv / ICLR papers.

---

## Executive Summary & Top Verified Discoveries

Building on [Track 1](01-story-sourcing-and-network-ingestion.md), [Track 2](02-security-networking-and-tuf-coexistence.md), [Track 3](03-media-engines-hardware-and-monetization-ops.md), and [05_Upgrades_Local_SLM_Studio_Quality.md](../../05_Upgrades_Local_SLM_Studio_Quality.md), this Track 4 audit investigates five concrete upgrades required to evolve **V&I Automation** from a hardened batch pipeline into an **interactive, visually exciting, storage-disciplined, self-improving video studio** operating within `jarvis`'s 6 GB VRAM and `~39 GB` usable NVMe headroom.

### Eight High-Signal Primary-Source Findings

1. **Untapped Local Harnesses Already on Disk (Plus Hidden Paywall / Stub Traps):**
   - **Untapped Free Local Power:** Our installed **HyperFrames `v0.10.43`** CLI ships free, unwired commands including `measure (face|hands|ink|cuts|events|frames)`, `timeline (move|trim|split|apply|undo)`, `media-treatment`, `grade-compare`, `catalog --on-device`, and `render --batch`. Meanwhile, our local `open-design` plugin contains **160 MIT-licensed HTML/CSS/JS motion cases** (`motion-lab`), **36 MIT local media/timeline Python & TS scripts** (`oil-motion`), and **10 real video UI/editorial templates** (`frame-*`, `social-*`, `vfx-text-cursor`).
   - **Primary-Source Caveats:** Direct inspection of local `SKILL.md` files reveals that HyperFrames `reverse-any-video` and `style-sampling` are **HyperFrames Pro-gated** (`billing subscribe`), and `open-design`'s `threejs`, `shader-dev`, and `algorithmic-art` are **catalogue stubs** (requiring direct Three.js/GLSL/p5.js code inside HyperFrames rather than invoking stub skills).
2. **Six Newly Verified `VSEC-39` Commercial License Traps & Gems (2026 Audit):**
   - **NEW TRAP — `FramePack` (`lllyasviel/FramePack`):** Code is Apache 2.0 and runs in 6 GB VRAM, **but** its HunyuanVideo 13B backbone carries the **Tencent Hunyuan Community License**, which **explicitly excludes the European Union, United Kingdom, and South Korea** — disqualifying global YouTube/Instagram monetization (`VSEC-39` BLOCK), alongside 16 GB host RAM swap-thrash.
   - **NEW TRAPS — `Sonic` & `Hallo2` (Lip-Sync / Talking-Head):** Both are **Non-Commercial / Research-Only** (`VSEC-39` HARD-BLOCK).
   - **NEW TRAP — `LivePortrait` (MIT) Default Bundle:** Core code/weights are MIT, **but** the default pipeline ships **InsightFace** (`VSEC-39` banned); commercial deployment requires swapping InsightFace for MediaPipe or commercially cleared SCRFD weights.
   - **NEW TRAP — `Tripo 3D` Free Tier & `DiffRhythm` VAE:** Tripo's Free tier is strictly non-commercial (paid API ~$0.15–$0.30/GLB grants full commercial ownership); `DiffRhythm` DiT is Apache 2.0, **but** its VAE inherits Stable Audio Open's Stability Community License (<$1M revenue cap).
   - **NEW GEMS:** **`Gemma 4`** transitioned to pure **Apache 2.0** (dropping restrictive older Gemma terms); **`EchoMimic V1–V3`** (`antgroup`) is pure **Apache 2.0**; **`MuseTalk`** (`TMElyralab`) is **MIT** (audit sub-models); **`Z-Image-Turbo` (6B)** and **`FLUX.2 [klein]` (4B)** are **Apache 2.0**; **`ACE-Step 1.5`** is **MIT** (<4 GB VRAM); **`Wan 2.1 / Wan 2.2 (TI2V-5B)`** are **Apache 2.0**; **`LTX-2 / LTX-2.3`** permits commercial use under $10M annual revenue (LTX-2.x Community License), though 32 GB native VRAM makes it cloud/desktop-class rather than 6 GB laptop-class.
3. **Why Hybrid 1080p60 Beats Local T2V Diffusion on 6 GB VRAM + 16 GB RAM:** Even in 2026, local 6 GB VRAM video diffusion (`Wan 2.1 1.3B`, `FramePack`, quantized `Wan 2.2 5B`) either swap-thrashes 16 GB host RAM at multi-minute 480p latency or triggers license/territorial traps. Combining **`Z-Image-Turbo` (Apache 2.0)** + **`Depth Anything V2 Small` (Apache 2.0)** + **3D GLB props (`Tripo 3D` paid API / Three.js / Blender)** + **cleared Pexels/Smithsonian/NASA footage** + **`HyperFrames` + `Archify` + `Manim`** yields razor-sharp 1080p60 motion at 10× speed; reserve selective 5–10s hero video shots for Tier 2 (**`Kling 4.0/4.5`**, **`Higgsfield`**, **`gemini-omni-1.2-flash`**, **`Veo 3.1 Lite/Fast`**).
4. **Live Codebase Audit for Interactive "Concept Studio" (`/create`) & Real Video Playback:**
   - Currently, `apps/web/lib/bff/studio-data.ts` returns hardcoded mock queues, `ReviewWorkbench.tsx` renders a synthetic preview box (zero `<video>` playback), `src/vi_automation/api/app.py` stores episodes/tickets in ephemeral in-memory `ApiState`, and `src/vi_automation/worker/main.py` runs an idle `SELECT 1` poll loop.
   - **Latent Integration Bug Caught:** `apps/web/app/api/tickets/mint/route.ts` forwards `camelCase` JSON (`episodeId`, `artifactSha256`) to `vi-api`, which enforces `snake_case` (`episode_id`, `artifact_sha256`, `ConfigDict(extra="forbid")`). Meanwhile, `compose.yaml` **already** mounts `./data/review-out:/data/review-out:ro` into `vi-api` and `apps/web/lib/security/crypto.ts` **already** allows `media-src 'self' blob:` in `buildStrictCsp` — enabling `VSEC-24`-compliant authenticated `206 Partial Content` MP4 streaming with zero CSP relaxation.
5. **NVMe Storage Math (`~39 GB` Active Ceiling):** With `~64 GB` free on `jarvis`'s 167 GB NVMe and `G1` hard-stopping pipelines at `25 GB` free (`src/vi_automation/security/disk_guard.py`), active working storage must stay strictly `<= 39 GB` via a content-addressed `data/asset-cache/<sha256[:2]>/<sha256>` store indexed by 1024-dim `bge-m3` vectors in Postgres (`reusable_media_assets`), `720p` review proxies vs `1080p60` masters, 7-day scratch eviction, and encrypted Restic snapshots to local disk or Cloudflare R2 (10 GB free, $0 egress).
6. **Practical 3-Layer Self-Improving RL on 6 GB VRAM at Solo-Creator Volume (5–30 videos/week):**
   - Online weight-space RL (PPO/GRPO) fails at 5–30 videos/week due to sample starvation and 6 GB VRAM rollout blowups.
   - **Layer 1 (5–50 videos, 0 GPU training):** Upgrade `optimizer.py` from scalar EWMA to **Contextual Bandits (`LinUCB` / `Neural-Linear` Bayesian Thompson Sampling)** + **Per-Beat Retention Cliff Attribution** using YouTube Analytics `elapsedVideoTimeRatio` (`audienceWatchRatio`, `relativeRetentionPerformance`) and Instagram `reels_skip_rate`.
   - **Layer 2 (10–200 videos, 0 GPU training):** **Verbal RL (`Reflexion`) + Reflective Prompt Evolution (`DSPy GEPA`, arXiv:2507.19457, ICLR 2026 Oral)** — proven to beat weight-space GRPO by **6–20%** with **35× fewer rollouts** — paired with Karpathy's installed `autoresearch` commit/eval/revert harness.
   - **Layer 3 (100–300+ ranked episodes, runs offline on RTX 3060 6 GB):** **4-bit QLoRA `ORPO` (Hong et al., arXiv:2403.07691)** via Unsloth — reference-model-free (~4.5–5.5 GB peak VRAM on `qwen3.5:4b`), merged and exported to SHA-256-verified `Q4_K_M` GGUF for Ollama (avoiding Ollama's broken `ADAPTER` directive on Qwen3/3.5).
7. **YouTube "Test & Compare" API Reality Check:** As of 2026, YouTube's native thumbnail/title A/B testing (`Test & Compare`) is **Studio UI only** — neither YouTube Data API v3 nor Analytics API v2 exposes split-variant endpoints. Layer 1/2 should automate `elapsedVideoTimeRatio` + `creatorContentType` via API while adding a clean optional manual Studio A/B outcome form in `/analytics`.
8. **Hard Anti-Reward-Hacking Guardrails:** Every RL layer is bounded by KL / odds-ratio regularization, a mandatory **20% Exploration Floor**, the **Visual-Grammar Rotation Ledger** (`pHash` Hamming `>= 8`), **Anti-Slop / CaMeL grounding** (`VSEC-16`, `G5`), and **mandatory HITL ticket sign-off** (`VSEC-35`) so optimization never collapses into repetitive clickbait penalized by YouTube's July 2025 *Inauthentic Content* rule.

---

## Part 1 — Video Creation Harnesses, Skills & Plugins (Installed + Marketplace + Open-Source 2025/2026)

### 1.1 Audit of Locally Installed Plugins & Unwired High-Impact Capabilities

Direct inspection of installed `SKILL.md` manifests under `/Users/siddumanju/.gemini/config/plugins/` separates **immediately runnable local capabilities**, **Pro-gated features**, and **catalogue stubs**:

| Installed Plugin / Skill | Verified Local Source | Status & Cost | Wired in Repo Today? | Untapped High-Impact Capabilities to Wire Next |
|---|---|---|---|---|
| **`hyperframes` + `hyperframes-cli` (`v0.10.43`)** | `plugins/hyperframes/skills/hyperframes-cli/SKILL.md` | **Real Local Engine ($0)** (Node `22.21.1` + FFmpeg) | Partially (`render`, `check`, `snapshot`) | **`measure face/hands/ink/cuts/events/frames`** (exact pixel/cut measurement for B-roll framing & jump cuts), **`timeline move/trim/split/apply/undo`** (surgical auto-repair without full HTML regen), **`media-treatment` & `grade-compare`** (per-clip color looks), **`render --batch rows.json`** (A/B hook variants in one pass). |
| **`hyperframes-registry`** | `plugins/hyperframes/skills/hyperframes-registry/SKILL.md` | **Real (~450 editable GSAP blocks, $0)** | Partially (15 block IDs allowlisted in `slm_director.py`) | **`catalog --query ... --on-device`** (33 MB local semantic search over ~450 blocks), **`data-variable-values`** injection for rapid restyling, beat-synced blocks (`beat-freeze-cut`, `bar-chart-race`, `ai-chat-reveal`, `code-diff`, `before-after-wipe`, `browser-device-stage`, `camera-scan-gate`). |
| **`media-use`** | `plugins/hyperframes/skills/media-use/SKILL.md` | **Real Local + Optional HeyGen ($0 local)** | Partially (`kokoro`, `parakeet`, `remove-background`) | **`hyperframes beats --json`** (automatic BPM beat-grid snap for micro-cuts), **`normalize-audio`**, **`remove-background`** (local `u2net` matte for floating human/object foreground cutouts). *Never allow its unauth `MusicGen` fallback (`VSEC-39`).* |
| **`reverse-any-video` & `style-sampling`** | `plugins/hyperframes/skills/{reverse-any-video,style-sampling}/SKILL.md` | **HyperFrames Pro-Gated** (`billing subscribe`) | No (referenced conceptually in `05` doc) | **Primary-source catch:** Both `reverse start` and `templates pull` require paid HyperFrames Pro. **Zero-cost workaround:** Use free local `hyperframes measure cuts` + `measure frames` + local VLM analysis (`qwen3.5:4b`) on reference videos to extract pacing/cut histograms into our own Channel Style Kits. |
| **`archify` (`v3.3.0`)** | `plugins/archify/skills/archify/SKILL.md` | **Real Local Engine ($0)** (28/28 `doctor` pass) | Partially (`archify_runner.py`) | **Multi-view component morphing (`story video --format mp4 --fps 60`)** across all 10 semantic families (`architecture`, `workflow`, `sequence`, `dataflow`, `lifecycle`, `erd`, `class`, `tree`, `timeline`, `waterfall`), plus **inline animated SVG (`story svg`)** for zero-seek-judder GSAP embedding (`U17`). |
| **`open-design`: `motion-lab`** | `plugins/open-design/skills/motion-lab/SKILL.md` | **Real Local Asset (MIT, $0)** — 160 HTML/CSS/JS cases | **No (0% wired!)** | Curated local index (`references/{basic,text,interaction,advanced}.md`) with parameterized `text-typewriter-multi`, `click-ripple-material`, `flow-field`, `particle-galaxy`, `hover-flip-card` ready to compile into HyperFrames components. |
| **`open-design`: `oil-motion`** | `plugins/open-design/skills/oil-motion/SKILL.md` | **Real Local Toolkit (MIT, $0)** — 36 files & Python/TS scripts | **No (0% wired!)** | Bundled local Python scripts (`scripts/loop_cleanup.py`, `media_edges.py`, `chroma_key.py`, `composite_alpha_keyframe.py`, `production_gate.py`, `motion_budget.py`) directly solve seamless loop cleanup, alpha-channel keyframe verification, and edge/cut seam QA! |
| **`open-design`: `frame-*`, `social-*`, `vfx-text-cursor`** | `plugins/open-design/skills/{frame-*,social-*,vfx-text-cursor}/SKILL.md` | **Real Local HTML Templates ($0)** (`nexu-io/html-anything`) | Allowlisted in `slm_director.py`, **not yet templated in `packages/media-runner/`** | 10 high-retention editorial frames: `frame-macos-notification` (frosted glass overlay), `frame-data-chart-nyt` (staggered SVG reveal), `frame-glitch-title`, `frame-light-leak-cinema`, `frame-liquid-bg-hero`, `frame-logo-outro`, `frame-flowchart-sticky`, `social-x-post-card`, `social-reddit-card`, `social-spotify-card`, `vfx-text-cursor` (hot-pink/cyan chromatic reveal). |
| **`open-design`: `threejs`, `shader-dev`, `algorithmic-art`** | `plugins/open-design/skills/{threejs,shader-dev,algorithmic-art}/SKILL.md` | **Catalogue Stubs Only** | N/A | **Primary-source catch:** Advertise upstream repos (`CloudAI-X/threejs-skills`, `MiniMax-AI/skills`, `anthropics/skills`) with no local scripts. Instead, bundle pinned `three` (MIT) and seeded GLSL/canvas modules directly inside `vi-renderer` (`network_mode: none`). |
| **`comfyui`** | `plugins/comfyui/skills/comfyui/SKILL.md` | **Real Local Repo ($0)** (`127.0.0.1:8188`) | Partially (`comfyui_worker.py`, `compose.yaml` `gpu` profile) | Wire `ComfyUI-GGUF` (Apache 2.0) + **`CacheDiT`** (1.4–1.6× DiT speedup) + `/free` VRAM flush inside `SequentialVRAMHandoff` for `Z-Image-Turbo` & `SDXL-Lightning`. |
| **`blender`** | `plugins/blender/skills/blender/SKILL.md` | **Real MCP Integration (GPL tool, user owns renders, $0)** | **No (0% wired!)** | Interactive Mac-side hero 3D product/prop animations (`blender_blender` MCP) exported as alpha ProRes/WebM or `.glb` for Three.js inside HyperFrames. |
| **`voicestudio`** | `plugins/voicestudio/skills/voicestudio/SKILL.md` | **Real Local REST/MCP (`:3900`, $0)** | Adapter stubbed (`voice_worker.py`) | Pin **strictly** to Apache 2.0 engines (`Kokoro-82M`, `Fun-CosyVoice3-0.5B`, `Qwen3-TTS`, `VoxCPM2`); hard-block default `OmniVoice` (`CC-BY-NC`, `VSEC-39`). |
| **`canva` (`canva_canva` MCP)** | `plugins/canva/skills/canva-thumbnail-maker/SKILL.md` | **Real Live MCP Server** | Partially (`thumbnails.py`) | Automate FFmpeg 40-frame keyframe extraction + `canva-thumbnail-maker` 3-variant thumbnail generation for YouTube Studio Test & Compare. |
| **`autoresearch`** | `plugins/autoresearch/skills/autoresearch/SKILL.md` | **Real Local Skill ($0)** | **No (0% wired!)** | Adapt Karpathy's fixed-budget `edit -> eval -> keep/git-revert -> results.tsv` loop to optimize `slm_director.py` prompts, hook rubrics, and pacing hyperparameters overnight (see Part 5.3). |
| **`gemini-api-dev`** | `plugins/gemini-api/skills/gemini-api-dev/SKILL.md` | **Real Cloud SDK (`google-genai >= 3.8.0`)** | Tier 2 gated (`VI_ALLOW_CLOUD_AI=false`) | Full post-monetization multimodal stack: `gemini-4-neon`, `gemini-nano-banana-3` (RGBA/SVG layers), `gemini-3.8-flash-tts`, `lyria-4` ($0.10/song), `gemini-omni-1.2-flash`, `gemini-decision-2` ($0.10/1M input tok). |

> **Highest-ROI Immediate Unwired Wins ($0 API Cost):** (1) Porting the 10 real `frame-*`/`social-*`/`vfx-text-cursor` templates + top 20 `motion-lab` effects into `packages/media-runner/presets/`; (2) integrating `oil-motion`'s `loop_cleanup.py` and `media_edges.py` into QA; (3) wiring `hyperframes beats --json`, `measure cuts`, and `timeline apply` into the audio-first compiler and VLM auto-repair loop.

---

### 1.2 Agent Marketplace Plugin Evaluation (`Tripo 3D`, `Meshy`, `Kling AI`, `invideo`)

| Marketplace Plugin / Provider | Core Capability | Pricing & Commercial License (2026 Primary Sources) | Pipeline Fit & Security (`VSEC-28` / `VSEC-39`) | Clear Verdict |
|---|---|---|---|---|
| **Tripo 3D** (`tripo3d.ai`) | Fast Text/Image-to-3D meshes (H-series high-detail, P-series low-poly) + auto-rigging, PBR texturing, smart segmentation → **GLB**, FBX, USDZ. | **Free Tier:** **Non-Commercial** (public outputs, Tripo owns IP → **`VSEC-39` BLOCKED**).<br>**Paid API (PAYG credits):** **~$0.15–$0.30 / GLB model** (+ $0.10–$0.30 rig/texture); **full commercial ownership & private outputs**, zero training on paid data. | **Tier 2 opt-in** (or low-budget prop generation behind `vi-cloud-ai` + `allow_cloud_ai.txt`). Animated/rigged `.glb` props load offline inside `vi-renderer` (`network_mode: none`) via Three.js `GLTFLoader` with crisp 1080p60 deterministic camera orbits! | **ADOPT (Tier 2 / Paid API ONLY; hard-block Free tier).** Best cost/impact ratio for signature 3D hero props (microchips, spacecraft, historical artifacts) reusable across episodes via `reusable_media_assets`. |
| **Meshy** (`meshy.ai`) | Text/Image/Multi-Image-to-3D (`Meshy-7.5`), AI PBR texturing, rigging → **GLB**, Blend, FBX, USDZ. | **Free Tier:** `CC BY 4.0` (commercial allowed *only* with attribution + download limits).<br>**Pro Subscription ($20/mo+):** Required for API access (20–35 credits/gen); full commercial ownership, no attribution required. | Higher fixed floor ($20/mo sub vs Tripo's pure PAYG credit top-up), though `.blend` export pairs nicely with Blender MCP. | **SECONDARY / OPTIONAL** behind Tripo 3D PAYG unless you already pay for Meshy Pro for Blender workflows. |
| **Kling AI** (`kling.ai` / `fal.ai`) | Cinematic T2V/I2V (`Kling 4.0` / `4.5 Preview` / `O3`) + `Kling Image 4.0` with strong physics, camera control, and video-element reference. | **Paid Developer API:** Per-second billing (`~$0.05–$0.23/s` across Turbo/Standard/Pro; `Kling 4.0` 1080p `~1.5 units/s` or `~0.9 units/s` with reference video; `4.5 Preview` draft `~0.42 units/s`). Full commercial rights on paid plans. | **Tier 2 opt-in (`VI_ALLOW_CLOUD_AI=true`)** for 1–2 selective 5s hero establishing shots per episode (10–15% of runtime); auto-sets `containsSyntheticMedia=true` & `is_ai_generated=true`. | **ADOPT FOR TIER 2 CINEMA SHOTS** (alongside `gemini-omni-1.2-flash` and `Higgsfield`). |
| **invideo** (`invideo.io`) | End-to-end prompt-to-stock SaaS video builder. | Subscription SaaS; opaque template/stock licensing and cloud rendering lock-in. | Violates local-first zero-trust (`VSEC-06`), lacks deterministic 60fps HyperFrames control, and produces recognizable SaaS stock-montage patterns that elevate YouTube *Inauthentic Content* demonetization risk. | **REJECT / AVOID.** Redundant and actively harmful to originality moat. |

---

### 1.3 Open-Source Video Automation Harnesses & Multi-Agent Filmmaking Frameworks (2025–2026)

#### A. Code-Driven Compositors, Rendering & Media Pipeline Utilities

| Framework / Tool | License (`VSEC-39` Status) | Runtime & Architecture | Strengths & Weaknesses vs. Our Stack | Verdict |
|---|---|---|---|---|
| **HyperFrames (`v0.10.43`)** (`heygen-com/hyperframes`) | Apache 2.0 CLI/engine (Pro features gated) — **APPROVED** | HTML + CSS + GSAP (`window.__timelines`) + Headless Chromium + FFmpeg (`h264_nvenc` / `h264_videotoolbox`) | Native `check --strict` (safe-zone, WCAG contrast, `sweep_static`), ~450 GSAP blocks, zero React build overhead, runs offline inside `vi-renderer` (`network_mode: none`). Caveat: avoid `<video>` seek inside headless Chrome (`U17`); composite heavy video via FFmpeg. | **PRIMARY COMPOSITOR (Keep & Deepen)** |
| **Remotion** (`remotion-dev/remotion`) | **Source-Available** (Free ≤ 3 employees; **Paid Company License** > 3 employees) — **CAUTION** | React + Chromium + Rust/FFmpeg | Huge ecosystem & strong React component reuse, **but** paid Company License creates scaling friction and React bundling adds build latency inside air-gapped Docker vs plain HyperFrames HTML. | **SKIP** (HyperFrames already covers all needs without Company License) |
| **Motion Canvas** (`motion-canvas/motion-canvas`) | **MIT** — **APPROVED** | TypeScript generator functions + reactive signals + 2D Canvas web editor | Best-in-class procedural vector/technical animation ergonomics; completely free MIT license. Easily exports MP4/image sequences or runs hosted inside HyperFrames (`remotion-to-hyperframes`). | **OPTIONAL SPECIALIST** (for bespoke vector math/UI explainers beyond Archify) |
| **Manim Community** (`ManimCommunity/manim`) | **MIT** — **APPROVED** | Python + Cairo/OpenGL + LaTeX + FFmpeg | Unrivaled for 3Blue1Brown-grade equations, geometric proofs, algorithms, and scientific visuals (`Tech & AI` Profile 1). Renders deterministic 1080p60 MP4 clips offline on CPU inside `vi-renderer`! | **ADOPT FOR PROFILE 1** (pre-rendered 1080p60 clips composited via FFmpeg) |
| **ComfyUI + `ComfyUI-GGUF` + `CacheDiT`** | GPL-3.0 tool (outputs commercial-free) / Apache 2.0 (`ComfyUI-GGUF`, `CacheDiT`) — **APPROVED** | Graph node server (`:8188`), GGUF quantized DiT loading (`city96`), intermediate DiT block caching (`CacheDiT`: **1.4–1.6× faster** with zero retraining) | Essential on RTX 3060 6 GB to run `Z-Image-Turbo` Q4_K_M / Q3_K_S and `SDXL-Lightning` under 4.9 GB VRAM with `/free` immediate unload. | **CORE TIER 1 ART ENGINE** (add `CacheDiT`!) |
| **PySceneDetect** (`Breakthrough/PySceneDetect`) | **BSD 3-Clause** — **APPROVED** | Python + OpenCV (`AdaptiveDetector` / `ContentDetector`) | Automatically splits fetched Pexels/archival B-roll into clean single-shot subclips (preventing jarring mid-clip cuts) and detects accidental jump cuts or flash frames in QA. | **ADOPT** (add to `approved_deps.yaml` for B-roll sub-clipping & QA) |
| **OpenTimelineIO (OTIO)** (`AcademySoftwareFoundation/OpenTimelineIO`) | **Apache 2.0** — **APPROVED** | ASWF/Pixar multi-track editorial interchange API (`.otio` JSON → FCPXML / Premiere / DaVinci Resolve / FFmpeg) | Ideal canonical interchange export alongside `StorySpec` — lets the owner open any auto-generated episode directly in DaVinci Resolve for manual polish on flagship episodes! | **ADOPT IN PHASE 10B+** (export `.otio` sidecar from `AudioFirstTimelineBuilder`) |

#### B. Multi-Agent Filmmaking Research (2025–2026) vs. "AI Slop" Generators

| Framework / Paper | Primary Source | Architectural Pattern | What We Should Steal vs. Reject |
|---|---|---|---|
| **FilmAgent** (Xu et al., Jan 2025) | [arXiv:2501.12909](https://arxiv.org/abs/2501.12909) / `FilmAgent` | Multi-agent crew (Director, Screenwriter, Actor, Cinematographer) in 3D virtual space using ***Critique-Correct-Verify*** and ***Debate-Judge*** loops; outperformed single-agent GPT-o1 baselines using GPT-4o. | **Steal:** Role-separated *Debate-Judge* (already echoed in our `U11` cross-family Qwen/Gemma Pass 2 & Pass 4!) and explicit camera blocking (`camera_motion`, shot scale diversity) per beat. |
| **MovieAgent** (Wu et al., Mar 2025) | [arXiv:2503.11127](https://arxiv.org/abs/2503.11127) / [showlab/MovieAgent](https://github.com/showlab/MovieAgent) | **Hierarchical Chain-of-Thought (CoT)** planning mapping synopsis + **Character Asset Bank** → scene structuring → shot cinematography → audio/subtitle alignment. | **Steal:** Strict Character & Prop Asset Bank indexing (`LoreEntry` + `reusable_media_assets` with canonical sheets/GLBs) *before* shot planning so visual identity never drifts mid-episode. |
| **MAViS** (Aug 2025 / ACL 2026) | [arXiv:2508.13044](https://arxiv.org/abs/2508.13044) / ACL Anthology | End-to-end multimodal storytelling governed by the **3E Principle (*Explore → Examine → Enhance*)** at every stage + *renderability-aware Script Writing Guidelines* + unified narration+music synthesis. | **Steal:** Renderability-aware script constraints (never write abstract metaphors the visual engine can't depict) and stage-level *Examine* gates before spending render compute. |
| **MoneyPrinterTurbo** (`harry0703/MoneyPrinterTurbo`) & **ShortGPT** (`RayVentura/ShortGPT`) | GitHub (`harry0703/MoneyPrinterTurbo`, `RayVentura/ShortGPT`) | Single-prompt LLM script → keyword Pexels/Pixabay stock scrape → `edge-tts` monotone voice → Whisper subtitles → MoviePy concat. | **REJECT AS ANTI-PATTERN:** Classic **"AI Slop"** anatomy — generic Pexels stock loops disconnected from the spoken word, `edge-tts` ToS violation (`VSEC-39`), zero audio-locked pattern interrupts, identical template cadence every upload → trips YouTube's July 15, 2025 ***Inauthentic Content*** demonetization policy and Instagram's 30-day *Aggregator* reach ban. |

#### C. Engineering Contrast: High-Retention Storytelling vs. Robotic "AI Slop"

| Dimension | Robotic "AI Slop" (ShortGPT / MoneyPrinterTurbo Pattern) | Exciting High-Retention Production (V&I Automation Studio V2+) |
|---|---|---|
| **First 2 Seconds (Frame 0)** | Slow fade-in, generic stock drone shot, *"In today's fast-paced world..."* | **Instant visual + narrative tension at `t=0.00s`**: high-contrast human/object/UI hero, sub-riser SFX, contrarian/curiosity hook chosen by Best-of-5 cross-family tournament, zero black frames. |
| **Pacing & Silence** | Fixed slide durations, 1–3s dead air between TTS sentences, static holds. | **Audio-first timeline (`U12`)**: Shorts silence trimmed to `0.10–0.14s`, Parakeet millisecond word sync, visual pattern interrupt every **`1.8–3.0s`**, 100% continuous ambient motion (`U17`). |
| **Visual Grammar** | One repetitive layout (stock clip + centered yellow subtitle) across 100 videos. | **3-Layer Depth Composition + Grammar Rotation**: mix `≥ 3` distinct grammars per episode (Archify 1080p60 morphs, `Z-Image-Turbo` + 2.5D depth parallax + `u2net` cutouts, Three.js/Tripo 3D props, NYT/social/macOS UI cards, Manim, cleared real footage) enforced by `pHash` Hamming `>= 8`. |
| **Audio Craft** | Single flat `edge-tts` voice + loud Pixabay music loop (Content ID risk). | **Multi-speaker cast** (`narrator` + `challenger`/`quote`/`character`), delivery-cue speed/inflection shifts, claim-free `ACE-Step 1.5` / `lyria-4` score ducked `-14 dB` under voice, micro-foley hits synced to UI reveals, EBU R128 `-14 LUFS`. |
| **Originality & Provenance** | Single-article LLM paraphrase. | Multi-source verified `FactClaim[]` (`>= 2` registrable domains) or air-gapped Profile 3 Lore Bible IP, `<= 15%` 8-gram overlap, mandatory HITL sign-off (`VSEC-35`). |

---

## Part 2 — Best Models for Exciting Video Content (2026 Verified Matrix: Tier 1 $0 Local 6 GB VRAM vs. Tier 2 Cloud)

Every model below was audited against primary-source model cards, GitHub `LICENSE` files, `VSEC-39` rules (`src/vi_automation/compliance/licenses.py`), and `jarvis`'s hard ceiling (**6 GB VRAM / 16 GB RAM**, single-tenant `<= 5.0 GB` peak under `SequentialVRAMHandoff`).

### 2.1 Director, Scriptwriter & Fact-Critic SLMs

| Model | Params / Quant | Verified License (`VSEC-39`) | RTX 3060 6 GB Fit | Speed / Role | Verdict |
|---|---|---|---|---|---|
| **`Qwen3.5` (`qwen3.5:4b`)** | 4B `Q4_K_M` (~2.8–3.4 GB w/ `q8_0` KV) | **Apache 2.0** — **SAFE** | **YES (~3.4 GB peak)** | Fast (~45–65 tok/s); strong structured JSON, thinking mode, vision support. Primary TUF Writer/Director. | **TIER 1 PRIMARY (TUF 6 GB)** |
| **`Gemma 4` (`gemma4:e2b-it-qat`)** | ~2.3B effective (`Q4`/QAT, ~2.6–3.4 GB) | **Apache 2.0** *(Gemma 4 moved from custom Gemma Terms to pure Apache 2.0!)* — **SAFE** | **YES (~2.8–3.6 GB peak)** | Fast cross-family Hook Judge, Critic, Fact Verifier & Multimodal Vision QA (`VSEC-16` cross-family rule). | **TIER 1 PRIMARY CRITIC (TUF 6 GB)** |
| **`Gemma 4` (`gemma4:e4b` / `12b-it-qat`)** | E4B (~5.5–6.6 GB w/ vision), 12B (~7.2 GB) | **Apache 2.0** — **SAFE** | **TIGHT / NO** (E4B vision spills to 16 GB RAM; 12B requires Mac M4) | Excellent on **Mac M4 16 GB** for optional flagship local runs (`gemma4:12b-it-qat` or `qwen3.5:9b`). | **MAC M4 OPTIONAL ONLY** |
| **`DeepSeek-R1-Distill-Qwen-7B`** | 7B `Q4_K_M` (~4.7–5.2 GB) | **MIT** (code/distill) + **Apache 2.0** (Qwen base) — **SAFE** | **TIGHT** (~5.1 GB w/ small ctx; exceeds 5.0 GB cap at 8K+ ctx) | Strong chain-of-thought logic, but verbose `<think>` tokens hurt JSON formatting vs `qwen3.5:4b`. | **BACKUP ONLY** |
| **`Llama 3.2` (3B / 11B Vision)** | 3B (~2.2 GB) / 11B (too big) | **Llama 3.2 Community License** (<700M MAU, "Built with Llama" notice; **multimodal EU restrictions**) — **CAUTION** | 3B fits (~2.5 GB) | Weaker structured creative writing than `Qwen3.5:4b` and carries custom license attribution/EU clauses. | **SKIP** (prefer pure Apache 2.0 Qwen3.5 + Gemma 4) |
| **`gemini-4-neon` / `gemini-4-carbon`** | Cloud (1M ctx) | **Paid Commercial API** — **SAFE** | Cloud (`vi-cloud-ai`) | Tier 2 frontier narrative depth + `deep-research-preview-04-2026` grounding. | **TIER 2 PRIMARY** |

### 2.2 Humans, Real Objects & Character Consistency Stills

| Model | Architecture / Quant | Verified License (`VSEC-39`) | RTX 3060 6 GB Fit & Speed | Strengths & Role | Verdict |
|---|---|---|---|---|---|
| **`Tongyi-MAI/Z-Image-Turbo`** | 6B Single-Stream DiT (`GGUF Q3_K_S`/`Q4_K_M`, 8–10 steps, `CFG=1.0`, reuses `qwen3-4b` text encoder) | **Apache 2.0** — **SAFE** | **YES** (~4.4–4.8 GB VRAM via `ComfyUI-GGUF`, ~10–15s / 1024px) | Best-in-class photorealistic humans, physical objects, AND crisp embedded English typography at 6 GB VRAM. | **TIER 1 PRIMARY HERO STILLS (TUF)** |
| **`FLUX.2 [klein]` 4B** (Black Forest Labs) | 4B Rectified Flow Transformer (`GGUF Q4_K_M` via Unsloth/leejet, 4 steps) | **Apache 2.0** (4B variant ONLY) — **SAFE** | **TIGHT** (~13 GB native FP16; ~4.2–4.8 GB GGUF Q4 w/ CPU text encoder offload, slower on 16 GB RAM; fast on Mac M4 via `mflux`) | Sub-second on desktop GPUs; native multi-reference editing for character/object sheets! Great on Mac M4 16 GB or quantized on TUF. | **TIER 1 CHARACTER EDITS / MAC M4** |
| **`FLUX.1-schnell`** | 12B (`GGUF Q4_K_S`, 4 steps) | **Apache 2.0** — **SAFE** | **TIGHT** (~4.8 GB w/ T5-XXL CPU offload, 15–30s; high 16 GB RAM pressure) | Proven fallback; largely superseded on 6 GB VRAM by `Z-Image-Turbo` (half the params, better text, cleaner RAM footprint). | **TIER 1 FALLBACK** |
| **`SDXL-Lightning` (4-step) + Standard IP-Adapter (`ViT-H`)** | SDXL UNet + standard non-FaceID IP-Adapter | **OpenRAIL++-M + Apache 2.0** — **SAFE** | **YES** (~3.8–4.4 GB VRAM, **3–6s / image**) | Fastest batch B-roll & commercial-safe recurring character/prop consistency anchored to canonical Character Sheets (`U5`). | **TIER 1 FAST BATCH & CONSISTENCY** |
| **`FLUX.1-dev` / `SDXL Turbo` / `PuLID` / `InsightFace` / `IP-Adapter-FaceID` / `IP-Adapter-FLUX`** | Various | **Non-Commercial** — **BLOCKED** | N/A | Permanently blocked in `src/vi_automation/compliance/licenses.py`. | **`VSEC-39` HARD-BLOCKED** |
| **`gemini-nano-banana-3`** / **`Kling Image 4.0`** | Cloud (`1K–8K`) | **Paid Commercial API** — **SAFE** | Cloud (`vi-cloud-ai`) | `nano-banana-3` outputs **native transparent RGBA PNGs, 3–6 registered layers, hard-mask edits, and layered SVGs** — directly eliminates `u2net` matte edge artifacts in Tier 2! | **TIER 2 PRIMARY** |

### 2.3 Video & Motion Generation (Honest 6 GB VRAM Reality vs. Cloud)

| Model / Engine | Verified License (`VSEC-39`) | Hardware Reality on `jarvis` (6 GB VRAM / 16 GB RAM) | Quality & Speed Reality | Verdict |
|---|---|---|---|---|
| **1080p60 Hybrid Motion Stack** (`Z-Image-Turbo` + `Depth Anything V2 Small` Apache 2.0 + `Three.js`/`Tripo` GLB + `HyperFrames` + `Archify` + `Manim` + cleared Pexels/Smithsonian/NASA footage) | **100% Apache 2.0 / MIT / CC0 / Commercial Stock** — **SAFE** | **~0.4–4.8 GB sequential** (`0` swap thrash, `h264_nvenc` `<= 0.8 GB`) | **True 1080p60 CFR**, razor-sharp text & diagrams, 10× faster than local video diffusion, zero morphing artifacts. | **TIER 1 PRODUCTION DEFAULT** |
| **`Wan 2.1` (1.3B) / `Wan 2.2` (`TI2V-5B`)** (`Wan-Video/Wan2.2`) | **Apache 2.0** — **SAFE** | `1.3B` fits via aggressive offload (~5.5 GB VRAM + heavy 16 GB RAM paging); **`Wan 2.2 TI2V-5B` natively needs ~24 GB VRAM** (8–16 GB w/ ComfyUI block-swap → swap-thrashes 16 GB host RAM). | 480p–720p @ 16–24 fps; 3–8 min per 5s clip on RTX 3060 laptop; high OOM/swap risk beside `TechRadarBrain`. | **DEFER ON TUF 6 GB** (revisit only if upgrading to ≥ 16 GB VRAM / 32 GB RAM) |
| **`LTX-Video` / `LTX-2` / `LTX-2.3`** (`Lightricks/LTX-2`) | **LTX-2.x Community License** (**Commercial free < $10M annual revenue**; paid > $10M; check Gemma/T5 encoder licenses) — **CONDITIONAL SAFE** | Official `LTX-2` baseline calls for **32 GB VRAM**; FP8/GGUF offload still strains 6 GB VRAM + 16 GB host RAM. | Impressive joint audio-video on desktop 24–32 GB GPUs, impractical on 6 GB laptop GPU. | **DEFER ON TUF 6 GB** (viable via Cloud API or future 24 GB+ GPU) |
| **`SkyReels-V2`** (`SkyworkAI/SkyReels-V2`, 1.3B/14B) | **Skywork Model Community License** (commercial permitted under compliance terms) — **CONDITIONAL** | Same 6 GB VRAM + 16 GB RAM offloading bottleneck for Diffusion Forcing long clips. | Strong autoregressive multi-shot design, too heavy for RTX 3060 6 GB laptop. | **DEFER ON TUF 6 GB** |
| **`FramePack`** (`lllyasviel/FramePack` + HunyuanVideo 13B) | Code: Apache 2.0; **Weights: Tencent Hunyuan Community License — EXPLICITLY EXCLUDES EU, UK, AND SOUTH KOREA** — **GEO-TRAPPED!** | Fits 6 GB VRAM via frame-context packing, **but** runs at **tens of seconds per frame** on RTX 3060 and pushes 16 GB host RAM into swap. | Technical breakthrough for 6 GB hobbyists, **legally unsafe for global monetized YouTube/Instagram channels reaching EU/UK audiences**. | **`VSEC-39` BLOCK (Hunyuan backbone)** unless ported to pure Apache 2.0 weights |
| **Tier 2 Cloud Hero Shots:**<br>• **`gemini-omni-1.2-flash`**<br>• **`Veo 3.1 Lite / Fast / Standard`**<br>• **`Kling 4.0 / 4.5 Preview`**<br>• **`Higgsfield` (`api.higgsfield.ai`)** | **Paid Commercial APIs** *(Note: hard-block Higgsfield Free/Lite web tiers; `Sora 2` permanently dead `410 Gone`)* — **SAFE** | **0 local VRAM** (routed strictly via `vi-cloud-ai` → `vi-squid` `allow_cloud_ai.txt`, `VI_ALLOW_CLOUD_AI=true`) | • `Veo 3.1 Lite`: **$0.05/s (720p), $0.08/s (1080p)**<br>• `gemini-omni-1.2-flash`: **$0.07/s (720p), $0.104/s (1080p)** (3–15s, first/last frame, 6 ref imgs)<br>• `Veo 3.1 Fast`: **$0.10–$0.12/s**; `Standard`: **$0.40/s**<br>• `Kling 4.0`: **~$0.05–$0.23/s**<br>• `Higgsfield API`: PAYG from **$0.07+/s** (already implemented in `src/vi_automation/adapters/cloud/higgsfield.py`). | **TIER 2 SELECTIVE HERO SHOTS** (1–2 clips = 5–10s per episode ≈ $0.35–$1.00/video) |

### 2.4 Expressive Multi-Voice TTS & Commercial-Safe Talking-Head / Lip-Sync

#### A. Multi-Speaker Text-to-Speech (TTS)

| Model | Verified License (`VSEC-39`) | RTX 3060 6 GB Fit | Expressiveness & Multi-Cast Strength | Verdict |
|---|---|---|---|---|
| **`Kokoro-82M` (`kokoro-onnx`)** | **Apache 2.0** — **SAFE** | **0 GB VRAM (CPU)** / <0.5 GB GPU; faster than real-time | Crisp multi-speaker voice blending (`af_heart`, `am_michael`, `bm_george`, `af_bella`), zero GPU lock contention. | **TIER 1 ALWAYS-ON DEFAULT** |
| **`Fun-CosyVoice3-0.5B-2512`** | **Apache 2.0** — **SAFE** | **~2.2 GB VRAM** | Zero-shot 3s voice cloning + emotion/delivery cues (`urgent_hook`, `quiet_tension`, `curious_reveal`). | **TIER 1 EXPRESSIVE GPU PRIMARY** |
| **`Qwen3-TTS` (0.6B / 1.7B)** (`QwenLM/Qwen3-TTS`) | **Apache 2.0** — **SAFE** | **~2.5–4.5 GB VRAM** (0.6B comfortable; 1.7B fits quantized) | 10 languages, 3s cloning, natural **Voice Design** from text descriptions, streaming. | **TIER 1 EXPRESSIVE / VOICE DESIGN** |
| **`Chatterbox` / `Chatterbox-Turbo`** (`ResembleAI`) | **MIT** — **SAFE** | **~0.7 GB (8-bit) to 3.2 GB VRAM** | Highly expressive emotional exaggeration; embeds imperceptible Perth audio watermark (helpful for disclosure provenance). | **TIER 1 EXPRESSIVE ALT** |
| **`VoxCPM` (0.5B) / `VoxCPM2` (2B)** (`OpenBMB/VoxCPM`) | **Apache 2.0** — **SAFE** | 0.5B fits 6 GB; **VoxCPM2 2B prefers 8–16 GB VRAM** | Tokenizer-free diffusion-autoregressive 48 kHz studio speech across 30 languages. Use `0.5B` on TUF 6 GB or `2B` on Mac M4 16 GB. | **TIER 1 ALT (0.5B TUF / 2B Mac)** |
| **`OmniVoice`, `F5-TTS`, `edge-tts`, `ElevenLabs Free`** | `CC-BY-NC` / ToS Violation / Non-Commercial | N/A | Hard-blocked in `licenses.py`. | **`VSEC-39` HARD-BLOCKED** |
| **`gemini-3.8-flash-tts`** / **ElevenLabs Starter+** | **Paid Commercial API** — **SAFE** | Cloud (`vi-cloud-ai`) | `gemini-3.8-flash-tts`: ~$0.014–$0.027/min, multi-speaker dialogue, inline `<sigh>`/`<short pause>` tags, Voice Design. | **TIER 2 PRIMARY** |

#### B. Talking-Head & Lip-Sync Commercial License Audit (2026 Primary Verification)

| Model | Official GitHub Repo | Verified License | Commercial-Safe Verdict (`VSEC-39`) | 6 GB VRAM Feasibility & Caveat |
|---|---|---|---|---|
| **`EchoMimic` (V1 / V2 / V3)** | `antgroup/echomimic_v3` / `BadToBest/EchoMimic` | **Apache 2.0** (code & weights; Ant claims zero rights on outputs) | **COMMERCIAL-SAFE (APPROVED)** | V1/V2 quantized fits ~5 GB w/ offload; ideal for stylized presenter inserts (auto-sets synthetic disclosure if realistic). |
| **`MuseTalk`** | `TMElyralab/MuseTalk` | **MIT** (code & weights) | **COMMERCIAL-SAFE WITH AUDIT** | Fast real-time lip-sync (~3–4 GB VRAM); **must audit bundled helpers** (`Whisper` MIT, `DWPose` Apache 2.0, `S3FD` — ensure zero InsightFace/non-commercial detector pulled in). |
| **`LivePortrait`** | `KlingAIResearch/LivePortrait` | **MIT** (core code & weights) | **CONDITIONAL — INSIGHTFACE TRAP!** | **CRITICAL:** Default repo pulls **InsightFace** (`VSEC-39` banned non-commercial weights!). Maintainers explicitly note commercial users **must swap InsightFace → MediaPipe or commercially cleared SCRFD** before deployment. |
| **`Sonic`** | `jixiaozhong/Sonic` | **Non-Commercial License** | **`VSEC-39` HARD-BLOCKED** | Explicitly non-commercial on GitHub; authors direct commercial users to Tencent Cloud paid API. Add `"sonic-lipsync"` / `"jixiaozhong-sonic"` to `BANNED_MODEL_PATTERNS`. |
| **`Hallo2`** | `fudan-generative-vision/hallo2` | **Research / Custom S-Lab Restrictions** | **`VSEC-39` HARD-BLOCKED** | Academic/non-commercial sub-module restrictions make it unsafe for monetized channels. Add `"hallo2"` to `BANNED_MODEL_PATTERNS`. |

### 2.5 Music & Foley SFX

| Model / Source | Verified License (`VSEC-39`) | RTX 3060 6 GB Fit | Content ID & Quality Verdict | Verdict |
|---|---|---|---|---|
| **`ACE-Step 1.5` (2B)** (`ACE-Music/ACE-Step-1.5`) | **MIT** (trained on licensed/PD/synthetic commercial-clean pipeline) — **SAFE** | **YES (< 4.0 GB VRAM)** | Fast, multi-genre structural instrumentals & stems; zero Content ID risk; fits cleanly inside 5.0 GB budget. | **TIER 1 PRIMARY SCORE ENGINE** |
| **FreePD + Openverse (`license=cc0,pdm,by`)** | **CC0 / CC-BY** — **SAFE** | **0 GB VRAM** | Zero-GPU fallback BGM + bundled offline micro-foley SFX (`riser`, `whoosh`, `ui_click`, `low_hit`) with auto-attribution. | **TIER 1 FOLEY & FALLBACK** |
| **`YuE` / `YuE2`** (`multimodal-art-projection/YuE`) | Transitioned from CC-BY-NC → **Apache 2.0** (verify per-checkpoint card for YuE2!) — **VERIFY PER TAG** | **NO on 6 GB** (7B + 1B dual-LM requires 16–24 GB VRAM / very slow offload) | High full-song vocal quality, impractical on RTX 3060 6 GB laptop. | **SKIP ON TUF 6 GB** |
| **`DiffRhythm` / `DiffRhythm2`** (`ASLP-lab/DiffRhythm`) | DiT: **Apache 2.0**; **VAE: Stability AI Community License (<$1M rev)** — **CONDITIONAL** | Fits ~5–6 GB w/ FP16/offload | Fast full-length song DiT, **but** inherited Stability VAE adds revenue-threshold tracking vs pure MIT `ACE-Step 1.5`. | **SECONDARY** (prefer MIT `ACE-Step 1.5`) |
| **`Stable Audio Open 1.0`** (`stabilityai/stable-audio-open-1.0`) | **Stability AI Community License** (commercial free **< $1M annual revenue**; enterprise required >= $1M) — **CONDITIONAL** | **YES (~3.5 GB VRAM)** | Strong 30s **procedural Foley SFX** generator (door clicks, cinematic hits, ambient beds) under <$1M revenue threshold. | **OPTIONAL TIER 1 CUSTOM SFX** (monitor $1M revenue cap) |
| **`Meta MusicGen` (`AudioCraft`) / `Pixabay Audio`** | `CC-BY-NC 4.0` / Rogue Content ID claims | N/A | Permanently blocked (`VSEC-39`). | **`VSEC-39` HARD-BLOCKED** |
| **`lyria-4`** (Google Gemini `v1beta`) | **Paid Commercial API** (**$0.10/song**, SynthID + C2PA) — **SAFE** | Cloud (`vi-cloud-ai`) | 48 kHz stereo WAV, 45s–5 min, multi-turn stem editing & localized inpainting; zero Content ID risk. | **TIER 2 PRIMARY** |

### 2.6 Vision-Language QA & Critique

| Model | Verified License (`VSEC-39`) | RTX 3060 6 GB Fit | Role in Pipeline | Verdict |
|---|---|---|---|---|
| **`Qwen3.5:4b` (Vision)** | **Apache 2.0** — **SAFE** | **YES (~3.6 GB w/ `q8_0` KV)** | Layer 6 technical layout inspector on `review-beats.jpg` / `review-phone.jpg` (text clipping, safe-zone collision, excess whitespace). | **TIER 1 LAYOUT VLM** |
| **`Gemma 4 E2B` (`gemma4:e2b-it-qat`, Vision)** | **Apache 2.0** — **SAFE** | **YES (~3.0–3.6 GB)** | Layer 6 aesthetic & Frame-0 Hook Visual Punch judge (`1–10`) + narration-to-frame semantic check. | **TIER 1 AESTHETIC VLM** |
| **`Qwen3.5:9b` / `Gemma 4 E4B` (Vision)** | **Apache 2.0** — **SAFE** | **NO on TUF 6 GB** (Mac M4 16 GB only) | Optional higher-fidelity Mac dev critique. | **MAC M4 OPTIONAL** |
| **`gemini-decision-2`** (`v1beta`) | **Paid Commercial API** (**$0.10 / 1M input tok**, 0 output tok) — **SAFE** | Cloud (`vi-cloud-ai`) | Calibrated multimodal `noul` (`[0, 1]`) & rubric `score` over full rendered MP4 + audio for synthetic disclosure, originality, and retention pre-scoring. | **TIER 2 PRIMARY QA & PROXY REWARD** |

### 2.7 Recommended `VSEC-39` Delta Updates to `src/vi_automation/compliance/licenses.py`

Based on this Track 4 primary-source audit, add the following entries to `BANNED_MODEL_PATTERNS` / `BANNED_SOURCE_PATTERNS` in `src/vi_automation/compliance/licenses.py`:
- **Add hard blocks:** `"hunyuanvideo"`, `"framepack-hunyuan"` (EU/UK/KR territorial exclusion), `"hallo2"`, `"jixiaozhong-sonic"`, `"sonic-lipsync"`, `"tripo-free"`, `"tripo3d-free"`, `"liveportrait-insightface"`, `"invideo"`.
- **Add conditional commercial license codes (with revenue/attribution metadata flags):** `"LTX-2-COMMUNITY"` (<$10M revenue), `"SKYWORK-COMMUNITY"`.
- **Upgrade `gemma4` license metadata** from `"GEMMA-TERMS"` → `"APACHE-2.0"` (retaining `"GEMMA-TERMS"` only for older Gemma 2/3 checkpoints if ever encountered).

---

## Part 3 — Interactive "Concept Studio" UI Upgrade Plan (Concept Selection → Live Video Generation)

### 3.1 Codebase-Exact Gap Audit (`apps/web/`, `vi-api`, `vi-worker`)

Inspecting the actual repository files surfaced **five exact architectural gaps** that must be closed to go from static review mockups to an interactive Concept-to-Video Studio:

1. **Mock Studio Data & Mock Video Player (`apps/web/`):**
   - `apps/web/lib/bff/studio-data.ts` (`getStudioSnapshot()`) serves hardcoded sample episodes (`ep-2026-1226-*`) and keeps tickets in an in-memory `Map` (`ticketLedger`).
   - `apps/web/components/ReviewWorkbench.tsx` renders static `<div>` player frames (`studio-player-16x9` / `studio-player-9x16`) with a fake progress bar — no HTML5 `<video>` element or Range-streaming endpoint exists yet.
2. **In-Memory `vi-api` State (`src/vi_automation/api/app.py`):**
   - `ApiState` holds `episodes`, `tickets`, `analytics_snapshots`, and `template_scores` in Python dicts/lists rather than querying PostgreSQL 18 (`src/vi_automation/db/models.py`), even though `compose.yaml` already connects `vi-api` to `vi_db` with `pg_app_pw`!
3. **Latent BFF ↔ `vi-api` Field-Name Mismatch Bug:**
   - `apps/web/app/api/tickets/mint/route.ts` validates and forwards `camelCase` (`episodeId`, `artifactSha256`) directly to `vi-api` `/api/v1/tickets/mint`, whereas `TicketMintRequest` in `src/vi_automation/api/app.py` expects `snake_case` (`episode_id`, `artifact_sha256`) with `ConfigDict(extra="forbid")` — causing HTTP `422` whenever `VI_BFF_STANDALONE_FALLBACK` is off. Phase 10A must normalize BFF↔API serialization cleanly.
4. **Idle Worker Loop (`src/vi_automation/worker/main.py`):**
   - `vi-worker` currently runs a 30-second `SELECT 1` heartbeat without claiming jobs from Postgres or invoking `MultiPassScriptPipeline`, `AudioFirstTimelineBuilder`, `vi-renderer`, or `SequentialVRAMHandoff`.
5. **Security Assets Already Ready (Zero Weakening Needed):**
   - `compose.yaml` **already** mounts `./data/review-out:/data/review-out:ro` and `./data/approved-exports:/data/approved-exports:ro` into `vi-api` (while keeping `vi-web` stateless with zero media mounts!).
   - `apps/web/lib/security/crypto.ts` (`buildStrictCsp`) **already** includes `"media-src 'self' blob:"` and `"img-src 'self' data: blob:"`, so streaming MP4s and review beat sheets from same-origin `/api/media/...` requires **zero CSP relaxation** (`VSEC-24` remains 100% intact).

---

### 3.2 End-to-End Concept Studio & Media Streaming Architecture

```text
MacBook Air M4 Browser (Tailscale Private https://jarvis.tail3f5210.ts.net:8443)
   │  VSEC-24: Tailscale-User-Login + Strict Host + Origin CSRF + CSP Nonces
   ▼
[vi-web: Next.js 16 BFF (127.0.0.1:18300, stateless)]
   ├── /create              -> Concept Studio (Source Picker -> Config -> Hook/Beat Studio -> Live Jobs)
   ├── /review              -> Real <video> Range Player + Safe-Zone Overlay + Pairwise A/B & Thumbs + 2-Step Ticket
   ├── /api/v1/[...path]    -> Authenticated JSON proxy (X-Service-Token + X-Verified-Owner)
   └── /api/media/[ep]/[v]  -> Authenticated HTTP 206 Partial Content Range streaming proxy
          │  (vi_web_internal network only)
          ▼
[vi-api: Model-Free FastAPI (:8000, mounts /data/review-out:ro)]
   ├── GET  /v1/concepts              (Postgres story_clusters + TechRadar vault mirror + LoreEntry)
   ├── POST /v1/concepts/custom       (custom topic / URL -> enqueues vi-fetcher -> vi-intake-parser)
   ├── POST /v1/jobs/preview-hooks    (enqueues fast Pass 1+2 Hook & Beat preview job)
   ├── POST /v1/jobs/generate         (locks approved hook/beats -> enqueues full render job)
   ├── GET  /v1/jobs & /v1/jobs/{id}  (live stage checkpoints + ETA + GPU blackout state)
   ├── GET  /v1/media/{ep}/{variant}  (strict Range streamer: 9x16_proxy, 16x9_proxy, beats_jpg, phone_jpg)
   └── POST /v1/reviews/feedback      (thumbs, reason tags, pairwise A/B winner -> human_preferences)
          │
          ▼  PostgreSQL 18 + pgvector (vi_db)
[vi-worker: Autonomous Executor (SELECT ... FOR UPDATE SKIP LOCKED)]
   ├── Acquires SequentialVRAMHandoff (/run/gpu-arbiter/gpu.lock, <= 5.0 GB VRAM, outside VSEC-40 blackouts)
   ├── Stages: intake -> hooks_preview -> script_compile -> voice_align -> art_depth -> music -> render (vi-renderer network_mode:none) -> qa_vlm -> review_out
   └── Writes atomic episode_stage_checkpoints + SHA-256 sealed proxy & master MP4s
```

---

### 3.3 The New `/create` (Concept Studio) 4-Step Interactive Workflow

Add a sixth top-bar navigation item (`Create`, icon `Wand2` / `PlusCircle`) to `apps/web/components/StudioShell.tsx` (`NavKey = "overview" | "create" | "review" | "profiles" | "analytics" | "security"`) routing to `apps/web/app/create/page.tsx` backed by client workbench `apps/web/components/ConceptStudio.tsx`:

1. **Step 1 — Concept Discovery & Ingestion (4 Unified Sources):**
   - **Auto-Discovered Clusters (`story_clusters`):** Ranked cards showing verified multi-domain `FactClaim` count, source domains, freshness, and Layer 1 Contextual Bandit predicted reward score (`E[R | context]`).
   - **`TechRadarBrain` Vault Bridge:** Live read-only search over Syncthing receive-only mirror via `FilesystemVaultReader` (`src/vi_automation/sourcing/techradar_bridge.py` — strictly `.md <= 200 KB`, hard-excluding `Clippings/`).
   - **Profile 3 Air-Gapped Lore Bible:** Select active canon arc / character sheets from `lore_entries` (`is_canon = true`, zero external feeds).
   - **Custom Topic / URL Entry:** Owner enters a freeform prompt, thesis, or primary source URLs. URLs are NEVER fetched by `vi-web` or `vi-api`; instead `vi-api` inserts a `custom_intake` job picked up by `vi-fetcher` → `vi-squid` (`allow_stories.txt`) → `vi-intake-parser` (`network_mode: none`, ClamAV + YARA + prompt-injection scoring, `VSEC-16` / `VSEC-36`).
2. **Step 2 — Production & Creative Controls:**
   - **Channel Profile:** `tech_ai_explainers`, `history_psych_stories`, `scifi_original_shorts` (auto-populates Style DNA, language, and rotation cooldown warnings).
   - **Target Format:** `9:16 Short/Reel`, `16:9 Long-Form`, or `Both + 3 Derived Shorts` (canonical `StorySpec` multi-format compilation).
   - **Pacing & Style DNA:** Style kit (`cobalt-studio`, `warm-archival`, `amber-cinema`), target WPM envelope (`145–165` Shorts / `135–155` Long), visual grammar mix selector (enforces `>= 3` grammars and warns if colliding with `visual_rotation_history`).
   - **Multi-Speaker Cast:** Assign `narrator`, `challenger`, `quote`, or `character_a/b` voice profiles (`kokoro-onnx` CPU blends or TUF GPU `Fun-CosyVoice3` / `Qwen3-TTS`).
   - **Visual Engine Mode:** Default **Tier 1 Local 1080p60 Hybrid ($0)** (`Z-Image-Turbo` + 2.5D Depth + Archify + HyperFrames Registry + cleared B-roll) · optional **Tier 2 Cloud Hero Shots** toggle (disabled & greyed out unless `VI_ALLOW_CLOUD_AI=true`, displaying pre-flight USD budget cap from `EpisodeBudgetLedger`).
3. **Step 3 — Interactive Hook Tournament & Beat Storyboard Gate (Before Spending Render Compute!):**
   - Clicking **"Draft Hooks & Storyboard"** dispatches a fast (~20–40s) `stage_limit="storyboard_preview"` job running `U11` Pass 1 (fact-anchored outline) + Pass 2 (**Best-of-5 Hook Tournament** across `curiosity_gap`, `contrarian_stat`, `mid_action_cliffhanger`, `myth_bust`, `visual_contrast` scored by cross-family `gemma4:e2b-it-qat`).
   - UI displays all **5 ranked hooks** with Gemma's rationale + editable beat cards (`narration`, `speaker_id`, `visual_grammar`, `registry_block_id`, `sfx_cue_type`, `duration_hint_s`).
   - Selecting one hook over the other 4 **automatically logs 4 implicit pairwise preferences (`winner > loser_i`) into `human_preferences`** — turning normal creative workflow into free RL training signal!
4. **Step 4 — Live Generation Queue & Real-Time Stage Telemetry:**
   - Clicking **"Render Episode"** calls `POST /api/v1/jobs/generate` with the locked `hook_candidate_id` + beat overrides, queuing `generation_jobs` for `vi-worker`.
   - Live status panel polls `GET /api/v1/jobs/{jobId}` every `3s` (or Server-Sent Events `GET /api/v1/jobs/{jobId}/events` over same-origin `connect-src 'self'`), displaying each checkpoint (`script_compile` → `voice_align` → `art_depth` → `music` → `render_60fps` → `qa_vlm` → `review_ready`), live NVML VRAM usage, `VSEC-40` blackout countdown if deferred, and a direct **"Open in Review →"** link upon completion.

---

### 3.4 Authenticated HTTP Range Streaming (`/api/media/[episodeId]/[variant]`) & `/review` Upgrades

To replace the mock player in `ReviewWorkbench.tsx` with real zero-lag HTML5 `<video>` playback while preserving **100% of `VSEC-01`, `VSEC-24`, `VSEC-36`, and `VSEC-38`**:

1. **FastAPI `vi-api` Internal Media Streamer (`GET /v1/media/{episode_id}/{variant}`):**
   - **Strict Path Safety:** Validate `episode_id` against `^[a-z0-9][a-z0-9_-]{2,127}$` and `variant` strictly against an enum allowlist: `{"short_9x16_proxy": "short-9x16.proxy.mp4", "long_16x9_proxy": "long-16x9.proxy.mp4", "short_9x16_master": "short-9x16.mp4", "review_beats": "review-beats.jpg", "review_phone": "review-phone.jpg"}`.
   - Resolve strictly under `/data/review-out/<episode_id>/<filename>`, verify `not path.is_symlink()` and `path.resolve().is_relative_to(review_root)`, and open with `os.O_RDONLY | os.O_NOFOLLOW`.
   - **Full RFC 9110 Byte-Range Support (`206 Partial Content`):** Parse single `Range: bytes=start-end` header (reject malformed/multi-range with `416 Range Not Satisfiable`), stream 256 KiB chunks via `StreamingResponse`, and return `Accept-Ranges: bytes`, `Content-Range: bytes start-end/total`, `Content-Length`, `Content-Type: video/mp4` (or `image/jpeg`), `X-Content-Type-Options: nosniff`, `Cache-Control: private, no-store`.
2. **Next.js 16 BFF Streaming Proxy (`apps/web/app/api/media/[episodeId]/[variant]/route.ts`):**
   - Runs `resolveVerifiedRouteOwner(request)` (mandatory Tailscale owner check — zero unauthenticated access!).
   - Forwards the browser's `Range` header + `X-Service-Token` + `X-Verified-Owner` to `http://vi-api:8000/v1/media/...` and pipes `upstreamRes.body` directly as a Web `ReadableStream` (never buffers full MP4 in `vi-web`'s 512 MB RAM container!).
   - Applies strict headers (`Cross-Origin-Resource-Policy: same-origin`, `X-Content-Type-Options: nosniff`, `Cache-Control: private, no-store`).
3. **Zero-Inline-Style CSP Compliance (`VSEC-24`):**
   - Render `<video controls playsInline preload="metadata" className="w-full h-full object-contain bg-black" src={`/api/media/${active.episodeId}/${aspectMode === "9:16" ? "short_9x16_proxy" : "long_16x9_proxy"}`} />` with the safe-zone guide rendered as an absolute Tailwind overlay (`pointer-events-none`, zero inline `style={{}}` attributes!).
   - Display actual `review-beats.jpg` and `review-phone.jpg` QA contact sheets in an expandable lightbox tab right below the player.
4. **Structured Feedback & Pairwise A/B Rating Directly in `/review`:**
   - Add a compact **"RL Signal & Critique"** strip inside `ReviewWorkbench.tsx` next to the two-step ticket box:
     - **Quick Score (`1–5` stars or Thumbs Up / Down)** + structured multi-select failure tags (`weak_hook`, `slow_pacing`, `caption_overlap`, `visual_mismatch`, `robotic_voice`, `audio_mix`, `banger_keep`).
     - **Optional Pairwise A/B Mode (`Compare Variant A vs B`):** When `render --batch` produces two hook or visual-grammar variants for the same concept, render synchronized dual players side-by-side with **"Prefer A" / "Tie" / "Prefer B"** + 1-line reason → persists directly to `human_preferences` (`source='review_ab'`) and updates Elo/Bradley-Terry ratings immediately!

---

## Part 4 — Video, Asset & Trajectory Storage Architecture (`jarvis` 167 GB NVMe + Postgres 18 + `pgvector` + Restic)

### 4.1 Hard NVMe Space Budget (`167 GB` Total / `~64 GB` Free / `G1` `25 GB` Hard Stop)

Because `src/vi_automation/security/disk_guard.py` enforces `DEFAULT_MIN_FREE_DISK_GB = 25`, `jarvis`'s **usable active budget for V&I Automation is strictly `~39 GB`** (`64 GB - 25 GB`). Unbounded video renders or duplicate model weights would halt the pipeline within weeks. The concrete ceiling allocation below guarantees steady-state stability:

| Storage Tier | Host Path | Hard Cap | Retention / Eviction Policy | Backed Up by Restic? |
|---|---|---|---|---|
| **1. Local AI Weights (Pinned GGUF/ONNX/Safetensors)** | `data/models/` + Ollama store | **16.0 GB** | Static allowlist (`qwen3.5:4b` ~2.8 GB, `gemma4:e2b` ~3.0 GB, `Z-Image-Turbo Q4/Q3` ~4.5 GB, `Kokoro-82M` ~0.3 GB, `Parakeet 0.6B` ~1.2 GB, `CosyVoice3` ~1.5 GB, `ACE-Step 1.5` ~2.2 GB, `Depth Small` + `u2net` ~0.3 GB). Zero unused checkpoints! | **No** (re-downloadable via verified SHA-256 manifest) |
| **2. Content-Addressed Reusable Asset Cache** | `data/asset-cache/<sha[:2]>/<sha>.<ext>` | **8.0 GB** | Immutable deduplicated store for cleared B-roll clips, `Z-Image-Turbo` hero stills, `Tripo 3D` `.glb` props, micro-foley WAVs, and Character Sheets. LRU-evicts unreferenced non-canon assets `> 60d` when `> 7.2 GB` (never evicts `is_pinned=true` Lore/Brand assets). | **Selective** (canon Character Sheets, `.glb` props, SFX bank ONLY) |
| **3. Active Scratch & Render Bundles** | `data/raw-media/`, `data/render-bundles/`, `data/render-out/` | **6.0 GB** | Auto-purged by `purge_expired_temp_artifacts()` (`disk_guard.py`) after **7 days** (or **48h** if free space `< 32 GB`). | **No** (excluded in `restic-excludes.txt`) |
| **4. Review Proxies + Approved Exports** | `data/review-out/` + `data/approved-exports/` | **5.0 GB** | **Proxy Review MP4s:** `720p` 30fps CRF 26 (`~3–6 MB/min`) for fast Tailscale playback. **Masters:** `1080p60` 8–12 Mbps (`~60–90 MB/min`) moved to Restic/R2 cold archive & pruned locally **14 days post-publish** once `publish_receipts` + `T+7d` analytics confirm upload! | **Archive pre-prune** (master metadata/StorySpecs always; masters to R2 cold archive) |
| **5. Postgres 18 (`vi_pgdata`) + Nightly Dumps + Creative IP** | `vi_pgdata`, `data/backup/pg/`, `data/scripts/`, `data/storyboards/`, `data/brand-templates/` | **2.5 GB** | Keep 14 nightly `pg_dump -Fc` dumps (`~10–50 MB` each), plus all JSON `StorySpec`s, trajectories, embeddings, and LoRA datasets. | **Yes — Nightly DB dump + Weekly Restic (`VSEC-14`)** |
| **6. Emergency Headroom Above `G1` 25 GB Stop** | Unallocated buffer | **1.5 GB+** | Guarantees `disk_guard.py` always sees `>= 26.5 GB` free under peak burst renders. | — |
| **TOTAL ACTIVE FOOTPRINT** | | **<= 37.5 GB** | **Leaves >= 26.5 GB free (> 25 GB `G1` hard stop)** | |

---

### 4.2 PostgreSQL 18 + `pgvector` Schema Extensions (5 New Tables)

Extending the existing 18 tables in `src/vi_automation/db/models.py` (`alembic/versions/0007_concept_studio_assets_and_rl.py`), keeping SQLite-compatible `VectorType(1024)` + Postgres `HNSW (vector_cosine_ops)` indexes:

```sql
-- 1. Interactive Concept Studio Job Queue (claimed by vi-worker via FOR UPDATE SKIP LOCKED)
CREATE TABLE vi.generation_jobs (
    id                  BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    job_id              VARCHAR(128) NOT NULL UNIQUE,
    episode_id          VARCHAR(128) REFERENCES vi.episodes(episode_id) ON DELETE SET NULL,
    channel_profile_id  VARCHAR(128) NOT NULL,
    source_kind         VARCHAR(32)  NOT NULL,  -- 'story_cluster' | 'techradar_vault' | 'lore_bible' | 'custom_topic'
    source_ref          TEXT         NOT NULL,
    config_json         JSONB        NOT NULL DEFAULT '{}'::jsonb, -- format, style_kit, cast, visual_engine, cloud_opt_in
    stage_limit         VARCHAR(32)  NOT NULL DEFAULT 'review_ready', -- 'storyboard_preview' | 'review_ready'
    status              VARCHAR(32)  NOT NULL DEFAULT 'queued', -- queued|running|awaiting_hook_pick|deferred_blackout|completed|failed|cancelled
    current_stage       VARCHAR(32)  NOT NULL DEFAULT 'queued',
    progress_pct        SMALLINT     NOT NULL DEFAULT 0,
    hook_candidates_json JSONB       NOT NULL DEFAULT '[]'::jsonb, -- Pass 2 Best-of-5 candidates + Gemma scores
    selected_hook_idx   SMALLINT,
    owner_overrides_json JSONB       NOT NULL DEFAULT '{}'::jsonb,
    error_detail        TEXT,
    created_by          VARCHAR(128) NOT NULL,
    created_at          TIMESTAMPTZ  NOT NULL DEFAULT now(),
    started_at          TIMESTAMPTZ,
    completed_at        TIMESTAMPTZ
);
CREATE INDEX ix_generation_jobs_status_created ON vi.generation_jobs (status, created_at);

-- 2. Full Episode Decision Trajectory (Context + Action + Proxy/Real Rewards for RL Layers 1-3)
CREATE TABLE vi.episode_trajectories (
    id                    BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    episode_id            VARCHAR(128) NOT NULL UNIQUE REFERENCES vi.episodes(episode_id) ON DELETE CASCADE,
    channel_profile_id    VARCHAR(128) NOT NULL,
    policy_version        VARCHAR(64)  NOT NULL,  -- e.g. 'prompt-v14' or 'qwen3.5-vi-dir:v3'
    bandit_mode           VARCHAR(16)  NOT NULL,  -- 'exploit' | 'explore' | 'manual'
    context_vector_json   JSONB        NOT NULL,  -- compressed bandit features (profile, topic_pca32, format, cast, wpm)
    action_arm_json       JSONB        NOT NULL,  -- {hook_archetype, visual_grammar_mix, style_kit, pacing_bucket}
    prompt_messages_json  JSONB        NOT NULL,  -- sanitized Pass 1-5 prompt/completion traces (zero untrusted raw docs!)
    proxy_reward_json     JSONB        NOT NULL DEFAULT '{}'::jsonb, -- vlm_punch, hook_judge, pacing_score, audio_score
    proxy_reward_scalar   DOUBLE PRECISION,
    real_reward_24h       DOUBLE PRECISION,
    real_reward_7d        DOUBLE PRECISION,
    real_reward_28d       DOUBLE PRECISION,
    reflection_notes      TEXT,                   -- Layer 2 Reflexion / GEPA textual diagnosis
    created_at            TIMESTAMPTZ  NOT NULL DEFAULT now(),
    updated_at            TIMESTAMPTZ  NOT NULL DEFAULT now()
);

-- 3. Human Preferences (Implicit Hook Picks + /review Thumbs + Pairwise A/B Comparisons)
CREATE TABLE vi.human_preferences (
    id                  BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    pref_id             VARCHAR(128) NOT NULL UNIQUE,
    channel_profile_id  VARCHAR(128) NOT NULL,
    comparison_kind     VARCHAR(32)  NOT NULL,  -- 'hook_tournament' | 'review_ab_video' | 'review_thumbs' | 'storyboard_edit'
    prompt_context      TEXT         NOT NULL,  -- sanitized FactClaims + constraints input
    chosen_ref          VARCHAR(128) NOT NULL,  -- episode_id or hook_candidate_id
    chosen_payload      JSONB        NOT NULL,
    rejected_ref        VARCHAR(128),
    rejected_payload    JSONB,
    rating_1_to_5       SMALLINT,
    reason_tags_json    JSONB        NOT NULL DEFAULT '[]'::jsonb, -- ['weak_hook','slow_pacing','banger_keep',...]
    reason_text         TEXT,
    elo_delta           DOUBLE PRECISION,
    labeled_by          VARCHAR(128) NOT NULL,
    created_at          TIMESTAMPTZ  NOT NULL DEFAULT now()
);
CREATE INDEX ix_human_preferences_profile_kind ON vi.human_preferences (channel_profile_id, comparison_kind, created_at);

-- 4. Per-Beat Audience Retention Curves (YouTube elapsedVideoTimeRatio 100-bin + IG skip mapping)
CREATE TABLE vi.beat_retention_curves (
    id                    BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    episode_id            VARCHAR(128) NOT NULL REFERENCES vi.episodes(episode_id) ON DELETE CASCADE,
    platform              VARCHAR(32)  NOT NULL,  -- 'youtube_short' | 'youtube_long' | 'instagram_reel'
    window                VARCHAR(16)  NOT NULL,  -- 'T+24h' | 'T+7d' | 'T+28d'
    beat_id               VARCHAR(64)  NOT NULL,
    beat_index            SMALLINT     NOT NULL,
    start_s               DOUBLE PRECISION NOT NULL,
    end_s                 DOUBLE PRECISION NOT NULL,
    retention_start_ratio DOUBLE PRECISION NOT NULL, -- audienceWatchRatio at beat start
    retention_end_ratio   DOUBLE PRECISION NOT NULL, -- audienceWatchRatio at beat end
    drop_velocity_per_s   DOUBLE PRECISION NOT NULL, -- (start - end) / duration
    relative_perf_avg     DOUBLE PRECISION,          -- YouTube relativeRetentionPerformance [0..1]
    cliff_tag             VARCHAR(32),               -- 'hook_cliff' | 'mid_drop' | 'rewatch_spike' | 'stable'
    visual_grammar        VARCHAR(64)  NOT NULL,
    registry_block_id     VARCHAR(128),
    captured_at           TIMESTAMPTZ  NOT NULL DEFAULT now(),
    UNIQUE (episode_id, platform, window, beat_id)
);

-- 5. Content-Addressed Semantic Reusable Media Asset Bank (1024-dim bge-m3 pgvector!)
CREATE TABLE vi.reusable_media_assets (
    id                  BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    sha256              VARCHAR(64)  NOT NULL UNIQUE,
    asset_kind          VARCHAR(32)  NOT NULL,  -- 'broll_video' | 'hero_still' | 'glb_3d' | 'foley_sfx' | 'bgm_stem' | 'character_sheet'
    cache_rel_path      VARCHAR(512) NOT NULL,  -- e.g. 'data/asset-cache/9f/9f86d0....mp4'
    mime_type           VARCHAR(128) NOT NULL,
    byte_size           BIGINT       NOT NULL,
    duration_s          DOUBLE PRECISION,
    width               INTEGER,
    height              INTEGER,
    fps                 DOUBLE PRECISION,
    style_kit           VARCHAR(64),
    semantic_caption    TEXT         NOT NULL,
    tags_json           JSONB        NOT NULL DEFAULT '[]'::jsonb,
    embedding           VECTOR(1024),           -- BAAI/bge-m3 semantic embedding for cosine reuse lookup!
    license_code        VARCHAR(64)  NOT NULL,  -- VSEC-39 verified
    commercial_cleared  BOOLEAN      NOT NULL DEFAULT TRUE,
    attribution_line    TEXT,
    reuse_count         INTEGER      NOT NULL DEFAULT 0,
    is_pinned           BOOLEAN      NOT NULL DEFAULT FALSE, -- true for canon sheets / signature SFX / GLBs
    last_used_at        TIMESTAMPTZ  NOT NULL DEFAULT now(),
    created_at          TIMESTAMPTZ  NOT NULL DEFAULT now()
);
CREATE INDEX ix_reusable_media_assets_embedding_hnsw
    ON vi.reusable_media_assets USING hnsw (embedding vector_cosine_ops);
```

> **Why Semantic `reusable_media_assets` Saves Both GPU Time & Disk:** Before running `Z-Image-Turbo` (15s GPU) or calling `vi-media-fetch` / `Tripo 3D`, the visual director queries `ORDER BY embedding <=> $beat_vec LIMIT 3` filtered by `license_code` and `style_kit`. If a cleared 3D microchip `.glb`, NASA orbital shot, or CC0 micro-foley cue matches (`cosine >= 0.86`) and wasn't used in the last 5 episodes (`anti-template cooldown`), it reuses the immutable cached file in `0 ms` with `0 bytes` extra NVMe usage!

---

### 4.3 Content-Addressed Cache, Proxy/Master Split & Restic + `age` / Cloudflare R2 Cold Archive

1. **Content-Addressed Immutable Cache (`data/asset-cache/<sha256[:2]>/<sha256>.<ext>`):**
   - Written atomically (`temp -> fsync -> os.replace`, mode `0444` read-only after creation) by `vi-worker` after `vi-intake-parser` or local ComfyUI generation.
   - Render bundles under `data/render-bundles/<episode_id>/assets/` reference cached files via **hardlinks** (`os.link`, same NVMe filesystem) — zero duplicate disk bytes and instant deletion when the 7-day scratch purge runs!
2. **Proxy vs. Master Video Discipline:**
   - Upon render completion, `vi-renderer` writes **two** outputs:
     - **Master (`data/approved-exports/<ep>-9x16.mp4`):** `1080×1920`, `60 fps CFR`, H.264 `8–12 Mbps`, AAC 48 kHz 192 kbps, `+faststart`, C2PA preserved, SHA-256 sealed (`VSEC-38`).
     - **Review Proxy (`data/review-out/<ep>/short-9x16.proxy.mp4`):** `720×1280`, `30 fps`, H.264 CRF 26 (`~3–5 MB/min`), `+faststart` — streams instantaneously over Tailscale without saturating home upload bandwidth, while the Review UI displays the **Master's** exact SHA-256 seal (`VSEC-38`) and offers an optional toggle to stream the master directly.
3. **Encrypted Backup & Optional Cloudflare R2 Cold Archive:**
   - Keep `infra/backup/backup.sh` (`05:05 IST` nightly `pg_dump -Fc --exclude-table-data=vi.oauth_master_backup` + weekly Sunday **Restic** backup with built-in client-side **AES-256-CTR + Poly1305** encryption; secrets optionally wrapped with **`age`** before offsite sync).
   - **Optional Zero-Egress Offsite Cold Archive (Cloudflare R2):** Point a secondary weekly Restic repository at `s3:https://<ACCOUNT_ID>.r2.cloudflarestorage.com/vi-cold-archive` to archive published master MP4s before pruning local `approved-exports/` after `T+14d`.
   - **Verified 2026 Cloudflare R2 Pricing (Primary Source — Cloudflare Docs):** **10 GB/month Free**, **1M Class A ops Free**, **10M Class B ops Free**, **$0.00 egress always**; above 10 GB: **$0.015/GB-month** *(adjusting to **$0.0185/GB-month** starting January 2027)* — archiving 100 GB of published masters + DB dumps costs **~$1.35–$1.65/month** with zero restore fees.

---

## Part 5 — Self-Improving Video Generation via Reinforcement Learning & Closed-Loop Optimization (Practical on RTX 3060 6 GB)

### 5.1 Why Standard Online RL (PPO / GRPO) Fails at Solo-Creator Volume — and the 3-Layer Solution

Publishing **5–30 videos/week** yields only **20–120 post-publish episodes/month**, with noisy, non-stationary rewards delayed by **24 hours to 28 days**. Standard online policy-gradient RL (PPO / GRPO) requires **thousands to tens of thousands of rollouts** per policy update and collapses into reward hacking or OOMs on 6 GB VRAM when attempting on-policy rollouts.

Recent 2024–2026 research proves that **decoupling fast contextual action selection, language-space reflective policy evolution, and periodic offline preference fine-tuning** achieves dramatic, compounding gains starting from **Episode 5** while staying strictly inside `jarvis`'s 6 GB RTX 3060:

| RL Layer | Data Threshold | Compute / GPU Requirement | What Actually Improves | Primary Research Backing |
|---|---|---|---|---|
| **Layer 1: Contextual Bandits + Beat Cliff Attribution** | **5–50 videos** (Immediate!) | **0 GPU** (NumPy / CPU, `< 10 ms`) | Chooses optimal `(hook_archetype, visual_grammar_mix, style_kit, pacing_wpm, cast)` *conditioned on topic embedding & channel*, and pinpoints exact failing beats. | **LinUCB** (Li et al., WWW 2010), **Linear Thompson Sampling** (Agrawal & Goyal, ICML 2013), **Neural-Linear** (Riquelme et al., ICLR 2018, arXiv:1802.09127) |
| **Layer 2: Verbal RL + Reflective Prompt/Policy Evolution** | **10–200 videos** | **0 GPU Training** (Ollama inference only; runs overnight) | Rewrites `slm_director.py` system instructions, hook tournament rubrics, visual-director rules, and few-shot banks from concrete failure diagnoses. | **Reflexion** (Shinn et al., NeurIPS 2023), **TextGrad** (Yuksekgonul et al., 2024), **DSPy MIPROv2** & **GEPA** (Agrawal et al., arXiv:2507.19457, **ICLR 2026 Oral** — **+6–20% over GRPO with 35× fewer rollouts!**), Karpathy **`autoresearch`** |
| **Layer 3: Offline 4-bit QLoRA Preference Fine-Tuning (`ORPO`)** | **100–300+ ranked episodes** (or 300+ pairwise hook/script prefs) | **TUF RTX 3060 6 GB** (~4.5–5.5 GB peak VRAM via Unsloth, ~20–45 min offline run) | Internalizes channel voice, punchy spoken rhythm, and winning hook instincts directly into `qwen3.5:4b` weights → merged `Q4_K_M` GGUF in Ollama. | **ORPO** (Hong et al., arXiv:2403.07691, reference-free!), **SimPO** (Meng et al., 2024), **DPO** (Rafailov et al., NeurIPS 2023), **Unsloth 4-bit QLoRA** |

---

### 5.2 Layer 1 (Immediate, 5–50 Videos, 0 GPU): Contextual Bandits & Per-Beat Retention Cliff Attribution

#### A. Upgrading `src/vi_automation/analytics/optimizer.py` from Context-Free to Contextual Bandits

Currently, `ThompsonSamplingOptimizer` in `src/vi_automation/analytics/optimizer.py` models each `(visual_grammar_key, hook_archetype)` arm as a context-free scalar `Beta(alpha, beta)` blended with EWMA. That treats a breaking AI-security breakdown identically to an 18th-century history mystery.

Upgrade to a **Disjoint / Hybrid Bayesian Linear Thompson Sampling (Neural-Linear)** model (Riquelme et al., ICLR 2018, *Deep Bayesian Bandits Showdown*, which proved that frozen neural embeddings + exact Bayesian linear regression on top consistently outperforms complex end-to-end Bayesian neural nets in low-data sequential decision-making):

- **Context Vector $\mathbf{x}_t \in \mathbb{R}^{48}$:**
  - Frozen `BAAI/bge-m3` 1024-dim topic embedding projected via deterministic incremental PCA to **32 dims** (`topic_pca32`),
  - One-hot `channel_profile_id` (3 dims) + `target_format` (3 dims: `yt_short`, `ig_reel`, `yt_long`),
  - Continuous features (10 dims): `source_freshness_hours`, `distinct_domain_count`, `fact_density`, `cast_size`, `target_wpm_norm`, `visual_grammar_count`, `predicted_vlm_punch`, `rolling_7d_channel_baseline`.
- **Per-Arm Ridge / Bayesian Linear Posterior (`arm` $a$ = `(hook_archetype, visual_grammar_mix)`):**
  Maintain precision matrix $\mathbf{A}_a = \lambda \mathbf{I} + \sum_{i \in \mathcal{D}_a} \mathbf{x}_i \mathbf{x}_i^\top$ and reward vector $\mathbf{b}_a = \sum_{i \in \mathcal{D}_a} r_i \mathbf{x}_i$, with posterior mean $\hat{\boldsymbol{\theta}}_a = \mathbf{A}_a^{-1}\mathbf{b}_a$ and covariance $\sigma^2 \mathbf{A}_a^{-1}$.
  - **LinUCB Mode (Deterministic Upper Confidence Bound, Li et al. 2010):**
    $$\text{score}(a \mid \mathbf{x}_t) = \hat{\boldsymbol{\theta}}_a^\top \mathbf{x}_t + \alpha \sqrt{\mathbf{x}_t^\top \mathbf{A}_a^{-1} \mathbf{x}_t}$$
  - **Bayesian Linear Thompson Sampling (Recommended — natural stochastic diversity, Agrawal & Goyal 2013):**
    Sample $\tilde{\boldsymbol{\theta}}_a \sim \mathcal{N}(\hat{\boldsymbol{\theta}}_a, v^2 \mathbf{A}_a^{-1})$ and pick $a^* = \arg\max_{a \in \mathcal{A}_{\text{eligible}}} \tilde{\boldsymbol{\theta}}_a^\top \mathbf{x}_t$, where $\mathcal{A}_{\text{eligible}}$ enforces the **Visual-Grammar Rotation cooldown (`>= 2` episodes)** and **20% forced exploration floor**.

#### B. Per-Beat Retention Cliff Attribution (Solving Credit Assignment!)

A single video-level reward (`AVP = 58%`) cannot tell the system *which beat* lost the viewer. Using the official **YouTube Analytics API v2** audience retention query (verified in Google Developers docs):

```http
GET https://youtubeanalytics.googleapis.com/v2/reports
    ?ids=channel==MINE
    &metrics=audienceWatchRatio,relativeRetentionPerformance
    &dimensions=elapsedVideoTimeRatio
    &filters=video==VIDEO_ID
    &startDate=YYYY-MM-DD&endDate=YYYY-MM-DD
```

This returns **100 normalized timeline bins** (`elapsedVideoTimeRatio` $\in [0.01, 1.00]$) with exact viewer retention (`audienceWatchRatio`) and length-normalized percentile (`relativeRetentionPerformance` $\in [0, 1]$). Aligning each `StoryBeat` span $[t_{\text{start},k}, t_{\text{end},k}]$ onto total duration $T$ gives exact per-beat drop velocity:

$$v_{\text{drop}}(k) = \frac{\text{watchRatio}(t_{\text{start},k}/T) - \text{watchRatio}(t_{\text{end},k}/T)}{t_{\text{end},k} - t_{\text{start},k}}$$

- **Hook Cliff (`k = 0`, `t <= 3s`):** Triggered if YouTube `watchRatio(3s/T) < 0.72` OR Instagram `reels_skip_rate > 0.35`. Blames `hook_archetype`, Frame-0 visual punch, or opening audio pause!
- **Mid-Episode Cliff (`k > 0`):** Triggered if $v_{\text{drop}}(k)$ exceeds the episode's median drop velocity by `> 2.0σ` AND `relativeRetentionPerformance < 0.40`. Persisted in `beat_retention_curves` with `cliff_tag='mid_drop'`, linking directly to that beat's `visual_grammar`, `registry_block_id`, `speaker_id`, and spoken WPM!
- **Rewatch / Loop Spike:** Detected when `watchRatio(t_end) > watchRatio(t_start)` (`v_drop < 0`) — automatically promoted as a positive `winner_beat` exemplar!

---

### 5.3 Layer 2 (10–200 Videos, 0 GPU Training): Verbal RL, Dual Reward Shaping & `DSPy GEPA` / `autoresearch`

#### A. Dual Reward Shaping (`R_proxy` Instant vs. `R_real` Ground Truth)

To avoid waiting 28 days for every optimization step, Layer 2 combines **instant pre-publish proxy rewards** with **delayed ground-truth platform rewards** (regularly re-calibrating proxy weights against realized `R_real` via Spearman rank correlation):

1. **Pre-Publish Proxy Reward ($R_{\text{proxy}} \in [0, 1]$, Instant at Render Time):**
   $$R_{\text{proxy}} = 0.25\,S_{\text{hook\_judge}} + 0.25\,S_{\text{vlm\_punch}} + 0.20\,S_{\text{pacing\_sync}} + 0.30\,S_{\text{human\_elo}}$$
   - $S_{\text{hook\_judge}}$: Cross-family `gemma4` Best-of-5 hook score normalized to $[0,1]$.
   - $S_{\text{vlm\_punch}}$: Layer 6 VLM `hook_visual_punch_score / 10` (or Tier 2 `gemini-decision-2` calibrated score).
   - $S_{\text{pacing\_sync}}$: Deterministic audio-first pacing score (zero silence `> 0.25s`, pattern interrupt every `1.8–3.0s`, zero Anti-Slop hits).
   - $S_{\text{human\_elo}}$: Bradley-Terry / Elo normalized rating from `/create` hook picks & `/review` pairwise A/B or thumbs ratings (`human_preferences`).
2. **Post-Publish Ground-Truth Reward ($R_{\text{real}} \in [0, 1]$, Synced at `T+24h`, `T+7d`, `T+28d`):**
   - **Shorts / Reels (`compute_short_composite_reward` upgraded):**
     $$R_{\text{real,short}} = 0.35\,\text{norm}(\text{AVP}) + 0.25\,(1 - \text{skip}_{3s}) + 0.20\,\text{norm}\!\left(\frac{\text{saves}+\text{shares}}{\text{reach}}\right) + 0.10\,\text{relRet}_{30\%} + 0.10\,\text{norm}\!\left(\frac{\text{subs}}{\text{views}}\right)$$
   - **YouTube Long-Form (`compute_longform_composite_reward` upgraded):**
     $$R_{\text{real,long}} = 0.30\,\text{norm}(\text{AVP}) + 0.20\,\text{norm}(\text{AVD}) + 0.15\,\text{watchRatio}_{30s} + 0.20\,\text{norm}(\text{RPM}) + 0.15\,\text{norm}\!\left(\frac{\text{subs}}{\text{views}}\right)$$
   - **YouTube Test & Compare CTR Note:** Because YouTube does **not** expose `Test & Compare` split-test metrics via API as of 2026, `/analytics` includes an optional lightweight **"Record Studio A/B Winner"** form (saving `thumbnail_variant_a/b/c` watch-time share into `human_preferences`) rather than relying on brittle Studio scraping.

#### B. Verbal RL (`Reflexion`) + Reflective Prompt Evolution (`DSPy GEPA` & `MIPROv2`)

Why **language-space RL** beats scalar RL at 10–200 videos:
- **Reflexion Episodic Memory (Shinn et al., NeurIPS 2023):** After `T+7d` retention curves land in `beat_retention_curves`, `gemma4:e2b` reads the exact failing beat text, its `visual_grammar`, and its `drop_velocity_per_s` and writes a concise 2-sentence **causal reflection** (e.g., *"Beat 2 dropped 14% viewers/sec because an abstract 19-word sentence ran over a slow text card without a concrete number or visual reveal"*). Stored in `episode_trajectories.reflection_notes` and retrieved via `bge-m3` similarity into `U11` Pass 3 & Pass 4 for future episodes on similar topics!
- **`DSPy GEPA` (Genetic-Pareto Reflective Prompt Evolution, Agrawal et al., arXiv:2507.19457, ICLR 2026 Oral):** Rather than blindly mutating prompts using only a single scalar reward (`MIPROv2` / `TextGrad`), **`dspy.GEPA`** inspects rich execution traces + beat-cliff textual critiques, proposes targeted edits to each of our 5 `slm_director.py` pass instructions, and maintains a **Pareto frontier** of prompt variants across multiple objectives (Hook Hold × Pacing × Fact Grounding × Visual Diversity). In ICLR 2026 benchmarks, GEPA beat weight-space GRPO by **6–20%** using **up to 35× fewer rollouts** — meaning a solo creator with just **30–50 scored episodes** gets measurable, non-collapsing prompt evolution with **0 GPU training**!
- **Adapting Our Installed `autoresearch` Skill to Overnight Prompt/Policy Evolution:**
  Just like Karpathy's `/autoresearch` loop (`plugins/autoresearch/skills/autoresearch/SKILL.md`), we can run a bounded weekly offline experiment on a dedicated git branch (`autoresearch/prompts-YYYYMMDD`):
  1. **Frozen Read-Only Eval Harness (`eval_director.py`, analogous to `prepare.py`):** Evaluates candidate prompt configs against a frozen holdout set of 20 historical episodes with known `R_real` + human preference pairs (measuring: pairwise preference agreement accuracy, Anti-Slop pass rate = 100%, JSON schema validity = 100%, Cross-Family Hook Judge margin).
  2. **Single Editable Target (`config/director_prompts.yaml`, analogous to `train.py`):** Agent proposes targeted GEPA-style mutations to Pass 1–5 rubrics and few-shot selection rules.
  3. **Commit → Eval → Keep/Revert → `results.tsv`:** Advance only if holdout preference accuracy improves **AND** zero safety/Anti-Slop/schema regressions occur; otherwise `git reset --hard`.

---

### 5.4 Layer 3 (100–300+ Ranked Episodes, RTX 3060 6 GB): Offline 4-bit QLoRA `ORPO` Fine-Tuning

Once `human_preferences` + `episode_trajectories` accumulate **>= 150–300 clean `(prompt, chosen, rejected)` preference pairs** (combining `/create` hook tournament picks, `/review` A/B winners, and `T+7d` high-vs-low retention episodes separated by margin $\Delta R_{\text{real}} \ge 0.15$), we unlock genuine **weight-level personalization** directly on `jarvis`'s RTX 3060 6 GB!

#### A. Why `ORPO` (Reference-Free) Beats `DPO` and `GRPO` on 6 GB VRAM

| Alignment Method | Primary Paper | Reference Model Needed in VRAM? | RTX 3060 6 GB Feasibility (`qwen3.5:4b` 4-bit Unsloth) | Verdict for `jarvis` |
|---|---|---|---|---|
| **ORPO** (Odds Ratio Preference Optimization) | Hong et al., 2024 ([arXiv:2403.07691](https://arxiv.org/abs/2403.07691)) | **NO** (combines SFT + log-odds penalty in one monolithic loss!) | **FITS (~4.5–5.3 GB peak VRAM)** at `load_in_4bit=True`, `max_seq_length=2048`, `per_device_batch_size=1`, `grad_accum=8`, `r=16`, `use_gradient_checkpointing="unsloth"`, `paged_adamw_8bit`. | **LAYER 3 PRIMARY** |
| **SimPO** (Simple Preference Optimization) | Meng et al., 2024 ([arXiv:2405.14734](https://arxiv.org/abs/2405.14734)) | **NO** (length-normalized average log-prob margin) | **FITS (~4.5–5.3 GB peak VRAM)**; great anti-verbosity bias for tight 9:16 Shorts hooks. | **LAYER 3 ALTERNATIVE** |
| **DPO** (Direct Preference Optimization) | Rafailov et al., NeurIPS 2023 | **YES** (requires reference log-probs — extra forward pass or frozen ref adapter) | **TIGHT (~5.2–5.8 GB)** unless precomputing reference log-probs offline (`precompute_ref_log_probs=True`) before training. | **VIABLE ONLY WITH PRECOMPUTED REF LOGPROBS** |
| **GRPO** (Group Relative Policy Optimization) | Shao et al., 2024 | Needs online multi-sample rollouts (`G=4..8` completions/step via vLLM/HF) | **UNSAFE ON 6 GB VRAM** — KV cache + rollout generation + gradients easily breach 6.0 GB ceiling and starve 16 GB host RAM. | **SKIP ON 6 GB** (use Layer 2 `GEPA` instead — 35× more sample-efficient!) |

#### B. Safe Offline Training, Merged GGUF Export & Rollback Protocol (`VSEC-19`, `VSEC-40`)

1. **Coexistence & Isolation (`VSEC-40`):** Runs strictly as an **opt-in offline batch job** outside TechRadarBrain's `01:00–05:00` & `06:20–06:45 IST` windows, holding `/run/gpu-arbiter/gpu.lock` (`flock`), inside a `network_mode: none` container (`HF_HUB_OFFLINE=1`, `trust_remote_code=False`, using pre-downloaded Unsloth/Qwen3.5-4B safetensors under `data/models/`).
2. **Dataset Hygiene (`VSEC-16`):** Only exports preference pairs whose input prompt consists strictly of verified `FactClaim[]` and structured specs — zero raw untrusted scraped HTML ever enters fine-tuning data (prevents data-poisoning backdoors!).
3. **Why Merged `Q4_K_M` GGUF Beats Ollama `ADAPTER`:** Primary-source verification of Ollama's `Modelfile ADAPTER` directive shows chronic format constraints and tensor/ChatML mismatch failures on newer **Qwen3/3.5** architectures. Therefore, always **merge LoRA into BF16/FP16 on CPU/RAM → convert via `llama.cpp` / Unsloth `save_pretrained_gguf(..., quantization_method="q4_k_m")`**, preserving exact Qwen ChatML `<|im_start|>` / `<|im_end|>` stop tokens in the `Modelfile`!
4. **Integrity Pin & Holdout Promotion Gate (`VSEC-19`):**
   - Compute SHA-256 of the exported `.gguf`, write to `data/models/manifest.json`, and run `scripts/check_model_files.py`.
   - Import as a versioned candidate tag: `ollama create qwen3.5-vi-dir:vN -f Modelfile`.
   - Run automated offline holdout suite (50 held-out prompts): **promote only if** (a) pairwise win rate vs. base `qwen3.5:4b` is `>= 58%` (scored by cross-family `gemma4`), (b) **100%** Pydantic `StorySpec` schema validity, (c) **0** Anti-Slop violations, and (d) **0** hallucinated claims outside `bound_claim_ids`.
   - **Automatic Rollback:** Keep previous `qwen3.5-vi-dir:v(N-1)` and base `qwen3.5:4b` pinned; if `T+7d` rolling 5-episode `R_real` drops `> 10%` below trailing baseline, auto-revert `VI_WRITER_MODEL` and notify the owner via Telegram.

---

### 5.5 Anti-Reward-Hacking & Monetization Safety Guardrails

Unconstrained RL optimizes proxy loopholes (clickbait lies, identical high-converting hook clichés, frantic sub-second seizure cuts) that trigger **diversity collapse** (documented in RLHF over-optimization literature) and **YouTube's July 15, 2025 *Inauthentic Content* demonetization**. All three RL layers enforce **five hard invariants**:

1. **Regularization Floor (KL / Odds-Ratio Cap):** In Layer 3 `ORPO`, cap $\lambda_{\text{ORPO}} \in [0.05, 0.15]$ and `num_train_epochs <= 2` (`lr <= 5e-5`, `r <= 16`) so the model never drifts far from base linguistic diversity or breaks strict JSON syntax.
2. **Mandatory 20% Exploration Floor (`optimizer.py`):** Neither LinUCB nor Thompson Sampling may ever drop exploration below `20%` (`exploit_probability <= 0.80`), guaranteeing continuous discovery of fresh visual grammars and hook archetypes.
3. **Visual-Grammar Rotation Ledger (`visual_rotation_history` + `pHash`):** Hard-blocks repeating the last `2` visual-grammar sequences (`cooldown_window >= 2`) and rejects any rendered frame within `pHash` Hamming distance `< 8` of the last `30` episodes — making template collapse mathematically impossible even if one grammar scores highest.
4. **Anti-Slop, Grounding & Originality Hard Gates (`VSEC-16`, `G5`):** Every RL-generated script must still pass `check_anti_slop_and_cadence()`, cross-family `FactClaim` binding, `<= 15%` 8-gram source overlap, and `L3` `bge-m3` cosine dedup `< 0.82`.
5. **Mandatory HITL Approval Gate (`VSEC-35`, `VSEC-38`):** No RL policy — whether Layer 1 bandit, Layer 2 GEPA prompt, or Layer 3 LoRA — can ever publish autonomously. Every final MP4 still requires human review and a single-use SHA-256-bound confirmation ticket.

---

## Part 6 — Actionable Phased Implementation Blueprint (`Phase 10A`–`10D`)

Ranked by **Impact vs. Effort** so you can ship immediate usability first, then compound visual quality, storage efficiency, and self-improving RL cleanly inside the existing `VSEC-01`–`VSEC-40` harness:

| Phase | Priority (Impact / Effort) | Concrete Scope & Deliverables | Exact Repo Files / Tables / Routes Touched | Verification Gate (`make gate-10*`) |
|---|---|---|---|---|
| **Phase 10A — Concept Studio UI, Live Worker & Real MP4 Streaming** | **#1 — Highest Impact / Medium Effort** *(Ship First!)* | • Wire Postgres persistence into `vi-api` (replacing in-memory `ApiState`) + fix `camelCase`→`snake_case` ticket BFF bug.<br>• Add Alembic `0007`: `generation_jobs` table.<br>• Build **`/create` Concept Studio** (4-source picker: `story_clusters`, `TechRadarBrain` vault, Lore Bible, custom topic/URL → config → interactive Best-of-5 hook & beat editor → live job progress).<br>• Replace `vi-worker`'s idle `SELECT 1` loop with `FOR UPDATE SKIP LOCKED` consumer invoking `SequentialVRAMHandoff`.<br>• Add authenticated RFC 9110 `206 Partial Content` streaming endpoint (`vi-api /v1/media/{ep}/{variant}` + `vi-web /api/media/[episodeId]/[variant]`) and wire real `<video>` playback + `review-beats.jpg` viewer in `ReviewWorkbench.tsx`. | `src/vi_automation/db/models.py`, `alembic/versions/0007_*.py`, `src/vi_automation/api/app.py`, `src/vi_automation/worker/main.py`, `apps/web/app/create/page.tsx`, `apps/web/components/ConceptStudio.tsx`, `apps/web/components/StudioShell.tsx`, `apps/web/components/ReviewWorkbench.tsx`, `apps/web/app/api/media/[episodeId]/[variant]/route.ts`, `apps/web/app/api/tickets/mint/route.ts` | Playwright E2E verifying `206 Partial Content` video streaming under strict `VSEC-24` CSP (`0` console/CSP errors, `401` without Tailscale header, `400` on `..` traversal), plus offline worker job lifecycle test (`queued -> awaiting_hook_pick -> review_ready`). |
| **Phase 10B — Visual Harness Wiring, Semantic Asset Cache & `VSEC-39` Updates** | **#2 — High Impact / Low–Medium Effort** | • Port the 10 real `open-design` `frame-*`/`social-*`/`vfx-text-cursor` templates + top 20 MIT `motion-lab` effects + `oil-motion` `loop_cleanup.py`/`media_edges.py` into `packages/media-runner/`.<br>• Wire untapped free HyperFrames commands (`beats`, `measure cuts`, `timeline apply`, `media-treatment`, `render --batch`).<br>• Add `reusable_media_assets` (`pgvector` `bge-m3` HNSW) + content-addressed `data/asset-cache/` hardlink manager + 720p proxy / 1080p60 master split + `PySceneDetect` sub-clipping.<br>• Update `licenses.py` with newly discovered bans (`hunyuanvideo`, `framepack-hunyuan`, `hallo2`, `sonic-lipsync`, `tripo-free`, `liveportrait-insightface`, `invideo`) + `gemma4` Apache 2.0.<br>• Add optional `ComfyUI-GGUF` + `CacheDiT` workflow + Cloudflare R2 Restic cold-archive target. | `packages/media-runner/presets/`, `src/vi_automation/media/{compiler.py,visuals.py,mastering.py,hyperframes_runner.py}`, `src/vi_automation/compliance/licenses.py`, `src/vi_automation/security/disk_guard.py`, `infra/policy/approved_deps.yaml`, `infra/backup/backup.sh` | `make security` (`check_licenses.py`, `check_deps.py`, `check_model_files.py`), hardlink dedup & `< 39 GB` budget test, `hyperframes check --strict` (`0` errors), and `ffprobe` CFR 60fps + proxy bitrate test. |
| **Phase 10C — Self-Improving RL Layers 1 & 2 (Contextual Bandits, Beat Cliffs & `GEPA`/`autoresearch`)** | **#3 — High Compounding Impact / Medium Effort** | • Add `episode_trajectories`, `human_preferences`, `beat_retention_curves` tables.<br>• Add Pairwise A/B + Thumbs/Reason feedback strip to `ReviewWorkbench.tsx` + implicit hook-pick logging in `ConceptStudio.tsx`.<br>• Upgrade `src/vi_automation/analytics/clients.py` to pull YouTube `elapsedVideoTimeRatio` (`audienceWatchRatio`, `relativeRetentionPerformance`) 100-bin curves and map per-beat drop velocity.<br>• Upgrade `src/vi_automation/analytics/optimizer.py` to **Neural-Linear Bayesian Thompson Sampling / LinUCB** with 20% exploration floor + Rotation Ledger cooldown.<br>• Implement Layer 2 `Reflexion` episodic critique + offline **`dspy.GEPA` / `autoresearch`** weekly prompt evolution runner against frozen holdout harness (`eval_director.py` → `config/director_prompts.yaml`). | `src/vi_automation/analytics/{clients.py,optimizer.py,cliff_attribution.py}`, `src/vi_automation/rl/{contextual_bandit.py,reflexion.py,gepa_runner.py}`, `apps/web/components/ReviewWorkbench.tsx`, `apps/web/app/analytics/page.tsx`, `config/director_prompts.yaml`, `scripts/eval_director.py` | Deterministic simulation tests proving contextual bandit regret reduction over context-free EWMA, exact beat-cliff attribution on synthetic 100-bin curves, `>= 20%` exploration invariant, and `eval_director.py` holdout gate rejecting Anti-Slop regressions. |
| **Phase 10D — RL Layer 3 (6 GB QLoRA `ORPO`) & Tier 2 3D/Cinema Opt-Ins** | **#4 — Long-Horizon Moat / Medium Effort** *(Trigger at >= 150–300 Ranked Episodes)* | • Build offline Unsloth 4-bit QLoRA **`ORPO`** trainer (`src/vi_automation/rl/orpo_trainer.py`) gated by `/run/gpu-arbiter/gpu.lock` (`<= 5.5 GB` peak VRAM, `HF_HUB_OFFLINE=1`, `network_mode: none`), exporting merged `Q4_K_M` GGUF + SHA-256 manifest + holdout win-rate gate + auto-rollback.<br>• Add optional Tier 2 adapters (`Tripo3DAdapter` paid API `.glb` → `reusable_media_assets`, `KlingVideoAdapter`, `Veo31Adapter`) strictly gated by `VI_ALLOW_CLOUD_AI=true` (`VSEC-28`).<br>• Optional OTIO (`.otio`) timeline export for DaVinci Resolve flagship polish. | `src/vi_automation/rl/orpo_trainer.py`, `src/vi_automation/adapters/cloud/{tripo3d.py,kling.py,veo.py}`, `src/vi_automation/media/otio_export.py`, `infra/docker/Dockerfile.trainer` | Offline fake-dataset ORPO export & SHA-256 verification test, `VSEC-16` untrusted-data exclusion test, `VSEC-28` fail-closed cloud tests, and live TUF peak VRAM `<= 5.5 GB` & post-run NVML `< 500 MiB` check. |

---

## Primary-Source References

1. **Local Repository Specifications & Code:** `AGENTS.md`, `compose.yaml`, `03_Media_Tier_Matrix_and_Plugins.md`, `05_Upgrades_Local_SLM_Studio_Quality.md`, `docs/TUF_GO_LIVE.md`, `docs/research/03-media-engines-hardware-and-monetization-ops.md`, `src/vi_automation/api/app.py`, `src/vi_automation/worker/main.py`, `src/vi_automation/db/models.py`, `src/vi_automation/analytics/{clients.py,optimizer.py}`, `src/vi_automation/compliance/licenses.py`, `src/vi_automation/pipeline/slm_director.py`, `src/vi_automation/media/qa_probe.py`, `src/vi_automation/security/{disk_guard.py,gpu_arbiter.py}`, `src/vi_automation/sourcing/techradar_bridge.py`, `src/vi_automation/adapters/cloud/higgsfield.py`, `apps/web/components/{StudioShell.tsx,ReviewWorkbench.tsx}`, `apps/web/lib/bff/{proxy.ts,studio-data.ts}`, `apps/web/lib/security/{constants.ts,crypto.ts,guard.ts,middleware.ts}`, `apps/web/app/api/tickets/mint/route.ts`, `infra/backup/{backup.sh,restic-excludes.txt}`.
2. **Local Installed Plugin Manifests (`SKILL.md`):** `hyperframes-cli`, `hyperframes-registry`, `media-use`, `reverse-any-video`, `style-sampling`, `archify`, `open-design/{motion-lab,oil-motion,frame-macos-notification,frame-data-chart-nyt,social-x-post-card,vfx-text-cursor,threejs,shader-dev,algorithmic-art}`, `comfyui`, `voicestudio`, `blender`, `autoresearch`, `gemini-api-dev`.
3. **Open-Source Video Harnesses & Multi-Agent Filmmaking:** HyperFrames (`github.com/heygen-com/hyperframes`), Motion Canvas (`motion-canvas.io`), Manim Community (`manim.community`), OpenTimelineIO (`github.com/AcademySoftwareFoundation/OpenTimelineIO`), PySceneDetect (`scenedetect.com`), ComfyUI-GGUF (`github.com/city96/ComfyUI-GGUF`), CacheDiT (`github.com/vipshop/cache-dit`), FilmAgent (`arxiv.org/abs/2501.12909`), MovieAgent (`github.com/showlab/MovieAgent`, `arxiv.org/abs/2503.11127`), MAViS (`arxiv.org/abs/2508.13044`), MoneyPrinterTurbo (`github.com/harry0703/MoneyPrinterTurbo`), ShortGPT (`github.com/RayVentura/ShortGPT`).
4. **2026 Model Cards, Licenses & Pricing:** `Tongyi-MAI/Z-Image-Turbo` (Apache 2.0), `black-forest-labs/FLUX.2-klein-4B` (Apache 2.0), `Wan-Video/Wan2.2` (`Wan-AI/Wan2.2-TI2V-5B`, Apache 2.0), `Lightricks/LTX-2` (LTX-2.x Community License), `SkyworkAI/SkyReels-V2` (Skywork Community License), `lllyasviel/FramePack` (Apache 2.0 code / Tencent Hunyuan Community License EU/UK/KR exclusion), `antgroup/echomimic_v3` (Apache 2.0), `TMElyralab/MuseTalk` (MIT), `KlingAIResearch/LivePortrait` (MIT + InsightFace warning), `jixiaozhong/Sonic` (Non-Commercial), `fudan-generative-vision/hallo2` (Research/Non-Commercial), `ACE-Music/ACE-Step-1.5` (MIT), `multimodal-art-projection/YuE` (Apache 2.0), `ASLP-lab/DiffRhythm` (Apache 2.0 DiT / Stability VAE), `stabilityai/stable-audio-open-1.0` (Stability Community License <$1M rev), `QwenLM/Qwen3-TTS` (Apache 2.0), `OpenBMB/VoxCPM` (Apache 2.0), `ResembleAI/chatterbox` (MIT), Gemma 4 (Apache 2.0), Tripo 3D (`tripo3d.ai`), Meshy (`meshy.ai`), Kling AI (`kling.ai`), Higgsfield (`api.higgsfield.ai`), Google Veo 3.1 & Gemini API (`google-genai >= 3.8.0`).
5. **Analytics, Storage & Self-Improving RL Papers:** YouTube Analytics API v2 Audience Retention (`developers.google.com/youtube/analytics/metrics` — `elapsedVideoTimeRatio`, `audienceWatchRatio`, `relativeRetentionPerformance`), YouTube Monetization Policies (`support.google.com/youtube/answer/1311392`), Cloudflare R2 Pricing (`developers.cloudflare.com/r2/pricing/`), Li et al. 2010 *LinUCB* (WWW), Agrawal & Goyal 2013 *Thompson Sampling for Contextual Bandits* (ICML), Riquelme et al. 2018 *Deep Bayesian Bandits Showdown* (`arxiv.org/abs/1802.09127`, ICLR), Shinn et al. 2023 *Reflexion* (NeurIPS), Yuksekgonul et al. 2024 *TextGrad*, Agrawal et al. 2025/2026 *GEPA: Reflective Prompt Evolution Can Outperform Reinforcement Learning* (`arxiv.org/abs/2507.19457`, ICLR 2026 Oral; `dspy.ai`), Hong et al. 2024 *ORPO: Monolithic Preference Optimization without Reference Model* (`arxiv.org/abs/2403.07691`), Meng et al. 2024 *SimPO* (`arxiv.org/abs/2405.14734`), Unsloth QLoRA & GGUF/Ollama documentation (`docs.unsloth.ai`).
