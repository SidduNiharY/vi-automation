---
name: vi-director
description: Antigravity-native zero-cost Tier 1 video production director for V&I Automation. Orchestrates end-to-end research, canonical StorySpec authoring, VSEC-39 commercial license enforcement, Archify 1080p60 choreographies, Nano Banana scene art + Depth Anything V2 Small 2.5D parallax, blended Kokoro-82M TTS + Parakeet/Whisper word alignment, HyperFrames 16:9 & 9:16 composition, 5-layer automated QA, two-pass -14 LUFS mastering (preserving C2PA), Canva 3-variant A/B thumbnails, and dry-run outbox packaging.
---

# V&I Director — Tier 1 Zero-Cost Studio Production Skill

Use this skill whenever producing, previewing, auditing, or packaging a **V&I Automation** episode (`16:9` YouTube Long-Form, standalone `9:16` Short/Reel, or 3–5 derived `9:16` Shorts/Reels) on **MacBook Air M4** at **\$0 API cost** (`VI_ALLOW_CLOUD_AI=false`).

Before modifying code or specifications, align with:
- `AGENTS.md` (non-negotiable `VSEC-01`..`VSEC-40` security & coexistence rules)
- `01_Idea_Monetization_and_Story_Pipeline.md` (3 starter profiles & 6 anti-slop guardrails)
- `03_Media_Tier_Matrix_and_Plugins.md` (Tier 1 vs. Tier 2 adapter contracts & `VSEC-39` matrix)
- `04_Upgrades_ZeroCost_and_Tier2.md` (`U1`–`U10` studio-grade zero-cost upgrades)

---

## 1. Non-Negotiable Runtime & Commercial License Rules

1. **Pinned Node `v22.21.1` Only:** Never use default macOS PATH `node v20.19.6` (fails HyperFrames `>= 22.19`). Always run via `scripts/run_node.sh` or the pinned wrappers:
   - **HyperFrames (`v0.10.43`):**
     ```bash
     /Users/siddumanju/.nvm/versions/node/v22.21.1/bin/node packages/media-runner/bin/vi-hyperframes.mjs <cmd>
     # Under the hood invokes:
     # /Users/siddumanju/.nvm/versions/node/v22.21.1/bin/node /Users/siddumanju/.gemini/config/plugins/hyperframes/skills/hyperframes/scripts/plugin-cli.mjs <cmd>
     ```
   - **Archify (`v3.3.0`):**
     ```bash
     /Users/siddumanju/.nvm/versions/node/v22.21.1/bin/node packages/media-runner/bin/vi-archify.mjs <cmd>
     # Under the hood invokes:
     # /Users/siddumanju/.nvm/versions/node/v22.21.1/bin/node /Users/siddumanju/.gemini/config/plugins/archify/skills/archify/bin/archify.mjs <cmd>
     ```
2. **`VSEC-39` Commercial License & Content ID Gate:**
   - **PERMANENTLY BANNED:** `facebook/musicgen-*` / `AudioCraft` (`CC-BY-NC 4.0` — **always set `"bgm": {"mode": "none"}` in HyperFrames `audio_request.json` so unauthenticated fallback never triggers!**), HyperFrames' `bundled.sfx` folder (sourced under `Pixabay Content License` — **banned due to rogue Content ID claims that globally block >60s Shorts!**), `VoiceStudio` default `k2-fsa/OmniVoice` (`CC-BY-NC`), `F5-TTS` (`CC-BY-NC`), `edge-tts`, `ElevenLabs Free`, `FLUX.1-dev`, `SDXL Turbo`, `Depth Anything V2 Base/Large/Giant` (`CC-BY-NC` — **only Small 24.8M is Apache 2.0!**), `PuLID`, `InsightFace`, `IP-Adapter-FLUX/FaceID`, `CC BY-SA` media, `Reddit` free API, `pytrends`, and `Sora 2`.
   - **APPROVED TIER 1 STACK:** `Kokoro-82M-ONNX` (Apache 2.0), `Parakeet TDT 0.6B` (CC-BY-4.0) / `faster-whisper` or `whisper.cpp` (MIT), `ACE-Step 1.5 (2B)` (MIT) / `FreePD` (`CC0`) / Openverse (`cc0,pdm,by`) / `packages/media-runner/src/procedural-audio.mjs` (`ORIGINAL`), Antigravity Nano Banana (`image-generator`), `Depth Anything V2 Small (24.8M)` (Apache 2.0), Natural Earth (`CC0`) + `VID3Geo` (`U1`), and offline SIL `OFL-1.1` fonts (`packages/media-runner/assets/fonts/`).
3. **Zero External CDN Fetches in Compositions (`VSEC-06`):** Every HyperFrames composition must render identically inside `network_mode: none` (`vi-renderer`). Bundle fonts from `packages/media-runner/assets/fonts/` and vendor scripts from `packages/media-runner/assets/vendor/` under the project's `assets/` directory. Never link `fonts.googleapis.com` or `cdn.jsdelivr.net`.

---

## 2. End-to-End 10-Stage Production Workflow

### Stage 1 — Verified Topic Discovery & Fact Grounding (`GATE-PROVENANCE`)
- Select target profile from `config/profiles/{tech_ai_explainers,history_psych_stories,scifi_original_shorts}.yaml`.
- For **Profiles 1 & 2**: verify every quantitative or historical claim against **≥ 2 distinct registrable domains** (or **1 official primary source**: arXiv, PubMed/PMC OA Commercial, GitHub release/spec, `.gov`, official engineering docs). Optionally query `techradar-vault` MCP (`search_notes`, `read_note` — strictly excluding `Clippings/`).
- For **Profile 3 (`scifi_original_shorts`)**: 100% air-gapped local Lore & Character Bible (`SourcingMode.LOCAL_LORE_AIRGAPPED`).

### Stage 2 — Canonical `StorySpec` Compilation & `VSEC-39` / `U8` Validation
Author `story_spec.json` conforming to `vi_automation.schemas.story_spec.StorySpec`:
- **Visual Diversity (`GATE-ORIGINALITY`):** Include **≥ 2** distinct `VisualGrammar` values for Shorts/Reels and **≥ 3** for Long-Form (`archify_choreography`, `hyperframes_kinetic`, `parallax_25d`, `animated_map`, `procedural_3d`, `archival_broll`), avoiding the exact grammar sequence of the last 5 episodes.
- **Retention & Pacing (`U8`):**
  - Beat 0 (`0.0–1.5s`): `has_opening_motion: true`, `is_filler_intro: false`, bold visual curiosity gap on Frame 0.
  - Pattern interrupt (`pattern_interrupt: true` or grammar switch) every `4–7s` (Shorts/Reels) or `15–25s` (Long-Form).
  - Optional `seamless_loop: true` where the final narration clause bridges directly into Beat 0 Word 1.
  - Script `<= 15%` 8-gram overlap against `provenance.source_excerpts`.
- **Vertical Safe Zones (`9:16` `1080×1920`):** Every beat targeting Shorts/Reels enforces `caption_y <= 1248` and `caption_x_min >= 120`, `caption_x_max <= 888`.
- **Run Pre-Render Compliance Validator:**
  ```bash
  uv run python -m vi_automation.compliance.validate <episode_dir>/story_spec.json
  ```
  Abort immediately on any `BannedLicenseError`, `PacingViolationError`, or `PlagiarismOverlapError`.

### Stage 3 — Archify 1080p60 Animated Choreography Clips
For every beat with `visual_grammar: "archify_choreography"`:
1. Read `/Users/siddumanju/.gemini/config/plugins/archify/skills/archify/references/story-authoring.md`.
2. Author `<episode_dir>/archify-choreography.json` (`schema_version: 1`) using appropriate diagram families (`architecture`, `dataflow`, `sequence`, `workflow`, `timeline`, `waterfall`, etc.), component morphing (`transition`), `trace` animations, and `metrics` (`before -> after`).
3. Validate and render directly to **1080p60 MP4** (plus `.still.svg` for carousels/thumbnails `U10`):
   ```bash
   /Users/siddumanju/.nvm/versions/node/v22.21.1/bin/node packages/media-runner/bin/vi-archify.mjs \
     story validate <episode_dir>/archify-choreography.json --json
   /Users/siddumanju/.nvm/versions/node/v22.21.1/bin/node packages/media-runner/bin/vi-archify.mjs \
     story video <episode_dir>/archify-choreography.json <hf_dir>/assets/archify-clip.mp4 --format mp4 --fps 60
   ```

### Stage 4 — Bespoke Scene Art, 2.5D Depth-Parallax & Text-Behind-Subject (`U1`, `U2`)
- Generate crisp scene visuals via Antigravity Nano Banana (`image-generator`) or clean deterministic vector/procedural canvas art.
- For `parallax_25d` beats (`U2`): pair `scene-hero.png` with a pixel-aligned depth map from **Depth Anything V2 Small (24.8M, Apache 2.0 ONLY)** and mount `packages/media-runner/components/depth-parallax-25d-u2.html`.
- For Magazine Text-Behind-Subject beats (`U2`): extract foreground matte via `vi-hyperframes remove-background <in.png> -o <cutout.png>` (`u2net`) and mount `packages/media-runner/components/text-behind-subject-u2.html` (`data-layout-allow-occlusion` on the cutout layer, 30–55% glyph coverage).
- For geospatial story beats (`U1`): mount `packages/media-runner/components/animated-map-u1.html` with `packages/media-runner/assets/geo/natural-earth-110m-simplified.topo.json` + `d3-geo-topojson.js` (0 external map tiles).

### Stage 5 — Signature Blended Voiceover, Timestamps & Claim-Free Foley (`U6`, `U7`)
1. **Narration (`Kokoro-82M-ONNX`, Apache 2.0):**
   - Synthesize per-beat narration using the profile's `voice_blend` (`config/profiles/<profile>.yaml`, e.g., `0.65 * am_michael + 0.35 * af_heart` for `tech_ai_explainers`, or distinct `speaker_map` voices for quotes/dialogue).
   - Trim dead narration pauses (`> 0.35s` → `0.18s`) so Shorts pacing stays crisp (`U7`).
2. **Word-Level Timestamps (`[{id, text, start, end}]`):**
   - Align narration audio via **Parakeet TDT 0.6B** (`CC-BY-4.0`) or `vi-hyperframes transcribe <voice.wav> --model small.en --json`, stripping any Whisper trailing-silence hallucinations (`silencedetect=noise=-35dB:d=0.6`).
3. **100% Claim-Free BGM & Procedural Micro-SFX (`VSEC-39`):**
   - Synthesize deterministic `ORIGINAL` 48 kHz WAV micro-SFX (`synthImpactSub`, `synthWhooshTransition`, `synthDataPulse`, `synthTensionRiser`) and BPM-locked editorial pulse BGM (`synthEditorialPulseBgm`) via `packages/media-runner/src/procedural-audio.mjs`, OR use verified local `ACE-Step 1.5 (2B)` (MIT) / `FreePD` (`CC0`) tracks.
   - Compute SHA-256 hashes for all generated audio/visual files and record them in `story_spec.json` (`provenance.media_assets[]`).

### Stage 6 — Multi-Format HyperFrames Composition & Channel Color Look (`U4`)
Compile `StorySpec` into native HyperFrames HTML+GSAP projects (never center-crop `16:9` into `9:16`!):
- **`16:9` Master (`1920×1080`, 30/60 fps):** Widescreen Archify views, split editorial cards, lower-third captions (`80–120 px` from bottom).
- **Standalone / Derived `9:16` (`1080×1920`, 30/60 fps):**
  - Frame 0 instant visual hook + headline (`<= 5` words per line, `>= 28 px` minimum readable text).
  - Dedicated sub-composition host with `data-track-kind="captions"` rendering 2–3 word active-highlighted caption groups inside **`y <= 1248`** (`>= 672 px` from bottom) and **`x in [120, 888]`** (`x <= 780` below `y = 840`).
  - Apply the channel's `U4` preset from `packages/media-runner/presets/channel-looks.json` (`cobalt-studio`, `warm-archival`, or `amber-cinema`) via `vi-hyperframes media-treatment` on real `<img>`/`<video>` elements and `channel-looks.css` on code-drawn scenes.

### Stage 7 — 5-Layer Automated QA & Visual Inspection (`GATE-QA`)
1. **Structural, Contrast, Motion & Safe-Zone Lint:**
   ```bash
   /Users/siddumanju/.nvm/versions/node/v22.21.1/bin/node packages/media-runner/bin/vi-hyperframes.mjs \
     check <hf_dir> --json --strict --frame-check --safe-zone shorts
   ```
   Must exit with **0 errors** (WCAG AA contrast, zero `first_frame_empty`, zero `sweep_static`, zero `dead_stretch`, zero safe-zone violations).
2. **Contact-Sheet Pixel Review:**
   ```bash
   /Users/siddumanju/.nvm/versions/node/v22.21.1/bin/node packages/media-runner/bin/vi-hyperframes.mjs \
     snapshot <hf_dir> --review --json
   ```
   Inspect generated review sheets directly with `read_file` to confirm typography legibility, subject-matte alignment (`30–55%` text-behind-subject coverage), and clean cut seams.

### Stage 8 — Native M4 Hardware Render & Two-Pass `-14 LUFS` Mastering (Preserving C2PA)
1. **Render Raw Master on MacBook Air M4 (`h264_videotoolbox` + Metal Chrome):**
   ```bash
   /Users/siddumanju/.nvm/versions/node/v22.21.1/bin/node packages/media-runner/bin/vi-hyperframes.mjs \
     render <hf_dir> --gpu --workers 4 --quality looks -o out/raw.mp4
   ```
   *(Never pass `--docker --gpu` on arm64 Mac.)*
2. **Two-Pass EBU R128 Loudness Mastering (`I=-14:TP=-1.0:LRA=11`, `-c:v copy`):**
   - **Pass 1 (Measure):**
     ```bash
     ffmpeg -hide_banner -i out/raw.mp4 -af "loudnorm=I=-14:TP=-1.0:LRA=11:print_format=json" -f null -
     ```
   - **Pass 2 (Linear Apply + Faststart Mux — NEVER pass `-map_metadata -1`!):**
     ```bash
     ffmpeg -y -i out/raw.mp4 \
       -c:v copy \
       -af "loudnorm=I=-14:TP=-1.0:LRA=11:measured_I=<I>:measured_TP=<TP>:measured_LRA=<LRA>:measured_thresh=<TH>:offset=<OFF>:linear=true,aresample=48000" \
       -c:a aac -b:a 192k -ar 48000 -ac 2 \
       -movflags +faststart \
       out/final-master.mp4
     ```
3. **Verify Final Container & Loudness (`ffprobe`):**
   Confirm `1080x1920` (or `1920x1080`), `h264` `yuv420p`, `aac` `48000 Hz` stereo `>= 192 kbps`, `moov` before `mdat` (`faststart`), integrated loudness `-14.0 ± 1.0 LUFS`, and `TP <= -1.0 dBTP`.

### Stage 9 — Multi-Variant A/B Thumbnails & Distribution Multipliers (`U9`, `U10`)
- Score rendered keyframes for Laplacian sharpness + contrast and pass top frames to **Canva MCP (`canva-thumbnail-maker`)** (or deterministic HyperFrames still compositions) to emit **3 distinct A/B variants**:
  1. *Curiosity Gap*
  2. *Bold Stat / Architecture Diagram*
  3. *Dramatic Subject Contrast*
- Emit timestamped YouTube Chapters, `VSEC-39` attribution lines, `.srt` caption sidecars, and optional companion Instagram Carousel slides (`canva-instagram-post` + Archify `.still.svg`).

### Stage 10 — Synthetic-Media Disclosure & Dry-Run Outbox Package (`GATE-DISCLOSURE` + `GATE-PUBLISH`)
- Evaluate `vi_automation.compliance.disclosure.evaluate_synthetic_disclosure(spec)` to set `youtube_contains_synthetic_media` (`status.containsSyntheticMedia`) and `instagram_is_ai_generated` (`is_ai_generated`).
- Compute the final MP4 SHA-256 digest and emit the dry-run outbox bundle (`final-master.mp4`, `story_spec.json`, `qa_report.json`, `disclosure.json`, `CREDITS.txt`, and 3 thumbnail PNGs). Production uploads execute exclusively through `vi-publisher` (`Z3-Pub`) gated by a valid single-use owner confirmation ticket (`VSEC-35`, `VSEC-38`).
