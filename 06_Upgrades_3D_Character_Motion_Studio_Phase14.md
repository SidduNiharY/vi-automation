# 06 — Full-Motion 3D Character & Scene Studio (`@zackdfilms` & `@HisYTStory` Engine — Phase 14)

**As of 2027-01-01.** Upgrades V&I Automation from a static AI-plate + Ken Burns pipeline into a **true end-to-end full-motion 3D CGI storytelling studio** running at **\$0/video** on your **ASUS TUF A15 (`jarvis`, RTX 3060 Laptop 6 GB VRAM, 16 GB RAM, Ubuntu 24.04)** — matching the visual craft, character consistency, lip-synced acting, multi-angle camera coverage, and clean caption grammar of **`@zackdfilms`** and **`@HisYTStory`**, while preserving all security, isolation, coexistence, and commercial-license invariants (`VSEC-01`–`VSEC-40`).

> **Primary-Source Research Backing:** [docs/research/2027-01-01-3d-character-motion-shorts-pipeline.md](docs/research/2027-01-01-3d-character-motion-shorts-pipeline.md)

---

## 1. Problem Statement & Target Visual Bar

### 1.1 Reference Benchmark Breakdown
Observed directly from two target YouTube Shorts:
1. **`How To Extend New Year's Eve`** (`@zackdfilms`, 1:04 — **3D Explainer Mode**):
   - Full-motion 3D CGI across every second (zero still images): a red 3D jet flying across a 3D map past a glowing `"Buffalo"` pin → macro close-up of a ticking 3D cabin clock (`11:59`) with subtle diegetic `"ZACK D FILMS"` dial branding → rigged 3D runner striding on a moving green treadmill (`12.00` counter) inside an airplane cabin and throwing both arms up in celebration.
2. **`An Entire Day Of Surprises`** (`@HisYTStory`, 1:54 — **3D Character Story Mode**):
   - Full-motion 3D CGI character storytelling: two consistent stylized 3D human characters in matching pajamas inside a furnished 3D living room (warm lighting, Christmas tree, sofa) → tumbling 3D wrapped gift boxes → expressive lip-synced dialogue close-ups → over-the-shoulder couch shot physically handing a gift box from one character's hands to the other, with subtle `"His"` knit branding on the sweater.

### 1.2 Exact Gaps Solved in Phase 14

| Gap in Phase 13 | Phase 14 Upgrade |
|---|---|
| Static `Z-Image-Turbo` PNG frames + 2D Ken Burns zoom/pan | **100% continuous 3D CGI motion** rendered natively at `1080×1920` via **Blender 4.5 LTS GPU (`BLENDER_EEVEE_NEXT`)** over headless NVIDIA EGL |
| Ubuntu `apt` Blender 4.0.2 stripped CUDA/OptiX/OIDN → slow CPU fallback (~20s/frame) | Official pinned **Blender 4.5 LTS** Linux `.tar.xz` (`~0.5–3.0s/frame` on RTX 3060 GPU; fail-fast startup probe rejects CPU `llvmpipe`) |
| Only 8 simple geometric props; zero human actors, zero furnished rooms, zero lip-sync | **MPFB2 (CC0)** rigged 3D human cast (`52 ARKit + viseme shape keys`), **Quaternius UAL 1 & 2 (CC0)** + optional private **Mixamo** NLA motion blending, **Rhubarb Lip Sync `v1.14.0` (MIT)**, and **6 named-anchor furnished 3D sets** |
| Repetitive single-angle framing (e.g., same turbine face across 12 beats) | **Audio-first Ollama Structured Outputs (`EpisodeBlockingDSL`)** with **FilmAgent discrete named anchors** + deterministic **180°-rule & no-repeat-angle validator** across 11 atomic camera shot types |
| Mid-frame yellow karaoke captions + leaked prompt text on AI images | Exact **`@zackdfilms` / `@HisYTStory` solid white bold outlined captions** (`Montserrat ExtraBold` / `Rubik Bold`, SIL OFL 1.1, 1–3 words/beat, locked at universal safe zone `MarginL=192, MarginR=192, MarginV=680`) |

---

## 2. End-to-End Phase 14 Pipeline Architecture

```mermaid
flowchart LR
    A["1. Conversational Script<br/>qwen3.5:9b / 4b<br/>140-160 WPM · 7-14 words/beat"] --> B["2. Audio-First Lock<br/>Kokoro-82M / CosyVoice3<br/>+ faster-whisper word timings<br/>+ Rhubarb v1.14.0 visemes"]
    B --> C["3. Stage Director DSL<br/>Ollama Structured Outputs<br/>EpisodeBlockingDSL JSON<br/>(Named Anchors · Zero XYZ)"]
    C --> D["4. Cinematography Validator<br/>180-deg Rule · No Repeat Angle<br/>9:16 Safe-Box Face Framing"]
    D --> E["5. Blender 4.5 LTS GPU<br/>vi-blender (network_mode: none)<br/>EEVEE Next via NVIDIA EGL<br/>MPFB2 Cast · NLA · Rhubarb · Props"]
    E --> F["6. Master & Clean Captions<br/>vi-renderer (network_mode: none)<br/>Foley +33ms · libass OFL Fonts<br/>1080x1920 30/60fps H.264"]
```

### Why Audio-First Changes Everything
Instead of guessing durations before speech exists, Phase 14 locks audio **first**:
1. Generate clean conversational multi-speaker narration/dialogue (`140–160 WPM`, zero greetings/outros, 85–160 words for 40–60s Shorts; 210–235 words for 90s character stories).
2. Synthesize per-speaker WAV slices (`Kokoro-82M` ONNX / `CosyVoice3`), extract exact word timestamps via offline **`faster-whisper`** (`MIT`), and run **`rhubarb -f json --extendedShapes GHX`** (`MIT`, CPU-only, offline) on every speaking beat to produce exact Preston Blair viseme cues (`A–H, X`).
3. Segment the audio into locked **2.0–3.5s spoken beats**, then ask `qwen3.5:9b` / `qwen3.5:4b` via **Ollama Structured Outputs** (`format=EpisodeBlockingDSL.model_json_schema()`) to stage every beat using strictly validated enums (`set_id`, `position_anchor`, `camera_shot_type`, `action_clip`, `props`, `diegetic_brand_text`).
4. Run our deterministic **Cinematography Validator** (blocks consecutive identical `(camera_shot_type, focus_target)`, alternates `ots_left` ↔ `ots_right` / `close_up_face` across dialogue turns, enforces face framing inside `y ∈ [288, 1050]`).
5. Unload Ollama VRAM (`keep_alive: 0`, `VSEC-40`), compile the entire multi-shot scene deterministically in **`vi-blender` (`Blender 4.5 LTS`, `BLENDER_EEVEE_NEXT`, NVIDIA EGL, `network_mode: none`)**, and master final audio + solid white outlined captions in **`vi-renderer` (`network_mode: none`)**.

---

## 3. Core Subsystems & Technical Specifications

### 3.1 `vi-blender` Container Upgrade: Official Blender 4.5 LTS GPU + Rhubarb `v1.14.0`
- **Blender Binary:** Pin official **`blender-4.5.x-linux-x64.tar.xz`** from `https://download.blender.org/release/Blender4.5/` (LTS supported through **July 14, 2027**) with SHA-256 verification in `infra/docker/Dockerfile.blender` (replaces Ubuntu `apt` Blender 4.0.2).
- **Rhubarb Lip Sync Binary:** Pin official **`rhubarb-lip-sync-1.14.0-Linux.zip`** (`MIT`) with SHA-256 verification inside `vi-voice` or `vi-blender` (`rhubarb -f json --extendedShapes GHX -o cues.json <wav>`).
- **Headless NVIDIA EGL (Zero X11 / Zero `Xvfb`):**
  - Runtime packages: `libglvnd0`, `libgl1`, `libegl1`, `libgles2`, `libxi6`, `libxxf86vm1`, `libxcursor1`, `libxfixes3`, `libxrender1` (never install `xvfb` — `Xvfb` forces Mesa CPU `llvmpipe`!).
  - Mandatory `compose.jarvis.yaml` environment for `vi-blender`:
    ```yaml
    NVIDIA_VISIBLE_DEVICES: "all"
    NVIDIA_DRIVER_CAPABILITIES: "compute,utility,graphics,video"
    DISPLAY: ""
    EGL_PLATFORM: "surfaceless"
    __EGL_VENDOR_LIBRARY_DIRS: "/usr/share/glvnd/egl_vendor.d"
    ```
  - **Engine Selection & Backend:**
    - Use version-safe check for **`BLENDER_EEVEE_NEXT`** (Blender 4.2–4.5 LTS) with **`--gpu-backend opengl`** (avoids Vulkan's stricter 6 GB VRAM allocation ceiling).
    - Reserve **Cycles OptiX + OIDN** (`-- --cycles-device OPTIX`) strictly for high-craft thumbnails or optional <3s hero cutaway stills.
  - **Fail-Fast GPU Startup Probe:** On startup, `vi-blender` verifies `gpu.platform.renderer_get()` contains `NVIDIA` (logs/errors immediately if software `llvmpipe` is detected).

### 3.2 Commercial-Safe Rigged 3D Human Cast (`MPFB2`, CC0 1.0)
- **Character Generator:** Bundle **MPFB2** (`makehumancommunity/mpfb2` — addon GPL-3.0, **all meshes, rigs, hair, outfits, textures, and shape keys are CC0 1.0 Universal**; zero attribution, 100% commercial monetization safe).
- **Pre-Built Reusable Cast Library (`data/assets-3d/characters/`):**
  - `stylized_male_a.blend` — recurring male host / narrator (swappable outfits: `casual_hoodie`, `sport_runner`, `smart_shirt`, `lab_coat`, `holiday_sweater`, `suit_dark`).
  - `stylized_female_a.blend` — recurring female co-star (`Clara`-style story partner, swappable outfits).
  - `stylized_male_b.blend` — secondary male actor for 2-to-3 person stories/skits.
  - `explainer_mannequin.blend` — clean neutral stylized anatomy/explainer figure for `@zackdfilms` science/what-if demos.
- **Standardized Rig & Facial Contract (Every Character `.blend`):**
  - Native **Mixamo-compatible CC0 skeleton** (1:1 bone mapping for zero-drift animation loading) + hand socket empties (`hand_R_socket`, `hand_L_socket`) for physical prop attachment.
  - **52 ARKit blendshapes** (`faceunits01`) + **viseme shape keys** (`visemes01`) + procedural eye-blink & eyebrow emotion drivers (`neutral`, `curious`, `happy`, `worried`, `shocked`, `determined`).
  - **Diegetic Brand UV Slot** (optional subtle channel logo/monogram baked onto chest knit / prop dial, e.g. `"V&I"`).

### 3.3 Deterministic Body Motion (NLA Blending) & Automated Facial Lip-Sync
- **Body Motion Library (`data/assets-3d/motions/`, 0 GB VRAM, Zero Foot-Sliding):**
  - **Bundled CC0 Baseline:** **Quaternius Universal Animation Library 1 & 2 (CC0 1.0)** — idle, walk, run, wave, jump, sit, interact.
  - **Optional Private Local Extension:** User's privately downloaded **Adobe Mixamo** core `.fbx` library (~40 clips: `run_treadmill`, `talk_gesture_calm`, `talk_emphatic`, `hand_over_object`, `receive_object`, `sit_couch_talk`, `react_shock`, `celebrate_arms_up`, `point_at_target`, `nod_agree`) stored in host directory `data/assets-3d/private-mixamo/` mounted `:ro` into `vi-blender` (**gitignored — NEVER committed or redistributed** per Adobe Mixamo license).
- **Programmatic `bpy` NLA Composer (`scripts/blender_nla_director.py`):**
  - Layers `LocomotionTrack` (body/legs) + `UpperBodyGestureTrack` (arms/gestures) using `strip.blend_type = 'MIX'`, `strip.use_auto_blend = True` (8–12 frame crossfades), and `strip.extrapolation = 'HOLD_FORWARD'`.
  - Walking paths follow deterministic Bezier splines (`FOLLOW_PATH`) matched to clip stride velocity.
  - Physical prop handoffs (`transfer_charA_to_charB`, e.g., passing a wrapped gift box) keyframe **`CHILD_OF` bone-socket influence swaps** cleanly at the midpoint contact frame.
- **Automated Lip-Sync Driver (`scripts/blender_lipsync_driver.py`):**
  - Reads Rhubarb `cues.json` (`A–H, X` visemes) → keyframes weighted MPFB2 viseme/ARKit shape keys at `round(cue["start"] * fps)` with 2-frame easing + subtle procedural eye blinks every 2.8–4.5s + head `TRACK_TO` gaze toward the speaking partner or camera.

### 3.4 Furnished 3D Named-Anchor Sets & Parametric Hero Props (`VSEC-39` Clean)
Every reusable set `.blend` (built from **Infinigen Indoors BSD-3-Clause** + **Poly Haven CC0** + **ambientCG CC0** + **Kenney CC0**) exports an anchor manifest JSON (`set_manifest.json`) listing discrete named empties (FilmAgent pattern — the LLM **never** outputs raw XYZ coordinates):

| `set_id` | Style Fit | Pre-Baked Named Anchors (`position_anchor`) | Built-in Lighting Presets |
|---|---|---|---|
| `set_living_room_warm` | `@HisYTStory` domestic stories | `sofa_left`, `sofa_right`, `coffee_table_center`, `tree_corner`, `doorway_entry`, `room_center` | `warm_indoor`, `night_suspense` |
| `set_airplane_cabin` | `@zackdfilms` travel / what-if | `aisle_front`, `aisle_mid`, `seat_window_left`, `wall_clock_mount`, `cabin_center` | `clean_studio`, `dramatic_rim` |
| `set_world_map_aerial` | `@zackdfilms` geography / travel | `globe_origin`, `flight_path_start`, `flight_path_end`, `pin_primary`, `pin_secondary` | `daylight_aerial`, `night_suspense` |
| `set_office_desk` | Tech / mystery / work stories | `chair_behind_desk`, `desk_front_guest`, `desk_surface_center`, `whiteboard_left` | `clean_studio`, `warm_indoor`, `night_suspense` |
| `set_street_sidewalk` | Outdoor skits / urban explainers | `sidewalk_left`, `sidewalk_right`, `crosswalk_center`, `bench_seat` | `daylight_aerial`, `dramatic_rim` |
| `set_studio_limbo` | Clinical explainers / cutaways | `stage_center`, `stage_left`, `stage_right`, `pedestal_macro` | `clean_studio`, `dramatic_rim` |

**Parametric Animatable Hero Props (`scripts/blender_prop_builders.py`, 0 VRAM, razor-sharp in macro close-ups):**
- `prop_world_map_pin` — glowing 3D pin with bounce-drop animation + crisp extruded city text label (e.g., `"Buffalo"`).
- `prop_jet_airliner` — glossy stylized 3D jet animated along a Bezier flight spline with banking roll + contrail ribbon.
- `prop_wall_clock` — brushed metal bezel + animated sweeping hour/minute hands + customizable **diegetic brand dial text** (e.g., `"V&I STUDIO"`).
- `prop_treadmill` — animated scrolling belt UV shader + glowing digital LED distance readout (e.g., `"12.00"`).
- `prop_gift_box` — patterned PBR wrapping paper + ribbon bow + hinged animated lid + `CHILD_OF` hand-socket transfer support.
- Plus all 8 existing Phase 13 multi-part cutaway `.glb` assemblies (`jet_engine`, `heart_assembly`, `gpu_cluster`, `vault_sandbox`, `radar_bunker`, `rocket_vehicle`, `clock_mechanism`, `brain_network`).

### 3.5 Audio-First Stage-Direction Schema (`EpisodeBlockingDSL`)
New pure Pydantic module `src/vi_automation/pipeline/stage_blocking.py` (enforced via **Ollama Structured Outputs** `format=EpisodeBlockingDSL.model_json_schema()`):
- **11 Atomic Camera Shot Types:** `wide_establishing`, `medium_two_shot`, `medium_single`, `ots_left`, `ots_right`, `close_up_face`, `low_angle_hero`, `high_angle_topdown`, `macro_prop`, `aerial_chase`, `cutaway_xray`.
- **7 Camera Motions:** `static`, `slow_push_in`, `slow_pull_out`, `dolly_track`, `orbit_15deg`, `snap_zoom_in`, `handheld_micro_shake`.
- **Deterministic Cinematography Validator (`validate_and_fix_blocking()`):**
  1. Never permits two consecutive shots with identical `(camera_shot_type, focus_target)`.
  2. Automatically enforces **180°-rule shot-reverse-shot** (`ots_right` ↔ `ots_left` / `close_up_face`) during 2-character dialogue exchanges.
  3. Validates every `set_id`, `position_anchor`, `rig`, `action_clip`, and `asset_type` against the live offline catalog (fail-safe remapping on unknown IDs so Blender never crashes).
  4. Computes vertical 9:16 FoV padding keeping hero faces/props strictly inside `y ∈ [288, 1050]`.

### 3.6 Exact `@zackdfilms` / `@HisYTStory` Captions (`libass` + SIL OFL 1.1)
- **Bundled Offline Fonts (`infra/docker/Dockerfile.renderer`, SIL OFL 1.1):**
  - **`Montserrat-ExtraBold.ttf`** (`@zackdfilms` clean explainer default)
  - **`Rubik-ExtraBold.ttf`** (`@HisYTStory` friendly character-story default)
- **Universal Zero-Collision 9:16 Safe Zone (`1080×1920`):**
  - Clears YouTube Shorts (`Top 288 / Bottom 672 / Left 48 / Right 192 px`) AND Instagram Reels (`Top 269 / Bottom 672 / Left 65 / Right 65 px`).
  - Symmetric `MarginL=192`, `MarginR=192` (`696 px` centered max line width) + `MarginV=680` (baseline at `y = 1240 px`, cleanly above YouTube's search pill and Instagram's caption bar).
- **Default `ShortsClean` ASS Preset** (selectable alongside existing `KaraokeGold` in `/create`):
  ```ini
  Style: ShortsClean,Montserrat ExtraBold,84,&H00FFFFFF,&H00FFFFFF,&H00000000,&H99000000,0,0,0,0,100,100,0,0,1,7.5,3,2,192,192,680,1
  ```
  - Chunks `faster-whisper` word timestamps into **1–3 word beats** (or strict 1-word rapid pop-ins for `@HisYTStory` mode), clamped so consecutive `Dialogue` events never overlap by even 1 centisecond.

---

## 4. Hardware, Disk & Commercial License Compliance (`VSEC-01`–`VSEC-40`)

### 4.1 Hardware & Disk Budget on `jarvis` (`46 GB` Free NVMe, RTX 3060 6 GB, 16 GB RAM)

| Component | Disk Size | Peak VRAM | Render Speed (`1080×1920`) |
|---|---|---|---|
| Official Blender 4.5 LTS portable `.tar.xz` + EGL libs | ~1.1 GB | ~1.2–3.5 GB (EEVEE Next) | **~0.5 – 3.0 s / frame** |
| Rhubarb Lip Sync `v1.14.0` (MIT) | ~25 MB | 0 GB (CPU) | < 3 s per 60s WAV |
| MPFB2 (CC0) + 4 Pre-Baked Rigged Characters | ~450 MB | Included above | Instant `.blend` link |
| 6 Named-Anchor Furnished Sets + CC0 Textures + UAL Motions | ~1.2–1.8 GB | Included above | Instant `.blend` append |
| OFL Fonts (`Montserrat`, `Rubik`) | ~2 MB | 0 GB | Instant `libass` burn |
| **Total Phase 14 Addition** | **~2.8 – 3.4 GB** | **Fits comfortably in 6 GB** | **~8 – 22 min per 60s full-3D Short** |

*(Leaves **> 42 GB free NVMe** on `jarvis`, staying safely above the `25 GB` hard stop in `disk_guard.py`!)*

### 4.2 `VSEC-39` Commercial Monetization Audit (Allow vs. Permanent Block)

| Status | Components | Reason |
|---|---|---|
| **APPROVED (`VSEC-39` PASS)** | **Blender 4.5 LTS** (GPL-3.0, outputs 100% creator-owned), **MPFB2** (CC0 1.0 assets/rigs/shape keys), **Rigify** (GPL-3.0), **Rhubarb Lip Sync `v1.14.0`** (MIT), **Quaternius UAL 1 & 2** (CC0), **Poly Haven / ambientCG / Kenney** (CC0), **Infinigen Indoors** (BSD-3-Clause), **Montserrat & Rubik** (SIL OFL 1.1), **Kokoro-82M / faster-whisper** (Apache-2.0 / MIT), **Mixamo private clips** (royalty-free commercial outputs, never committed/redistributed) | 100% clean global YouTube & Instagram monetization with zero royalties or geo-bans |
| **PERMANENTLY BLOCKED (`VSEC-39` FAIL)** | **InsightFace** (`buffalo_l` / `antelopev2` — NC, blocks `IP-Adapter-FaceID`, `LatentSync`, `Hallo 2/3`), **AMASS / SMPL / HumanML3D / MDM / MoMask / MotionGPT** (NC), **HY-Motion / HunyuanVideo / Hunyuan3D / FramePack / Kandinsky 5** (Tencent EU/UK/SK geo-ban), **NVlabs/nvdiffrast** (NVIDIA NC, blocks `TRELLIS` / `SPAR3D` locally), **FLUX.1-dev / UNO** (NC), **Sonic** (NC), **Ready Player Me** (shut down Jan 31, 2026) | Non-commercial licenses, territorial bans, or discontinued services — enforced in `scripts/check_licenses.py` |

### 4.3 Security & Coexistence Invariants Preserved
- **`VSEC-01` / `VSEC-02`:** Zero new published ports; UI remains private Tailscale-only (`https://jarvis.tail3f5210.ts.net:8443`).
- **`VSEC-06` / `VSEC-36`:** `vi-blender` and `vi-renderer` stay strictly `network_mode: none`; all headless Blender executions enforce `--background --factory-startup --disable-autoexec`.
- **`VSEC-16`:** Production `vi-blender` NEVER executes LLM-authored raw Python (`execute_blender_code` forbidden in production); only our deterministic JSON-DSL compiler reads `EpisodeBlockingDSL`.
- **`VSEC-28`:** `VI_ALLOW_CLOUD_AI=false` by default. Post-monetization, optional Tier-2 Hybrid mode can route 1–2 spectacle B-roll clips (**~\$0.50–\$1.50/Short**) to `gemini-omni-1.2-flash` (`~$0.10/s`), `wan2.6-r2v-flash` (`$0.043–$0.072/s`), or `Runway gen4_turbo` (`$0.05/s`).
- **`VSEC-40`:** Ollama explicitly unloaded (`keep_alive: 0`) before every Blender GPU render; TechRadarBrain blackout windows (`01:00–05:00` & `06:20–06:45 IST`) and `/run/gpu-arbiter/gpu.lock` strictly respected.

---

## 5. Studio UI Upgrades (`/create` & `/review`)

Keep `/create` simple and beginner-friendly (4 guided steps, zero clutter):
1. **Step 2 — Visual Production Mode Picker:**
   - **3D Explainer (`@zackdfilms` style):** 3D maps, props, ticking branded clocks, cutaway mechanisms, single explainer actor, `Montserrat ExtraBold` 1–3 word white outlined captions.
   - **3D Character Story (`@HisYTStory` style):** 2 consistent rigged 3D characters acting in furnished rooms with lip-sync, physical prop handoffs, shot-reverse-shot angles, `Rubik ExtraBold` 1–2 word white outlined captions.
   - *(Existing AI Cinema / Auto-Mix / Mystery modes remain available as optional styles.)*
2. **Step 2 — Cast, Set & Caption Quick Presets:**
   - Optional Cast preset (`Solo Host`, `Couple / Duo`, `Explainer Mannequin`), Starting Set (`Auto from Story`, `Living Room`, `Airplane Cabin`, `3D World Map`, `Office`, `Studio`), Caption Style (`Clean White Outlined` default vs `Karaoke Highlight`), and optional **Diegetic Watermark Text** (e.g., `"V&I"`, placed subtly on clocks/sweaters).
3. **Review Workbench (`/review`):**
   - Displays **Shot-by-Shot 3D Blocking Table** inside the Story Flow drawer (Set, Camera Angle, Active Character Action, Lip-Sync Active, Render Engine `EEVEE Next GPU`), plus one-click **Re-render Single Shot** if you want to tweak one angle without re-rendering the whole Short.

---

## 6. Phased Execution Plan & Verification Gates

### Phase 14A — Official Blender 4.5 LTS GPU (`EEVEE Next` EGL) + Rhubarb `v1.14.0` Runtime
- **Files:** `infra/docker/Dockerfile.blender`, `compose.jarvis.yaml`, `scripts/blender_worker.py`, `scripts/check_licenses.py`, `tests/security/test_compose_policy.py`
- **Deliverables:**
  - Install SHA-256-verified **Blender 4.5 LTS** `.tar.xz` + **Rhubarb Lip Sync `v1.14.0`** (MIT) + EGL/GLVND runtime libs inside `vi-blender` (`network_mode: none`, `user: 1000:1000`, `read_only: true`).
  - Add fail-fast GPU probe verifying `NVIDIA GeForce RTX 3060` over headless EGL (zero `llvmpipe`).
  - Add `VSEC-39` license blocklist assertions for `InsightFace`, `nvdiffrast`, `AMASS`, `SMPL`, `Hunyuan`, `FramePack`, `Ready Player Me`.
- **Verify Gate 14A:** Live `docker exec vi-blender-1` renders a 24-frame `1080×1920` `BLENDER_EEVEE_NEXT` test animation on RTX 3060 in **< 60 seconds** (`~0.5–2.5s/frame`) and runs `rhubarb -f json` on a real Kokoro WAV.

### Phase 14B — Rigged 3D Cast (`MPFB2`), NLA Motion Composer, Rhubarb Lip-Sync Driver & Named-Anchor Sets
- **Files:** `scripts/build_3d_cast_and_sets.py`, `scripts/blender_nla_director.py`, `scripts/blender_lipsync_driver.py`, `scripts/blender_prop_builders.py`, `scripts/blender_stage_compiler.py`, `tests/media/test_stage_compiler.py`
- **Deliverables:**
  - Generate/package 4 CC0 rigged 3D characters (`stylized_male_a`, `stylized_female_a`, `stylized_male_b`, `explainer_mannequin`) with Mixamo-compatible skeletons, hand sockets, and ARKit/viseme shape keys.
  - Package CC0 Quaternius UAL animations + `:ro` private Mixamo mount support + deterministic NLA strip blender + `CHILD_OF` gift-box handoff controller + Rhubarb viseme + eye-blink/emotion driver.
  - Build the 6 named-anchor `.blend` sets + `set_manifest.json` + parametric animated hero props (`globe_pin_jet`, `wall_clock` w/ diegetic brand logo, `treadmill` w/ digital counter, `gift_box`).
- **Verify Gate 14B:** Unit tests + live headless `vi-blender` smoke clips proving (1) animated lip-sync mouth movement, (2) running character on treadmill, and (3) two characters physically handing over a gift box in a furnished living room.

### Phase 14C — Audio-First `EpisodeBlockingDSL` Stage Director, Cinematography Validator & Clean White Captions
- **Files:** `src/vi_automation/pipeline/stage_blocking.py`, `src/vi_automation/pipeline/cinema_director.py`, `src/vi_automation/media/voice_worker.py`, `src/vi_automation/worker/pipeline_runner.py`, `packages/media-runner/src/cinema-scene-builder.mjs`, `infra/docker/Dockerfile.renderer`, `tests/pipeline/test_stage_blocking.py`
- **Deliverables:**
  - Pure Pydantic `EpisodeBlockingDSL` + Ollama Structured Outputs integration + deterministic **180°-rule / no-repeat-angle** cinematography validator.
  - Audio-first execution order in `pipeline_runner.py`: conversational script → Kokoro WAV + `faster-whisper` word timestamps + Rhubarb `cues.json` → locked 2–3.5s beats → SLM blocking → Blender 4.5 EEVEE Next full-motion shot renders → FFmpeg assembly.
  - Bundle `Montserrat-ExtraBold.ttf` & `Rubik-ExtraBold.ttf` (SIL OFL 1.1) in `vi-renderer`; implement `ShortsClean` solid white outlined ASS caption preset (`MarginL=192, MarginR=192, MarginV=680`, 1–3 word chunks, zero overlap).
- **Verify Gate 14C:** `make lint test security` 100% green (`import-linter` 5/5 KEPT, `pytest` 100%, `media-runner` 100%).

### Phase 14D — Studio UI Integration (`/create` & `/review`) + Live E2E Proof on `jarvis`
- **Files:** `src/vi_automation/api/app.py`, `apps/web/components/ConceptStudio.tsx`, `apps/web/components/ReviewWorkbench.tsx`, `apps/web/e2e/`
- **Deliverables:**
  - Add `3D Explainer (@zackdfilms)` and `3D Character Story (@HisYTStory)` presets, Cast/Set/Caption/Diegetic-Logo controls to `/create`, and Shot-by-Shot 3D Blocking view to `/review`.
  - Rebuild and deploy on `jarvis`; verify 36/36 containers healthy, `NetworkMode=none`, `VI_ALLOW_CLOUD_AI=false`, disk > 38 GB free, and full Playwright Desktop + Mobile E2E 100% green.
- **Live Acceptance Benchmark (Visual Inspection Required via `read_file`):**
  1. **Benchmark Short 1 (`@zackdfilms` Explainer Mode):** e.g., *"How To Extend New Year's Eve Across Time Zones"* — visually verify 3D Earth map + glowing city pin + flying red jet, ticking 3D clock with subtle diegetic logo, 3D character running on moving treadmill, varied camera angles, and clean white outlined captions above the bottom safe zone.
  2. **Benchmark Short 2 (`@HisYTStory` 2-Character Story Mode):** e.g., *"The Surprise Gift Contest That Went Too Far"* — visually verify two consistent rigged 3D characters in a furnished living room, animated lip-synced facial expressions, physical gift-box handoff, shot-reverse-shot OTS/close-up cuts, and clean 1–2 word white outlined captions.
