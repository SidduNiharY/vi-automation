# Track 3 Research Report: Media Engines, M4 + RTX 3060 6 GB Hardware Feasibility, Rendering & Monetization Feedback Ops

> **Workspace:** `/Users/siddumanju/Desktop/Resume Projects/V&I automation`  
> **Target Hardware (Tier 1 — \$0/mo API Cost):** Apple MacBook Air M4 (16 GB Unified Memory, 1× Hardware Media Engine, macOS) + ASUS TUF Gaming Laptop (NVIDIA RTX 3060 Laptop **6 GB VRAM**, **16 GB System RAM**, Linux/Docker 24/7 worker) + Antigravity IDE/Agent  
> **Target Upgrade (Tier 2 — Monetized Cloud):** Gemini API (`google-genai >= 3.8.0`), ElevenLabs, `fal.ai`, YouTube Analytics API, Instagram Insights API  
> **Verification Standard:** Primary sources only — local plugin source code & manifests (`HyperFrames v0.10.43`, `Archify v3.3.0`, `VoiceStudio`, `ComfyUI`, `gemini-api-dev`), official Hugging Face/GitHub model cards & licenses, FFmpeg/NVENC/VideoToolbox specifications, and official Google & Meta API documentation.

---

## Executive Summary & Master Tier 1 vs. Tier 2 Engine Map

### Five Critical Reality Checks Before Building

1. **The Dual-Memory Wall on TUF (`6 GB VRAM + 16 GB System RAM`):** Most online "runs on 6 GB VRAM" guides assume **32–64 GB of host RAM** for CPU offloading of `T5-XXL` / `UMT5-XXL` text encoders and 3D VAEs. With **only 16 GB total system RAM** shared across Linux, Docker, Postgres, and n8n, local AI video diffusion (`Wan2.1-1.3B`, `LTX-Video 2B`, `CogVideoX-2B`) either triggers the Linux OOM-killer or swap-thrashes to multi-minute/clip 480p mush. **Tier 1 should NOT rely on local AI video diffusion**; instead, pair **code-driven motion graphics** (Archify 1080p60 + HyperFrames GSAP/Three.js) with **high-resolution stills + 2.5D Depth-Map Parallax** (`Depth Anything V2 Small`, Apache 2.0, ~1.2 GB VRAM).
2. **Seven Commercial License & Monetization Landmines Verified from Primary Sources:**
   - **FLUX.1-dev** → Non-Commercial License (use **FLUX.1-schnell** Apache 2.0 or **Z-Image-Turbo** Apache 2.0 instead).
   - **SDXL Turbo** → Stability AI Non-Commercial Research Community License (use **SDXL-Lightning** CreativeML Open RAIL++-M instead).
   - **VoiceStudio Default Engine (`k2-fsa/OmniVoice` & `OmniVoice-GGUF`)** → Code is Apache 2.0, **pretrained weights are `CC-BY-NC`** + Boson Higgs Audio 2 / Meta Llama 3 tokenizer terms (verified directly in VoiceStudio's `backend/config/model_licenses.json`). Switch VoiceStudio to **Kokoro-82M** or **Fun-CosyVoice3-0.5B** (both Apache 2.0).
   - **F5-TTS** → Code is MIT, **pretrained weights are `CC-BY-NC 4.0`**. Use **Chatterbox TTS** (MIT, 2.3–3.5 GB VRAM) or **Fun-CosyVoice3-0.5B** (Apache 2.0) instead.
   - **Meta MusicGen (`facebook/musicgen-*` / AudioCraft)** → Code is MIT, **pretrained weights are `CC-BY-NC 4.0`** (even though HyperFrames `media-use` lists it as a local fallback!). Use **ACE-Step 1.5** (MIT license, < 4 GB VRAM) or CC0 **FreePD** instead.
   - **`edge-tts`** → Unofficial consumer scraper violating Microsoft Edge personal-use ToS + chronic `Sec-MS-GEC` HTTP 403 / 0-byte breakages. **Never use for monetized channels.**
   - **Pixabay Audio** → Free commercial license, **but notorious YouTube Content ID false-claim magnet**; because **YouTube Shorts > 60s (up to 3 min) are blocked globally on ANY active claim**, a false claim kills launch velocity during a 30-day dispute window.
   - *(Bonus)* **Depth Anything V2 Base/Large/Giant** are `CC-BY-NC-4.0` — **only the Small (24.8M) checkpoint is Apache 2.0**; **ElevenLabs Free Tier** grants **zero commercial rights** (Starter \$6/mo+ required); **OpenAI Sora API (`sora-2`) was permanently shut down on Sept 24, 2026 (`410 Gone`)**.
3. **HyperFrames Supports Native GPU Encoding (`--gpu`) — With Sharp OS/Docker Caveats:** Verified in `packages/engine/src/utils/gpuEncoder.ts` and `packages/cli/src/utils/dockerRunArgs.ts`: HyperFrames natively invokes `h264_nvenc` (auto-mapping `libx264` presets → `p1`–`p7`) and `h264_videotoolbox` (pixel-rate bitrate calculation + `-allow_sw 1`). **However**, `--docker` always disables Chrome hardware GPU (`--no-browser-gpu` / SwiftShader), and `--docker --gpu` is **unsupported on arm64 Macs** (works on x86_64 Linux with NVIDIA Container Toolkit). For maximum speed, render **natively** on M4 (`h264_videotoolbox` + Metal Chrome) or **natively** on TUF Linux (`h264_nvenc` + BeginFrame + EGL/Vulkan Chrome), capping `--workers 4` to stay within 16 GB RAM.
4. **Canonical `StorySpec` Multi-Format Compilation Beats Cropping:** A single `StorySpec` JSON compiles natively into **16:9 Long-Form (1920×1080)**, **standalone 9:16 Shorts/Reels (1080×1920)**, and **3–5 auto-derived 9:16 Shorts/Reels** via rebuilt stacked vertical layouts, dedicated Frame-0 hooks, and strict safe-zone captions (`y ≤ 1248`, `x ∈ [120, 888]`) — never ugly center-cropped 16:9.
5. **Closed-Loop Retention Optimization Works on Official Free APIs:** Both **YouTube Analytics API** (`youtubeAnalytics.reports.query`, segmented via `creatorContentType`) and **Instagram Insights API** (`/{ig-media-id}/insights` using the new unified `views` metric + `reels_skip_rate`, since `plays` and `impressions` are **deprecated** and throw Error `#100`) are free to query weekly and feed directly into Postgres to self-optimize topics, hooks, and visual-grammar mixes.

### Master Recommended Engine Map (Tier 1 Zero-Cost vs. Tier 2 Monetized)

| Production Stage | Tier 1: Zero-Cost Local (`M4 16GB` + `TUF RTX 3060 6GB` + Antigravity) | Tier 2: Monetized Cloud Upgrade (Post-YPP / Revenue) | Commercial License / Policy Status |
|---|---|---|---|
| **1. Scripting & `StorySpec`** | **Interactive/Scheduled:** Antigravity skill (\$0 API, frontier reasoning)<br>**24/7 Autonomous (TUF):** Ollama `qwen3.5:4b` (6 GB VRAM, 32K+ ctx) + LangGraph Writer/Fact-Checker/Critic<br>**Heavy Local (M4 16 GB):** `qwen3.5:9b` or `gemma4:12b-it-qat` | `gemini-4-neon` (research/scripting) + `gemini-helium` (re-format/critic) + `deep-research-preview-04-2026` (or Claude Sonnet/Opus) | Fully commercial-safe; multi-source grounding mitigates YPP *Inauthentic Content*. |
| **2. Voiceover (TTS)** | **Primary (Zero-VRAM / Fast):** `kokoro-onnx` / `hyperframes tts` (Apache 2.0, <1 GB VRAM / CPU)<br>**Expressive / Voice Cloning (RTX 3060 6 GB):** **Chatterbox TTS** (MIT, 2.3–3.5 GB VRAM) or **VoiceStudio** pinned to `Fun-CosyVoice3-0.5B` / `Kokoro-82M` (Apache 2.0 — **disable default OmniVoice!**) | **`gemini-3.8-flash-tts`** (\$9/1M audio tok through 2026, \$18/1M in 2027 ≈ \$0.014–\$0.027/min; inline vocal tags + Voice Design) OR **ElevenLabs Starter/Creator+** (\$0.04–\$0.08/1K chars ≈ \$0.036–\$0.072/min) | **Ban** `OmniVoice`, `F5-TTS`, `edge-tts`, and ElevenLabs Free tier. |
| **3. Word-Level Alignment** | **Primary (M4 & TUF):** **NVIDIA Parakeet TDT 0.6B** (`parakeet-mlx` on M4 / `hyperframes models install parakeet`, CC-BY-4.0, 6.05% WER, 5–10× faster than Whisper)<br>**99-Lang / Script-Locked Fallback:** `faster-whisper` INT8 (~3 GB VRAM on 3060) + **WhisperX wav2vec2 CTC** forced alignment (~20–40 ms precision) | `gemini-transcribe-1` (`v1beta`, up to 8h, 93 langs, word timestamps) or HeyGen Starfish native `--words` | CC-BY-4.0 / MIT / Paid API. |
| **4. Music & SFX (Claim-Free)** | **BGM:** **ACE-Step 1.5 (2B)** (MIT license, < 4 GB VRAM w/ offload on TUF 3060) + curated local **FreePD (CC0)** + **YouTube Audio Library** (YT-only)<br>**SFX:** **Openverse** (`license=cc0,by`, auto-credited in `CREDITS.md`) + HyperFrames 21 bundled SFX | **`lyria-4`** (`v1beta`, **\$0.10/song**, 48 kHz stereo WAV, multi-turn stem edit, SynthID + C2PA, 100% claim-free) | **Ban** MusicGen (`CC-BY-NC-4.0`) and unscreened Pixabay audio on >60s Shorts. |
| **5. Motion Graphics & Diagrams** | **Archify `story video`** (1080p60 MP4/WebM choreographies) + **HyperFrames** (~450 registry blocks, GSAP, Three.js, `frame-*` templates) + Manim/D3/Canvas | Same (already studio-grade at \$0 cost; primary moat against YPP *Inauthentic Content*) | Apache 2.0 / MIT. |
| **6. Stills & Keyframes** | **Primary:** Antigravity Nano Banana `image-generator` (\$0 via Antigravity)<br>**24/7 Local (TUF 3060 6 GB):** ComfyUI `--lowvram` + **FLUX.1-schnell GGUF Q4_K_S** (Apache 2.0) or **SDXL-Lightning** (Open RAIL++-M, ~3–6s/img) or **Z-Image-Turbo GGUF** (Apache 2.0)<br>**Local (M4 16 GB):** `mflux --low-ram` (`FLUX.1-schnell-mflux-4bit`) | **`gemini-nano-banana-3`** (1K–8K, native RGBA transparent PNGs, 3–6 layer decomposition, hard-mask editing, layered SVG) | **Ban** `FLUX.1-dev` and `SDXL Turbo` (both Non-Commercial!). |
| **7. Video B-Roll** | **Primary Tier 1 Technique:** High-res still → **Depth Anything V2 Small** (Apache 2.0, ~1.2 GB VRAM) → **2.5D WebGL Parallax + Ken Burns + Layer Splits** inside HyperFrames.<br>*(Avoid local Wan2.1/LTX/CogVideoX on 6 GB VRAM + 16 GB RAM due to swap/OOM & 480p softness)* | **Selective Hero Shots (10–20% runtime):** **`gemini-omni-1.2-flash`** (\$0.07/s 720p, \$0.104/s 1080p w/ audio, first/last frame) OR **`fal.ai` Kling O3** (\$0.084–\$0.126/s) / **Veo 3.1 Lite/Fast** (\$0.05–\$0.12/s). *(Sora 2 discontinued)* | Apache 2.0 (Depth Small only — **ban Base/Large/Giant CC-BY-NC**); tag synthetic video via API flags. |
| **8. Compositing & Rendering** | **Native M4:** `hyperframes render --gpu` (`h264_videotoolbox`, Metal Chrome, `--workers 4`)<br>**Native TUF Linux:** `hyperframes render --gpu` (`h264_nvenc`, BeginFrame, EGL/Vulkan Chrome, `--workers 4`)<br>**Post-Master:** FFmpeg EBU R128 two-pass `loudnorm` (`I=-14:TP=-1.0:LRA=11`) + AAC 48 kHz ≥ 192k + `-movflags +faststart` | Same local render (free!) OR `hyperframes cloud render` / `lambda` / `cloudrun` only when scaling to 10+ videos/day | Deterministic, watermark-free multi-aspect masters. |
| **9. QA & Analytics Loop** | `hyperframes check --json --strict` + `snapshot --review` (Antigravity / local `qwen3.5:4b` vision) + `ffprobe`/LUFS/silence checks + `pHash`/cosine anti-template check + **YouTube Analytics API + IG Insights API → Postgres weekly feedback loop** | Add **`gemini-decision-2`** (`v1beta`, \$0.10/1M input tok, 0 output tok) calibrated video+audio rubric for policy/originality/synthetic-media gating | Official free Google/Meta Analytics APIs; zero scraping. |

---

## 1. Scripting, Storyboarding & Canonical `StorySpec` Multi-Format Engine

### 1.1 Comparing Scripting & Orchestration Paths

| Dimension | (a) Antigravity Skill (Interactive / Scheduled) | (b) TUF Local Ollama + LangGraph Loop (24/7 Autonomous) | (c) Tier 2 Cloud API (`gemini-4-neon` / Claude) |
|---|---|---|---|
| **API Cost** | **\$0** (included in Antigravity workspace / `/automation` scheduled runs) | **\$0** (electricity only on TUF Linux server) | ~\$0.05–\$0.35 per Long-Form script + research pass (`gemini-4-neon` / `gemini-helium` / Claude Sonnet) |
| **Reasoning & Narrative Depth** | **Frontier** — strong structural hooks, multi-source synthesis, zero hallucinated JSON schemas | **Good with decomposition** — requires splitting into small specialized LangGraph nodes (Outliner → Fact-Checker → Beat Writer → Critic → JSON Repair) | **Frontier + Deep Research** (`deep-research-preview-04-2026` + Google Search grounding) |
| **Autonomy / Unattended Ops** | Semi-autonomous (interactive HITL or Antigravity scheduled automations while Mac/host is active) | **True 24/7 headless server** (cron/n8n/FastAPI on always-on TUF Linux box) | **True 24/7 headless** (triggerable from TUF n8n/FastAPI with zero local VRAM contention) |
| **Hardware Bottleneck** | None (offloaded to Antigravity backend) | **Strict 6 GB VRAM ceiling on TUF RTX 3060** (see VRAM table below) | None (network API only) |
| **Best Role** | **Tier 1 Flagship Long-Form Episodes** (human-steered angle + frontier scripting + zero cost) | **Tier 1 Autonomous Daily Shorts & Pre-Drafting** (runs overnight on TUF while GPU is idle from ComfyUI/TTS) | **Tier 2 Full-Scale Multi-Channel Production** once YPP/Reels revenue covers ~\$5–\$20/mo API spend |

#### Local Ollama VRAM Reality Check: TUF RTX 3060 (6 GB VRAM / 16 GB RAM) vs. MacBook Air M4 (16 GB Unified)

Verified against Ollama library model sizes and community KV-cache benchmarks:

| Ollama Model Tag | Quantized Weight Size | TUF RTX 3060 (6 GB VRAM) Verdict | MacBook Air M4 (16 GB Unified) Verdict | Recommended Role |
|---|---|---|---|---|
| **`qwen3.5:4b`** | ~2.5–3.0 GB (Q4) | **FITS COMFORTABLY** (~3 GB headroom for 32K–64K context + JSON grammar) | Fits trivially (~12 GB free) | **Primary TUF 24/7 LangGraph node model** (Outliner, Critic, JSON formatter, Vision QA) |
| **`qwen3.5:9b`** | ~5.4–5.5 GB (Q4_K_M) | **TIGHT / SPILL RISK** — barely fits weights; context > 2K–4K spills layers to 16 GB RAM (slow). Needs `qwen3.5-lowvram:9b` or Q3_K_M + capped `num_ctx=4096`. | **SWEET SPOT** (~9–10 GB free for 32K–64K context) | Primary local scriptwriter when running on **M4 16 GB** |
| **`gemma4:e2b` / `e2b-it-qat`** | ~3.0–4.0 GB | **FITS COMFORTABLY** (includes multimodal vision projector) | Fits trivially | Lightweight multimodal QA / critic on TUF 6 GB |
| **`gemma4:e4b`** (default `gemma4`) | ~6.6 GB (~5.5 GB weights + ~1 GB vision) | **DOES NOT FIT PURE VRAM** (spills to CPU RAM / slow or OOM under Docker load) | **FITS WELL** (~8–9 GB headroom) | Local multimodal critic on M4 16 GB |
| **`gemma4:12b-it-qat`** | ~7.0–7.2 GB | **DOES NOT FIT 6 GB VRAM** (heavy CPU offload; unusable for fast multi-agent loops) | **FITS WELL** (keep `OLLAMA_NUM_PARALLEL=1` to cap SWA KV-cache growth) | Strongest local narrative writer on **M4 16 GB** |

> **Architectural Rule for TUF 24/7 LangGraph Loop:** Never run Ollama concurrently with ComfyUI or Chatterbox TTS on the 6 GB RTX 3060. Use a **single-GPU FIFO worker lock** (e.g., Redis/Postgres advisory lock or Celery single concurrency queue) and set `OLLAMA_KEEP_ALIVE=30s` (or explicitly unload via `keep_alive: 0`) before dispatching TTS/Image/NVENC jobs so VRAM is reclaimed cleanly to ~0 MB between stages.

**Recommended LangGraph Multi-Agent Loop on `qwen3.5:4b` (TUF 24/7):**
1. **Research Grounder Node** (Python RSS/arXiv/GitHub/web scraper → chunked primary facts stored with URLs).
2. **Angle & Hook Writer Node** (`qwen3.5:4b` with strict Pydantic structured output) — drafts 3 distinct thesis hooks + narrative arc.
3. **Fact-Checker Node** — verifies every quantitative claim/date in narration against retrieved primary snippets; rejects ungrounded claims back to Writer (max 2 loops).
4. **Anti-Template & Retention Critic Node** — checks beat pacing (new visual beat every 2–4s in Shorts, 5–8s in Long-Form), enforces ≥ 3 distinct visual grammar types (`archify_choreography`, `hyperframes_kinetic`, `illustrated_25d_parallax`, `broll_clip`), and validates JSON schema conformance into canonical `StorySpec`.

---

### 1.2 Canonical `StorySpec` JSON → Multi-Format Compilation Engine

The fatal mistake in video automation is rendering a 16:9 video and center-cropping it (`crop=ih*9/16:ih`) into 9:16 Shorts/Reels. Center-cropping slices diagrams in half, makes landscape typography unreadable on phones, removes visual hooks, and triggers low retention + Instagram/YouTube originality penalties.

Instead, store a **single platform-agnostic semantic IR (`StorySpec` v1 JSON)** and compile it deterministically into **three distinct HyperFrames compositions**:
1. **16:9 YouTube Long-Form** (`1920×1080`, 30/60 fps, 5–15 min): side-by-side splits, widescreen Archify choreographies, lower-third captions (`80–120 px` from bottom), chapter transitions, and full narrative arc.
2. **Standalone 9:16 Short/Reel** (`1080×1920`, 30/60 fps, 30–90s): single-subject vertical stack, **Frame 0 instant visual hook** (never black, never a logo), 1.35× larger display type (≥ 28 px floor, ≤ 5 English words per claim line per `hyperframes/references/types/vertical.md`), 1–2s shot pacing, captions anchored strictly inside the universal safe zone.
3. **3–5 Auto-Derived 9:16 Shorts/Reels from a Long-Form Episode:** Rather than cropping the long-form MP4, the `StorySpec` declares a `derived_shorts[]` array referencing specific `scene_ids` from the episode **plus** a dedicated 2-second vertical `hook_override` (fresh voice line + punchy opening visual), a `payoff_cta` linking back to the full episode, and per-scene `layout_9x16` directives (e.g., splitting a wide horizontal Archify architecture diagram into a focused single-node vertical zoom or sequential 2-panel vertical stack, and re-rendering the HyperFrames composition natively at `1080×1920`).

#### Canonical `StorySpec` Schema Blueprint

```json
{
  "schema_version": "1.0",
  "episode_id": "ep-2026-042-nvenc-vs-videotoolbox",
  "thesis": "Why fixed-function media engines beat raw GPU shaders for creator automation.",
  "provenance": {
    "sources": [{ "url": "https://developer.nvidia.com/...", "claim_ids": ["c1", "c2"] }],
    "visual_grammars_used": ["archify_choreography", "hyperframes_data_chart", "illustrated_25d_parallax"],
    "contains_realistic_synthetic_media": false
  },
  "audio_plan": {
    "voice_profile": "narrator_primary",
    "bgm_mood": "minimalist editorial pulse, 104 bpm, warm analog bass, no vocals",
    "target_lufs": -14.0
  },
  "scenes": [
    {
      "id": "s01_hook",
      "role": "hook",
      "narration": "Your 6 gigabyte laptop GPU has a hidden silicon block that renders video ten times faster than Python.",
      "sfx": ["impact-bass-1"],
      "visual": {
        "grammar": "illustrated_25d_parallax",
        "asset_ref": "still_gpu_die_macro",
        "depth_motion": { "pan_x": 0.04, "zoom": [1.0, 1.12] }
      },
      "layout_16x9": { "template": "split-hero-left-stat", "headline": "6 GB VRAM ≠ SLOW" },
      "layout_9x16": { "template": "vertical-stack-top-visual", "headline": "HIDDEN GPU BLOCK", "max_words_per_line": 4 }
    },
    {
      "id": "s04_pipeline_flow",
      "role": "explainer",
      "narration": "Frames flow from Chromium BeginFrame directly into the hardware NVENC encoder.",
      "sfx": ["whoosh"],
      "visual": {
        "grammar": "archify_choreography",
        "archify_spec": "specs/pipeline.choreography.json",
        "focus_nodes_9x16": ["chromium", "nvenc"]
      },
      "layout_16x9": { "template": "fullbleed-diagram-16x9" },
      "layout_9x16": { "template": "vertical-focused-diagram-crop-native", "caption_card": "BeginFrame → NVENC" }
    }
  ],
  "derived_shorts": [
    {
      "short_id": "sh01_nvenc_secret",
      "target_duration_s": 48,
      "hook_override": {
        "narration": "Stop rendering AI videos on CPU — you're leaving 10x speed on the table.",
        "frame0_headline": "10× FASTER RENDERS",
        "visual_ref": "s01_hook"
      },
      "scene_ids": ["s04_pipeline_flow", "s05_benchmark_chart"],
      "outro_cta": { "narration": "Full hardware breakdown linked below.", "loop_to_frame0": false }
    }
  ]
}
```

#### HyperFrames 9:16 Safe-Zone Contract (Primary Source: `hyperframes/references/types/vertical.md` & `captions.md`)

To prevent TikTok, Instagram Reels, and YouTube Shorts overlays (status bar, search bar, bottom caption/handle, right-hand action rail) from obscuring text or diagrams on a `1080×1920` canvas:
- **Universal Clear Band:** Horizontal **`x ∈ [120, 888]` px** (narrows to **`x ∈ [120, 780]` px** below `y = 840` where the right action rail widens); Vertical **`y ∈ [288, 1248]` px**.
- **Burned-in Captions:** Bottom edge MUST sit **≥ 672 px from bottom (`y ≤ 1248`)**, centered via full-width absolute container (`text-align: center`, `overflow: visible`, never `left: 50%; translateX(-50%)`), auto-sized with `window.__hyperframes.fitTextFontSize(...)` (`maxWidth: 900`, min font `42 px`, 2–3 words per high-energy group).
- **Automated Enforcement Gate:** Run `npx hyperframes check --json --safe-zone shorts` (or `reels`) and `--caption-zone "x0=0;y0=0.65;x1=1;y1=1;severity=error"` on every compiled 9:16 build so any UI collision fails CI automatically before rendering.

---

## 2. Voiceover, Voice Cloning & Word-Level Timestamp Alignment

### 2.1 Local / Free Tier 1 TTS & Voice-Cloning Engines Compared

Every license below was verified directly against upstream model cards and local repository manifests (`/Users/siddumanju/.gemini/antigravity/scratch/repos/voicestudio/backend/config/model_licenses.json` & `LICENSE-NOTICE.md`):

| Engine / Model | Params / Size | VRAM / Hardware Fit (`3060 6 GB` & `M4 16 GB`) | Voice Cloning & Styles | Commercial License | Verdict for Monetized Automation |
|---|---|---|---|---|---|
| **`kokoro-onnx` (`Kokoro-82M`)** | 82M (~330 MB FP32; ~150–170 MB Q8/Q4) | **< 1–2 GB VRAM** OR pure CPU (faster-than-realtime on both M4 & TUF CPU; ~0 GPU contention!) | 54 built-in voices (`af_heart`, `am_michael`, `bm_george`, etc.), 9 languages (`espeak-ng` for non-EN); no zero-shot cloning | **Apache 2.0** (code + weights) | **Tier 1 Default Workhorse.** Cleanest license, built into `hyperframes tts` and VoiceStudio `mlx-audio`, zero VRAM pressure. |
| **Chatterbox TTS (Resemble AI)** | 350M (Turbo) / 500M (Multilingual) | **Turbo: ~2.3 GB VRAM**; **Multilingual: ~3.5 GB VRAM** — fits **RTX 3060 6 GB** comfortably! *(Skip bundled ASR/GPT pipeline which needs ~8.5 GB)* | Zero-shot voice cloning + emotion/exaggeration control | **MIT** (code + weights) | **Tier 1 Expressive & Voice-Cloning Winner on RTX 3060 6 GB.** Highest narrative expressiveness with 100% clean MIT license. |
| **VoiceStudio** (`localhost:3900` REST + `/mcp`) | App + pluggable engines | M4 (Metal/MPS/MLX) & TUF (CUDA/Vulkan/CPU); OpenAI-compatible `/v1/audio/speech` | Cloning, Voice Design, Audiobooks, Dubbing | App: **AGPL-3.0-only** (free commercial use; copyleft if modified & hosted as SaaS). **MODEL WEIGHTS VARY — SEE TRAP BELOW!** | **Strong Local Hub ONLY IF you swap out the default engine!** Pin to **Apache 2.0** models below. |
| ↳ *VoiceStudio Default: `k2-fsa/OmniVoice`* | ~1B+ + audio tokenizer | Fits M4 16 GB & TUF GGUF | Cloning + design (646 langs) | **TRAP: Code Apache 2.0, Weights `CC-BY-NC` + Boson Higgs Audio 2 + Meta Llama 3 terms!** | **DO NOT USE** for monetized YouTube/Instagram. |
| ↳ *VoiceStudio Safe Commercial Engines* | `Fun-CosyVoice3-0.5B` (~1 GB), `Kokoro-82M-bf16`, `VoxCPM2`, `Qwen3-TTS-0.6B/1.7B`, `KittenTTS-0.8`, `MOSS-TTS` | All fit comfortably in **RTX 3060 6 GB** (`CosyVoice3-0.5B` GGUF/FP16 ~2–3 GB) and **M4 16 GB** (`mlx-audio`) | `CosyVoice3` & `VoxCPM2`: zero-shot cloning; `Qwen3-TTS-1.7B-VoiceDesign-4bit`: voice design | **Apache 2.0** (upstream model cards) — *also avoid VoiceStudio's `Breeze-TTS-2`, `Llama-OuteTTS`, `Drama-3-GGUF`, & `sherpa-onnx-pocket-tts` int8 repack which are Non-Commercial!* | **Recommended VoiceStudio Config:** Use `Fun-CosyVoice3-0.5B-2512` (cloning) or `Kokoro-82M` / `Qwen3-TTS` (narration). |
| **F5-TTS** | ~335M flow-matching | **~8–10 GB VRAM** (too tight / swaps on 6 GB VRAM without heavy chunking) | Strong zero-shot cloning | **TRAP: Code MIT, Pretrained Weights `CC-BY-NC 4.0`!** | **DO NOT USE** for monetized channels (both license trap & > 6 GB VRAM). |
| **Orpheus TTS (Canopy Labs)** | 3B (Llama 3.2 backbone) | FP16: **16 GB+ VRAM**; GGUF Q4/Q8: **~8 GB VRAM** (spills on 3060 6 GB; fits M4 16 GB) | High expressiveness (`<laugh>`, `<sigh>` tags) | Code Apache 2.0; weights inherit **Meta Llama 3.2 Community License** (commercial OK < 700M MAU w/ Llama notice) | Viable **only on M4 16 GB** (GGUF), not RTX 3060 6 GB. Chatterbox MIT is leaner on TUF. |
| **Piper TTS** (`rhasspy/piper` → `OHF-Voice/piper1-gpl`) | VITS (~15–60 MB/voice) | **0 GB VRAM** (ultra-fast CPU; Raspberry Pi class) | Pre-trained voices only; flatter cadence | Archived repo: MIT; active `piper1-gpl`: **GPL-3.0** (check each voice's dataset license!) | Backup for ultra-fast scratch drafts; **too robotic** for monetized storytelling vs Kokoro/Chatterbox. |
| **`edge-tts`** (Microsoft Edge Read Aloud scraper) | Cloud endpoint (0 VRAM) | Zero local compute | High-quality Azure Neural voices (`AriaNeural`, etc.) | **VIOLATES MICROSOFT CONSUMER ToS** (Edge Read Aloud is personal, non-commercial only; commercial requires paid Azure AI Speech S0) | **BANNED FOR PRODUCTION.** Chronic **HTTP 403 / 0-byte breakages** whenever Microsoft rotates anti-abuse **`Sec-MS-GEC`** tokens, plus silent IP throttling. |

### 2.2 Word-Level Timestamp Alignment Compared

Accurate word timestamps (`[{id, text, start, end}]`) are mandatory for **kinetic Shorts/Reels captions**, **beat-synced graphics**, and **automated BGM ducking**:

| Alignment Engine | Hardware & Footprint | Accuracy & Speed | Language Coverage & License | Pros / Caveats |
|---|---|---|---|---|
| **NVIDIA Parakeet TDT 0.6B** (`parakeet-mlx` on M4; `hyperframes models install parakeet` / NeMo on TUF) | ~2.4 GB disk; **~2–4 GB VRAM/RAM** (fits both M4 16 GB and RTX 3060 6 GB) | **6.05% avg WER** vs Whisper-large-v3's 7.44% on Open ASR Leaderboard; **5–10× faster than whisper.cpp** (~3s for 8s audio on Apple Silicon); native TDT token durations merged into words | 25 European languages (incl. EN); **CC-BY-4.0** (commercial-safe) | **Default Tier 1 choice** — natively integrated in HyperFrames `media-use` (`transcribe.mjs`), avoids Whisper's silence-hallucination bug. |
| **`faster-whisper` (CTranslate2 INT8)** on RTX 3060 6 GB | `large-v3` / `large-v3-turbo` INT8 uses **~3.0 GB VRAM** — fits RTX 3060 6 GB cleanly | 4× faster than PyTorch Whisper; word timestamps via cross-attention DTW | 99 languages; **MIT** | Best fallback on TUF Linux for non-European languages or noisy recordings. |
| **`whisper.cpp` (Apple Silicon Metal)** on M4 16 GB | `small.en` (~500 MB) to `large-v3-turbo` (~1.6 GB) in Unified Memory | Fast Metal GPU decode; HyperFrames zero-setup CLI fallback (`npx hyperframes transcribe`) | 99 languages; **MIT** | **Gotchas (verified in `hyperframes/references/captions.md`):** default `small.en` *translates* non-English to English; Whisper hallucinates `"Thank you."` over trailing silence (must strip words inside `silencedetect=noise=-35dB:d=0.6`). |
| **CTC Forced Alignment (`WhisperX` wav2vec2 / `ctc-forced-aligner`)** | ~1.5–2 GB VRAM for `wav2vec2` (run sequentially after TTS or alongside INT8 `faster-whisper`) | **~20–40 ms frame-level acoustic precision** (tightest word boundaries available) | Language-specific wav2vec2 models (EN/EU/MMS 1,100+ langs); MIT / Apache 2.0 / CC-BY-NC (check MMS model card — `facebook/mms-300m` is **CC-BY-NC 4.0**, whereas `wav2vec2-base-960h` is **Apache 2.0**!) | **Best option when aligning synthetic narration to a known script** (eliminates ASR spelling drift on proper nouns/acronyms). Stick to Apache 2.0 `wav2vec2` checkpoints! |

### 2.3 Tier 2 Monetized Cloud TTS Comparison

| Provider & Model | Official Verified Pricing | Effective Cost per 1-Min Short / 10-Min Video | Voice Consistency & Expressiveness | Word Timestamps & License |
|---|---|---|---|---|
| **Google `gemini-3.8-flash-tts`** *(and `3.8-flash-lite-tts`)* | **\$9.00 / 1M audio tokens** through Dec 31, 2026 (**\$18.00 / 1M** starting Jan 1, 2027); Flash-Lite: **\$6.00 → \$12.00 / 1M**. (~25 audio tok/sec ≈ 1,500 tok/min) | **60s:** ~\$0.014 (2026) / ~\$0.027 (2027)<br>**10 min:** ~\$0.14 (2026) / ~\$0.27 (2027) | **Very High** — structured `style` delivery annotations, inline vocal tags (`<short pause>`, `<sigh>`), multi-speaker dialogue, Voice Design/Replication/Remixing, native WAV output. Built into HyperFrames `audio.mjs` (`provider: "gemini"`). | Requires secondary alignment pass (free local **Parakeet** or `gemini-transcribe-1`). Full commercial rights on paid Gemini API tier. |
| **ElevenLabs API** (`eleven_multilingual_v2`, `v4`, `v4 Turbo/Flash`) | Free tier: **\$0 (NO commercial license!)**. Commercial starts at **Starter (\$6/mo)**. API pay-as-you-go/overages: **\$0.08 / 1K chars** (Standard/Multilingual) or **\$0.04 / 1K chars** (Turbo/Flash). (~900 chars/min) | **60s:** ~\$0.036–\$0.072<br>**10 min:** ~\$0.36–\$0.72 | **Gold Standard** for dramatic storytelling cadence and cross-episode voice identity (`voice_id` pinning + Professional Voice Clones). | Native character-level timestamps via `/with-timestamps` endpoint (no separate ASR needed). Commercial license on Starter+ plans. |

**Recommendation:** Use **`kokoro-onnx`** (routine explainers) + **Chatterbox TTS (MIT)** (story-driven episodes) + **Parakeet TDT** in Tier 1. When monetized, graduate first to **`gemini-3.8-flash-tts`** (3–5× cheaper than ElevenLabs with direct HyperFrames adapter support and rich delivery control), reserving **ElevenLabs** only if a specific flagship narrator voice proves higher average view duration (AVD) in A/B retention tests.

---

## 3. 100% Claim-Free Music & SFX + Broadcast Audio Mastering

> **Why Audio Provenance Is Existential:** Per official [YouTube 3-Minute Shorts Policy (`support.google.com/youtube/answer/15424877`)](https://support.google.com/youtube/answer/15424877), **any Short between 61 seconds and 180 seconds that receives ANY Content ID or manual copyright claim is blocked globally** until resolved. Furthermore, Shorts using commercial music cede part of their Creator Pool allocation to music licensing; **100% original / claim-free audio retains the full creator share**.

### 3.1 Local AI Music Models on RTX 3060 6 GB / M4 16 GB

| Model | License (Code & Weights) | Commercial Safe? | VRAM / RAM Fit (`3060 6 GB` & `M4 16 GB`) | Practical Assessment |
|---|---|---|---|---|
| **ACE-Step 1.5 (2B Base)** | **MIT License** (both code and weights) | **YES — 100% Commercial-Safe** | **< 4 GB VRAM** (DiT-only / INT8 + CPU offload) on RTX 3060 6 GB; runs cleanly on M4 16 GB. *(Note: ACE-Step XL 4B needs 12–20 GB VRAM — M4 16 GB quantized only, not 3060 6 GB)* | **Clear Tier 1 Local AI Music Winner.** Generates full-length instrumental beds tailored to exact BPM & mood on a 6 GB laptop GPU with zero licensing risk. |
| **YuE** (Open Full-Song 7B) | **Apache 2.0** (relicensed from NC to Apache 2.0) | **YES** (with Apache 2.0 attribution notice) | Official BF16 needs **16–24+ GB VRAM** (OOM on 3060 6 GB). Community quantized loaders (`YuE2`/INT4) drop to ~4.5–12 GB VRAM, but swap heavily on 16 GB RAM and run very slowly. | Better suited for offline experimentation on M4 16 GB than automated 6 GB TUF pipelines; ACE-Step 1.5 is vastly faster and cleaner on 6 GB VRAM. |
| **Meta MusicGen (`facebook/musicgen-small/medium/large`, AudioCraft)** | Code: MIT<br>**Weights: `CC-BY-NC 4.0`** | **NO — NON-COMMERCIAL WEIGHTS TRAP!** | Small (300M): ~6–8 GB VRAM; Medium (1.5B): 12–16 GB; Large (3.3B): 16–24 GB | **DISABLE IN MONETIZED PIPELINES.** HyperFrames' `media-use/audio/references/bgm.md` falls back to `facebook/musicgen-small` when unauthenticated — **explicitly override `bgm.mode: "none"` or pass pre-generated ACE-Step / CC0 tracks** so MusicGen never enters a monetized video! |

### 3.2 Curated CC0 / Royalty-Free Libraries & Claim-Risk Audit

| Library | License Model | API / Automation | Content ID Risk & Platform Caveats | Best Use |
|---|---|---|---|---|
| **FreePD** (`freepd.com`) | **CC0 1.0 Public Domain** (zero attribution required) | Manual one-time bulk download → local tagged SQLite/Postgres library | **Very Low** (public domain; rare fraudulent claims easily disputed as CC0) | **Primary Tier 1 local curated BGM vault** — safe across both YouTube AND Instagram Reels. |
| **Openverse Audio API** (`api.openverse.org`) | Mixed — **filter strictly `license=cc0,by`** (never NC/SA/ND) | **Free REST API** (20 req/min, 200/day anon; higher w/ free OAuth key); **built into HyperFrames `media-use`** | **Low** when filtered to CC0/CC-BY + auto-writing `CREDITS.md` into descriptions | **Primary Tier 1 SFX engine** (paired with HyperFrames' 21 bundled offline SFX). |
| **Incompetech** (Kevin MacLeod) | **CC-BY 4.0** (mandatory exact credit block in description) | Local mirror + mandatory metadata credit injection | **Low when attributed** (Incompetech is largely whitelisted in YouTube Content ID; missing credit triggers claims) | Secondary curated narrative underscores (must auto-append attribution template in YouTube/IG uploader!). |
| **YouTube Audio Library** | Proprietary YouTube license (*No Attribution* vs *CC-BY Attribution*) | **NO official API** — manual download inside YouTube Studio only | **Zero on YouTube** (natively cleared by YouTube). **Caveat:** YouTube license terms govern YouTube usage — **do NOT assume cross-platform Instagram Reels clearance** unless the specific track is CC-BY/CC0! | YouTube-only Long-Form & Shorts BGM vault (tag `platform_scope: "youtube_only"` in DB). |
| **Wikimedia Commons** | Mixed (PD, CC0, CC-BY, CC-BY-SA — **reject SA/NC!**) | Wikimedia API + strict license-metadata gate | Low for verified PD/CC0 recordings (watch out for *recording* copyright vs *composition* PD!) | Historical archival audio/classical stems only after verifying both score & recording are PD/CC0. |
| **Pixabay Audio** | Pixabay Content License (free commercial, downloadable License Certificate) | Free API / manual download | **HIGH OPERATIONAL RISK:** Notorious for **Content ID false claims** by rogue distributors registering tracks. Although disputable with the PDF License Certificate (takes up to 30 days), **any claim on a >60s Short blocks it globally during launch!** | **AVOID for automated Shorts > 60s.** Only usable if pre-verified via private YouTube upload check before publishing. |

### 3.3 Tier 2 Monetized Music Engine

- **Google `lyria-4` (`v1beta`, Paid Tier):** **\$0.10 per song**, 48 kHz stereo uncompressed WAV (`response_format={"type": "audio", "mime_type": "audio/wav"}`) or MP3, 45s to 5 minutes, supports **multi-turn localized inpainting, outpainting, and single-stem edits** via `previous_interaction_id`, embeds **SynthID + C2PA** natively, and carries **0% Content ID risk** across both YouTube and Instagram. (`lyria-3.5` at \$0.08/song supports image-to-music; `lyria-3-clip-preview` at \$0.04/song makes 30s loops.) Note: `lyria-realtime-exp` (Live Music API) shut down December 15, 2026; always use unary `lyria-4`.

### 3.4 Broadcast Audio Mastering: Sidechain Ducking & EBU R128 Two-Pass Loudness

YouTube normalizes playback down to **`-14 LUFS`** (maximum true peak **`-1.0 dBTP`**, target loudness range **`LRA=11`**) and does **not** boost quiet uploads up on standard streams; Instagram Reels targets the same **`-14 LUFS`** streaming envelope with **AAC-LC stereo at 48 kHz, ≥ 128 kbps** (use **192–256 kbps** to prevent AAC high-frequency artifacts).

#### Option A: Native In-Composition Ducking Inside HyperFrames (Preferred During Assembly)
Per `hyperframes/skills/media-use/references/mixing.md` and `operations.md`, HyperFrames runs the same Web Audio graph in preview and render:
1. Generate word-timed volume automation envelopes on `#bgm`:
   ```bash
   node <HF_SKILLS>/media-use/scripts/audio-duck.mjs --meta audio_meta.json --target "#bgm" --composition index.html
   ```
2. Apply spectral vocal-band carving so music dips only where narration frequencies sit:
   ```bash
   node <HF_SKILLS>/media-use/scripts/carve.mjs --comp index.html
   ```
3. Normalize final rendered MP4 audio stream with **FFmpeg EBU R128 two-pass `loudnorm`** (Option B below) without re-encoding video (`-c:v copy`).

#### Option B: Exact Standalone FFmpeg Sidechain Ducking + Two-Pass EBU R128 Mastering Chain

**Step 1 — Voice-Driven Sidechain Compression (`sidechaincompress`) + Mix (BGM + Narration + Optional SFX):**
```bash
# 1) High-pass narration at 80 Hz (rumble removal), split into sidechain trigger [sc] and clean mix [vox]
# 2) Duck BGM under narration (threshold=0.03, ratio=8, attack=20ms, release=400ms)
# 3) Mix with normalize=0 so amix does not halve volume; output 48 kHz float WAV master
ffmpeg -y -i bgm.wav -i voice.wav -filter_complex "\
  [1:a]aresample=48000,highpass=f=80,asplit=2[sc][vox]; \
  [0:a]aresample=48000,volume=-12dB[bgm_pre]; \
  [bgm_pre][sc]sidechaincompress=threshold=0.03:ratio=8:attack=20:release=400:makeup=1[ducked_bgm]; \
  [ducked_bgm][vox]amix=inputs=2:duration=longest:dropout_transition=2:normalize=0[aout]" \
  -map "[aout]" -c:a pcm_f32le -ar 48000 -ac 2 mix_premaster.wav
```

**Step 2 — EBU R128 Pass 1 (Measure Exact Integrated Loudness, True Peak, LRA & Offset):**
```bash
ffmpeg -hide_banner -i mix_premaster.wav \
  -af "loudnorm=I=-14:TP=-1.0:LRA=11:print_format=json" \
  -f null -
```
*(Parse `input_i`, `input_tp`, `input_lra`, `input_thresh`, `target_offset` from stderr JSON. Note: using `TP=-1.5` instead of `-1.0` adds 0.5 dB safety margin against lossy AAC encoder inter-sample peak overshoot — `-1.0` is the hard ceiling, `-1.2` to `-1.5` is safest before AAC encoding.)*

**Step 3 — EBU R128 Pass 2 (`linear=true` Transparent Gain) + Final Mux into Rendered Video (`-c:v copy`):**
```bash
ffmpeg -y -i rendered_video.mp4 -i mix_premaster.wav \
  -map 0:v:0 -map 1:a:0 \
  -c:v copy \
  -af "loudnorm=I=-14:TP=-1.0:LRA=11:measured_I=${INPUT_I}:measured_TP=${INPUT_TP}:measured_LRA=${INPUT_LRA}:measured_thresh=${INPUT_THRESH}:offset=${TARGET_OFFSET}:linear=true:print_format=summary,aresample=48000" \
  -c:a aac -b:a 192k -ar 48000 -ac 2 \
  -movflags +faststart \
  final_youtube_instagram_master.mp4
```

---

## 4. Visual Asset Generation & Hardware Reality Check (M4 16 GB vs. RTX 3060 6 GB / 16 GB RAM)

### 4.1 Code-Driven Motion Graphics (Zero VRAM, Highest YPP Originality Score)

Code-driven motion graphics are the **single highest-leverage Tier 1 asset** because they cost \$0, require 0 GB VRAM, render razor-sharp vector typography at 1080p/4K, never morph hands/text, and clearly differentiate channels from AI slideshow slop under YouTube's July 15, 2025 *Inauthentic Content* policy:

| Engine | Strength & Output | Determinism & Hardware Footprint | Role in Pipeline |
|---|---|---|---|
| **Archify (`v3.3.0`) `story video`** | 10 schema-validated diagram types (`architecture`, `workflow`, `sequence`, `dataflow`, `lifecycle`, `erd`, `class`, `tree`, `timeline`, `waterfall`) with cross-view component morphing, `trace` animations, `metrics` before→after callouts, and direct **1080p60 MP4/WebM** CLI export via headless Chrome. | 100% deterministic JSON-to-MP4; ~0.5–1 GB RAM, 0 VRAM | Core explainer visuals for tech, history, finance, systems, and investigative storytelling; imported into HyperFrames as `<video class="clip">`. |
| **HyperFrames (`v0.10.43`)** | ~450 editable HTML+GSAP registry blocks (`bar-chart-race`, `data-chart`, `caption-editorial-emphasis`, `beat-freeze-cut`, `chromatic-radial-split`), custom Three.js / WebGL shaders, plus real `open-design` `frame-*` editorial templates (`frame-data-chart-nyt`, `frame-light-leak-cinema`, `frame-glitch-title`, `frame-macos-notification`, `frame-flowchart-sticky`). | Frame-accurate paused timeline seeking (`window.__timelines`); runs natively on M4 and TUF Linux | Primary master video compositor, kinetic typography, data visualizations, UI mockups, and 2.5D depth parallax canvas. |
| **Manim / D3 / HTML5 Canvas** | Mathematical/algorithmic animations (Manim CE → pre-rendered `<video class="clip">` per `remotion-to-hyperframes`), bespoke data charts (D3 SVG/Canvas driven directly by HyperFrames timeline clock). | Deterministic; CPU-only | Specialized scientific/math/finance deep-dive episodes. |

### 4.2 Static Illustrations, Keyframes & Character Sheets

| Engine / Model | Where It Runs | Commercial License | Exact VRAM / RAM Footprint (`3060 6 GB` & `M4 16 GB`) | Speed & Quality Reality |
|---|---|---|---|---|
| **Antigravity Nano Banana `image-generator`** | Antigravity Agent (Zero local compute) | Included via Antigravity session | **0 GB local VRAM / RAM** | **Best Tier 1 interactive/scheduled still generator** — frontier prompt adherence, text rendering, and consistent character sheets at zero hardware cost. |
| **FLUX.1-schnell (`GGUF Q4_K_S` or `NF4`)** | TUF ComfyUI (`--lowvram` + `ComfyUI-GGUF`) OR M4 `mflux --low-ram` (`dhairyashil/FLUX.1-schnell-mflux-4bit`) | **Apache 2.0** (100% commercial-safe!) | **TUF 3060 6 GB:** ~4.5–5.5 GB VRAM (requires quantized `t5xxl` GGUF Q4 offloaded to 16 GB RAM; ~10–12 GB peak RAM).<br>**M4 16 GB:** ~8 GB free RAM w/ **mandatory `--low-ram`** (streams weights; without `--low-ram`, swap-thrashes to 90 min!). | **4 steps**: ~15–30s/image at `1024×1024` on RTX 3060 6 GB; ~20–35s at `512–768px` on M4 16 GB. Sharpest Apache 2.0 realism for 24/7 unattended TUF generation. |
| **FLUX.1-dev** | ComfyUI / `mflux` | **TRAP: `FLUX.1 [dev]` NON-COMMERCIAL LICENSE!** | Same ~4.5–5.5 GB Q4_K_S | **DO NOT USE** on monetized YouTube/Instagram channels without a paid Black Forest Labs commercial license! |
| **SDXL-Lightning (ByteDance)** | TUF ComfyUI (`--lowvram`) | **CreativeML Open RAIL++-M** (commercial-safe!) | **~4.0–5.0 GB VRAM** natively in FP16 (no massive T5-XXL encoder — CLIP only, minimal host RAM!) | **4–8 steps**: **~3–6s per `1024×1024` image** on RTX 3060 6 GB! **Fastest, lowest-OOM local still engine on TUF 6 GB**, great for stylized editorial art & illustrations. |
| **SDXL Turbo** | ComfyUI | **TRAP: Stability AI Non-Commercial Research Community License!** | ~4.0–5.0 GB VRAM | **DO NOT USE** for monetized channels. Replace with **SDXL-Lightning**! |
| **Stable Diffusion 3.5 Medium** (2.5B MMDiT-X) | TUF ComfyUI (`--lowvram`, FP8/GGUF) | **Stability AI Community License** (commercial free **under \$1M USD annual revenue**) | ~4.5–5.5 GB VRAM (FP8 + quantized T5-XXL on CPU) | Good prompt/text fidelity; note \$1M revenue ceiling requires Enterprise upgrade later. |
| **Z-Image-Turbo** (Alibaba Tongyi-MAI, 6B Single-Stream DiT) | TUF ComfyUI (`ComfyUI-GGUF` Q4/Q6/NF4 + `--lowvram`) | **Apache 2.0** (unrestricted commercial!) | ~5.0–5.8 GB VRAM (Q4/NF4) + CPU text encoder offload (~11–13 GB host RAM — close other apps on 16 GB TUF) | Strong modern alternative to FLUX.1-schnell with clean Apache 2.0 terms; benchmark speed vs FLUX.1-schnell on your specific driver. |
| **Tier 2: `gemini-nano-banana-3`** | Gemini API (`v1beta`, paid tier) | Full commercial API rights | 0 local VRAM | **1K–8K**, native **transparent RGBA PNGs** (`background="transparent"`), **3–6 layer decomposition** (instant foreground/midground/background parallax splits!), hard-mask editing, and **layered SVG**. |

### 4.3 AI Video B-Roll Clips — Ruthless 6 GB VRAM + 16 GB RAM Reality Check

Let's be uncompromisingly honest about running modern open video diffusion on an **ASUS TUF RTX 3060 (6 GB VRAM + 16 GB System RAM)** or a **MacBook Air M4 (16 GB Unified)**:

| Local Video Model | License | Official / Quantized Memory Requirement | Reality on `RTX 3060 6 GB + 16 GB RAM` (and `M4 16 GB`) | Verdict |
|---|---|---|---|---|
| **LTX-Video 2B Distilled (GGUF / FP8)** | LTX-Video 0.9.x 2B: Apache 2.0 *(LTX-2/2.3+ weights carry custom community revenue caps)* | Model fits 4–6 GB VRAM in GGUF/FP8, **but** T5-XXL encoder + 3D VAE decode spike host RAM to **18–24 GB+**. *(On Apple Silicon MLX, HyperFrames `local-models.mjs` live-verified `ltx-2.3-mlx-q4` needs a **59.7 GB download**, 16+ GB free RAM, and took **~19 min cold** for 33 frames at `512×320` on a **24 GB Mac**!)* | **Brittle / Marginal.** On 6 GB VRAM + 16 GB RAM: restricted to `512×320`–`768×448`, 33–65 frames (~1.5–2.5s), high OOM/swap risk during VAE decode, soft/compressed detail that looks jarring beside crisp 1080p HyperFrames text. | **Not recommended for unattended production.** |
| **Wan2.1-T2V-1.3B (GGUF Q4_K_S/M)** | **Apache 2.0** | Native BF16: **8.19 GB VRAM**. GGUF Q4 + `--lowvram` fits 6 GB VRAM at `832×480`, **but UMT5-XXL offloading strongly requires 32 GB+ system RAM** to avoid Linux OOM-killer / SSD swap thrashing. | **OOM / Swap Trap on 16 GB Host RAM.** Even when it completes a 5s 480p clip, expect **4–10+ minutes/clip** with heavy disk swapping, and upscaling 480p → 1080p exposes soft temporal artifacts. | **Skip unless TUF RAM is upgraded to 32 GB** (and even then, slow for daily Shorts). |
| **CogVideoX-2B** | **Apache 2.0** | Core 2B DiT fits 6 GB via `ComfyUI-CogVideoXWrapper` + FP8 T5 + VAE slicing/tiling; spikes > 10 GB unoptimized. | Capped at **16–25 frames (~2–3s)** at low resolution; dated motion coherence compared to 2026 standards; fragile under 16 GB RAM. | **Skip.** |
| **AnimateDiff (SD 1.5)** | Apache 2.0 / OpenRAIL (checkpoint-dependent) | **~4.5–5.5 GB VRAM**, low host RAM (~8 GB). | **Runs stably without OOM** at `512×512` (16–24 frames) — **HOWEVER**, classic SD 1.5 temporal flicker screams "2023 AI slop" and actively hurts retention + YPP originality. | **Skip for monetized channels.** |

#### The Superior Tier 1 Cinematic Alternative: High-Res Stills + Depth-Map 2.5D Parallax (0% OOM, Crisp 1080p60)

Instead of wrestling 480p video diffusion into 6 GB VRAM + 16 GB RAM, implement a **2.5D Cinematic Parallax Engine** inside HyperFrames:
1. Generate crisp **1024–2048 px stills** via **Antigravity Nano Banana** (free) or TUF **FLUX.1-schnell GGUF Q4 / SDXL-Lightning** (~4–20s/image).
2. Run **Depth Anything V2 Small** (`depth-anything/Depth-Anything-V2-Small`, **24.8M params**, **Apache 2.0** — *strictly pin Small; Base/Large/Giant are `CC-BY-NC-4.0`!*) in **~1.0–1.5 GB VRAM** (< 0.2s/image on RTX 3060 6 GB or M4!) to emit a pixel-aligned 16-bit depth map.
3. Optionally extract foreground subjects via `npx hyperframes remove-background` (u2net local cutout, 168 MB) so kinetic typography slides *behind* the subject!
4. Feed `(color.png, depth.png)` into a **deterministic Three.js / WebGL displacement shader** driven by `window.__timelines` inside HyperFrames: slow 3D camera push-in, subtle horizontal parallax drift, depth-of-field bokeh, and cinematic light leaks/grain (`hyperframes media-treatment`).
- **Result:** Native **1080p/4K at 60 fps**, zero morphing hallucinations, zero OOM crashes, < 5s compute overhead, and **far cleaner editorial polish** than 480p local video diffusion.

### 4.4 Tier 2 Monetized Cloud Video B-Roll & Unified Adapter Pattern

Once the channel generates revenue, inject **10–20% selective hero AI video B-roll** (2–4 key narrative shots per Short; 6–10 shots per Long-Form) behind a clean provider adapter:

| Cloud Video Provider | Verified Per-Second Pricing (Late 2026) | Capabilities & Strengths | Status / Caveats |
|---|---|---|---|
| **Google `gemini-omni-1.2-flash`** | **\$0.023/s** (360p), **\$0.07/s** (720p), **\$0.104/s** (1080p), **\$0.209/s** (4K) *(includes native audio)* | 3s–15s clips (extendable to 30s), first-and-last-frame transitions, up to 6 reference images for character consistency, single Gemini SDK. | **Primary Tier 2 Pick** — best cost/capability ratio + native Gemini ecosystem unification. |
| **Google Veo 3.1** (Gemini API) | **Lite:** \$0.05/s (720p) – \$0.08/s (1080p)<br>**Fast:** \$0.10/s (720p) – \$0.12/s (1080p)<br>**Standard:** \$0.40–\$0.60/s | High physical realism & lighting coherence (use Lite/Fast for B-roll). | Higher cost at Standard tier; use Veo 3.1 Lite/Fast. |
| **`fal.ai` Kling O3 / 3.0** | **Standard:** \$0.084/s (no audio) / \$0.112–\$0.126/s (audio)<br>**Pro:** \$0.11–\$0.168/s; **4K:** \$0.42/s | Best dramatic camera choreography, human motion, and motion-control keyframes. | Excellent secondary adapter for hero cinematic cuts. |
| **`fal.ai` Wan (2.1 / 2.5 / Pro)** | **~\$0.05–\$0.10/s** (tier-dependent) | Lowest-cost stylized/landscape B-roll API. | Budget Tier 2 option. |
| **OpenAI Sora 2 (`sora-2` / `sora-2-pro`)** | *(Previously ~\$0.75/s Pro)* | — | **DISCONTINUED.** OpenAI shut down the Sora app on **April 26, 2026** and permanently retired the Sora API on **September 24, 2026 (`410 Gone`)**. Do **not** build a Sora adapter. |

#### Unified `VisualShotAdapter` Interface (Zero-Rewrite Tier 1 → Tier 2 Upgrade)
```python
class VisualShotAdapter(Protocol):
    async def render_shot(
        self,
        prompt: str,
        duration_s: float,
        aspect: Literal["16:9", "9:16"],
        first_frame: Path | None = None,
        style_refs: list[Path] = [],
    ) -> ShotAsset:  # returns {path, kind: "mp4"|"parallax_pair", license, synthetic_realistic: bool, cost_usd}
        ...
```
- **Tier 1 implementation:** `DepthParallax25DAdapter` (returns `still.png + depth.png` → compiled into HyperFrames Three.js parallax sub-composition; `cost_usd = 0.0`).
- **Tier 2 implementation:** `GeminiOmniFlashAdapter` or `FalKlingAdapter` (returns native MP4 `<video class="clip">` dropped into the exact same scene slot; automatically flips `synthetic_realistic = True` when photorealistic so downstream API uploaders set `containsSyntheticMedia` / `is_ai_generated`).

---

## 5. Rendering Performance, Automated QA & Monetization Feedback Ops

### 5.1 HyperFrames Rendering Pipeline: MacBook Air M4 vs. TUF RTX 3060 Linux

Forensic audit of HyperFrames' actual source code (`/Users/siddumanju/.gemini/antigravity/scratch/repos/hyperframes/packages/engine/src/utils/gpuEncoder.ts`, `packages/cli/src/utils/dockerRunArgs.ts`, `packages/producer/src/services/renderOrchestrator.ts`, and `packages/cli/src/docs/rendering.md`) reveals **exact architectural behavior** that governs where each render should run:

1. **Yes — HyperFrames Natively Supports Hardware FFmpeg Encoding (`--gpu`):**
   - `gpuEncoder.ts` probes compiled FFmpeg encoders in priority order: `nvenc` → `videotoolbox` → `vaapi` → `qsv` → `amf`, runs a `320×240` test frame probe (`canOpen`), and silently falls back to `libx264` if the hardware encoder refuses the resolution/pixel format.
   - **NVENC Preset Translation:** HyperFrames automatically maps `libx264` quality presets (`ultrafast`..`veryslow`) to modern NVENC `p1`..`p7` presets (e.g., `medium` → `p4`, `slow` → `p5`, `slower` → `p6`), with automatic legacy preset fallback (`hp`/`fast`/`medium`/`slow`) for older FFmpeg builds.
   - **VideoToolbox Bitrate Mapping:** Because macOS `h264_videotoolbox` rejects generic CRF/qscale flags in many FFmpeg builds, `buildVideoToolboxRateControlArgs()` computes target bitrates from pixel rate (`bitsPerPixel`: `0.24` high / `0.16` standard / `0.08` draft → ~12M / 10M / 5M at 1080p24) and passes `-allow_sw 1`.
   - **Software-Only Exceptions:** `--chroma-subsampling 444` (for razor-thin UI text masters) and `--format hls` reject `--gpu` and require `libx264`.

2. **Exact Hardware Comparison Matrix (`M4 16 GB` vs. `TUF RTX 3060 6 GB`):**

| Pipeline Stage | MacBook Air M4 (16 GB, Native macOS) | TUF RTX 3060 6 GB (Native Linux) | TUF RTX 3060 6 GB (`--docker --gpu`) | MacBook Air M4 (`--docker`) |
|---|---|---|---|---|
| **Chrome Frame Capture** | **Screenshot mode** (`BeginFrame` is Linux-only per `renderOrchestrator.ts`) + **Apple Silicon Metal GPU** (`--browser-gpu`, auto) | **BeginFrame mode** (`chrome-headless-shell`, supports no-damage frame reuse!) + **NVIDIA EGL/Vulkan GPU** (`--browser-gpu`, auto) | **BeginFrame mode** + **SwiftShader Software GL** (`--docker` ALWAYS forces `--no-browser-gpu` per `render/plan.ts`!) | **BeginFrame mode** (`linux/arm64`) + **SwiftShader Software GL** (CPU-bound on heavy WebGL/Three.js shaders!) |
| **FFmpeg H.264 Encoder** | **`h264_videotoolbox`** (`--gpu`): 1 fixed-function Media Engine, **no artificial session cap**, ultra-low wattage, silent fanless operation. | **`h264_nvenc`** (`--gpu`): 7th-gen Ampere NVENC, **up to 8 concurrent sessions** on modern GeForce drivers (550+), granular `p4`–`p7` tuning & superior compression-per-bitrate vs VideoToolbox. | **`h264_nvenc`** (`--gpu` passes `--gpus all` via NVIDIA Container Toolkit). | **`libx264` CPU ONLY** (`--gpu` is **explicitly rejected** on arm64 Docker hosts per `commands/render.ts:855`!). |
| **Worker Cap (16 GB RAM)** | `--workers 4` (~256 MB–800 MB per Chromium worker) | `--workers 4` (leaves RAM headroom for Postgres/n8n; stop Ollama first!) | `--workers 4` (`--shm-size=2g` auto-passed by HyperFrames) | `--workers 3` (Docker Desktop VM RAM overhead) |
| **Best Workload** | **Interactive authoring, Studio preview, fast daytime renders & Shorts** (silent, zero fan noise, Metal WebGL 2.5D shaders). | **24/7 Autonomous Batch Render Farm** (fastest total pipeline: Linux BeginFrame + hardware EGL WebGL + Ampere `h264_nvenc`!). | **Byte-identical CI/reproducible renders** for DOM/2D compositions (avoid heavy WebGL shaders inside Docker due to SwiftShader!). | Avoid for production rendering; use native M4 instead. |

> **Critical Delivery Recommendation:** Use `--gpu` for `draft` and `looks` encodes (and high-volume Shorts via NVENC `p5`/`p6`). For flagship Long-Form YouTube masters where maximum visual crispness per megabyte matters, either run NVENC high-bitrate (`--gpu --video-bitrate 16M`) or software `libx264` (`--quality delivery` CRF 16), then run the zero-reencode (`-c:v copy`) EBU R128 two-pass audio mastering & `-movflags +faststart` mux pass! Also remember: pin **Node.js `v22.21.1`** (HyperFrames requires `>= 22.19`, whereas the Mac's default PATH currently points to `v20.19.6`).

---

### 5.2 Five-Layer Automated QA & Policy Gate Stack

Every compiled video MUST clear five automated gates before reaching Human-in-the-Loop (HITL) preview or API upload:

1. **Layer 1 — HyperFrames Structural, Motion & Safe-Zone Gate (`hyperframes check`):**
   ```bash
   node <HF_SKILLS>/hyperframes/scripts/plugin-cli.mjs check . \
     --json --strict --frame-check \
     --safe-zone shorts \
     --caption-zone "x0=0;y0=0.65;x1=1;y1=1;severity=error"
   ```
   Enforces zero JS/runtime errors, WCAG AA contrast (`4.5:1` normal / `3:1` large text, with auto `suggestedColor`), no text overflow/overlap/occlusion, no `sweep_static` frozen animations, no `dead_stretch` (> 3s static), no `first_frame_empty` (Frame 0 must contain hook content!), no `line_unread` (reading-speed floor), plus `*.motion.json` sidecar assertions (`appearsBy`, `before`, `staysInFrame`, `keepsMoving`).
2. **Layer 2 — Visual Pixel Inspection (`snapshot --review`):**
   - Run `hyperframes snapshot --review --json` to emit `review-beats.jpg` (every scene start+0.3s and midpoint), `review-seam-NN.jpg` (`±0.2s` around every cut), and `review-phone.jpg` (360 px wide mobile legibility sheet).
   - **Tier 1 Interactive:** Antigravity inspects sheets directly via `read_file`.
   - **Tier 1 Autonomous (TUF):** Local Ollama `qwen3.5:4b` (or `gemma4:e2b`) vision pass flags broken WebGL shaders, blank `<video>` panels, clipped faces, or overlapping text.
   - **Tier 2 Cloud:** **`gemini-decision-2`** (`v1beta` `decisions.create`, **\$0.10 / 1M input tokens**, 0 output tokens) evaluates calibrated `noul` (yes/no) and `score` rubrics directly over the rendered MP4 + audio in one pass.
3. **Layer 3 — Technical Media & Audio Spec Validator (`ffprobe` + `ffmpeg`):**
   - Assert video: H.264 (`avc1`), `yuv420p`, constant frame rate (30 or 60 fps), exact target resolution (`1920×1080` or `1080×1920`), `moov` atom before `mdat` (`faststart` verified via `ffprobe -v trace`).
   - Assert audio: AAC-LC, 48 kHz, stereo, bitrate ≥ 192 kbps; integrated loudness within **`-14.0 ± 1.0 LUFS`**, true peak **`≤ -1.0 dBTP`**, zero digital clipping (`astats` peak `< -0.1 dBFS`), and zero unintended dead silence > 2.5s (`silencedetect=noise=-45dB:d=2.5`).
   - Assert duration contract: Shorts **≤ 180s** (and ideally **≤ 59s** unless audio provenance is verified 100% claim-free); Reels **≤ 90s** for peak feed distribution.
4. **Layer 4 — Synthetic-Media Disclosure Classifier:**
   - Deterministic rule + multimodal rubric (`StorySpec.provenance.contains_realistic_synthetic_media` OR `gemini-decision-2` `noul` score `≥ 0.5` on *"Could a viewer mistake any synthetic person, voice, or real-world scene for real?"*).
   - Automatically sets **`status.containsSyntheticMedia = true`** on YouTube `videos.insert` and **`is_ai_generated = true`** on Instagram `/{ig-user-id}/media`, while preserving C2PA / IPTC metadata (never run `-map_metadata -1` on C2PA-bearing Lyria/AI assets!).
5. **Layer 5 — Anti-Template Similarity Fingerprint Check (YPP *Inauthentic Content* Defense):**
   - Compute and persist per-episode fingerprints in Postgres before approving publication:
     - **Visual-Grammar Mix Vector:** Assert ≥ 2 (Shorts) or ≥ 3 (Long-Form) distinct visual grammars (`archify_choreography`, `hyperframes_kinetic`, `illustrated_25d_parallax`, `broll_clip`), and reject if the exact scene-template sequence repeats any of the last 5 episodes.
     - **Perceptual Frame Hash (`pHash` / `dHash`):** Hash beat keyframes from `snapshot --review`; flag if average Hamming distance against the last 30 episodes indicates visual recycling.
     - **Semantic Script Similarity:** Embed narration script (local Ollama `nomic-embed-text` / `qwen3-embedding` in Tier 1, or `gemini-embedding-2` in Tier 2) and block if cosine similarity > `0.85` against any previously published episode.

---

### 5.3 Closed-Loop Monetization Analytics Feedback Ops (Primary Official APIs)

Inspired by TechRadarBrain's Phase 11 self-optimizing feedback loop, pull official platform retention & monetization signals weekly into Postgres so **topic selection, hook templates, visual-grammar ratios, and duration targets automatically adapt to real audience behavior**.

#### A. YouTube Analytics API (`youtubeAnalytics.reports.query`)
- **Primary Docs:** [YouTube Analytics API — `reports.query`](https://developers.google.com/youtube/analytics/reference/reports/query) & [Metrics/Dimensions](https://developers.google.com/youtube/analytics/metrics)
- **Endpoint:** `GET https://youtubeanalytics.googleapis.com/v2/reports`
- **OAuth 2.0 Scopes:**
  - `https://www.googleapis.com/auth/yt-analytics.readonly` — views, watch time, retention, subscribers, engagement.
  - `https://www.googleapis.com/auth/yt-analytics-monetary.readonly` — **required** for `estimatedRevenue`, `estimatedAdRevenue`, `cpm`, `monetizedPlaybacks`.
- **Quota:** Managed in its own dedicated Google Cloud Console quota bucket (separate from YouTube Data API v3's 10,000-unit daily pool). Polling weekly across 50–200 videos takes < 30 API calls/week — effectively free and well within default quotas.
- **Core Query (Per-Video Retention + Revenue, Segmented by `creatorContentType`):**
  ```text
  GET https://youtubeanalytics.googleapis.com/v2/reports
    ?ids=channel==MINE
    &startDate=2026-11-01
    &endDate=2026-12-25
    &dimensions=video,creatorContentType
    &metrics=views,estimatedMinutesWatched,averageViewDuration,averageViewPercentage,subscribersGained,estimatedRevenue
    &sort=-estimatedMinutesWatched
    &maxResults=200
  ```
  - **Key Signals:** `creatorContentType` cleanly separates `SHORTS` vs. `VIDEO_ON_DEMAND` (Long-Form). Track `averageViewPercentage` (retention), `subscribersGained / views` (subscriber conversion), and `RPM = (estimatedRevenue / views) * 1000` (niche monetization efficiency — only populated once in YPP). *(Note: Avoid combining incompatible legacy metrics with `creatorContentType` to prevent HTTP 400 errors; query audience retention curves per top/bottom video separately using `dimensions=elapsedVideoTimeRatio&metrics=audienceWatchRatio` to pinpoint exact drop-off seconds!)*

#### B. Instagram Insights API (`GET /{ig-media-id}/insights`)
- **Primary Docs:** [Instagram Graph API — Media Insights](https://developers.facebook.com/docs/instagram-platform/reference/instagram-media/insights)
- **CRITICAL 2025–2026 Breaking Change:** Meta **deprecated** `plays`, `reel_replays`, `reel_initial_plays`, and organic `impressions`. Requesting `metric=plays` or `metric=impressions` now throws **Graph API Error `#100`**. Always query the unified **`views`** metric!
- **Required Permissions:**
  - Instagram API with Instagram Login: `instagram_business_basic`, `instagram_business_manage_insights` (or Facebook Login for Business: `instagram_basic`, `instagram_manage_insights`, `pages_read_engagement`).
- **Active Reels Query:**
  ```text
  GET https://graph.facebook.com/v22.0/{ig-media-id}/insights
    ?metric=views,reach,saved,shares,likes,comments,total_interactions,ig_reels_avg_watch_time,ig_reels_video_view_total_time,reels_skip_rate
    &access_token={TOKEN}
  ```
- **Goldmine Hook Signal (`reels_skip_rate`):** Directly reports the **percentage of viewers who swiped away in the first 3 seconds** — paired with `ig_reels_avg_watch_time` (milliseconds) and `save_share_rate = (saved + shares) / reach`, this gives exact quantitative feedback on Frame-0 visual hooks and pacing!

#### C. Weekly Postgres Feedback Loop Schema & Self-Optimization Logic

Run a scheduled weekly sync (e.g., Sunday 02:00 UTC via TUF n8n or Python cron) capturing snapshots at **`T+24h`**, **`T+7d`**, and **`T+28d`** post-publish:

```sql
-- 1. Immutable performance snapshots pulled from YouTube Analytics & IG Insights
CREATE TABLE episode_metrics_snapshots (
  id BIGSERIAL PRIMARY KEY,
  episode_id TEXT NOT NULL,
  platform TEXT NOT NULL CHECK (platform IN ('youtube_long', 'youtube_short', 'instagram_reel')),
  platform_video_id TEXT NOT NULL,
  snapshot_window TEXT NOT NULL CHECK (snapshot_window IN ('24h', '7d', '28d')),
  captured_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  views BIGINT NOT NULL DEFAULT 0,
  reach BIGINT,                                  -- IG reach
  est_minutes_watched DOUBLE PRECISION,          -- YT estimatedMinutesWatched
  avg_view_duration_s DOUBLE PRECISION,          -- YT averageViewDuration / IG ig_reels_avg_watch_time/1000
  avg_view_percentage DOUBLE PRECISION,          -- YT averageViewPercentage (or avg_watch / duration)
  skip_rate_3s DOUBLE PRECISION,                 -- IG reels_skip_rate (lower is better!)
  saves BIGINT DEFAULT 0,
  shares BIGINT DEFAULT 0,
  subscribers_gained BIGINT DEFAULT 0,
  estimated_revenue_usd NUMERIC(10, 4) DEFAULT 0,
  UNIQUE (platform_video_id, snapshot_window)
);

-- 2. Derived feature attribution table (joins metrics back to StorySpec metadata)
CREATE TABLE template_performance_scores (
  dimension_type TEXT NOT NULL CHECK (dimension_type IN ('topic_cluster', 'hook_archetype', 'visual_grammar_mix', 'voice_profile', 'duration_bucket')),
  dimension_key TEXT NOT NULL,
  platform TEXT NOT NULL,
  sample_count INT NOT NULL DEFAULT 0,
  ewma_retention_score DOUBLE PRECISION NOT NULL,
  ewma_save_share_rate DOUBLE PRECISION NOT NULL,
  ewma_rpm_usd DOUBLE PRECISION NOT NULL DEFAULT 0,
  ewma_skip_rate_3s DOUBLE PRECISION,
  composite_reward DOUBLE PRECISION NOT NULL,    -- weighted bandit score updated weekly
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  PRIMARY KEY (dimension_type, dimension_key, platform)
);
```

**How the Loop Self-Optimizes Production Weekly:**
1. **Compute Composite Reward per Episode (`T+7d`):**
   - *Shorts/Reels:* $R_{\text{short}} = 0.40 \cdot \text{norm}(\text{AVP}) + 0.25 \cdot (1 - \text{skip\_rate}_{3\text{s}}) + 0.25 \cdot \text{norm}\!\left(\frac{\text{saves} + \text{shares}}{\text{reach}}\right) + 0.10 \cdot \text{norm}\!\left(\frac{\text{subs}}{\text{views}}\right)$
   - *Long-Form:* $R_{\text{long}} = 0.35 \cdot \text{norm}(\text{AVP}) + 0.25 \cdot \text{norm}(\text{AVD}) + 0.25 \cdot \text{norm}(\text{RPM}) + 0.15 \cdot \text{norm}\!\left(\frac{\text{subs}}{\text{views}}\right)$
2. **Attribute Back to `StorySpec` Metadata:** Update exponentially weighted moving averages (EWMA) in `template_performance_scores` across `topic_cluster`, `hook_archetype` (e.g., *contrarian stat*, *visual mystery*, *before/after benchmark*), `visual_grammar_mix`, and `duration_bucket`.
3. **Feed Forward into Next Week's Topic Scout & Script Writer:** Inject the top-3 and bottom-3 empirical patterns into the Topic Scout and `StorySpec` generator prompt using **80% exploit / 20% explore (Thompson Sampling)** — continuously pruning weak hook templates (high `reels_skip_rate` or sharp 0–15s YT `audienceWatchRatio` drops) while preserving mandatory visual diversity so the channel never collapses into a single repetitive template!

---

## Primary Sources Index

### Local Codebase, Plugin & License Audits
- `/Users/siddumanju/.gemini/antigravity/scratch/repos/hyperframes/packages/engine/src/utils/gpuEncoder.ts` — Native GPU encoder probing (`h264_nvenc`, `h264_videotoolbox`, `vaapi`, `qsv`, `amf`), NVENC `p1`–`p7` preset mapping, VideoToolbox pixel-rate bitrate derivation.
- `/Users/siddumanju/.gemini/antigravity/scratch/repos/hyperframes/packages/cli/src/utils/dockerRunArgs.ts` & `packages/cli/src/docs/rendering.md` & `packages/cli/src/commands/render.ts` — Docker `--gpus all`, forced `--no-browser-gpu` SwiftShader, and arm64 `--docker --gpu` rejection.
- `/Users/siddumanju/.gemini/antigravity/scratch/repos/hyperframes/packages/producer/src/services/renderOrchestrator.ts` — Linux-only `BeginFrame` capture vs. macOS screenshot capture.
- `/Users/siddumanju/.gemini/antigravity/scratch/repos/hyperframes/packages/cli/src/media-use/lib/local-models.mjs` — Verified local RAM/VRAM ladders (`Kokoro`, `parakeet-mlx`, `mflux --low-ram`, `ltx-2.3-mlx-q4` 59.7 GB / 19 min live benchmark).
- `/Users/siddumanju/.gemini/config/plugins/hyperframes/skills/hyperframes/references/types/vertical.md` & `captions.md` — 9:16 safe-zone coordinates (`288–1248 px`, `120–888/780 px`) and caption rules.
- `/Users/siddumanju/.gemini/config/plugins/hyperframes/skills/media-use/references/{audio,mixing,operations,setup-providers}.md` & `audio/references/{tts,bgm,sfx}.md` — Audio mixing, ducking, spectral carving, Openverse CC0/CC-BY rules, Kokoro/Parakeet/Gemini TTS adapters.
- `/Users/siddumanju/.gemini/antigravity/scratch/repos/voicestudio/{README.md,LICENSE-NOTICE.md,docs/feature-catalog.md,backend/config/model_licenses.json}` — VoiceStudio AGPL-3.0 app terms and per-engine weight license audit (`OmniVoice` CC-BY-NC trap vs. `CosyVoice3` / `Kokoro` / `VoxCPM2` / `Qwen3-TTS` Apache 2.0).
- `/Users/siddumanju/.gemini/config/plugins/archify/skills/archify/references/story-authoring.md` — Archify `story video` 1080p60 MP4/WebM multi-view choreography specification.
- `/Users/siddumanju/.gemini/config/plugins/gemini-api/skills/gemini-api-dev/SKILL.md` — `gemini-4-neon`, `gemini-nano-banana-3`, `gemini-3.8-flash-tts`, `gemini-transcribe-1`, `lyria-4`, `gemini-omni-1.2-flash`, `gemini-decision-2`.

### Official External Specifications, Model Cards & API Docs
- **Kokoro-82M (Apache 2.0):** `https://huggingface.co/hexgrad/Kokoro-82M` & `https://huggingface.co/onnx-community/Kokoro-82M-ONNX`
- **Chatterbox TTS (MIT):** Resemble AI Chatterbox model card / GitHub (`resemble-ai/chatterbox`)
- **F5-TTS (`CC-BY-NC 4.0` weights):** `https://github.com/SWivid/F5-TTS`
- **Orpheus TTS (Apache 2.0 code / Llama 3.2 weights):** Canopy Labs Orpheus TTS model card
- **Piper TTS (`OHF-Voice/piper1-gpl` GPL-3.0):** `https://github.com/OHF-Voice/piper1-gpl`
- **ACE-Step 1.5 (MIT, < 4 GB VRAM):** `https://github.com/ace-step/ACE-Step` / `ACE-Step-1.5`
- **YuE (Apache 2.0):** `https://github.com/multimodal-art-projection/YuE`
- **Meta AudioCraft / MusicGen (`CC-BY-NC 4.0` weights):** `https://github.com/facebookresearch/audiocraft` & `https://huggingface.co/facebook/musicgen-small`
- **FLUX.1-schnell (Apache 2.0) vs. FLUX.1-dev (Non-Commercial):** Black Forest Labs Hugging Face model cards (`black-forest-labs/FLUX.1-schnell`, `black-forest-labs/FLUX.1-dev`) & `ComfyUI-GGUF`
- **SDXL-Lightning (Open RAIL++-M) vs. SDXL Turbo (Non-Commercial) vs. SD 3.5 Medium (Stability Community <\$1M):** `ByteDance/SDXL-Lightning`, `stabilityai/sdxl-turbo`, `stabilityai/stable-diffusion-3.5-medium`
- **Z-Image-Turbo (Apache 2.0):** Tongyi-MAI Z-Image repository
- **Depth Anything V2 Small (Apache 2.0; Base/Large/Giant `CC-BY-NC-4.0`):** `https://github.com/DepthAnything/Depth-Anything-V2`
- **Wan2.1-T2V-1.3B (Apache 2.0) & CogVideoX-2B (Apache 2.0) & LTX-Video:** Official Hugging Face / GitHub model cards
- **NVIDIA Video Encode/Decode GPU Support Matrix:** `https://developer.nvidia.com/video-encode-and-decode-gpu-support-matrix-new`
- **FFmpeg Filters (`loudnorm`, `sidechaincompress`):** `https://ffmpeg.org/ffmpeg-filters.html`
- **YouTube Policies & Analytics API:**
  - `https://support.google.com/youtube/answer/1311392` (Inauthentic Content policy)
  - `https://support.google.com/youtube/answer/15424877` (3-Minute Shorts copyright block rule)
  - `https://developers.google.com/youtube/analytics/reference/reports/query` (`youtubeAnalytics.reports.query`, scopes & metrics)
- **Instagram Insights API (Unified `views` replacing deprecated `plays`/`impressions`):** `https://developers.facebook.com/docs/instagram-platform/reference/instagram-media/insights`
- **Google Gemini API Pricing (`gemini-3.8-flash-tts`, `gemini-omni-1.2-flash`, `Veo 3.1`, `lyria-4`, `gemini-decision-2`):** `https://ai.google.dev/gemini-api/docs/pricing` & `https://aistudio.google.com/docs/`
- **ElevenLabs API Pricing & Commercial License Tiers:** `https://elevenlabs.io/pricing`
- **fal.ai Kling O3 / Wan Pricing:** `https://fal.ai/models`
