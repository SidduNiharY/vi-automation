# 01 — Vision, Monetization Strategy & End-to-End Story Pipeline

**As of 2026-12-25.** Master product and content-pipeline specification for **V&I Automation** — a local-first, security-hardened, dual-tier AI storytelling video production and multi-platform publishing system for **YouTube (Long-Form + Shorts)** and **Instagram (Reels)**.

> **Primary Research Backing:** Every policy, license, API limit, and hardware decision in this document is verified in [research-video-automation-stack.md](docs/research-video-automation-stack.md), [01-story-sourcing-and-network-ingestion.md](docs/research/01-story-sourcing-and-network-ingestion.md), [02-security-networking-and-tuf-coexistence.md](docs/research/02-security-networking-and-tuf-coexistence.md), and [03-media-engines-hardware-and-monetization-ops.md](docs/research/03-media-engines-hardware-and-monetization-ops.md).

---

## 1. Goals & Quality Targets

| Dimension | Target |
|---|---|
| **Core Purpose** | End-to-end AI video automation for high-retention storytelling, explainers, cinematic shorts, and documentary essays across YouTube and Instagram, engineered from day one to qualify for and sustain **YouTube Partner Program (YPP)** and **Instagram Content Monetization**. |
| **Multi-Format Engine** | One canonical `StorySpec` JSON compiles natively into: **(a)** `16:9` YouTube Long-Form (5–15 min), **(b)** standalone `9:16` Shorts/Reels (30–90s), and **(c)** 3–5 auto-derived `9:16` Shorts/Reels per Long-Form episode (re-composed for vertical safe zones — never lazily center-cropped). |
| **Dual-Tier Cost Model** | **Tier 1 (`free_local` / Antigravity + MacBook Air M4 + TUF `jarvis`):** **\$0 / ₹0 API cost** by default (`VI_ALLOW_CLOUD_AI=false`). **Tier 2 (`pro_monetized`):** single config flip (`VI_ALLOW_CLOUD_AI=true`) unlocks ElevenLabs / `gemini-3.8-flash-tts`, `lyria-4` music, `gemini-nano-banana-3`, and selective `gemini-omni-1.2-flash` / Kling O3 / Veo 3.1 hero clips once channel revenue covers spend. |
| **Security Posture** | **TechRadarBrain parity:** zero inbound exposure (`VSEC-01`), loopback-only host bindings (`127.0.0.1:18300` behind Tailscale Serve `:8443`), dedicated `vi-squid` per-client egress allowlists, `network_mode: none` Story Intake Gateway & Chromium Renderer, CaMeL Dual-LLM Reader-Writer isolation, and Outbox-isolated OAuth publishing with single-use owner confirmation tickets. |
| **TUF Coexistence** | Runs cleanly alongside **TechRadarBrain** on `jarvis` (ASUS TUF A15, Ubuntu 26.04.1 LTS, RTX 3060 6 GB VRAM, 16 GB RAM) with disjoint ports, subnets, DB, Squid, Falco drop-ins, and strict GPU blackout windows (`01:00–05:00` & `06:20–06:45 IST`). |
| **Monetization Safety** | Configurable Safety Gate: automated 5-layer QA + owner-only **Telegram Approval Bot** + local **HyperFrames Studio Preview** uploading as Draft/Scheduled by default, with an explicit config toggle for zero-touch scheduled autopilot once tuned. |

---

## 2. Starter Channel Profiles (Global English First)

Global English (US/UK/CA/AU audience) is configured first because it yields **5–10× higher YouTube RPM (\$4–\$15+/1K views)** and delivers the highest vocal naturalness on local Apache 2.0 `kokoro-onnx` TTS. The `ChannelProfile` schema carries `language_code` and `voice_id` fields so Hindi/Hinglish and Telugu profiles plug in later with zero schema changes.

| Profile ID | Niche & Style | Primary Visual Grammars | Story Sourcing Mode | Target Formats |
|---|---|---|---|---|
| `tech_ai_explainers` | **Tech & AI Visual Explainers** (systems breakdowns, how AI/engineering works, release deep dives, architectural case studies) | **Archify** 1080p60 animated diagrams (`architecture`, `dataflow`, `sequence`, `timeline`, `waterfall`) + **HyperFrames** kinetic typography & data charts + bespoke Nano Banana / FLUX.1-schnell illustrations | Official engineering RSS, Hacker News Firebase API, GitHub Releases Atom/REST, arXiv, OpenAlex, Crossref, Hugging Face Daily Papers + **read-only TechRadarBrain vault/MCP** | 16:9 Long-Form (6–12 min) → auto-derives 3–5 9:16 Shorts/Reels; standalone 9:16 Explainers (45–59s) |
| `history_psych_stories` | **Untold History & Psychology Stories** (forgotten historical events, cognitive biases, behavioral studies, human stories) | Faceless visual storytelling: **Depth Anything V2 Small 2.5D parallax** over Nano Banana / FLUX.1-schnell art + **Smithsonian CC0 / Library of Congress / NASA / Wikimedia PD** archival visuals + **Archify** `timeline`/`workflow` clips + HyperFrames editorial captions | Smithsonian Open Access (CC0), Library of Congress JSON, PubMed/PMC OA Commercial, World Bank / OWID (CC BY 4.0), Wikimedia Core REST (`w/rest.php/v1/` leads only), Google Trends RSS, Owner `/idea` queue | 16:9 Documentary Essays (8–15 min) → auto-derives 3–5 9:16 Shorts/Reels; standalone 9:16 Stories (45–59s) |
| `scifi_original_shorts` | **Original Sci-Fi & Speculative Shorts** (serialized micro-cinema, anthology stories, world lore, speculative futures) | Cinematic illustrated & 2.5D parallax sequences + HyperFrames WebGL shaders/light-leaks/glitch frames + consistent Character/World Bible visual sheets (**Tier 2 upgrade:** selective `gemini-omni-1.2-flash` / Kling O3 hero shots) | **100% Air-Gapped Local Postgres Lore & Character Bible** + deterministic narrative state machine (`SEED_SELECT` → `CONTINUITY_RETRIEVE` → `DRAFT_AND_MUTATE` → `CONTINUITY_AUDIT` → `HITL_CANON_COMMIT`) | Standalone 9:16 Cinematic Shorts/Reels (45–90s) + serialized 16:9 Anthology Compilations (8–12 min) |

---

## 3. All Ways to Build Each Pipeline Stage (Primary-Source Comparison Matrix)

Every viable way to implement each stage was researched against primary API specs, licenses, and hardware benchmarks ([docs/research/](docs/research/)):

### 3.1 Story Sourcing & Topic Discovery

| Approach | How It Works | Monetization / Legal Safety | Verdict |
|---|---|---|---|
| **Official APIs & Curated First-Party Feeds (Recommended)** | HN Firebase, GitHub Releases, arXiv, OpenAlex, Crossref, HF Daily Papers, Smithsonian CC0, LoC, PubMed/PMC OA Commercial, OWID/World Bank, Google Trends RSS, YouTube `mostPopular` (30-day TTL) | **Clean:** Explicit commercial-safe APIs & CC0/PD/CC-BY licensing; strict `vi-squid` domain pinning | **Primary for Profiles 1 & 2** |
| **TechRadarBrain Read-Only Vault Bridge** | Consumes verified notes via `TechRadarBrain`'s `FastMCP` (`search_notes`, `read_note`, `SEC-24`) or receive-only Syncthing mirror, **excluding `vault/Clippings/`** | **Clean:** Already fact-checked against ≥ 2 sources inside TechRadarBrain | **Primary Idea Accelerator for Profile 1 & 2** |
| **Local Postgres Lore Bible (Air-Gapped)** | Serialized world/character/timeline/physics canon stored locally with `pgvector` continuity retrieval | **100% Creator-Owned IP:** Zero scraping, zero Reused Content risk | **Primary for Profile 3** |
| **Owner Seed Queue** | Telegram `/idea <topic or URL>`, Obsidian inbox, or Mac REST API submission | **Clean:** Direct human editorial input (strongest YPP authenticity signal) | **Enabled Across All Profiles** |
| **Self-Hosted SearXNG via Squid** | Isolated SearXNG (`duckduckgo`, `bing`, `wikipedia`) behind `vi-squid` for corroboration | **Medium:** Rate-sensitive; keep **OFF by default**, opt-in only for low-volume fact corroboration | **Optional Secondary** |
| **Reddit Data API / `pytrends` / `gutenberg.org` Scraping** | Unofficial scraping or Reddit free-tier API (`100 QPM`) | **BANNED:** Reddit free API explicitly prohibits commercial & AI/ML pipelines; `pytrends` is archived/dead (Apr 2025); Gutenberg bans scraping and restricts trademark reuse | **Permanently Excluded** |

### 3.2 Scripting & Canonical `StorySpec` Compilation

| Approach | Hardware / Cost | Strengths & Limits | Verdict |
|---|---|---|---|
| **Antigravity-Driven Skill on MacBook Air M4** | Mac M4, **\$0 API cost** | Frontier reasoning, multi-turn narrative craft, direct orchestration of Nano Banana + Archify + HyperFrames + Canva MCP | **Primary Tier 1 Flagship Mode** |
| **Local Ollama (`qwen3.5:4b` + `gemma4:e2b-it-qat`) + LangGraph on TUF** | TUF RTX 3060 6 GB (`qwen3.5:4b` ~2.5–3 GB fits cleanly; `12b` stays on M4 16 GB or TechRadar night-only), **\$0 API cost** | Autonomous 24/7 Writer → Fact-Checker → Critic loop; cross-family Reader/Checker separation | **Primary Tier 1 Autonomous TUF Mode** |
| **Gemini API (`gemini-4-neon` + `deep-research-preview-04-2026`)** | Cloud (`VI_ALLOW_CLOUD_AI=true`), ~\$0.05–\$0.20/episode | Best autonomous deep research & long-form structural coherence | **Tier 2 Monetized Upgrade** |

### 3.3 Voiceover & Word-Level Timestamps

| Approach | License (Verified) | Hardware / Cost | Verdict |
|---|---|---|---|
| **`kokoro-onnx` (Kokoro-82M) + Parakeet TDT 0.6B / `faster-whisper` INT8** | **Apache 2.0** (Kokoro) + **CC-BY-4.0** (Parakeet) + **MIT** (faster-whisper) | CPU or < 1 GB VRAM (Kokoro); ~1–3 GB VRAM / CPU (alignment), **\$0** | **Primary Tier 1 Default** |
| **Chatterbox TTS** | **MIT** | ~2.3–3.5 GB VRAM on RTX 3060, **\$0** | **Tier 1 Expressive Narration Option** |
| **VoiceStudio (`localhost:3900`, pinned to `Fun-CosyVoice3` / `Kokoro` / `VoxCPM2` / `Qwen3-TTS`)** | **Apache 2.0 weights** *(AGPL-3.0 local app; outputs unaffected)* | Local Mac or TUF, **\$0** | **Tier 1 Voice-Clone Option (MUST block default `OmniVoice` CC-BY-NC weights!)** |
| **`gemini-3.8-flash-tts` / ElevenLabs Starter+** | Commercial API Terms | ~\$0.014–\$0.027/min (Gemini) / ~\$0.04–\$0.08/1K chars (ElevenLabs) | **Tier 2 Monetized Upgrade** |
| **`edge-tts`, `F5-TTS`, `VoiceStudio OmniVoice`, `ElevenLabs Free`** | **NON-COMMERCIAL / ToS VIOLATION** | Breaks (`Sec-MS-GEC` 403) or violates commercial license | **Permanently Banned** |

### 3.4 Claim-Free Music & SFX (Zero Content ID Risk)

| Approach | License & Content ID Risk | Hardware / Cost | Verdict |
|---|---|---|---|
| **ACE-Step 1.5 (2B) + FreePD (CC0) + Openverse (`cc0,by`) SFX** | **MIT** (ACE-Step) + **CC0 / CC-BY**; zero Content ID claims | < 4 GB VRAM w/ offload (RTX 3060) or M4, **\$0** | **Primary Tier 1 Default** |
| **YouTube Audio Library (Manual Curated Pack)** | Cleared for YouTube (verify IG rights separately) | Local disk library, **\$0** | **Optional YouTube-Only BGM Pack** |
| **`lyria-4` (Gemini API)** | Commercial, claim-free, 48 kHz stereo WAV, SynthID + C2PA | **\$0.10 / song** | **Primary Tier 2 Upgrade** |
| **Meta `MusicGen` (`AudioCraft`) & Pixabay Audio** | **MusicGen weights are `CC-BY-NC 4.0`** (must override HyperFrames unauth fallback!); **Pixabay Audio suffers rogue Content ID claims** that globally block >60s Shorts | N/A | **Permanently Banned** |

### 3.5 Visual Generation & Composition (MacBook Air M4 + RTX 3060 6 GB Reality)

| Visual Layer | Tier 1 (\$0) Engine | Tier 2 (Monetized) Upgrade | Why It Clears Monetization |
|---|---|---|---|
| **Animated Diagrams / Timelines / Data Flows** | **Archify `v3.3.0` (`story video` 1080p60 MP4)** — 10 diagram types + multi-view component morphing | Same (already broadcast-grade) | High information density; eliminates "slideshow factory" look |
| **Motion Graphics, Kinetic Type, Charts, Captions** | **HyperFrames `v0.10.43`** (~450 registry blocks, GSAP, Three.js shaders, `frame-*` editorial templates) | Same + optional cloud/Lambda render | Deterministic frame-exact rendering & automated contrast/layout QA |
| **Custom Illustrations & Character Sheets** | **Antigravity Nano Banana (`image-generator`)** on Mac + TUF **SDXL-Lightning** (Open RAIL++-M, 3–6s) / **FLUX.1-schnell GGUF Q4** (Apache 2.0, 15–30s) / **Z-Image-Turbo** (Apache 2.0) | **`gemini-nano-banana-3`** (1K–8K native transparent RGBA & layered SVG) | Original bespoke visual identity per episode *(**BANNED:** `FLUX.1-dev` & `SDXL Turbo` — Non-Commercial!)* |
| **Cinematic Depth & Motion** | **Depth Anything V2 Small (24.8M, Apache 2.0 ONLY, ~1.2 GB VRAM)** → 2.5D WebGL Depth-Parallax + Ken Burns + `u2net` cutout layering in HyperFrames | Selective 3–15s hero B-roll clips via **`gemini-omni-1.2-flash`** (\$0.07–\$0.104/s), **`fal.ai` Kling O3**, or **Veo 3.1 Lite/Fast** | Native 1080p60 with 0% OOM *(Local 1.3B–2B video models `Wan2.1`/`LTX-Video`/`CogVideoX` are excluded from unattended Tier 1 due to 16 GB host RAM swap thrash; OpenAI **Sora 2 API** was permanently discontinued Sept 24, 2026)* |
| **Archival B-Roll & Photos** | **Smithsonian CC0**, **Library of Congress** (PD), **NASA** (logo/likeness-checked), **Wikimedia Commons / Openverse** strictly filtered to **`PD`/`CC0`/`CC-BY`**, **Pexels** | Same | Zero `CC BY-SA` viral license conflict with YouTube |
| **Thumbnails & Covers** | **Canva MCP** (`canva-thumbnail-maker` over real FFmpeg frames) + HyperFrames still exports | Same | High CTR without template staleness |

---

## 4. Canonical `StorySpec` Multi-Format Compilation Model

Every episode starts as one strict Pydantic v2 **`StorySpec`** (`schema_version: "1.0"`) persisted in Postgres + `data/storyboards/<episode_id>/story_spec.json`.

```text
                       Canonical StorySpec (JSON)
            ┌──────────────────────┼──────────────────────┐
            ▼                      ▼                      ▼
  [Master 16:9 Long-Form]  [Standalone 9:16 Short]  [3–5 Derived 9:16 Shorts/Reels]
  • 1920×1080 @ 30/60fps   • 1080×1920 @ 30/60fps   • Extracts self-contained `clip_candidates[]`
  • Deep narrative arc     • Frame-0 hook (0–2s)      from Long-Form chapters
  • Archify 16:9 views     • Rebuilt 9:16 vertical  • Generates fresh standalone 0–3s hook + payoff
  • Full citations & BGM     HyperFrames layout     • Re-renders Archify & HyperFrames natively at
                             (NOT center-cropped!)    1080×1920 (captions y ≤ 1248, x ∈ [120, 888])
                           • ≤ 59s target (or ≤180s • Watermark-free masters for BOTH YouTube Shorts
                             strictly claim-free)     and Instagram Reels
```

**Mandatory `StorySpec` Fields:**
- `episode_id`, `channel_profile_id`, `language_code`, `target_formats[]` (`youtube_long`, `youtube_short`, `instagram_reel`)
- `narrative_archetype`, `hook_archetype`, `visual_grammar_plan[]` (enforces anti-template rotation)
- `provenance`: `claims[]` (verbatim quote + verified source URL + domain count), `media_assets[]` (SHA-256 + commercial license code + attribution line), `contains_realistic_synthetic_media: bool`
- `beats[]`: ordered timeline beats with `narration_text`, `duration_hint_s`, `visual_grammar` (`archify_choreography | hyperframes_kinetic | parallax_25d | archival_broll | ai_video_clip`), `archify_spec_ref`, `image_prompt` / `asset_sha256`, `caption_emphasis_words[]`, `sfx_cue`, `bgm_energy`
- `derived_short_candidates[]`: explicit beat-range windows + custom vertical hook narration + payoff CTA for auto-deriving 3–5 Shorts/Reels from every Long-Form episode.

---

## 5. The Six Mandatory Monetization & Anti-Slop Guardrails

Directly engineered to pass **YouTube's July 15, 2025 "Inauthentic Content" policy**, **YouTube's 3-Minute Shorts global copyright block**, **YouTube's Altered/Synthetic Content disclosure rules**, and **Instagram's Original Content & Aggregator 30-day recommendation ban**:

1. **Multi-Source Fact Provenance & Claim Verification (`GATE-PROVENANCE`):** Every factual claim requires ≥ 2 distinct registrable domains (offline `tldextract`) OR 1 official primary source (arXiv/PubMed/GitHub/gov/official engineering blog), ≥ 3 for controversial topics, verified verbatim by a cross-family Checker. Any intake-flagged or quarantined document is hard-excluded.
2. **4-Tier Deduplication & Anti-Template Rotation Ledger (`GATE-ORIGINALITY`):**
   - `L1` exact URL/SHA-256 match → skip.
   - `L2` `bge-m3` cosine ≥ `0.90` → merge into raw story cluster.
   - `L3` `bge-m3` cosine ≥ `0.82` against published episodes in the last **180 days** → block duplicate topic.
   - `L4` opening-hook embedding cosine ≥ `0.78` → force new hook rewrite.
   - **Visual-Grammar Rotation:** Requires ≥ 2 (Shorts) / ≥ 3 (Long-Form) distinct visual grammars per video, rejects repeating the exact scene-template sequence of any of the last 5 episodes, and checks `pHash` frame distance against the last 30 episodes.
3. **100% Claim-Free Audio & Commercial License Enforcer (`GATE-LICENSE`):** Blocks render if ANY voice model, image model, music track, or archival clip lacks a verified commercial-cleared license (`Apache-2.0`, `MIT`, `CC0`, `PDM`, `CC-BY-4.0`, `US-GOV-PD`, `PEXELS`, `ORIGINAL`) or carries `share_alike_required: true` (`CC BY-SA`). Zero Content ID audio ensures >60s Shorts are never globally blocked and keeps 100% of the YouTube Shorts Creator Pool allocation.
4. **5-Layer Technical & Visual QA Gate (`GATE-QA`):**
   - `hyperframes check --json --strict --frame-check --safe-zone shorts` (zero JS errors, WCAG AA contrast, zero `sweep_static`, zero `dead_stretch`, zero `first_frame_empty`, vertical caption safe zone `y ≤ 1248`).
   - `hyperframes snapshot --review` visual sheet inspection (Antigravity / TUF `qwen3.5:4b` vision / Tier 2 `gemini-decision-2`).
   - `ffprobe` + EBU R128 loudness check (`I=-14.0 ± 1.0 LUFS`, `TP ≤ -1.0 dBTP`, H.264 `yuv420p`, AAC 48 kHz ≥ 192 kbps, `-movflags +faststart`, zero unintended silence > 2.5s).
5. **Programmatic Synthetic-Media Disclosure (`GATE-DISCLOSURE`):** Evaluates `StorySpec.provenance` + visual rubric; automatically passes `status.containsSyntheticMedia: true` on YouTube `videos.insert` and `is_ai_generated: true` on Instagram `/{ig-user-id}/media` whenever realistic synthetic people/voices/events appear, while preserving C2PA/IPTC metadata (never stripping with `-map_metadata -1`).
6. **Configurable Safety Gate & Closed-Loop Analytics (`GATE-PUBLISH` + `LOOP-OPT`):**
   - Default mode: renders clean watermark-free masters, sends preview summary + frame grid to **Owner-only Telegram Bot** (and HyperFrames Studio Preview), and requires a **single-use confirmation ticket** before `vi-publisher` uploads (as YouTube `private`/`scheduled` or Instagram Reel; dry-run local export supported before OAuth credentials exist). Flip `VI_AUTOPUBLISH_ENABLED=true` per profile only after provenance & QA pass rate stabilize.
   - Weekly analytics sync pulls **YouTube Analytics API** (`views`, `estimatedMinutesWatched`, `averageViewPercentage`, `subscribersGained`, `estimatedRevenue`, segmented by `creatorContentType`) and **Instagram Insights API** (unified **`views`**, **`reels_skip_rate`**, `ig_reels_avg_watch_time`, `reach`, `saved`, `shares` — never deprecated `plays`/`impressions`) at `T+24h`, `T+7d`, and `T+28d` into Postgres EWMA tables, steering next week's hooks and topics via 80% exploit / 20% explore Thompson Sampling without collapsing visual diversity.
