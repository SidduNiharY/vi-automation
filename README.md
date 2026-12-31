# 🎬 V&I Automation

**A local-first, zero-trust, dual-tier AI storytelling video production and multi-platform publishing engine — engineered to take raw verified stories to monetizable YouTube (16:9 Long-Form + 9:16 Shorts) and Instagram (9:16 Reels) at \$0 API cost, and scale seamlessly into cloud cinema models once revenue kicks in.**

> **\$0 Tier 1 API cost by default (`VI_ALLOW_CLOUD_AI=false`)** · **40 security controls (`VSEC-01`–`VSEC-40`)** · **5 `import-linter` isolation contracts** · **19 hardened Docker services** · **Zero inbound exposure** · **243 automated tests passing**

![V&I Automation End-to-End Security & Network Architecture](docs/diagrams/vi-automation-architecture.svg)

---

## 💡 Why This Exists

Most automated AI video pipelines fail in production for four predictable reasons:

1. **Demonetization & "AI Slop" Penalties:** Single-template slideshow + generic TTS factories trigger YouTube's July 2025 **Inauthentic Content** policy and Instagram's **30-day Aggregator recommendation ban**.
2. **Hidden License & Copyright Traps:** Popular open-source weights (`OmniVoice`, `F5-TTS`, `MusicGen`, `FLUX.1-dev`, `SDXL Turbo`, `Depth Anything V2 Base+`, `PuLID`/`InsightFace`) carry non-commercial terms, `CC BY-SA` media conflicts with YouTube licensing, and rogue Content ID claims on stock audio trigger **immediate global blocks on >60s YouTube Shorts**.
3. **Unsecured Agent Execution:** Scraping untrusted web/RSS feeds into tool-enabled LLMs invites **indirect prompt injection**, SSRF, and unauthorized OAuth publishing.
4. **Runaway Cloud Spend Before Monetization:** Generating every frame with cloud video APIs burns \$5–\$30+ per episode before a channel earns a single dollar.

**V&I Automation** engineers all four risks out at the architectural layer — combining **zero-trust container isolation**, **programmatic commercial-license & anti-template enforcement**, **deterministic code-driven motion graphics (`Archify` + `HyperFrames`)**, and a **split MacBook Air M4 + ASUS TUF A15 (`jarvis`) hardware architecture** that coexists safely alongside [`TechRadarBrain`](https://github.com/SidduNiharY) over private Tailscale.

> 📍 **Current Status:** All **8 implementation phases** (core schemas, hardened Compose/Squid/Falco infra, Postgres 18 + Alembic migrations, sourcing connectors, CaMeL Dual-LLM pipeline, multi-format media compiler, `Z3-Pub` Outbox publisher, Telegram bot, EWMA analytics optimizer, hardened Next.js 16 BFF, Tier 2 cloud pack, and live MacBook Air M4 9:16 + 16:9 sample renders) are complete on `develop` (`216` Python tests + `19` Web Vitest + `8` Node media tests passing, `5/5` `import-linter` contracts kept). Live server security gates (`gate-1`–`gate-8`) in [`docs/security/gates.md`](docs/security/gates.md) remain **`NOT PASSED` / unsigned** until live verification finishes on `jarvis` per [`docs/TUF_GO_LIVE.md`](docs/TUF_GO_LIVE.md).

---

## ✨ Core Capabilities

- **📐 Canonical `StorySpec` Multi-Format Compiler (`VD12`):** Compiles a single validated Pydantic v2 `StorySpec` natively into **16:9 YouTube Long-Form (1920×1080)**, **standalone 9:16 Shorts/Reels (1080×1920)**, and **3–5 auto-derived 9:16 Shorts/Reels** from each long-form episode — rebuilding vertical layouts and captions (`y ≤ 1248`, `x ∈ [120, 888]`) natively rather than lazily center-cropping.
- **💸 Dual-Tier Economics (`VSEC-28` — \$0 Now → Cloud Cinema Post-Monetization):**
  - **Tier 1 (`free_local`, default — \$0 API cost):** Local Ollama SLMs (`qwen3.5:4b` / `qwen3:4b` + `gemma4:e2b-it-qat`) or Mac **Antigravity Director**, **Archify `v3.3.0`** 1080p60 animated diagrams, **HyperFrames `v0.10.43`** HTML+GSAP composition (offline SIL OFL fonts, Natural Earth + D3-Geo maps, 2.5D Depth Anything V2 Small parallax, text-behind-subject mattes, film LUTs), **Kokoro-82M** (Apache 2.0, blended channel voices) / **Chatterbox** (MIT), **Parakeet TDT 0.6B**, **ACE-Step 1.5** (MIT) / FreePD CC0 audio, local **SDXL-Lightning** / **FLUX.1-schnell** (or Mac **Nano Banana**), and **Canva MCP** 3-variant A/B thumbnails.
  - **Tier 2 (`pro_monetized`, strictly off until `VI_ALLOW_CLOUD_AI=true`):** Isolated `vi-cloud-ai` container (`10.250.20.14`) unlocks `gemini-4-neon`, `gemini-3.8-flash-tts`, `lyria-4` (\$0.10/song claim-free WAV with SynthID+C2PA), `gemini-nano-banana-3`, selective hero clips via **`Higgsfield` (`api.higgsfield.ai`)** / **`gemini-omni-1.2-flash`** / `fal.ai`, `gemini-decision-2` multimodal QA, and ElevenLabs Starter+ — guarded by hard per-episode USD budget caps.
- **🛡️ Anti-Slop Monetization & Commercial License Gate (`VSEC-39`):**
  - Hard-blocks non-commercial weights & traps (`OmniVoice`, `F5-TTS`, `edge-tts`, `MusicGen`, `Pixabay Audio`, `FLUX.1-dev`, `SDXL Turbo`, `Depth Anything V2 Base+`, `PuLID`, `InsightFace`, `IP-Adapter-FLUX`, `Higgsfield Free/Lite`, `CC BY-SA`, `Sora 2`, `Reddit` free API, `pytrends`).
  - Enforces **4-tier `BAAI/bge-m3` semantic deduplication** (`0.90` cluster / `0.82` 180-day topic cooldown / `0.78` hook collision), **Visual-Grammar Rotation Ledger**, **`U8` pacing linter** (Frame-0 motion, `4–7s` Shorts pattern interrupts, optional seamless loops), **`<= 15%` 8-gram originality check**, **two-pass EBU R128 `-14 LUFS`** mastering preserving C2PA metadata, and programmatic **`containsSyntheticMedia` / `is_ai_generated`** disclosure flags.
- **🔒 Zero-Trust Story Intake & CaMeL Dual-LLM Isolation (`VSEC-06`, `VSEC-16`, `VSEC-36`):**
  - Untrusted feeds traverse a dedicated **`vi-squid`** proxy (`10.250.20.2`) with per-client static-IP ACLs and a **DNS-pinned SSRF fetcher** (`VSEC-21`), then enter a **`network_mode: none` Intake Gateway** (`O_NOFOLLOW`, `libmagic`, `defusedxml`, zip-bomb check, `ffprobe -protocol_whitelist file`, fail-closed ClamAV `zINSTREAM`, `yara-x`, NFKC scrub, Prompt Guard 2).
  - A **tool-less Quarantined Reader** extracts strict Pydantic claims (`import-linter` enforced); a **cross-family Verifier** requires `>= 2` independent registrable domains (`tldextract`) or `1` official primary source before deterministic Python writes to Postgres.
- **🔐 `Z3-Pub` Outbox Publisher, Telegram Approvals & Zero-Bucket Instagram Reels (`VSEC-35`, `VSEC-38`):**
  - YouTube and Instagram OAuth tokens exist **only** inside `vi-publisher` (zero LLM access, zero untrusted intake mounts, least-privilege DB role `vi_publisher`).
  - Every upload requires a **single-use HMAC-signed owner confirmation ticket** (via owner-only Telegram bot or Tailscale Web UI) AND an **exact pre-socket MP4 SHA-256 seal match** (`UNIQUE(episode_id, platform, artifact_sha256)` idempotency).
  - Supports **YouTube Data API v3** resumable uploads (+ chapters + multi-language `.srt` captions), **Instagram Path A** zero-bucket resumable binary upload (`rupload.facebook.com`, \$0) with pluggable **Path B1** Cloudflare R2 15-min SigV4 signed URL + immediate `DeleteObject`, warm-up cadence caps with `±15–45m` jitter, and automated **Google 7d / Meta 60d (Day-45)** OAuth expiry monitoring.
- **🖥️ Hardened Next.js 16 Review BFF & Closed-Loop Retention Optimizer:**
  - Served strictly on `127.0.0.1:18300` behind **Tailscale Serve `:8443`** (`Tailscale-User-Login` verify, `Host` allowlist `400`, CSRF `Origin` `403`, 144-bit per-request CSP nonces, fail-closed route handlers, dual-factor `/api/mac/*` bridge for MacBook Air M4).
  - Weekly sync pulls **YouTube Analytics API** (`creatorContentType`, retention, RPM) and **Instagram Insights API** (unified **`views`** + **`reels_skip_rate`** + `ig_reels_avg_watch_time` — zero deprecated `plays`/`impressions`) into Postgres **EWMA 80/20 Thompson Sampling** reward tables to continuously refine hooks and topic clusters without collapsing visual diversity.

---

## 🎯 The 3 Starter Channel Profiles

All profiles ship in **Global English (`en-US`)** for highest YouTube AdSense RPM (\$4–\$15+/1K views) and strongest local Kokoro vocal clarity, with `language_code` ready for Hindi/Telugu channels later and `autopublish_enabled: false` by default:

| Profile (`config/profiles/`) | Format & Visual Mix | Sourcing Mode |
|---|---|---|
| **`tech_ai_explainers`** | **Archify** 1080p60 architecture/dataflow clips + **HyperFrames** kinetic charts + Nano Banana / FLUX.1-schnell art (`16:9` → 3–5 derived `9:16` Shorts) | Official engineering RSS, HN Firebase, GitHub Releases, arXiv (`<=1/3s`), OpenAlex, Crossref, HF Daily Papers + **read-only `TechRadarBrain` vault/FastMCP bridge** (hard-excluding `Clippings/`) |
| **`history_psych_stories`** | **Depth Anything V2 Small** 2.5D parallax + **Natural Earth** animated maps + **Smithsonian CC0 / LoC / NASA / Wikimedia PD** visuals + Archify timelines | Smithsonian CC0, Library of Congress (`<=15/min`), PubMed/PMC OA Commercial, World Bank / OWID, Wikimedia Core REST (`w/rest.php/v1/`), Google Trends RSS, Owner `/idea` |
| **`scifi_original_shorts`** | Full-bleed illustrated cinematic scenes + Character Reference Sheets (`U5`) + WebGL shaders + Archify world maps (`9:16` Shorts + `16:9` anthologies) | **100% Air-Gapped Local Postgres Lore/Character/Timeline Bible** & deterministic continuity state machine (zero external scraping, 100% creator-owned IP) |

---

## 🛡️ Zero-Trust Security & `TechRadarBrain` Coexistence (`VSEC-01`–`VSEC-40`)

Engineered to run side-by-side with `TechRadarBrain` on **`jarvis` (ASUS TUF A15, Ubuntu 26.04.1 LTS, RTX 3060 6 GB VRAM, 16 GB RAM)** with zero port, subnet, database, Squid, Falco, or GPU conflicts:

| Layer | Enforced Controls |
|---|---|
| **Zero Inbound Exposure (`VSEC-01`, `VSEC-02`)** | Loopback-only bindings `127.0.0.1:18300` (`vi-web`), `127.0.0.1:18301` (`vi-preview`), `127.0.0.1:18432` (dev DB) behind private **Tailscale Serve `:8443`** (`TechRadarBrain` keeps `:443`). **Tailscale Funnel permanently OFF.** |
| **Dedicated Per-Client Egress (`VSEC-05`, `VSEC-21`)** | Dedicated **`vi-squid` (`10.250.20.2`)** on disjoint **`10.250.20.0/24`** (never sharing TechRadar's `10.250.10.0/24`) with per-client static-IP ACLs (`bot=.10`, `fetcher=.11`, `media=.12`, `publisher=.13`, `cloud-ai=.14`, `clamav-update=.15`). `vi-fetcher` can never reach Google/Meta/Telegram; `vi-publisher` can never reach RSS/media domains. |
| **No-Network Sandboxes (`VSEC-06`, `VSEC-36`)** | `vi-intake-parser`, `vi-clamav` (non-root `100:101`), and `vi-renderer` (Headless Chromium + HyperFrames + Archify + FFmpeg + 13 offline SIL OFL fonts) run strictly with **`network_mode: none`**. Zero Chrome/Chromium installed on the Ubuntu host (`check_host.sh` check 14 compliant). |
| **Container & Host Defense (`VSEC-07`, `VSEC-08`, `VSEC-34`)** | Non-root `1000:1000`, `cap_drop: ["ALL"]`, `no-new-privileges:true`, `read_only: true` + `tmpfs`, explicit CPU/RAM/PID limits, exec-form `["CMD", ...]` healthchecks, `/usr/lib/postgresql/18/bin/pg_isready` (bypasses Debian Perl `/etc/shadow` Falco trigger), `@sha256:` image digests, 40-char SHA-pinned CI actions, Falco drop-ins (`30-vi-lists.yaml` + `40-vi-rules.yaml`), `auditd` honeytokens, and encrypted Restic backups (`05:05 IST`). |
| **GPU & NVMe Coexistence (`VSEC-40`, `G1`)** | Hard GPU blackout during TechRadarBrain's **`01:00–05:00 IST`** night window & **`06:20–06:45 IST`** briefing; primary render window **`05:15–06:15 IST`**; direct read-only NVML pre-flight (`mem_used < 1500 MiB`, `util < 15%`, passive idle wait — never evicts TechRadar's Ollama) + `/run/gpu-arbiter/gpu.lock` `flock` + **`< 25 GB` NVMe free-space hard stop** protecting shared SSD stability. |
| **Secrets & Publisher Vault (`VSEC-10`, `VSEC-35`, `VSEC-38`)** | Secrets live solely in `secrets/` (`0600`, `1000:1000`), mounted as Docker secrets, never committed or logged. `vi-publisher` re-hashes the MP4 on read-only mount and aborts with a `CRITICAL` tamper alert on a single-byte mismatch before opening any socket. |

---

## 🧱 Tech Stack & Repository Map

| Area | Technologies |
|---|---|
| **Backend & Orchestration** | Python `>= 3.12` (`uv`), FastAPI, Pydantic v2, SQLAlchemy 2 + Alembic (`psycopg` 3 / SQLite test parity), Procrastinate, LangGraph, Ruff, `import-linter`, `pytest` |
| **Database & Vectors** | Dedicated PostgreSQL 18 + `pgvector` (1024-dim HNSW) + `pgaudit` (5 least-privilege roles: `vi_migrator`, `vi_app`, `vi_publisher`, `vi_bot`, `vi_ro`) |
| **Media & Motion Engines** | Node `v22.21.1` (pinned `.nvmrc`), **HyperFrames `v0.10.43`**, **Archify `v3.3.0`**, **FFmpeg 8.x** (`VideoToolbox` / `libx264` / opt-in `h264_nvenc`), Pillow, `kokoro-onnx`, Parakeet TDT 0.6B, `ACE-Step 1.5`, Natural Earth + D3-Geo, offline SIL OFL fonts |
| **Security & Intake** | Squid 6.6, ClamAV (`zINSTREAM`), `yara-x`, `defusedxml`, `tldextract`, `Llama-Prompt-Guard-2-86M`, Falco, `auditd`, AIDE, Restic + `age`, Semgrep, Gitleaks, OSV-Scanner, Trivy, Hadolint, ShellCheck |
| **Web BFF Frontend** | Next.js `16.5.3` (standalone BFF), React `19.1.10`, TypeScript, Tailwind CSS, Vitest `4.1.12`, Playwright + `@axe-core/playwright` |

```text
vi-automation/
├── 01_Idea_Monetization_and_Story_Pipeline.md   # Product spec, StorySpec, monetization guardrails
├── 02_Architecture_Security_and_Networking.md   # Services, Z0–Z6 zones, Squid, TUF coexistence, VSEC-01..40
├── 03_Media_Tier_Matrix_and_Plugins.md          # Tier 1/Tier 2 adapters, VSEC-39 license allow/deny lists
├── 04_Upgrades_ZeroCost_and_Tier2.md            # U1–U10 $0 upgrades, Higgsfield Tier 2, G1–G6 resilience
├── 05_Upgrades_Local_SLM_Studio_Quality.md      # U11–U17 TUF-first local SLM quality, multi-voice, 60fps & VRAM plan
├── 06_Upgrades_Concept_Studio_Harness_and_Self_Improving_RL.md  # U18–U24 Harness, Concept Studio UI, Storage & 3-Layer RL
├── 07_Upgrades_Creator_UI_Live_Jarvis_Fixes_and_Model_Provisioning.md  # U25–U31 Plain-English Light/Dark UI, Live jarvis Wiring, Model Pull & Playwright E2E
├── AGENTS.md                                    # Coding-agent invariants & MCP/skills allowlists
├── compose.yaml · compose.dev.yaml              # 19 hardened `name: vi` services (`10.250.20.0/24`)
├── config/profiles/                             # 3 Global English starter channel profiles
├── src/vi_automation/
│   ├── schemas/       # StorySpec, ChannelProfile, Intake, Publish, Analytics Pydantic v2 models
│   ├── compliance/    # VSEC-39 license enforcer, U8 pacing, 8-gram originality, rotation, disclosure
│   ├── security/      # DNS-pinned SSRF, NFKC sanitizer, SHA-256 tamper seal, GPU Arbiter, 25 GB disk guard
│   ├── intake/        # No-network Intake Gateway (O_NOFOLLOW, defusedxml, zipcheck, ClamAV, Prompt Guard 2)
│   ├── db/            # 15 SQLAlchemy 2 models + 5 Alembic migrations + least-privilege Postgres grants
│   ├── sourcing/      # Rate-limited API connectors, read-only TechRadarBrain bridge, air-gapped Lore Bible
│   ├── pipeline/      # CaMeL tool-less Reader, cross-family Verifier, 4-tier bge-m3 dedup, deterministic Writer
│   ├── media/         # 16:9 + derived 9:16 compiler, Archify/HyperFrames runners, -14 LUFS mastering, 5-layer QA
│   ├── publisher/     # Z3-Pub Outbox (SHA-256 seal, YT v3 resumable, IG Path A/B1, warm-up/jitter, OAuth TTL)
│   ├── bot/           # Owner-only Telegram bot (/idea, /status, /queue, /preview, 2-step ticket approval)
│   ├── analytics/     # YT Analytics + IG Insights (unified views & skip rate) + EWMA 80/20 Thompson Sampling
│   ├── api/           # Model-free FastAPI backend + streaming /v1/mac/uploads handoff
│   └── adapters/      # Dual-tier Protocols, VSEC-28 fail-closed router, opt-in Tier 2 (Gemini/Higgsfield/ElevenLabs)
├── packages/media-runner/   # Node v22.21.1 wrappers, 13 offline SIL OFL fonts, U1 map / U2 2.5D / U4 LUT templates
├── apps/web/                # Hardened Next.js 16 BFF dashboard (Review, Profiles, Analytics, Security)
├── .antigravity/skills/     # `vi-director` zero-cost Antigravity orchestration skill
├── infra/                   # Dockerfiles, Squid ACLs, Postgres init, Falco drop-ins, host/backup scripts, policy
├── security/semgrep/        # Custom static security rules
├── scripts/                 # Node v22.21.1 wrapper, policy checkers, local Ollama SLM 9:16 & 16:9 test runners
├── examples/pilot-short/    # Reproducible 9:16 Zero-Trust Pilot Short project
├── tests/                   # 216 offline Python tests + protocol fakes (tests/fakes.py)
└── docs/                    # Primary-source research (4 reports), Archify diagrams, Go-Live & phased plans
```

---

## 📊 Verified Local Checks & Live Benchmarks (MacBook Air M4 16 GB)

- **Automated Verification Suite (all exit `0`):**
  - `make lint`: Ruff clean across 118 files; `lint-imports` **5/5 architectural contracts kept, 0 broken** (`CaMeL Reader isolation` & `Z3-Pub Publisher isolation` enforced).
  - `uv run --no-sync pytest`: **216 passed** (offline, zero internet/GPU).
  - `apps/web`: `npx tsc --noEmit` (**0 errors**), `npx vitest run` (**19/19 passed**), Next.js standalone build clean.
  - `packages/media-runner`: **8/8 Node tests passed**; all 4 supply-chain/license policy scripts (`check_deps.py`, `check_skills.py`, `check_licenses.py`, `check_model_files.py`) exit `0`.
- **Live End-to-End Local Ollama (`qwen3:4b`) Timing Benchmark:**
  - `30s` `9:16` Short/Reel (`1080×1920`, `30 fps`, `-14 LUFS`, `faststart`, `HyperFrames check --strict` 0 errors): **~1 min 47 sec** end-to-end (`qwen3:4b` 427 tokens @ `15.4 tok/s` + Archify 1080p60 + 900-frame HyperFrames render in `24.0s` + two-pass mastering).
  - `30s` `16:9` Widescreen sample (`1920×1080`, 3 chapters, `0` errors / `0` warnings): rendered in **`16.5s`**.

---

## 🚀 Quick Start

```bash
# 1. Sync Python environment (uv) & verify pinned Node.js v22.21.1
uv sync
./scripts/run_node.sh -v

# 2. Run runtime health checks & inspect starter channel profiles
uv run --no-sync python -m vi_automation.cli doctor
uv run --no-sync python -m vi_automation.cli list-profiles

# 3. Validate a StorySpec (schema, VSEC-39 commercial licenses, U8 pacing, G5 originality)
uv run --no-sync python -m vi_automation.cli validate-spec examples/pilot-short/story_spec.json

# 4. Run full local lint, import-linter contracts, tests & policy gates
make lint
make test
make security

# 5. Run a live local Ollama SLM 9:16 Short test (requires local `ollama serve` + `qwen3:4b`)
uv run --no-sync python scripts/run_local_slm_short.py \
  --model qwen3:4b \
  --topic "How GPU Tensor Cores Accelerate Local AI Models" \
  --slug slm-qwen

# 6. Run hardened Next.js 16 BFF checks
(cd apps/web && npx tsc --noEmit && npx vitest run && npm run build)
```

---

## 📖 Documentation & Governance

- **[`docs/TUF_GO_LIVE.md`](docs/TUF_GO_LIVE.md)** — Ordered Stage 4 deployment runbook for `jarvis` (NVIDIA/Falco/AIDE coexistence, Trivy image scans, live attack simulations, Telegram/OAuth setup, and `main` promotion).
- **[`docs/security/gates.md`](docs/security/gates.md)** — Official `gate-1`→`gate-8` sign-off ledger.
- **[`01_Idea_Monetization_and_Story_Pipeline.md`](01_Idea_Monetization_and_Story_Pipeline.md)** — Product strategy, canonical `StorySpec`, and 6 monetization guardrails.
- **[`02_Architecture_Security_and_Networking.md`](02_Architecture_Security_and_Networking.md)** — Full zero-trust architecture, Squid per-client ACLs, `TechRadarBrain` coexistence contract, and `VSEC-01`–`VSEC-40`.
- **[`03_Media_Tier_Matrix_and_Plugins.md`](03_Media_Tier_Matrix_and_Plugins.md)** — Dual-tier adapter matrix, commercial license allow/deny lists, and mastering spec.
- **[`04_Upgrades_ZeroCost_and_Tier2.md`](04_Upgrades_ZeroCost_and_Tier2.md)** — Zero-cost studio upgrades (`U1`–`U10`), Tier 2 cloud pack (incl. Higgsfield), and operational guardrails (`G1`–`G6`).
- **[`docs/superpowers/plans/2026-12-25-vi-automation-00-overview.md`](docs/superpowers/plans/2026-12-25-vi-automation-00-overview.md)** — Master 8-phase implementation blueprint and decisions ledger (`VD1`–`VD26`).
- **[`docs/research/`](docs/research/)** — 4 primary-source research reports backing every API, policy, hardware, and license choice.
