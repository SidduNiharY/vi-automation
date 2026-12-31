# 04 — Cinema Studio Upgrade: 30-Minute Local Models, Viral Storytelling & Zero-Slideshow Animation (`U32`–`U38`)

> **Status:** Active Roadmap — Owner-approved via `/grill-me` interview + Track 5 primary-source research ([`docs/research/05-viral-youtube-storytelling-and-30min-studio-video-models.md`](docs/research/05-viral-youtube-storytelling-and-30min-studio-video-models.md)).
> **Previous Phases (1–11):** Completed, live-verified on ASUS TUF A15 (`jarvis`), and archived cleanly in Git history on `main`.
> **Core Specs:** [01_Idea_Monetization_and_Story_Pipeline.md](01_Idea_Monetization_and_Story_Pipeline.md) · [02_Architecture_Security_and_Networking.md](02_Architecture_Security_and_Networking.md) · [03_Media_Tier_Matrix_and_Plugins.md](03_Media_Tier_Matrix_and_Plugins.md)

---

## 1. Why This Upgrade Exists (Closing the "Private Studio" Quality Gap)

Live tests on `jarvis` proved that the full infrastructure, Light/Dark Creator UI, model puller, and 60fps streaming pipeline work reliably — **but the generated videos still feel like an automated slide theme rather than a private animation/storytelling studio**:
1. **Robotic audio:** `infra/docker/Dockerfile.voice` pinned `python:3.14.9-slim`, blocking `kokoro-onnx` (`requires_python < 3.14`) and forcing fallback to `espeak-ng` + a synthetic 110 Hz sine hum.
2. **Slide-card visuals:** Rendering text boxes over static dark plates triggers immediate swipe-away (<25% Shorts retention) and falls squarely in the crosshairs of **YouTube's July 15, 2025 "Inauthentic Content" monetization policy** targeting mass-produced slideshows and generic TTS.
3. **1-minute rush mentality:** Prioritizing 60-second render speed starved the script, visuals, and audio of true studio craft.

### Owner-Locked Design Decisions (`/grill-me` Confirmed)

| Decision | Locked Specification |
|---|---|
| **Reference Styles (All 4 Supported / Mixable)** | **Zack D. Films** (3D visual cause-and-effect Shorts), **Fern / Hoog / LEMMiNO** (moody cinematic 3D mystery documentaries), **Kurzgesagt** (crisp 2D animated character/visual explainers), and **Animated Short Films / Thrillers**. |
| **Compute & Cost Policy** | **100% Free Local (`$0/video`) pushed to hardware limits**, running **24/7 strictly on ASUS TUF `jarvis`** (RTX 3060 6 GB VRAM + 16 GB RAM) — keeping MacBook Air M4 completely untouched for daily work. Optional 1-click **"Studio Pro Cloud"** switch stays OFF (`VI_ALLOW_CLOUD_AI=false`). |
| **Render Time Budget** | **20–45 minutes per Short/Reel** (35–58s, 15–22 bespoke visual shots) and **45–90 minutes** for **2–5 min 16:9 "Episode / Mini-Film"** documentaries. |
| **Visual Strategy** | **Zero Slide Templates:** Every beat is a real visual shot dynamically routed across **Blender 4.2 3D animation**, **AI-painted 2.5D depth-mesh camera orbits**, **Rive/Lottie vector rigs**, and **selective local I2V (`Wan 2.2 TI2V-5B`)**. Text appears **only** as synced subtitles. |
| **Storage Scaling** | Fits cleanly inside `jarvis`'s internal NVMe (`>= 25 GB` safety floor preserved), plus pluggable **External SSD `VI_MODELS_DIR`** tier to unlock larger `12B–14B` models, `Wan 2.2`, and expanded 3D asset kits when attached. |
| **Director Workflow & Critic** | **Both modes + Automatic Viral Studio Critic (0–100):** (A) **~2-min Storyboard & Real Voice Preview** (keyframes + voice + Critic score + approve/tweak before 30-min render) AND (B) **1-Click Full Autopilot Cinema** for unattended runs. |

---

## 2. Viral YouTube Storytelling Benchmarks (What the Critic Enforces)

Reverse-engineered from primary-source data in [`docs/research/05-viral-youtube-storytelling-and-30min-studio-video-models.md`](docs/research/05-viral-youtube-storytelling-and-30min-studio-video-models.md):

| Benchmark Dimension | Zack D. Films (Shorts 3D Gold Standard) | Fern / LEMMiNO (Moody Investigative) | Kurzgesagt (Visual Metaphor) | V&I Viral Critic Gate (`>= 82/100`) |
|---|---|---|---|---|
| **0–2s Hook** | Zero intro/logo; immediate unsettling visual + causal premise (*"What happens if..."*) | Anomalous mystery/evidence frame + atmospheric tension | Existential question + innocent proxy character | Rejects greetings, intros, or static title cards |
| **Narrative Engine** | **10-beat causal chain** (*"therefore / but"*, never *"and then"*) | Chronological revelation puzzle (Zeigarnik curiosity loop) | Escalating scale shift (quantum → cosmic) | Penalizes listicles or disconnected facts |
| **Visual Cut Density** | New shot, angle, or physical state change every **1.5–3.0s** (20–35 shifts/min) | Continuous camera rails + spatial reframing every **3–5s** | Crisp vector state transitions every **2–4s** | **Hard fail** on any static frame `> 3.0s` (Shorts) or text-only card |
| **Narration Pacing** | **90–160 words** @ **150–180 WPM**, calm ominous clarity | Measured, hypnotic suspense with deliberate pauses | Warm, clear dramatic cadence | Enforces spoken cadence + zero AI clichés |
| **Sound Design** | **1–3 tactile micro-SFX/beat** synced to exact motion + subtle tension bed | Dark ambient drones + crisp environmental Foley | Orchestral synth arc + playful vector blips | Requires **>= 1 synced CC0 SFX/beat**, zero sine hum, 0.4s pre-twist silence drop |
| **Ending & Retention** | Abrupt twist or seamless syntactic loop into Frame 0 (**75–110%+ APV**) | Satisfying mystery closure (**60–75% AVD**) | Emotional payoff + optimistic reflection | Hard-bans *"like and subscribe"* outro filler on Shorts |

---

## 3. The 7 Cinema Studio Upgrades (`U32`–`U38`)

```mermaid
flowchart TD
    S1["Stage 1 · 5-Pass Writers' Room + Viral Critic (6–9 min · <= 5.4 GB VRAM)\nqwen3.5:9b (Showrunner) + gemma4:e4b (Cross-Family Critic)\nCausal Story Arc → Best-of-5 Hooks → 15–22 Shot List → Score >= 82/100"]
    S2["Stage 2 · Expressive Studio Voice + Word Timing (1.5–2.5 min · <= 4.2 GB VRAM)\nvi-voice on Python 3.12: Chatterbox (MIT) / Qwen3-TTS 0.6B (Apache 2.0) / Kokoro-82M\n+ faster-whisper millisecond word timestamps (ZERO espeak-ng)"]
    GATE{"Mode A: ~2-Min Storyboard + Voice Preview\n(Owner Approve / Tweak)\nOR Mode B: Full Autopilot Cinema"}
    S3A["Stage 3A · vi-blender (network_mode: none, 8–16 min · <= 2.8 GB VRAM)\nBlender 4.2 LTS EEVEE Next (EGL GPU)\nCC0 Quaternius/Kenney/Poly Haven/Mixamo\nJSON Choreography → 1-Sample VLM Check → 1080p Render"]
    S3B["Stage 3B · vi-comfyui (offline, 2.5–8 min · <= 4.8 GB VRAM)\nZ-Image-Turbo Q4 / FLUX.2 Klein 4B (Apache 2.0)\n+ Depth Anything V2 Small + u2net Cutouts\n+ Optional Wan 2.2 TI2V-5B Q4 (1–2 hero shots)"]
    S4["Stage 4 · Cinema Music & Foley Bus (1.5–2 min · <= 3.6 GB VRAM)\nACE-Step 1.5 Turbo INT8 (MIT) / FreePD (CC0)\n+ Offline CC0 Studio Foley Pack synced @ word ms\n+ Sidechain Ducking + Pre-Twist Silence Drop + -14 LUFS"]
    S5["Stage 5 · 60fps Assembly & VLM Aesthetic QA (3–5 min)\nvi-renderer (network_mode: none): Three.js 2.5D Depth-Mesh Orbit + Rive Rigs\n+ FFmpeg 60fps CFR + LUT/Film Grain + gemma4:e4b Vision QA → /review"]

    S1 --> S2 --> GATE
    GATE --> S3A --> S4
    GATE --> S3B --> S4
    S4 --> S5
```

### `U32` — Expressive Studio Voice Engine (Kill `espeak-ng` Permanently)
- **Root-Cause Fix:** Switch [`infra/docker/Dockerfile.voice`](infra/docker/Dockerfile.voice) from `python:3.14.9-slim` to pinned **`python:3.12.x-slim@sha256:...`** so prebuilt Linux wheels for `kokoro-onnx`, `onnxruntime`, `soundfile`, `faster-whisper`, **`chatterbox-tts` (MIT)**, and **`qwen-tts` (Apache 2.0)** install cleanly (`infra/policy/approved_deps.yaml` updated first per `VSEC-30`).
- **Voice Tier Hierarchy (100% Commercial-Safe):**
  1. **`Chatterbox TTS / Turbo` (MIT, ~2.2–4.5 GB VRAM):** Default dramatic storytelling narrator with per-beat `exaggeration` (`0.30` calm ominous Zack D. tone → `0.85` peak tension) and `cfg_weight` pacing control.
  2. **`Qwen3-TTS 0.6B` (Apache 2.0, ~2.0–3.2 GB VRAM):** Multi-character acting cast driven by natural-language delivery cues (*"whisper with urgency, pause 0.4s before the reveal"*).
  3. **`Kokoro-82M ONNX` (Apache 2.0, 0 GB VRAM CPU):** Instant Mode A preview audio & GPU-blackout workhorse using already-downloaded `/opt/models/kokoro-v1.0.onnx` + `voices-v1.0.bin`.
- **Word-Level Sync:** Run `faster-whisper` (`small.en`, MIT) on generated WAVs to produce exact millisecond word timestamps driving both clean synced subtitles and action-synced Foley SFX.

### `U33` — 5-Pass Writers' Room SLMs & Automatic Viral Studio Critic (`0–100`)
- **SLM Upgrade on `jarvis` Ollama (`Apache 2.0`):**
  - **Showrunner:** **`qwen3.5:9b`** (~5.5 GB Q4_K_M, ~12–20 tok/s on RTX 3060) — replaces `qwen3.5:4b` for dramatically sharper causal plotting, dialogue rhythm, and shot-by-shot visual direction.
  - **Cross-Family Critic & VLM Visual Judge:** **`gemma4:e4b`** (~5.2–6.1 GB QAT, native vision + 128K context) — grades scripts against `qwen3.5:9b` and inspects rendered keyframes. *(Note: official Gemma 4 tags are `e2b`, `e4b`, `26b`, `31b` — no `gemma4:12b` exists; `26b`/`30b` MoEs exceed 16 GB RAM and are excluded.)*
- **5-Pass Pipeline (~6–9 min total, ~3,500–5,500 tokens):**
  1. *Story Arc & Causal Chain* (`therefore/but` links, `FactClaim[]` grounded per `VSEC-16`)
  2. *Best-of-5 Hook Tournament & 15–22 Beat Shot List* (`1.8–3.0s` visual pacing, zero text-card slides)
  3. *Visual Continuity & 3D/2.5D Choreography Spec* (locked character/object IDs, camera angles, cutaway cues)
  4. *Spoken Dialogue Polish & Voice Acting Directives* (150–175 WPM, per-beat emotion + `[SFX: tag]` markers)
  5. *Automatic Viral Studio Critic (0–100)* — scores Hook Shock (25), Causal Tension (25), Show-Don't-Tell Visual Density (25), Audio/SFX Pacing (15), and Twist/Loop Ending (10). Any script `< 82/100` automatically triggers targeted beat rewrites (max 2 loops) before committing GPU render time.

### `U34` — Headless Blender 4.2 LTS 3D Studio Engine (`vi-blender`, `network_mode: none`)
- **Why Blender Is the #1 `$0` Breakthrough:** Local 14B–22B video diffusion OOMs on 6 GB VRAM / 16 GB RAM, while 1.3B–2B video diffusion produces rubbery 480p slop. **Blender 4.2 LTS EEVEE Next** renders razor-sharp **1080p stylized 3D** on the RTX 3060 in **0.3–1.5s/frame (~8–18 min/Short)** using only **~1.8–2.8 GB VRAM**, zero morphing, and 100% character permanence.
- **Hardened Container (`infra/docker/Dockerfile.blender` + `compose.yaml`):**
  - `network_mode: none`, `user: "1000:1000"`, `cap_drop: [ALL]`, `no-new-privileges:true`, `read_only: true`, `tmpfs: [/tmp:rw,noexec,nosuid,size=1g]`, `mem_limit: 4g`, `cpus: "3.0"`, `pids_limit: 200`, `NVIDIA_DRIVER_CAPABILITIES: "compute,graphics,utility,video"` (headless EGL).
  - Pure CLI subprocess (`blender --background ... --python compile_scene.py`) — zero GPL linkage into V&I Python; user owns 100% of `ORIGINAL` rendered outputs.
- **Parametric 3D Stage & Choreography DSL (Zero LLM Coordinate Hallucination):**
  - Pre-authored `.blend` studio stages: **`zack_clinical.blend`** (cyclorama + 3-point/rim studio lighting + SSS shader + cutaway plane), **`fern_mystery.blend`** (volumetric atmospheric shadows + reflective dark floor + stylized mannequin), **`tech_macro.blend`** (shallow DoF turntable + emissive circuit rig).
  - Curated offline CC0 3D library (`data/assets-3d/`, strictly **Quaternius CC0**, **Kenney CC0**, **Poly Haven CC0**, and pre-cleared offline **Mixamo** character rigs with pre-measured bounding boxes).
  - SLM outputs validated `Scene3DChoreography` JSON (asset IDs + animation primitives + camera rail macros); deterministic Python compiles it → renders **1 fast preview keyframe/beat** → **`gemma4:e4b` Vision verifies framing/lighting** (max 2 auto-adjustments) → commits full 1080p render!

### `U35` — Multi-Engine Zero-Slideshow Visual Studio (2.5D Depth-Mesh + Vector Rigs + Selective Local I2V)
- **Zero-Slideshow Rule:** Hard compiler/QA check rejecting any beat composed solely of text on a solid/gradient card. Every beat binds a real visual engine:
  1. **`blender_3d_shot`** (`U34`) for 3D objects, anatomy/mechanics cutaways, and Fern-style mystery dioramas.
  2. **`depth_25d_orbit`** (Real 3D Volumetric Parallax): Generate consistent 1024px keyframes with **`Z-Image-Turbo` Q4 (Apache 2.0, ~12s/img)** or **`FLUX.2 [klein] 4B` (Apache 2.0)** anchored via **non-FaceID `IP-Adapter` / `ControlNet` + Character Turnaround Sheets** → compute depth with **`Depth Anything V2 Small` (Apache 2.0)** + foreground cutout via **`u2net`** → animate true 3D vertex-displaced camera orbits (`<= 12°–14°` cap) inside `vi-renderer` (Three.js / WebGL).
  3. **`rive_vector_rig`** (Kurzgesagt-Class 2D): Offline MIT **Rive/Lottie** character & infographic state machines driven by word timestamps at 60fps CPU (`0 VRAM`).
  4. **`local_i2v_hero`** (Optional / External-SSD Tier): **`Wan 2.2 TI2V-5B` Q4_K_M (Apache 2.0)** via ComfyUI `WanVideoBlockSwap` + LightX2V reserved strictly for **1–2 atmospheric/motion hero shots** (~5–12 min each, requiring `vi-comfyui` `mem_limit: 8g`).

### `U36` — Cinema Music & Action-Synced Micro-Foley Bus (Kill 110 Hz Sine Wave)
- **Bespoke Claim-Free Score:** **`ACE-Step 1.5` Turbo INT8 (MIT License)** running inside `vi-voice` (~3.6 GB VRAM, 30–60s/track on RTX 3060, zero YouTube Content ID claims), with curated **`FreePD` (CC0)** offline fallback during GPU blackout windows.
- **Offline Studio Foley Pack (`data/sfx-pack/`):** ~150–300 SHA-256-indexed **CC0** WAV sound effects (Kenney CC0 + Openverse `cc0,pdm` — zero live Freesound API calls, avoiding commercial API ToS violations) tagged by action (`hook_riser`, `whoosh_fast`, `impact_sub`, `ui_pop`, `heartbeat_thud`, `visceral_squish`, `clock_tick`, `paper_rustle`).
- **Cinema Mastering:** FFmpeg places every SFX at its exact word millisecond timestamp (`adelay`), applies `-14 dB` sidechain ducking under speech, inserts a **0.35–0.50s music silence dropout right before the twist/payoff**, and masters to EBU R128 **`-14 LUFS`** (`-1.2 dBTP`).

### `U37` — Dual-Mode Creator UI, Storyboard Preview & External SSD Tier
- **Create Wizard (`/create`) Enhancements:**
  - Step 2 adds a plain-English **Visual Studio Style** selector (*Auto-Mix Studio*, *3D Explainer — Zack D. Style*, *Moody Mystery — Fern/LEMMiNO*, *Animated Visuals — Kurzgesagt*, *Cinematic Thriller*) and **Production Mode** (*Short / Reel 35–58s · ~25 min* vs *Mini-Film 2–5 min · ~60 min*).
  - Step 4 offers both **Mode A — Quick Storyboard & Voice Preview (~2 min)** (shows rendered keyframes, real voice audio player, and the **Viral Quality Score 0–100** breakdown before clicking *"Render Full 30-Min Cinema Cut"*) and **Mode B — Full Autopilot Cinema** (hands-off render with live checkpoint progress and `VSEC-40` blackout auto-resume).
- **External SSD Model Tier:** Support configurable `VI_MODELS_HOST_DIR` & `VI_ASSETS_3D_HOST_DIR` in `.env` so plugging an external SSD into `jarvis` expands capacity cleanly beyond the internal NVMe (~33 GB usable budget) without changing `compose.yaml` security mounts.

### `U38` — Expanded `VSEC-39` Commercial License Hardening
Add newly audited non-commercial traps to [`src/vi_automation/compliance/licenses.py`](src/vi_automation/compliance/licenses.py):
- **Hard-block models:** `flux-2-klein-9b` / `flux2-klein-9b` (FLUX Non-Commercial License — unlike `flux-2-klein-4b` Apache 2.0), `cogvideox-5b`, `skyreels-v2`, `qwen-image-2-1` (research caveats).
- **Hard-block APIs:** `freesound-api` / `freesound-org-apiv2` (commercial API ToS restriction — only offline pre-vetted `CC0` WAV bundles permitted).
- **Shorts Content-ID Guard:** Reject Content-ID-registered `CC-BY` music (e.g., Incompetech) on Shorts `> 58s`, requiring `MIT` (`ACE-Step 1.5`) or `CC0` (`FreePD`).

---

## 4. 30-Minute Sequential RTX 3060 Execution & Storage Budget (`jarvis`)

Every GPU stage runs **strictly sequentially** under `/run/gpu-arbiter/gpu.lock` (`flock`), honors `VSEC-40` blackout windows (`01:00–05:00` & `06:20–06:45 IST`), evicts VRAM immediately after completion (`keep_alive: 0` / `/free`), and checkpoints to PostgreSQL.

| Stage | Engine & Container | Peak VRAM | Est. Wall Time (45–58s Short) |
|---|---|---|---|
| **1. Writers' Room + Viral Critic** | `vi-worker` → Ollama (`qwen3.5:9b` → `gemma4:e4b`) | `<= 5.4 GB` | **6–9 min** |
| **2. Expressive Voice + Alignment** | `vi-voice` (Python 3.12: `Chatterbox` / `Qwen3-TTS 0.6B` / `Kokoro` + `faster-whisper`) | `<= 4.2 GB` (or `0 GB` Kokoro) | **1.5–2.5 min** |
| **3A. 3D Scene Animation** | `vi-blender` (`network_mode: none`, Blender 4.2 EEVEE Next + VLM 1-sample check) | `<= 2.8 GB` | **8–16 min** |
| **3B. 2.5D Illustrated / Optional I2V** | `vi-comfyui` (`Z-Image-Turbo` Q4 + `Depth V2 Small` + `u2net`; optional `Wan 2.2 5B`) | `<= 4.8 GB` | **3–10 min** |
| **4. Music & Action-Synced Foley** | `vi-voice` (`ACE-Step 1.5` Turbo INT8 + CC0 Foley Pack + sidechain/silence mix) | `<= 3.6 GB` | **1.5–2 min** |
| **5. 60fps Assembly & Vision QA** | `vi-renderer` (`network_mode: none`, Three.js 2.5D + Rive + FFmpeg LUT/grain) + `gemma4:e4b` QA | `<= 5.2 GB` | **4–6 min** |
| **TOTAL (100% Free Local `$0`)** | **Zero Slide Templates · Cinema Studio Short** | **`<= 5.4 GB` peak** | **~24–42 min** |

### Storage Tiers on `jarvis`

| Tier | Storage Footprint | Included Studio Models & Asset Packs |
|---|---|---|
| **Tier A — Internal NVMe (Default, fits right now inside ~33 GB usable budget)** | **~22–25 GB** (keeps `>= 25 GB` `G1` safety floor untouched; prune unused `4b`/`e2b` after promoting `9b`/`e4b`) | `qwen3.5:9b` (5.5 GB), `gemma4:e4b` (5.3 GB), `bge-m3` (1.2 GB), `Kokoro-82M` (0.35 GB), `Chatterbox Turbo` (1.5 GB), `faster-whisper-small.en` (0.49 GB), `Depth V2 Small` (0.10 GB), `Z-Image-Turbo Q4` (4.2 GB), `ACE-Step 1.5 Turbo` (3.0 GB), CC0 Foley Pack (0.1 GB), CC0 3D Starter Kit (1.5 GB) |
| **Tier B — External SSD Mounted (`VI_MODELS_HOST_DIR`)** | **+15–30 GB** | Adds `Wan 2.2 TI2V-5B Q4` + `UmT5 Q4` (~7 GB), `Qwen3-TTS 0.6B/1.7B` (~3 GB), `FLUX.2 [klein] 4B` (~4 GB), expanded Quaternius/Poly Haven/Mixamo 3D libraries (~10 GB) |

---

## 5. Phased Implementation Roadmap & GitHub Branching Workflow

### GitHub Branching Discipline (Enforced Going Forward)
- **`main`** — Protected, live-verified production branch (synced to GitHub `origin/main` only after all tests + live `jarvis` verification pass).
- **`develop`** — Integration branch receiving completed, verified phase branches (`origin/develop`).
- **Short-lived feature/phase branches** — Branched off `develop`, merged cleanly back into `develop` after `make lint test security` + Playwright verification:
  - `phase/12a-voice-audio-licenses` (`U32`, `U36`, `U38`)
  - `phase/12b-writers-room-critic` (`U33`)
  - `phase/12c-blender-and-25d-engines` (`U34`, `U35`)
  - `phase/12d-studio-ui-and-30min-e2e` (`U37` + live 30-min cinema Short verification on `jarvis`)

### Phase Acceptance Gates (`make gate-12`)

| Phase | Scope | Verification Criteria |
|---|---|---|
| **12A** | Python 3.12 `Dockerfile.voice` (`U32`), `ACE-Step 1.5` + CC0 Foley Bus (`U36`), `VSEC-39` license denylist updates (`U38`) | Real human voice WAV (zero `espeak-ng`) + word timestamps + real music + action-synced SFX rendered cleanly on `jarvis`; `make lint test security` exit 0. |
| **12B** | `qwen3.5:9b` + `gemma4:e4b` Ollama provisioning + 5-Pass Writers' Room + Viral Studio Critic 0–100 (`U33`) | Critic blocks low-scoring / slide-card scripts and auto-rewrites to `>= 82/100` with 15–22 causal visual beats; peak VRAM `<= 5.4 GB`, `keep_alive: 0` verified. |
| **12C** | Hardened `vi-blender` (`network_mode: none`, EEVEE Next + CC0 3D kits + JSON Choreography DSL, `U34`) + Three.js 2.5D Depth-Mesh Orbit + `Z-Image-Turbo` / Rive (`U35`) | Live 1080p 3D & 2.5D animated shots render cleanly on `jarvis` inside `network_mode: none` with VLM 1-sample framing verification and zero text-card slides. |
| **12D** | Dual-Mode UI (Mode A ~2-min Storyboard+Voice Preview + Critic Score & Mode B Full Autopilot Cinema, Style Selector, External SSD support, `U37`) + Live Cinema Render & Playwright E2E | One complete 45–58s studio-grade Short rendered end-to-end on `jarvis` (~20–40 min), playing smoothly via HTTP `206` in `/review`, Playwright E2E green, `35/35` containers (`14` V&I + `21` TechRadar) healthy, merged `phase/12*` → `develop` → `main` on GitHub. |
