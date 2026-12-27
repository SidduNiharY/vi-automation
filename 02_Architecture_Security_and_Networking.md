# 02 — End-to-End Architecture, Security & Network Handling

**As of 2026-12-25.** Build-ready security, networking, and multi-project TUF (`jarvis`) coexistence architecture for **V&I Automation**. Modeled directly on [TechRadarBrain/05_Architecture.md](file:///Users/siddumanju/Desktop/Resume%20Projects/TechRadarBrain/05_Architecture.md) so both systems share identical zero-trust rigor and coexist on `jarvis` with zero conflicts.

> **Primary Research Backing:** [01-story-sourcing-and-network-ingestion.md](docs/research/01-story-sourcing-and-network-ingestion.md) · [02-security-networking-and-tuf-coexistence.md](docs/research/02-security-networking-and-tuf-coexistence.md) · [03-media-engines-hardware-and-monetization-ops.md](docs/research/03-media-engines-hardware-and-monetization-ops.md).

---

## 1. System Context & Hardware Partition

```text
         ┌────────────────────── Z0 INTERNET (untrusted) ──────────────────────┐
         │ Story APIs & Curated RSS · CC0/PD Archival Media · Telegram Bot API │
         │ YouTube Data & Analytics API · Meta Graph / rupload.facebook.com    │
         │ (Optional: Cloudflare R2 ephemeral staging · Tier 2 Cloud AI [OFF]) │
         └──────────────────────────────▲──────────────────────────────────────┘
                     outbound HTTPS :443 ONLY through dedicated vi-squid (10.250.20.2)
         ┌──────────────────────────────┴──────────────────────────────────────┐
         │ LINUX SERVER: jarvis — ASUS TUF A15 (Ubuntu 26.04.1 LTS)            │
         │ RTX 3060 (6 GB VRAM) · 16 GB RAM · Docker 29.9.3 · Asia/Kolkata     │
         │                                                                     │
         │  ┌─────────────────────────────┐  ┌──────────────────────────────┐  │
         │  │ Compose project: techradar  │  │ Compose project: vi (NEW)    │  │
         │  │ • 10.250.10.0/24 (squid)    │  │ • 10.250.20.0/24 (vi-squid)  │  │
         │  │ • 127.0.0.1:3000/3001/7860  │  │ • 127.0.0.1:18300 / :18301   │  │
         │  │ • Tailscale Serve :443      │  │ • Tailscale Serve :8443      │  │
         │  │ • Night GPU: 01:00–05:00    │  │ • Primary Render: 05:15–06:15│  │
         │  └─────────────────────────────┘  └──────────────────────────────┘  │
         │  Host Z6: Falco (10/20-techradar + 30/40-vi) · auditd · AIDE · ufw  │
         │  GPU Arbiter: NVML pre-flight + /run/gpu-arbiter/gpu.lock (flock)   │
         └──────────────────────────────▲──────────────────────────────────────┘
                                        │ Tailscale (Tailnet Lock, Funnel OFF)
                                        │  • Serve :8443 (HTTPS + Tailscale-User-Login + X-Service-Token)
                                        │  • Syncthing tailscale0:22000 (asymmetric Send/Receive Only)
                                        │  • Tailscale SSH tailscale0:22 (human ops only)
         ┌──────────────────────────────┴──────────────┐     ┌────────────────────┐
         │ MacBook Air M4 (16 GB Unified, macOS)       │     │ Phone              │
         │ • Antigravity (AI Director, Nano Banana,    │     │ • Owner-only       │
         │   Canva MCP, interactive pilot renders)     │     │   Telegram Bot     │
         │ • HyperFrames Studio Preview & M4 GPU       │     │   (/idea, approve  │
         │ • TechRadarBrain read-only FastMCP (stdio)  │     │   tickets, alerts) │
         └─────────────────────────────────────────────┘     └────────────────────┘
```

### 1.1 Split Workload Strategy (MacBook Air M4 vs. TUF `jarvis`)

| Workload | MacBook Air M4 (16 GB) | TUF `jarvis` (RTX 3060 6 GB / 16 GB RAM) |
|---|---|---|
| **Story Sourcing & Untrusted Intake** | Ad-hoc Antigravity research & owner seed ideas | **24/7 Primary:** `vi-fetcher` → `vi-squid` → `vi-intake-parser` (`network_mode: none`) → `vi-postgres` (`pgvector`) |
| **Scripting & Storyboarding** | **Tier 1 Flagship:** Antigravity skill + TechRadarBrain read-only MCP | **Tier 1 Autonomous 24/7:** Local Ollama `qwen3.5:4b` + `gemma4:e2b-it-qat` LangGraph loop (NVML-gated) |
| **Scene Art & Thumbnails** | **Antigravity Nano Banana** (`image-generator`) + **Canva MCP** (`canva-thumbnail-maker`) | Opt-in `vi-comfyui` (`FLUX.1-schnell` GGUF Q4 / `SDXL-Lightning` / `Depth Anything V2 Small`), NVML+`flock` gated |
| **Voiceover, Alignment & Music** | Local Kokoro / Parakeet on M4 for fast pilot runs | `vi-voice` (CPU-only `kokoro-onnx` + Parakeet by default; opt-in GPU `Chatterbox` / `ACE-Step 1.5` gated by `flock`) |
| **Archify & HyperFrames Rendering** | Native macOS Node `v22.21.1` (`--gpu` VideoToolbox + Metal Chrome) for interactive previews & flagship runs | Hardened Docker `vi-renderer` (`network_mode: none`, CPU `libx264` default in Phase 1–2 → opt-in NVENC in Phase 4+) during `05:15–06:15 IST` & idle slots |
| **Publishing & Analytics** | Never holds production YouTube/IG OAuth refresh tokens | **Exclusive owner:** Isolated `vi-publisher` (`Z3-Pub`) consuming signed outbox rows + single-use confirmation tickets |

---

## 2. Complete Service Catalogue (`compose.yaml`, `name: vi`)

All containers inherit the `x-hardened` baseline (`VSEC-07`): `user: "1000:1000"` (unless narrowly exempted in `compose_exceptions.yaml`), `cap_drop: ["ALL"]`, `security_opt: ["no-new-privileges:true"]`, `read_only: true`, `tmpfs: ["/tmp"]`, explicit `mem_limit`/`cpus`/`pids_limit`, `json-file` log rotation (`10m × 3`), exec-form `["CMD", ...]` healthchecks (`VSEC-34`), and `@sha256:` immutable image digests (`VSEC-08`).

| Service | Container Name | Profile | Networks & Static IP | Secrets | Internet / Exposure | Responsibility |
|---|---|---|---|---|---|---|
| `vi-postgres` | `vi-postgres-1` | core | `vi_db` (internal) | `pg_super_pw`, `pg_migrator_pw`, `pg_app_pw`, `pg_pub_pw`, `pg_bot_pw`, `pg_ro_pw` | **None** (dev-only `127.0.0.1:18432`) | PostgreSQL 18 + `pgvector` + `pgaudit` (`shared_buffers=128MB`, `mem_limit: 1g`). Healthcheck uses `/usr/lib/postgresql/18/bin/pg_isready` directly (bypasses Debian Perl wrapper `/etc/shadow` Falco trigger!). |
| `vi-migrate` | `vi-migrate-1` | core | `vi_db` | `pg_migrator_pw` | **None** | Runs Alembic migrations (`0001`..`N`), then exits. |
| `vi-squid` | `vi-squid-1` | core | `vi_egress_internal` (`10.250.20.2`), `vi_egress_out` | none | **HTTPS :443 allowlist ONLY** | Dedicated egress proxy (`ubuntu/squid:6.6-24.04_beta@sha256:...`), `read_timeout 30 minutes`, per-client source-IP ACLs, blocks RFC1918/Tailscale/metadata CIDRs. |
| `vi-clamav-update` | `vi-clamav-update-1` | core | `vi_egress_internal` (`10.250.20.15`) | none | `database.clamav.net` via `vi-squid` | Syncs AV signatures (`freshclam`) into `vi_clamav_db` volume (fail-closed if signatures > 3 days old). |
| `vi-clamav` | `vi-clamav-1` | core | **`network_mode: none`** | none | **None** | Non-root `100:101` `clamd` reachable strictly via Unix socket volume (`vi_clamav_sock`). |
| `vi-fetcher` | `vi-fetcher-1` | core | `vi_db`, `vi_egress_internal` (`10.250.20.11`) | `pg_app_pw`, optional API keys (`openalex`, `api_data_gov`, `ncbi`, `github`) | `allow_stories.txt` via `vi-squid` | DNS-pinned SSRF-guarded HTTP/RSS/API fetcher; enforces per-domain rate limits, `5 MB` cap, `20s` timeout, zero unapproved redirects; drops raw bytes into `data/raw-stories/`. |
| `vi-media-fetch` | `vi-media-fetch-1` | core | `vi_db`, `vi_egress_internal` (`10.250.20.12`) | `pg_app_pw`, optional `pexels`/`openverse` keys | `allow_media.txt` via `vi-squid` | Fetches strictly commercial-cleared archival visuals/SFX (`Smithsonian`, `NASA`, `Wikimedia PD/CC0/CC-BY`, `Openverse`, `Pexels`); re-verifies resolved redirect URLs against `allow_media.txt`; writes raw binaries to `data/raw-media/`. |
| `vi-intake-parser` | `vi-intake-parser-1` | core | **`network_mode: none`** | none | **None** | **Untrusted Intake Gateway (`VSEC-06`, `VSEC-36`):** `O_NOFOLLOW`, `libmagic`, `defusedxml` (`forbid_dtd=True`), `zipcheck`, `ffprobe -protocol_whitelist file`, non-root `clamd` `zINSTREAM` scan, `yara-x`, `trafilatura`, NFKC invisible-char stripping, pixel-rebuild for flagged PDFs/images, and `Llama-Prompt-Guard-2-86M` injection scoring. Writes validated payloads to `data/clean/` or quarantines to `data/quarantine/`. |
| `vi-worker` | `vi-worker-1` | core | `vi_db`, `vi_core` | `pg_app_pw` | **None** | Procrastinate async job runner (`ingest`, `read`, `verify`, `dedup`, `storyboard`, `qa`, `analytics_agg`). Enforces CaMeL Dual-LLM Reader (zero tools) → Verifier → Deterministic Writer separation (`import-linter` contracts). Never holds YouTube/Meta/Telegram tokens. |
| `vi-voice` | `vi-voice-1` | core / `gpu` | `vi_core` | none | **None** (`HF_HUB_OFFLINE=1`) | Offline local TTS (`kokoro-onnx`, opt-in GPU `Chatterbox`), word alignment (`Parakeet TDT 0.6B` / `faster-whisper`), and opt-in `ACE-Step 1.5` music generation. Safetensors/ONNX only (`VSEC-19`). |
| `vi-renderer` | `vi-renderer-1` | core / `gpu` | **`network_mode: none`** | none | **None** | Hardened Node `v22.21.1` + Headless Chromium + **HyperFrames `v0.10.43`** + **Archify `v3.3.0`** + **FFmpeg 8.x** + **bundled offline SIL OFL fonts** (`read_only: true`, `shm_size: 1g`, `init: true`, `cap_drop: ALL`, `--no-sandbox` inside `network_mode: none`). Consumes self-contained render bundles from `data/render-bundles/` and writes mastered MP4s + QA sheets to `data/render-out/`. CPU `libx264` default; opt-in NVENC (`gpu` profile) strictly gated by NVML + `flock` and **NVMe `< 25 GB` free hard stop** (7-day temp purge, see [04_Upgrades_ZeroCost_and_Tier2.md Part D](04_Upgrades_ZeroCost_and_Tier2.md)). |
| `vi-bot` | `vi-bot-1` | core | `vi_db` (role `vi_bot`), `vi_egress_internal` (`10.250.20.10`) | `pg_bot_pw`, `vi_telegram_token` | `api.telegram.org` ONLY via `vi-squid` | Owner-only Telegram bot (`VI_TELEGRAM_OWNER_CHAT_ID`, strangers get 0 response, `VSEC-22`). Handles `/idea`, `/status`, `/queue`, `/preview`, and **two-step single-use publish confirmation tickets** (`VSEC-35`). Writes only to `owner_commands` / `ticket_approvals`. |
| `vi-publisher` | `vi-publisher-1` | core | `vi_db` (role `vi_publisher`), `vi_egress_internal` (`10.250.20.13`) | `pg_pub_pw`, `yt_oauth_client`, `yt_refresh_token`, `ig_access_token`, optional `r2_creds` | `allow_publish.txt` ONLY via `vi-squid` | **Isolated `Z3-Pub` Outbox Executor:** Zero LLM access, zero untrusted intake mounts, read-only `data/approved-exports/`. Executes YouTube `videos.insert` / `thumbnails.set`, Instagram `rupload.facebook.com` (Path A) or R2 ephemeral staging (Path B1), and weekly YouTube Analytics + Instagram Insights pulls. Verifies **both** a valid unexpired confirmation ticket AND exact artifact **SHA-256 hash match** before opening any outbound socket (`VSEC-38`). |
| `vi-api` | `vi-api-1` | web | `vi_db`, `vi_core`, `vi_web_internal` | `pg_app_pw`, `vi_web_token`, `vi_mac_api_token` | **None** | Model-free FastAPI JSON backend. Streams Mac uploads to `data/mac-uploads/` (never opens them; hands off to `vi-intake-parser`), exposes episode/QA/analytics state, and issues/consumes confirmation tickets. |
| `vi-web` | `vi-web-1` | web | `vi_web_internal`, `vi_edge` (no masquerade) | `vi_web_token` | `127.0.0.1:18300` → Tailscale Serve `:8443` | Hardened Next.js 16 BFF (CSP nonces, `Tailscale-User-Login` verify, `Host`/`Origin` CSRF guard). Serves Review Inbox, MP4 player, QA rubrics, Analytics dashboard, and `/api/mac/*` bridge for MacBook Air M4. |
| `vi-preview` | `vi-preview-1` | `preview` (off) | `vi_edge` | none | `127.0.0.1:18301` (on-demand) | Optional remote HyperFrames Studio preview over SSH/Tailscale Serve. |
| `vi-comfyui` | `vi-comfyui-1` | `gpu` (off) | `vi_core` | none | **None** (`HF_HUB_OFFLINE=1`) | Opt-in local RTX 3060 image & depth generator (`FLUX.1-schnell` GGUF Q4, `SDXL-Lightning`, `Depth Anything V2 Small`). Safetensors/GGUF only; gated by NVML + `flock`. |
| `vi-cloud-ai` | `vi-cloud-ai-1` | `cloud-ai` (off) | `vi_core`, `vi_egress_internal` (`10.250.20.14`) | optional `gemini_api_key`, `elevenlabs_key`, `fal_key` | `allow_cloud_ai.txt` (empty by default!) | **Tier 2 Monetized Gateway (OFF by default, `VSEC-28`).** Only starts when `VI_ALLOW_CLOUD_AI=true` + `--profile cloud-ai`. Keeps cloud API keys completely out of `vi-worker` and `vi-fetcher`. |

---

## 3. Trust Zones (`Z0`–`Z6`) & Network Isolation

| Zone | Members | Enforced Invariants |
|---|---|---|
| **Z0 Internet** | Upstream APIs, RSS, Media CDNs, YouTube, Meta, Telegram | Never trusted. Zero inbound listeners on `jarvis` (`VSEC-01`). |
| **Z1 Egress Edge** | `vi-squid`, `vi-bot`, `vi-fetcher`, `vi-media-fetch`, `vi-publisher`, `vi-clamav-update`, `vi-cloud-ai*` | 100% outbound traffic traverses `vi-squid:3128` (`HTTPS CONNECT :443` only). Per-service source-IP ACLs guarantee `vi-fetcher` can never call Google/Meta/Telegram and `vi-publisher` can never fetch RSS/media. Private/CGNAT/Tailscale/metadata CIDRs blocked at Squid AND in Python SSRF guard (`VSEC-05`, `VSEC-21`). |
| **Z2 No-Network Sandboxes** | `vi-intake-parser`, `vi-clamav`, `vi-renderer` | `network_mode: none`. Neither untrusted scraped inputs NOR generated HTML/GSAP/JS bundles inside Chromium can open any external socket or reach DB/secrets (`VSEC-06`, `VSEC-36`). |
| **Z3 Trusted Core** | `vi-postgres`, `vi-worker`, `vi-voice`, `vi-api`, `vi-comfyui*` | Zero internet access. Reader model has zero tools; Writer is deterministic Python (`import-linter` enforced). |
| **Z3-Pub Publisher Vault** | `vi-publisher` | Least-privilege Postgres role `vi_publisher` (reads `publish_outbox` + `confirmation_tickets`, writes `publish_receipts` + `episode_metrics_snapshots` only). Holds OAuth refresh tokens (`0600` Docker secrets). Requires ticket + SHA-256 match. |
| **Z4 Interfaces** | `vi-web`, `vi-preview*`, `vi-bot` replies | Strict `Tailscale-User-Login`, `Host` allowlist (`400`), CSRF `Origin` (`403`), per-request CSP nonces, inert Markdown. |
| **Z5 Owner Devices** | MacBook Air M4, Phone | Private Tailscale tailnet only (`Tailnet Lock` on, `Tailscale Funnel` permanently **OFF**). Asymmetric Syncthing folders (`Send Only` ↔ `Receive Only`) on `tailscale0:22000`. |
| **Z6 Host Defense** | Host Falco (`30-vi-lists.yaml`, `40-vi-rules.yaml`), `auditd` (`vi.rules`), AIDE, `vi-integrity.timer`, `vi-alerter.service`, `vi-backup.timer` | Bare-metal Ubuntu outside Docker. Compromise of any `vi-*` container cannot silence alerts or tamper with `age`-encrypted incident bundles. |

---

## 4. Story Network Handling & Untrusted Intake Defense (End-to-End Flow)

Every single byte of external story text, XML, JSON, PDF, image, or video traverses **five strict defense barriers** before influencing a script or render:

1. **Barrier 1 — Per-Client Squid Allowlist (`vi-squid` `10.250.20.2`):**
   - `vi-fetcher` (`10.250.20.11`) can ONLY connect via `CONNECT :443` to `infra/squid/allow_stories.txt` (exact hostnames: `hacker-news.firebaseio.com`, `api.github.com`, `github.com`, `export.arxiv.org`, `arxiv.org`, `api.openalex.org`, `api.crossref.org`, `huggingface.co`, `en.wikipedia.org`, `api.wikimedia.org`, `eutils.ncbi.nlm.nih.gov`, `pmc.ncbi.nlm.nih.gov`, `www.loc.gov`, `tile.loc.gov`, `api.si.edu`, `ids.si.edu`, `api.worldbank.org`, `ourworldindata.org`, `trends.google.com`, `www.googleapis.com` [read-only trending], plus explicitly reviewed engineering blogs).
   - `vi-media-fetch` (`10.250.20.12`) can ONLY connect to `infra/squid/allow_media.txt` (`commons.wikimedia.org`, `upload.wikimedia.org`, `images-api.nasa.gov`, `images-assets.nasa.gov`, `api.openverse.org`, `api.pexels.com`, `images.pexels.com`, `videos.pexels.com`, `freesound.org`, `cdn.freesound.org`).
   - **Permanent Deny-List:** Reddit (`*.reddit.com`), `www.gutenberg.org`, URL shorteners (`bit.ly`, `t.co`, `tinyurl.com`), raw IP literals, RFC1918/Tailscale/metadata CIDRs.
2. **Barrier 2 — DNS-Pinned SSRF Fetcher (`vi-fetcher` / `vi-media-fetch`):**
   - Validates scheme (`https` only), resolves DNS once and verifies all A/AAAA records are public unicast IPs, pins the resolved IP for the connection (closing TOCTOU DNS-rebinding), re-validates every HTTP `301`/`302` redirect target against the domain allowlist (max 3 hops), and enforces hard caps (`5 MB` text/PDF, `50 MB` archival media, `20s` timeout, per-host rate limits e.g., arXiv `1 req/3s`, LoC `≤ 15 req/min`).
3. **Barrier 3 — No-Network Intake Gateway (`vi-intake-parser`, `network_mode: none`):**
   - `O_NOFOLLOW` open checks (blocks symlink escapes).
   - Magic-byte verification (`libmagic`), `defusedxml` (`forbid_dtd=True`, blocks XXE & billion-laughs), archive bomb checks (`zipcheck`), and `ffprobe -protocol_whitelist file -format_whitelist mov,mp4,matroska,webm,png,jpeg,webp,wav,mp3,flac` (rejects `.m3u8`/HLS/playlist SSRF triggers!).
   - Fail-closed `clamd` (`zINSTREAM` over Unix socket; pauses intake if `clamd` is down or signatures > 3 days old) + `yara-x` rules.
   - Media/PDF sanitization: pixel-rebuild for flagged PDFs/images (strips hidden JS, macros, polyglot payloads), `trafilatura` HTML extraction, NFKC Unicode normalization & zero-width/bidi control-char stripping.
   - Prompt-injection classifier (`Llama-Prompt-Guard-2-86M` baked offline into image via pinned revision) scoring text: `≥ 0.5` or 1 pattern hit → **`flag`** (excluded from verified fact pool); `≥ 0.98` and ≥ 2 pattern hits → **`quarantine`**.
4. **Barrier 4 — CaMeL / Dual-LLM Reader-Writer Isolation (Enforced by `import-linter`):**
   - **Quarantined Reader:** Tool-less LLM sees sanitized untrusted text wrapped in strict untrusted delimiters and outputs **only** a strict Pydantic `StorySeed` / `FactClaim[]` (`extra="forbid"`, links stripped). It has zero write, render, shell, or publish tools.
   - **Cross-Family Verifier + Deterministic Writer:** Verifies verbatim quotes against source chunks, checks multi-domain corroboration (`≥ 2` distinct registrable domains via offline `tldextract`, or `1` official primary domain), verifies `bge-m3` 4-tier deduplication, and writes validated records via plain deterministic Python.
5. **Barrier 5 — Read-Only `TechRadarBrain` Knowledge Bridge:**
   - Consumes `TechRadarBrain` verified research strictly read-only via `FastMCP` (`search_notes`, `read_note`, `SEC-24` — capped at 10 results, `.md ≤ 200 KB`, symlink/traversal blocked) on Mac or receive-only Syncthing mirror on TUF, **hard-excluding `vault/Clippings/`** so unverified web clippings are never promoted as verified facts.

---

## 5. Publishing Network Architecture (YouTube & Instagram)

### 5.1 Outbox & Tamper-Proof Confirmation Flow (`Z3-Pub`)

```text
[vi-worker / QA PASS] ──► writes master MP4 + SHA-256 to data/approved-exports/<ep>/
                          creates `publish_outbox` row (status: AWAITING_APPROVAL)
                          creates `confirmation_tickets` row (single-use, TTL: 24h)
                                      │
                                      ▼
          [vi-bot (Telegram)] OR [vi-web (Tailscale :8443)]
          Displays QA summary, storyboard frames, AI-disclosure flag, SHA-256 prefix
          Owner taps [Approve Draft] / [Approve Scheduled] / [Reject]
                                      │
                                      ▼
          [vi-publisher (Z3-Pub, IP 10.250.20.13, role: vi_publisher)]
          1. Verifies ticket (valid, unused, signed by owner, unexpired)
          2. Re-computes SHA-256 of MP4 on read-only mount == ticket.artifact_sha256
             (mismatch → ABORT + CRITICAL security alert!)
          3. Executes upload via vi-squid (`allow_publish.txt` ONLY)
          4. Marks ticket consumed & writes immutable `publish_receipts` row
```

### 5.2 YouTube Data API v3 Transport
- **OAuth 2.0 & Expiry Guard:** Stored strictly in `secrets/yt_oauth_client` & `secrets/yt_refresh_token` (`0600`, mounted ONLY in `vi-publisher`). Narrow scopes: `youtube.upload`, `yt-analytics.readonly`, `yt-analytics-monetary.readonly`. Monitor tracks token TTL (**Google Testing 7-day** expiry alert 48 h early; **Meta 60-day** long-lived token auto-refresh at **day 45**; see [04_Upgrades_ZeroCost_and_Tier2.md Part D](04_Upgrades_ZeroCost_and_Tier2.md)).
- **Upload Idempotency & Disk Guard:** `publish_outbox` / `publish_receipts` enforce `UNIQUE(episode_id, platform, artifact_sha256)` with crash-safe stage checkpoints, and `vi-publisher` / `vi-renderer` halt safely if NVMe free space drops below **25 GB** (7-day temp purge).
- **Resumable Upload:** `POST https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status` via `vi-squid` (`oauth2.googleapis.com` + `www.googleapis.com`).
- **Auto-Shorts & AI Disclosure:** Vertical `9:16` MP4 ≤ 180s (target ≤ 59s unless 100% claim-free) auto-classifies as a Short; sets `status.containsSyntheticMedia` automatically from QA gate; defaults to `privacyStatus: "private"` until Google Cloud OAuth verification & YouTube API Audit complete, then unlocks `publishAt` / `public`.
- **Thumbnails:** `POST https://www.googleapis.com/upload/youtube/v3/thumbnails/set?videoId=<id>` (≤ 2 MB PNG/JPG from Canva MCP / HyperFrames still).

### 5.3 Instagram Reels Transport (Zero-Bucket Primary + R2 Fallback)
- **Path A — Primary Recommended (Facebook Login for Business Resumable Upload, \$0 & 0 Cloud Buckets):**
  1. `POST https://graph.facebook.com/v27.0/{ig_user_id}/media` (`media_type=REELS`, `upload_type=resumable`, `caption`, `thumb_offset`, `is_ai_generated`).
  2. Binary chunked `POST https://rupload.facebook.com/ig-api-upload/v27.0/{container_id}` (`Authorization: OAuth <token>`, `offset`, `file_size`, up to 1 GB) outbound through `vi-squid`.
  3. Poll `GET https://graph.facebook.com/v27.0/{container_id}?fields=status_code` until `FINISHED`, then `POST /{ig_user_id}/media_publish`.
  - *Requirement:* Instagram Business account linked to a Facebook Page (`instagram_basic`, `instagram_content_publish`, `pages_show_list`, `instagram_manage_insights`).
- **Path B1 — Optional Fallback / Custom Canva `cover_url` (Instagram Login + Ephemeral Cloudflare R2, \$0 Free Tier):**
  - Private R2 bucket (10 GB/mo free, \$0 egress, **no public `r2.dev`**) pinned in `allow_publish.txt` to exact `<account_id>.r2.cloudflarestorage.com`.
  - `vi-publisher` uploads `staging/<uuid>.mp4`, generates a **15-minute AWS SigV4 presigned `GetObject` URL**, submits to `graph.instagram.com`, polls until `FINISHED`/`ERROR`, and **immediately executes `DeleteObject`** (backed by a 1-day R2 Object Lifecycle expiration rule).
- **Tailscale Funnel — HARD REJECT (`VSEC-01`):** Permanently forbidden; verified OFF in `check_host.sh` and CI policy tests.

---

## 6. TechRadarBrain Coexistence Contract on `jarvis`

Running `vi-automation` alongside `TechRadarBrain` on `jarvis` without breaking a single TechRadar security gate requires enforcing **six explicit coexistence rules**:

| Coexistence Area | Conflict Found in TechRadarBrain | Mandatory `vi-automation` Solution |
|---|---|---|
| **1. Ports, Subnets & Tailscale** | TechRadar uses `3000/3001/7860/8384/11434/11435/55432`, subnet `10.250.10.0/24`, Tailscale Serve `:443`. | `vi` uses `127.0.0.1:18300` (`vi-web`), `:18301` (`vi-preview`), `:18432` (dev DB), subnet `10.250.20.0/24`, Tailscale Serve `--https=8443`. |
| **2. Dedicated `vi-squid` & `vi-postgres`** | TechRadar's `resources.py` warns > 200 MB/hr outbound; `alerter.py` watches TechRadar's `postgres` DDL/role logs. | Dedicated `vi-squid` (`10.250.20.2`) and tuned `vi-postgres` (`shared_buffers=128MB`, `mem_limit: 1g`). Zero cross-project alerts. |
| **3. `SEC-64` GPU Watcher & 6 GB VRAM Budget** | `resources.py` fires `CRITICAL unknown GPU process` for ANY non-TechRadar `nvidia-smi` compute PID (even FFmpeg NVENC!), and TechRadar uses RTX 3060 during `01:00–05:00 IST` + daytime Jarvis sessions. | **(a)** Default `vi-renderer`/`vi-voice` to **CPU-only** in Phase 1–2 (0 VRAM, 0 compute PIDs, zero TechRadar changes). **(b)** Hard blackout `01:00–05:00` & `06:20–06:45 IST`; primary batch window `05:15–06:15 IST`. **(c)** Opt-in `gpu` profile enforces direct NVML pre-flight (`mem_used < 1500 MiB`, `util < 15%`, passive idle wait — never evict Ollama!) + `/run/gpu-arbiter/gpu.lock` `flock` + shared `/etc/hostsec/approved-gpu-containers.json`. |
| **4. Falco (`SEC-58`) Rules** | `nvidia-cdi-hook` `memfd_create` and Debian `/usr/bin/pg_isready` `/etc/shadow` read fire alerts for unlisted containers. | Drop non-overlapping `/etc/falco/rules.d/30-vi-lists.yaml` + `40-vi-rules.yaml` (`override: condition: append`); invoke `/usr/lib/postgresql/18/bin/pg_isready` directly in `vi-postgres` healthcheck; verify with `sudo falco --dry-run`. |
| **5. `check_host.sh` Check 14 (No Host Chrome)** | TechRadar's `check_host.sh` fails if `chromium*` or `google-chrome*` is installed via host `apt`. | Run Headless Chromium (`HyperFrames` + `Archify`) **strictly inside Docker `vi-renderer`** (`network_mode: none`, `shm_size: 1g`, `read_only: true`, `--no-sandbox` under Ubuntu 26.04 `apparmor_restrict_unprivileged_userns=1`). Never install browsers on the Ubuntu host. |
| **6. AIDE, Backups & Integrity Timers** | AIDE (`03:15 IST`) hashes `/etc` and `/etc/systemd/system`; TechRadar backup runs `02:30 IST`. | Schedule `vi-backup.timer` at `05:05 IST`, `vi-integrity.timer` at `:05/10` offset, and always re-init AIDE DB after installing `vi` host units/rules. |

---

## 7. Security Controls Catalogue (`VSEC-01`–`VSEC-40`)

| Control ID | TechRadar Parity | Requirement & Verification Gate |
|---|---|---|
| `VSEC-01` | `SEC-01` | Zero inbound exposure: UFW deny-in, zero LAN ports, **Tailscale Funnel permanently OFF** (`check_host.sh`, Mac `nmap`). |
| `VSEC-02` | `SEC-02` | Every published port binds strictly to `127.0.0.1:<18000-18999>:<port>` (`test_compose_policy.py`). |
| `VSEC-05` | `SEC-05` | Dedicated `vi-squid` (`10.250.20.2`) with per-client source-IP ACLs & HTTPS `:443` `dstdomain` allowlists (`make test-egress`). |
| `VSEC-06` | `SEC-06` | `vi-intake-parser`, `vi-clamav`, and `vi-renderer` run with `network_mode: none`, `read_only: true`, hard timeouts (`make simulate-intake`). |
| `VSEC-07` | `SEC-07` | Container baseline: non-root `1000:1000`, `cap_drop: ALL`, `no-new-privileges:true`, `read_only: true`, `tmpfs`, resource/PID limits (`test_compose_policy.py`). |
| `VSEC-08` | `SEC-08`, `SEC-55` | All Docker images, `FROM` lines, models, and GitHub Actions pinned by immutable `@sha256:` / 40-char commit SHA (`test_image_digests.py`). |
| `VSEC-10` | `SEC-10` | Secrets live exclusively in `secrets/` (`0600`, `1000:1000`), mounted as Docker secrets; never committed, printed, or read by agents (`gitleaks`, `auditd`). |
| `VSEC-12` | `SEC-12`, `SEC-16` | Separate Postgres roles (`vi_migrator`, `vi_app`, `vi_publisher`, `vi_bot`, `vi_ro`); least-privilege table grants (`make test-db`). |
| `VSEC-14` | `SEC-14` | Encrypted Restic backups (`05:05 IST`) + automated monthly restore drill (`infra/backup/restore_test.sh`). |
| `VSEC-16` | `SEC-16`, `SEC-22` | CaMeL Dual-LLM isolation: Reader has zero tools; Writer is deterministic code (`lint-imports` contracts). |
| `VSEC-19` | `SEC-23` | Approved local model formats only (GGUF / safetensors / ONNX), `trust_remote_code=False`, `HF_HUB_OFFLINE=1`, SHA-256 manifest, zero `.ckpt`/`.pkl`/`.pt` (`check_model_files.py`). |
| `VSEC-21` | `SEC-25` | DNS-pinned SSRF guard in `vi-fetcher` & `vi-media-fetch` blocking RFC1918/Tailscale/metadata IPs and unapproved redirects (`tests/security/test_ssrf.py`). |
| `VSEC-22` | `SEC-26` | Owner-only Telegram bot (`VI_TELEGRAM_OWNER_CHAT_ID`); zero reply to non-owners. |
| `VSEC-24` | `SEC-27`–`29`, `SEC-51`, `SEC-54` | `vi-web` verifies `Tailscale-User-Login`, `Host` allowlist (`400`), CSRF `Origin` (`403`), fresh CSP nonces, `SameSite=Strict`, and `X-Service-Token` for Mac API. |
| `VSEC-28` | `SEC-35` | `VI_ALLOW_CLOUD_AI=false` by default; `vi-cloud-ai` profile off and `allow_cloud_ai.txt` empty until explicitly enabled. |
| `VSEC-30` | `SEC-52`, `SEC-53` | Dependency & skill/MCP supply-chain gate (`infra/policy/approved_deps.yaml`, `check_deps.py`, `check_skills.py`, `pnpm` 24h release delay & `ignore-scripts=true`). |
| `VSEC-32` | `SEC-33` | CI & local scanners: Ruff, Semgrep custom rules, Gitleaks, OSV-Scanner, Trivy (`0` HIGH/CRITICAL), Hadolint, ShellCheck (`make security`). |
| `VSEC-34` | `SEC-58` | Exec-form healthchecks only + Falco drop-ins (`30-vi-lists.yaml`, `40-vi-rules.yaml`) + `vi-integrity.timer` + `vi-alerter.service`. |
| `VSEC-35` | `SEC-56` | Single-use owner confirmation tickets (`confirmation_tickets`) required before any YouTube/Instagram publish or destructive action. |
| `VSEC-36` | `SEC-57` | One-door Intake Gateway for ALL external text, feeds, archival media, and Mac uploads (fail-closed ClamAV + YARA + Prompt Guard 2). |
| `VSEC-38` | *(New for V&I)* | **Publisher Outbox Tamper Seal:** `vi-publisher` re-hashes the approved MP4 on read-only mount and aborts with a CRITICAL alert if SHA-256 differs from the signed confirmation ticket. |
| `VSEC-39` | *(New for V&I)* | **Commercial License & Content ID Gate:** Hard-blocks render/publish for any non-commercial model weight (`CC-BY-NC`), ShareAlike (`CC BY-SA`) media, or unverified audio track. |
| `VSEC-40` | `SEC-64` | **GPU Coexistence Guard:** Hard blackout `01:00–05:00` & `06:20–06:45 IST`, direct NVML pre-flight check, `/run/gpu-arbiter/gpu.lock` `flock`, and `/etc/hostsec/approved-gpu-containers.json` registration. |
