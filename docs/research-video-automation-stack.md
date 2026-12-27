# Video Storytelling Automation Stack — Primary-Source Research Report

> **Workspace:** `/Users/siddumanju/Desktop/Resume Projects/V&I automation`  
> **Scope:** Local plugin & runtime audit, YouTube & Instagram monetization compliance, official publishing APIs, and end-to-end storytelling video architecture & cost/quality tradeoffs.  
> **Verification Standard:** Every finding is traced directly to local `SKILL.md` / `plugin.json` files, live shell runtime probes, or official Google / Meta documentation.

---

## Executive Summary

1. **You already have a production-capable local video engineering stack installed** — led by **HyperFrames (`v0.10.43`)** for deterministic HTML+GSAP-to-MP4 video composition, **Archify (`v3.3.0`)** for validated visual diagram/timeline choreography with direct **1080p60 MP4/WebM export**, **Gemini API (`gemini-api-dev` / `gemini-api-cli`)** for multimodal scripting, 1K–8K RGBA/SVG image generation, expressive TTS, word-level transcription, royalty-free music (`lyria-4`), and AI video (`gemini-omni-1.2-flash`), **VoiceStudio (`v1.0.0`)** for local TTS/cloning/transcription, **Canva MCP** for thumbnails and cross-platform packaging, and **n8n / Langflow** for workflow orchestration.
2. **Critical Local Runtime Gotcha:** Default `node` in PATH is **`v20.19.6`**, which is **below HyperFrames' required `Node.js 22.19+`**. However, **`v22.21.1` is already installed on disk** at `~/.nvm/versions/node/v22.21.1/bin/node` (and Homebrew `v25.9.0` at `/opt/homebrew/opt/node/bin/node`). `ffmpeg 8.1.1`, `ffprobe 8.1.1`, `python3 3.15.3`, `uv 0.10.12`, `bun`, `docker`, and `/Applications/Google Chrome.app` are all ready locally.
3. **Important Plugin Distinction (`open-design`):** Nine popular media skills inside `open-design` (`remotion`, `speech`, `imagen`, `imagegen`, `fal-generate`, `fal-kling-o3`, `fal-lip-sync`, `sora`, `youtube-clipper`) are **catalogue stubs** advertising upstream repos rather than locally installed executables. In contrast, `hyperframes`, `archify`, `voicestudio`, `gemini-api`, `canva`, `n8n`, `langflow`, `comfyui`, plus `open-design`'s `oil-motion`, `video-hyperframes`, and `frame-*` templates are real local assets.
4. **Biggest Monetization Gotcha:** Neither YouTube nor Instagram bans AI-assisted storytelling, **and disclosing AI does not directly penalize monetization**. Instead, channels get demonetized or stripped of recommendation reach by **originality / anti-template enforcement** (YouTube's July 15, 2025 **"Inauthentic Content"** policy update and Instagram's **Aggregator / Unoriginal Content** penalty) and **copyright blocks** (e.g., YouTube Shorts > 1 minute up to 3 minutes are **blocked globally** on any Content ID/manual claim). Our pipeline must enforce structural variety, human editorial sign-off, clean music licensing, and programmatic synthetic-media disclosure flags (`status.containsSyntheticMedia` on YouTube; `is_ai_generated` + C2PA/IPTC metadata on Instagram).

---

## 1. Installed Plugins, Skills & Local Environment Audit

### 1.1 Local Runtime & CLI Readiness

Probed directly on macOS (Apple Silicon `aarch64-apple-darwin`) on this machine:

| Tool / Runtime | Detected Status | Notes & Action Required |
|---|---|---|
| `node` (default PATH) | `v20.19.6` | **Blocker for HyperFrames** (requires `Node.js >= 22.19`). |
| `node` (nvm on disk) | `~/.nvm/versions/node/v22.21.1/bin/node` (`v22.21.1`) | **Ready** — verified passing `archify doctor` (`>= 18`) and satisfies HyperFrames (`>= 22.19`). |
| `node` (Homebrew) | `/opt/homebrew/opt/node/bin/node` (`v25.9.0`) | Available; prefer `v22.21.1` LTS for best native module compatibility. |
| `npm` / `npx` | `11.12.0` | Ready. |
| `ffmpeg` / `ffprobe` | `8.1.1` | Ready (required by HyperFrames render & `oil-motion`). |
| `python3` / `uv` | `Python 3.15.3` / `uv 0.10.12` | Ready. |
| `bun` / `docker` / `git` | `/opt/homebrew/bin/bun`, `/usr/local/bin/docker`, `git 2.51.1` | Ready (`docker` enables reproducible `hyperframes render --docker --strict`). |
| Google Chrome | `/Applications/Google Chrome.app` | Ready (headless Chrome used by Archify `story video` & HyperFrames). |
| `hyperframes` CLI | Not in global PATH | **Expected for plugin installs:** invoked via `node <SKILLS>/hyperframes/scripts/plugin-cli.mjs <cmd>` (pins CLI to plugin version `0.10.43`). |
| `gemini-api` / `heygen` / `n8n` / `langflow` CLIs | Not in PATH | `n8n`, `langflow`, `comfyui`, `voicestudio`, `hyperframes`, `archify` source repos exist under `/Users/siddumanju/.gemini/antigravity/scratch/repos/`. |
| API Keys in shell env | `GEMINI_API_KEY`, `GOOGLE_API_KEY`, `OPENAI_API_KEY`, `FAL_KEY`, `ELEVENLABS_API_KEY`, `HEYGEN_API_KEY` all **unset** | Need to configure chosen provider keys / sign-ins before calling paid APIs. |
| Plugin Accounts (`list_plugin_accounts`) | `gdrive` connected; `canva_canva` MCP server loaded (lazy tools ready); `figma`, `firecrawl`, `notion`, `supabase`, `vercel-plugin`, etc. waiting on sign-in | Canva MCP tools (`create-design`, `export-design`, `generate-image`, `resize-design`, etc.) are available directly via MCP. |

---

### 1.2 Deep Dive: HyperFrames (`v0.10.43`)

- **Plugin Manifest:** `/Users/siddumanju/.gemini/config/plugins/hyperframes/plugin.json` (`hyperframes` by HeyGen, `v0.10.43`, repo `https://github.com/heygen-com/hyperframes`).
- **Invocation Rule:** Never run raw `npx hyperframes` inside a project; always invoke via the pinned launcher:  
  `node /Users/siddumanju/.gemini/config/plugins/hyperframes/skills/hyperframes/scripts/plugin-cli.mjs <command>`  
  *(Source: `/Users/siddumanju/.gemini/config/plugins/hyperframes/skills/hyperframes/references/plugin-installation.md`)*

| Skill | Primary Source Path | Exact Capabilities |
|---|---|---|
| `hyperframes` | `/Users/siddumanju/.gemini/config/plugins/hyperframes/skills/hyperframes/SKILL.md` | Core deterministic HTML+GSAP-to-video engine. Root `index.html` mounts sub-compositions from `compositions/*.html`; every timeline is paused and registered on `window.__timelines["<id>"]` so frame-by-frame seeking yields deterministic MP4 output. Strict render contract (no `Date.now()`, no unseeded `Math.random()`, no network fetches, no CSS transforms colliding with GSAP, 90% action-safe / 80% title-safe zones). Supports 16:9 (1920×1080) and 9:16 vertical (`references/types/vertical.md`) + captions (`references/captions.md` — portrait captions placed ≥ 672 px from bottom / y=1248). |
| `hyperframes-cli` | `/Users/siddumanju/.gemini/config/plugins/hyperframes/skills/hyperframes-cli/SKILL.md` | Full CLI lifecycle: `init`, `lint`, `check --json` (automated lint, runtime, layout, contrast, and `sweep_static` static-frame QA gate), `snapshot` (PNG frame inspection), `timeline` (`move|trim|split|set|duplicate|delete|apply|undo`), `history` (`begin|undo|end`), `measure` (`face|hands|ink|cuts|events`), `beats`, `preview --background`, and `render` (`--quality draft|looks|delivery`, `--docker --strict`, `--batch rows.json`, `cloud render`, `lambda render`, `cloudrun render`). Requires **Node.js 22.19+** and **FFmpeg**. |
| `hyperframes-registry` | `/Users/siddumanju/.gemini/config/plugins/hyperframes/skills/hyperframes-registry/SKILL.md` | ~450 editable HTML/GSAP blocks & components installed directly into `compositions/` via `catalog --query "<english>" --json` and `add <name> --json`. Includes transitions (`beat-freeze-cut`, `chromatic-radial-split`, `cinematic-zoom`), overlays/lower thirds, kinetic typography, caption styles (`caption-clip-wipe`, `caption-editorial-emphasis`), data charts (`bar-chart-race`, `data-chart`), camera moves (`camera-shake`), social/chat cards, and 3D/shader backgrounds. |
| `media-use` | `/Users/siddumanju/.gemini/config/plugins/hyperframes/skills/media-use/SKILL.md` & `references/audio.md` & `references/heygen.md` | Unified media resolver (`resolve` -> `.media/` ledger) and one-shot audio engine (`audio/scripts/audio.mjs`). Supports: **(1) Free/Local:** on-device **Kokoro TTS** (`hyperframes tts`), **Parakeet** (6.05% WER, 5–10× faster than whisper.cpp) or **whisper.cpp** word-level transcription (`hyperframes transcribe`), **Openverse CC BY SFX**, local **background removal matte** (`hyperframes remove-background`, 168 MB model, ~2 fps CPU for text-behind-speaker effects), and local color grading (`hyperframes media-treatment`). **(2) Free with HeyGen Sign-In:** 10k+ music tracks, 75k+ images/icons, 3 min/mo Voice Turbo. **(3) Own API Key / Paid Credits:** **Gemini 3.8 TTS** (`provider: "gemini"`), **ElevenLabs**, **Lyria**, HeyGen video (`$0.018–$0.05/s` at 768p), HeyGen Avatar 6 (`$3–$6/min`), Nano Banana 2.1 / GPT Image / MiniMax H3 stills. |
| `remotion-to-hyperframes` | `/Users/siddumanju/.gemini/config/plugins/hyperframes/skills/remotion-to-hyperframes/SKILL.md` | Ports existing Remotion, Motion Canvas, Lottie, Three.js, p5.js, After Effects, Manim, or Blender outputs into HyperFrames at three levels: **Native** (HTML+GSAP translation + frame-by-frame SSIM `diff`), **Hosted** (canvas/WebGL/Lottie driven by HyperFrames clock), or **Media** (pre-rendered `<video class="clip">` layers). |
| Additional bundled skills | `hyperframes/skills/{reverse-any-video,style-sampling,slideshow,figma}/SKILL.md` | Video style analysis/recreation (`reverse-any-video`), series template consistency (`style-sampling`), HTML decks (`slideshow`), and Figma import (`figma`). |

---

### 1.3 Deep Dive: Archify (`v3.3.0`) — What It Does & How It Fits

- **Plugin Manifest:** `/Users/siddumanju/.gemini/config/plugins/archify/plugin.json` (`archify` by `tt-a1i`, `v3.3.0`, repo `https://github.com/tt-a1i/archify`).
- **Local Verification:** Running `node bin/archify.mjs doctor` under Node `v22.21.1` passed **all 28 checks** (`Archify is ready.`), including all 10 diagram renderers, schema validators, browser visual-check runtime, Explainer runtime, and **Story runtime and playback assets**.
- **Primary Sources:**
  - `/Users/siddumanju/.gemini/config/plugins/archify/skills/archify/SKILL.md`
  - `/Users/siddumanju/.gemini/config/plugins/archify/skills/archify/references/story-authoring.md`

**What Archify Actually Does:**
Archify is far more than a static diagram generator. It is a **schema-validated visual explainer and animated story choreography engine**:
1. **10 Native Semantic Diagram Types:** `architecture`, `workflow`, `sequence`, `dataflow`, `lifecycle`, `erd`, `class`, `tree`, `timeline`, and `waterfall` — all validated against strict JSON schemas and browser-checked (`finalize <type> <candidate.json> <output.html> --quality showcase --json`) with automatic overlap/crossover checks.
2. **Guided Story Choreography & Direct 1080p60 Video Export (`story-authoring.md`):**
   - **Single-Diagram Viewer Walkthrough (`story scan | draft | attach`):** Attaches multi-scene narration points (`anchor` node, `via` edge trace, `caption`, side-panel explanation, and optional pinned code excerpts) with soundtrack synthesis and **1080p at 60 fps WebM (VP9/Opus) or MP4 (H.264/AAC)** export.
   - **Multi-View Component Choreography (`story validate | svg | stage | video`):** Takes a declarative `story-choreography` JSON spec across multiple views (e.g., `timeline` -> `architecture` -> `dataflow`), smoothly **morphs shared components across views** (`step.transition.shared`), runs declarative beat ops (`enter`, `connect`, `fade`, `relabel`, `focus`, `trace`, `metrics` before→after, `detail` code panels), and renders directly from CLI via headless Chrome:
     ```bash
     node bin/archify.mjs story video choreography.json out.mp4 --format mp4 --fps 60
     ```
   - Also outputs dual-theme animated SVGs (`story svg`), static keyframe `.still.svg`, and interactive `.stage.html` players.

**How Archify Fits Our Video Storytelling Pipeline:**
For any storytelling video covering **how something works, historical timelines, business/money flows, tech/AI explainers, systems breakdowns, or investigative case studies**, Archify acts as a **bespoke animated visual-asset generator**:
- Instead of repetitive generic AI B-roll or static slides (which trigger YouTube's "inauthentic content" flags), Archify generates crisp, information-dense, animated 1080p60 MP4 motion-graphic clips (timelines, data flows, step-by-step causal chains, metric shifts).
- Those clips drop directly into **HyperFrames** as `<video class="clip">` layers (or media-level imports per `remotion-to-hyperframes`) alongside voiceover, kinetic captions, B-roll, and music.

---

### 1.4 Audit of Other Installed Video, Audio, Image & Orchestration Skills

| Plugin / Skill | Local Path | Status | Verified Capabilities & Role |
|---|---|---|---|
| **Gemini API (`gemini-api-dev`, `gemini-api-cli`)** | `/Users/siddumanju/.gemini/config/plugins/gemini-api/skills/{gemini-api-dev,gemini-api-cli}/SKILL.md` | **Real & Full-Featured** (SDK `google-genai >= 3.8.0` / `@google/genai >= 3.8.0`; CLI optional install) | All-in-one multimodal backbone: **Scripting/Research** (`gemini-4-neon`, `gemini-4-carbon`, `gemini-helium`, `deep-research-preview-04-2026`); **Images & RGBA/SVG Layers** (`gemini-nano-banana-3` 1K–8K, native transparent PNGs, 3–6 layer decomposition, hard-mask editing, layered SVG); **Video Clips** (`gemini-omni-1.2-flash`: 3s–15s, first/last-frame transitions, extensions up to 30s, up to 6 reference images); **Expressive TTS + Voice Design/Replication** (`gemini-3.8-flash-tts`, `gemini-3.8-flash-lite-tts`, inline `<short pause>`/`<sigh>` tags, `--style` delivery); **Word-Level Transcription** (`gemini-transcribe-1`, up to 8h, 93 languages, word timestamps, diarization); **Royalty-Free Music** (`lyria-4` 48 kHz stereo 45s–5m at **$0.10/song**, multi-turn stem/inpaint editing, SynthID+C2PA; `lyria-3.5` $0.08/song; `lyria-3-clip-preview` $0.04/song); **Automated QA/Policy Rubric** (`gemini-decision-2`, **$0.10 / 1M input tokens**, 0 output tokens, calibrated yes/no/score over video+audio). |
| **VoiceStudio (`voicestudio`)** | `/Users/siddumanju/.gemini/config/plugins/voicestudio/skills/voicestudio/SKILL.md` (repo in `scratch/repos/voicestudio`) | **Real (local server not running yet)** | Local Electron + REST (`http://localhost:3900`) + MCP (`http://localhost:3900/mcp`) backend with OpenAI-compatible `/v1/audio/speech` and `/v1/audio/transcriptions` (`verbose_json`, `srt`, `vtt`), offline voice cloning, voice design, long-form stories/audiobooks, and dubbing. Zero per-character API cost once local models are installed. |
| **Canva (`canva-*` + `canva_canva` MCP)** | `/Users/siddumanju/.gemini/config/plugins/canva/skills/{canva-agent-guide,canva-thumbnail-maker,canva-instagram-post,...}/SKILL.md` | **Real + Live MCP Tools** | `canva-thumbnail-maker` extracts 40–80 real frames from your rendered MP4 via FFmpeg, researches top-performing thumbnails in your category over the last 30 days, and builds editable 16:9 YouTube thumbnails in Canva. Also supports `canva-instagram-post`, `canva-resize-for-social-media`, `canva-bulk-create`, `canva-brand-check`, and `export-design`. |
| **n8n (`n8n` + `n8n-skills`)** | `/Users/siddumanju/.gemini/config/plugins/n8n/skills/n8n/SKILL.md` & `n8n-skills/skills/*/SKILL.md` (repo in `scratch/repos/n8n`) | **Real (16 official workflow authoring skills; CLI not in PATH)** | Visual/headless workflow scheduler and integration engine for webhook triggers, human-in-the-loop approval gates, Google Drive/Notion/Sheets queues, and scheduled publishing to YouTube Data API v3 & Instagram Graph API. |
| **Langflow (`langflow`)** | `/Users/siddumanju/.gemini/config/plugins/langflow/skills/langflow/SKILL.md` (repo in `scratch/repos/langflow`) | **Real (runnable via `uv run langflow run`)** | Python-based visual AI pipeline builder (`lfx`), REST API & MCP server exposure — useful if you want to visually chain script research, fact-checking, and storyboard JSON generation. |
| **ComfyUI (`comfyui`)** | `/Users/siddumanju/.gemini/config/plugins/comfyui/skills/comfyui/SKILL.md` (repo in `scratch/repos/comfyui`) | **Real (local server not running yet)** | Local node-graph generation (`http://127.0.0.1:8188`) for Flux, Wan, Hunyuan, ControlNet image/video pipelines if you want zero-API-cost local visual generation on Apple Silicon / external GPU. |
| **OpenDesign — Real Motion Templates** | `open-design/skills/{oil-motion,video-hyperframes,frame-data-chart-nyt,frame-glitch-title,frame-light-leak-cinema,frame-liquid-bg-hero,frame-logo-outro,frame-macos-notification,frame-flowchart-sticky}/SKILL.md` | **Real local files** (`oil-motion` has 36 files/Python scripts; `frame-*` & `video-hyperframes` are HTML templates) | `oil-motion` provides keyframe-chained video QA, alpha-atlas/chroma compilation, and timeline scripts (primarily for interactive web motion, though its keyframe-chaining QA gate is useful). `frame-*` provides editorial single-frame HTML templates (e.g., NYT-style charts, cinema light-leaks, glitch titles, macOS notifications, sticky flowcharts) that can be adapted into HyperFrames sub-compositions. |
| **OpenDesign — Catalogue Stubs** | `open-design/skills/{remotion,speech,imagen,imagegen,fal-generate,fal-kling-o3,fal-lip-sync,sora,youtube-clipper}/SKILL.md` | **Catalogue Stubs Only** (verified: `"This catalogue entry advertises the skill in OpenDesign"`) | Do **not** include local executable scripts or SDK wrappers. Require installing upstream repos (e.g., `fal-ai-community/skills`, `openai/skills`, `remotion-dev/remotion`) or calling their REST APIs directly if chosen over the already-installed `hyperframes` + `gemini-api` stack. |

---

### 1.5 Notable Uninstalled Plugins / External Ecosystem Additions

Where uninstalled marketplace plugins or external CLIs could add value later:

| Uninstalled Plugin / Tool | Where It Fits in the Pipeline | Recommendation |
|---|---|---|
| **`kling-ai`** (or upstream `fal-kling-o3` via `fal.ai`) | High-cinematic-motion AI B-roll shots (character motion, camera pans, physics-heavy narrative scenes) where `gemini-omni-1.2-flash` or motion graphics aren't enough. | **Optional Phase 2 add-on** via fal.ai REST API or marketplace plugin once core pipeline ships; budget-sensitive (`~$0.07–$0.28+/sec`). |
| **`invideo`** | Rapid prompt-to-stock-video prototyping / SaaS editing. | **Skip for monetizable automation** — heavy template/stock-montage output increases YouTube "Inauthentic Content" risk and reduces programmatic control compared to HyperFrames + Archify. |
| **`zapier`** | No-code SaaS glue (Sheets/Notion -> webhooks -> social schedulers). | **Redundant** — you already have **`n8n`** (+ 16 official `n8n-skills`) and **`langflow`** locally with zero per-task SaaS fees. |
| **`heygen` CLI** (`https://developers.heygen.com/cli`) | Needed only if you want `hyperframes media-use resolve` to search HeyGen's 75k+ image/icon catalog (`media-use/SKILL.md`). `media-use generate` and music/SFX search work on HyperFrames sign-in alone without `heygen` CLI. | Install only if you opt into HeyGen's asset catalog. |
| **`gemini-api` CLI** | Shell-friendly single-binary wrapper for Gemini image, TTS, music, video, transcribe, and decide commands (`gemini-api-cli/SKILL.md`). | **Recommended lightweight install** (or use Python `google-genai >= 3.8.0` / Node `@google/genai >= 3.8.0` directly in pipeline code). |

---

## 2. YouTube & Instagram Monetization Policies for Automated / AI Storytelling

### 2.1 YouTube Partner Program (YPP) Policies (Primary Google Support Sources)

1. **July 15, 2025 Policy Update — "Repetitious Content" Renamed to "Inauthentic Content"**  
   - **Source:** [YouTube channel monetization policies (`support.google.com/youtube/answer/1311392`)](https://support.google.com/youtube/answer/1311392)
   - **Rule:** On July 15, 2025, YouTube renamed its **"repetitious content"** policy to **"inauthentic content"** to clarify enforcement against **mass-produced, heavily templated, or repetitive content** that lacks original and authentic creative effort.
   - **AI Eligibility:** YouTube explicitly clarified this is a clarification, not an AI ban. AI-assisted storytelling channels remain fully eligible for YPP monetization **provided each video delivers original storytelling, unique commentary/narrative value, and meaningful visual/editorial variation** rather than templated slideshows or generic automated TTS factories where videos differ only superficially.
   - **Separate "Reused Content" Policy (Unchanged):** Compiling third-party clips, movie/TV excerpts, or other creators' videos—even with permission—without substantial transformative narrative, critique, or creative editing results in YPP rejection or demonetization.

2. **Altered or Synthetic Content Disclosure Policy**  
   - **Source:** [Disclosing use of altered or synthetic content (`support.google.com/youtube/answer/14328491`)](https://support.google.com/youtube/answer/14328491)
   - **No Direct Monetization Penalty:** Disclosing that a video contains realistic altered or synthetic content **does not limit audience reach or YPP monetization eligibility**.
   - **When Disclosure Is Mandatory:** Required whenever content contains **realistic** AI/altered elements viewers could mistake for real people, places, or events (e.g., realistic AI voice clone of a real person, altered footage of a real event/place, or photorealistic synthetic scenes of fictional real-world events).
   - **When NOT Required:** Clearly unrealistic/stylized content (2D/3D animations, motion graphics, stylized illustrations, fantasy worlds), color grading, or productivity aids (AI script brainstorming).
   - **Enforcement Risk:** Repeatedly failing to disclose realistic synthetic media can lead to content removal, YPP suspension, or other penalties; YouTube may also apply labels unilaterally on sensitive topics (news, elections, health, finance).

3. **YouTube Shorts Monetization & The 3-Minute Copyright Trap**  
   - **Sources:**  
     - [YouTube Shorts monetization policies (`support.google.com/youtube/answer/12504220`)](https://support.google.com/youtube/answer/12504220)  
     - [Understanding three-minute YouTube Shorts (`support.google.com/youtube/answer/15424877`)](https://support.google.com/youtube/answer/15424877)
   - **Shorts Feed Revenue Sharing:** YPP creators must accept the *Shorts Monetization Module*. Ad revenue running between Shorts is pooled monthly by country into the Creator Pool and distributed by share of **engaged views**.
   - **Music Pool Deduction:** Using commercial/licensed music allocates part of your Short's revenue share toward music licensing; **Shorts uploaded without licensed music (or with 100% original / royalty-free audio) keep the full creator allocation** in the pool.
   - **Critical 1-to-3 Minute Shorts Copyright Rule:** Shorts up to **3 minutes (180s)** in square (`1:1`) or vertical (`9:16`) format are supported, **but any Short exceeding 1 minute that receives ANY active copyright claim (manual or Content ID) is blocked globally** until resolved. Using original generated music (e.g., `lyria-4`) or cleared CC0/licensed audio is therefore mandatory for >60s Shorts.

---

### 2.2 Meta / Instagram Monetization & Originality Policies (Primary Meta/Instagram Sources)

- **Sources:**
  - [Instagram Partner Monetization Policies (`help.instagram.com/512371932629820`)](https://help.instagram.com/512371932629820)
  - [Instagram Content Monetization Policies (`help.instagram.com/2635536099905516`)](https://help.instagram.com/2635536099905516)
  - [Continuing Our Work to Make Instagram a Place for Original Content (`about.instagram.com/blog/announcements/continuing-our-work-to-make-instagram-a-place-for-original-content`)](https://about.instagram.com/blog/announcements/continuing-our-work-to-make-instagram-a-place-for-original-content)

1. **Partner vs. Content Monetization Policies:**
   - **Partner Monetization Policies** govern account-level eligibility (Professional account, authentic presence, compliance history, eligible country).
   - **Content Monetization Policies** require that creators only monetize content they **created, helped create, or directly feature in**. Unoriginal, repurposed, or mass-produced low-effort content (including automated text-to-speech clip factories or compilations with minor cosmetic edits like borders, watermarks, or bare subtitles) is ineligible for monetization features (Reels bonuses, Subscriptions, Gifts, Ads on Reels).
2. **Originality & Aggregator Ranking Penalty (2024–2026 Rollout):**
   - Accounts classified as **content aggregators** (re-uploading unoriginal clips across Reels, photos, or carousels without material transformation) are **removed from recommendations** (Reels tab, Explore, non-follower Feed) across a rolling **30-day window**.
   - Identical reposts are subject to **direct replacement** in recommendations by the original post plus attribution labels. Because Reels monetization depends heavily on non-follower recommendation reach, losing recommendation eligibility effectively kills monetization.
   - Standing is monitored in **Settings → Account Status** and **Professional Dashboard → Monetization Status**.
3. **Mandatory AI Labeling ("AI info") & Provenance Metadata:**
   - Meta requires disclosure for photorealistic AI-generated visuals or realistic synthetic audio.
   - Meta **automatically scans uploaded files for C2PA Content Credentials and IPTC provenance metadata** and applies the **"AI info"** label automatically (note: `lyria-4` embeds SynthID + C2PA natively).
   - Unlabeled realistic AI content risks reduced distribution in Explore/Reels and loss of monetization privileges. When publishing via API, creators can explicitly declare `is_ai_generated=true`.

---

### 2.3 Mandatory Architectural Guardrails for Our Pipeline

To keep automated storytelling videos safely monetizable on both YouTube and Instagram, **the pipeline architecture itself must enforce these 6 hard gates**:

| Guardrail | Policy Risk Mitigated | Concrete Pipeline Enforcement Mechanism |
|---|---|---|
| **1. Original Script & Angle Provenance** | YouTube *Inauthentic / Reused Content*; Instagram *Unoriginal Content* | Ground scripts in multi-source research (`deep-research` / primary docs) with an explicit unique narrative thesis, original storytelling structure, and fact-verification log — never scrape-and-paraphrase a single existing video/article. |
| **2. Anti-Template Visual Variety Engine** | YouTube *Inauthentic Content* (July 2025 update) | Ban single-template slideshow factories. Mix at least 3 distinct visual grammar types per episode: **(a)** bespoke **Archify** animated timelines/diagrams, **(b)** custom **HyperFrames** HTML+GSAP kinetic typography & data reveals (varying scene pacing, layouts, and transitions from the 450-item registry), and **(c)** original **Nano Banana 3 / Omni 1.2 Flash** custom art or filmed footage. Gate every render with `hyperframes check --json` (catches `sweep_static` static frames, contrast & layout defects). |
| **3. Mandatory Human Editorial Sign-Off Hook** | YPP & Meta "authentic human creative input" standard | Default to a **Human-in-the-Loop (HITL) approval gate** at two checkpoints: **(a)** Storyboard & Script approval (before expensive media generation), and **(b)** Studio Preview (`hyperframes preview`) + Draft/Private upload inspection before flipping visibility to Public. |
| **4. Clean, Claim-Free Audio & Music Provenance** | YouTube >60s Shorts **global block** on any claim; Shorts music-pool revenue dilution | Use 100% claim-free audio: original narration (human recording, VoiceStudio local voice, or licensed `gemini-3.8-flash-tts`) + original AI-composed score (`lyria-4`, $0.10/track) or verified CC0/cleared BGM. Log audio provenance in `.media/` ledger (`voice_credit`, license, model). |
| **5. Automated Synthetic-Media Classification & API Tagging** | YouTube *Altered/Synthetic Content* penalty; Meta *Unlabeled AI* reach penalty | Run an automated `gemini-decision-2` rubric check on every final render asking: *"Does this video contain photorealistic synthetic people, voices, or real-world events that a viewer could mistake for real?"* If `P(yes) >= threshold`, automatically set `status.containsSyntheticMedia: true` on YouTube `videos.insert` and `is_ai_generated: true` on Instagram `/{ig-user-id}/media`. Never strip C2PA metadata. |
| **6. Platform-Native Cut & Safe-Zone Packaging** | Cross-platform watermark/repost penalties (Instagram downgrades TikTok/YouTube watermarks) | Render **clean, watermark-free master exports** per aspect ratio from HyperFrames (`16:9` 1920×1080 for YouTube Long-form; `9:16` 1080×1920 with captions ≥ 672 px from bottom for Shorts & Reels) with platform-specific hooks, titles, and captions. |

---

## 3. Official Publishing & Automation APIs

### 3.1 YouTube Data API v3 (`videos.insert`)

- **Primary Sources:**
  - [YouTube Data API v3 — `videos.insert` Reference (`developers.google.com/youtube/v3/docs/videos/insert`)](https://developers.google.com/youtube/v3/docs/videos/insert)
  - [YouTube Data API v3 — Quota Calculator (`developers.google.com/youtube/v3/determine_quota_cost`)](https://developers.google.com/youtube/v3/determine_quota_cost)
  - [YouTube Help — Understanding 3-Minute Shorts (`support.google.com/youtube/answer/15424877`)](https://support.google.com/youtube/answer/15424877)

| Dimension | Verified Specification & Engineering Notes |
|---|---|
| **Endpoint & Upload Protocol** | `POST https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status` (always use **resumable upload** for reliability on large MP4s). |
| **Quota Allocation** | Google restructured high-cost endpoints out of the shared 10,000-unit general pool into dedicated buckets: **`videos.insert` has its own dedicated quota bucket of 100 calls/day (1 unit/call)** (legacy docs still quote the old `1,600 units/upload` from the shared 10,000-unit pool, which capped projects at ~6 uploads/day; verify your live project quota in Google Cloud Console → *YouTube Data API v3 → Quotas*, and request an extension via the *Audit and Quota Extension Form* if needed). |
| **Unverified App & Private-Video Lock** | Historically (post–July 28, 2020), videos uploaded via `videos.insert` from unverified API projects were forcibly locked to `privacyStatus: "private"` until passing a **YouTube API Services Compliance Audit**. While Google later relaxed blanket enforcement for some contexts, **unverified Google Cloud OAuth apps remain capped at 100 test users, display consent warnings, and may still hit private-lock or quota audit gates on production publishing**. **Best practice:** Start with `privacyStatus: "private"` (which aligns with our HITL review gate anyway) and submit the Google Cloud OAuth verification + YouTube API Audit form early before automating direct `public` or `publishAt` scheduling. |
| **Required OAuth 2.0 Scopes** | API keys **cannot** upload videos. Use OAuth 2.0 user refresh tokens with narrowest scope: **`https://www.googleapis.com/auth/youtube.upload`** (add `https://www.googleapis.com/auth/youtube.force-ssl` or `youtube` only if managing playlists, thumbnails, or updates). |
| **Synthetic Content Metadata Flag** | Pass **`status.containsSyntheticMedia: true`** (boolean) in `videos.insert` or `videos.update` (`part=snippet,status`). Caveat: `videos.update` replaces the full `status` object (pass all fields to avoid resetting defaults), and `videos.list` does not reliably return `containsSyntheticMedia`. |
| **Automatic Shorts Detection Rules** | There is **no separate Shorts API endpoint**. YouTube automatically classifies any uploaded video as a **Short** if and only if: **(1)** duration is **≤ 3 minutes (180 seconds)**, AND **(2)** aspect ratio is **vertical (e.g., 9:16)** or **square (1:1)**. Landscape (16:9) videos are never classified as Shorts regardless of length. |
| **Custom Thumbnails** | Upload via `thumbnails.set` (`POST /upload/youtube/v3/thumbnails/set?videoId=<id>`) — requires a phone-verified YouTube channel and PNG/JPG ≤ 2 MB (1280×720 recommended). |

---

### 3.2 Instagram Graph API / Instagram API with Instagram Login (Reels Publishing)

- **Primary Sources:**
  - [Instagram Graph API — Content Publishing (`developers.facebook.com/docs/instagram-platform/instagram-graph-api/content-publishing`)](https://developers.facebook.com/docs/instagram-platform/instagram-graph-api/content-publishing)
  - [Instagram API with Instagram Login — Content Publishing (`developers.facebook.com/docs/instagram-platform/instagram-api-with-instagram-login/content-publishing`)](https://developers.facebook.com/docs/instagram-platform/instagram-api-with-instagram-login/content-publishing)

| Dimension | Verified Specification & Engineering Notes |
|---|---|
| **Two Integration Pathways** | **(1) Instagram API with Instagram Login (`graph.instagram.com`):** Direct login for Instagram **Business** or **Creator** accounts without requiring a linked Facebook Page (permissions: `instagram_business_basic`, `instagram_business_content_publish`). **(2) Instagram API with Facebook Login for Business (`graph.facebook.com`):** Requires an Instagram Professional account linked to a Facebook Page (permissions: `instagram_basic`, `instagram_content_publish`, `pages_show_list`); unlocks binary resumable uploads via `rupload.facebook.com`. |
| **Required Account Type** | Must be an Instagram **Professional account** (**Business** or **Creator**; personal accounts cannot publish via API). Note: some older Graph API setups restricted automated publishing to Business accounts — **use an Instagram Business account** for broadest endpoint and resumable-upload compatibility. |
| **3-Step Media Container Workflow** | **Step 1 — Create Container:** `POST /{ig-user-id}/media` with `media_type=REELS`, `video_url=<https-url>` (or `upload_type=resumable`), `caption`, optional `share_to_feed=true`, optional `cover_url` / `thumb_offset`, and **`is_ai_generated=true`** (boolean, default `false`) when applicable -> returns `creation_id`.<br>**Step 2 — Poll Status:** `GET /{creation_id}?fields=status_code` until `FINISHED` (states: `IN_PROGRESS`, `FINISHED`, `ERROR`, `EXPIRED`).<br>**Step 3 — Publish:** `POST /{ig-user-id}/media_publish?creation_id={creation_id}`. |
| **Public URL vs. Resumable Upload** | Standard container creation requires a **publicly accessible HTTPS `video_url`** (valid SSL, US-ASCII characters, no auth/cookies/firewall — Meta's crawler fetches it directly; e.g., short-lived signed HTTPS URL on Cloudflare R2 / AWS S3 / GCS). Alternatively, Facebook Login apps support binary chunked uploads via `POST https://graph.facebook.com/{ig-user-id}/media?upload_type=resumable&media_type=REELS` -> `POST https://rupload.facebook.com/ig-api-upload/{container_id}`. |
| **Video Specs for Reels** | Container: **MP4 or MOV** with `faststart` moov atom (`-movflags +faststart`). Video: **H.264 or HEVC**, progressive scan, closed GOP, 4:2:0 chroma, **23.976–60 fps** constant frame rate, **9:16** recommended (1080×1920, min width 540px). Audio: **AAC**, ≥ 128 kbps, stereo, 48 kHz. Duration: **3s to 15 min** via API (optimize 30–90s for Reels retention). Max size: **1 GB**. |
| **Rate Limits & Quotas** | **Publishing Cap:** Up to **100 API-published posts per rolling 24 hours** per Instagram account (query dynamically via `GET /{ig-user-id}/content_publishing_limit`). **Container Cap:** Max **400 containers per 24 hours**; unpublished containers expire after **24 hours**. **Platform Call Limit:** Business Use Case formula (`4,800 × Impressions` per 24h; monitor `X-Business-Use-Case-Usage` header). |
| **AI Disclosure Parameter** | Pass **`is_ai_generated: true`** on the Reel container (for carousels, set only on the parent carousel container, never children). Meta also auto-detects C2PA/IPTC manifests. |

---

## 4. Recommended Architecture & Plugin Composition Map

### 4.1 End-to-End Pipeline Architecture

```text
[1. Ideation & Deep Research]
   gemini-4-neon / deep-research-preview-04-2026 + (optional Firecrawl / n8n triggers)
          │  verified source dossier + unique narrative thesis
          ▼
[2. Script, Beat Sheet & Storyboard JSON]  ──►  [HITL Checkpoint #1: Approve Script & Visual Plan]
   gemini-4-carbon / gemini-helium (Structured Output JSON: scenes, narration, visual types, music mood)
          │
          ├──► [3A. Voiceover + Word Timestamps]
          │       • Local/Free: VoiceStudio (localhost:3900) OR HyperFrames Kokoro TTS + Parakeet/Whisper
          │       • High-Expressive API: gemini-3.8-flash-tts + gemini-transcribe-1 (word offsets)
          │
          ├──► [3B. Original Music & SFX]
          │       • gemini-api lyria-4 ($0.10/track, 48kHz stereo, SynthID+C2PA, zero Content ID claims)
          │       • HyperFrames media-use (Openverse CC BY SFX / HeyGen 10k BGM catalog)
          │
          └──► [3C. Diverse Visual Assets (Anti-Template Mix)]
                  • Explanatory Diagrams / Timelines / Data Flows -> Archify `story video` (1080p60 MP4)
                  • Custom Illustrations / Cutouts / Layered SVG -> gemini-nano-banana-3 (1K–4K RGBA)
                  • Cinematic B-Roll Shots (selective)           -> gemini-omni-1.2-flash (3–15s MP4) / ComfyUI
                  • Kinetic Type / Charts / Callouts             -> HyperFrames Registry (~450 blocks) + `frame-*`
          │
          ▼
[4. Deterministic Multi-Format Composition & Render]
   HyperFrames (`node v22.21.1` + `plugin-cli.mjs`)
   ├── Master 16:9 (1920×1080 @ 30/60fps) -> YouTube Long-Form
   └── Master 9:16 (1080×1920, captions y ≤ 1248, -movflags +faststart) -> YouTube Shorts + Instagram Reels
          │
          ▼
[5. Automated QA & Monetization Guardrail Gate]  ──►  [HITL Checkpoint #2: Studio Preview / Private Draft]
   • `hyperframes check --json` (layout, contrast, runtime, `sweep_static`)
   • `hyperframes snapshot --review` (visual inspection)
   • `ffprobe` codec/loudness/duration validation (AAC 48kHz, H.264 4:2:0, faststart)
   • `gemini-decision-2` rubric gate (originality check, policy safety, synthetic-media disclosure trigger)
          │
          ▼
[6. Packaging & Multi-Platform Publishing]
   • Thumbnails & Social Covers -> Canva MCP (`canva-thumbnail-maker` using real FFmpeg frames + `export-design`)
   • Orchestration & Scheduling -> n8n workflow (or Python/TS CLI runner)
   • YouTube Upload             -> YouTube Data API v3 (`videos.insert`, `containsSyntheticMedia`, `thumbnails.set`)
   • Instagram Upload           -> Signed HTTPS URL (R2/S3) -> Graph API (`/{ig-user-id}/media` with `is_ai_generated`, poll, `media_publish`)
```

---

### 4.2 Stage-by-Stage Plugin & API Mapping

| Pipeline Stage | Primary Installed Tool / Skill | Fallback / Upgrade Option | Key Output Artifact |
|---|---|---|---|
| **1. Ideation & Research** | `gemini-api` (`deep-research-preview-04-2026`, `gemini-4-neon` with Google Search grounding) | `firecrawl` (once signed in), manual briefs in Notion/Obsidian | `research_dossier.json` (cited primary facts) |
| **2. Script & Storyboard** | `gemini-api` (`gemini-4-carbon` / `gemini-helium` structured JSON output) + `hyperframes` (`SPEC.md` shot contract) | `langflow` visual flow for iterative prompt chains | `storyboard.json` (narration, beat timings, visual asset plan) |
| **3. Voiceover & Word Timestamps** | **Best Quality/API:** `gemini-3.8-flash-tts` (`gemini-api` or `hyperframes media-use` with `provider: "gemini"`) + `gemini-transcribe-1` (or local **Parakeet** via `hyperframes transcribe`) | **Zero-Cost Local:** `voicestudio` (`localhost:3900`) or `hyperframes tts` (Kokoro) + Parakeet; **Human voice:** own recording ingested via `media-use` `audio` line | `assets/voice/*.wav` + `audio_meta.json` (`words[]` with start/end ms) |
| **4. Music & SFX** | `gemini-api` **`lyria-4`** ($0.10/song, 48 kHz stereo, multi-turn stem edits, claim-free) + `hyperframes media-use` (Openverse SFX) | HeyGen signed-in free 10k+ BGM catalog (`media-use resolve`) | `assets/bgm/score.wav` + `assets/sfx/*.wav` |
| **5. Visual Assets (Anti-Template Mix)** | **Diagrams/Timelines/Data:** `archify` (`story video --format mp4 --fps 60`)<br>**Stills/Cutouts/SVGs:** `gemini-nano-banana-3` (`background="transparent"`, layer decomposition)<br>**Motion Graphics:** `hyperframes-registry` (~450 editable GSAP blocks) + `open-design` `frame-*` templates<br>**AI B-Roll:** `gemini-omni-1.2-flash` (3s–15s) | **Zero-Cost Local:** `comfyui` (Flux/Wan/Hunyuan)<br>**Premium Cinematic B-Roll:** `fal-kling-o3` / `sora` (external APIs) | `assets/clips/*.mp4`, `assets/images/*.png`, `compositions/*.html` |
| **6. Composition & Render** | **`hyperframes`** + **`hyperframes-cli`** (run under Node `v22.21.1` via `plugin-cli.mjs`) | `--docker --strict` for deterministic CI renders; `hyperframes cloud/lambda/cloudrun render` for scale | `out/master-16x9.mp4`, `out/master-9x16.mp4` |
| **7. QA & Monetization Gate** | `hyperframes check --json` + `hyperframes snapshot` + `ffprobe` + **`gemini-decision-2`** (`decisions.create` over rendered video+audio) | Human review in HyperFrames Studio (`preview --background`) | `qa_report.json` (pass/fail, `contains_synthetic_media: bool`) |
| **8. Thumbnails & Packaging** | **`canva`** MCP (`canva-thumbnail-maker`, `canva-instagram-post`, `export-design`) | HyperFrames still export (`snapshot`) | `out/thumbnail-yt.png`, `out/cover-ig.png`, `metadata.json` |
| **9. Publishing & Scheduling** | **`n8n`** workflow (or standalone TypeScript/Python publisher) -> **YouTube Data API v3** + **Instagram Graph API** | Upload as YouTube `private` / scheduled `publishAt` for final human check | Published URLs + run ledger |

---

### 4.3 Cost & Quality Tradeoff Matrix (Per 60-Second Short/Reel & Per 5-Minute Long-Form)

| Stack Tier | Components Used | Est. Variable Cost (60s Short/Reel) | Est. Variable Cost (5-Min YouTube) | Quality & Monetization Profile |
|---|---|---|---|---|
| **Tier 1: Zero-API Local Craft** | Local script + **VoiceStudio / Kokoro TTS** + **Parakeet** captions + **Archify** 1080p60 diagrams + **HyperFrames** HTML/GSAP + Openverse SFX / CC0 music + **ComfyUI** stills | **~$0.00** (local compute only) | **~$0.00** (local compute only) | **High originality** (bespoke code-driven diagrams + motion graphics). Weakest link is local TTS expressiveness unless using a recorded human voice or strong VoiceStudio cloned voice. |
| **Tier 2: Recommended Hybrid ("Gemini + Archify + HyperFrames")** | **Gemini 4 Neon/Helium** script + **Gemini 3.8 Flash TTS** + **Parakeet / Gemini Transcribe 1** + **Lyria 4** ($0.10/song) + **Archify** 1080p60 diagrams + **Nano Banana 3** stills/cutouts + 1–2 selective **Omni 1.2 Flash** B-roll clips + **HyperFrames** local render + **Gemini Decision 2** QA | **~$0.25 – $0.90** | **~$1.00 – $3.50** | **Sweet spot for monetizable storytelling.** Studio-grade voice acting, zero Content ID music risk, sharp vector/HTML typography + animated diagrams, deterministic free local rendering, and high visual diversity that clears YPP *Inauthentic Content* and Instagram *Originality* bars. |
| **Tier 3: Heavy Generative AI B-Roll / Avatar ("fal / Kling / Sora / HeyGen")** | Full AI-video shot sequence (10–30 clips via Kling O3 / Sora / HeyGen Video) + HeyGen Avatar 6 ($3–$6/min) + ElevenLabs voice + Cloud Render | **~$3.00 – $12.00+** | **~$15.00 – $60.00+** | Visually flashy, but **highest cost**, slower iteration, character-consistency drift, and **mandatory synthetic-media disclosure** on both platforms. Best reserved selectively for hero scenes inside a Tier 2 HyperFrames composition rather than 100% of runtime. |

---

## 5. Immediate Next-Step Checklist Before Writing Code

1. **Pin Node.js `v22.21.1` for the workspace** (e.g., `.nvmrc` containing `22.21.1` and invoking HyperFrames/Archify with `~/.nvm/versions/node/v22.21.1/bin/node` so `node -v` satisfies HyperFrames' `>= 22.19` requirement).
2. **Run `hyperframes doctor --json`** inside a test project folder via `plugin-cli.mjs` to verify Chrome/FFmpeg/FFprobe bindings end-to-end.
3. **Provision API Credentials (never committed to git):**
   - `GEMINI_API_KEY` (Paid tier required for `gemini-nano-banana-3`, `lyria-4`, `gemini-4-neon`, `gemini-omni-1.2-flash`).
   - Google Cloud OAuth 2.0 client (`youtube.upload` scope) for YouTube Data API v3; plan early for OAuth verification + YouTube Audit if automated `public` publishing is desired.
   - Meta App + Instagram **Business** account token (`instagram_business_basic`, `instagram_business_content_publish`) + a temporary public HTTPS staging bucket (e.g., Cloudflare R2 or S3 presigned URLs) for `video_url` ingestion.
4. **Decide Voice Strategy:** Human recording (zero risk, highest trust), local VoiceStudio clone of your own voice, or `gemini-3.8-flash-tts` custom narrator persona (`voices create --store`).

---

## Primary Sources Index

### Local Plugin & Skill Primary Sources
- `/Users/siddumanju/.gemini/config/plugins/hyperframes/plugin.json`
- `/Users/siddumanju/.gemini/config/plugins/hyperframes/skills/hyperframes/SKILL.md`
- `/Users/siddumanju/.gemini/config/plugins/hyperframes/skills/hyperframes/references/plugin-installation.md`
- `/Users/siddumanju/.gemini/config/plugins/hyperframes/skills/hyperframes/references/captions.md`
- `/Users/siddumanju/.gemini/config/plugins/hyperframes/skills/hyperframes-cli/SKILL.md`
- `/Users/siddumanju/.gemini/config/plugins/hyperframes/skills/hyperframes-registry/SKILL.md`
- `/Users/siddumanju/.gemini/config/plugins/hyperframes/skills/media-use/SKILL.md`
- `/Users/siddumanju/.gemini/config/plugins/hyperframes/skills/media-use/references/audio.md`
- `/Users/siddumanju/.gemini/config/plugins/hyperframes/skills/media-use/references/heygen.md`
- `/Users/siddumanju/.gemini/config/plugins/hyperframes/skills/remotion-to-hyperframes/SKILL.md`
- `/Users/siddumanju/.gemini/config/plugins/archify/plugin.json`
- `/Users/siddumanju/.gemini/config/plugins/archify/skills/archify/SKILL.md`
- `/Users/siddumanju/.gemini/config/plugins/archify/skills/archify/references/story-authoring.md`
- `/Users/siddumanju/.gemini/config/plugins/voicestudio/plugin.json`
- `/Users/siddumanju/.gemini/config/plugins/voicestudio/skills/voicestudio/SKILL.md`
- `/Users/siddumanju/.gemini/config/plugins/gemini-api/skills/gemini-api-dev/SKILL.md`
- `/Users/siddumanju/.gemini/config/plugins/gemini-api/skills/gemini-api-cli/SKILL.md`
- `/Users/siddumanju/.gemini/config/plugins/canva/skills/canva-agent-guide/SKILL.md`
- `/Users/siddumanju/.gemini/config/plugins/canva/skills/canva-thumbnail-maker/SKILL.md`
- `/Users/siddumanju/.gemini/config/plugins/n8n/skills/n8n/SKILL.md`
- `/Users/siddumanju/.gemini/config/plugins/langflow/skills/langflow/SKILL.md`
- `/Users/siddumanju/.gemini/config/plugins/comfyui/skills/comfyui/SKILL.md`
- `/Users/siddumanju/.gemini/config/plugins/open-design/skills/oil-motion/SKILL.md`
- `/Users/siddumanju/.gemini/config/plugins/open-design/skills/video-hyperframes/SKILL.md`
- `/Users/siddumanju/.gemini/config/plugins/open-design/skills/frame-data-chart-nyt/SKILL.md`
- `/Users/siddumanju/.gemini/config/plugins/open-design/skills/{remotion,speech,imagen,fal-generate,sora}/SKILL.md` (verified OpenDesign catalogue stubs)

### Official External Documentation Sources
- YouTube Channel Monetization Policies (July 15, 2025 "Inauthentic Content" update & Reused Content): https://support.google.com/youtube/answer/1311392
- YouTube Disclosing Use of Altered or Synthetic Content: https://support.google.com/youtube/answer/14328491
- YouTube Shorts Monetization Policies: https://support.google.com/youtube/answer/12504220
- YouTube Understanding Three-Minute Shorts (aspect ratio & >1 min copyright block rule): https://support.google.com/youtube/answer/15424877
- YouTube Data API v3 — `videos.insert` Reference (`status.containsSyntheticMedia`, OAuth scopes): https://developers.google.com/youtube/v3/docs/videos/insert
- YouTube Data API v3 — Quota Calculator (`videos.insert` quota buckets): https://developers.google.com/youtube/v3/determine_quota_cost
- Instagram Partner Monetization Policies: https://help.instagram.com/512371932629820
- Instagram Content Monetization Policies: https://help.instagram.com/2635536099905516
- Instagram Original Content & Aggregator Penalty Announcement: https://about.instagram.com/blog/announcements/continuing-our-work-to-make-instagram-a-place-for-original-content
- Meta Instagram Graph API — Content Publishing (Reels Media Containers, `is_ai_generated`, rate limits, `rupload`): https://developers.facebook.com/docs/instagram-platform/instagram-graph-api/content-publishing
- Meta Instagram API with Instagram Login — Content Publishing: https://developers.facebook.com/docs/instagram-platform/instagram-api-with-instagram-login/content-publishing
