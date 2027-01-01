# Agent Guidelines for V&I Automation

## 1. What This Repo Is
**V&I Automation** is a local-first, security-hardened, dual-tier AI storytelling video production and multi-platform publishing system for YouTube (Long-Form + Shorts) and Instagram (Reels). It runs split across a **MacBook Air M4 (16 GB)** and an **ASUS TUF A15 Ubuntu server (`jarvis`, RTX 3060 6 GB VRAM, 16 GB RAM)** alongside `TechRadarBrain` over private Tailscale.

Read the specifications before changing code:
- [01_Idea_Monetization_and_Story_Pipeline.md](01_Idea_Monetization_and_Story_Pipeline.md)
- [02_Architecture_Security_and_Networking.md](02_Architecture_Security_and_Networking.md)
- [03_Media_Tier_Matrix_and_Plugins.md](03_Media_Tier_Matrix_and_Plugins.md)
- [04_Upgrades_Cinema_Studio_30Min_Viral_Storytelling.md](04_Upgrades_Cinema_Studio_30Min_Viral_Storytelling.md)
- [05_Upgrades_3D_Motion_Grammar_and_Second_Brain.md](05_Upgrades_3D_Motion_Grammar_and_Second_Brain.md)
- [06_Upgrades_3D_Character_Motion_Studio_Phase14.md](06_Upgrades_3D_Character_Motion_Studio_Phase14.md)
- [docs/research/2027-01-01-3d-character-motion-shorts-pipeline.md](docs/research/2027-01-01-3d-character-motion-shorts-pipeline.md)
- [docs/research/05-viral-youtube-storytelling-and-30min-studio-video-models.md](docs/research/05-viral-youtube-storytelling-and-30min-studio-video-models.md)
- [docs/TUF_GO_LIVE.md](docs/TUF_GO_LIVE.md)

## 2. Commands
- `make lint` : Run Ruff lint/format checks and `uv run --no-sync lint-imports`.
- `make test` : Run unit & security policy tests using protocol fakes (zero internet/GPU).
- `make security` : Run Semgrep custom rules, Gitleaks, OSV-Scanner, Trivy config, Hadolint, ShellCheck, `check_deps.py`, `check_skills.py`, `check_licenses.py`.
- `make gate-N` : Execute full chained verification gate for Phase `N` (e.g., `make gate-1`).
- `scripts/run_node.sh <args>` : Always invokes Node `v22.21.1` (required for HyperFrames `>= 22.19` and Archify).

## 3. Non-Negotiable Security & Coexistence Rules
1. **Zero Inbound Exposure (`VSEC-01`, `VSEC-02`):** Every published port binds strictly to `127.0.0.1:<18000-18999>:<container>`. Never bind `0.0.0.0`, never collide with TechRadarBrain ports (`3000/3001/7860/8384/11434/11435/55432`), and **never enable Tailscale Funnel**.
2. **Container Baseline (`VSEC-07`, `VSEC-08`):** Non-root `user: "1000:1000"`, `cap_drop: ["ALL"]`, `security_opt: ["no-new-privileges:true"]`, `read_only: true` with `tmpfs`, explicit CPU/RAM/PID limits, exec-form `["CMD", ...]` healthchecks, and `@sha256:` immutable image digests. Never use `privileged: true`, `network_mode: host`, or mount `/var/run/docker.sock`, `/home`, or `/`.
3. **No-Network Sandboxes (`VSEC-06`, `VSEC-36`):** `vi-intake-parser`, `vi-clamav`, and `vi-renderer` (Chromium + HyperFrames + Archify + FFmpeg) MUST run with `network_mode: none`. Never install Chrome/Chromium on the Ubuntu `jarvis` host (`check_host.sh` check 14).
4. **Dedicated Per-Client Squid Egress (`VSEC-05`, `VSEC-21`):** All outbound HTTP/HTTPS traverses dedicated `vi-squid` (`10.250.20.2`) on `10.250.20.0/24` with per-client source-IP ACLs (`allow_stories.txt`, `allow_media.txt`, `allow_publish.txt`, `allow_telegram.txt`, `allow_cloud_ai.txt`). Never share TechRadarBrain's Squid (`10.250.10.2`).
5. **Cloud AI Off by Default (`VSEC-28`):** `VI_ALLOW_CLOUD_AI=false` by default. Tier 2 cloud providers never register in code and `allow_cloud_ai.txt` remains empty until explicitly enabled.
6. **Secrets & Publisher Outbox (`VSEC-10`, `VSEC-35`, `VSEC-38`):** Secrets live solely in `secrets/` (`0600`, `1000:1000`), mounted as Docker secrets, never read/printed/committed. YouTube & Instagram OAuth tokens are mounted **only** in `vi-publisher`, which refuses upload without a valid single-use owner confirmation ticket AND exact MP4 SHA-256 hash match.
7. **Reader-Writer & Model Safety (`VSEC-16`, `VSEC-19`):** Reader models have zero tools; writers are deterministic code (`lint-imports` enforced). Local weights must be GGUF/safetensors/ONNX with `trust_remote_code=False`, `HF_HUB_OFFLINE=1`, and SHA-256 verification (zero `.ckpt`/`.pkl`/`.pt`).
8. **Commercial License & Content ID Gate (`VSEC-39`):** Permanently block non-commercial weights (`OmniVoice`, `F5-TTS`, `MusicGen`, `FLUX.1-dev`, `SDXL Turbo`, `Depth Anything V2 Base+`), `edge-tts`, `Pixabay Audio`, `Reddit` free API, `pytrends`, `Sora 2`, and `CC BY-SA` media.
9. **TUF GPU Coexistence (`VSEC-40`):** Never run `vi` GPU workloads during TechRadarBrain's `01:00–05:00 IST` or `06:20–06:45 IST` windows; never actively evict TechRadar's Ollama; enforce NVML pre-flight + `/run/gpu-arbiter/gpu.lock` `flock` + Falco drop-ins `30-vi-lists.yaml`/`40-vi-rules.yaml`.
10. **Supply-Chain & Integrity (`VSEC-30`, `VSEC-32`):** Never add a Python or npm dependency without pre-approval in `infra/policy/approved_deps.yaml`. Never disable, bypass, or weaken a security, license, or policy test.

## 4. Workflow
- **Branching:** `main` (protected, gate-verified only) ← PR after `make gate-N` ← `develop` (protected integration branch) ← short-lived feature branches (`phase/<N>-<area>`, `feat/<area>`, `fix/<issue>`, `security/<control>`, `docs/<topic>`).
- **Commits:** One task, one commit (`feat(area): ...`, `security(area): ...`, `ci: ...`, `docs: ...`). Always run `make lint test` before committing.

## 5. Allowed MCP Servers
<!-- mcp-allowlist:start -->
| Name | Scope | Access | Why |
|---|---|---|---|
| `canva_canva` | Mac (Antigravity) | Thumbnails & social covers | `canva-thumbnail-maker` over real FFmpeg keyframes |
| `techradar-vault` (FastMCP stdio) | Mac (Antigravity) | Strictly read-only (`search_notes`, `read_note`; excludes `Clippings/`) | Optional verified topic discovery from `TechRadarBrain` |
<!-- mcp-allowlist:end -->

## 6. Allowed Skills & Plugins
<!-- skills-allowlist:start -->
| Name | Kind | Source | Why |
|---|---|---|---|
| `hyperframes`, `hyperframes-cli`, `hyperframes-registry`, `media-use` | plugin | local (`v0.10.43`) | Deterministic HTML+GSAP video composition, safe-zone QA, local Kokoro/Parakeet |
| `archify` | plugin | local (`v3.3.0`) | Validated system diagrams & 1080p60 animated story choreography clips |
| `canva-thumbnail-maker`, `canva-instagram-post` | plugin | local | Thumbnails and covers |
| `voicestudio` | plugin | local (pinned Apache 2.0 engines ONLY) | Optional local voice cloning (`CosyVoice3`/`Kokoro`/`VoxCPM2`/`Qwen3-TTS`) |
| `gemini-api-dev`, `kling-ai` | plugin | local (Tier 2 ONLY, `VI_ALLOW_CLOUD_AI=true`) | Post-monetization cloud TTS, `lyria-4`, `nano-banana-3`, `omni-1.2-flash`, `decision-2`, Kling 4.0/4.5 hero clips |
| `writing-plans`, `subagent-driven-development`, `executing-plans`, `test-driven-development` | skill | local | Disciplined phased TDD execution |
<!-- skills-allowlist:end -->
