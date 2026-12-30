# ASUS TUF A15 (`jarvis`) Go-Live & TechRadarBrain Coexistence Runbook

This runbook deploys **V&I Automation (`name: vi`)** onto `jarvis` (Ubuntu 26.04.1 LTS, RTX 3060 6 GB VRAM, 16 GB RAM, `Asia/Kolkata`) alongside **TechRadarBrain (`name: techradar`)** with zero port, subnet, GPU, Falco, or AIDE conflicts.

---

## 1. Pre-Flight Checklist

Verify the existing TechRadarBrain baseline is green before touching anything:

```bash
sudo OWNER="$USER" bash ~/TechRadarBrain/infra/host/check_host.sh
```

Confirm reserved partitions:
- **Compose project:** `name: vi` (containers `vi-<service>-1`)
- **Egress subnet:** `10.250.20.0/24` (TechRadarBrain owns `10.250.10.0/24`)
- **Loopback ports:** `127.0.0.1:18300` (`vi-web`), `127.0.0.1:18301` (`vi-preview`), `127.0.0.1:18432` (dev DB only)
- **Tailscale Serve:** `--https=8443` (TechRadarBrain owns `:443`; **Tailscale Funnel stays permanently OFF**)
- **Blackout windows:** `01:00–05:00 IST` (TechRadar night GPU/backup/AIDE/Lynis) & `06:20–06:45 IST` (heartbeat/briefing)
- **V&I batch windows:** `05:05 IST` (`vi-backup.timer`), `05:15–06:15 IST` (primary render slot)

---

## 2. Provision Data Directories & Secrets (UID/GID `1000:1000`)

Never let Docker create bind-mount directories as `root`. Pre-create them as `igniter_sid` (`1000:1000`):

```bash
cd ~/vi-automation
mkdir -p data/{raw-stories,raw-media,mac-uploads,mac-inbox,parse-jobs,clean,quarantine,render-bundles,render-out,voice-out,approved-exports,review-out,comfyui-out,models,backup/pg,status,incidents}
```

Provision `secrets/` (`0700` dir, `0600` files) following [secrets.example/README.md](../secrets.example/README.md).

---

## 3. Install Host Coexistence Rules, Falco Drop-Ins, Auditd & Timers

```bash
sudo OWNER="$USER" bash infra/host/install_host.sh
```

This installs non-overlapping files:
- `/etc/falco/rules.d/30-vi-lists.yaml` & `40-vi-rules.yaml` (validated with `sudo falco --dry-run`)
- `/etc/audit/rules.d/vi.rules` (loaded via `augenrules --load`)
- `/etc/systemd/system/vi-{backup,integrity}.{service,timer}` and `vi-alerter.service`
- `/etc/hostsec/approved-gpu-containers.json` & `/run/gpu-arbiter/`

**Mandatory immediately after host install — re-baseline TechRadarBrain's AIDE database:**

```bash
sudo aide --init --config /etc/aide/techradar.conf
sudo mv /var/lib/aide/techradar.db.new /var/lib/aide/techradar.db
```

---

## 4. Configure Tailscale Serve (`:8443`, Funnel OFF) & Asymmetric Syncthing

Expose `vi-web` privately to your tailnet on port `8443` (leaves TechRadarBrain's `:443` untouched):

```bash
sudo ufw allow in on tailscale0 to any port 8443 proto tcp comment 'vi-web Tailscale Serve'
sudo tailscale serve --bg --https=8443 http://127.0.0.1:18300
tailscale serve status
tailscale funnel status   # MUST report Funnel OFF!
```

> **Tailscale Admin Console ACL:** In [Access Controls](https://login.tailscale.com/admin/acls), add TCP port `8443` alongside `443` on the rule granting your owner devices access to `jarvis` (e.g., `"tag:jarvis:443,8443"` or `"ip": ["tcp:443", "tcp:8443"]`). Keep Tailscale Funnel permanently OFF.

In the existing host Syncthing GUI (`http://127.0.0.1:8384`, bound strictly to `tailscale0:22000`), add two asymmetric folders:
1. **`vi-mac-assets`**: MacBook Air M4 (**Send Only**) → `jarvis:~/vi-automation/data/mac-inbox` (**Receive Only**).
2. **`vi-review-out`**: `jarvis:~/vi-automation/data/review-out` (**Send Only**) → MacBook Air M4 (**Receive Only**).

Never install Chrome, Chromium, or Firefox on the Ubuntu host — Headless Chromium runs strictly inside Docker `vi-renderer` (`network_mode: none`).

---

## 5. Bring Up Core Stack (CPU-First Default) & Run Migrations

> **Python 3.14 container build verification:** Local development on macOS may generate `uv.lock` under Python 3.13 (`requires-python = ">=3.12"`), whereas `infra/docker/Dockerfile.python` and `Dockerfile.voice` target `python:3.14.9-slim`. Before starting services on `jarvis`, confirm `docker compose build vi-migrate vi-worker vi-voice` resolves `uv.lock` cleanly with zero wheel/ABI errors on Python 3.14 (or re-lock with `uv lock` on `jarvis` if any native wheel lags Python 3.14).

```bash
docker compose build vi-postgres vi-migrate vi-fetcher vi-media-fetch vi-intake-parser vi-worker vi-voice vi-renderer vi-bot vi-publisher
docker compose up -d vi-postgres vi-squid vi-clamav-update vi-clamav
docker compose run --rm vi-migrate
docker compose up -d vi-fetcher vi-media-fetch vi-intake-parser vi-worker vi-voice vi-renderer vi-bot vi-publisher
# Optional Review UI:
docker compose --profile web up -d --build vi-api vi-web
```

---

## 6. Post-Launch Coexistence & Security Verification (`gate-6`)

Run **both** host checks after `vi-*` containers are live:

```bash
sudo OWNER="$USER" bash ~/TechRadarBrain/infra/host/check_host.sh
sudo bash ~/vi-automation/infra/host/check_coexistence.sh
sudo falco --dry-run
```

Verify zero-network confinement on `vi-renderer`:

```bash
docker compose exec vi-renderer node -e "fetch('https://example.com').then(() => process.exit(1)).catch(() => { console.log('BLOCKED OK'); process.exit(0); })"
```

Verify from MacBook Air M4:
1. `nmap -Pn -p- <jarvis-LAN-IP>` reports **0 open TCP ports**.
2. `https://jarvis.<tailnet>.ts.net:8443/` loads on tailnet and is unreachable off-tailnet.
3. Run `bash infra/backup/backup.sh && bash infra/backup/restore_test.sh` and confirm `RESTORE OK`.

---

## 7. Opt-In GPU Profile (`--profile gpu`, Phase 6+)

Only enable `--profile gpu` (`vi-comfyui` / GPU voice / NVENC) after:
1. `/etc/hostsec/approved-gpu-containers.json` is installed and read by TechRadarBrain's `SEC-64` watcher.
2. `30-vi-lists.yaml` and `40-vi-rules.yaml` are active in Falco (`nvidia-cdi-hook` `memfd_create` append override verified via `sudo falco --dry-run`).
3. Models under `data/models/` are verified safetensors/ONNX/GGUF only (`scripts/check_model_files.py`).

```bash
docker compose --profile gpu up -d --build vi-comfyui
```

All GPU workloads automatically enforce `01:00–05:00 IST` & `06:20–06:45 IST` blackouts, direct NVML idle pre-flight (`mem_used < 1500 MiB`, `util < 15%`, zero active Ollama eviction), and `/run/gpu-arbiter/gpu.lock` `flock` serialization.

---

## 8. Studio V2 (`U11`–`U17`) Sequential 6 GB VRAM Smoke Check & Live TUF Render Guide

Studio V2 runs 100% autonomously on `jarvis` (RTX 3060 6 GB VRAM) using single-tenant sequential stages (`<= 5.0 GB` peak VRAM ceiling, enforced by `SequentialVRAMHandoff` in `src/vi_automation/security/gpu_arbiter.py`).

### 8.1 Verify Ollama Runtime Tuning (`U16`)

Confirm `OLLAMA_FLASH_ATTENTION=1`, `OLLAMA_KV_CACHE_TYPE=q8_0`, and `OLLAMA_MAX_LOADED_MODELS=1` are active in your Ollama environment (and configured in `compose.yaml` on `vi-worker` / `vi-comfyui`), and confirm `VI_RENDER_FPS=60` on `vi-renderer`.

Pull the commercial-safe local SLMs (if not already present on `jarvis`):

```bash
ollama pull qwen3.5:4b
ollama pull gemma4:e2b-it-qat
```

### 8.2 Sequential 6 GB VRAM Handoff Smoke Check (Outside Blackout Windows)

Run this check outside TechRadarBrain's `01:00–05:00 IST` and `06:20–06:45 IST` blackout windows (recommended: `05:15–06:15 IST` primary render slot or idle daytime):

```bash
# 1. Confirm GPU is idle (< 1500 MiB VRAM, < 15% util, 0 foreign compute PIDs)
nvidia-smi --query-gpu=memory.used,memory.total,utilization.gpu --format=csv

# 2. Verify SequentialVRAMHandoff keep_alive: 0 flush drains VRAM < 500 MiB
uv run --no-sync python -c "
from pathlib import Path
from vi_automation.security.gpu_arbiter import GPUArbiter, SequentialVRAMHandoff, STUDIO_V2_STAGE_BUDGETS

arbiter = GPUArbiter(lock_path=Path('/run/gpu-arbiter/gpu.lock'))
handoff = SequentialVRAMHandoff(arbiter, ollama_base_url='http://127.0.0.1:11435')
with handoff.run_stage(STUDIO_V2_STAGE_BUDGETS['script_qwen']) as snap:
    print('Pre-flight OK:', snap)
print('Post-unload audit:', handoff.history[-1])
"
```

Expected: `verified_clean=True` and `post_unload_used_mib < 500` after `keep_alive: 0` flush, with zero `SEC-64` false alerts in `journalctl -u techradar-resources -n 20`.

### 8.3 Live TUF Studio V2 60fps Short Render (`scripts/run_local_slm_short_v2.py`)

Run directly on `jarvis` against TechRadar's loopback `ollama-guard` (`http://127.0.0.1:11435`) or local Ollama (`http://127.0.0.1:11434`):

```bash
# On jarvis (using loopback ollama-guard on 11435, NVENC CFR 60fps hardware post-pass):
uv run --no-sync python scripts/run_local_slm_short_v2.py \
  --ollama-url http://127.0.0.1:11435 \
  --writer-model qwen3.5:4b \
  --critic-model gemma4:e2b-it-qat \
  --topic "How GPU Tensor Cores Accelerate Local AI Models" \
  --slug tuf-v2-tensor \
  --encoder h264_nvenc \
  --enable-vlm-critic

# On MacBook Air M4 (optional local dev/preview via VideoToolbox):
uv run --no-sync python scripts/run_local_slm_short_v2.py \
  --ollama-url http://127.0.0.1:11434 \
  --writer-model qwen3.5:4b \
  --critic-model gemma4:e2b-it-qat \
  --topic "How GPU Tensor Cores Accelerate Local AI Models" \
  --slug mac-v2-tensor \
  --encoder h264_videotoolbox
```

### 8.4 Post-Render Studio V2 Quality & Coexistence Assertions

Verify the rendered Short satisfies all Studio V2 (`U11`–`U17`) and `VSEC-01`–`VSEC-40` criteria:

```bash
# 1. Confirm matched CFR 60/1 fps, 1080x1920, yuv420p, 48 kHz AAC, +faststart
ffprobe -v error -select_streams v:0 -show_entries stream=width,height,r_frame_rate,avg_frame_rate,pix_fmt,codec_name -of default=nw=1 out/tuf-v2-tensor-short-9x16.mp4

# 2. Confirm peak VRAM stayed <= 5.0 GB and returned < 500 MiB after run
nvidia-smi --query-gpu=memory.used,utilization.gpu --format=csv

# 3. Confirm TechRadarBrain coexistence gates remain 100% green
sudo OWNER="$USER" bash ~/TechRadarBrain/infra/host/check_host.sh
sudo bash ~/vi-automation/infra/host/check_coexistence.sh
```

