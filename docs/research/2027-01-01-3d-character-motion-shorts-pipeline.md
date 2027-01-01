# End-to-End 3D Character Motion Shorts Pipeline (`@zackdfilms` & `@HisYTStory` Grade)

**Date:** 2027-01-01  
**Target Hardware:** ASUS TUF A15 (`jarvis`: NVIDIA RTX 3060 Laptop 6 GB VRAM, AMD Ryzen 9 5900HX, 16 GB RAM, ~46 GB free NVMe, Ubuntu 24.04 Docker with `network_mode: none`) + MacBook Air M4 (16 GB unified memory)  
**Policy Constraints:** `VSEC-01`–`VSEC-40` (strict commercial YouTube/Instagram monetization via `VSEC-39`, `VI_ALLOW_CLOUD_AI=false` default via `VSEC-28`, `network_mode: none` renderers via `VSEC-36`, TechRadarBrain GPU coexistence via `VSEC-40`)

---

## 1. Executive Decision: Why Programmatic 3D CGI Beats Local 6 GB AI Video

Reference channels **`@zackdfilms`** (*How To Extend New Year's Eve*) and **`@HisYTStory`** (*An Entire Day Of Surprises*) share a single production DNA: **continuous full-motion 3D CGI** (zero static Ken Burns slides), **100% consistent rigged 3D characters**, **literal 1-to-1 physical acting of every spoken clause** (flying jets over labeled 3D maps, ticking branded clocks, runners on treadmills, two lip-synced characters passing a wrapped gift box in a furnished living room), **rapid multi-angle cuts (1.5–3.5s)**, and **clean 1–3 word bold white outlined captions** above the Shorts UI rail.

Cross-auditing primary sources across 3D CGI, local 6 GB generative video, and Tier-2 cloud APIs produces an unambiguous verdict:

| Criterion | **1. Local Blender 4.5 LTS GPU 3D Studio** *(Recommended Tier 1)* | **2. Local Open-Source I2V (`Wan2.2-TI2V-5B` Q4)** | **3. Cloud Tier-2 APIs (`gemini-omni-1.2-flash` / `Veo 3.1` / `Kling 4.0` / `Wan 2.6`)** |
|---|---|---|---|
| **Cost per 60s Short** | **\$0.00** | **\$0.00** | **\$2.58 – \$25.60** *(plus 1.3×–2× retries)* |
| **Disk Footprint (`46 GB` free)** | **~1.5 – 3.5 GB** (Blender 4.5 + MPFB2 + CC0 sets/clips + Rhubarb) | **~36 – 42 GB** *(exhausts NVMe headroom)* | **0 GB local** |
| **Render Time on RTX 3060 6 GB** | **~8 – 25 min** at native `1080×1920` (EEVEE Next via EGL) | **~2.0 – 3.8 hours** at `480×832` *(w/ retries)* | **~2 – 5 min** (cloud queue) |
| **Character Persistence (12+ Cuts)** | **100% exact** (identical mesh, rig, outfit, hair, room) | **Drifts mid-shot** on turns, hands, clothing | **75–90%** (strong multi-ref, minor drift) |
| **Physical Handoffs & Diegetic Text** | **100% exact** (`CHILD_OF` bone sockets, crisp clock/sweater logos) | **Breaks** (melting fingers, garbled text) | **Moderate** (clock text/handoffs need retries) |
| **Lip-Sync on Stylized 3D Faces** | **100% deterministic** (`Rhubarb v1.14.0` MIT → MPFB2 ARKit/visemes) | **Fragile** (`MuseTalk` mouth-only; `EchoMimicV3` borderline on 6 GB) | **Strong** (native audio-video or Lip-Sync API) |
| **`VSEC-39` Commercial Safety** | **100% Clean** (GPL outputs free, CC0 assets, MIT Rhubarb, OFL fonts) | **Minefield** (InsightFace NC, Hunyuan EU/UK/SK ban, LTX ARR cap) | **Commercial OK** (when `VI_ALLOW_CLOUD_AI=true`) |

**Recommended Architecture:**
- **Tier 1 (`$0/Short`, Default):** Upgrade `vi-blender` to **official Blender 4.5 LTS** running **EEVEE Next over headless NVIDIA EGL** + **MPFB2 (CC0) rigged 3D humans** + **Quaternius UAL (CC0) / private Mixamo NLA motion library** + **Rhubarb Lip Sync `v1.14.0` (MIT)** + **FilmAgent-style named-anchor `.blend` sets** + **Ollama Structured Outputs Stage-Direction DSL** + **OFL Montserrat/Rubik `libass` captions**.
- **Tier 2 (Optional Post-Monetization, `VI_ALLOW_CLOUD_AI=true`):** Keep 85–90% deterministic in Blender 3D and optionally route 1–2 spectacle/VFX hero shots (**~\$0.50–\$1.50/Short**) to **`gemini-omni-1.2-flash`** (`~$0.10/s`), **`wan2.6-r2v-flash`** (`$0.043–$0.072/s`), or **Runway `gen4_turbo`** (`$0.05/s`).

---

## 2. Headless GPU Blender 4.5 LTS Engine (`vi-blender` Upgrade)

### 2.1 Why Official Blender 4.5 LTS Replaces Ubuntu `apt` Blender 4.0.2
- **Release Lifecycle:** Blender 4.2 LTS reached EOL on July 16, 2026; **Blender 4.5 LTS** (released July 14, 2025) is officially supported until **July 14, 2027** ([blender.org/download/lts/](https://www.blender.org/download/lts/), [download.blender.org/release/Blender4.5/](https://download.blender.org/release/Blender4.5/)).
- **Why `apt` Blender 4.0.2 Failed on `jarvis`:** Debian/Ubuntu `universe` packaging strips proprietary NVIDIA CUDA/OptiX kernels and omits Intel OpenImageDenoise (OIDN), forcing silent fallback to **CPU-only Cycles** (~20s/frame at 1080×1920). Official `blender-4.5.x-linux-x64.tar.xz` tarballs ship precompiled **CUDA + OptiX kernels**, bundled Python, and **OIDN** out of the box—requiring only host driver injection from the NVIDIA Container Toolkit (`libcuda.so`, `libnvoptix.so`, EGL ICDs).
- **License Ownership:** Blender is GPL-3.0-or-later (Cycles is Apache-2.0); per Blender's official license FAQ, **all `.blend` scenes, frames, and rendered videos are 100% creator-owned with zero GPL contagion or royalties** ([blender.org/about/license/](https://www.blender.org/about/license/)).

### 2.2 Headless EEVEE Next via NVIDIA EGL (Zero X11 / Zero Xvfb)
- Blender 4.2–4.5 LTS natively initializes offscreen OpenGL contexts over **EGL** on headless Linux without an X server.
- **Never use `xvfb-run`:** `Xvfb` forces software Mesa **`llvmpipe` (CPU)**, eliminating GPU speedup and breaking EEVEE Next SSBO shaders.
- **Mandatory Container Configuration (`Dockerfile.blender` + `compose.jarvis.yaml`, compatible with `network_mode: none` & `user: 1000:1000`):**
  - Runtime libraries: `libglvnd0`, `libgl1`, `libegl1`, `libgles2`, `libxi6`, `libxxf86vm1`, `libxcursor1`, `libxfixes3`, `libxrender1`.
  - Mandatory environment variables (exposing `graphics` is required or EGL fails with `EGL_BAD_MATCH` / falls back to `llvmpipe`):
    ```env
    NVIDIA_VISIBLE_DEVICES=all
    NVIDIA_DRIVER_CAPABILITIES=compute,utility,graphics
    DISPLAY=
    EGL_PLATFORM=surfaceless
    __EGL_VENDOR_LIBRARY_DIRS=/usr/share/glvnd/egl_vendor.d
    ```
  - **Fail-Fast GPU Verification Probe:**
    ```bash
    blender -b --disable-autoexec --python-expr "import gpu; print(gpu.platform.renderer_get(), gpu.platform.vendor_get())"
    ```
    Must report `NVIDIA GeForce RTX 3060 Laptop GPU` / `NVIDIA Corporation`.

### 2.3 CLI Flags, Engine Enum Gotcha & RTX 3060 Benchmarks
- **Engine Identifier Compatibility:** Blender 4.2–4.5 LTS uses **`BLENDER_EEVEE_NEXT`** (`BLENDER_EEVEE` raises `TypeError` in 4.2–4.5, though Blender 5.0+ reverts to `BLENDER_EEVEE`). Always inspect `bpy.context.scene.render.bl_rna.properties["engine"].enum_items` dynamically.
- **Graphics Backend on 6 GB VRAM:** Keep **`--gpu-backend opengl`** (default in 4.5 LTS) rather than `--gpu-backend vulkan`, because OpenGL handles 6 GB VRAM paging more gracefully than Vulkan's strict explicit memory pools.
- **Exact Invocations:**
  - EEVEE Next: `blender -b --factory-startup --disable-autoexec scene.blend -E BLENDER_EEVEE_NEXT --gpu-backend opengl -o /out/frame_#### -a`
  - Cycles OptiX *(note `--cycles-device` MUST follow `--`)*: `blender -b --factory-startup --disable-autoexec scene.blend -E CYCLES -o /out/frame_#### -a -- --cycles-device OPTIX`

| Render Engine | RTX 3060 Laptop 6 GB (`1080×1920`) | 60s Short @ 24 fps (1,440 frames) | 60s Short @ 30 fps (1,800 frames) | Role |
|---|---|---|---|---|
| **EEVEE Next (EGL, OpenGL)** | **~0.5 – 3.0 s / frame** | **12 – 72 min** *(or ~6–15 min at 12–15 fps + RIFE/optical flow or crisp 24fps styled scenes)* | **15 – 90 min** | **Primary Full-Motion Episode Renderer** |
| **Cycles OptiX + OIDN** *(OpenData median ~2,200–2,470)* | **~10 – 30 s / frame** | 4 – 12 hours | 5 – 15 hours | Still thumbnails & <3s hero cutaway shots only |

*(MacBook Air M4 16 GB scores ~1,050–1,100 in Cycles Metal—~2.2× slower than RTX 3060 OptiX—but its 16 GB unified RAM is ideal for Mac-side interactive set authoring & look-dev.)*  
**Primary Sources:** [opendata.blender.org](https://opendata.blender.org/), [developer.blender.org/docs/handbook/release_process/release_cycle/](https://developer.blender.org/docs/handbook/release_process/release_cycle/).

---

## 3. Commercial-Safe Rigged 3D Characters, Motion & Automated Lip-Sync

### 3.1 Rigged 3D Human Actors (`VSEC-39` Audited)

| Asset / Tool | License | Commercial Monetization | Headless `bpy` | Verdict |
|---|---|---|---|---|
| **MPFB2** ([github.com/makehumancommunity/mpfb2](https://github.com/makehumancommunity/mpfb2)) | Addon: GPL-3.0; **Meshes, clothes, hair, rigs, expressions: CC0 1.0** | **YES** (public domain, zero attribution) | **YES** (`mpfb.services.*`) | **PRIMARY CHARACTER ENGINE.** Generates consistent stylized/realistic cast with native **Mixamo** or **Rigify** armatures + **52 ARKit blendshapes** (`faceunits01`) & **visemes** (`visemes01`/`visemes02`). |
| **Rigify** (Bundled in Blender) | GPL-3.0 (outputs free) | **YES** | **YES** (`bpy.ops.pose.rigify_generate()`) | **APPROVED** for full IK/FK control & facial rigs. |
| **Quaternius Universal Animation Library (UAL 1 & 2)** ([quaternius.com](https://quaternius.com/)) | **CC0 1.0 Universal** | **YES** | Offline `.glb`/`.fbx` | **APPROVED** (safe to cache & bundle freely). *(Note: newer Quaternius kits use **QAL**, which allows commercial videos but bans redistributing raw asset files—keep QAL packs in private mounted storage, not git.)* |
| **Adobe Mixamo** ([helpx.adobe.com/creative-cloud/faq/mixamo-faq.html](https://helpx.adobe.com/creative-cloud/faq/mixamo-faq.html)) | Free royalty-free commercial license for end videos (no attribution) | **YES** | **No public API** (manual browser download only) | **CONDITIONALLY APPROVED.** Manually download ~40–80 core clips (`idle`, `walk`, `run`, `sit`, `talk`, `hand_object`, `react_shock`, `celebrate`) into private `jarvis` volume mounted `:ro` into `vi-blender`. **Never commit raw `.fbx` files to git.** |
| **Ready Player Me** ([readyplayer.me](https://readyplayer.me/)) | Acquired by Netflix Dec 2025; **shut down Jan 31, 2026** | Dead | Dead | **REJECTED.** |

### 3.2 Automated Lip-Sync: Rhubarb Lip Sync `v1.14.0` (MIT, CPU-Only, Offline)
- **Primary Source:** [github.com/DanielSWolf/rhubarb-lip-sync](https://github.com/DanielSWolf/rhubarb-lip-sync) (`v1.14.0`, MIT License).
- **Offline CLI Command (runs inside `network_mode: none`):**
  ```bash
  rhubarb -f json --extendedShapes GHX -o cues.json dialogue.wav
  ```
- **Viseme Pipeline (`A–H, X` Preston Blair shapes):**
  - `A` (closed P/B/M), `B` (clenched K/S/T/EE), `C` (open EH/AE), `D` (wide AA/AH), `E` (rounded AO/ER), `F` (puckered OO/W), `G` (teeth-on-lip F/V), `H` (tongue-up L), `X` (relaxed silence).
  - A deterministic ~40-line `bpy` driver reads `cues.json`, drives MPFB2's CC0 `visemes01` / ARKit shape keys (`jawOpen`, `mouthClose`, `mouthFunnel`, `mouthPucker`, `mouthSmileLeft/Right`) at `round(start * fps)` with 2-frame smooth interpolation, and layers procedural eye blinks + eyebrow emotion presets (`curious`, `happy`, `worried`, `shocked`).

### 3.3 Automated Body Motion: Deterministic NLA Blending (Why Neural Text-to-Motion Is Rejected)
- **All academic text-to-motion models are `VSEC-39` blocked:** `AMASS` ([amass.is.tue.mpg.de](https://amass.is.tue.mpg.de/)) and `SMPL/SMPL-X` are **Strictly Non-Commercial**, tainting `HumanML3D`, `MDM` ([github.com/GuyTevet/motion-diffusion-model](https://github.com/GuyTevet/motion-diffusion-model)), `MoMask` ([github.com/EricGuo5513/momask](https://github.com/EricGuo5513/momask)), and `MotionGPT` ([github.com/OpenMotionLab/MotionGPT](https://github.com/OpenMotionLab/MotionGPT)). `HY-Motion-1.0` ([github.com/Tencent-Hunyuan/HY-Motion-1.0](https://github.com/Tencent-Hunyuan/HY-Motion-1.0)) requires 16–26 GB VRAM and carries Tencent's **EU/UK/South Korea ban**.
- **Winning Zero-VRAM Motion Composer:**
  1. Attach MPFB2's native **Mixamo-compatible CC0 rig** directly to every character (1:1 bone mapping with zero drift; or retarget onto Rigify FK controls via **Expy-Kit** GPL-3.0 [github.com/pKrime/Expy-Kit](https://github.com/pKrime/Expy-Kit) / **Rokoko** LGPL-3.0 [github.com/Rokoko/rokoko-studio-live-blender](https://github.com/Rokoko/rokoko-studio-live-blender)).
  2. Layer actions programmatically on `armature.animation_data.nla_tracks` (`LocomotionTrack` + `UpperBodyGestureTrack`) with `blend_type='MIX'`, `use_auto_blend=True` (10-frame crossfade), and `extrapolation='HOLD_FORWARD'`.
  3. Drive walking along Bezier splines (`FOLLOW_PATH`), eye/head focus via `TRACK_TO`, and physical object handoffs (e.g., passing a wrapped gift box) via keyframed **`CHILD_OF` bone-socket influence swaps** (`charA:hand_R` → `charB:hand_R`).

### 3.4 Furnished 3D Sets & Hero Props (Avoiding the `NVlabs/nvdiffrast` Trap)
- **Hidden `VSEC-39` Trap in Local 3D Prop AI:** `Microsoft TRELLIS / TRELLIS.2` (16–24 GB VRAM, [github.com/microsoft/TRELLIS](https://github.com/microsoft/TRELLIS)), `Hunyuan3D-2 / 2.1` (12–29 GB + EU/UK/SK ban, [github.com/Tencent-Hunyuan/Hunyuan3D-2](https://github.com/Tencent-Hunyuan/Hunyuan3D-2)), and `SPAR3D` (~7–10.5 GB + <\$1M Stability cap, [github.com/Stability-AI/stable-point-aware-3d](https://github.com/Stability-AI/stable-point-aware-3d)) all invoke **`NVlabs/nvdiffrast`** ([github.com/NVlabs/nvdiffrast](https://github.com/NVlabs/nvdiffrast)), which carries the **NVIDIA Non-Commercial Source Code License**. Only **`TripoSR`** (MIT, ~6 GB, vertex colors only, [github.com/VAST-AI-Research/TripoSR](https://github.com/VAST-AI-Research/TripoSR)) avoids `nvdiffrast`, and it cannot produce sharp movable close-up props.
- **Clean, Razor-Sharp Local Set & Prop Strategy:**
  1. **Pre-baked Reusable `.blend` Sets (CC0 / BSD-3-Clause):** Assemble core environments (`set_living_room_warm`, `set_airplane_cabin`, `set_world_map_aerial`, `set_office_desk`, `set_street_sidewalk`, `set_studio_limbo`) using **Infinigen Indoors** (BSD-3-Clause, [github.com/princeton-vl/infinigen](https://github.com/princeton-vl/infinigen), [arXiv:2406.11824](https://arxiv.org/abs/2406.11824)) + **Poly Haven** CC0 API ([api.polyhaven.com](https://api.polyhaven.com)) + **ambientCG** CC0 API ([docs.ambientcg.com](https://docs.ambientcg.com/)) + **Kenney** CC0 ([kenney.nl](https://kenney.nl/)).
  2. **Parametric `bpy` Animatable Hero Props:** Build procedural multi-part Python prop generators for recurring story motifs: 3D Earth globe + glowing city pins + Bezier-flying jet, ticking 3D wall clock with **diegetic channel logo texture**, opening wrapped gift box, scrolling-belt treadmill with live distance counter, and anatomical/mechanical cutaways.

---

## 4. Audio-First LLM → 3D Stage-Direction Compiler (`qwen3.5:4b` / `qwen3.5:9b`)

Research across **FilmAgent** ([arXiv:2501.12909](https://arxiv.org/abs/2501.12909)), **FilmFlow** ([arXiv:2610.30753](https://arxiv.org/abs/2610.30753)), **Holodeck** (Apache-2.0, [github.com/allenai/Holodeck](https://github.com/allenai/Holodeck)), and **BlenderGym** ([arXiv:2504.01786](https://arxiv.org/abs/2504.01786)) proves that small LLMs fail when asked to emit raw `(x, y, z)` coordinates or raw `bpy` code—and succeed reliably when constrained to **symbolic anchors + atomic camera primitives** via **Ollama Structured Outputs** ([ollama.com/blog/structured-outputs](https://ollama.com/blog/structured-outputs)).

*(Security note: Never expose `mcp-for-blender` `execute_blender_code` inside production `vi-blender`/`vi-renderer` — `VSEC-16` requires deterministic code writers. Restrict `mcp-for-blender` to Mac-side set prototyping only.)*

### 4.1 Pipeline Flow (Audio-First Timeline Lock)
1. **Conversational Story Script (`140–160 WPM`, 7–14 words/beat):** Simple 1st/2nd-person curiosity hook or character narrative (85–160 words for 40–60s Shorts; 210–235 words for 90s mini-stories; zero greetings/outros; every spoken clause visually actable).
2. **TTS + Alignment First:** Synthesize multi-speaker dialogue (`Kokoro-82M` ONNX / `CosyVoice3`) → align words via **`SYSTRAN/faster-whisper`** (MIT, `word_timestamps=True`, [github.com/SYSTRAN/faster-whisper](https://github.com/SYSTRAN/faster-whisper)) → run **`rhubarb -f json --extendedShapes GHX`** per speaking segment → segment exact 2.0–3.5s audio beats.
3. **Constrained JSON Blocking (`format=EpisodeBlockingDSL.model_json_schema()`):** Local `qwen3.5:9b` / `qwen3.5:4b` assigns per-beat enums (`set_id`, `position_anchor`, `camera_shot_type`, `camera_motion`, `characters[]`, `props[]`, `diegetic_brand_text`) — **zero floating-point XYZ coordinates**.
4. **Deterministic Cinematography Validator:**
   - Enforces **no back-to-back identical `(camera_shot_type, focus_target)`** (eliminates the single-angle repetition seen in our Phase 13 test!).
   - Alternates **`ots_left` ↔ `ots_right` / `close_up_face`** across speaking turns while preserving the 180° line of action.
   - Guarantees character faces/props frame inside `y ∈ [288, 1050]` so lower-middle-third captions never obscure faces.

### 4.2 Core Stage-Direction DSL Contract (`EpisodeBlockingDSL`)
```json
{
  "shot_id": "s04",
  "beat_id": 4,
  "start_s": 7.80,
  "end_s": 10.65,
  "set_id": "set_living_room_warm",
  "lighting_preset": "warm_indoor",
  "camera_shot_type": "ots_right",
  "camera_motion": "slow_push_in",
  "focus_target": "prop_gift_box",
  "transition_in": "hard_cut",
  "diegetic_brand_text": {
    "target_prop_id": "char_a_sweater",
    "text": "V&I",
    "style": "channel_logo_dial"
  },
  "characters": [
    {
      "id": "char_clara",
      "rig": "mpfb_female_a",
      "outfit": "reindeer_pajamas",
      "position_anchor": "sofa_right",
      "facing": "char_henry",
      "action_clip": "hand_over_object",
      "emotion": "happy",
      "speaks": true,
      "audio_track_ref": "beat_04_clara.wav"
    },
    {
      "id": "char_henry",
      "rig": "mpfb_male_a",
      "outfit": "reindeer_pajamas",
      "position_anchor": "sofa_left",
      "facing": "char_clara",
      "action_clip": "receive_object",
      "emotion": "shocked",
      "speaks": false,
      "audio_track_ref": null
    }
  ],
  "props": [
    {
      "id": "prop_gift_box",
      "asset_type": "gift_box",
      "attach_to": "char_clara:hand_R",
      "motion": "transfer_charA_to_charB"
    }
  ],
  "sfx_cue": "whoosh_fast"
}
```

---

## 5. Exact `@zackdfilms` / `@HisYTStory` Caption & Safe-Zone Spec

### 5.1 Universal 9:16 Safe Zones (`1080 × 1920`)
- **YouTube Shorts Universal Safe Zone** ([support.google.com/google-ads](https://support.google.com/google-ads)): Top `288 px` (15%), Bottom `672 px` (35% — channel info, title, search pill), Left `48 px`, Right `192 px` (Like/Comment/Share/Remix rail).
- **Instagram Reels Official Safe Zone** ([facebook.com/business](https://www.facebook.com/business)): Top `269 px` (14%), Bottom `672 px` (35%), Left `65 px`, Right `65 px` (right buttons ~140–192 px).
- **Zero-Collision Cross-Platform Rule:** Use symmetric `MarginL=192`, `MarginR=192` (`696 px` centered max line width) and `MarginV=680` (baseline at `y = 1240 px`, cleanly above YouTube's search pill and Instagram's caption overlay).

### 5.2 Verified SIL OFL 1.1 Fonts & `libass` Template
- **Fonts (`google/fonts`, SIL OFL 1.1, 100% commercial-safe):**
  - **Montserrat ExtraBold** ([OFL.txt](https://github.com/google/fonts/blob/main/ofl/montserrat/OFL.txt)) — closest match to `@zackdfilms`.
  - **Rubik Bold / ExtraBold** ([OFL.txt](https://github.com/google/fonts/blob/main/ofl/rubik/OFL.txt)) — closest match to `@HisYTStory`.
  - Alternatives: **Poppins ExtraBold** ([OFL.txt](https://github.com/google/fonts/blob/main/ofl/poppins/OFL.txt)), **Plus Jakarta Sans ExtraBold** ([OFL.txt](https://github.com/google/fonts/blob/main/ofl/plusjakartasans/OFL.txt)).
- **`libass` Clean White Outlined Style** ([github.com/libass/libass/wiki](https://github.com/libass/libass/wiki) — 1–3 word chunks, zero color-flash distraction, zero timestamp overlap):
  ```ini
  [Script Info]
  ScriptType: v4.00+
  PlayResX: 1080
  PlayResY: 1920
  ScaledBorderAndShadow: yes
  WrapStyle: 2

  [V4+ Styles]
  Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
  Style: ShortsClean,Montserrat ExtraBold,84,&H00FFFFFF,&H00FFFFFF,&H00000000,&H99000000,0,0,0,0,100,100,0,0,1,7.5,3,2,192,192,680,1
  ```

---

## 6. Local Open-Source AI Video Audit (Why It's Secondary, Not Primary, on 6 GB VRAM)

### 6.1 `VSEC-39` Disqualifications Discovered
- **InsightFace (`buffalo_l` / `antelopev2`) — Non-Commercial Research Only** ([github.com/deepinsight/insightface](https://github.com/deepinsight/insightface)): Permanently disqualifies `IP-Adapter-FaceID`, `LatentSync 1.5/1.6`, `Hallo 2`, and `Hallo 3`.
- **Tencent Hunyuan Community License — Explicit EU, UK & South Korea Exclusion** ([huggingface.co/tencent/HunyuanVideo/blob/main/LICENSE](https://huggingface.co/tencent/HunyuanVideo/blob/main/LICENSE)): Disqualifies `FramePack` (also requires 30–50 GB disk & 30–120 min/5s clip on 3060), `HunyuanVideo-1.5`, and **`Kandinsky 5.0 I2V-Lite`** (hidden HunyuanVideo VAE dependency!).
- **FLUX.1-dev NC Inheritance:** Disqualifies `bytedance/UNO` and `InstantX/FLUX.1-dev-IP-Adapter`. `Sonic` is explicitly Non-Commercial.
- **Custom Capped Licenses & VRAM Failures:** `LTX-Video 0.9.8` & `LTX-2` use Lightricks' Community License (<\$10M ARR), and `LTX-2` requires **24 GB VRAM** (`~20–22 GB` disk). `Wan2.2-I2V-A14B` (23.2 GB Q4) and `Wan2.2-S2V-14B` (24 GB VRAM) OOM on 6 GB VRAM + 16 GB RAM. `CogVideoX1.5` requires registration + 1M visits/mo cap.

### 6.2 Only Clean Apache-2.0 / MIT Local Generative Helpers That Fit 6 GB VRAM
- **Static Stylized Textures / Backdrops / Keyframes:** **`Tongyi-MAI/Z-Image-Turbo`** Q4 + **`Z-Image-Turbo-Fun-Controlnet-Union`** (Apache-2.0, ~7.5 GB, already deployed on `jarvis`!) or **`OmniGen2`** Q4 (Apache-2.0, 5.98 GB, [github.com/VectorSpaceLab/OmniGen2](https://github.com/VectorSpaceLab/OmniGen2)).
- **Optional Organic B-Roll I2V (Secondary Only):** **`Wan2.2-TI2V-5B`** Q4 (~8.5 GB w/ `umt5-xxl` + VAE, Apache-2.0, [huggingface.co/Wan-AI/Wan2.2-TI2V-5B](https://huggingface.co/Wan-AI/Wan2.2-TI2V-5B)) paired with **`lightx2v/Wan2.2-Lightning`** 4–8 step LoRA (Apache-2.0, ~3–6 min per 3–5s `480×832` clip). Do **not** use for primary 12-shot character stories (takes 2–4 hours/Short + loses character continuity).
- **Front-Facing Mouth-Only Lip-Sync (Fallback Only):** **`MuseTalk 1.5`** (MIT, 4–6 GB VRAM, 6.8 GB disk, zero InsightFace, [github.com/TMElyralab/MuseTalk](https://github.com/TMElyralab/MuseTalk)). `EchoMimicV3` (Apache-2.0) supports stylized 3D characters but targets 12 GB VRAM (borderline on 6 GB).

---

## 7. Cloud Tier-2 Video API Benchmark (`VI_ALLOW_CLOUD_AI=true`, Post-Monetization)

*(Google retired Gemini API `veo-3.1-*-preview` endpoints on Oct 22, 2026 in favor of `gemini-omni-1.2-flash` on Gemini API and Veo 3.1 GA on Vertex AI.)*

| Provider / Model | Primary Pricing URL | Multi-Char Ref Consistency | Native Audio / Lip-Sync | Rate (USD) | Est. Cost / 60s Short (12×5s) |
|---|---|---|---|---|---|
| **Google `gemini-omni-1.2-flash`** | [ai.google.dev/gemini-api/docs/pricing](https://ai.google.dev/gemini-api/docs/pricing) | Up to 6 ref images | **Yes** (48 kHz bundled) | `~$0.10/s` (720p) | **~\$6.05** |
| **Google Veo 3.1 Fast / Lite GA** (Vertex AI) | [cloud.google.com/vertex-ai/generative-ai/pricing](https://cloud.google.com/vertex-ai/generative-ai/pricing) | Asset ref images (Std/Fast) | **Yes** (optional) | Lite: `$0.03–$0.08/s` · Fast: `$0.10–$0.15/s` · Std: `$0.20–$0.40/s` | **\$1.80 – \$9.00** (Lite/Fast) · \$12–\$24 (Std) |
| **Alibaba `wan2.6-r2v-flash`** (Singapore) | [alibabacloud.com/help/en/model-studio](https://www.alibabacloud.com/help/en/model-studio) | Multi-char + voice lock | **Yes** (30 fps) | `$0.043/s` (720p) · `$0.072/s` (1080p) *(+ ref video billing)* | **\$2.58 – \$8.60** |
| **MiniMax `Hailuo-2.3-Fast` / `MiniMax-H3`** | [platform.minimax.io/docs](https://platform.minimax.io/docs) | H3 unified R2V (5 free refs) | H3 audio inputs | 2.3-Fast: `$0.19/6s` · H3: `$0.08/s` (768p) | **\$1.90 – \$4.80** |
| **Runway `gen4_turbo` / `act_two` / `gen4.5`** | [docs.dev.runwayml.com](https://docs.dev.runwayml.com) | `@character` refs; `act_two` face/body perf | Via `act_two` | `gen4_turbo`/`act_two`: `$0.05/s` · `gen4.5`: `$0.12/s` | **\$3.00 – \$7.20** |
| **Kling 3.0 Turbo / 4.0–4.5** | [app.klingai.com/global/dev](https://app.klingai.com/global/dev) | Omni Ref (up to 15 assets) | Native Audio + Lip-Sync API | 3.0 Turbo: `~$0.112/s` · 4.0/4.5: `~$0.14–$0.23/s` | **\$6.72 – \$13.80** |
| **ByteDance Seedance 2.6 Flash / 2.0 Mini** | [docs.byteplus.com](https://docs.byteplus.com) | Up to 10–30 refs + voice lock | **Yes** (joint A/V) | 2.6 Flash: `~$0.04–$0.102/s` · 2.0 Mini: `~$0.076/s` | **\$2.40 – \$6.12** |

---

## 8. Phased Implementation Blueprint (Phase 14: 3D Character Motion Studio)

1. **Phase 14A — Official Blender 4.5 LTS GPU + Rhubarb `v1.14.0` Container (`vi-blender`):**
   - Switch `infra/docker/Dockerfile.blender` from Ubuntu `apt` Blender 4.0.2 to pinned SHA-256 **Blender 4.5 LTS** Linux `.tar.xz` + **Rhubarb Lip Sync `v1.14.0`** (MIT) + EGL/GLVND runtime libs (`EGL_PLATFORM=surfaceless`, `NVIDIA_DRIVER_CAPABILITIES=compute,utility,graphics`, `network_mode: none` preserved).
   - Add startup GPU verification gate (reject `llvmpipe` fallback) + version-safe `BLENDER_EEVEE_NEXT` / `CYCLES OPTIX` selection.
   - Verify 1080×1920 EEVEE Next render speed (`~0.5–3s/frame`) live on `jarvis`.
2. **Phase 14B — Rigged 3D Cast, Furnished Sets, NLA Motion & Lip-Sync Compiler:**
   - Install **MPFB2** (CC0) + generate 2–4 reusable signature stylized rigged 3D characters (with Mixamo-compatible rigs + 52 ARKit/viseme shape keys + swappable outfits & diegetic brand texture slot).
   - Bundle **Quaternius UAL 1 & 2 (CC0)** actions + optional private local Mixamo clip volume mounted `:ro` + build 5 reusable named-anchor `.blend` sets (`set_living_room_warm`, `set_airplane_cabin`, `set_world_map_aerial`, `set_office_desk`, `set_studio_limbo`) and parametric animated props (`clock`, `gift_box`, `globe_pin_jet`, `treadmill`).
   - Implement deterministic `bpy` **NLA strip blender** (`MIX` + `HOLD_FORWARD`), **`CHILD_OF` handoff controller**, and **Rhubarb JSON → ARKit/viseme shape-key lip-sync + blink/emotion driver**.
3. **Phase 14C — Audio-First LLM Stage Director & `@zackdfilms`/`@HisYTStory` Captions:**
   - Upgrade `cinema_director.py` to audio-first beat locking + Ollama Structured Outputs emitting **`EpisodeBlockingDSL`** (named anchors + 11 atomic camera shot types + 180°-rule / no-repeat-angle validator).
   - Add **Montserrat ExtraBold** & **Rubik Bold** (SIL OFL 1.1) to `vi-renderer` and add `ShortsClean` solid white outlined `libass` preset (`MarginL=192, MarginR=192, MarginV=680`, 1–3 word chunks, zero karaoke flash).
4. **Phase 14D — End-to-End Live Verification on `jarvis`:**
   - Generate and visually inspect two full-motion 3D CGI Shorts directly from the UI:
     1. A **`@zackdfilms`-style 3D explainer** (3D Earth map + flying plane + glowing city pin + ticking branded clock + running 3D character on treadmill).
     2. A **`@HisYTStory`-style 2-character story** (two consistent rigged 3D humans talking with Rhubarb lip-sync + physical gift handoff inside a furnished 3D living room).
