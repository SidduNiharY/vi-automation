# V&I Automation

**Local-first, security-hardened, dual-tier AI storytelling video production and multi-platform publishing system** for **YouTube (Long-Form 16:9 + Shorts 9:16)** and **Instagram (Reels 9:16)**, engineered to run split across a **MacBook Air M4 (16 GB)** and an **ASUS TUF A15 Ubuntu server (`jarvis`, RTX 3060 6 GB VRAM, 16 GB RAM)** alongside `TechRadarBrain` over private Tailscale.

![V&I Automation System Architecture](docs/diagrams/vi-automation-architecture.svg)

---

## Core Architecture

- **Dual-Tier Cost Model (`VSEC-28`):**
  - **Tier 1 (`free_local`, default now — `$0` API cost):** Antigravity AI Director / local Ollama `qwen3.5:4b` + `gemma4:e2b-it-qat`, **Archify `v3.3.0`** 1080p60 animated diagrams, **HyperFrames `v0.10.43`** HTML+GSAP composition, **Kokoro-82M-ONNX** (Apache 2.0, blended channel voices) + **Parakeet TDT 0.6B**, **ACE-Step 1.5** (MIT) / FreePD CC0 audio, **Depth Anything V2 Small** (Apache 2.0) 2.5D parallax, **Nano Banana** / **FLUX.1-schnell** / **SDXL-Lightning**, and **Canva MCP** thumbnails.
  - **Tier 2 (`pro_monetized`, off by default):** Flip `VI_ALLOW_CLOUD_AI=true` + `--profile cloud-ai` to unlock isolated `vi-cloud-ai` (`10.250.20.14`) adapters (`gemini-4-neon`, `gemini-3.8-flash-tts`, `lyria-4`, `gemini-nano-banana-3`, `Higgsfield` API, `gemini-omni-1.2-flash`, `gemini-decision-2`, ElevenLabs Starter+) with per-episode USD spend caps.
- **Multi-Format Canonical `StorySpec`:** Compiles one validated JSON spec into native `16:9` Long-Form, standalone `9:16` Shorts/Reels, and 3–5 derived `9:16` Shorts/Reels (vertical safe zone `y <= 1248`, `x ∈ [120, 888]`, never lazily center-cropped).
- **Starter Channel Profiles (`config/profiles/`):**
  - `tech_ai_explainers` — Tech & AI Visual Explainers (`official_apis_and_vault`)
  - `history_psych_stories` — Untold History & Psychology Stories (`archive_and_curated`)
  - `scifi_original_shorts` — Original Sci-Fi & Speculative Shorts (`local_lore_airgapped`)
  - All ship Global English (`en-US`), `autopublish_enabled: false`, blended Kokoro voices, warm-up cadence caps, and `±15–45m` scheduling jitter.

## Security & Coexistence Posture (`VSEC-01`–`VSEC-40`)

| Control Group | Key Invariants |
|---|---|
| **Zero Inbound Exposure** (`VSEC-01`, `VSEC-02`) | Loopback-only bindings `127.0.0.1:18300–18301` (`18432` dev DB) behind Tailscale Serve `:8443`; **Tailscale Funnel permanently OFF**; zero port collisions with `TechRadarBrain`. |
| **Dedicated Egress & SSRF** (`VSEC-05`, `VSEC-21`) | Dedicated `vi-squid` (`10.250.20.2` on `10.250.20.0/24`) with per-client static-IP `dstdomain` allowlists (`allow_stories`, `allow_media`, `allow_publish`, `allow_telegram`, `allow_cloud_ai`, `allow_clamav`); DNS-pinned HTTPS-only fetcher. |
| **No-Network Sandboxes** (`VSEC-06`, `VSEC-36`) | `vi-intake-parser`, `vi-clamav`, and `vi-renderer` (Chromium + HyperFrames + Archify + FFmpeg + offline SIL OFL fonts) run with `network_mode: none`. Zero Chrome installed on Ubuntu host. |
| **Container Baseline** (`VSEC-07`, `VSEC-08`, `VSEC-34`) | Non-root `1000:1000`, `cap_drop: [ALL]`, `no-new-privileges:true`, `read_only: true` + `tmpfs`, resource/PID limits, exec-form healthchecks, `@sha256:` image digests, Falco `30/40-vi-*.yaml` drop-ins. |
| **CaMeL & Model Safety** (`VSEC-16`, `VSEC-19`) | Tool-less Reader model, cross-family Verifier (`>= 2` domains via offline `tldextract`), deterministic Writer (`import-linter`); GGUF/safetensors/ONNX only, `trust_remote_code=False`, `HF_HUB_OFFLINE=1`. |
| **Publisher Vault** (`VSEC-10`, `VSEC-35`, `VSEC-38`) | OAuth tokens mounted **only** in `vi-publisher` (`Z3-Pub`); uploads require a single-use owner confirmation ticket AND exact MP4 SHA-256 match, plus `UNIQUE(episode_id, platform, artifact_sha256)` idempotency. |
| **Commercial License Gate** (`VSEC-39`) | Hard-blocks `OmniVoice`, `Breeze-TTS-2`, `Llama-OuteTTS`, `Drama-3-GGUF`, `F5-TTS`, `edge-tts`, `ElevenLabs Free`, `MusicGen`/`AudioCraft`, `Pixabay Audio`, `FLUX.1-dev`, `SDXL Turbo`, `Depth Anything V2 Base+`, `PuLID`, `InsightFace`, `IP-Adapter-FLUX`, `Higgsfield Free/Lite`, `CC BY-SA`, `Sora 2`, `Reddit` free API, and `pytrends`. |
| **GPU Coexistence** (`VSEC-40`) | Hard blackout `01:00–05:00` & `06:20–06:45 IST`, passive NVML pre-flight + `/run/gpu-arbiter/gpu.lock` `flock`, NVMe `< 25 GB` hard stop + 7-day temp purge. |

## Quick Start

```bash
# 1. Install Python dependencies (CPython >= 3.12 via uv)
uv sync

# 2. Verify pinned Node.js (>= 22.19, default v22.21.1)
./scripts/run_node.sh -v

# 3. Run runtime doctor & inspect starter profiles
uv run --no-sync python -m vi_automation.cli doctor
uv run --no-sync python -m vi_automation.cli list-profiles

# 4. Validate a StorySpec against schema, VSEC-39, U8 pacing, and G5 8-gram overlap
uv run --no-sync python -m vi_automation.cli validate-spec path/to/story_spec.json

# 5. Run lint, architectural import contracts, offline tests, and security policy gates
make lint
make test
make security
```

## Documentation & Specifications

- [01_Idea_Monetization_and_Story_Pipeline.md](01_Idea_Monetization_and_Story_Pipeline.md) — Vision, monetization strategy, starter profiles, canonical `StorySpec`, and 6 anti-slop guardrails
- [02_Architecture_Security_and_Networking.md](02_Architecture_Security_and_Networking.md) — Service catalogue, trust zones (`Z0`–`Z6`), Squid/intake/publish networking, coexistence contract, and `VSEC-01`–`VSEC-40`
- [03_Media_Tier_Matrix_and_Plugins.md](03_Media_Tier_Matrix_and_Plugins.md) — Dual-tier adapter matrix, `VSEC-39` license allow/deny lists, Node/HyperFrames/Archify contracts, and audio mastering spec
- [04_Upgrades_ZeroCost_and_Tier2.md](04_Upgrades_ZeroCost_and_Tier2.md) — Zero-cost studio upgrades (`U1`–`U10`), Tier 2 cloud pack (incl. Higgsfield), and operational `$0` guardrails (`G1`–`G6`)
- [AGENTS.md](AGENTS.md) — Non-negotiable engineering rules, branching workflow, and MCP/skills allowlists
- [docs/TUF_GO_LIVE.md](docs/TUF_GO_LIVE.md) — `jarvis` production deployment and coexistence checklist
- [docs/superpowers/plans/2026-12-25-vi-automation-00-overview.md](docs/superpowers/plans/2026-12-25-vi-automation-00-overview.md) — Master 8-phase implementation roadmap (`gate-1`–`gate-8`)
