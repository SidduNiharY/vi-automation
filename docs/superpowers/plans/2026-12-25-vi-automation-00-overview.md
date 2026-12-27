# V&I Automation Implementation Plan: Master End-to-End Overview

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build **V&I Automation** — a local-first, security-hardened, monetizable multi-format AI storytelling video factory (YouTube Long-Form 16:9, YouTube Shorts 9:16, Instagram Reels 9:16) running split across MacBook Air M4 and ASUS TUF A15 (`jarvis`) alongside `TechRadarBrain`, starting at \$0 API cost (`Tier 1`) and upgrading seamlessly via config flag to `Tier 2` once monetized — in **eight gated phases (Phases 1–8)**.

**Architecture:** Python 3.14+ backend (`src/vi_automation/`, FastAPI, SQLAlchemy 2, Alembic, PostgreSQL 18 + `pgvector` + `pgaudit`, Procrastinate, LangGraph, Pydantic v2) paired with Node `v22.21.1` media engines (**HyperFrames `v0.10.43`**, **Archify `v3.3.0`**) and **FFmpeg 8.x** inside an isolated Docker Compose project (`name: vi`, subnet `10.250.20.0/24`, loopback ports `127.0.0.1:18300–18301` behind Tailscale Serve `:8443`). Untrusted story feeds and archival media pass through a dedicated `vi-squid` per-client allowlist, DNS-pinned SSRF fetcher, `network_mode: none` Intake Gateway (ClamAV + YARA + Prompt Guard 2), and CaMeL Dual-LLM Reader-Writer isolation; rendering runs offline in `network_mode: none`; publishing runs inside an isolated `Z3-Pub` `vi-publisher` container requiring single-use owner confirmation tickets + MP4 SHA-256 verification.

**Tech Stack:** Python `>=3.14`, `uv`, Ruff, `pytest`, `import-linter`, Pydantic v2, SQLAlchemy 2 + Alembic + `psycopg` 3, Procrastinate, LangGraph, PostgreSQL 18 + `pgvector` + `pgaudit`, Squid 6.6, ClamAV, `yara-x`, `defusedxml`, `trafilatura`, `tldextract`, Node `v22.21.1`, `pnpm` 11, HyperFrames `v0.10.43`, Archify `v3.3.0`, FFmpeg 8.x, `kokoro-onnx`, Parakeet TDT 0.6B / `faster-whisper`, Next.js 16 (Phase 7), Tailscale Serve, Falco, `auditd`, Restic + `age`.

**Spec:** [01_Idea_Monetization_and_Story_Pipeline.md](../../../01_Idea_Monetization_and_Story_Pipeline.md) · [02_Architecture_Security_and_Networking.md](../../../02_Architecture_Security_and_Networking.md) · [03_Media_Tier_Matrix_and_Plugins.md](../../../03_Media_Tier_Matrix_and_Plugins.md) · [04_Upgrades_ZeroCost_and_Tier2.md](../../../04_Upgrades_ZeroCost_and_Tier2.md) · [AGENTS.md](../../../AGENTS.md)

---

## Global Constraints

1. Python `>=3.14` (managed with `uv`); Node.js pinned strictly to `22.21.1` (`.nvmrc` + `scripts/run_node.sh`) for HyperFrames (`>= 22.19`) and Archify.
2. `VI_ALLOW_CLOUD_AI=false` by default (`VSEC-28`): cloud adapters do not register and `infra/squid/allow_cloud_ai.txt` stays comments-only unless explicitly opted in.
3. Zero inbound exposure (`VSEC-01`): every published port binds strictly to `127.0.0.1:<18000-18999>:<container>`; **Tailscale Funnel is permanently OFF**.
4. Container baseline (`VSEC-07`, `VSEC-08`, `VSEC-34`): non-root `1000:1000`, `cap_drop: [ALL]`, `no-new-privileges:true`, `read_only: true` with `tmpfs`, explicit CPU/RAM/PID limits, exec-form `["CMD", ...]` healthchecks, `@sha256:` pinned images, commit-SHA-pinned GitHub Actions.
5. No-network sandboxes (`VSEC-06`, `VSEC-36`): `vi-intake-parser`, `vi-clamav`, and `vi-renderer` (Chromium + HyperFrames + Archify + FFmpeg) MUST run `network_mode: none`. Never install Chrome/Chromium on Ubuntu `jarvis` host (`check_host.sh` check 14).
6. Dedicated `vi-squid` (`10.250.20.2` on `10.250.20.0/24`) with per-client source-IP ACLs (`VSEC-05`); zero sharing of TechRadarBrain's `squid` or `postgres`.
7. DNS-pinned SSRF guard (`VSEC-21`): HTTPS only, public unicast IPs only, max 3 allowlisted redirects, `5 MB` text / `50 MB` media / `20s` timeout caps.
8. Secrets exclusively in `secrets/` (`0600`, `1000:1000`), mounted as Docker secrets (`VSEC-10`); never committed, logged, or read by agents.
9. OAuth tokens live ONLY in `vi-publisher` (`Z3-Pub`), which enforces valid single-use confirmation ticket + exact MP4 SHA-256 verification before any upload (`VSEC-35`, `VSEC-38`).
10. Commercial license & Content ID gate (`VSEC-39`): hard-reject `CC-BY-NC` weights (`OmniVoice`, `F5-TTS`, `MusicGen`, `FLUX.1-dev`, `SDXL Turbo`, `Depth Anything V2 Base+`), `edge-tts`, `Pixabay Audio`, `Reddit` free API, `pytrends`, `Sora 2`, and `CC BY-SA` media.
11. GPU coexistence (`VSEC-40`): hard blackout during TechRadarBrain's `01:00–05:00` and `06:20–06:45 IST` windows; CPU-only default on TUF in Phases 1–3; opt-in GPU profile requires NVML pre-flight (`mem_used < 1500 MiB`, `util < 15%`, passive idle wait) + `/run/gpu-arbiter/gpu.lock` `flock` + Falco drop-ins `30/40-vi-*.yaml` + `/etc/hostsec/approved-gpu-containers.json`.
12. All external systems sit behind Python `Protocol`s; unit tests use deterministic fakes in `tests/fakes.py` with zero live network or GPU calls.
13. Timestamps stored as UTC `timestamptz`; schedules and display in `Asia/Kolkata`.
14. No dependency added without pre-approval in `infra/policy/approved_deps.yaml` (`VSEC-30`). `vi-postgres` healthcheck calls `/usr/lib/postgresql/18/bin/pg_isready` directly (bypasses Debian Perl `/etc/shadow` Falco alert).

---

## Review Focus (Top 5 Failure Modes to Pin With Automated Tests)

1. **Indirect prompt injection inside scraped RSS/HN/arXiv/Wikipedia payloads steering script claims or triggering publishing:** Pinned in Phase 2 (`vi-intake-parser` Prompt Guard 2 + CaMeL `import-linter` contract ensuring Reader has zero tools and flagged docs are hard-excluded from `FactClaim` promotion).
2. **Commercial license or Content ID leakage causing >60s YouTube Short global block or demonetization:** Pinned in Phase 1 (`test_license_enforcer.py` rejecting `CC-BY-NC`, `CC BY-SA`, `musicgen-small`, `OmniVoice`, `Pixabay Audio`, and verifying HyperFrames unauth MusicGen fallback is explicitly disabled).
3. **TOCTOU artifact tampering or unauthorized bypass between QA approval and YouTube/Instagram upload:** Pinned in Phase 5 (`test_publisher_outbox.py` proving 1-byte MP4 mutation fails SHA-256 check before any HTTP call, expired/reused tickets are rejected, and `vi-fetcher` IP cannot reach publish domains in Squid).
4. **Coexistence collision on `jarvis` tripping TechRadarBrain's `SEC-64` / Falco / `check_host.sh` gates:** Pinned in Phase 2 & 6 (`test_compose_policy.py` asserting disjoint ports `18000–18999` & subnet `10.250.20.0/24`, `network_mode: none` on `vi-renderer`, `/usr/lib/postgresql/18/bin/pg_isready`, GPU blackout window enforcement, and `falco --dry-run`).
5. **Template repetition or visual/audio spec drift tripping YPP *Inauthentic Content* or Instagram *Aggregator* penalties:** Pinned in Phase 3 & 4 (`test_anti_slop_rotation.py` enforcing visual-grammar variety + 4-tier cosine dedup + `pHash` check, plus `hyperframes check --json --strict --safe-zone shorts` and two-pass `-14 LUFS` + `faststart` validation).

---

## Architecture Decisions Ledger (`VD1`–`VD28`)

| # | Decision | Phase |
|---|---|---|
| `VD1` | **Monorepo layout:** Python package `src/vi_automation/`, Node media helpers `packages/media-runner/`, web dashboard `apps/web/` (Phase 7), Antigravity skill `.antigravity/skills/vi-director/`, infra `infra/`. | 1 |
| `VD2` | **Database & Queue:** Dedicated `vi-postgres` (`pgvector:0.8.7-pg18` + `pgaudit`, `shared_buffers=128MB`, `mem_limit: 1g`), `psycopg` 3 driver, Procrastinate queues (`fetch`, `parse`, `story`, `media`, `render`, `publish`, `analytics`). | 2 |
| `VD3` | **Compose identity & ports:** `name: vi`, loopback block `127.0.0.1:18000–18999` (`18300` `vi-web`, `18301` `vi-preview`, `18432` dev DB), Tailscale Serve `--https=8443` (Funnel permanently OFF). | 2, 7 |
| `VD4` | **Dedicated `vi-squid` (`10.250.20.2` on `10.250.20.0/24`):** Per-client static-IP ACLs (`bot=.10`, `fetcher=.11`, `media=.12`, `publisher=.13`, `cloud-ai=.14`, `clamav-update=.15`, `probe=.20`), `read_timeout 30 minutes`. | 2 |
| `VD5` | **Story Sourcing Allowlist:** Official APIs/feeds only (HN Firebase, GitHub Releases, arXiv `<=1/3s`, OpenAlex, Crossref, HF Daily Papers, Smithsonian CC0, LoC `<=15/m`, PubMed/PMC OA Commercial, OWID, World Bank, Wikimedia Core REST `w/rest.php/v1/`, Google Trends RSS, YT `mostPopular` 30d TTL). Ban Reddit, `pytrends`, `gutenberg.org` scraping. | 2 |
| `VD6` | **TechRadarBrain Read-Only Bridge:** Consumes verified notes strictly read-only via `FastMCP` (`search_notes`, `read_note`, Mac) or receive-only Syncthing mirror (TUF), hard-excluding `vault/Clippings/`. | 2 |
| `VD7` | **Profile 3 Air-Gap:** `scifi_original_shorts` reads zero external feeds; driven exclusively by local Postgres + `pgvector` Lore/Character/Timeline Bible and deterministic state machine. | 3 |
| `VD8` | **Intake Gateway (`vi-intake-parser`, `network_mode: none`):** `O_NOFOLLOW`, `libmagic`, `defusedxml`, `zipcheck`, `ffprobe -protocol_whitelist file`, fail-closed non-root `clamd` (`<= 3d` DB), `yara-x`, pixel-rebuild, NFKC scrub, `Llama-Prompt-Guard-2-86M`. | 2 |
| `VD9` | **CaMeL Dual-LLM Isolation:** Tool-less Reader outputs strict Pydantic `StorySeed`/`FactClaim[]` (`extra="forbid"`, links stripped); cross-family Checker verifies verbatim quotes (`>= 2` domains via offline `tldextract` or `1` official source); plain code writes to Postgres. Enforced via `import-linter`. | 2, 3 |
| `VD10` | **4-Tier Deduplication (`BAAI/bge-m3` 1024-dim + `pgvector` HNSW):** L1 URL/SHA-256 → L2 `>= 0.90` cluster → L3 `>= 0.82` 180-day topic cooldown → L4 `>= 0.78` opening hook block. | 3 |
| `VD11` | **Anti-Template Rotation Ledger:** Enforces `>= 2` (Shorts) / `>= 3` (Long-Form) visual grammars per episode, rotates Archify's 10 diagram types & HyperFrames registry families across consecutive episodes, verifies `pHash` distance vs last 30 episodes. | 3, 4 |
| `VD12` | **Canonical `StorySpec` Multi-Format Compiler:** Compiles one validated JSON into native `16:9` (1920×1080), standalone `9:16` (1080×1920, captions `y ≤ 1248`), and 3–5 derived `9:16` Shorts/Reels with bespoke Frame-0 hooks (zero ugly center-cropping). | 1, 4 |
| `VD13` | **Tier 1 Voice & Alignment:** Apache 2.0 `kokoro-onnx` + CC-BY-4.0 `Parakeet TDT 0.6B` (fallback `faster-whisper` INT8 + `wav2vec2` CTC); opt-in GPU MIT `Chatterbox TTS` or Apache 2.0 pinned `VoiceStudio`. Ban `OmniVoice`, `F5-TTS`, `edge-tts`. | 1, 4 |
| `VD14` | **Tier 1 Music & SFX:** MIT `ACE-Step 1.5 (2B)` + CC0 `FreePD` + Openverse (`cc0,pdm,by`) SFX; explicitly disable HyperFrames unauth `musicgen-small` fallback; ban `Pixabay Audio`. | 1, 4 |
| `VD15` | **Tier 1 Visuals & 2.5D Motion:** Archify 1080p60 + HyperFrames GSAP/Three.js + Antigravity Nano Banana / TUF opt-in `SDXL-Lightning` & `FLUX.1-schnell` GGUF Q4 + **Depth Anything V2 Small (24.8M, Apache 2.0 ONLY)** 2.5D WebGL parallax. Exclude 1.3B–2B local video diffusion (`Wan2.1`/`LTX`/`CogVideoX`) from unattended 6 GB/16 GB Tier 1. | 1, 4 |
| `VD16` | **Rendering Split:** Mac M4 runs native Node `v22.21.1` (`--gpu` VideoToolbox + Metal Chrome, `--workers 4`) for interactive/pilot renders; TUF runs hardened Docker `vi-renderer` (`network_mode: none`, `--workers 4`, `shm_size: 1g`, `--no-sandbox`, CPU `libx264` default → opt-in NVENC in Phase 6). | 1, 4, 6 |
| `VD17` | **Audio Mastering & Metadata Preservation:** Two-pass EBU R128 `loudnorm` (`I=-14:TP=-1.0:LRA=11`) + voice-priority ducking + AAC 48 kHz ≥ 192 kbps + `-movflags +faststart` with `-c:v copy`; never run `-map_metadata -1` so C2PA/IPTC stays intact. | 4 |
| `VD18` | **5-Layer Automated QA Gate:** (1) `hyperframes check --json --strict --safe-zone shorts`, (2) `snapshot --review` visual check, (3) `ffprobe` codec/LUFS/silence/faststart check, (4) synthetic-media disclosure rubric (`containsSyntheticMedia` / `is_ai_generated`), (5) anti-template `pHash`/cosine check. | 4 |
| `VD19` | **Thumbnails:** Canva MCP (`canva-thumbnail-maker` over real FFmpeg frames) on Mac + deterministic HyperFrames still fallback on TUF. | 4 |
| `VD20` | **Instagram Reels Upload:** Primary **Path A** (`graph.facebook.com/v27.0` + `rupload.facebook.com` binary resumable upload + `thumb_offset`, 0 cloud buckets, \$0). Optional pluggable **Path B1** (`graph.instagram.com` + Cloudflare R2 private bucket 15-min SigV4 presigned URL + immediate `DeleteObject` + 1-day lifecycle) when avoiding FB Page link or needing custom `cover_url`. | 5 |
| `VD21` | **YouTube Upload & Disclosure:** Resumable `videos.insert` (`youtube.upload`), auto-Shorts (`9:16` ≤ 180s; target ≤ 59s unless claim-free verified), `status.containsSyntheticMedia`, default `privacyStatus: "private"` until Google Cloud OAuth & YouTube API Audit pass. | 5 |
| `VD22` | **Owner Approval & Outbox:** Owner-only Telegram bot (`vi-bot`) + single-use `confirmation_tickets` (24h TTL) → `vi-publisher` verifies ticket + SHA-256 before any upload. Dry-run export works with zero OAuth secrets; `VI_AUTOPUBLISH_ENABLED` toggleable per profile later. | 5 |
| `VD23` | **TUF GPU Arbitration & Coexistence:** Hard blackout `01:00–05:00` & `06:20–06:45 IST`; primary render window `05:15–06:15 IST`; backup `05:05 IST`; direct NVML pre-flight (`mem_used < 1500 MiB`, `util < 15%`, passive idle wait) + `/run/gpu-arbiter/gpu.lock` + Falco `30/40-vi-*.yaml` + `/etc/hostsec/approved-gpu-containers.json`. | 6 |
| `VD24` | **Mac ↔ TUF Control & Sync:** Tailscale Serve `:8443` (`Tailscale-User-Login` + `X-Service-Token` for Mac REST API), asymmetric Syncthing folders (`vi-mac-assets` Mac→TUF, `vi-review-out` TUF→Mac on `tailscale0:22000`), Tailscale SSH for human deploys only. | 6, 7 |
| `VD25` | **Closed-Loop Analytics Optimization:** Weekly pull from YouTube Analytics API (`creatorContentType`, `averageViewPercentage`, `estimatedRevenue`) & Instagram Insights API (unified `views`, `reels_skip_rate`, `ig_reels_avg_watch_time` — never deprecated `plays`/`impressions`) at `T+24h/7d/28d` → Postgres EWMA Thompson Sampling (80% exploit / 20% explore) bounded by anti-template diversity rules. | 7 |
| `VD26` | **Tier 2 Monetized Upgrade (`--profile cloud-ai`):** Isolated `vi-cloud-ai` container (`10.250.20.14`) unlocks `gemini-4-neon`, `gemini-3.8-flash-tts`, `lyria-4` (\$0.10/song), `gemini-nano-banana-3`, selective `gemini-omni-1.2-flash` / Kling O3 / Veo 3.1, `gemini-decision-2`, and optional ElevenLabs Starter+ with zero pipeline rewrites. | 8 |

---

## Phased Build Roadmap (Phases 1–8 & Verifiable Gates)

| Phase | Plan File | Deliverable ("Done When") | Security & Quality Gate |
|---|---|---|---|
| **Phase 1: Foundation, Schemas, License Gate & Live Mac Pilot** | [phase1-foundation-and-pilot.md](2026-12-25-vi-automation-phase1-foundation-and-pilot.md) | Repo scaffolded (`uv`, `.nvmrc` `22.21.1`, `scripts/run_node.sh`, `Makefile`, `approved_deps.yaml`, `import-linter`), canonical `StorySpec` & 3 `ChannelProfile` Pydantic models, `VSEC-39` Commercial License Enforcer, Tier-1/Tier-2 Adapter `Protocol`s + `tests/fakes.py`, Antigravity Director skill, **and 1 live end-to-end 9:16 Pilot Short rendered & QA-verified on Mac M4** (Archify 1080p60 + Nano Banana art + HyperFrames GSAP/captions + local Kokoro TTS + `-14 LUFS`). | **`gate-1`:** Ruff, `lint-imports`, unit & license-trap tests, Gitleaks, `check_deps.py`, `hyperframes check --json --strict --safe-zone shorts`, `ffprobe` `-14 LUFS` + `faststart`, visual inspection of `snapshot --review`. |
| **Phase 2: Secure TUF Foundation, Dedicated Squid & Untrusted Story Intake** | `phase2-secure-intake.md` *(authored after Phase 1)* | Hardened `compose.yaml` (`name: vi`), `vi-postgres` (`pgvector` + `pgaudit`, least-privilege roles, `/usr/lib/postgresql/18/bin/pg_isready`), dedicated `vi-squid` (`10.250.20.2`) with per-client ACLs, DNS-pinned SSRF `vi-fetcher` & `vi-media-fetch`, `network_mode: none` `vi-intake-parser` (fail-closed ClamAV, YARA, `defusedxml`, `ffprobe` whitelist, Prompt Guard 2), TechRadarBrain read-only vault bridge (excluding `Clippings/`), CI scanners (`semgrep`, `trivy`, `hadolint`, `shellcheck`). | **`gate-2`:** `test_compose_policy.py` (ports `18000–18999`, digests, exec healthchecks), `make test-egress` (cross-client ACL blocks + SSRF CIDR blocks), `make simulate-intake` (XXE, zip bomb, `.m3u8` playlist, prompt injection flagged/quarantined, fail-closed with `clamd` stopped). |
| **Phase 3: Dual-LLM Story Engine, 4-Tier Dedup, Lore Bible & Rotation Ledger** | `phase3-story-and-lore-engine.md` | CaMeL Dual-LLM Reader (zero tools) + cross-family Verifier (`>= 2` domains via `tldextract`) + deterministic Writer (`import-linter` enforced), `pgvector` HNSW + `bge-m3` 4-tier dedup (`0.90 / 0.82 / 0.78`), Profile 3 air-gapped Postgres Lore/Character Bible state machine, Anti-Template Visual-Grammar Rotation Ledger, TUF Ollama `qwen3.5:4b` LangGraph autonomous loop + Mac Antigravity parity. | **`gate-3`:** `lint-imports` Reader-Writer isolation, injection red-team (0 tool calls / 0 flagged claims promoted), dedup unit/DB tests (topic cooldown + hook collision blocked), Lore Bible continuity audit test, rotation ledger anti-repeat proof. |
| **Phase 4: Multi-Format Compiler, Offline `vi-renderer`, 2.5D Parallax & 5-Layer QA** | `phase4-render-and-qa.md` | Canonical `StorySpec` → `16:9` Long-Form + standalone `9:16` + auto-derived 3–5 `9:16` Shorts/Reels compiler; Archify choreography compiler; Depth Anything V2 Small (Apache 2.0) 2.5D parallax shader + `u2net` cutout helper; offline `network_mode: none` Docker `vi-renderer` (Node `22.21.1` + Chromium + HyperFrames + Archify + FFmpeg); CPU `vi-voice` (Kokoro + Parakeet + ACE-Step/FreePD); two-pass `-14 LUFS` mastering; Canva MCP + still thumbnail generator; 5-layer QA gate + `pHash` check. | **`gate-4`:** Zero-network proof inside `vi-renderer` (`fetch()` fails), end-to-end 16:9 + 3 derived 9:16 renders pass `hyperframes check --strict --safe-zone shorts`, LUFS/faststart/C2PA preservation assertions pass, `pHash` repetition blocked. |
| **Phase 5: Outbox Publisher, Telegram Approval Bot & YouTube/Instagram Connectors** | `phase5-publisher-and-approvals.md` | Owner-only Telegram bot (`vi-bot`, `/idea`, `/status`, `/queue`, preview cards, single-use 24h confirmation tickets), isolated `Z3-Pub` `vi-publisher` (role `vi_publisher`, SHA-256 tamper seal), Dry-Run local packager, YouTube Data API v3 resumable uploader (`videos.insert` + `containsSyntheticMedia` + `thumbnails.set`), Instagram Reels uploader (**Path A `rupload.facebook.com`** default + pluggable **Path B1 R2 15-min signed URL**), optional per-profile `VI_AUTOPUBLISH_ENABLED` toggle. | **`gate-5`:** Outbox tamper test (1-byte MP4 edit aborts before network), expired/reused ticket rejected, non-owner Telegram chat gets 0 reply, `vi-publisher` Squid ACL refuses RSS/media domains, Path A & Path B1 mock contract tests + live `private` YouTube dry-run test. |
| **Phase 6: TUF (`jarvis`) Go-Live, Host Coexistence, Falco & Opt-In GPU Profile** | `phase6-tuf-golive-and-gpu.md` | Host install scripts (`infra/host/install_host.sh`), Falco drop-ins (`30-vi-lists.yaml`, `40-vi-rules.yaml`), `auditd` `vi.rules` + honeytokens, `vi-integrity.timer`, `vi-alerter.service`, `vi-backup.timer` (`05:05 IST`) + `restore_test.sh`, asymmetric Syncthing folders, GPU Arbiter (blackout `01:00–05:00` & `06:20–06:45 IST`, NVML pre-flight, `/run/gpu-arbiter/gpu.lock`, `/etc/hostsec/approved-gpu-containers.json`), opt-in `--profile gpu` (NVENC + ComfyUI `FLUX.1-schnell`/`SDXL-Lightning` + Chatterbox + ACE-Step). | **`gate-6`:** `TechRadarBrain/infra/host/check_host.sh` passes 100% AFTER `vi` starts, `sudo falco --dry-run` clean, Mac `nmap` shows 0 LAN ports, backup restore drill passes, simulated attacks raise alerts within 60s, GPU blackout & `flock` contention tests pass with 0 `SEC-64` false alarms. |
| **Phase 7: Tailscale Review Web UI (`vi-web`) & Closed-Loop Analytics Optimizer** | `phase7-web-and-analytics.md` | Hardened Next.js 16 BFF (`vi-web` on `127.0.0.1:18300` → Tailscale Serve `:8443`, `Tailscale-User-Login`, CSP nonces, `Host`/`Origin` CSRF, `/api/mac/*` `X-Service-Token` bridge for Antigravity) + `vi-api`, inline 16:9/9:16 player, QA & license ledger view, 1-click confirmation tickets, weekly YouTube Analytics API (`creatorContentType`) & Instagram Insights API (`views`, `reels_skip_rate`) sync → Postgres EWMA Thompson Sampling feedback loop. | **`gate-7`:** Playwright + `@axe-core/playwright` security/a11y E2E (foreign `Host` `400`, CSRF `403`, Funnel OFF, 0 critical Axe), analytics schema & EWMA bandit unit tests verifying deprecated `plays`/`impressions` are never requested. |
| **Phase 8: Tier 2 Monetized Cloud Upgrade Pack (`--profile cloud-ai`)** | `phase8-tier2-cloud-upgrade.md` | Isolated `vi-cloud-ai` container (`10.250.20.14`, disabled by default until `VI_ALLOW_CLOUD_AI=true`), concrete Tier 2 adapters (`gemini-4-neon`, `gemini-3.8-flash-tts`, `lyria-4`, `gemini-nano-banana-3`, selective `gemini-omni-1.2-flash` / Kling O3 / Veo 3.1, `gemini-decision-2`, ElevenLabs Starter+), per-episode budget caps & spend ledger, YouTube OAuth Audit & automated `publishAt` scheduling checklist. | **`gate-8`:** Fail-closed test proving `VI_ALLOW_CLOUD_AI=false` blocks all Tier 2 calls + Squid denies `generativelanguage.googleapis.com`; hard per-episode budget cap enforcement test; C2PA preservation check on `lyria-4` renders. |

---

## Repository Target Layout

```text
V&I automation/
├── 01_Idea_Monetization_and_Story_Pipeline.md
├── 02_Architecture_Security_and_Networking.md
├── 03_Media_Tier_Matrix_and_Plugins.md
├── AGENTS.md
├── .nvmrc                                # 22.21.1 (Node LTS for HyperFrames + Archify)
├── pyproject.toml · uv.lock              # Python >=3.14 package `vi_automation`
├── Makefile                              # lint, test, security, gate-1..gate-8
├── compose.yaml · compose.dev.yaml       # Hardened `name: vi` services (Phase 2+)
├── config/
│   └── profiles/                         # tech_ai_explainers.yaml, history_psych_stories.yaml, scifi_original_shorts.yaml
├── src/vi_automation/
│   ├── schemas/                          # StorySpec, ChannelProfile, FactClaim, AssetProvenance, PublishTicket
│   ├── compliance/                       # License enforcer (VSEC-39), disclosure rubric, anti-slop rotation
│   ├── adapters/                         # Protocols + Tier 1 local adapters + Tier 2 opt-in cloud adapters
│   ├── security/                         # DNS-pinned SSRF guard, text sanitizer, SHA-256 tamper seal, GPU arbiter
│   ├── intake/                           # No-network Intake Gateway (libmagic, defusedxml, clamav, yara, prompt-guard)
│   ├── sourcing/                         # Profile 1/2 API fetchers, TechRadarBrain read-only bridge, Profile 3 Lore Bible
│   ├── pipeline/                         # CaMeL Reader (tool-less), Verifier, Writer, 4-tier dedup, Multi-Format compiler
│   ├── media/                            # Archify runner, HyperFrames runner, 2.5D depth parallax, EBU R128 mastering, QA
│   ├── publisher/                        # Isolated Z3-Pub Outbox executor (Dry-run, YouTube v3, IG Path A/B1)
│   ├── analytics/                        # Weekly YT Analytics & IG Insights sync + EWMA Thompson Sampling optimizer
│   ├── bot/                              # Owner-only Telegram approval & /idea bot
│   ├── api/                              # Model-free FastAPI backend (Phase 7)
│   └── db/                               # SQLAlchemy 2 models & Alembic migrations
├── packages/media-runner/                # Node v22.21.1 wrappers for HyperFrames plugin-cli & Archify story video
├── apps/web/                             # Hardened Next.js 16 Review & Analytics BFF (Phase 7)
├── .antigravity/skills/vi-director/      # Antigravity-native zero-cost Tier 1 orchestration skill
├── infra/
│   ├── docker/                           # Multi-stage SHA-pinned Dockerfiles (python, vi-renderer, vi-voice, vi-squid)
│   ├── squid/                            # squid.conf + per-role allow_*.txt files
│   ├── postgres/init/                    # Roles (vi_migrator/app/publisher/bot/ro), pgaudit, honeytokens
│   ├── falco/                            # 30-vi-lists.yaml, 40-vi-rules.yaml
│   ├── host/                             # install_host.sh, check_coexistence.sh, audit/vi.rules, systemd timers
│   ├── policy/                           # approved_deps.yaml, compose_exceptions.yaml
│   └── backup/                           # backup.sh, restore_test.sh
├── scripts/                              # run_node.sh, check_deps.py, check_skills.py, check_licenses.py, check_model_files.py
├── tests/                                # Mirrors src/ + tests/fakes.py + tests/security/
└── docs/
    ├── research/                         # 4 primary-source research reports
    ├── diagrams/                         # Validated Archify system architecture HTML + SVG
    └── superpowers/plans/                # Master overview + per-phase TDD plans
```
