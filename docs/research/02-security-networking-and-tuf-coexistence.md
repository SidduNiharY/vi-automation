# Security Architecture, Networking & TUF (`jarvis`) Coexistence with TechRadarBrain

> **Track:** 2 — Security Architecture, Networking & Host Coexistence  
> **Workspace:** `/Users/siddumanju/Desktop/Resume Projects/V&I automation`  
> **Target Server:** `jarvis` — ASUS TUF A15 (Ubuntu 26.04.1 LTS, 16 GB RAM, NVIDIA RTX 3060 6 GB VRAM)  
> **Companion Client:** MacBook Air M4 (16 GB RAM — Antigravity, Nano Banana, Canva MCP, HyperFrames Studio Preview)  
> **Verification Standard:** Grounded directly in TechRadarBrain's live repository files (`/Users/siddumanju/Desktop/Resume Projects/TechRadarBrain/`) and official Docker, NVIDIA Container Toolkit, Tailscale, Falco, Squid, YouTube Data API v3, Instagram Graph API, and Cloudflare R2 documentation.

---

## Executive Summary

1. **Zero-Conflict Coexistence Is Achievable Without Modifying TechRadarBrain Core Code — Except One Host Watcher Trap:**  
   Auditing TechRadarBrain's actual host implementation uncovered **five concrete tripwires** that would fire false alarms or break `make gate-1` if `vi-automation` were deployed naively alongside `techradar`:
   - **`SEC-64` Resource Watcher (`src/techradar/hostsec/resources.py`):** Runs every 60 seconds via `techradar-resources.timer`, runs `nvidia-smi --query-compute-apps`, and emits **`CRITICAL unknown GPU process`** (waking Telegram even in quiet hours) for any GPU compute PID outside `GPU_SERVICES = {"ollama", "voice-worker", "voice-live", "evals"}`, plus **`WARNING GPU busy with no job`** if GPU utilization stays ≥ 80% for 15 consecutive minutes.
   - **Falco `Fileless execution via memfd_create` (`infra/falco/techradar_rules.yaml:237-247`):** NVIDIA's `nvidia-cdi-hook` executes `memfd:runc_cloned:ldconfig` whenever any GPU container starts; TechRadarBrain only exempted `techradar-{ollama,voice-worker,gpu-stats,voice-live}`. Any `vi-*` GPU container will fire Falco alerts unless exempted via drop-in `/etc/falco/rules.d/40-vi-rules.yaml`.
   - **Falco `Read sensitive file untrusted` (`infra/falco/techradar_rules.yaml:224-235`):** Debian's `/usr/bin/pg_isready` Perl wrapper reads `/etc/shadow` on every healthcheck. Calling `/usr/lib/postgresql/18/bin/pg_isready` directly (or adding a narrow `40-vi-rules.yaml` override) prevents alerts every 5 seconds.
   - **`infra/host/check_host.sh` Checks 2 & 14:** Fails TechRadarBrain's host gate if *any* TCP listener binds outside `127.0.0.0/8`, `::1`, `100.64.0.0/10`, or `fd7a:115c:a1e0::/48`, or if `chromium*`/`google-chrome*` is installed via `apt` on the host. Chromium **must** stay strictly inside Docker, and every published port **must** bind to `127.0.0.1`.
   - **AIDE Nightly Watch (`infra/host/aide/techradar.conf` at `03:15 IST`):** Monitors all of `/etc` and `/etc/systemd/system`. Installing `vi-*` systemd units, Falco rules, or auditd rules requires re-initializing the AIDE DB immediately afterward.

2. **Clean Disjoint Resource Partition:**
   - **Compose Project:** `name: vi` (containers `vi-<service>-1`, isolated from `techradar-<service>-1`; note `techradar-alerter`'s `from_falco()` only auto-contains `^techradar-` containers, so TechRadar containment can never accidentally kill a `vi-*` container).
   - **Loopback Ports:** Dedicated **`127.0.0.1:18000–18999`** block (`18300` `vi-web` Studio/Review BFF, `18301` optional `vi-preview`, `18432` dev-only Postgres), 100% disjoint from TechRadarBrain's `3000`, `3001`, `7860`, `8384`, `11434`, `11435`, and `55432`.
   - **Tailscale Serve Port:** **`tailscale serve --bg --https=8443 http://127.0.0.1:18300`** (private tailnet HTTPS with Let's Encrypt cert + `Tailscale-User-Login` headers), leaving `:443` (`/`, `/voice`) untouched for TechRadarBrain.
   - **Docker Egress Subnet:** **`10.250.20.0/24`** (disjoint from TechRadarBrain's `10.250.10.0/24`) with a **dedicated `vi-squid` container** (avoiding TechRadar's 200 MB/hr egress cap, static `client_map_from_compose`, and cross-project allowlist bloat).
   - **Disjoint Schedule:** Hard blackout during TechRadarBrain's **`01:00–05:00 IST`** night window (`gemma4:12b-it-qat`, backup, AIDE, Lynis) and **`06:20–06:45 IST`** heartbeat/briefing; primary `vi-automation` batch render window **`05:15–06:15 IST`** plus NVML+`flock`-gated daytime/evening idle slots.

3. **Instagram Reels Upload Verdict:**
   - **Primary Recommended Path — Path A (Facebook Login for Business Resumable Upload via `rupload.facebook.com/ig-api-upload/{version}/{id}`):** Streams binary MP4s up to 1 GB directly from the isolated `vi-publisher` container outbound through `vi-squid` using `thumb_offset` for cover frames. Requires **zero public cloud bucket**, **zero inbound exposure**, and **USD 0** storage cost. Requires an Instagram **Business** account linked to a Facebook Page (`instagram_basic`, `instagram_content_publish`, `pages_show_list`).
   - **Fallback / Custom-Cover Path — Path B (`graph.instagram.com` + Cloudflare R2 Ephemeral Signed URL):** Use if avoiding a Facebook Page link or uploading custom Canva `cover_url` images. Uses R2's free tier (10 GB/mo, 1M Class A ops, USD 0 egress), 15-minute AWS SigV4 presigned `GetObject` URLs, immediate `DeleteObject` upon `status_code=FINISHED`, and a 1-day lifecycle expiration rule as a safety net.
   - **Tailscale Funnel — HARD REJECT:** Exposes local TUF ports directly to the public internet without authentication, violating `SEC-01` and TechRadarBrain's host security invariant. **Must never be enabled.**

---

## 1. Multi-Project Coexistence on ASUS TUF A15 (`jarvis`)

### 1.1 Verified Host Baseline (`jarvis`)

Audited directly from `TechRadarBrain/TODO_TUF_AND_MAC.md`, `TechRadarBrain/infra/host/RUNBOOK.md`, and `TechRadarBrain/infra/host/check_host.sh`:

| Component | Verified Live State on `jarvis` | Coexistence Implication for `vi-automation` |
|---|---|---|
| **Hardware** | ASUS TUF A15, 16 GB RAM, RTX 3060 (6 GB VRAM), `BAT1` capped at 80% | Strict RAM budgeting (total active working set across both stacks must stay < 13.5 GB) and strict single-tenant GPU arbitration (6 GB VRAM cannot hold Ollama 4B/12B + ComfyUI/Whisper simultaneously). |
| **OS & Kernel** | Ubuntu 26.04.1 LTS (`resolute`), dual-boot with Windows, LUKS skipped (accepted risk), `Asia/Kolkata` timezone | Ubuntu 24.04+/26.04 enforces `kernel.apparmor_restrict_unprivileged_userns = 1`, which directly affects Chromium's internal sandbox in Docker (Section 3.1). |
| **Docker Runtime** | Docker Engine `29.9.3`, Compose `v5.7.1`, Buildx `0.38.1`; `/etc/docker/daemon.json` sets `json-file` (`10m × 3`), `live-restore: true`, **`no-new-privileges: true`**, NVIDIA runtime | `no-new-privileges: true` is enforced globally by Docker daemon — all `vi-*` containers must work cleanly without SUID escalation (including Chromium and FFmpeg NVENC). |
| **GPU Stack** | NVIDIA driver `595.99.02`, CUDA `13.2`, NVIDIA Container Toolkit `1.20.2` (CDI hooks) | Supports `deploy.resources.reservations.devices` with `capabilities: [compute, video, utility]`; triggers `nvidia-cdi-hook` `memfd:runc_cloned:ldconfig` on container start (must be allowlisted in Falco). |
| **Firewall & Network** | `ufw` default deny incoming / allow outgoing; OpenSSH disabled; Tailscale SSH active; Tailscale Funnel OFF; `check_host.sh` check 2 allows TCP listeners **only** on `127.0.0.0/8`, `::1`, `100.64.0.0/10`, `fd7a:115c:a1e0::/48` | Zero `0.0.0.0` or LAN bindings allowed anywhere in `vi-automation`. Every host-published port MUST start with `127.0.0.1:`. |
| **Host User & Boot** | User `igniter_sid` (UID `1000`, sole member of `docker` group); `multi-user.target` (text-mode boot); no desktop browser packages installed (`check_host.sh` check 14) | All `vi-*` bind mounts must be pre-created owned by `1000:1000`. Headless Chromium MUST live only inside the `vi-renderer` container image, never installed via host `apt`. |
| **Host Security Daemons** | Falco `0.45.2` (`falco-modern-bpf`, held), `auditd 1:4.1.2`, `aide 0.19.2`, `lynis 3.1.6`, `restic 0.18.1`, `age 1.2.1`, `techradar-alerter` | `vi-automation` inherits host-level Falco, auditd, AIDE, and Lynis protection automatically — and must add its own drop-in rules without clobbering TechRadar's files. |

---

### 1.2 Complete Port, Network, Volume & Container Namespace Map

Every port, subnet, and volume used by TechRadarBrain (`compose.yaml`, `compose.dev.yaml`, `05_Architecture.md`, `RUNBOOK.md`) alongside the clean, non-colliding allocation for `vi-automation`:

#### A. Host / Loopback / Tailnet Port Allocation Matrix

| Bind Address & Port | Owner Project | Service / Process | Protocol & Exposure | Notes |
|---|---|---|---|---|
| `127.0.0.1:3000` | `techradar` | `techradar-web` (Next.js BFF) | HTTP behind Tailscale Serve `:443/` | `edge` bridge (`enable_ip_masquerade: false`) |
| `127.0.0.1:3001` | `techradar-langfuse` | Langfuse Web (on-demand) | HTTP loopback only | `obs_edge` bridge (`enable_ip_masquerade: false`) |
| `127.0.0.1:7860` | `techradar` | `techradar-voice-live` (Pipecat) | HTTP signalling behind Tailscale Serve `:443/voice` | Sole `network_mode: host` exception |
| `127.0.0.1:8384` | Host (`igniter_sid`) | `syncthing` Web GUI | HTTP loopback only | Shared host Syncthing daemon (separate folders) |
| `127.0.0.1:11434` | `techradar` (reserved) | `techradar-ollama` (Phase 9 plan) | Reserved | Replaced in prod compose by `ollama-guard` on `11435` |
| `127.0.0.1:11435` | `techradar` | `techradar-ollama-guard` | HTTP loopback only (`Host` checked) | `edge_llm` bridge (`enable_ip_masquerade: false`) |
| `127.0.0.1:55432` | `techradar` (dev only) | `techradar-postgres` (`compose.dev.yaml`) | TCP loopback (dev/test only) | Zero published ports in prod `compose.yaml` |
| `tailscale0:22` | Host | Tailscale SSH | SSH (Mac → `jarvis` ACL only) | OpenSSH `sshd` disabled |
| `tailscale0:443` | `techradar` | Tailscale Serve HTTPS | `/` → `:3000`, `/voice` → `:7860` | Private tailnet only (Funnel OFF) |
| `tailscale0:22000` | Host (`igniter_sid`) | Syncthing sync protocol | TCP on `tailscale0` only | Global/local discovery & relays OFF |
| `tailscale0:40000-40100` | `techradar` | `techradar-voice-live` WebRTC | UDP on `tailscale0` only | `ufw` scoped strictly to `tailscale0` |
| **`127.0.0.1:18300`** | **`vi` (NEW)** | **`vi-web` (Review & Studio BFF)** | **HTTP behind Tailscale Serve `:8443/`** | **`vi_edge` bridge (`enable_ip_masquerade: false`)** |
| **`127.0.0.1:18301`** | **`vi` (NEW, profile `preview`)** | **`vi-preview` (HyperFrames Studio)** | **HTTP behind Tailscale Serve `:8443/studio` or SSH tunnel** | **On-demand only; `vi_edge` bridge** |
| **`127.0.0.1:18432`** | **`vi` (NEW, dev only)** | **`vi-postgres` (`compose.dev.yaml`)** | **TCP loopback (dev/test only)** | **Zero published ports in prod `compose.yaml`** |
| **`tailscale0:8443`** | **`vi` (NEW)** | **Tailscale Serve HTTPS** | **`https://jarvis.<tailnet>.ts.net:8443` → `127.0.0.1:18300`** | **Private tailnet only (`Tailscale-User-Login` header); Funnel OFF** |

> **Internal-only `vi-*` service ports (zero host bindings):** `vi-postgres:5432`, `vi-squid:3128`, `vi-api:8000`, `vi-voice:3900` (if REST), `vi-comfyui:8188` (profile `local-gen`). Because every `vi` network is separate from `techradar`, internal container ports never collide.

#### B. Disjoint Docker Compose Project, Networks & IPAM Subnets

| Project | Compose `name:` | Container Prefix | Egress Internal Subnet (Fixed IPs) | Internal / No-Egress Networks |
|---|---|---|---|---|
| **TechRadarBrain** | `techradar` | `techradar-<svc>-1` | `10.250.10.0/24` (`.2` squid, `.10` bot, `.11` fetcher, `.12` clamav-update, `.13` searxng, `.14` changedetection, `.20` egress-probe; auto pool `.128/25`) | `db`, `llm`, `tools`, `web_internal`, `edge` (no masquerade), `edge_llm` (no masquerade), `egress_out` |
| **`vi-automation`** | **`vi`** | **`vi-<svc>-1`** | **`10.250.20.0/24`** (`.2` `vi-squid`, `.10` `vi-bot`, `.11` `vi-fetcher`, `.12` `vi-media-fetch`, `.13` `vi-publisher`, `.14` `vi-cloud-ai` [profile `cloud-ai`], `.20` `vi-egress-probe`; auto pool `.128/25`) | `vi_db` (internal), `vi_core` (internal), `vi_web_internal` (internal), `vi_edge` (`enable_ip_masquerade: false`), `vi_egress_out` (`internal: false`) |

*Why explicit static IPs on `10.250.20.0/24` matter:* Just like TechRadarBrain (`compose.yaml:1029-1039`, `alerter.py:259-277`), static IPs enable **two** critical controls:
1. **Per-service Squid source-IP ACLs** (`acl src_publisher src 10.250.20.13`, `acl src_fetcher src 10.250.20.11`, etc.) so `vi-fetcher` can **never** call YouTube/Instagram upload endpoints and `vi-publisher` can **never** scrape story/RSS sites.
2. **Instant attribution in `vi-alerter`** from `compose.yaml` without runtime `docker inspect` calls (surviving short-lived one-off containers).

#### C. Separate PostgreSQL 18 + pgvector Instance vs. Shared Cluster

| Dimension | Option 1: Dedicated `vi-postgres` Container (Recommended) | Option 2: Shared `techradar-postgres` Cluster (Second DB) |
|---|---|---|
| **Blast Radius & `SEC-12` Isolation** | **Strict:** Completely separate Postgres process, `vi_pgdata` volume, `vi_db` internal Docker network, `pgaudit` stream, and superuser credentials. A compromise or misbehaving migration in `vi` cannot touch TechRadarBrain's notes, flashcards, or `tr_auditor`. | **Coupled:** Requires attaching `vi-*` containers directly to `techradar_db` network — breaking network isolation and tripping TechRadarBrain's `test_compose_policy.py` & Falco peer assumptions. |
| **TechRadar Alerter Compatibility** | **Zero conflict:** `techradar-alerter` tails `docker compose logs postgres` in `TechRadarBrain` and raises `CRITICAL unauthorized role change` on any `AUDIT: SESSION,ROLE` event outside `TechRadarBrain/data/run/migrating`. Running `vi` migrations on `techradar-postgres` would fire CRITICAL alerts on every `vi` migration! | **Breaks `techradar-alerter`:** Every `vi` Alembic migration creating roles or DDL triggers `from_postgres()` alerts unless TechRadar's alerter is patched. |
| **Backup & Restore Independence** | Independent `pg_dump` + Restic policy (`vi-backup.timer` at `05:05 IST`). Restoring `vi` never risks rolling back TechRadarBrain. | Coupled restore boundary; requires modifying TechRadarBrain's `infra/backup/backup.sh`. |
| **RAM Footprint on 16 GB TUF** | **~180–300 MiB idle** when tuned (`shared_buffers=128MB`, `work_mem=4MB`, `max_connections=35`, `mem_limit: 1g`). | ~50 MiB marginal overhead. |
| **Verdict** | **Use dedicated `vi-postgres` (`pgvector:0.8.7-pg18` + `pgaudit`)** with tuned memory settings. The ~220 MiB RAM cost is trivial compared to the complete elimination of cross-project blast radius and alerter conflicts. | Reject for production coexistence. |

#### D. 16 GB RAM & 6 GB VRAM Coexistence Budget on `jarvis`

| Workload / Service Group | Steady-State RAM | Peak RAM | Peak VRAM | When Active |
|---|---|---|---|---|
| Ubuntu OS + Falco + auditd + Syncthing + Tailscale + Docker | ~1.3 GB | ~1.8 GB | 0 GB | Always on |
| TechRadarBrain always-on (`postgres`, `squid`, `bot`, `fetcher`, `parser`, `clamav`, `worker`, `worker-bulk`, `api`, `web`) | ~3.2 GB | ~5.0 GB | 0 GB (idle) | Always on |
| TechRadarBrain GPU inference (`ollama` `qwen3.5:4b` daytime / `gemma4:12b-it-qat` 01:00–05:00 / `voice-live`) | 0.5 GB (idle) | ~4.5 GB (12B offload) | 3.8–5.8 GB | News 2h burst, 01:00–05:00 night, on-demand Jarvis |
| **`vi-automation` always-on (`vi-postgres`, `vi-squid`, `vi-bot`, `vi-worker`, `vi-api`, `vi-web`, `vi-publisher`)** | **~1.4 GB** | **~2.2 GB** | **0 GB** | Always on |
| **`vi-automation` batch render (`vi-renderer` Chromium + FFmpeg, ephemeral / on-demand)** | **0 GB (idle)** | **~3.5 GB** | **0 GB (CPU) or ~0.6 GB (NVENC)** | `05:15–06:15 IST` & gated idle slots |
| **`vi-automation` optional local AI (`vi-voice` Kokoro/Parakeet or `vi-comfyui` profile)** | **0 GB (idle)** | **~3.0 GB** | **0 GB (CPU ONNX) or ~4.8 GB (ComfyUI)** | Gated strictly by NVML + `flock` (never concurrent with Ollama!) |
| **Combined Concurrent Peak (with blackout & serialization)** | **~6.4 GB** | **~12.5 GB (< 16 GB)** | **≤ 5.8 GB (< 6 GB)** | **Safe headroom; zero OOM / VRAM thrash** |

> **Key architectural takeaway:** Run `vi-renderer` (HyperFrames + Archify) and `vi-comfyui` as **single-job workers (`--concurrency=1`)** or **ephemeral containers** so Chromium's ~2–3 GB working set is returned to the OS immediately after each render finishes.

---

### 1.3 GPU Scheduling & `SEC-64` Resource Watcher Coexistence

#### How TechRadarBrain Uses the RTX 3060 (6 GB VRAM)

Verified directly from `TechRadarBrain/05_Architecture.md`, `src/techradar/settings.py`, `src/techradar/night/window.py`, `src/techradar/ops/gpu.py`, and `src/techradar/hostsec/resources.py`:

1. **Night Window (`01:00–05:00 IST`, `settings.py:107-108`):** `night_only` decorator calls `free_gpu()` (unloads all Ollama models via `POST /api/generate {"keep_alive": 0}`), then loads `gemma4:12b-it-qat` (~7.2 GB split across 6 GB VRAM + RAM) for library chapter summaries, deep dives, and weekly pattern review.
2. **Host Maintenance Inside Night Window:** `techradar-backup.timer` (`02:30`), `techradar-aide.timer` (`03:15`), `techradar-lynis.timer` (`04:00` monthly).
3. **Morning Peak (`06:25–06:45 IST`):** `techradar-heartbeat.timer` (`06:25`) and morning briefing (`06:30`, `qwen3.5:4b`).
4. **Periodic Day Bursts (every 2 hours):** News ingest (`fetcher` → `parser` → `worker` using `qwen3.5:4b`, ~3–5 min per cycle).
5. **Interactive Priority (`voice-live` + `gpu_lease` table):** Live Jarvis sessions acquire a DB `gpu_lease` so TechRadar's `llm`, `night`, and `voice` queues wait; `qwen3.5:4b` + Whisper + Kokoro use the RTX 3060 interactively.
6. **`SEC-64` Host Resource Watcher (`src/techradar/hostsec/resources.py`, runs every 60s via `techradar-resources.timer`):**
   - Queries `nvidia-smi --query-compute-apps=pid,process_name,used_memory --format=csv,noheader,nounits`.
   - Maps each PID's `/proc/<pid>/cgroup` container ID against `GPU_SERVICES = {"ollama", "voice-worker", "voice-live", "evals"}`.
   - Emits **`CRITICAL unknown GPU process: <name>`** for any unrecognized GPU compute PID → `techradar-alerter` sends an immediate Telegram CRITICAL alert (bypassing quiet hours!).
   - Tracks 15-minute rolling `nvidia-smi --query-gpu=utilization.gpu`; if all 15 samples are `≥ 80%`, emits **`WARNING GPU busy with no job`**.
   - *(Code-level observation in current TechRadarBrain: `resources.py:194` currently passes `{}` to `service_of_pid()` and `[]` to `check_gpu_busy()`, meaning even TechRadar's own GPU processes will need that container-map wiring completed when TechRadar enables live GPU monitoring; importantly, `from_journal()` sets `service=None, container=None` for `techradar-resources`, so `techradar-alerter` alerts on resource anomalies without auto-stopping containers.)*

#### Comparison of All Five GPU Coordination Strategies

| Strategy | Edits TechRadar Core Code? | Prevents VRAM OOM? | Prevents `SEC-64` False Alerts? | Latency / Throughput | Verdict |
|---|---|---|---|---|---|
| **1. Disjoint Time-Window Scheduling** (`vi` blackout `01:00–05:00` & `06:20–06:45 IST`; primary batch `05:15–06:15 IST` + idle daytime/evening) | **No** | Partial (still collides with daytime Jarvis / 2h news bursts) | No (by itself) | High batch predictability | **Mandatory baseline layer** (always enable). |
| **2. Direct NVML Pre-Flight Guard in `vi-worker`** (read-only `nvidia-ml-py` check: require `mem_used < 1500 MiB`, `util_pct < 15%`, and `0` foreign compute PIDs for 30s before starting; abort/yield if Jarvis starts) | **No** | **Yes** (detects Ollama `qwen3.5:4b`, `gemma4:12b`, and `voice-live` instantly via live VRAM + compute PIDs without touching `techradar_tools` network!) | No (by itself) | Zero cross-project network coupling | **Mandatory layer #2.** Prefer direct read-only NVML over calling `techradar-gpu-stats:9400` so `vi` NEVER joins `techradar_tools`. |
| **3. Host-Level Advisory `flock` Lease (`/run/gpu-arbiter/gpu.lock`)** (bind-mounted directory with lockfile + JSON sidecar `{project, service, pid, acquired_at, expires_at}`) | **No** for `vi` internal serialization (optional 5-line hook if TechRadar adopts later) | **Yes** (strictly serializes `vi-encoder`, `vi-voice`, `vi-comfyui`; eliminates intra-`vi` races) | Can serve as clean signal file for Resource Watcher | Atomic kernel-enforced lock; auto-releases if container crashes! | **Mandatory layer #3** for all `vi` GPU workers. |
| **4. `OLLAMA_KEEP_ALIVE` Eviction Strategy** (Wait for Ollama's default 5-min idle unload vs. active `POST /api/generate keep_alive=0`) | **No** (passive wait) | **Yes** (passive wait respects active Jarvis sessions instead of rudely evicting Jarvis's loaded `qwen3.5:4b` mid-conversation!) | N/A | Max 5 min wait after a TechRadar burst | **Use passive idle-wait**, NOT active eviction. Never attach `vi` to `techradar_llm` or `127.0.0.1:11435` just to evict Ollama — that violates project isolation and breaks Jarvis responsiveness. |
| **5. CPU-First Execution on TUF + Selective Opt-In GPU Profile** (HyperFrames Chromium + Archify + Kokoro ONNX CPU + Parakeet CPU + FFmpeg `libx264` CRF 18 on CPU; NVENC/ComfyUI strictly opt-in) | **No** | **100% immune** (uses **0 MiB VRAM**!) | **100% immune** (zero compute PIDs in `nvidia-smi --query-compute-apps`, zero `utilization.gpu` spikes!) | 60s 1080p Short encodes in ~25–45s on TUF Ryzen CPU (`libx264 -preset medium`) vs ~8s NVENC | **Recommended Default for Phase 1–2!** Switch to NVENC/ComfyUI GPU profile only after adding the 1-file `SEC-64` host allowlist + Falco `40-vi-rules.yaml`. |

> **NVENC vs. CUDA SM Subtlety (Verified via NVIDIA Documentation):** Pure FFmpeg `-c:v h264_nvenc` without CUDA filters (`scale_cuda` / `hwupload_cuda`) uses the dedicated NVENC ASIC block, keeping `utilization.gpu` (SM utilization) low while `utilization.encoder` spikes — **however**, FFmpeg NVENC **still allocates a CUDA context and registers a PID in `nvidia-smi --query-compute-apps`** (typically ~150–400 MiB VRAM). Therefore, **even pure NVENC will trigger `resources.py`'s `CRITICAL unknown GPU process: ffmpeg`** unless registered!

#### Clean Host Registration for `vi-*` GPU Services (Without Breaking TechRadarBrain)

1. **Falco (`SEC-58`) — Zero Edit to TechRadarBrain:** Drop `/etc/falco/rules.d/30-vi-lists.yaml` and `/etc/falco/rules.d/40-vi-rules.yaml` alongside TechRadar's `10-techradar-lists.yaml` and `20-techradar-rules.yaml` (Falco loads `rules.d/` in lexicographical order and merges `override: condition: append` cleanly). Exempt `vi-encoder`, `vi-voice`, and `vi-comfyui` narrowly for `proc.pexepath = /usr/bin/nvidia-cdi-hook` + `proc.exepath = "memfd:runc_cloned:ldconfig"`.
2. **Resource Watcher (`SEC-64`) — Two Clean Paths:**
   - **Zero-edit path (Phase 1 default):** Keep `vi-renderer`, `vi-voice` (Kokoro/Parakeet ONNX), and FFmpeg (`libx264`) **CPU-only** on TUF → zero `nvidia-smi` compute PIDs → zero `resources.py` alerts, zero edits to TechRadarBrain.
   - **GPU-enabled path (when turning on NVENC or ComfyUI):** Extend TechRadarBrain's `resources.py` with a single optional host config file `/etc/hostsec/approved-gpu-containers.json` (read-only JSON listing `["techradar-ollama", "techradar-voice-worker", "techradar-voice-live", "techradar-evals", "vi-encoder", "vi-voice", "vi-comfyui"]`) plus populating the container ID map from `docker ps --no-trunc --format "{{.ID}} {{.Names}}"`. This keeps both projects' GPU workloads under **one unified host security watcher** so a rogue crypto-miner still fires `CRITICAL unknown GPU process` while legitimate `vi-*` jobs stay silent.
3. **AIDE (`SEC-60`) — Re-baseline After Host Unit Install:** Any change under `/etc/falco/rules.d/`, `/etc/audit/rules.d/`, `/etc/systemd/system/vi-*.{service,timer}`, or `/etc/hostsec/` must be followed by:
   ```bash
   sudo aide --init --config /etc/aide/techradar.conf
   sudo mv /var/lib/aide/techradar.db.new /var/lib/aide/techradar.db
   ```

#### Unified 24-Hour `jarvis` Schedule Map (`Asia/Kolkata`)

```text
00:00 ── 01:00 │ vi-automation idle render slot (NVML+flock gated)
01:00 ── 05:00 │ [HARD BLACKOUT for vi GPU/heavy RAM]
               │   • TechRadar night window (gemma4:12b-it-qat, bulk book summaries)
               │   • 02:30 techradar-backup.timer | 03:15 techradar-aide.timer | 04:00 (1st) lynis
05:05 ── 05:15 │ vi-backup.timer (nightly vi pg_dump; Sunday encrypted Restic snapshot)
05:15 ── 06:15 │ [PRIMARY vi-automation RENDER WINDOW] HyperFrames + Archify + QA renders
06:20 ── 06:45 │ [SOFT BLACKOUT] 06:25 TechRadar heartbeat + 06:30 Morning Briefing
06:45 ── 00:00 │ Daytime/evening: vi story ingest + gated on-demand renders (yields immediately to
               │   Jarvis voice-live & TechRadar 2-hourly news bursts via NVML VRAM check)
```

---

## 2. Network & Trust-Zone Architecture (Z0–Z6) + Mac ↔ TUF Sync

### 2.1 Trust Zones (`Z0`–`Z6`)

Modeled directly on TechRadarBrain's 7-zone architecture (`05_Architecture.md §4`) with an additional **high-security Publisher isolation boundary** inside `Z3`/`Z1`:

| Zone | Services / Components | Strict Invariant |
|---|---|---|
| **Z0 Internet** | News/RSS sources, CC0 media APIs, Telegram, YouTube Data API v3, Instagram Graph API, optional Cloudflare R2, optional Tier 2 Cloud AI | Never trusted. Zero inbound connections ever reach `jarvis` (`SEC-01`). |
| **Z1 Edge (Egress-Only)** | `vi-squid`, `vi-bot`, `vi-fetcher`, `vi-media-fetch`, `vi-publisher`, optional `vi-cloud-ai` (profile `cloud-ai`) | Only services allowed to reach Z0 — **strictly via `vi-squid:3128`** with per-client source-IP ACLs. Private/RFC1918/Tailscale/metadata CIDRs blocked at Squid AND in app SSRF guard (`SEC-05`, `SEC-25`). |
| **Z2 Untrusted Content & Sandbox** | `vi-intake-parser` (`network_mode: none`), **`vi-renderer`** (Headless Chromium + HyperFrames + Archify + FFmpeg, **`network_mode: none`**) | Zero network interfaces except loopback (`lo`). Untrusted downloaded stories, images, fonts, audio, and generated HTML/GSAP bundles can **never** phone home, fetch external URLs, or touch secrets (`SEC-06`, `SEC-44`). |
| **Z3 Trusted Core** | `vi-postgres` (`pgvector` + `pgaudit`), `vi-migrate`, `vi-worker` (scripting, storyboard validation, QA rubric, queue orchestration), `vi-api` (internal-only), `vi-voice` (offline Kokoro/Parakeet), optional `vi-comfyui` | Never directly reaches the internet. Reads only intake-validated data; cannot hold YouTube/Meta OAuth tokens. |
| **Z3-Pub Isolated Outbox Boundary** | **`vi-publisher`** (`vi_db` + `vi_egress_internal` `.13`, read-only `data/approved-exports`) | Holds OAuth refresh tokens (`0600` secrets). Zero LLM/tool access, zero untrusted intake mounts, least-privilege DB role `vi_publisher`. Publishes **only** rows with a valid single-use owner confirmation ticket + matching SHA-256 artifact hash. |
| **Z4 Interfaces** | `vi-web` (Next.js Review/Studio BFF on `127.0.0.1:18300` via `vi_edge`), optional `vi-preview`, `vi-bot` replies | Strict CSP, `Host`/`Origin` validation (`SEC-51`), `SameSite=Strict` cookies (`SEC-54`), `Tailscale-User-Login` identity check (`SEC-27`), zero direct browser-to-API path. |
| **Z5 Owner Devices** | MacBook Air M4 (Antigravity, Nano Banana, Canva MCP, HyperFrames preview), Phone (Telegram approvals + mobile review) | Reach `jarvis` **exclusively** via Tailscale (Tailnet Lock enabled, passkey-protected IdP). |
| **Z6 Host Security** | Host Falco (`30-vi-lists.yaml`, `40-vi-rules.yaml`), `auditd` (`vi.rules`), AIDE, `vi-integrity.timer`, `vi-alerter` (or unified host alerter), Lynis | Runs outside Docker on bare-metal Ubuntu. A compromised `vi-*` container cannot silence or forge alerts. |

### 2.2 Network Topology Diagram

```text
                    ┌─────────────────── Z0 INTERNET (untrusted) ───────────────────┐
                    │ Story RSS/Docs · CC0 Media · Telegram · YouTube · Meta/IG     │
                    │ (Optional: Cloudflare R2 · Tier-2 Gemini/Cloud AI [OFF def.]) │
                    └───────────────────────────────▲───────────────────────────────┘
                                                    │ HTTPS CONNECT only (port 443)
                    ┌───────────────────────────────┴───────────────────────────────┐
                    │ vi_egress_out ──► vi-squid (10.250.20.2) ◄── vi_egress_internal (10.250.20.0/24, internal:true)
                    │   • .10 vi-bot         → api.telegram.org ONLY                │
                    │   • .11 vi-fetcher     → approved story/RSS domains ONLY      │
                    │   • .12 vi-media-fetch → approved CC0 media APIs/CDNs ONLY    │
                    │   • .13 vi-publisher   → oauth2/www.googleapis.com,           │
                    │                          graph/rupload.facebook.com (+R2 opt) │
                    │   • .14 vi-cloud-ai*   → generativelanguage.googleapis.com*   │
                    └───────┬──────────────────────────┬─────────────────────┬──────┘
                            │                          │                     │
     ┌──────────────────────▼── Z2 (network_mode: none) ─────────────────────│──────┐
     │ vi-intake-parser (magic bytes, ClamAV/YARA, re-encode, sanitize)      │      │
     │ vi-renderer      (Chromium + HyperFrames + Archify + FFmpeg, offline) │      │
     └──────────────────────┬────────────────────────────────────────────────│──────┘
                            │ atomic job/result files (data/clean, data/approved-exports)
     ┌──────────────────────▼─────────── Z3 Trusted Core ────────────────────▼──────┐
     │ vi_db (internal)  ── vi-postgres ── vi-worker · vi-api · vi-bot · vi-publisher (role: vi_publisher)
     │ vi_core (internal)── vi-worker · vi-voice (offline ONNX) · vi-comfyui*       │
     │ vi_web_internal   ── vi-api ◄── vi-web (BFF, X-Service-Token)                │
     │ vi_edge (no-NAT)  ── vi-web publishes 127.0.0.1:18300                        │
     └─────────────────────────────────────────▲────────────────────────────────────┘
                                               │ Tailscale Serve (--https=8443, Tailscale-User-Login)
                                               │ + Syncthing (tailscale0:22000, Send/Receive Only)
                                               │ + Tailscale SSH (tailscale0:22)
     ┌─────────────────────────────────────────┴────────────────────────────────────┐
     │ Z5: MacBook Air M4 (Antigravity, Nano Banana, Canva MCP, Review) & Phone     │
     └──────────────────────────────────────────────────────────────────────────────┘
       * = optional Compose profile, disabled by default
```

---

### 2.3 MacBook Air M4 ↔ TUF (`jarvis`) Sync & Control Plane — Comparison of All 4 Methods

The MacBook Air M4 runs interactive creative tooling (Antigravity, Nano Banana, Canva MCP for thumbnails, HyperFrames Studio preview) while `jarvis` runs 24/7 ingestion, rendering, archival, and OAuth-isolated publishing. Comparing all four connectivity mechanisms:

| Mechanism | Authentication & Trust Guarantee | Best Used For | Security Properties & Guardrails | Coexistence with TechRadarBrain |
|---|---|---|---|---|
| **1. Tailscale Serve (`--https=8443`) + `Tailscale-User-Login`** | WireGuard device identity (Tailnet Lock) + Tailscale-injected `Tailscale-User-Login` header verified by `vi-web` against `VI_OWNER_LOGIN` (`SEC-27`) | **Interactive Review Web UI & Studio Preview** (`https://jarvis.<tailnet>.ts.net:8443`): approve storyboards, inspect rendered 16:9 & 9:16 MP4s, inspect QA scores, click one-time Publish confirmation tickets | Valid Let's Encrypt TLS cert, zero self-signed cert warnings, zero public exposure (Funnel OFF). Enforce `Host` allowlist + `Origin` CSRF check (`SEC-51`, `SEC-54`). | **Zero conflict:** TechRadarBrain owns `:443` (`/` & `/voice`); `vi-automation` cleanly takes `:8443` on the same MagicDNS hostname (`tailscale serve --bg --https=8443 http://127.0.0.1:18300`). |
| **2. REST API over Tailscale Serve + `X-Service-Token`** | **Two independent factors:** Tailscale tailnet identity (`Tailscale-User-Login`) **AND** constant-time `X-Service-Token` (read from Mac Keychain / env, verified against `secrets/vi_mac_api_token` on TUF) | **Programmatic Mac → TUF Automation:** Antigravity / Mac CLI submitting research briefs, storyboard JSONs, Nano Banana RGBA PNGs, Canva-exported thumbnails, and polling render/QA status (`POST /api/v1/episodes`, `POST /api/v1/assets`) | All uploaded binaries land in `data/mac-uploads/` and still pass `vi-intake-parser` magic-byte/size/codec validation before rendering (`SEC-57`). **Cannot bypass human publish confirmation** (returns a `pending_action_id` that still requires explicit owner Web tap or Telegram confirmation!). | Routed through `vi-web` BFF on `:8443` (or `/api/mac/*` proxy to internal `vi-api:8000`), so `vi-api` still publishes **zero** host ports. |
| **3. Syncthing (One-Way Folders over `tailscale0:22000`)** | Mutual TLS device-ID pinning; bound exclusively to `tcp://<tailscale-ip>:22000`; global discovery, local discovery, relays, and UPnP all **OFF** (`SEC-43`) | **Large Binary Asset & Review Sync:**<br>• **Folder A (`vi-mac-assets`):** Mac **Send Only** → TUF **Receive Only** (`data/mac-inbox`) for bulky Canva exports, human voice recordings, custom B-roll clips.<br>• **Folder B (`vi-review-out`):** TUF **Send Only** (`data/review-out`) → Mac **Receive Only** for rendered draft MP4s so the owner can scrub 1080p60 masters natively on Mac without streaming lag. | Strictly asymmetric (Send-Only ↔ Receive-Only) so a compromised TUF container cannot overwrite Mac files, and Mac edits cannot corrupt TUF's canonical `data/approved-exports`. Add `.stignore` (`*.partial`, `.DS_Store`, `~*`, `secrets/`). | Reuses the **already-running** hardened host `syncthing` user service (`127.0.0.1:8384`, `tailscale0:22000`) with completely separate folder paths from TechRadarBrain's `data/vault` and `data/library-inbox`! |
| **4. Tailscale SSH (`tailscale0:22`)** | Tailscale ACL (`Mac → jarvis:22` only) + Tailnet Lock + passkey-backed IdP (`SEC-04`, `SEC-31`) | **Deployment & Operations Only:** `git pull`, `docker compose up -d --build`, `make gate-N`, AIDE re-init, log inspection. Optional ad-hoc port-forward (`ssh -L 18301:127.0.0.1:18301 jarvis`) for temporary HyperFrames preview. | Audited via `systemd-logind` / `auditd` alerts. Never used by automated scripts or coding agents unattended (`SEC-34`). | Already configured and verified on `jarvis` (`TODO_TUF_AND_MAC.md` A2). |

**Recommended Composite Pattern:** Use **all four in their narrow roles**:
- **Tailscale Serve `:8443`** for human browser review & publish approval;
- **REST over Tailscale Serve `:8443` + `X-Service-Token`** for Antigravity / Mac CLI control & metadata handoff;
- **Asymmetric Syncthing folders** for multi-hundred-MB media assets (Mac → TUF) and draft master MP4 previews (TUF → Mac);
- **Tailscale SSH** strictly for human git deploys & maintenance.

---

### 2.4 Squid Egress Architecture: Dedicated `vi-squid` vs. Shared TechRadar `squid`

| Criterion | Dedicated `vi-squid` (`10.250.20.2`) — **RECOMMENDED** | Sharing TechRadarBrain's `squid` (`10.250.10.2`) |
|---|---|---|
| **Blast Radius & `SEC-05` Allowlist Isolation** | **Strict:** TechRadarBrain's `allowlist.txt` stays minimal (government/exam/RSS/Telegram/ClamAV only). TechRadar's `fetcher` or `searxng` can **never** reach `generativelanguage.googleapis.com`, `www.googleapis.com`, `rupload.facebook.com`, or Cloudflare R2. | **Violates least privilege:** Adding Google/Meta/R2/CC0 media domains to TechRadar's allowlist immediately exposes them to all TechRadar egress containers (`fetcher`, `searxng`, `changedetection`). |
| **TechRadar Alerter & `SEC-64` Outbound-Bytes Compatibility** | **Zero conflict:** TechRadarBrain's `alerter.py:259` builds its IP→service map exclusively from `TechRadarBrain/compose.yaml`, and `resources.py:114` warns when any service exceeds **200 MB/hour** outbound! A single 250 MB YouTube 1080p60 upload through TechRadar's Squid would trigger false alarms AND show up as an unknown IP (`CRITICAL outbound attempt from 10.250.10.x`). | **Breaks TechRadar monitoring:** Forces modifying TechRadar's `compose.yaml`, `allowlist.txt`, `resources.py`, and `alerter.py`. |
| **Large Video Upload Tuning (`CONNECT` Tunnels)** | `vi-squid` sets `read_timeout 30 minutes` and per-client ACLs tailored for 100 MB–1 GB resumable video uploads without relaxing TechRadar's tighter timeouts. | Cannot tune timeouts or ACLs independently without risking regressions in TechRadar's `make test-egress`. |
| **Resource Cost** | ~40–80 MiB RAM (`mem_limit: 512m`, `cpus: "0.5"`, pinned `ubuntu/squid:6.6-24.04_beta@sha256:6a097f68...`). | 0 MiB extra. |
| **Verdict** | **Run a dedicated `vi-squid` container** on `vi_egress_internal` (`10.250.20.0/24`) + `vi_egress_out`. | **Reject.** |

#### Hardened `infra/squid/squid.conf` for `vi-squid` (Per-Client Source-IP ACLs + Large Upload Support)

```squid
http_port 3128
acl SSL_ports port 443
acl CONNECT method CONNECT

# Block RFC1918, loopback, link-local, cloud metadata, Tailscale CGNAT, IPv6 private/link-local (SEC-05)
acl blocked_dst dst 0.0.0.0/8 10.0.0.0/8 100.64.0.0/10 127.0.0.0/8 169.254.0.0/16 \
                    172.16.0.0/12 192.168.0.0/16 224.0.0.0/4 ::1 fc00::/7 fe80::/10

# Per-service source IP ACLs matching static IPs in compose.yaml (10.250.20.0/24)
acl src_bot         src 10.250.20.10
acl src_fetcher     src 10.250.20.11
acl src_media_fetch src 10.250.20.12
acl src_publisher   src 10.250.20.13
acl src_cloud_ai    src 10.250.20.14

# Per-role domain allowlists (mounted :ro)
acl dst_telegram    dstdomain "/etc/squid/allow_telegram.txt"
acl dst_stories     dstdomain "/etc/squid/allow_stories.txt"
acl dst_media       dstdomain "/etc/squid/allow_media.txt"
acl dst_publish     dstdomain "/etc/squid/allow_publish.txt"
acl dst_cloud_ai    dstdomain "/etc/squid/allow_cloud_ai.txt"

# Enforce deny-by-default & HTTPS CONNECT on port 443 only
http_access deny blocked_dst
http_access deny CONNECT !SSL_ports
http_access deny !SSL_ports

http_access allow CONNECT src_bot         dst_telegram
http_access allow CONNECT src_fetcher     dst_stories
http_access allow CONNECT src_media_fetch dst_media
http_access allow CONNECT src_publisher   dst_publish
http_access allow CONNECT src_cloud_ai    dst_cloud_ai
http_access deny all

# Video upload & security hygiene (Squid 6.6)
cache deny all
request_body_max_size 0 KB
read_timeout 30 minutes
via off
forwarded_for delete
pinger_enable off
access_log stdio:/var/log/squid/access.log squid
cache_log /var/log/squid/cache.log
umask 022
```

> **Security upgrade over flat allowlists:** Even if `vi-fetcher` is compromised by a malicious RSS feed, **Squid's source-IP ACL makes it impossible for `vi-fetcher` to reach `www.googleapis.com`, `rupload.facebook.com`, `api.telegram.org`, or `generativelanguage.googleapis.com`**!

#### Exact Egress Domain Matrix by Role & Tier

| Role / Container | Static IP | Allowlist File | Exact Domains Required (Primary-Source Verified) | Activation Condition |
|---|---|---|---|---|
| **Telegram Bot** (`vi-bot`) | `10.250.20.10` | `allow_telegram.txt` | `api.telegram.org` | Always on (owner chat ID gated, `SEC-26`) |
| **Story Fetching** (`vi-fetcher`) | `10.250.20.11` | `allow_stories.txt` | Owner-curated primary sources only (e.g., `.arxiv.org`, `.wikipedia.org`, `en.wikipedia.org`, `news.ycombinator.com`, `hacker-news.firebaseio.com`, official engineering blogs / gov/open-data RSS). **Never** file-sharing or arbitrary redirector domains. | Always on; every domain requires explicit review + app-level SSRF guard (`SEC-25`) |
| **Media / CC0 Assets** (`vi-media-fetch`) | `10.250.20.12` | `allow_media.txt` | **Openverse API:** `api.openverse.org`<br>**Wikimedia Commons:** `commons.wikimedia.org`, `upload.wikimedia.org`<br>**Freesound (CC0/CC-BY SFX):** `freesound.org`, `cdn.freesound.org`<br>**Pexels (optional):** `api.pexels.com`, `images.pexels.com`, `videos.pexels.com`<br>**Pixabay (optional):** `pixabay.com`, `cdn.pixabay.com` | Enabled per approved source; all downloaded files go straight to `data/raw-media` → no-network `vi-intake-parser` (`SEC-57`). Note: Openverse returns external asset URLs, so `vi-media-fetch` MUST re-check every resolved download URL against `allow_media.txt` (rejecting non-allowlisted third-party hosts rather than opening wildcard domains!). |
| **Publishing** (`vi-publisher`) | `10.250.20.13` | `allow_publish.txt` | **YouTube Data API v3:**<br>• `oauth2.googleapis.com` (OAuth 2.0 refresh token exchange)<br>• `www.googleapis.com` (resumable upload init `POST /upload/youtube/v3/videos`, `Location` header `PUT` chunks stay on `www.googleapis.com`, `thumbnails.set`, `videos.update`)<br>**Instagram Path A (Resumable — Primary):**<br>• `graph.facebook.com` (session init, status poll, `media_publish`)<br>• `rupload.facebook.com` (binary upload to `/ig-api-upload/{version}/{id}`)<br>**Instagram Path B (Optional Fallback / Custom Cover):**<br>• `graph.instagram.com` (Instagram Login API)<br>• `<account_id>.r2.cloudflarestorage.com` (exact single-account R2 S3 endpoint, **never** wildcard `.r2.cloudflarestorage.com`!) | Always on for `vi-publisher` IP `.13` **only**; Path B domains omitted unless Path B / R2 is enabled. |
| **Tier 2 Cloud AI** (`vi-cloud-ai`) | `10.250.20.14` | `allow_cloud_ai.txt` | **Empty by default** (fail-closed!). When `VI_ALLOW_CLOUD_AI=true` + `--profile cloud-ai`:<br>• **Gemini API (scripting, Nano Banana 3, TTS, Lyria 4, Omni 1.2, Decision 2, File API):** `generativelanguage.googleapis.com` (handles both `/v1beta/...` and `/upload/v1beta/files` resumable uploads)<br>• **Optional Phase 2 only (require explicit owner approval):** `api.heygen.com`, `queue.fal.run`, `fal.run` | **Disabled by default (`SEC-35`).** Container only starts under Compose profile `cloud-ai`, app code refuses to register cloud providers unless `VI_ALLOW_CLOUD_AI=true`, AND `allow_cloud_ai.txt` ships with comments-only until explicitly populated. |

---

## 3. Hardened Container & Secrets Security (`SEC-*` Controls)

All `vi-*` services inherit TechRadarBrain's `x-hardened` baseline (`cap_drop: [ALL]`, `security_opt: [no-new-privileges:true]`, `read_only: true`, `tmpfs: [/tmp]`, `pids_limit`, `mem_limit`, `cpus`, `user: "1000:1000"`, `json-file` `10m × 3`, exec-form `["CMD", ...]` healthchecks, `@sha256:` pinned images, and `compose_exceptions.yaml` enforcing ≥ 20-char justification for any exception). Below are the exact hardening designs for the three security-critical containers unique to `vi-automation`.

### 3.1 Headless Chromium (`vi-renderer`: HyperFrames + Archify) in Hardened Docker

Running Chromium (used by both HyperFrames `render` and Archify `story video`) inside a locked-down container on Ubuntu 26.04 LTS (`kernel.apparmor_restrict_unprivileged_userns = 1`) faces a well-known kernel/sandbox tension: Chromium's internal renderer sandbox calls `clone(CLONE_NEWUSER)` / `unshare(CLONE_NEWUSER)`, which Docker's default seccomp profile and Ubuntu's AppArmor `userns` policy block.

#### Comparison of All Three Chromium Sandboxing Modes in Docker

| Approach | Container Isolation | Browser Internal Sandbox | Works with Ubuntu 26.04 `apparmor_restrict_unprivileged_userns=1`? | Security Verdict |
|---|---|---|---|---|
| **Mode 1: `CAP_SYS_ADMIN` or `--privileged`** | **Destroyed** (trivial container escape) | Enabled | Yes | **FORBIDDEN** (`SEC-07` violation; fails `test_compose_policy.py` & Trivy). |
| **Mode 2: Custom Seccomp Profile (`chrome-seccomp.json`) + Custom Host AppArmor Profile (`userns,`)** | **Strong** (`cap_drop: ALL`, `read_only`, `user: 1000:1000`, `no-new-privileges`, `network_mode: none`) | **Enabled** (nested userns + Chromium BPF) | Yes, **only** if a host AppArmor profile (`/etc/apparmor.d/docker-vi-renderer`) explicitly grants `userns,` AND a custom seccomp profile opens `clone`/`unshare`/`chroot` syscalls | **Gold standard if rendering untrusted remote websites** — higher maintenance (must track Chromium syscall changes & maintain custom host AppArmor profile + AIDE re-init). |
| **Mode 3: Docker Default Seccomp + Default AppArmor + `--no-sandbox` inside `network_mode: none`** | **Maximum Docker Confinement** (keeps Docker's strict default seccomp blocking 44+ syscalls + full `docker-default` AppArmor + `cap_drop: ALL` + `no-new-privileges:true` + `read_only: true` + `user: 1000:1000` + `network_mode: none` + `pids_limit: 256` + zero secrets) | Disabled (`--no-sandbox`, `--disable-setuid-sandbox`) | **Yes, out of the box** — zero weakening of Ubuntu host sysctls and zero custom AppArmor profiles! | **Recommended Pragmatic Baseline for `vi-renderer`** because: (1) `vi-renderer` NEVER visits arbitrary websites — it only renders locally built, schema-validated HyperFrames/Archify HTML+GSAP bundles; (2) `network_mode: none` guarantees at the kernel netns layer that no JS/CSS/font/SVG can phone home or exfiltrate anything; (3) zero secrets are mounted; (4) input bundle is `:ro`, output dir is write-only per-job. |

> **Upgrade path:** If `vi-renderer` ever needs to render third-party HTML/SVG templates from external contributors, layer **Mode 2** (pinned `infra/seccomp/chromium.json` + narrow `/etc/apparmor.d/vi-renderer` granting `userns,`) on top of `network_mode: none`. Never disable `kernel.apparmor_restrict_unprivileged_userns` globally on `jarvis`.

#### Hardened `vi-renderer` Compose Specification

```yaml
  vi-renderer:
    <<: *hardened-baseline
    build:
      context: .
      dockerfile: infra/docker/Dockerfile.renderer   # Node 22.21+ + pinned Chromium + pinned FFmpeg
    init: true                                        # Reaps Chromium/FFmpeg helper zombies (SEC-06)
    network_mode: none                                # Zero network interfaces: HTML/GSAP CANNOT phone home
    user: "1000:1000"
    read_only: true
    cap_drop:
      - ALL
    security_opt:
      - no-new-privileges:true
    mem_limit: 4g
    cpus: "4.0"
    pids_limit: 256                                   # Chromium spawns ~25-45 threads/subprocesses
    shm_size: "1g"                                    # Avoids Docker's 64 MB /dev/shm "Aw, Snap!" crashes
    tmpfs:
      - /tmp:rw,noexec,nosuid,size=1g                 # Chromium user-data-dir, cache, crashpad, temp WAV/PNG
      - /dev/shm:rw,noexec,nosuid,size=1g             # Explicit noexec/nosuid shared memory for renderer IPC
    volumes:
      - ./data/render-bundles:/data/render-bundles:ro # Strictly read-only input HTML/GSAP/assets
      - ./data/render-out:/data/render-out            # Rendered MP4s + QA snapshots only
    environment:
      HOME: /tmp
      XDG_CONFIG_HOME: /tmp/.config
      XDG_CACHE_HOME: /tmp/.cache
      TMPDIR: /tmp
      CHROME_CRASHPAD_PIPE_NAME: ""
      CHROMIUM_FLAGS: "--headless=new --no-sandbox --disable-gpu --disable-background-networking --disable-default-apps --disable-extensions --disable-sync --metrics-recording-only --no-first-run"
```

*Important Falco note:* `vi-renderer` spawns `node`, `chrome` / `chromium`, `ffmpeg`, and `ffprobe` (all enumerated in `30-vi-lists.yaml` as `vi_renderer_programs`, **never** `sh`/`bash`/`curl`/`wget`). Setting `noexec` on `/tmp` and `/dev/shm` prevents any exploited renderer process from dropping and executing an ELF binary in writable tmpfs!

---

### 3.2 NVIDIA GPU / NVENC FFmpeg & Local Voice/ComfyUI (`vi-encoder`, `vi-voice`, `vi-comfyui`)

When running GPU-accelerated services on `jarvis` (RTX 3060 6 GB, NVIDIA Container Toolkit `1.20.2`), four specific pitfalls break hardened containers unless explicitly configured:

1. **Missing `video` Driver Capability for NVENC/NVDEC:** Docker Compose's `capabilities: [gpu]` maps to `compute,utility` by default, which omits `libnvidia-encode.so` and `libnvcuvid.so` — causing FFmpeg `h264_nvenc` to fail with `Cannot load libnvidia-encode.so.1`. You **must** explicitly specify **`capabilities: [compute, video, utility]`** (and `NVIDIA_DRIVER_CAPABILITIES=compute,video,utility`).
2. **CUDA JIT Cache Write Failure under `read_only: true` + Non-Root `1000:1000`:** CUDA attempts to write PTX JIT cache files to `$HOME/.nv/ComputeCache`, failing with `CUDA_ERROR_UNKNOWN` or triggering Falco `Write outside tmpfs or volumes`. Fix by setting **`CUDA_CACHE_PATH=/tmp/cuda-cache`**, **`XDG_CACHE_HOME=/tmp/cache`**, and **`HOME=/tmp`**.
3. **Offline Model Enforcement & Anti-Pickle (`SEC-23`):**
   - Set **`HF_HUB_OFFLINE=1`**, **`TRANSFORMERS_OFFLINE=1`**, and **`TORCH_HOME=/opt/models/torch`** (mounted `:ro`, owned `0:0`, baked or pulled via an owner-only one-off pull profile just like TechRadar's `ollama-pull`!).
   - **Safetensors & ONNX ONLY:** Kokoro (`kokoro-onnx`), Parakeet / faster-whisper (`CTranslate2` `.bin`/`.safetensors`), and ComfyUI checkpoints/LoRAs (`.safetensors` ONLY). **Zero `.ckpt`, `.pt`, `.pth`, or `.pkl` files** — enforced by `scripts/check_model_files.py` (scanning magic bytes + extensions before mounting) and Semgrep rules blocking `pickle.load`, `torch.load(..., weights_only=False)`, and `trust_remote_code=True`.
4. **Falco `nvidia-cdi-hook` `memfd_create` Exception:** Add `vi-encoder`, `vi-voice`, and `vi-comfyui` to `40-vi-rules.yaml`'s `override: condition: append` on `Fileless execution via memfd_create` pinned strictly to `proc.pexepath = /usr/bin/nvidia-cdi-hook and proc.exepath = "memfd:runc_cloned:ldconfig"`.

#### Hardened GPU Service Compose Pattern (Opt-In `gpu` Profile)

```yaml
  vi-encoder:
    <<: *hardened-baseline
    profiles: ["gpu"]                                 # CPU-only by default until SEC-64 allowlist is installed
    build:
      context: .
      dockerfile: infra/docker/Dockerfile.encoder
    init: true
    network_mode: none                                # Pure offline encoding / voice synthesis
    user: "1000:1000"
    read_only: true
    cap_drop: ["ALL"]
    security_opt:
      - no-new-privileges:true
    mem_limit: 4g
    cpus: "2.0"
    pids_limit: 200
    tmpfs:
      - /tmp:rw,noexec,nosuid,size=1g
    deploy:
      resources:
        reservations:
          devices:
            - driver: nvidia
              count: 1
              capabilities: [compute, video, utility] # `video` is mandatory for NVENC/NVDEC!
    volumes:
      - ./data/render-out:/data/render-out:ro
      - ./data/encoded-out:/data/encoded-out
      - /run/gpu-arbiter:/run/gpu-arbiter             # Advisory flock lease file
    environment:
      HOME: /tmp
      CUDA_CACHE_PATH: /tmp/cuda-cache
      XDG_CACHE_HOME: /tmp/cache
      NVIDIA_DRIVER_CAPABILITIES: "compute,video,utility"
      HF_HUB_OFFLINE: "1"
```

---

### 3.3 Publisher & Outbox Isolation (OAuth Token Protection)

YouTube and Instagram OAuth tokens are the **highest-value crown jewels** in `vi-automation`: if a prompt injection in an ingested story or a compromised renderer could invoke the publisher, an attacker could post spam, hijack the channel, or trigger permanent YPP demonetization.

#### Five-Layer Defense-in-Depth for `vi-publisher`

1. **Strict Container & Network Separation:**
   - Dedicated container `vi-publisher` on `vi_db` + `vi_egress_internal` (`10.250.20.13`) ONLY.
   - **Zero LLM access** (no Ollama, no Gemini API key, no `vi_core` network), **zero untrusted intake access** (never mounts `data/raw`, `data/clean`, `data/render-bundles`, or `data/mac-inbox`).
   - Mounts **`./data/approved-exports:/data/approved-exports:ro`** (strictly read-only).
   - Squid source-IP ACL (`src_publisher = 10.250.20.13`) restricts outbound traffic exclusively to `oauth2.googleapis.com`, `www.googleapis.com`, `graph.facebook.com`, `rupload.facebook.com` (and optional `<account_id>.r2.cloudflarestorage.com`).
2. **Least-Privilege Secrets (`SEC-10`):**
   - OAuth credentials live exclusively in `secrets/` (dir mode `0700`, files mode `0600`, owned by `1000:1000`, mounted read-only at `/run/secrets/` ONLY inside `vi-publisher`):
     - `vi_publisher_db_password`
     - `youtube_client_id`, `youtube_client_secret`, `youtube_oauth_refresh_token` (narrowest scope: `https://www.googleapis.com/auth/youtube.upload` + optional `youtube.force-ssl` only for `thumbnails.set`)
     - `meta_app_id`, `meta_app_secret`, `meta_system_user_token` (or long-lived page/IG token)
     - *(Optional Path B only)* `r2_access_key_id`, `r2_secret_access_key` (scoped to single staging bucket `vi-ig-staging` with `Object Read & Write` only — never account-wide admin token!)
   - Startup enforces TechRadarBrain's exact `read_secret()` invariant (`settings.py:16-43`): refuses to boot if any secret is a symlink, missing, empty, or has any group/world permission bits (`mode & 0o077 != 0`).
3. **Least-Privilege PostgreSQL Role (`vi_publisher` — `SEC-12`):**
   - `vi_publisher` receives `SELECT, UPDATE` **only** on `publish_outbox` and `SELECT` on `pending_actions` (verified ticket ledger), plus `INSERT` on `publish_audit_log`. It has **zero** privileges on `episodes`, `sources`, `scripts`, `raw_items`, or `vi_app` tables.
4. **Mandatory Owner Confirmation Ticket + Artifact Integrity Binding (`SEC-56`):**
   - `vi-worker` can only insert rows into `publish_outbox` with `status = 'awaiting_approval'`, recording:
     - `episode_id`, `platform` (`youtube` | `instagram`), `visibility` (default YouTube `private` for first rollout, or `scheduled`), `title`, `description`, `contains_synthetic_media`, `is_ai_generated`,
     - **`artifact_relpath`** (safe slug under `approved-exports/`, no `..` or symlinks per `SEC-24`),
     - **`artifact_sha256`** (computed when moving QA-passed export to `approved-exports/`),
     - **`payload_sha256`** (canonical JSON hash of all publish metadata + `artifact_sha256`).
   - Only the **owner** — authenticated via Tailscale Serve (`Tailscale-User-Login == VI_OWNER_LOGIN` + `Origin` check on `vi-web`) OR Telegram (`chat_id == VI_TELEGRAM_OWNER_CHAT_ID`) — can mint and redeem a single-use `pending_actions` confirmation ticket (cryptographically random token, bound to `payload_sha256`, TTL 60s on Web tap / 10 min on Telegram inline button, single-use `used_at IS NULL`, marked `status = 'approved'`).
   - **Pre-Upload Double Verification in `vi-publisher`:** Before opening any socket to Google/Meta, `vi-publisher` independently verifies: (a) `pending_actions.used_at IS NOT NULL` and `owner_actor` matches configured owner, (b) `payload_sha256` matches recomputed row metadata, (c) recomputed SHA-256 of `/data/approved-exports/<artifact_relpath>` equals `artifact_sha256`, and (d) `ffprobe` confirms valid H.264/AAC MP4 with `+faststart` and no forbidden streams.
5. **Default Fail-Safe Visibility & Rate Caps:**
   - Hard per-day publish cap in `vi-publisher` code (e.g., max 3 YouTube uploads/day and 5 Instagram Reels/day, well below API caps of 100/day) to prevent runaway loops even if a bug re-queues jobs.
   - Start YouTube uploads with `privacyStatus: "private"` (or `publishAt` ≥ 2 hours ahead) until OAuth verification / YouTube API Audit completes and owner opts into direct scheduling.

---

## 4. Instagram Reels Upload Network Path — Primary-Source Comparison

Instagram's Content Publishing APIs offer two distinct video-ingestion architectures. Both were verified directly against official Meta (`developers.facebook.com`) and Cloudflare R2 (`developers.cloudflare.com`) documentation.

### 4.1 Path A: Facebook Login for Business — Resumable Binary Upload (`rupload.facebook.com`)

- **Primary Sources:** Meta Instagram Platform Docs — *Content Publishing* & *Resumable Upload for Reels* (`developers.facebook.com/docs/instagram-platform/instagram-graph-api/content-publishing`, `.../reference/ig-user/media#resumable-upload`).
- **Exact Network Flow (100% Outbound HTTPS through `vi-squid`, Zero Public Cloud Storage):**
  1. **Initialize Resumable Session (`graph.facebook.com`):**
     ```http
     POST https://graph.facebook.com/v27.0/{ig_user_id}/media
     ```
     Form/body parameters: `media_type=REELS`, `upload_type=resumable`, `caption=...`, `share_to_feed=true`, `thumb_offset=<ms>`, `is_ai_generated=true|false`, `access_token=<token>`.  
     Returns `{"id": "<CONTAINER_ID>", "uri": "https://rupload.facebook.com/ig-api-upload/v27.0/<CONTAINER_ID>"}`.
  2. **Stream Binary MP4 Directly from `vi-publisher` (`rupload.facebook.com`):**
     ```http
     POST https://rupload.facebook.com/ig-api-upload/v27.0/{container_id}
     Authorization: OAuth <ACCESS_TOKEN>
     offset: 0
     file_size: <BYTES>
     Content-Type: video/mp4
     ```
     Body: raw MP4 binary (supports up to **1 GB**; on interrupted transfer, query `GET https://rupload.facebook.com/ig-api-upload/v27.0/{container_id}` with `Authorization: OAuth <token>` to get `bytes_transferred` and resume from that `offset`). Returns `{"success": true}`.
  3. **Poll Processing Status (`graph.facebook.com`):**
     `GET https://graph.facebook.com/v27.0/{container_id}?fields=status_code,status` until `status_code == "FINISHED"`.
  4. **Publish (`graph.facebook.com`):**
     `POST https://graph.facebook.com/v27.0/{ig_user_id}/media_publish` with `creation_id={container_id}`.
- **Verified Requirements & Nuances:**
  - **Account & Page Link:** Requires an Instagram **Professional (Business)** account linked to a **Facebook Page** and an app configured with **Facebook Login for Business**.
  - **Required Permissions:** `instagram_basic`, `instagram_content_publish`, `pages_show_list` (plus `pages_read_engagement` for page/account resolution).
  - **Reels & AI Disclosure Support:** Fully supports `media_type=REELS`, `is_ai_generated=true`, and MP4s up to **1 GB** (H.264/HEVC, 4:2:0, 23.976–60 fps, AAC ≥ 128 kbps 48 kHz, `-movflags +faststart`).
  - **Cover Image Caveat:** Using `thumb_offset` (millisecond timestamp of a cover frame baked into the MP4) keeps Path A **100% bucket-free**. Passing a custom external `cover_url` JPEG (e.g., from Canva) still requires a publicly reachable HTTPS URL for that small JPEG — tip: bake a crisp 1-frame cover card at `t=0ms` or the end frame and pass `thumb_offset`, or use Path B's R2 staging only when custom `cover_url` is needed.
  - **Why Instagram Login (`graph.instagram.com`) Cannot Use Path A:** Per Meta's docs, `rupload.facebook.com/ig-api-upload/...` is provisioned for **Facebook Login for Business** (`graph.facebook.com`); apps using pure **Instagram API with Instagram Login** (`graph.instagram.com`, permissions `instagram_business_basic` + `instagram_business_content_publish`) must pass a publicly fetchable HTTPS `video_url`.

### 4.2 Path B: Instagram Login (`graph.instagram.com`) + Ephemeral Public HTTPS Staging

When avoiding a Facebook Page link (or hosting a custom `cover_url`), Meta's servers must fetch the video via an HTTPS `video_url` with valid TLS, no cookies/auth prompts, and US-ASCII URL characters. Comparing all three staging backends:

| Staging Backend | Cost Profile | Exposure Window & Security Controls | Squid Egress Domain(s) | Verdict |
|---|---|---|---|---|
| **Option B1: Cloudflare R2 (Ephemeral Private Bucket + 15-Min SigV4 Presigned URL)** | **Free Tier:** 10 GB-month Standard storage, 1M Class A (`Put`/`Delete`), 10M Class B (`Get`), **USD 0 egress fees** (verified Cloudflare docs). Paid overage: USD 0.0185/GB-mo. Standard storage has **zero** minimum-duration penalty. | **High security (outbound-only from TUF):** Bucket stays **private** (no public `r2.dev` domain!). `vi-publisher` uploads `staging/<uuid>.mp4` via S3 API, generates a **15-minute (`900s`) AWS SigV4 presigned `GetObject` URL**, submits it to `graph.instagram.com`, polls until `FINISHED` (or `ERROR`), and **immediately executes `DeleteObject`**. A bucket **Object Lifecycle Rule (`Expiration: Days: 1`)** guarantees automatic cleanup even if `vi-publisher` crashes mid-publish! | `<account_id>.r2.cloudflarestorage.com` (pinned single-account host) + `graph.instagram.com` | **Best Path B Backend** (zero inbound ports on TUF, USD 0/mo, 15-min URL TTL, double-guaranteed deletion). |
| **Option B2: AWS S3 (Private Bucket + 15-Min Presigned URL)** | USD 0.023/GB-mo storage + **USD 0.09/GB internet egress** after free tier (100 GB/mo). | Identical security model to R2 (private bucket, 15-min SigV4 presigned URL, immediate `DeleteObject`, 1-day lifecycle rule), but heavier IAM setup and egress billing. | `<bucket>.s3.<region>.amazonaws.com` + `graph.instagram.com` | Viable only if AWS is already provisioned; strictly inferior to R2 on egress cost. |
| **Option B3: Tailscale Funnel (`tailscale funnel --https=8443 ...`)** | USD 0 | **CATASTROPHIC POLICY VIOLATION (`SEC-01`):** Official Tailscale documentation confirms **Tailscale Funnel exposes the local port directly to the public internet without Tailscale authentication** (ports `443`, `8443`, or `10000`). Turning Funnel on punches a public inbound hole directly into `jarvis`, violating TechRadarBrain's `SEC-01` (*"No inbound exposure: no port forwarding, UPnP off, Tailscale Funnel off"*), `RUNBOOK.md §4`, and exposing `jarvis`'s local HTTP stack to internet-wide automated scanning, path-traversal probes, and DDoS. | N/A (public inbound!) | **HARD REJECT — MUST NEVER BE USED.** |

### 4.3 Side-by-Side Decision Matrix & Verdict

| Dimension | Path A: Facebook Login for Business (`rupload.facebook.com`) | Path B1: Instagram Login (`graph.instagram.com`) + Cloudflare R2 | Tailscale Funnel |
|---|---|---|---|
| **Inbound Exposure on `jarvis` (`SEC-01`)** | **Zero** | **Zero** | **Public Internet Inbound (FORBIDDEN)** |
| **External Cloud Storage Required** | **None (0 buckets, 0 third-party storage accounts)** | Private R2 bucket (ephemeral 15-min URL + immediate delete + 1-day lifecycle) | None |
| **Facebook Page Required** | Yes (Instagram Business account linked to FB Page) | **No** (works for IG Business or Creator directly) | N/A |
| **Resumable Chunking on Slow Links** | **Yes** (`offset` + `bytes_transferred`, up to 1 GB) | S3 multipart upload to R2 (yes), then Meta pulls from R2 CDN (fast) | Fragile (depends on home ISP upload) |
| **Custom Canva `cover_url` Support** | Use `thumb_offset` (0 bucket) OR optional R2 for cover JPEG only | **Native** (presigned R2 URL for both `video_url` and `cover_url`) | Unsafe |
| **`is_ai_generated` Flag Supported** | **Yes** | **Yes** | N/A |
| **Monthly Cost** | **USD 0** | **USD 0** (well within 10 GB / 1M ops free tier) | N/A |

> **Final Verdict:** Implement **`Path A` (`rupload.facebook.com` + `thumb_offset`) as the primary default transport** in `vi-publisher` because it keeps `vi-automation` 100% local-first with zero cloud storage credentials, zero temporary public URLs, and full resumable upload reliability over home fiber. Support **`Path B1` (Cloudflare R2 ephemeral 15-min presigned URL + immediate `DeleteObject` + 1-day lifecycle)** as a clean, pluggable adapter (`VI_IG_UPLOAD_MODE=r2`) strictly if the owner chooses not to link a Facebook Page or requires custom Canva `cover_url` images. **Permanently ban Tailscale Funnel** via `test_host_policy` and `check_host.sh`.

---

## 5. Supply Chain, Detection & Backup Gates (TechRadarBrain Parity)

To maintain identical security rigor across both projects on `jarvis`, `vi-automation` adopts TechRadarBrain's exact pinned CI/local gate tooling (`TechRadarBrain/.github/workflows/ci.yml`, `Makefile`, `scripts/install_security_tools.sh`, `infra/policy/approved_deps.yaml`):

### 5.1 Supply-Chain & CI Gate Parity

| Control | TechRadarBrain Standard | `vi-automation` Implementation |
|---|---|---|
| **Dependency Allowlist (`SEC-52`)** | `infra/policy/approved_deps.yaml` + `scripts/check_deps.py` (Python + npm) | Identical `infra/policy/approved_deps.yaml` gating both `uv.lock` (Python) AND `pnpm-lock.yaml` (HyperFrames/Archify/Next.js); coding agents may never add a dependency without an approved row. |
| **npm Supply-Chain Hardening (`SEC-29`)** | `pnpm 11`, 24h release delay, strict `onlyBuiltDependencies`, committed lockfile | Enforce in `.npmrc` / `pnpm-workspace.yaml` (`minimumReleaseAge: 1440`, `ignore-scripts=true` with explicit allowlist for native bindings like `esbuild`/Playwright only, frozen lockfile `--frozen-lockfile`). Pin Node `v22.21.1` (`.nvmrc`, satisfies HyperFrames `>= 22.19`). |
| **Agent / MCP / Skill Allowlist (`SEC-53`)** | `AGENTS.md` + `check_mcp.py` + `check_skills.py` | Pin approved skills/plugins (`hyperframes`, `archify`, `voicestudio`, `canva`, `gemini-api`) and forbid any MCP/skill from accessing `secrets/` or host Docker socket. |
| **Digest-Pinned Images & Actions (`SEC-08`, `SEC-55`)** | `name:version@sha256:...` in `compose.yaml` + all `FROM` lines; commit-SHA-pinned GitHub Actions | Enforced by `tests/security/test_compose_policy.py` and `test_image_digests.py` (rejects unpinned tags and low-entropy fake digests). Multi-stage Dockerfiles strip `uv` and `pip` from runtime stages (`TechRadarBrain/infra/docker/Dockerfile:1-34`). |
| **Pinned Security Scanners (`SEC-33`)** | Reuses exact binaries already installed on `jarvis` in `~/.local/bin` via `install_security_tools.sh`: `semgrep==1.184.0`, `gitleaks v8.30.1`, `osv-scanner v2.7.0`, `trivy v0.76.2` (`config` + `image`), `hadolint v2.15.1`, `shellcheck` | Identical `make security` and `make security-images` targets + `.github/workflows/ci.yml` scanning `uv.lock`, `pnpm-lock.yaml`, all Dockerfiles, shell scripts, `compose.yaml`, and built images (`0` fixable HIGH/CRITICAL). |
| **Model & Media Integrity (`SEC-23`)** | Safetensors/ONNX/GGUF only, SHA-256 manifest verification, zero pickle | `scripts/check_model_files.py` blocks `.ckpt`/`.pt`/`.pkl` and verifies `infra/models/models.sha256` before mounting into `vi-voice` or `vi-comfyui`. |

### 5.2 Host Detection Layering (`Falco`, `auditd`, `integrity`, `alerter`)

Install via `vi-automation/infra/host/install_host.sh` using strictly non-overlapping filenames so TechRadarBrain's `install_host.sh` never overwrites them:

1. **Falco Drop-In Rules (`/etc/falco/rules.d/30-vi-lists.yaml` & `40-vi-rules.yaml`):**
   - Defines `vi_app_container` (`container.name startswith "vi-" and not ...`) and exact per-service program allowlists (`vi_renderer_programs: [node, chrome, chromium, headless_shell, ffmpeg, ffprobe]`, `vi_publisher_programs: [python]`, `vi_postgres_programs: [postgres, pg_isready, pg_dump, pg_restore, psql]`, `vi_squid_programs: [squid, log_file_daemon]`, etc.).
   - Mirrors all 10 TechRadar Falco rules for `vi-*` containers:
     - `VI shell or package manager in container` (CRITICAL)
     - `VI network tool in container` (CRITICAL)
     - `VI unexpected program` (WARNING)
     - `VI connection from no-network service` (`vi-intake-parser`, `vi-renderer`, `vi-encoder` → CRITICAL)
     - `VI connection outside allowed peers` (internal-only services → CRITICAL)
     - `VI outbound not via squid` (`vi-bot`, `vi-fetcher`, `vi-media-fetch`, `vi-publisher`, `vi-cloud-ai` → CRITICAL)
     - `VI secret read by unexpected program` (CRITICAL — protects YouTube/Meta OAuth tokens!)
     - `VI write outside tmpfs or volumes` (WARNING — allows `/tmp/`, `/dev/shm/`, `/data/`, Postgres/Squid dirs only)
     - `VI new root process` (CRITICAL — only `vi-postgres` and `vi-squid` start as root to drop privileges)
   - Appends narrow overrides to Falco's default rules:
     - `Fileless execution via memfd_create`: exempt `vi-encoder`, `vi-voice`, `vi-comfyui` strictly for `proc.pexepath = /usr/bin/nvidia-cdi-hook and proc.exepath = "memfd:runc_cloned:ldconfig"`.
     - `Read sensitive file untrusted`: avoid entirely by calling `/usr/lib/postgresql/18/bin/pg_isready -U postgres` directly in `vi-postgres` healthcheck (bypasses Debian's Perl `pg_wrapper`), or mirror TechRadar's narrow `pg_isready` override for `vi-postgres`.
   - Validate merged ruleset before reload: `sudo falco --dry-run` (verifies both `10/20-techradar-*` and `30/40-vi-*` compile cleanly together!).
2. **Auditd Drop-In (`/etc/audit/rules.d/vi.rules`):**
   - `-w /home/igniter_sid/vi-automation/secrets -p wa -k vi_secret_change`
   - Honeytokens (`SEC-61`): fake `secrets/youtube_admin_backup_key.json` & `.env.production` watched with `-p rwa -k vi_honey` (excluded from backups & git).
3. **Integrity & Alerting (`vi-integrity.timer` + `vi-alerter.service`):**
   - `vi-integrity.timer` (every 10 min, offset `:05/10` from TechRadar's `:00/10`) checks `docker diff` + pinned digests strictly for `name: vi` containers.
   - `vi-alerter.service` follows `vi-squid` `TCP_DENIED` logs, `vi-postgres` `pgaudit` logs, `audit.log` (`key="vi_"`), and `falco-modern-bpf.service` journal events matching `^vi-`, encrypting forensic evidence with the owner's `age` public key into `data/incidents/` and containing only `^vi-` containers (after a 14-day alert-only tuning window).

### 5.3 Backup & Retention Policy (`vi-backup.timer` — `05:05 IST`)

| Data Store | Backed Up? | Retention & Rationale |
|---|---|---|
| `vi-postgres` dump (`pg_dump -Fc`, excluding honeytoken table) | **Nightly (`05:05 IST`)** + Sunday Restic | Keep 14 nightly local dumps; Restic keeps 8 weekly + 12 monthly encrypted snapshots to `/mnt/backup/restic-vi` (separate repo or tagged snapshot). |
| `data/scripts/`, `data/storyboards/`, `data/brand-templates/`, `secrets/` (excluding honeytokens) | **Weekly (Sunday Restic)** | Small, irreplaceable creative IP + OAuth/service config. |
| `data/approved-exports/` (published final MP4s) | Optional / archival drive | Published copies exist on YouTube/Instagram; keep locally 30 days or archive to external drive so NVMe doesn't fill. |
| `data/raw-media/`, `data/render-bundles/`, `data/render-out/`, intermediate PNG frames | **Excluded from Restic** | Re-creatable or ephemeral; auto-purged 7 days after episode publication (`SEC-15`). |
| Monthly restore drill | **`infra/backup/restore_test.sh`** | Restores latest `vi-postgres` dump into an ephemeral test container and verifies row counts & schema integrity (`SEC-14`). |

---

## 6. Gate Verification Checklist (Before First Production Run on `jarvis`)

1. **Coexistence Check:** Run `sudo OWNER="$USER" bash ~/TechRadarBrain/infra/host/check_host.sh` **after** starting `vi-automation` — every check that previously passed MUST still pass (`ss -ltnH` clean, zero desktop browsers, `ufw` active, Falco active).
2. **Falco Merged Dry-Run:** `sudo falco --dry-run` exits `0` with both `10/20-techradar-*` and `30/40-vi-*` loaded; test `docker exec vi-renderer sh` triggers `CRITICAL` alert within 60 seconds.
3. **Zero-Network Renderer Proof:** `docker compose exec vi-renderer node -e "fetch('https://example.com')"` fails immediately with network unreachable AND triggers `VI connection from no-network service`.
4. **Per-Client Squid ACL Proof (`make test-egress`):**
   - `vi-fetcher` → `https://www.googleapis.com` → `403 TCP_DENIED`
   - `vi-publisher` → `https://arxiv.org` → `403 TCP_DENIED`
   - `vi-publisher` → `http://169.254.169.254` / `http://100.64.0.1` → `403 TCP_DENIED`
   - `vi-cloud-ai` (default profile off / empty allowlist) → `https://generativelanguage.googleapis.com` → blocked until `VI_ALLOW_CLOUD_AI=true`.
5. **Tailnet-Only Exposure Proof (from Mac):** `nmap -Pn -p- <jarvis-LAN-IP>` shows **0 open ports**; `curl -I https://jarvis.<tailnet>.ts.net:8443/` succeeds over Tailscale and fails from cellular/external network (Funnel OFF).
6. **Publisher Outbox Tamper Test:** Modifying a single byte of an approved MP4 after ticket approval causes `vi-publisher` to refuse upload with `SHA256 mismatch` before opening any outbound connection.

---

## Primary Sources Index

### TechRadarBrain Local Primary Sources (Audited Directly)
- `/Users/siddumanju/Desktop/Resume Projects/TechRadarBrain/05_Architecture.md` (Services, Trust Zones Z0–Z6, `SEC-01`–`SEC-68`, Night Window, Jarvis `gpu_lease`)
- `/Users/siddumanju/Desktop/Resume Projects/TechRadarBrain/compose.yaml` & `compose.dev.yaml` (Ports, `10.250.10.0/24` IPAM, `edge`/`edge_llm` no-masquerade bridges, `voice-live` host exception, `x-hardened` baseline)
- `/Users/siddumanju/Desktop/Resume Projects/TechRadarBrain/infra/squid/squid.conf` & `allowlist.txt`
- `/Users/siddumanju/Desktop/Resume Projects/TechRadarBrain/infra/falco/techradar_rules.yaml`, `expected_programs.yaml`, `generated_lists.yaml`, `techradar-output.yaml`
- `/Users/siddumanju/Desktop/Resume Projects/TechRadarBrain/infra/host/RUNBOOK.md`, `check_host.sh`, `install_host.sh`, `audit/techradar.rules`, `aide/techradar.conf`, `timers/*.timer`
- `/Users/siddumanju/Desktop/Resume Projects/TechRadarBrain/src/techradar/hostsec/resources.py`, `alerter.py`, `sources.py`, `contain.py`
- `/Users/siddumanju/Desktop/Resume Projects/TechRadarBrain/src/techradar/night/window.py`, `src/techradar/ops/gpu.py`, `src/techradar/ops/ollama_guard.py`, `src/techradar/models/gpu_stats.py`, `src/techradar/settings.py`
- `/Users/siddumanju/Desktop/Resume Projects/TechRadarBrain/infra/policy/approved_deps.yaml`, `compose_exceptions.yaml`, `tests/security/test_compose_policy.py`, `tests/security/test_falco_rules.py`, `.github/workflows/ci.yml`, `scripts/install_security_tools.sh`, `infra/backup/backup.sh`, `TODO_TUF_AND_MAC.md`

### Official Upstream Documentation Cited
- **Meta Instagram Platform — Content Publishing & Resumable Upload (`rupload.facebook.com`, `is_ai_generated`):**  
  https://developers.facebook.com/docs/instagram-platform/instagram-graph-api/content-publishing  
  https://developers.facebook.com/docs/instagram-platform/instagram-api-with-instagram-login/content-publishing
- **YouTube Data API v3 — Resumable Uploads (`www.googleapis.com`, `oauth2.googleapis.com`):**  
  https://developers.google.com/youtube/v3/guides/using_resumable_upload_protocol  
  https://developers.google.com/youtube/v3/docs/videos/insert
- **Google Gemini API — REST & File API Endpoints (`generativelanguage.googleapis.com`):**  
  https://ai.google.dev/api/files
- **Cloudflare R2 — Pricing, Presigned URLs & Object Lifecycles:**  
  https://developers.cloudflare.com/r2/pricing/  
  https://developers.cloudflare.com/r2/api/s3/presigned-urls/  
  https://developers.cloudflare.com/r2/buckets/object-lifecycles/
- **Tailscale — Serve (Private Tailnet HTTPS + Identity Headers) & Funnel (Public Internet Warning):**  
  https://tailscale.com/kb/1312/serve  
  https://tailscale.com/kb/1223/funnel
- **NVIDIA Container Toolkit — Driver Capabilities (`compute,video,utility`) & Hardening:**  
  https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/docker-specialized.html
- **Squid Proxy — `request_body_max_size`, `read_timeout`, `CONNECT` & `dstdomain`:**  
  https://www.squid-cache.org/Doc/config/request_body_max_size/  
  https://www.squid-cache.org/Doc/config/read_timeout/
- **Ubuntu 24.04+ AppArmor Unprivileged User Namespaces (`kernel.apparmor_restrict_unprivileged_userns`):**  
  https://ubuntu.com/blog/ubuntu-23-10-restricted-unprivileged-user-namespaces
- **CC0 / Open Media APIs:**  
  Openverse (`https://api.openverse.org/v1/`), Freesound (`https://freesound.org/apiv2/`), Pexels (`https://api.pexels.com/v1/`), Pixabay (`https://pixabay.com/api/`)
