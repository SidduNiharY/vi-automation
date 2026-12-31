# 07 — Creator UI Redesign, Live `jarvis` Fixes, Playwright E2E Suite & Model Provisioning (`U25`–`U31`)

> **Status:** Owner-approved design blueprint (captured via `/grill-me` interview + live empirical Playwright & SSH audit of ASUS TUF A15 `jarvis` on 2026-12-31).
> **Scope:** Phases **11A–11D** (`U25`–`U31`) — turning V&I Automation from a developer-oriented dashboard with stubbed runtime paths into a **plain-English, Light & Dark creator studio** where clicking **Generate** runs real local SLMs + multi-speaker voice + 60fps rendering on `jarvis`, downloading/pulling models works reliably without breaking zero-trust security, and every live page & flow is verified end-to-end by Playwright.
> **Companion Specs:** [01](01_Idea_Monetization_and_Story_Pipeline.md) · [02](02_Architecture_Security_and_Networking.md) · [03](03_Media_Tier_Matrix_and_Plugins.md) · [04](04_Upgrades_ZeroCost_and_Tier2.md) · [05](05_Upgrades_Local_SLM_Studio_Quality.md) · [06](06_Upgrades_Concept_Studio_Harness_and_Self_Improving_RL.md)

---

## 1. Executive Summary — What Was Broken & How We Fix It

| User Pain Point | Live Root Cause Observed on `jarvis` | Upgrade ID & Permanent Fix |
|---|---|---|
| **"I can't understand the UI — it's not user-friendly."** | 6 mixed tabs (`Overview`, `Create`, `Review`, `Channels`, `Analytics`, `Security`), dark-only theme, engineering jargon on every button (`Arm Ticket`, `artifactSha256`, `parallax_25d`, `NVMe Headroom`, `VSEC-01`, `Linear Thompson Sampling`), and 862–1,009 line single-scroll walls of controls. | **`U26`–`U28`:** Clean **4-tab Creator Studio** (**Home**, **Videos**, **Performance**, **Settings**) with **Light & Dark mode toggle**, **Desktop Sidebar + Mobile Bottom Nav**, plain-English labels + 1-line helper hints, a **4-step guided Create wizard** (1 focused step per screen), and technical/security details tucked cleanly inside collapsible drawers. |
| **"Some things were not working at all in `jarvis`."** | Live Playwright + container audit caught **8 concrete defects**: `/review` loads 3 fake hardcoded episodes whose `/api/media/...` calls all `404` (`MEDIA_ELEMENT_ERROR code 4`); all pages display static `studio-data.ts` mocks instead of live PostgreSQL; `vi-worker` runs a 21ms no-op stub (`job_d033a968b8507188`); `vi-renderer`'s `render-worker.mjs` is an idle `setInterval`; `vi-voice` lacks Kokoro/ONNX/Whisper packages; `vi-worker` has no network route to Ollama; `vi-api` reads in-memory state instead of Postgres; missing `favicon.ico` (`404`). | **`U29`–`U31`:** Replace static mocks with live Postgres-backed `vi-api` + SSR BFF, wire real end-to-end **Ollama → Kokoro ONNX → 60fps HyperFrames/FFmpeg** execution across `vi-worker` / `vi-voice` / `vi-renderer`, fix `favicon.ico` & empty states, and add a permanent **Playwright E2E test suite** that verifies every live route, video player, and button on `jarvis`. |
| **"Downloading / pulling different models fails with issues."** | 5 stacked blockers: (1) `techradar-ollama-1` is on `techradar_llm` (`Internal=true`, `NO_DNS`); (2) TechRadarBrain's `ollama-pull` compose service misses `entrypoint: []` and its Squid allowlist omits Ollama/R2 blob hosts; (3) V&I containers enforce `HF_HUB_OFFLINE=1` + `vi_core` (`internal: true`) + empty read-only `./data/models` with **no** pull container; (4) modern **HuggingFace XetHub CAS** (`*.xethub.hf.co`), Ollama R2 (`*.r2.cloudflarestorage.com`), and GitHub release blob hosts aren't in Squid ACLs; (5) no VRAM/NVMe budget pre-check. | **`U25`:** Add an isolated one-off **`vi-model-pull` compose profile** (`10.250.20.16`) routed through a dedicated Squid allowlist (`infra/squid/allow_models.txt` covering HuggingFace + XetHub CAS + GitHub Releases + Ollama Registry/R2), a SHA-256 + `VSEC-19`/`VSEC-39` + RTX 3060 6 GB VRAM catalog (`config/model_catalog.yaml` + `scripts/pull_models.py`), a safe `VSEC-40`-aware Ollama bridge for `vi-worker`, and a **Models** panel inside `Settings`. |

---

## 2. Live `jarvis` Playwright & Runtime Diagnostic Audit (2026-12-31)

Before writing this design, we ran a live headless Playwright audit (Chrome Desktop `1440x900` + Mobile `390x844`) against `https://jarvis.tail3f5210.ts.net:8443` alongside live Docker, PostgreSQL 18, Squid, and Ollama inspection on `igniter_sid@jarvis`.

### 2.1 Empirical Findings Matrix

| ID | Area | Exact Live Evidence Observed | Root Cause | Severity |
|---|---|---|---|---|
| **D1** | `/review` Video Player & Beat Sheet | `404 GET /api/media/ep-2026-1226-zero-trust-sandboxes/short_9x16_proxy` (`video.error.code = 4: MEDIA_ELEMENT_ERROR: Format error`), `404 review_phone`, `404 review_beats` (`img.naturalWidth = 0`). | `apps/web/app/review/page.tsx` injects 3 hardcoded placeholder episodes from `studio-data.ts` while `~/vi-automation/data/review-out/` is empty (`0` files) and `vi.episodes` has `0` rows. | **Critical** |
| **D2** | All Web Pages Static Mock Data | `vi.generation_jobs` holds real job `job_d033a968b8507188` (`Custom Studio Concept`) and `vi.human_preferences` holds `4` rows, yet `/`, `/create`, `/review`, `/analytics` render static `getStudioSnapshot()` mocks (`queued_episodes: 0`, `human_preferences_count: 0`). | Every Server Component (`page.tsx`) calls `getStudioSnapshot()` synchronously instead of querying internal `vi-api`, and `vi-api` reads in-memory `_store` on `/v1/overview`, `/v1/episodes`, `/v1/analytics`. | **Critical** |
| **D3** | `vi-worker` 21ms No-Op Job Stub | Live `vi-worker-1` log: `08:42:18,985 Claimed job job_d033a968b8507188 (script_compile)` → `08:42:19,006 status=review_ready` (**21 ms**). No `vi.episodes` row or `.mp4` created. | `src/vi_automation/worker/main.py` calls `process_generation_job(..., stage_runner=None)`, which executes a placeholder `return {"stage": stage, "status": "ok"}`. | **Critical** |
| **D4** | `vi-renderer` Idle Loop | `vi-renderer-1` has healthy Node `v22.24.0`, FFmpeg `5.1.9`, `/usr/bin/chromium`, and `packages/media-runner/`, but `render-worker.mjs` only runs a 2s idle `setInterval` without reading `/data/render-bundles`. | Render queue consumer in `packages/media-runner/render-worker.mjs` was never wired to compile bundles into 60fps MP4 + 720p review proxy + `review-beats.jpg`. | **Critical** |
| **D5** | `vi-voice` Missing TTS Runtime | `docker exec vi-voice-1`: `kokoro=False`, `kokoro_onnx=False`, `onnxruntime=False`, `faster_whisper=False`, `soundfile=False`, `torch=False`. | `infra/docker/Dockerfile.voice` runs `uv sync --frozen --no-dev` (base deps only) without installing pinned offline voice/alignment packages (`kokoro-onnx`, `onnxruntime`, `soundfile`, `faster-whisper`). | **Critical** |
| **D6** | `vi-worker` Disconnected from `jarvis` Ollama | `techradar-ollama-1` already has **`qwen3.5:4b` (3.3 GB)**, **`gemma4:e2b-it-qat` (4.3 GB)**, and **`bge-m3:latest` (1.2 GB)** healthy via `127.0.0.1:11435/api/tags` (RTX 3060 has `5,795 MiB` VRAM free!), yet `vi-worker-1` is only on `vi_db` + `vi_core` with no `OLLAMA_BASE_URL`. | No safe network bridge configured from `vi-worker` to `jarvis`'s Ollama guard, so hooks and scripts cannot invoke local SLMs dynamically. | **Critical** |
| **D7** | `vi-api` State Split (Memory vs Postgres) | `/api/v1/episodes` returns `[]` and `/api/v1/analytics` returns `human_preferences_count: 0` even after DB writes; approving fake episodes from UI fails against live `vi-api` ticket redemption. | `StudioMemoryStore` in `src/vi_automation/api/app.py` isn't backed by SQLAlchemy queries for `Episode`, `HumanPreference`, `PublishOutbox`, and `ConfirmationTicket`. | **High** |
| **D8** | Missing `favicon.ico` & UX Overload | Playwright console error on `/`: `404 Failed to load resource` (`favicon.ico`). Mobile (`390x844`) had `overflowX: false`, but desktop/mobile UX mixes DevOps & creator tasks in 6 tabs with dark-only palette and heavy jargon. | No `apps/web/app/icon.svg` / `favicon.ico`, and UI wasn't designed around a guided creator mental model. | **Medium** |

---

## 3. Why Model Downloads Failed on `jarvis` & Permanent Fix (`U25`)

### 3.1 Exact 5-Point Root Cause Analysis

1. **`techradar-ollama-1` Is Air-Gapped (`techradar_llm` has `Internal=true`):**
   - Verified via `docker network inspect techradar_llm` → `Internal=true` and `docker exec techradar-ollama-1 getent hosts registry.ollama.ai` → `NO_DNS`.
   - Any attempt to run `ollama pull` inside `techradar-ollama-1` immediately fails with DNS/connection errors by security design.
2. **TechRadarBrain's `ollama-pull` Profile Landmines:**
   - In `~/TechRadarBrain/compose.yaml` (lines 391–404), `ollama-pull` sets `command: ["sh", "-c", "ollama serve & sleep 5 && ollama pull \"$$MODEL\""]` **without overriding `entrypoint: []`**. Because `ollama/ollama:0.40.15` has `ENTRYPOINT ["/bin/ollama"]`, Docker invokes `/bin/ollama sh -c ...`, which fails immediately unless `--entrypoint ""` is passed.
   - Furthermore, `ollama` must be stopped before pulling to avoid volume lock conflicts, and `TechRadarBrain/infra/squid/allowlist.txt` does not list `registry.ollama.ai` or Cloudflare R2 blob hosts.
3. **V&I Automation Has Zero Model-Download Channel:**
   - `vi-worker`, `vi-voice`, `vi-comfyui`, and `vi-intake-parser` all enforce `HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1`, live on `internal: true` networks, and mount `./data/models:/opt/models:ro` (which is currently **0 bytes empty**).
   - There was no ephemeral `vi-model-pull` service or script to populate `./data/models` safely.
4. **2025/2026 HuggingFace XetHub CAS & Blob Redirects Break Legacy Allowlists:**
   - Modern downloads redirect across multiple blob hosts:
     - **HuggingFace Hub:** `huggingface.co` / `hf.co` → `cdn-lfs.huggingface.co`, `cdn-lfs-us-1.huggingface.co`, `cdn-lfs-eu-1.huggingface.co`, AND **XetHub Content-Addressed Storage (`cas-bridge.xethub.hf.co`, `transfer.xethub.hf.co`, `xethub.hf.co`)**.
     - **Ollama Registry:** `registry.ollama.ai` / `ollama.com` → 307 redirect to **Cloudflare R2** (`dd20bb891979d25aebc8bec07b2b3bbc.r2.cloudflarestorage.com` / `.r2.cloudflarestorage.com`).
     - **GitHub Release Assets (Kokoro ONNX v1.0):** `github.com` → `objects.githubusercontent.com` / `release-assets.githubusercontent.com`.
   - Any proxy missing even ONE redirect domain hangs or fails mid-download with HTTP `403`.
5. **No Hardware Fit / Disk Pre-Flight Guard Before Downloading:**
   - `jarvis` has an **RTX 3060 Laptop GPU (6,144 MiB VRAM)** and **58 GB free NVMe** (hard-stop at `25 GB` free → `33 GB` usable budget). Attempting to pull oversized FP16 or `>= 7 GB` models either triggers CPU spill (`ratio < 0.50`) or trips the NVMe guard mid-download.

### 3.2 `U25` Permanent Architecture — Zero-Trust, One-Command Model Provisioning

```mermaid
flowchart LR
    OP["Owner CLI / Settings UI\n(pull_models.py)"] -->|"docker compose --profile model-pull"| MP["vi-model-pull\n(10.250.20.16, ephemeral\nHF_HUB_OFFLINE=0)"]
    MP -->|"HTTPS CONNECT :443 ONLY"| SQ["vi-squid (10.250.20.2)\nallow_models.txt\n(HF + XetHub + GH + Ollama R2)"]
    MP -->|"1. License Gate (VSEC-39)\n2. Disk >= 25GB Check\n3. HTTP Range Resume\n4. SHA-256 + Format Gate (VSEC-19)\n(GGUF / safetensors / ONNX only)"| VOL["./data/models/\n(0444 read-only to runtime)"]
    VOL -->|":ro"| VV["vi-voice-1\n(HF_HUB_OFFLINE=1)"]
    VOL -->|":ro"| VC["vi-comfyui-1\n(HF_HUB_OFFLINE=1)"]
    VW["vi-worker-1\n(HF_HUB_OFFLINE=1)"] -->|"VSEC-40 Blackout + flock\nkeep_alive: 0"| OG["Ollama Guard Bridge\n(qwen3.5:4b, gemma4:e2b-it-qat,\nbge-m3 — already on jarvis!)"]
```

1. **New Squid Egress ACL — `infra/squid/allow_models.txt` (strictly bound to `src_model_pull 10.250.20.16`):**
   - `huggingface.co`, `hf.co`, `cdn-lfs.huggingface.co`, `cdn-lfs-us-1.huggingface.co`, `cdn-lfs-eu-1.huggingface.co`, `.xethub.hf.co`
   - `github.com`, `objects.githubusercontent.com`, `release-assets.githubusercontent.com`
   - `registry.ollama.ai`, `ollama.com`, `.r2.cloudflarestorage.com`
   - **Zero runtime containers (`vi-worker`, `vi-voice`, `vi-renderer`, `vi-api`, `vi-web`) are granted access to `allow_models.txt`** — runtime remains 100% air-gapped (`HF_HUB_OFFLINE=1`).
2. **New Ephemeral Compose Service — `vi-model-pull` (`profiles: ["model-pull"]`):**
   - Hardened non-root (`1000:1000`, `cap_drop: [ALL]`, `no-new-privileges: true`, `read_only: true` + `tmpfs: [/tmp]`), static IP `10.250.20.16` on `vi_egress_internal`, `HTTP_PROXY`/`HTTPS_PROXY=http://vi-squid:3128`, mounts `./data/models:/opt/models:rw` ONLY during the explicit pull run, exits immediately after verifying SHA-256 and chmodding files `0444`.
3. **Curated RTX 3060 6 GB Catalog — `config/model_catalog.yaml` & `scripts/pull_models.py`:**

   | Model ID | Role | Backend | Disk Size | RTX 3060 6 GB Fit | License (`VSEC-39`) | Status on `jarvis` |
   |---|---|---|---|---|---|---|
   | `qwen3.5:4b` | Story Director, Hooks & Script | Ollama | 3.3 GB | **Fits (100% VRAM)** | Apache-2.0 | **Installed** (`techradar-ollama-1`) |
   | `gemma4:e2b-it-qat` | Multimodal Visual QA Judge | Ollama | 4.3 GB | **Fits (100% VRAM)** | Apache-2.0 | **Installed** (`techradar-ollama-1`) |
   | `bge-m3:latest` | Asset Cache & Topic Embeddings | Ollama | 1.2 GB | **Fits (100% VRAM)** | MIT | **Installed** (`techradar-ollama-1`) |
   | `gemma4:e4b-it-qat` | Optional Upgraded Director (Test) | Ollama | 6.1 GB | Split (~90% VRAM) | Apache-2.0 | Pullable via fixed `ollama-pull` |
   | `kokoro-82m-v1.0-onnx` | Multi-Speaker Studio TTS | `vi-voice` (ONNX) | 0.35 GB | **Fits (CPU/GPU fast)** | Apache-2.0 | Pull via `vi-model-pull` |
   | `faster-whisper-small-en` | Word-Level Audio Alignment | `vi-voice` (CT2) | 0.49 GB | **Fits (<1 GB VRAM)** | MIT | Pull via `vi-model-pull` |
   | `depth-anything-v2-small-onnx` | 2.5D Parallax Depth Maps | `vi-comfyui` (ONNX) | 0.10 GB | **Fits (<0.5 GB VRAM)** | Apache-2.0 | Pull via `vi-model-pull` |
   | `z-image-turbo-q4-k-m` | Optional Local Hero Illustration | `vi-comfyui` (GGUF) | 4.2 GB | **Fits (Q4_K_M + offload)** | Apache-2.0 | Optional pull via `vi-model-pull` |

   - **Resumable & Atomic:** `scripts/pull_models.py` downloads to `*.part` with HTTP `Range` resume + retry backoff, enforces `VSEC-19` (rejects `.pkl`/`.pt`/`.ckpt`/`.bin` pickle files — allows `.onnx`, `.gguf`, `.safetensors`, and explicitly SHA-256-pinned Kokoro NumPy voice pack `voices-v1.0.bin` after header validation), checks SHA-256 before atomic `os.replace`, and writes `data/status/models_inventory.json` so the UI **Settings → Models** tab shows real live status!
4. **Fixed Ollama Model Pull Command (for adding optional SLMs like `gemma4:e4b-it-qat` on `jarvis`):**
   - Never run `docker exec techradar-ollama-1 ollama pull ...` (fails with `NO_DNS`).
   - Instead, use explicit `--entrypoint ""` (avoiding the `/bin/ollama sh` bug) after stopping `ollama` cleanly outside TechRadarBrain's `01:00–05:00` and `06:20–06:45` IST windows:
     ```bash
     cd ~/TechRadarBrain
     docker compose stop ollama
     docker compose --profile pull run --rm --entrypoint "" -e MODEL=gemma4:e4b-it-qat ollama-pull \
       sh -c 'ollama serve >/tmp/ollama.log 2>&1 & sleep 4 && ollama pull "$MODEL"'
     docker compose start ollama
     ```
5. **Safe Ollama Bridge for `vi-worker-1` (Zero Disruption to TechRadarBrain):**
   - `vi-worker-1` calls `jarvis`'s existing `techradar-ollama-guard-1` (or an explicit `VI_OLLAMA_BASE_URL` endpoint reachable via an opt-in bridge without opening `0.0.0.0` or altering `techradar-ollama-1`'s `internal: true` isolation!).
   - Every V&I Ollama call MUST: (a) check `VSEC-40` blackout windows (`01:00–05:00` & `06:20–06:45 IST`), (b) acquire `/run/gpu-arbiter/gpu.lock` via `flock`, (c) pass `"keep_alive": 0` so VRAM returns to `~13 MiB` immediately after generation, and (d) never evict an active TechRadarBrain job.

---

## 4. Plain-English Light & Dark Creator UI Redesign (`U26`–`U28`)

Every decision below was explicitly confirmed by the owner during the `/grill-me` design interview.

### 4.1 Design Principles
1. **Plain English First, Technical Details on Demand:** Zero raw security codes (`VSEC-01`), git hashes, SHA-256 strings, or ML acronyms (`LinUCB`, `ORPO`, `GEPA`, `parallax_25d`) on primary buttons or cards. Every control gets a short 1-line helper subtitle explaining what it does. Technical receipts, hashes, RL math, and VSEC audits live cleanly inside collapsible **"Technical Details"** / **"Security Details"** drawers.
2. **4 Simple Tabs (Responsive Desktop Sidebar + Mobile Bottom Bar):**
   - **Home** (`/`) — Big *"Create New Video"* button + your recent videos with plain status pills (*Ready to Review*, *Generating*, *Published*) + one quiet status chip (*Local · \$0 · All Safe*).
   - **Videos** (`/review`) — Split-screen player + rating + clean 2-step publish confirmation.
   - **Performance** (`/analytics`) — Views, watch-through %, winning hooks, simple *"AI Self-Improvement Progress"* bars, and *"Record YouTube Winner"*.
   - **Settings** (`/settings`, keeping `/profiles` and `/security` routes working cleanly as deep-links/aliases) — Sub-tabs for **Channels**, **Models & AI Mode**, **GPU Schedule**, and **Security Checks**.
3. **Both Light & Dark Themes (`U26`):**
   - **Dark Mode (Default Studio Look):** Soft charcoal canvas (`#0E1014`), elevated graphite cards (`#161922`), subtle `1px` crisp borders, high-contrast zinc ink (`#F5F7FA`), warm amber primary actions (`#F59E0B`), emerald safe indicators.
   - **Light Mode (Daylight Workspace):** Crisp warm off-white canvas (`#F7F7F5`), pure white elevated cards (`#FFFFFF`), soft slate borders (`#E5E7EB`), deep ink (`#111827`), rich amber-600 primary actions (`#D97706`) with WCAG AA `>= 4.5:1` contrast everywhere.
   - **Zero CSP Violations:** Implemented purely via CSS custom properties (`html[data-theme="light"]` / `html[data-theme="dark"]`) in `apps/web/app/globals.css` + a React `ThemeProvider` toggle in the sidebar & mobile top bar persisted in `localStorage` (zero inline `style={{}}`, zero `dangerouslySetInnerHTML`, zero third-party CDNs).
4. **Desktop + Phone Ergonomics:**
   - Desktop (`md+`): Fixed 240px left sidebar with brand logo, 4 nav tabs, Theme Switcher (Light / Dark), and compact status pill (*Local · \$0*).
   - Phone (`< md`): Clean compact top bar (Brand + Theme Switcher) + sticky 4-icon bottom navigation bar with generous `>= 44px` touch targets and zero horizontal overflow (`390px` tested in Playwright).

### 4.2 Jargon-to-Plain-English Translation Table

| Current Confusing Label | New Plain-English Label | Helper Hint Shown Underneath |
|---|---|---|
| `Inference Tier: free_local` | `Free Local AI ($0)` | *"Runs on your jarvis laptop — zero cloud bills"* |
| `Trending Clusters` | `Trending Ideas` | *"Popular stories found automatically"* |
| `TechRadar Vault` | `Your Tech Notes` | *"Verified topics from your personal notes"* |
| `Sci-Fi Lore` | `Story Ideas` | *"Original short-story chapters"* |
| `Custom Prompt & URL` | `What should your video be about?` | *"Type any idea or paste an article link"* |
| `Run Pass 1+2 Hook Tournament` | `Generate 5 Opening Hooks` | *"AI writes 5 catchy first lines so you can pick the best"* |
| `Launch 60fps Generation Job` | `Create Video` | *"Starts writing, voicing, and rendering at 60fps"* |
| `5-Pass Script / Art + 2.5D / QA + VLM` | `Writing Script / Creating Visuals / Quality Check` | Clean step labels in Step 4 progress tracker |
| `Approve Draft` / `Arm Ticket` / `Redeem Ticket` | `Save as YouTube Draft` → `Yes, Confirm Upload` | Keeps full `VSEC-38` single-use ticket + SHA-256 check under the hood |
| `Reject & Quarantine Export` | `Reject Video` | *"Discards this render so it is never uploaded"* |
| `weak_hook`, `slow_pacing`, `caption_overlap`, `banger_keep` | `Weak opening`, `Too slow`, `Captions overlap`, `Great video!` | Plain clickable chips under *"Help AI Improve"* |
| `Linear Thompson Sampling + GEPA + ORPO` | `AI Self-Improvement Progress` | *"Your ratings automatically teach the AI better hooks and pacing"* |
| `NVMe Headroom / GPU Blackout / VSEC-01` | Tucked cleanly under `Settings → GPU Schedule` & `Settings → Security Checks` | Plain green *"All Safe"* badges + collapsible *"Technical Details"* |

### 4.3 Screen-by-Screen Blueprint

```mermaid
flowchart TD
    HOME["Home (/)\n• Big 'Create New Video' button\n• Recent Videos grid (real DB jobs/episodes)\n• Quiet green status chip"] --> CREATE["Create Wizard (/create)\n1 focused step at a time"]
    CREATE --> S1["Step 1: Pick Your Topic\n• Big prompt/link box on top\n• Trending / Tech Notes / Story cards below"]
    S1 --> S2["Step 2: Style & Format\n• Short/Reel (9:16) vs Full (16:9)\n• Channel Look & Voice Style"]
    S2 --> S3["Step 3: Pick Opening Hook\n• 5 AI-generated hook cards\n• Collapsed 'Edit Script (Optional)'"]
    S3 --> S4["Step 4: Generate & Progress\n• Live 6-stage progress bar\n• Direct 'Watch Video' button"]
    S4 --> VIDEOS["Videos (/review)\nLeft: Big HTML5 Player + 9:16/16:9 + Safe Zone\nRight Card 1: Help AI Improve (Thumbs + Tags)\nRight Card 2: Approve & Publish (2-step safe confirm)"]
    HOME --> PERF["Performance (/analytics)\n• How Your Videos Are Doing\n• AI Self-Improvement Progress Bar\n• Record YouTube Winner\n• Collapsible Technical RL Details"]
    HOME --> SET["Settings (/settings)\nSub-tabs: Channels | Models & AI Mode\n| GPU Schedule | Security Checks"]
```

- **Videos (`/review`) Graceful Empty & Real Media State:**
  - When a real episode has a rendered MP4 in `data/review-out/<episode_id>/`, the HTML5 `<video controls playsInline preload="metadata">` streams cleanly via HTTP `206 Partial Content` with instant seek and optional Phone Safe-Zone overlay + collapsible Scene Thumbnails.
  - When `0` rendered videos exist yet (or a job is still rendering), `/review` displays a clean, friendly empty/in-progress card (*"No finished videos yet — create your first video in 2 minutes"* with a direct **"Create New Video"** button) — **NEVER** loading fake hardcoded episodes that throw `404 MEDIA_ELEMENT_ERROR`!

---

## 5. Live End-to-End Video Generation Wiring (`U29` & `U30`)

To guarantee that clicking **Create Video** in Step 4 produces a **real, engaging, 60fps MP4** playable inside **Videos (`/review`)**:

### 5.1 `U29` — Postgres-Backed `vi-api` & Live SSR BFF
1. Upgrade `src/vi_automation/api/app.py` so every endpoint queries PostgreSQL when `session_factory` is active (falling back to in-memory store strictly for unit tests):
   - `GET /v1/overview`: real counts from `vi.generation_jobs` + `vi.episodes` + live `disk_guard` free GB + live `VSEC-40` blackout flag.
   - `GET /v1/concepts`: returns live `vi.story_clusters` + `vi.lore_entries` + curated starter ideas when DB is freshly initialized (clearly tagged `Starter Idea`).
   - `GET /v1/episodes`: returns real `vi.episodes` rows joined with their artifact presence on `/data/review-out/<episode_id>/` (so UI knows whether `short_9x16_proxy.mp4`, `long_16x9_proxy.mp4`, and `review-beats.jpg` exist before rendering `<video>`!).
   - `GET /v1/analytics`: aggregates live `vi.human_preferences`, `vi.episode_trajectories`, `vi.beat_retention_curves`, and `vi.episode_metrics_snapshots` for real **AI Self-Improvement Progress** counts!
   - `GET /v1/models`: reads `config/model_catalog.yaml` merged with live `data/status/models_inventory.json` + Ollama `/api/tags` probe so **Settings → Models** reflects actual installed models on `jarvis`.
   - `POST /v1/tickets/mint` & `POST /v1/tickets/redeem`: persist and verify single-use tickets against real `vi.episodes` + `vi.publish_outbox` rows in Postgres (preserving exact SHA-256 verification and replay protection).
2. Upgrade Next.js Server Components (`/`, `/create`, `/review`, `/analytics`, `/settings`) to hydrate from internal `vi-api` via `apps/web/lib/bff/server-client.ts` (never hardcoded mock episodes in production!).

### 5.2 `U30` — Live Multi-Container Production Pipeline (`vi-worker` → Ollama → `vi-voice` → `vi-renderer`)

1. **Dynamic Local SLM Hook Generation (`POST /v1/jobs/preview-hooks`):**
   - Calls `qwen3.5:4b` via Ollama guard (with strict JSON schema, `keep_alive: 0`, and graceful deterministic fallback if inside a `VSEC-40` blackout window) to generate 5 genuinely distinct, curiosity-gap hooks tailored to the user's topic.
2. **Real `vi-worker` Stage Runner (`src/vi_automation/worker/pipeline_runner.py`):**
   - Replaces the 21ms placeholder stub in `src/vi_automation/worker/main.py` with real, checkpointed stage execution:
     1. **`script_compile`**: Calls `qwen3.5:4b` to compile a multi-speaker (`narrator` + `challenger`), 4-act retention script with `<= 4s` visual pattern interrupts, beat durations, and editorial UI frame cues.
     2. **`voice_align`**: Writes a voice job into `/data/render-bundles/<episode_id>/voice_request.json`; `vi-voice-1` (upgraded `Dockerfile.voice` with pinned `kokoro-onnx` + `onnxruntime` + `soundfile` + `faster-whisper` and offline models in `/opt/models/`) synthesizes multi-speaker WAV audio (`am_adam` / `af_heart` / `bm_george` cast) and word-level timing JSON into `/data/voice-out/<episode_id>/`.
     3. **`art_depth`**: Generates/fetches beat visuals using content-addressed `AssetCacheManager` (`data/asset-cache/`), offline editorial UI frames (`editorial-ui-frames.mjs`), and optional `Z-Image-Turbo` / `Depth Anything V2 Small` when GPU profile is active.
     4. **`music`**: Mixes royalty-free / procedural ambient bed + micro-foley cues with FFmpeg sidechain ducking and `-14 LUFS` loudness normalization.
     5. **`render_60fps`**: Writes `/data/render-bundles/<episode_id>/render_job.json`; `vi-renderer-1`'s upgraded **`packages/media-runner/render-worker.mjs`** (still strictly `network_mode: none`!) consumes the bundle, renders kinetic HTML5/GSAP/editorial frames via headless Chromium + FFmpeg at **60fps CFR**, encodes the master + **720p review proxy (`short_9x16_proxy.mp4`)** + **`review-beats.jpg`** + **`review-phone.jpg`**, computes exact SHA-256, and atomically writes `render_result.json` + outputs into `/data/render-out/<episode_id>/` (which `vi-worker` promotes into `/data/review-out/<episode_id>/`).
     6. **`qa_vlm`**: Runs automated audio/caption safe-zone checks + `gemma4:e2b-it-qat` visual inspection on `review-beats.jpg`, persists a real **`vi.episodes`** row with exact SHA-256, and marks `GenerationJob.status = "review_ready"`.

---

## 6. Automated Playwright E2E Verification Suite (`U31`)

We add a permanent Playwright test suite (`apps/web/playwright.config.ts` + `apps/web/e2e/studio.spec.ts`) wired into `make test-e2e` and runnable directly against live `https://jarvis.tail3f5210.ts.net:8443`:

1. **Zero-Error Navigation & Asset Gate:** Visits `/`, `/create`, `/review`, `/analytics`, `/settings` (plus legacy aliases `/profiles`, `/security`) on both Desktop (`1440x900`) and Mobile (`390x844`) and asserts:
   - HTTP `200` on every route, **0 console errors**, **0 uncaught page errors**, **0 failed network requests (`>= 400`)** (including `favicon.ico`!).
   - `document.documentElement.scrollWidth <= window.innerWidth` (zero horizontal overflow).
2. **Light & Dark Theme Gate:** Clicks the theme switcher, verifies `data-theme="light"` and `data-theme="dark"` CSS variable swaps, reloads the page, and confirms theme persistence with zero CSP violations.
3. **Guided 4-Step Create Wizard Gate:** Enters a real custom topic in Step 1 → advances to Step 2 (selects 9:16 Short + Multi-Speaker Cast) → advances to Step 3 (triggers real hook generation, clicks Hook #2, opens optional Edit Script drawer) → advances to Step 4 (launches job, watches progress, clicks *"Watch Video"*).
4. **Live Video Playback & Safe 2-Step Approval Gate:** On `/review`, verifies the real rendered episode loads `<video>` with HTTP `206 Partial Content`, `readyState >= 2`, `video.error === null`, toggles Safe Zone & Scene Thumbnails, submits an RL feedback rating (confirming Postgres increment in `/analytics`), and verifies the 2-step *"Save as YouTube Draft"* confirmation flow + collapsible *"Security Details"* drawer.
5. **Settings & Model Catalog Gate:** Verifies all 4 sub-tabs (**Channels**, **Models & AI Mode**, **GPU Schedule**, **Security Checks**) render live installed model badges (`qwen3.5:4b`, `gemma4:e2b-it-qat`, `bge-m3`, `kokoro-82m-v1.0-onnx`), green *"All Safe"* badges, and `VI_ALLOW_CLOUD_AI=false` + Tailscale Funnel OFF.

---

## 7. Phased Rollout Plan (`Phase 11A`–`Phase 11D`) & Security Invariants

| Phase | Scope | Deliverables | Verification Gate |
|---|---|---|---|
| **11A** | **Model Provisioning (`U25`)** | `infra/squid/allow_models.txt`, `vi-model-pull` compose profile (`10.250.20.16`), `config/model_catalog.yaml`, `scripts/pull_models.py`, `Dockerfile.voice` pinned Kokoro ONNX + Faster-Whisper deps (`approved_deps.yaml` updated), pull Kokoro + Whisper + Depth models on `jarvis`. | `make lint test security` + `vi-model-pull` downloads & SHA-256 verifies `kokoro-82m-v1.0-onnx` + `faster-whisper-small-en` into `~/vi-automation/data/models` (`0444`). |
| **11B** | **Creator UI Redesign (`U26`–`U28`)** | Light/Dark CSS tokens, responsive 4-tab `StudioShell` (Desktop Sidebar + Mobile Bottom Nav) + `icon.svg`, redesigned `/`, 4-step `/create` wizard, clean split `/review`, plain-English `/analytics`, unified `/settings` (+ `/profiles` & `/security` aliases). | `tsc --noEmit`, `vitest run`, `next build`, 0 `dangerouslySetInnerHTML`, 0 inline `style={{}}`, Playwright Desktop & Mobile Light/Dark visual pass. |
| **11C** | **Live `vi-api`, `vi-worker`, `vi-voice`, `vi-renderer` Wiring (`U29`–`U30`)** | Postgres-backed `vi-api` + live SSR BFF, Ollama guard bridge (`VSEC-40` + `flock` + `keep_alive: 0`), real `pipeline_runner.py`, real `voice_worker.py` (Kokoro multi-speaker), real `render-worker.mjs` (60fps Chromium + FFmpeg inside `network_mode: none`). | Click **Create Video** on live `jarvis` → real `short_9x16_proxy.mp4` + `review-beats.jpg` generated and playable in `/review` (`206 Partial Content`, `60fps`). |
| **11D** | **Playwright E2E Suite & Live `jarvis` Rollout (`U31`)** | `apps/web/playwright.config.ts`, `apps/web/e2e/studio.spec.ts`, live rebuild & deploy on `jarvis`, full Playwright pass against `https://jarvis.tail3f5210.ts.net:8443`. | **0 failures** in Playwright live E2E, `14/14` V&I + `21/21` TechRadarBrain healthy, `vi-renderer` `network_mode: none`, `VI_ALLOW_CLOUD_AI=false`, Tailscale Funnel OFF. |

### Non-Negotiable Security & Coexistence Guardrails Preserved
- **Zero Inbound Exposure (`VSEC-01`/`VSEC-02`):** `vi-web` stays strictly `127.0.0.1:18300` behind Tailscale Serve `:8443`; Tailscale Funnel stays **OFF**.
- **Runtime Air-Gap Preserved (`VSEC-06`/`VSEC-19`):** `vi-renderer`, `vi-intake-parser`, and `vi-clamav` keep `network_mode: none`; all runtime containers keep `HF_HUB_OFFLINE=1`. Only the ephemeral `--profile model-pull` service can reach `allow_models.txt` via `vi-squid`.
- **Two-Step Cryptographic Approval Intact (`VSEC-38`):** Plain-English UI labels never weaken the single-use ticket + exact MP4 SHA-256 verification required before `vi-publisher` uploads.
- **TechRadarBrain Coexistence (`VSEC-40`):** All V&I GPU/Ollama calls respect `01:00–05:00` and `06:20–06:45 IST` blackout windows, acquire `/run/gpu-arbiter/gpu.lock`, pass `keep_alive: 0`, and never touch TechRadarBrain containers or ports.
