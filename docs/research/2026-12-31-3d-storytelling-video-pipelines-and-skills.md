# Why Generated Explainer Videos Lack 3D Storytelling Objects — Primary-Source Skill Audit & Zack D. Films–Style 3D Pipeline Blueprint

**Date:** 2026-12-31  
**Scope:** Primary-source audit of every installed video, motion, and 3D skill/plugin in this Antigravity environment; technical breakdown of why generated explainer videos default to 2D motion graphics; architectural analysis of Zack D. Films–style story-driven 3D explainer pipelines; and hardware-grounded blueprints comparing cloud APIs against local execution on an **NVIDIA RTX 3060 Laptop GPU (6 GB VRAM)**.  
**Primary Sources:** Installed `SKILL.md` and reference files under `~/.gemini/config/plugins/` (audited verbatim), live `<mcp_servers>` tool schemas under `~/.gemini/antigravity/mcp/`, TechRadar Brain repository files (`AGENTS.md`, `compose.yaml`, `03_Local_Models_Research.md`, `apps/web/`), official framework/API documentation (Remotion, Three.js, Blender, Tripo3D, fal.ai), and peer-reviewed arXiv papers (cited inline and in §6).

---

## Executive Summary

1. **Having 3D and video plugins installed does NOT inject 3D objects into generated videos — for five concrete, verifiable reasons audited directly from your local `SKILL.md` files and live MCP state:**
   - **Four key 3D/video skills (`remotion`, `threejs`, `fal-3d`, `sora`) are 43-line OpenDesign catalogue stubs**, not runnable workflows. Their `SKILL.md` files explicitly state they only advertise upstream GitHub repos and ship **zero scripts, assets, or API clients**.
   - **Two real 3D execution MCP servers (`blender_blender` and `tripo`) are NOT connected** in the live `<mcp_servers>` session (`blender/SKILL.md` instructs the agent to stop immediately when `blender_blender` is absent; `tripo-3d/SKILL.md` requires OAuth connection to `https://openapi-mcp.tripo3d.ai/mcp` plus mandatory 2-stage human billing confirmation).
   - **Your working video skills default strictly to 2D HTML/CSS/SVG/GSAP.** `motion-design` explicitly defaults to 2D HTML + GSAP (`hyperframes-html`) and forbids defaulting to Blender/Remotion/paid providers; `video-hyperframes` outputs `<section class="frame">` 1920×1080 HTML slides; `design-motion` animates existing 2D UI screenshots with CSS `transform`/`opacity`/`clip-path`; `oil-motion` compiles pre-made videos/frames into interactive scroll runtimes.
   - **HyperFrames supports Three.js (`references/types/3d.md`, `hf-seek`), but its media engine (`media-use/SKILL.md`) has ZERO 3D mesh (`.glb`/`.gltf`) generation or resolution tools.** Even when 3D mode is requested, an agent writing `scene.js` without external `.glb` assets can only emit primitive geometric boxes/spheres/cylinders — never recognizable anatomical organs, mechanical engines, or physical story props.
   - **TechRadar Brain repo separation (`AGENTS.md` Rule 12 / `SEC-53`):** Installed Antigravity skills execute only inside the Antigravity coding-agent harness, never inside TechRadar Brain's Docker runtime (`compose.yaml` has 0 video/3D services; `apps/web` renders `SEC-28`-safe pure-SVG Mermaid diagrams with zero WebGL/video dependencies).
2. **A hidden trap in AI-to-3D explainers (The Hollow-Shell Problem):** Even after connecting Tripo3D or fal.ai 3D, a single text/image-to-3D `.glb` is a **hollow outer surface mesh** with no internal anatomy or mechanical guts. Slicing it open yields an empty shell or featureless solid cap. True Zack D. Films–style cross-sections require **multi-part assembly** (outer shell + internal components from segmented AI 3D meshes, CAD/Build123d, or asset libraries like BlenderKit/NIH 3D) sliced with animated **Blender Boolean `DIFFERENCE` modifiers** or **Three.js stencil-capped clipping planes**.
3. **Why pure AI Video Diffusion (`Kling AI`, `Sora`) cannot replace a 3D engine for technical/educational explainers:** Peer-reviewed benchmarks (**PhyGenBench** `arXiv:2410.05363`, **WorldSimBench** `arXiv:2410.18072`, **VBench-2.0** `arXiv:2503.21755`) show that 2D-trained video diffusion models hallucinate internal geometry, violate physical conservation/causality, drift across camera orbits, and garble callout labels. Use Kling AI / Sora for **organic establishing shots or human reactions**, and use **Blender or Three.js/Remotion** for **deterministic cutaways, physical mechanisms, and crisp labels**.
4. **RTX 3060 Laptop (6 GB VRAM) hardware reality:**
   - **Local 3D rendering works brilliantly:** **Blender EEVEE Next** and **Cycles with NVIDIA OptiX + OptiX AI denoiser** run natively on a 6 GB RTX 3060 (typical single-hero explainer scenes use 1–3 GB VRAM — unload Ollama first via `free_gpu()`).
   - **Local neural 3D mesh generation is severely VRAM-constrained:** **TripoSR** (`arXiv:2403.02151`, ~6 GB VRAM) fits but produces low-detail vertex-colored shells without PBR maps; **Hunyuan3D-2mini** (`arXiv:2501.12202`, ~6 GB VRAM) fits **geometry-only** while full **Hunyuan3D-Paint** requires **~16 GB VRAM**; **TRELLIS** (`arXiv:2412.01506`) requires **24 GB VRAM** natively (~16 GB quantized).
   - **Local video diffusion does NOT fit natively:** **Wan2.1-T2V-1.3B** requires ~8.19 GB VRAM at 480p; **LTX-Video** requires 12–16 GB (original 2B) to 32+ GB (LTX-2/2.5).
   - **Optimal split for your hardware:** Generate hero `.glb` props via **cloud 3D APIs** (Tripo3D or fal.ai Hunyuan3D/Trellis/Rodin at ~\$0.10–\$0.50/prop) or free curated libraries → run **local CPU Kokoro-82M TTS + WhisperX/faster-whisper word timestamps** → render **local deterministic 3D animation, cutaways, and lighting** in **Blender (OptiX/EEVEE)** or **Remotion (`@remotion/three`) / HyperFrames (`Three.js`)**.
5. **Combined Mode 1 + Mode 2 Blueprint on Your Mac + ASUS TUF (§6):**
   - **Mode 1 (\$0 extra LLM API spend):** Bridge your locally installed **`agy` CLI** (`/Users/siddumanju/.local/bin/agy`) to **Blender on TUF's RTX 3060** over Tailscale SSH (headless `bpy` or loopback `127.0.0.1:9876` MCP tunnel) for bespoke, flagship 3D animations and custom physics.
   - **Mode 2 (100% offline TUF automation without boring rigid templates):** Pair **`gemma4:12b-it-qat`** (Creative Director) + **`qwen3.5:4b`** (JSON Validator) with a **Composable Genre & 3D Motion Grammar** (5 genre direction packs + 20–25 parameterized 3D motion/simulation primitives) so every video gets topic-customized lighting, lenses, cutaways, and particle/mechanical motions with 0% `bpy` syntax crashes. Every bespoke primitive crafted in Mode 1 feeds straight back into Mode 2's library.

---

## Part 1 — Primary-Source Audit of Every Installed Skill & Plugin

### 1.1 Capability Matrix (Verified Verbatim Against Installed `SKILL.md` Files & Live MCP State)

| Skill / Plugin | Installed Primary-Source Path | Operating Layer | Runnable Today? | Exact Capability Boundary (From `SKILL.md` + References) | Why It Does NOT Auto-Inject 3D Objects Into Videos |
|---|---|---|---|---|---|
| **`motion-design`** | `~/.gemini/config/plugins/open-design/skills/motion-design/SKILL.md` (450 lines) | **2D HTML + GSAP + SVG/Canvas** (`hyperframes-html`) | Yes (via Open Design host) | Full motion craft playbook (beat maps, pacing, audio levels, reference replication). Explicitly declares HTML/SVG/Canvas + GSAP 3.14.2 as default film format (L173–179). | Explicitly forbids defaulting to Blender/AE/Remotion/paid tools (L166–170). Never calls any 3D mesh generator; draws 2D vector/DOM shapes unless user brings an existing 3D project. |
| **`hyperframes`** & **`hyperframes-cli`** | `~/.gemini/config/plugins/hyperframes/skills/hyperframes/SKILL.md` & `hyperframes-cli/SKILL.md` + `references/types/3d.md`, `runtimes.md`, `path-tracing.md` | **Deterministic HTML-to-MP4** (default 2D GSAP; opt-in Three.js / WebGPU / `three-gpu-pathtracer` via `hf-seek`) | Yes (Node 22.19+ & FFmpeg) | Seeks paused timeline frame-by-frame (`window.__timelines`, `hf-seek`). Supports Three.js raster and path-traced 3D (`--example path-traced-3d`; `types/3d.md` even recommends cutaways & camera dives). | Default loop builds 2D HTML/GSAP scenes; `3d.md` is only loaded when 3D is explicitly requested. Crucially, `media-use/SKILL.md` has **zero 3D `.glb` generation/search tools** — without external `.glb` props, Three.js code falls back to crude geometric primitives. |
| **`media-use`** (HyperFrames) | `~/.gemini/config/plugins/hyperframes/skills/media-use/SKILL.md` | **2D Media & Audio Resolver** | Partial (local Kokoro/Whisper free; HeyGen needs sign-in) | Resolves BGM, SFX, 2D images/icons, logos, voiceover (Kokoro local / HeyGen), avatars/video (HeyGen/LTX), transcripts (Parakeet/Whisper), 2D background cutouts, LUTs. | Table ("Where it comes from", L20–30) contains **no 3D asset type** (no `.glb`, `.gltf`, `.obj`, `.fbx`, or 3D search/generation backend). |
| **`video-hyperframes`** | `~/.gemini/config/plugins/open-design/skills/video-hyperframes/SKILL.md` (46 lines) | **2D HTML Slide Deck** | Yes (HTML template) | Outputs N sequential 1920×1080 `<section class="frame">` slides with `text-9xl` headlines, neon-on-dark theme, and 3-second JS fade autoplay. | Pure 2D typographic slideshow template. Zero 3D, zero camera motion, zero physics. |
| **`design-motion`** (gstack) | `~/.gemini/config/plugins/gstack/skills/design-motion/SKILL.md` + `sections/motion.md` | **2D UI Design Showcase Loop** (HTML/CSS/JS capture) | Yes (requires Playwright + FFmpeg) | Rebuilds an approved 2D UI screenshot/HTML/Figma mockup and animates a 12 s seamless loop via CSS `transform`, `opacity`, `filter`, `clip-path`. | Explicitly forbids inventing new objects (*"Only what the design has moves... The background never moves"*). Designed for SaaS UI cards/charts, never 3D explainer storytelling. |
| **`oil-motion`** | `~/.gemini/config/plugins/open-design/skills/oil-motion/SKILL.md` (210 lines) | **Interactive Web Video/Atlas Compiler** | Yes (local Python/FFmpeg scripts) | Compiles pre-existing videos or frame sequences into scroll/pointer/drag runtimes (`baked-video`, `chroma-video`, `alpha-atlas`) + `build/timeline.json`. | Explicitly removes upstream generation services (*"图片／视频生成交给宿主已有工具"*). Cannot create 3D geometry or render 3D scenes; only packages existing frames for web scrubbing. |
| **`remotion`** | `~/.gemini/config/plugins/open-design/skills/remotion/SKILL.md` (43 lines) | **Catalogue Stub Only** (advertises `remotion-dev/remotion`) | **Stub only** (no upstream bundle installed) | Verbatim: *"This catalogue entry advertises the skill in OpenDesign so the agent discovers it during planning. To run the full upstream workflow... install the upstream bundle."* | Ships zero `@remotion/three` templates, scripts, or render rules. Even upstream Remotion defaults to 2D React/HTML unless `@remotion/three` + `.glb` assets are explicitly engineered. |
| **`threejs`** | `~/.gemini/config/plugins/open-design/skills/threejs/SKILL.md` (43 lines) | **Catalogue Stub Only** (advertises `CloudAI-X/threejs-skills`) | **Stub only** | Same 43-line OpenDesign catalogue stub with zero bundled shaders, helpers, or workflows. | Does not install Three.js, load `.glb` props, or integrate with a video timeline unless explicitly scaffolded. |
| **`fal-3d`** (and `fal-generate`, `fal-kling-o3`) | `~/.gemini/config/plugins/open-design/skills/fal-3d/SKILL.md` (43 lines) | **Catalogue Stub Only** (advertises `fal-ai-community/skills`) | **Stub only** (no fal MCP or CLI bundled) | Same 43-line OpenDesign catalogue stub pointing to `github.com/fal-ai-community/skills`. | No `fal` MCP server exists in `<mcp_servers>`, and no bundled API script exists in the skill directory. Cannot be invoked automatically without installing the upstream skill or calling fal.ai REST/Python SDK directly with `FAL_KEY`. |
| **`sora`** | `~/.gemini/config/plugins/open-design/skills/sora/SKILL.md` (43 lines) | **Catalogue Stub Only** (advertises `openai/skills`) | **Stub only** | Same 43-line OpenDesign catalogue stub for OpenAI Sora video API. | No Sora MCP server or API runner bundled; even when wired, outputs 2D raster video clips, not 3D meshes. |
| **`blender`** | `~/.gemini/config/plugins/blender/skills/blender/SKILL.md` (22 lines) | **Full 3D DCC** (via official Blender Lab MCP `blender_blender`) | **Disconnected** (`blender_blender` absent from `<mcp_servers>`) | Controls live Blender 5.1+ GUI via official Blender Lab MCP add-on (`blender.org/lab/mcp-server/`). | Rule 1 explicitly mandates: *"If `blender_blender` is missing from `<mcp_servers>`... **stop immediately**."* Never auto-called by 2D motion skills. |
| **`cad_cad` MCP (`blender_studio_render` & `blender_mcp_execute`)** | `~/.gemini/antigravity/mcp/cad_cad/blender_studio_render.json` & `blender_mcp_execute.json` | **Headless Blender 4.x/5.x Renderer & `bpy` Runner** | **Registered in `<mcp_servers>`** (lazy; requires local/paired Blender worker) | Headless Cycles/EEVEE rendering of `.glb`/`.stl`/`.step`/`.blend`, built-in `mode='cutaway'` (`section_plane='quarter'|'xz'|'yz'|'xy'`), `mode='exploded'`, `keyframe_transforms`, `output_format='mp4'`, and arbitrary `python_code` (`bpy`). | Lives inside the `cad_cad` engineering MCP server, completely isolated from `motion-design` / `hyperframes` / `remotion`. Never triggered by video prompts unless explicitly invoked. |
| **`tripo-3d`** | `~/.gemini/config/plugins/tripo-3d/skills/tripo-3d/SKILL.md` + `resources/capabilities.md`, `regions.md` | **Cloud AI Text/Image/Multiview-to-3D Mesh** (`.glb`, PBR, segmentation, rigging) | **Disconnected** (`tripo` MCP absent from `<mcp_servers>`) | Full workflow for Tripo international MCP (`https://openapi-mcp.tripo3d.ai/mcp`): `tripo_generate_image`, `tripo_image_to_3d`, `tripo_multiview_to_3d`, `tripo_texture` (PBR), retopology, segmentation, rigging (`v3.0` biped / `v2.5` animal), animation. | (1) `tripo` MCP is not yet connected/authorized. (2) Strict two-stage cost-gate forbids calling `tripo_text_to_3d` directly — requires user approval for concept image first, then separate approval for 3D generation, with `pbr: false` default unless explicitly requested. |
| **`kling-ai`** & **`kling-ai-generate-video`** | `~/.gemini/config/plugins/kling-ai/skills/kling-ai/SKILL.md` & `kling-ai-generate-video/SKILL.md` | **Cloud AI 2D Raster Video Diffusion** (`https://kling.ai/mcp/plugin`) | **Connected** (`kling-ai_kling-ai` in `<mcp_servers>`) | `text_to_video`, `image_to_video`, `omni_ref_video`, `motion_control`, `element_*` (5–10 s 1080p/4K video clips). | Outputs 2D pixel video (not editable 3D meshes); gated by live credit check (`query_membership_and_credits`) + explicit user confirmation per submission; never auto-orchestrated by HTML/motion skills. |

### 1.2 The Three Structural Reasons 3D Objects Never Appear Automatically

1. **Skill Activation Isolation & 2D-First Defaults:**  
   Skills in Antigravity are passive Markdown playbooks loaded only when triggered by intent or explicit naming. When you ask for an "explainer video" or "motion graphics video", routing hits `motion-design` or `hyperframes`, both of which default to **2D HTML/CSS/SVG + GSAP**. None of those skills contain an orchestration step that calls `tripo-3d`, `fal-3d`, or `blender` to mint 3D assets.
2. **The Missing Orchestration Bridge (`Narration → Story Beat → 3D Asset → Rig/Cutaway → Synced Camera`):**  
   Even if every plugin were fully installed and authenticated, generating a Zack D. Films–style explainer requires **five distinct software layers passing structured artifacts across boundaries**:
   - **Layer 1 (Audio Clock):** TTS synthesis + millisecond word-level forced alignment.
   - **Layer 2 (Visual Director):** Mapping every 1.5–3.0 s narration beat to a physical 3D object, cutaway state, camera trajectory, and callout.
   - **Layer 3 (3D Asset Factory):** Producing or fetching normalized, correctly oriented, multi-part `.glb`/`.blend` meshes with PBR materials (and interior geometry for cutaways!).
   - **Layer 4 (Deterministic 3D Engine):** Keyframing camera dives, Boolean/stencil cross-sections, physics/particle flows, and studio lighting from exact frame numbers (`frame = round(t * fps)`).
   - **Layer 5 (2D Compositor & Sound Mix):** Anchoring crisp callouts/captions over the rendered 3D frames and locking causal foley SFX (+1 frame after visual impact).  
   No single installed skill implements all five layers; each skill covers at most one layer (or is a catalogue stub).
3. **TechRadar Brain Repository Isolation (`AGENTS.md` Rule 12 / `SEC-53`):**  
   Installed Antigravity plugins/skills run exclusively in the **developer's Antigravity agent harness**, completely separate from TechRadar Brain's containerized runtime:
   - `AGENTS.md` §5–§6 restricts TechRadar Brain's project-allowed MCP servers (`0` listed) and skills (only the 5 local TDD/planning meta-skills).
   - `compose.yaml` defines 32 hardened services (`postgres`, `bot`, `fetcher`, `parser`, `worker`, `worker-bulk`, `ollama`, `squid`, `api`, `web`, `jarvis`, `voice-live`, etc.) with **zero video-rendering or 3D-asset containers**.
   - `apps/web/package.json` contains only `next`, `react`, `tailwindcss`, `katex`, `lucide-react`, and `onnxruntime-web` — no `three`, `@remotion/three`, `gsap`, or FFmpeg. Its visual explainers (`apps/web/src/components/diagrams/interactive-diagram.tsx` and `live-pipeline.tsx`) are `SEC-28`-safe pure React SVG Mermaid/pipeline diagrams.

---

## Part 2 — How a True Zack D. Films–Style 3D Explainer Works Under the Hood

### 2.1 Anatomy of the Actual Zack D. Films Production Pipeline

First-hand production breakdowns from 3D generalists who produce shorts for Zack D. Films (e.g., 3D artist Chris Reilly's studio pipeline breakdown) confirm that the channel's unmistakable visual authority comes from a **high-speed, template-driven Blender 3D studio workflow**, not raw AI text-to-video:

1. **Blender as the Deterministic Central Hub:** All staging, layout, camera choreography, lighting templates, and primary animation live in reusable `.blend` project templates (pre-lit studio backdrops, camera rigs, compositing node trees) so artists never start from an empty scene.
2. **Kit-Bashing Over Blank-Slate Modeling:** Rather than sculpting every organ, vehicle, or mechanism from scratch, artists pull base assets from **BlenderKit**, stock marketplaces, and reusable anatomical/human character rigs, then modify specific parts needed for the causal moment.
3. **Physics-Grounded Motion & Visceral Simulations:** Character blocking uses physics-assisted animation (**Cascadeur** + Blender rigs), while fluids, explosions, tissue deformation, and destruction use **Blender native physics / Geometry Nodes** and specialized real-time solvers (**EmberGen** for fire/smoke/volumetrics).
4. **Automated Render Queueing:** Sequences render across local GPUs managed by **Blender Studio's Flamenco** render manager rather than manual GUI renders.
5. **2D Compositing & Sound Design:** Final renders move to **Adobe After Effects** (or programmatically to **Remotion / FFmpeg**) for sharp callouts, kinetic captions, micro camera-shake on impacts, color grading, and tactile foley SFX layered under a calm, clinical narrator.

### 2.2 What Creates the "Attention Lock" (Visual & Temporal Grammar)

Viewers stay locked on Zack D. Films–style shorts because **every spoken clause causes a visible physical state change in 3D space** rather than swapping static slides:

| Retention Mechanism | Technical Implementation in 3D | Why 2D Motion Graphics Fall Short |
|---|---|---|
| **1.5–3.0 s Visual Beat Cadence** | Narration word timestamps trigger a distinct 3D event (entrance, cut, zoom, highlight, fracture, flow) every 1.5–3.0 s. | 2D explainers linger 6–10 s on a single card or bullet list while the narrator keeps talking. |
| **Cutaway / Cross-Section Reveal** | Animated Boolean `DIFFERENCE` box/plane (Blender) or stencil-capped `THREE.Plane` (Three.js) slices the exterior open on the exact verb ("inside the valve...", "beneath the enamel..."). | 2D SVGs can only fake depth via flat opacity fades; viewers lack spatial intuition of enclosure and volume. |
| **Macro Camera Dive ("Fly Into It")** | Continuous Bezier camera dolly pushing through an opening or into a micro-mechanism (`hyperframes/references/types/3d.md`: *"one dive is worth ten turns"*). | 2D CSS `scale()` blurs or reveals flat layers instead of parallax and occlusion. |
| **Tactile PBR + Rim Studio Lighting** | Warm key light, cool rim light, dark or clean neutral studio cyclorama, roughness 0.35–0.65, contact shadows, subtle subsurface scattering on organic tissue. | Flat vector fills or neon-on-black gradients read immediately as generic template slides. |
| **Causal SFX +1 Frame After Impact** | Sound onset placed ~1 frame (+33 ms at 30 fps) after the visual hit/slice (`hyperframes/references/sound.md` §4: *"light arrives before sound"*). | Silent cuts or generic repeated whooshes destroy physical believability. |

---

## Part 3 — Deep Dive Into Every Core Technology Layer (Primary Sources)

### 3.1 Remotion + `@remotion/three` (React Three Fiber) vs HyperFrames + Three.js

**Primary Sources:** Official Remotion docs (`remotion.dev/docs/three`, `remotion.dev/docs/gl-options`, `remotion.dev/docs/captions`), Three.js docs (`WebGLRenderer.localClippingEnabled`, `examples/webgl_clipping_stencil.html`), and installed `hyperframes/skills/hyperframes/references/{types/3d.md,runtimes.md,path-tracing.md}`.

#### How Deterministic WebGL-to-Video Works
Both **Remotion (`@remotion/three`)** and **HyperFrames (`hf-seek`)** solve the classic browser-animation problem (non-deterministic `requestAnimationFrame` drift) by rendering **pure functions of frame/time**:
- **Remotion:** Mount `<ThreeCanvas width={1920} height={1080}>` and compute every mesh transform, camera position, clipping plane offset, and `THREE.AnimationMixer.setTime(frame / fps)` strictly from `useCurrentFrame()` and `useVideoConfig()`. Never use React Three Fiber's `useFrame(state, delta)` for animation state.
- **HyperFrames:** Listen to `window.addEventListener("hf-seek", (e) => renderAt(e.detail.time))`, register heavy GLB/shader setup inside `window.__hf.buildReady`, and optionally switch between real-time WebGL raster (`renderer: "raster"`) and WebGL path tracing (`three-gpu-pathtracer` + `three-mesh-bvh`, `renderer: "path"`). Note the measured cost in `hyperframes/references/path-tracing.md`: an 8 s 720p clip on an Apple M4 Max took **10.8 s in raster vs 810.5 s (75× slower) path-traced** at 32 spp / 6 bounces, and software SwiftShader can exceed default 45 s setup timeouts.

#### Implementing Cross-Section Cutaways in Three.js / Remotion
Three.js does **not** include Blender-grade procedural Boolean modifiers out of the box, and runtime triangle-mesh CSG (e.g., `three-bvh-csg`) is fragile on noisy AI-generated meshes. The fast, deterministic WebGL cutaway technique from Three.js's official `webgl_clipping_stencil.html` example uses **hardware clipping planes + 2-pass stencil capping**:
1. Enable `renderer.localClippingEnabled = true`.
2. Attach an animated `THREE.Plane(normal, constant)` to `material.clippingPlanes` (moving `constant` deterministically from `frame / fps`).
3. Render two invisible stencil passes (`BackSide` with `IncrementWrapStencilOp`, `FrontSide` with `DecrementWrapStencilOp`) followed by a visible cross-section cap plane (`NotEqualStencilFunc` against ref `0`) so the sliced mesh appears solid rather than hollow.

#### Headless WebGL Constraints (`--gl=angle` vs `--gl=swangle`)
Per Remotion's official GL options documentation:
- **`--gl=angle`** (default since Remotion 5.0) translates WebGL to native Metal (macOS), Direct3D (Windows), or Vulkan/OpenGL (Linux) using hardware GPUs. **Known limitation documented by Remotion:** complex long Three.js renders on ANGLE can suffer Chromium GPU-process memory leaks (OOM); Remotion advises rendering long 3D videos in scene chunks and concatenating via FFmpeg.
- **`--gl=swangle` / `swiftshader`** falls back to CPU software rasterization in headless Docker containers or GPU-less CI runners — works reliably but is dramatically slower on PBR + shadows + post-processing.
- **Ceiling of WebGL engines:** Fast iteration and effortless 2D HUD/caption compositing, **but** no native soft-body/fluid simulation, weaker subsurface scattering/global illumination than Cycles, and stencil clipping requires watertight manifold meshes (non-manifold AI meshes produce stencil cap artifacts!).

---

### 3.2 Blender Python API (`bpy`) + Blender MCP + EEVEE Next / Cycles OptiX

**Primary Sources:** Official Blender Python API & CLI manuals (`docs.blender.org/api/current/`, `docs.blender.org/manual/en/latest/advanced/command_line/arguments.html`), Blender Lab MCP Server (`blender.org/lab/mcp-server/`), and installed `cad_cad` tool schema (`~/.gemini/antigravity/mcp/cad_cad/blender_studio_render.json`).

#### Why Blender Is the Gold Standard for Zack D. Films Quality
1. **True Animated Boolean Cutaways with Distinct Interior Materials:**  
   In `bpy`, attaching a `BOOLEAN` modifier (`operation='DIFFERENCE'`, `solver='EXACT'` or `'FAST'`) driven by a hidden animated cutter cube (`cutter.hide_render = True`) slices any solid object cleanly frame-by-frame. Assigning a dedicated interior cross-section material to the cutter object automatically shades the newly exposed interior cross-section wall differently from the exterior skin — the exact signature look of medical/engineering cutaways.
2. **Procedural Flows & Real Physics:**  
   **Geometry Nodes** generate blood cells flowing along Bezier spline curves, electrons racing along circuit traces, or exploded-assembly offsets parametrically from scene frame number. Native **Rigid Body, Cloth, Soft Body, and Mantaflow Fluid** caches bake deterministically to disk before rendering.
3. **Headless GPU Acceleration on Your RTX 3060 (6 GB VRAM):**
   - **Cycles + NVIDIA OptiX (`-- --cycles-device OPTIX`) + OptiX AI Denoiser:** Uses the RTX 3060's RT Cores for hardware raytracing and Tensor Cores for real-time AI denoising. A 1080p hero cutaway frame at **32–64 samples + OptiX denoiser** renders photorealistic subsurface scattering, glass refraction, and soft area shadows in roughly **1–4 seconds/frame** while using only **~1.5–3.0 GB VRAM** (comfortably inside 6 GB once Ollama is unloaded).
   - **EEVEE Next (Blender 4.2+):** Screen-space raytracing + shadow maps renders 1080p frames in **~0.1–0.5 seconds/frame** headlessly via EGL on Linux/NVIDIA (`--background --engine BLENDER_EEVEE`), ideal for 60 s shorts (1,800 frames in ~5–15 minutes locally!).
4. **Two Available Blender Control Paths in Your Environment:**
   - **Path 1 — Official Blender Lab MCP (`blender_blender`):** Requires installing Blender 5.1+ and enabling the official Blender Lab MCP add-on (`localhost:9876`). Best for interactive live viewport authoring with visual inspection.
   - **Path 2 — Headless `bpy` CLI (`blender -b -P script.py -a`) or `cad_cad:blender_studio_render`:** Notice that `cad_cad` is *already* in your `<mcp_servers>` and its `blender_studio_render` tool natively supports `input_files_json` (`.glb`/`.step`/`.stl`), `mode='cutaway'` (`section_plane='quarter'|'xz'|'yz'|'xy'`), `mode='exploded'`, `keyframe_transforms`, `output_format='mp4'`, and custom `python_code` (`bpy`) scripts!

---

### 3.3 AI Text/Image-to-3D Mesh Generation: Cloud APIs vs Local RTX 3060 (6 GB VRAM)

**Primary Sources:** Tripo3D official API docs (`platform.tripo3d.ai/docs`, `developers.tripo3d.ai/en`, installed `tripo-3d/resources/capabilities.md`), fal.ai official model catalog & pricing (`fal.ai/models`, `fal.ai/pricing`), **TRELLIS** (Xiang et al., `arXiv:2412.01506`, `github.com/microsoft/TRELLIS`), **Hunyuan3D 2.0** (Tencent Hunyuan3D Team, `arXiv:2501.12202`, `github.com/Tencent-Hunyuan/Hunyuan3D-2`), **TripoSR** (Tochilkin et al., `arXiv:2403.02151`, `github.com/VAST-AI-Research/TripoSR`).

#### Comparison of 3D Asset Generation Backends

| Backend / Model | Hosting | Official VRAM Requirement | RTX 3060 (6 GB) Feasibility | Output Format & PBR Maps | Topology / Rigging / Segmentation | Typical Speed & Cost |
|---|---|---|---|---|---|---|
| **Tripo3D API** (v3.0 / H3.5 / Smart Mesh P2.0) | Cloud API / MCP (`tripo-3d`) | N/A (cloud) | N/A (runs from any laptop) | `.glb`, `.fbx`, `.obj`, `.stl`; full PBR (Albedo, Normal, Roughness, Metallic) when `pbr: true` | Quad retopology, smart UV, **semantic part segmentation**, auto-rigging (biped v3.0 / animal v2.5) | ~15–45 s; ~30–60+ credits (~USD 0.10–0.35/asset depending on tier & texture detail) |
| **fal.ai 3D** (`Hunyuan3D v3/Pro`, `TRELLIS-2`, `Meshy v6/v7`, `Hyper3D Rodin v2/2.5`) | Cloud Serverless API (`fal.ai`) | N/A (cloud) | N/A | `.glb` with full PBR maps; configurable octree resolution (up to 1.5M polys on Hunyuan3D Pro) | Part-splitting & smart retopology (Hunyuan3D v3 / Rodin); clean game-ready meshes | ~10–35 s; e.g. Hunyuan3D base white mesh ~\$0.16, full PBR textured ~3× (~USD 0.45–0.50/asset) |
| **Hunyuan3D-2 / 2mini / Turbo** (`arXiv:2501.12202`) | Local Open Weights (Apache/Tencent license; verify weights license) | **~6 GB (shape only, `2mini` 0.6B / Turbo)**; **~16 GB (shape + `Hunyuan3D-Paint` texture)** | **Borderline (Shape-only YES; Texture Paint NO natively)** | `.glb`/`.obj` untextured geometry at 6 GB; UV PBR textures need 16 GB or heavy CPU offload (`Hunyuan3D-2GP`) | Clean flow-matching DiT geometry (`Hunyuan3D-DiT`); custom CUDA rasterizer needed for paint | ~10–40 s for shape-only on RTX 3060; **pair with Blender procedural PBR shaders** for \$0 cost! |
| **TripoSR** (`arXiv:2403.02151`) | Local Open Weights (MIT) | **~6 GB VRAM baseline** (tunable via `--chunk-size`) | **Feasible locally (6 GB)** | `.obj`/`.glb` with **vertex colors only** (no UV PBR roughness/metallic/normal maps) | Fast feed-forward LRM (<0.5 s on A100; ~2–5 s on RTX 3060), but blurry back-sides & noisy topology | Free local; suitable only for background/distant props, **too low-res for Zack D. Films close-ups** |
| **TRELLIS / TRELLIS.2** (`arXiv:2412.01506`) | Local Open Weights (MIT) | **24 GB VRAM minimum** (A100/H100 official); ~16 GB with community FP8/INT8 quants | **Not feasible natively on 6 GB** | Structured Latent (SLAT) → `.glb`, 3D Gaussians, NeRF + rich textures | High visual fidelity and multi-format decoding | Run via **fal.ai** (`fal-ai/trellis-2`) instead of locally on 6 GB |

#### Critical Engineering Insight: The "Hollow-Shell Cutaway Trap"
Every neural text/image-to-3D model (`Tripo3D`, `Hunyuan3D`, `TRELLIS`, `Rodin`, `TripoSR`) reconstructs the **exterior visible surface** of an object. It does **not** invent anatomically accurate internal chambers, valves, springs, or circuit layers inside the mesh.
- **If you slice a single AI-generated `.glb` of a human heart or turbojet engine:** you only see an empty hollow skin (or a solid uniform-color cross-section cap).
- **How real 3D explainer pipelines solve this (3 proven strategies):**
  1. **Multi-Part Shell + Guts Composition:** Generate or source the **outer casing** separately from the **inner mechanism** (e.g., `engine_housing.glb` + `compressor_blades.glb` + `combustion_chamber.glb`), normalize scale/origin in Blender (`bpy`), nest them inside a parent empty, and apply the animated Boolean cutaway **only to the outer housing** so the internal components remain intact and spin/pulse!
  2. **Semantic Segmentation + CAD/Library Hybrid:** Use **Tripo3D part segmentation** or **Hunyuan3D v3 part-splitting** for organic props, **Build123d / CAD** (`cad_cad` MCP already installed!) for exact mechanical/engineering assemblies (gears, pistons, enclosures, PCBs), and curated free CC0/CC-BY anatomical/scientific repositories (**NIH 3D**, **BlenderKit**, **Sketchfab** CC0) for real organs and skeletons.
  3. **Concept-Image First (`Image → 3D` beats `Text → 3D`):** Exactly as `tripo-3d/SKILL.md` enforces, generating a clean orthogonal/3/4 studio concept image on a neutral background first (and verifying silhouette/anatomy) yields dramatically cleaner `.glb` topology than direct text-to-3D.

---

### 3.4 AI Video Diffusion (`Kling AI`, `Sora`, `Wan2.1`, `LTX-Video`) vs Real 3D Engine Rendering

**Primary Sources:** **PhyGenBench** (`arXiv:2410.05363`), **WorldSimBench** (`arXiv:2410.18072`), **VBench-2.0** (`arXiv:2503.21755`), `github.com/Wan-Video/Wan2.1`, `github.com/Lightricks/LTX-Video`, and installed `kling-ai-generate-video/SKILL.md`.

| Dimension | Pure AI Video Diffusion (`Kling AI`, `Sora`, `Wan2.1`) | Deterministic 3D Engine (`Blender` / `Remotion + Three.js`) |
|---|---|---|
| **Anatomical & Mechanical Accuracy** | **Low.** Benchmarks (*PhyGenBench* `arXiv:2410.05363`, *VBench-2.0* `arXiv:2503.21755`) show severe failures in rigid-body mechanics, object permanence, and internal structure — valves merge, gears deform, organs morph mid-shot. | **Exact (100% deterministic).** Meshes, joints, tolerances, and cutaway planes obey exact 3D math and physics simulation across every frame. |
| **Camera Continuity & Re-editability** | **Poor.** Changing one label or slowing a 2-second zoom forces regenerating the entire clip (burning credits and changing object appearance). | **Instant & surgical.** Edit one keyframe, swap one shader, or adjust narration timing by 200 ms and re-render cleanly. |
| **Readable Labels & Leader Lines** | **Unreliable.** Diffusion models garble small technical labels or drift pointers away from anatomical targets. | **Pixel-sharp.** 3D-to-2D world-projected callouts stay locked to exact vertex anchors at 1080p/4K. |
| **Organic Humans / Skin / Faces / Cinematics** | **Excellent.** Kling AI / Sora outperform quick 3D renders for photorealistic human reactions, facial expressions, and atmospheric establishing shots. | **Hard/expensive.** Photorealistic rigged humans and facial acting take heavy studio effort in Blender. |
| **Local RTX 3060 (6 GB VRAM) Feasibility** | **Infeasible natively.** `Wan2.1-T2V-1.3B` requires **~8.19 GB VRAM** (480p); `LTX-Video` requires **12–16 GB** (2B) to **32–80 GB** (LTX-2/2.5). | **Fully feasible.** Blender EEVEE Next & Cycles OptiX (1.5–3 GB VRAM) and Remotion/HyperFrames ANGLE WebGL run locally on 6 GB VRAM. |

**Architectural Takeaway:** Never try to make pure text-to-video generate a 60-second cutaway technical explainer. Use a **3D engine for every explanatory mechanism/cutaway shot**, and optionally reserve **Kling AI** (already connected via `kling-ai_kling-ai` MCP!) strictly for 3–5 s organic hook/reaction shots or 3D-keyframe-guided stylization (`image_to_video` / `omni_ref_video` using a Blender still as the exact first frame!).

---

### 3.5 Audio-to-3D-Beat Synchronization (`beat_manifest.json`)

**Primary Sources:** `SYSTRAN/faster-whisper` (`word_timestamps=True`), **WhisperX** (Bain et al., `arXiv:2303.00747`, `wav2vec2` forced phoneme alignment), `thewh1teagle/kokoro-onnx` (`create_timed()`), `@remotion/captions`, and `hyperframes/references/sound.md` §2 & §4.

The single biggest technical difference between an amateur 3D animation and a Zack D. Films explainer is that **the voiceover is the master clock**:

1. **Synthesize Narration First (Zero Cloud Cost Option Already in TechRadar Brain!):**  
   Generate `narration.wav` using local CPU **Kokoro-82M** (`kokoro-onnx`, ~80–300 MB RAM, 0 GB VRAM — already part of TechRadar Brain's voice stack in `03_Local_Models_Research.md`!), or ElevenLabs / HeyGen Voice Turbo.
2. **Extract Millisecond Word Timestamps:**  
   Use `kokoro-onnx` `create_timed()` directly, OR run **WhisperX** (`faster-whisper` + `wav2vec2` forced phoneme alignment, `arXiv:2303.00747`) on `narration.wav` to get ±20 ms accurate `{ word, start_ms, end_ms }` JSON.
3. **Compile a Deterministic `beat_manifest.json`:**  
   A Director LLM aligns every 1.5–3.0 s narrative beat to exact spoken anchor words, specifying the 3D asset, cutaway percentage, camera move, world-space callout anchor, and causal SFX cue:

```json
{
  "fps": 30,
  "resolution": [1080, 1920],
  "audio_track": "assets/audio/narration.wav",
  "assets": [
    {
      "id": "heart_outer",
      "source": "tripo3d:image_to_3d",
      "path": "assets/models/heart_outer.glb",
      "normalize_height_m": 0.20,
      "pivot": "center"
    },
    {
      "id": "heart_valves",
      "source": "blenderkit:mitral_valve_rig",
      "path": "assets/models/heart_valves.glb",
      "parent": "heart_outer"
    }
  ],
  "beats": [
    {
      "id": "beat_01_hook",
      "anchor_word": "pumps",
      "start_ms": 0,
      "end_ms": 2300,
      "camera": { "move": "dolly_in", "from": [0, -0.8, 0.1], "to": [0, -0.42, 0.05], "ease": "cubic_out" },
      "actions": [
        { "target": "heart_outer", "type": "scale_pulse", "bpm": 72, "amplitude": 0.06 }
      ],
      "callout": { "text": "72 BPM", "world_anchor": [0.06, 0.0, 0.04] },
      "sfx": { "file": "assets/sfx/heartbeat_low.wav", "offset_ms": 33, "gain_db": -6 }
    },
    {
      "id": "beat_02_cutaway",
      "anchor_word": "inside",
      "start_ms": 2300,
      "end_ms": 5100,
      "camera": { "move": "macro_dive", "from": [0, -0.42, 0.05], "to": [0.08, -0.18, 0.02], "ease": "cubic_in_out" },
      "actions": [
        { "target": "heart_outer", "type": "boolean_cutaway", "axis": "+Y", "progress": [0.0, 0.55], "cap_material": "tissue_cross_section" },
        { "target": "heart_valves", "type": "emissive_highlight", "color": "#FF4D4D", "intensity": 2.5 }
      ],
      "callout": { "text": "Mitral Valve", "world_anchor": [0.01, -0.02, 0.01] },
      "sfx": { "file": "assets/sfx/tissue_slice_soft.wav", "offset_ms": 33, "gain_db": -4 }
    }
  ]
}
```

Because `start_frame = Math.round((start_ms / 1000) * fps)`, this single manifest drives **Remotion (`@remotion/three`)**, **HyperFrames (`hf-seek`)**, or **Blender (`bpy`)** with frame-exact audio lock.

---

## Part 4 — Concrete Recommended Architectures (3 Pipelines Compared)

### 4.1 End-to-End Architecture Diagram

```mermaid
flowchart LR
    S["Script & Factual Notes"] --> TTS["Narration Audio (Kokoro-82M CPU / Cloud)"]
    TTS --> ALIGN["Word Timestamps (WhisperX / faster-whisper)"]
    S --> DIR["Director LLM (1.5-3.0s Visual Beats)"]
    ALIGN --> DIR
    DIR --> MAN["beat_manifest.json (Exact ms -> frame cues)"]

    MAN --> A3D["3D Asset Factory (Multi-Part .glb/.blend)"]
    subgraph AF["3D Asset Sources"]
        T3D["Tripo3D / fal.ai 3D (PBR .glb + Segmentation)"]
        CAD["Build123d / CAD (Mechanical Parts)"]
        LIB["BlenderKit / NIH 3D / Local Hunyuan3D-2mini"]
    end
    AF --> A3D

    A3D --> NORM["Asset Normalizer (Scale, Pivot, Manifold Check)"]
    NORM --> ENG["3D Render Engine Choice"]

    subgraph PA["Pipeline A: Code-to-3D WebGL"]
        REM["Remotion @remotion/three or HyperFrames Three.js (Stencil Clipping + HTML HUD)"]
    end
    subgraph PB["Pipeline B: Cinema Zack D. Films"]
        BLN["Blender Headless bpy / MCP (Boolean Cutaway + GeoNodes + Physics + Cycles OptiX / EEVEE Next)"]
    end
    subgraph PC["Pipeline C: Hybrid 3D-Guided Diffusion"]
        KLG["Blender Keyframe / Depth Pass -> Kling AI image_to_video / omni_ref_video"]
    end

    ENG --> PA
    ENG --> PB
    ENG --> PC

    PA --> COMP["Final Mix (Captions + 3D Callouts + Causal SFX +1 Frame + -14 LUFS)"]
    PB --> COMP
    PC --> COMP
    COMP --> MP4["Final 1080p/4K MP4 (16:9 or 9:16)"]
```

### 4.2 Side-by-Side Pipeline Comparison

| Criterion | Pipeline A: Automated Code-to-3D (`Tripo/fal-3d` → `Remotion @remotion/three` or `HyperFrames Three.js`) | Pipeline B: Cinema-Grade Zack D. Films (`Tripo/fal-3d/BlenderKit` → `Blender bpy / MCP` → `FFmpeg/Remotion`) | Pipeline C: Hybrid 3D-Guided AI Video (`Blender` blocking/keyframes → `Kling AI` / `Sora` → `FFmpeg/Remotion`) |
|---|---|---|---|
| **Visual Fidelity vs Zack D. Films** | **Good (7/10):** Clean PBR lighting, smooth camera dives, sharp 2D/3D HUD overlays; limited subsurface scattering & no real fluid/soft-body sims. | **Studio-Grade (9.5/10):** True Boolean cutaways with interior cap shaders, Geometry Nodes flows, Mantaflow fluids/cloth, Cycles OptiX GI + soft shadows. | **Cinematic Organic (8.5/10 for humans/scenes; 5/10 for cutaways):** Photorealistic faces/skin/fire, but internal cutaway accuracy still drifts under diffusion. |
| **Cutaway & Anatomical Precision** | **Medium-High:** Stencil clipping planes work cleanly *only* on watertight shells + pre-placed inner sub-meshes. | **Highest:** Exact Boolean `DIFFERENCE` + multi-material interior walls + rigid/soft physics. | **Low–Medium:** Diffusion can alter small anatomical details or distort technical text across frames. |
| **Automation & Repeatability** | **Highest (100% programmatic):** Single TypeScript/HTML project; change 1 word or timing and re-render deterministically. | **High (scriptable `bpy`):** Reusable studio `.blend` template + Python `beat_manifest.json` compiler; slightly more geometry QA needed for Booleans. | **Medium:** Every diffusion clip needs visual QA and occasional re-rolls; non-deterministic seed sensitivity. |
| **Render Speed (60 s 1080p 30 fps = 1,800 frames)** | **Very Fast:** ~1–4 min locally with hardware ANGLE WebGL (watch Chromium memory leaks on >60 s scenes → chunk). | **Fast–Moderate on RTX 3060:** **~5–15 min** in EEVEE Next; **~30–90 min** in Cycles OptiX (32–48 samples + OptiX denoiser). | **Fast (Cloud):** ~3–8 min for 8–12 Kling clips (5–10 s each), plus local compositing. |
| **Estimated Cloud Cost per 60 s Short** | **~\$0.60–\$2.50** (3–6 hero `.glb` props via Tripo3D or fal.ai; \$0 TTS/render locally). | **~\$0.50–\$2.50** (3–6 hero `.glb` props, or \$0 using BlenderKit CC0 / NIH 3D / local Hunyuan3D-2mini shapes). | **~\$4.00–\$15.00+** (base 3D props + 8–12 paid Kling AI / Sora video generations + retries). |
| **Local RTX 3060 (6 GB VRAM) Feasibility** | **Fully Feasible** (WebGL raster + local Kokoro/WhisperX; avoid WebGL path tracing without GPU headroom). | **Fully Feasible & Ideal** (Blender EEVEE Next & Cycles OptiX fit comfortably in 1.5–3.5 GB VRAM once Ollama is unloaded via `free_gpu()`). | **Cloud-Dependent** (Kling/Sora run in cloud; local Wan2.1/LTX-Video do not fit 6 GB VRAM natively). |
| **Best Use Case** | Fast daily tech/CS/GATE/system-architecture explainers combining 3D hero props with crisp charts, equations, and kinetic captions. | True **Zack D. Films–style** anatomy, physics, engineering, and "how it works inside" shorts where physical realism holds attention. | Storytelling intros needing realistic human characters/hands/emotions before cutting into a Pipeline B Blender cutaway. |

---

### 4.3 Core Implementation Primitives (Minimal Verified Blueprints)

#### A. Blender `bpy` Animated Cutaway + Interior Cap Material (Pipeline B)
Assigning a dedicated cross-section material to the hidden cutter box lets Blender's `BOOLEAN` (`DIFFERENCE`) modifier automatically color the sliced interior cross-section differently from the outer shell — the exact mechanism behind anatomical/mechanical reveals:

```python
import bpy

def add_animated_cutaway(
    target_obj: bpy.types.Object,
    interior_mat: bpy.types.Material,
    start_frame: int,
    end_frame: int,
    start_y: float,
    end_y: float,
) -> bpy.types.Object:
    # 1. Add interior cross-section material to target's material slots
    if interior_mat.name not in [m.name for m in target_obj.data.materials if m]:
        target_obj.data.materials.append(interior_mat)

    # 2. Create invisible cutter cube carrying the same interior material
    bpy.ops.mesh.primitive_cube_add(size=2.0, location=(0.0, start_y, 0.0))
    cutter = bpy.context.active_object
    cutter.name = f"{target_obj.name}_CutawayCutter"
    cutter.data.materials.append(interior_mat)
    cutter.hide_viewport = True
    cutter.hide_render = True

    # 3. Attach EXACT Boolean difference modifier to outer shell only
    mod = target_obj.modifiers.new(name="AnimatedCutaway", type="BOOLEAN")
    mod.operation = "DIFFERENCE"
    mod.solver = "EXACT"  # Falls back to 'FAST' if AI mesh is non-manifold
    mod.object = cutter

    # 4. Keyframe cutter travel locked to beat_manifest.json frame numbers
    cutter.location.y = start_y
    cutter.keyframe_insert(data_path="location", index=1, frame=start_frame)
    cutter.location.y = end_y
    cutter.keyframe_insert(data_path="location", index=1, frame=end_frame)
    return cutter
```

Headless render on RTX 3060 (after unloading Ollama):
```bash
# Fast EEVEE Next pass (~0.1-0.5s/frame)
blender -b studio_template.blend -P build_from_manifest.py -E BLENDER_EEVEE -a

# Cinema Cycles OptiX + AI Denoiser pass (~1-4s/frame on RTX 3060 6 GB)
blender -b studio_template.blend -P build_from_manifest.py -E CYCLES -a -- --cycles-device OPTIX
```

#### B. Remotion `@remotion/three` Deterministic `.glb` + Clipping Plane Sync (Pipeline A)
```tsx
import { useEffect, useMemo } from "react";
import * as THREE from "three";
import { AbsoluteFill, interpolate, useCurrentFrame, useVideoConfig } from "remotion";
import { ThreeCanvas } from "@remotion/three";
import { useAnimations, useGLTF } from "@react-three/drei";

const CutawayHero = ({ startFrame, endFrame }: { startFrame: number; endFrame: number }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const { scene, animations } = useGLTF("/models/heart_outer.glb");
  const { actions, mixer } = useAnimations(animations, scene);

  const clipPlane = useMemo(() => new THREE.Plane(new THREE.Vector3(0, -1, 0), 1), []);

  // Deterministic slice constant driven strictly by frame (never useFrame/delta)
  clipPlane.constant = interpolate(frame, [startFrame, endFrame], [1.2, 0.0], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  useEffect(() => {
    scene.traverse((obj) => {
      if ((obj as THREE.Mesh).isMesh) {
        const mat = (obj as THREE.Mesh).material as THREE.MeshStandardMaterial;
        mat.clippingPlanes = [clipPlane];
        mat.side = THREE.DoubleSide;
      }
    });
    const first = actions[Object.keys(actions)[0]];
    if (first) first.play();
  }, [actions, clipPlane, scene]);

  useEffect(() => {
    mixer.setTime(frame / fps);
  }, [frame, fps, mixer]);

  return <primitive object={scene} />;
};

export const Explainer3D = () => (
  <AbsoluteFill style={{ backgroundColor: "#0B0E14" }}>
    <ThreeCanvas width={1080} height={1920} gl={{ localClippingEnabled: true }}>
      <ambientLight intensity={0.4} />
      <directionalLight position={[4, 6, 4]} intensity={2.2} color="#FFF3E0" />
      <directionalLight position={[-4, 2, -5]} intensity={1.4} color="#60A5FA" />
      <CutawayHero startFrame={69} endFrame={153} />
    </ThreeCanvas>
  </AbsoluteFill>
);
```

---

## Part 5 — Root-Cause Checklist & Actionable Next-Step Recipe

### 5.1 "Why Your Videos Didn't Have 3D Objects Yet" — 5-Point Root-Cause Checklist

- [ ] **Root Cause 1 — Catalogue Stubs Mistaken for Installed Pipelines:** `open-design`'s `remotion`, `threejs`, `fal-3d`, and `sora` `SKILL.md` files are 43-line discovery stubs (`~/.gemini/config/plugins/open-design/skills/*/SKILL.md`). They ship zero runnable tools/scripts until their upstream bundles are installed or invoked directly.
- [ ] **Root Cause 2 — Unconnected 3D MCP Servers:** `blender_blender` (official Blender 5.1+ Lab MCP) and `tripo` (`https://openapi-mcp.tripo3d.ai/mcp`) are **not present in your live `<mcp_servers>`**. Meanwhile, `cad_cad:blender_studio_render` *is* present, but is never invoked by 2D motion prompts.
- [ ] **Root Cause 3 — 2D HTML/GSAP Default Gravity:** Asking for an "explainer video" routes to `motion-design` or `hyperframes`, whose defaults produce 2D HTML/SVG cards (`motion-design/SKILL.md:173-179`). Even `hyperframes`'s opt-in 3D mode (`references/types/3d.md`) has no 3D `.glb` generator in `media-use/SKILL.md`.
- [ ] **Root Cause 4 — Billing-Gated Skills Never Fire Implicitly:** Both `tripo-3d` (2-stage concept-image → 3D model confirmation) and `kling-ai` (credit check + per-task approval) explicitly forbid silent background invocation inside another workflow.
- [ ] **Root Cause 5 — Missing Voice-First `beat_manifest.json` & Multi-Part Assets:** Without generating narration + word timestamps first and mapping each 1.5–3.0 s beat to explicit outer/inner `.glb` assets, the agent has no timing clock or internal geometry to animate.

### 5.2 Exact Setup Fixes to Unlock 3D Storytelling in Antigravity Right Now

1. **For Cinema-Grade Pipeline B (Highest Visual Impact, Works Locally on RTX 3060 6 GB):**
   - Install **Blender 5.1+** from `https://www.blender.org/download/` and enable the official **Blender Lab MCP** extension (`https://www.blender.org/lab/mcp-server/`) so `blender_blender` connects — **or** use headless `blender -b -P script.py` / the already-registered `cad_cad:blender_studio_render` tool.
   - Connect the **Tripo 3D MCP** (`tripo`, OAuth via Antigravity Customizations → Installed → MCP Servers) **and/or** install the upstream `fal-ai-community/skills` bundle (or use a small Python `fal-client` script with `FAL_KEY`) to mint `.glb` PBR hero props on demand.
2. **For Fast Programmatic Pipeline A (No Blender Setup Needed):**
   - Scaffold a standalone **Remotion + `@remotion/three`** project (`npx create-video@latest` + `npm i three @react-three/fiber @react-three/drei @remotion/three @remotion/captions`) **or** use **HyperFrames** with `--example path-traced-3d` (raster mode first!) and supply real `.glb` props from Tripo3D / fal.ai / Sketchfab CC0 into `assets/models/`.
3. **For TechRadar Brain Architectural Hygiene (Important!):**
   - Keep creative 3D video authoring inside an external creative project folder (or Antigravity workspace outside TechRadar Brain's hardened Docker runtime) so you never violate `AGENTS.md` Rule 11 (`infra/policy/approved_deps.yaml`, `SEC-52`), Rule 12 (`SEC-53`), or `SEC-05` (Squid egress allowlist).
   - If you later want TechRadar Brain to auto-render offline study explainer videos on your RTX 3060 server, run it strictly as a dedicated **offline night-window job (`01:00–05:00` IST)** after calling `free_gpu()` (`src/techradar/ops/gpu.py`, `SEC-09`) using local **Kokoro-82M + WhisperX + Blender headless EEVEE/OptiX** with pre-approved local CC0/Build123d/Hunyuan3D-2mini assets (zero outbound cloud API egress).

### 5.3 Copy-Paste Prompting Recipe for Your Very Next 3D Explainer Video

Use this explicit 4-stage prompt structure so Antigravity **cannot** fall back to 2D HTML slides:

> **Stage 1 (Voice-First Beat Manifest):** Write a 45-second Zack D. Films–style narration script on `<TOPIC>` (max ~110 words, punchy physical-causality hook in first 2 seconds). Synthesize `narration.wav` (Kokoro-82M) and extract millisecond word timestamps (`faster-whisper` / `WhisperX`). Produce `beat_manifest.json` with a visual 3D state change every **2.0–2.5 seconds** anchored to exact spoken words (`anchor_word`, `start_ms`, `end_ms`, `hero_asset`, `inner_asset`, `cutaway_axis`, `camera_move`, `3d_callout`, `sfx_cue`). Do **NOT** use 2D HTML/SVG cards or `video-hyperframes` slides.
>
> **Stage 2 (Multi-Part 3D Asset Sourcing):** For each hero object in `beat_manifest.json`, source or generate **separate outer shell + internal mechanism `.glb` meshes with PBR materials** using `tripo-3d` (`pbr: true`, concept image approved first) / `fal-3d` (Hunyuan3D v3 / Rodin) / Build123d CAD / CC0 assets. Normalize all `.glb` files to real-world scale, centered pivots, and +Y-forward orientation.
>
> **Stage 3 (Deterministic 3D Scene & Cutaway Render):**
> - *For Pipeline B (Cinema):* Build a Blender `bpy` script (`build_scene.py`) with 3-point warm-key/cool-rim studio lighting, animated Boolean `DIFFERENCE` cutaways with distinct interior cross-section materials, Bezier macro-dive camera choreography synced to `beat_manifest.json` frame numbers, and render test keyframes at beat midpoints to visually verify before full EEVEE Next / Cycles OptiX MP4 export.
> - *For Pipeline A (WebGL/Code):* Build a Remotion `@remotion/three` (or HyperFrames Three.js `hf-seek`) composition loading the `.glb` props with stencil-capped clipping planes, `useCurrentFrame()` camera interpolation, and 3D-projected callout labels.
>
> **Stage 4 (Audio Mix & Visual QA):** Composite word-synced captions, align causal SFX +1 frame (+33 ms) after visual transitions, normalize mix to −14 LUFS / −1 dBTP, and inspect midpoint PNG snapshots of every beat before final MP4 delivery.

---

## Part 6 — Installing Blender on TUF & Connecting It With Local SLMs vs. Antigravity Plugins (Honest Verdict)

### 6.1 Direct Answer: Will Installing Blender on TUF + Connecting Local SLMs Produce Good 3D Motion Videos?

**Short answer:** **Yes — IF you use the right split of responsibilities. No — if you expect 2B–4B local SLMs to write raw Blender `bpy` scripts from scratch or automatically run Antigravity's plugins.**

There are **two completely different ways** to use Blender on your ASUS TUF (RTX 3060 6 GB):

| Setup | Brain (Planner / Coder) | Where Skills & Plugins Run | 3D Render Engine | Expected Video Quality | Verdict |
|---|---|---|---|---|---|
| **Mode 1: Antigravity (Mac) → Blender on TUF RTX 3060** | Frontier LLM (Antigravity) | **All installed skills/plugins work here** (`blender`, `tripo-3d`, `kling-ai`, `hyperframes`, `cad_cad`) | TUF RTX 3060 (EEVEE Next / Cycles OptiX over SSH or Blender MCP) | **High (8.5–9.5/10)** — frontier model sources `.glb` assets, writes & debugs `bpy`, visually inspects test frames, and renders on TUF GPU. | **Best overall workflow right now.** |
| **Mode 2A: TUF Local SLMs (`qwen3.5:4b` / `gemma4:e2b`) writing raw `bpy` scripts** | Local 2B–4B SLM on Ollama | **None** (Antigravity plugins do NOT run inside Ollama/TechRadar Docker) | TUF RTX 3060 | **Poor (2–3/10)** — broken Blender 4/5 API calls, primitive "blocky" shapes, clipping cameras, zero visual self-correction. | **Do NOT build this.** |
| **Mode 2B: TUF Local SLMs → Constrained `beat_manifest.json` → Deterministic Blender Templates + Pre-Sourced `.glb` Library** | Local SLM (`qwen3.5:4b` or nightly `gemma4:12b-it-qat`) | Deterministic local pipeline (Kokoro-82M + Faster-Whisper + Blender `bpy` compiler + FFmpeg) | TUF RTX 3060 (EEVEE Next / Cycles OptiX after unloading Ollama) | **Good & Repeatable (7.5–8.5/10)** — clean studio lighting, smooth camera dives, real cutaways on pre-verified `.glb` props, zero `bpy` syntax crashes. | **Best 100% offline/automated TUF pipeline.** |

---

### 6.2 Four Crucial Technical Realities Before Installing Blender on TUF

1. **Antigravity Skills/Plugins Do NOT Transfer Automatically Into Ollama SLMs:**
   - Your installed plugins (`motion-design`, `hyperframes`, `tripo-3d`, `kling-ai`, `blender`) are Markdown playbooks and MCP servers hosted by the **Antigravity desktop harness on your Mac**, not by TechRadar Brain's Ollama containers on TUF.
   - Installing Blender on TUF gives you a **local GPU 3D renderer**, not an autonomous creative studio by itself — you still choose whether **Antigravity** (frontier LLM + plugins) or a **deterministic local script driven by TUF SLMs** sends scenes to it.
2. **Why Raw `SLM → bpy` Code Generation Fails on 2B–4B (and Even 12B) Models:**
   - **Blender API version drift:** Blender 4.2+/5.x changed Principled BSDF socket names, EEVEE Next (`BLENDER_EEVEE_NEXT` / `BLENDER_EEVEE`), compositor nodes, and modifier APIs. Small 4B SLMs routinely hallucinate Blender 2.8/3.6 APIs that throw `AttributeError` / `KeyError`.
   - **No 3D modeling ability from code:** Asking an SLM to code a heart, engine, or neural network from raw meshes yields crude geometric primitives (`cube`, `sphere`, `cylinder`) that look nothing like Zack D. Films.
   - **No visual QA loop:** Even multimodal 4B models miss subtle clipping, backwards normals, dark lighting, or off-center framing that frontier vision models catch immediately on midpoint renders.
3. **6 GB VRAM Sequential Scheduling Rule (Mandatory on RTX 3060):**
   - Your RTX 3060 Laptop GPU has **6 GB VRAM**. You **cannot** keep `qwen3.5:4b` (~3.3 GB) or `gemma4:12b-it-qat` loaded in Ollama while Blender Cycles OptiX renders (~1.5–3.5 GB VRAM) without OOM or severe host-RAM thrashing.
   - **Fix:** Always run sequentially:
     1. Run Ollama SLM → output validated `beat_manifest.json` (and script).
     2. Unload Ollama (`keep_alive: 0` / TechRadar's `free_gpu()`).
     3. Run CPU **Kokoro-82M** + **Faster-Whisper** for narration & word timestamps (0 GB VRAM).
     4. Run headless **Blender** on RTX 3060 (`--background --disable-autoexec`) using full 6 GB VRAM.
4. **Hard Security Rule for Headless Blender (`--disable-autoexec`):**
   - `.blend` files can embed Python auto-run scripts/drivers. Always invoke headless Blender with `--disable-autoexec`, never pass untrusted external `.blend` files directly from web/Telegram into Blender, and keep creative rendering isolated outside TechRadar Brain's hardened security containers (`AGENTS.md` Rules 2, 11, 12).

---

### 6.3 The Winning "Compiler Pattern" to Make TUF SLMs + Blender Actually Work

If you want TUF's local SLMs (`qwen3.5:4b` / `gemma4:12b-it-qat`) to generate genuinely good 3D motion videos **offline** with Blender on TUF:

1. **Let Frontier AI (Antigravity) Build the Deterministic Engine ONCE:**
   - Create one studio `.blend` template on TUF (warm key + cool rim lighting, clean dark studio backdrop, depth-of-field camera rig, OptiX denoiser preset).
   - Write one rock-solid Python compiler (`compile_manifest.py`) with 6 tested primitives: `place_glb`, `camera_dolly_dive`, `camera_orbit`, `boolean_cutaway`, `emissive_highlight`, and `exploded_view`.
   - Build a reusable local folder of real multi-part `.glb` props (`~/3d-studio/assets/` — populated via Tripo3D/fal.ai/BlenderKit CC0/NIH 3D/Build123d CAD) with a small `catalog.json` describing each prop's ID, size, and internal sub-parts.
2. **Restrict the Local TUF SLM to JSON Direction Only:**
   - Given a study note or topic, `qwen3.5:4b` (or `gemma4:12b-it-qat`) ONLY outputs:
     - a tight 45–60 s narration script, and
     - a schema-validated **`beat_manifest.json`** choosing from `catalog.json` asset IDs + the 6 tested animation primitives.
   - Because the SLM **never writes raw `bpy` code**, syntax crashes drop to **0%** and visual polish stays locked to your studio template!
3. **Render Locally on TUF RTX 3060 + Auto-Sync Audio/Captions:**
   - Local **Kokoro-82M** + **Faster-Whisper** lock every beat to exact millisecond word timings → **Blender EEVEE Next** renders a 60 s 1080p 30 fps explainer in **~5–15 minutes** (or **Cycles OptiX** overnight during the `01:00–05:00` night window) → **FFmpeg** burns word-level captions + causal SFX!

### 6.4 Summary Recommendation for You

- **Installing Blender on TUF is 100% worth it** — your RTX 3060 (6 GB) is a great local EEVEE Next / Cycles OptiX render machine that saves cloud video costs and renders real 3D cutaways no diffusion model can match.
- **For highest-quality creative videos today:** Install Blender on TUF, drive it from **Antigravity (frontier model + Tripo3D/fal.ai/BlenderKit + `blender_blender` or SSH headless `bpy`)**, and let TUF's RTX 3060 handle the GPU rendering.
- **For 100% offline TUF SLM automation:** Pair TUF Blender with the **JSON Compiler Pattern (Mode 2B)** above — never let a 2B–4B SLM freehand raw `bpy` scripts.

---

### 6.5 Mode 1 Without Extra LLM API Spend: Bridging Antigravity `agy` CLI → Blender on TUF

You already have **`agy` CLI installed on your Mac** (`/Users/siddumanju/.local/bin/agy`, verified with `--print` / `-p`, `--output-format json|stream-json`, `--json-schema`, `--model`, `--effort`, and `acp`). Because `agy` runs on your **existing Antigravity plan quota**, you do **not** need to pay separate per-token OpenAI/Anthropic/Gemini API bills to power Mode 1!

Two clean, zero-extra-API-cost bridges between `agy` (Mac) and Blender (TUF RTX 3060):

1. **Bridge A — Headless SSH Render Pipeline (Simplest, 100% Scriptable):**
   - `agy -p` runs on your Mac (using your existing Antigravity quota + skills), writes `beat_manifest.json` and custom `bpy` scene scripts, uploads them over Tailscale to `igniter_sid@jarvis:~/3d-studio/`, unloads Ollama (`free_gpu`), runs headless Blender (`blender -b --disable-autoexec ... -E BLENDER_EEVEE` or `-E CYCLES -- --cycles-device OPTIX`), downloads midpoint test PNGs for visual inspection, fixes any lighting/framing flaws, and exports the final MP4.
2. **Bridge B — Live Blender MCP Over Loopback Tailscale SSH Tunnel (Interactive):**
   - Run Blender 5.1+ with the official Blender Lab MCP add-on on TUF bound strictly to loopback (`127.0.0.1:9876`, compliant with `SEC-02`).
   - Tunnel it over Tailscale SSH from Mac:
     ```bash
     ssh -N -L 9876:127.0.0.1:9876 igniter_sid@jarvis
     ```
   - Antigravity App / `agy` CLI on Mac then drives `blender_blender` directly on TUF's RTX 3060!

**Honest Cost Breakdown for Mode 1 via `agy` CLI:**
- **Frontier LLM brain & custom `bpy` coding:** **\$0 extra** (uses your Antigravity plan quota; tip: use faster/lighter models for routine script tweaks and reserve flagship reasoning for complex 3D choreography so you conserve quota).
- **Narration & word timestamps:** **\$0** (local CPU Kokoro-82M + Faster-Whisper on TUF).
- **3D GPU Rendering:** **\$0** (TUF RTX 3060 EEVEE Next / Cycles OptiX).
- **3D `.glb` Props:** **\$0** when sourced from free CC0 libraries (**BlenderKit Free**, **Sketchfab CC0**, **NIH 3D**, **Poly Haven**, **Build123d** CAD, or local `Hunyuan3D-2mini` geometry + Blender procedural PBR), or **~\$0.10–\$0.50/prop** only when you intentionally opt into Tripo3D / fal.ai for bespoke objects.

---

### 6.6 Mode 2 Deep Dive (`qwen3.5:4b` + `gemma4:12b-it-qat`): Avoiding "Boring Template Videos" With a Composable 3D Motion Grammar

#### Can `gemma4:12b-it-qat` + `qwen3.5:4b` on TUF Generate Truly Good Videos?
- **`gemma4:12b-it-qat` (Creative Director / Storyboarder):** Dramatically stronger than 2B/4B at storytelling hooks, spatial metaphors, and multi-beat 3D composition. On 6 GB VRAM + 16 GB RAM it partially offloads to system RAM (~5–15 tok/s), which is totally fine because writing a 500-token scene manifest takes ~30–60 seconds (or runs overnight).
- **`qwen3.5:4b` (Fast Validator & Repair):** Fits 100% in 6 GB VRAM (~3.3 GB) for rapid Pydantic schema validation, timing checks, and caption formatting.

#### Why Mode 2 Does NOT Have to Look Like a Rigid "Template Format"
A **rigid template** repeats the same 3 camera spins on every video (which feels repetitive immediately). Instead, Mode 2 uses a **Composable Genre & 3D Motion Grammar** (built *once* by Mode 1 / `agy`, then freely combined by `gemma4:12b-it-qat` for every new topic!):

1. **Genre Direction Packs (Lighting + Lens + World + Shaders + Camera Feel):**
   - `medical-anatomy`: Clinical studio rim lighting, subtle subsurface scattering, 85 mm macro lens, organic heartbeat/breathing motion.
   - `mechanical-engineering`: Brushed metal HDRI, crisp blueprint grid floor, precision orthographic-to-perspective reveals, exploded views.
   - `space-physics`: Deep void + strong solar rim light, wide 24 mm slow orbital tracking, gravitational grids & particle streams.
   - `cs-systems-ai`: Midnight Aurora glass studio, translucent architectural tiers, glowing Bezier data-packet flows.
   - `history-diorama`: Miniature tabletop tilt-shift depth-of-field, warm golden-hour key light, tactile matte/wood/stone shaders.
2. **20–25 Parameterized 3D Motion & Simulation Primitives (Mixed Freely Per Beat):**
   - **Camera:** `dolly_dive(target, depth)`, `macro_rack_focus(from, to)`, `whip_pan(deg)`, `orbit_reveal(deg, elev)`, `impact_shake(amp, decay)`, `tube_flythrough(curve)`.
   - **Physical & Story Motion:** `boolean_cutaway(axis, progress, cap_mat)`, `exploded_assembly(spread, order)`, `oscillate_piston(rpm, stroke)`, `rotate_gears(rpm, ratio)`, `pulse_organ(bpm, amp)`, `flow_particles(curve, count, speed, color)`, `heat_ramp(c1, c2)`, `fracture_shatter(point)`, `x_ray_ghost(opacity)`, `spring_pop_in(overshoot)`.
3. **Result — Topic-Customized 3D Motion With 0% `bpy` Crash Rate:**
   - *"How a Heart Attack Happens"* → `medical-anatomy` + `pulse_organ` → `tube_flythrough` → `flow_particles(blood)` → `boolean_cutaway` → `impact_shake` + red alert glow.
   - *"How a Jet Engine Works"* → `mechanical-engineering` + `exploded_assembly` → `rotate_gears(turbine)` → quarter `boolean_cutaway` → blue-to-orange `flow_particles`.
   - *"How a B+ Tree Works"* → `cs-systems-ai` + glass tier reveal → `flow_particles(query)` → `emissive_highlight(leaf)` → `orbit_reveal`.
4. **How Mode 1 + Mode 2 Work Together as One System:**
   - **Use Mode 2 (TUF `gemma4:12b` + `qwen3.5:4b` + Composable Motion Grammar)** for unlimited, **\$0/video** daily automated study explainers (and every time you add a new motion primitive or `.glb` prop, Mode 2 permanently gets smarter!).
   - **Use Mode 1 (`agy` CLI on Mac → SSH / MCP → Blender on TUF RTX 3060)** whenever a flagship video needs a brand-new one-off custom physics rig, bespoke animation, or visual art-direction polish — and then save any great new motion primitive back into Mode 2's library!

```mermaid
flowchart TB
    subgraph M1["Mode 1: Flagship & Custom Studio (Mac agy CLI -> TUF RTX 3060)"]
        AGY["Mac agy CLI (Antigravity Plan Quota, $0 Extra LLM API)"] --> BPY["Custom bpy Rigs, New Genre Packs & Visual Frame QA"]
        BPY -->|Promote reusable motion primitives & .glb assets| LIB["TUF Shared 3D Grammar Library (Genre Packs + 25 Motion Primitives + .glb Catalog)"]
    end

    subgraph M2["Mode 2: Unlimited $0 Offline Automation (100% on TUF)"]
        TOPIC["Study Note / Topic"] --> G12["gemma4:12b-it-qat (Creative Director: Script + Genre + Beat Choreography)"]
        G12 --> Q4["qwen3.5:4b (Strict JSON Schema Validator)"]
        Q4 --> MAN2["beat_manifest.json"]
        TOPIC --> VOICE["Kokoro-82M CPU + Faster-Whisper (Word Timestamps)"]
        LIB --> COMP["Deterministic Blender bpy Compiler (0% Syntax Crashes)"]
        MAN2 --> COMP
        VOICE --> COMP
    end

    COMP --> FREE["Unload Ollama (free_gpu) -> Full 6 GB VRAM"]
    BPY --> FREE
    FREE --> BLEND["Blender Headless on TUF RTX 3060 (EEVEE Next / Cycles OptiX, --disable-autoexec)"]
    BLEND --> FF["FFmpeg Word-Synced Captions + Causal SFX (+33 ms) -> Final MP4"]
```

---

## Part 7 — Primary Source References

### Local Environment & Repository Primary Sources
1. OpenDesign Catalogue Stubs: `~/.gemini/config/plugins/open-design/skills/{remotion,threejs,fal-3d,fal-generate,fal-kling-o3,sora}/SKILL.md`
2. OpenDesign Active Motion Skills: `~/.gemini/config/plugins/open-design/skills/{motion-design,video-hyperframes,oil-motion}/SKILL.md`
3. HyperFrames Plugin & 3D/Audio References: `~/.gemini/config/plugins/hyperframes/skills/hyperframes/SKILL.md`, `references/{types/3d.md,types/explainer.md,runtimes.md,path-tracing.md,sound.md,story.md}`, `hyperframes-cli/SKILL.md`, `media-use/SKILL.md`
4. Blender & CAD MCP Definitions: `~/.gemini/config/plugins/blender/skills/blender/SKILL.md`; `~/.gemini/antigravity/mcp/cad_cad/{blender_studio_render.json,blender_mcp_execute.json}`
5. Tripo 3D & Kling AI Plugins: `~/.gemini/config/plugins/tripo-3d/skills/tripo-3d/{SKILL.md,resources/capabilities.md,resources/regions.md}`; `~/.gemini/config/plugins/kling-ai/skills/{kling-ai,kling-ai-generate-video}/SKILL.md`
6. gstack Design Motion: `~/.gemini/config/plugins/gstack/skills/design-motion/{SKILL.md,sections/motion.md}`
7. TechRadar Brain Repository: `AGENTS.md`, `compose.yaml`, `03_Local_Models_Research.md`, `apps/web/package.json`, `apps/web/src/components/diagrams/{interactive-diagram.tsx,live-pipeline.tsx}`

### Official Documentation, Repositories & Peer-Reviewed Papers
8. **Remotion Official Documentation** — `@remotion/three` (`ThreeCanvas`), Headless WebGL (`--gl=angle`, `swangle`/`swiftshader`), and `@remotion/captions`: https://www.remotion.dev/docs/three · https://www.remotion.dev/docs/gl-options · https://www.remotion.dev/docs/captions
9. **Three.js Official Documentation & Clipping Stencil Reference** — `WebGLRenderer.localClippingEnabled`, `Material.clippingPlanes`, `webgl_clipping_stencil.html`: https://threejs.org/docs/ · https://github.com/mrdoob/three.js/blob/master/examples/webgl_clipping_stencil.html
10. **Blender Official Documentation & Blender Lab MCP Server** — Python API (`bpy`), CLI Headless Rendering (`-b`, `--cycles-device OPTIX`), EEVEE Next, and Blender 5.1+ MCP Server: https://docs.blender.org/api/current/ · https://docs.blender.org/manual/en/latest/advanced/command_line/arguments.html · https://www.blender.org/lab/mcp-server/
11. **Tripo3D Official Developer Documentation**: https://developers.tripo3d.ai/en · https://platform.tripo3d.ai/docs
12. **fal.ai Official 3D Model Catalog & Pricing API**: https://fal.ai/models · https://fal.ai/pricing
13. **TRELLIS** — Xiang, J., Lv, Z., Xu, S., et al. (2024), *Structured 3D Latents for Scalable and Versatile 3D Generation*, `arXiv:2412.01506` · https://github.com/microsoft/TRELLIS
14. **Hunyuan3D 2.0** — Tencent Hunyuan3D Team (2025), *Hunyuan3D 2.0: Scaling Diffusion Models for High Resolution Textured 3D Assets Generation*, `arXiv:2501.12202` · https://github.com/Tencent-Hunyuan/Hunyuan3D-2
15. **TripoSR** — Tochilkin, D., Pankratz, D., Liu, Z., et al. (2024), *TripoSR: Fast 3D Object Reconstruction from a Single Image*, `arXiv:2403.02151` · https://github.com/VAST-AI-Research/TripoSR
16. **Video Diffusion Physical & 3D Consistency Benchmarks** — *PhyGenBench* (`arXiv:2410.05363`); *WorldSimBench* (`arXiv:2410.18072`); *VBench-2.0* (`arXiv:2503.21755`)
17. **Open-Weight Video Diffusion Repositories** — Wan2.1 (`https://github.com/Wan-Video/Wan2.1`); LTX-Video (`https://github.com/Lightricks/LTX-Video`)
18. **Speech Timestamp & Forced Alignment Primaries** — *WhisperX* (Bain et al., 2023, `arXiv:2303.00747`, `https://github.com/m-bain/whisperX`); `https://github.com/SYSTRAN/faster-whisper`; `https://github.com/thewh1teagle/kokoro-onnx`
19. **Practitioner Production Breakdown (Zack D. Films Pipeline)** — 3D Generalist Chris Reilly's studio pipeline breakdown (Blender + BlenderKit + Cascadeur + EmberGen + Flamenco + After Effects): `chrisreillyportfolio.com` (first-hand artist portfolio breakdown, not an academic paper).
