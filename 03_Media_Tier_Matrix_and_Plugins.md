# 03 — Media Engines, Dual-Tier Adapters & Plugin Composition

**As of 2026-12-25.** Concrete adapter contracts, commercial license allowlists, hardware rendering profiles, and plugin orchestration rules connecting **Antigravity**, **HyperFrames (`v0.10.43`)**, **Archify (`v3.3.0`)**, **Canva MCP**, **VoiceStudio**, **ComfyUI**, and **Tier 2 Cloud APIs**.

> **Primary Research Backing:** [research-video-automation-stack.md](docs/research-video-automation-stack.md) · [03-media-engines-hardware-and-monetization-ops.md](docs/research/03-media-engines-hardware-and-monetization-ops.md).

---

## 1. Dual-Tier Adapter Architecture (`VI_ALLOW_CLOUD_AI`)

Every AI/media capability sits behind a strict Python `Protocol` in `src/vi_automation/adapters/protocols.py`. Unit tests inject deterministic fakes (`tests/fakes.py`) with zero network or GPU calls. Production code selects adapters purely from channel config + `VI_ALLOW_CLOUD_AI` (`false` by default, `VSEC-28`):

| Protocol Interface | Tier 1 (`free_local`, \$0 API Cost — Default Now) | Tier 2 (`pro_monetized`, `VI_ALLOW_CLOUD_AI=true` — Post-Monetization) |
|---|---|---|
| `ScriptEngine` | **Mac:** Antigravity Pipeline Skill (frontier reasoning, \$0)<br>**TUF Autonomous:** Ollama `qwen3.5:4b` (worker) + `gemma4:e2b-it-qat` (checker) via LangGraph | `gemini-4-neon` + `deep-research-preview-04-2026` (via `vi-cloud-ai` container) |
| `DiagramVideoEngine` | **Archify `v3.3.0`** (`story video choreography.json out.mp4 --format mp4 --fps 60`, 10 diagram types) | Same (already deterministic 1080p60) |
| `VoiceEngine` | **`kokoro-onnx`** (Apache 2.0, CPU/<1 GB VRAM) · optional GPU **`Chatterbox TTS`** (MIT, 2.3–3.5 GB VRAM) · optional **`VoiceStudio`** pinned strictly to Apache 2.0 (`CosyVoice3`/`Kokoro`/`VoxCPM2`/`Qwen3-TTS`) | **`gemini-3.8-flash-tts`** (~\$0.014–\$0.027/min, expressive tags) OR **ElevenLabs Starter+** (~\$0.04–\$0.08/1K chars) |
| `AlignmentEngine` | **Parakeet TDT 0.6B** (CC-BY-4.0, 6.05% WER, 5–10× faster than Whisper) · fallback **`faster-whisper`** INT8 + Apache 2.0 `wav2vec2` CTC alignment | `gemini-transcribe-1` (word offsets + diarization) or keep local Parakeet (\$0!) |
| `MusicEngine` | **ACE-Step 1.5 (2B)** (MIT, < 4 GB VRAM w/ offload) + curated **FreePD** (CC0) + **Openverse** (`cc0,by`) SFX *(explicitly overrides HyperFrames' unauth `musicgen-small` fallback!)* | **`lyria-4`** (\$0.10/song, 48 kHz WAV, SynthID + C2PA, zero Content ID risk) |
| `ImageEngine` | **Mac:** Antigravity built-in **Nano Banana** (`image-generator`, \$0)<br>**TUF Opt-in GPU:** ComfyUI **`SDXL-Lightning`** (Open RAIL++-M, 3–6s) / **`FLUX.1-schnell` GGUF Q4** (Apache 2.0, 15–30s) / **`Z-Image-Turbo`** (Apache 2.0) | **`gemini-nano-banana-3`** (1K–8K native transparent RGBA PNG & layered SVG) |
| `MotionClipEngine` | **Depth Anything V2 Small (24.8M, Apache 2.0 ONLY, ~1.2 GB VRAM)** → 2.5D WebGL Depth-Parallax + Ken Burns + `u2net` cutout layering in HyperFrames | Selective 3–15s hero B-roll shots via **`gemini-omni-1.2-flash`** (\$0.07–\$0.104/s), **`fal.ai` Kling O3**, or **Veo 3.1 Lite/Fast** |
| `CompositorEngine` | **HyperFrames `v0.10.43`** (Node `v22.21.1` via pinned `plugin-cli.mjs`, ~450 registry blocks + GSAP + Three.js + `frame-*` templates) | Same (optionally burst via `hyperframes cloud` / `lambda` / `cloudrun`) |
| `ThumbnailEngine` | **Canva MCP** (`canva-thumbnail-maker` over real FFmpeg keyframes) + HyperFrames still exports | Same |
| `QAEvaluator` | `hyperframes check --json --strict` + `snapshot --review` (Mac Antigravity vision / TUF Ollama `qwen3.5:4b` vision) + `ffprobe`/LUFS + `pHash`/cosine anti-template checks | Adds **`gemini-decision-2`** (\$0.10/1M input tok) multimodal rubric over final MP4 + audio |
| `Publisher` | **Dry-Run Local Export** (MP4 + metadata + disclosure JSON) → **YouTube Data API v3** (`videos.insert`, `thumbnails.set`) + **Instagram Graph API** (`rupload.facebook.com` Path A or R2 Path B1) | Same + automated `publishAt` scheduling once YouTube API Audit passes |

---

## 2. Commercial License Enforcer (`VSEC-39`) — Allowlist vs. Banned Traps

Enforced programmatically in `src/vi_automation/compliance/licenses.py` before any asset generation or render starts. Every external model weight or asset carries an immutable manifest entry (`license_code`, `commercial_cleared`, `share_alike_required`, `attribution_required`, `sha256`).

### 2.1 Approved Commercial-Safe Local Models & Sources

| Category | Approved Assets / Models | Verified License |
|---|---|---|
| **Local LLMs & Embeddings** | `qwen3.5:4b`, `qwen3.5:9b`, `gemma4:e2b-it-qat`, `gemma4:12b-it-qat`, `BAAI/bge-m3` | Apache 2.0 / Gemma Terms / MIT |
| **Voice & Alignment** | `Kokoro-82M-ONNX`, `Chatterbox TTS`, `Fun-CosyVoice3-0.5B-2512`, `VoxCPM2`, `Qwen3-TTS`, `Parakeet TDT 0.6B`, `faster-whisper`, `wav2vec2` | Apache 2.0 / MIT / CC-BY-4.0 |
| **Music & SFX** | `ACE-Step 1.5 (2B)`, FreePD, Openverse (`license=cc0,pdm,by`), `lyria-4` (Tier 2) | MIT / CC0 / CC-BY / Paid Commercial |
| **Image & 2.5D Depth** | Antigravity Nano Banana, `FLUX.1-schnell`, `SDXL-Lightning`, `Z-Image-Turbo`, `SD 3.5 Medium` (<\$1M rev), **`Depth Anything V2 Small (24.8M)` ONLY** | Apache 2.0 / Open RAIL++-M / Stability Community |
| **Archival Visuals** | Smithsonian Open Access (`CC0`), Library of Congress (`No known restrictions`), NASA (logo/likeness-screened), Wikimedia Commons & Openverse (`PD`/`CC0`/`CC-BY` ONLY), Pexels | CC0 / PD / CC-BY / Pexels Commercial |

### 2.2 Permanently Banned Traps (Hard-Blocked in Code & Policy Tests)

| Banned Model / Source | Verified Reason (Primary Source) | Safe Replacement |
|---|---|---|
| `VoiceStudio` default `k2-fsa/OmniVoice`, `Breeze-TTS-2`, `Llama-OuteTTS`, `Drama-3-GGUF`, `sherpa-onnx-pocket-tts` int8 | Weights are **`CC-BY-NC`** (`voicestudio/backend/config/model_licenses.json`) | `kokoro-onnx` (Apache 2.0) / `Fun-CosyVoice3` / `Chatterbox` (MIT) |
| `F5-TTS` | Weights are **`CC-BY-NC 4.0`** | `Chatterbox TTS` (MIT) / `kokoro-onnx` |
| `edge-tts` | Violates Microsoft Edge personal-use ToS + chronic `Sec-MS-GEC` 403 failures | `kokoro-onnx` / `gemini-3.8-flash-tts` |
| `ElevenLabs Free Tier` | Zero commercial license | Starter tier (\$6/mo+) or `kokoro-onnx` |
| `Meta MusicGen` (`facebook/musicgen-*` / `AudioCraft`) | Weights are **`CC-BY-NC 4.0`** *(must explicitly disable HyperFrames unauth fallback!)* | `ACE-Step 1.5` (MIT) / FreePD CC0 / `lyria-4` |
| `Pixabay Audio` | Frequent rogue Content ID false claims → **global block on >60s YouTube Shorts** | `ACE-Step 1.5` / FreePD / Openverse CC0 / `lyria-4` |
| `FLUX.1-dev` & `SDXL Turbo` | **Non-Commercial** model licenses | `FLUX.1-schnell` / `SDXL-Lightning` / `Z-Image-Turbo` |
| `Depth Anything V2 Base / Large / Giant` | **`CC-BY-NC-4.0`** (only Small 24.8M is Apache 2.0!) | `Depth Anything V2 Small (24.8M)` |
| `CC BY-SA` Media (Wikimedia / Public Domain Review essays) | ShareAlike viral license conflicts with YouTube (which offers only Standard or CC BY 3.0) | Strictly filter to `PD` / `CC0` / `CC-BY` |
| `OpenAI Sora 2 API` | Permanently discontinued **Sept 24, 2026 (`410 Gone`)** | `gemini-omni-1.2-flash` / Kling O3 / Veo 3.1 |
| `Reddit Data API` (Free) & `pytrends` | Free Reddit API bans commercial & AI/ML use; `pytrends` archived/dead Apr 2025 | Curated APIs + Google Trends RSS |

---

## 3. Exact Local Plugin & Tooling Invocation Rules

### 3.1 Node.js Version Pinning (Critical Local Gotcha)
- Default macOS PATH `node` is `v20.19.6`, which **fails** HyperFrames (`>= 22.19`).
- **Required Fix:** Commit `.nvmrc` (`22.21.1`) and wrap all Node invocations in `scripts/run_node.sh` resolving `~/.nvm/versions/node/v22.21.1/bin/node` (Mac) or pinned `node:22.21.1-bookworm-slim@sha256:...` (TUF Docker `vi-renderer`).

### 3.2 HyperFrames (`v0.10.43`) Contract
- **Always invoke via pinned launcher:**
  ```bash
  "$NODE22" /Users/siddumanju/.gemini/config/plugins/hyperframes/skills/hyperframes/scripts/plugin-cli.mjs <cmd>
  ```
- **Render Modes by Host (verified in HyperFrames source `gpuEncoder.ts` / `dockerRunArgs.ts` / `renderOrchestrator.ts`):**
  - **MacBook Air M4 (interactive / pilot / flagship):** Native macOS (`--gpu` → `h264_videotoolbox` + Metal `--browser-gpu`, `--workers 4`). Never pass `--docker --gpu` on arm64 Mac (explicitly rejected in `render.ts:855`).
  - **TUF `jarvis` (24/7 autonomous batch):** Hardened Docker `vi-renderer` (`network_mode: none`, `--workers 4`, `shm_size: 1g`, Linux `BeginFrame` capture). Phase 1–2 uses CPU `libx264` (`--quality looks` / `delivery`, 0 VRAM, 0 `SEC-64` alerts); Phase 4+ opt-in `gpu` profile enables `h264_nvenc` (`p5`/`p6`) gated by NVML + `flock` (note: `--docker` disables `--browser-gpu` and uses SwiftShader, so keep heavy 3D WebGL shaders lightweight inside Docker or pre-bake Archify/2.5D clips).
- **Mandatory Vertical Safe-Zone Gate (`9:16` 1080×1920):** Captions placed at `y ≤ 1248 px` (`≥ 672 px` from bottom) and `x ∈ [120, 888]` (`x ≤ 780` right rail margin for Shorts/Reels UI icons).

### 3.3 Archify (`v3.3.0`) Contract
- Verified passing **28/28 `doctor` checks** locally under Node `v22.21.1`.
- **System diagrams:** `finalize architecture candidate.json out.html --quality showcase --json` + `export-svg.mjs` for docs.
- **Video motion-graphic clips:** Generate validated `story-choreography` JSON across 10 diagram families (`architecture`, `workflow`, `sequence`, `dataflow`, `lifecycle`, `erd`, `class`, `tree`, `timeline`, `waterfall`) and render directly to 1080p60 MP4:
  ```bash
  "$NODE22" /Users/siddumanju/.gemini/config/plugins/archify/skills/archify/bin/archify.mjs \
    story video choreography.json assets/clips/scene-02-archify.mp4 --format mp4 --fps 60
  ```
- Embed rendered clips inside HyperFrames sub-compositions via `<video class="clip">` layers.

### 3.4 Audio Mastering & Platform Delivery Spec (FFmpeg 8.1.1)
Every final MP4 runs a deterministic zero-video-reencode (`-c:v copy`) mastering & container-compliance pass:
1. **Voice-Priority Ducking & Spectral Carve:** Duck BGM `-12` to `-18 dB` under narration (HyperFrames `audio-duck.mjs` / `carve.mjs` or FFmpeg `sidechaincompress`).
2. **Two-Pass EBU R128 Loudness Normalization:** `loudnorm=I=-14:TP=-1.0:LRA=11:print_format=json` (pass 1 measure → pass 2 linear apply).
3. **Platform-Safe Mux:** H.264 `yuv420p` (`avc1`, 30 or 60 fps CFR) + AAC-LC `48000 Hz` stereo `≥ 192 kbps` + `-movflags +faststart` (without `-map_metadata -1`, preserving C2PA/IPTC provenance!).

### 3.5 Note on `open-design` Plugin Skills
Per primary audit ([research-video-automation-stack.md](docs/research-video-automation-stack.md)), 9 skills under `open-design` (`remotion`, `speech`, `imagen`, `imagegen`, `fal-generate`, `fal-kling-o3`, `fal-lip-sync`, `sora`, `youtube-clipper`) are **catalogue stubs only**. Our codebase NEVER shells out to those stubs; instead it uses the verified local plugins (`hyperframes`, `archify`, `canva`, `voicestudio`, `comfyui`) and native Python/TypeScript SDK adapters (`google-genai`, `httpx`, `boto3`).
