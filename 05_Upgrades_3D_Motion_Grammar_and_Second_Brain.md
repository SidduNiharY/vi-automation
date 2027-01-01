# 05 — 3D Composable Motion Grammar, Word-Synced Voice/Captions & Live Second Brain Bridge (Phase 13)

**As of 2027-01-01.** Consolidates the Phase 13 architecture bridging V&I Automation's Phase 12 Cinema Studio with a **composable 3D motion grammar**, **multi-part cutaway `.glb` assets**, **word-synced captions & `+33 ms` causal SFX**, **Mode 1 `agy` CLI → TUF Blender authoring**, and a **live read-only `TechRadarBrain` Second Brain bridge** — while keeping zero new exposed ports, zero new cloud costs, and all `VSEC-01`–`VSEC-40` and `import-linter` contracts green.

> **Research Backing:** [docs/research/2026-12-31-3d-storytelling-video-pipelines-and-skills.md](docs/research/2026-12-31-3d-storytelling-video-pipelines-and-skills.md) · [docs/research/STAGE5_GRAPHRAG_AND_DIAGRAMS.md](docs/research/STAGE5_GRAPHRAG_AND_DIAGRAMS.md) · [docs/research/UPGRADATION_ROADMAP.md](docs/research/UPGRADATION_ROADMAP.md)

---

## 1. Core Phase 13 Pillars

| Pillar | What Ships | Key Files |
|---|---|---|
| **Composable 3D Motion Grammar** | 5 Genre Direction Packs (`medical-anatomy`, `mechanical-engineering`, `space-physics`, `cs-systems-ai`, `history-diorama`) × 22 parameterized 3D Motion Primitives (6 camera + 16 physical) compiled into canonical `beat_manifest.json`. | `src/vi_automation/pipeline/motion_grammar.py`, `scripts/blender_scene_compiler.py` |
| **Multi-Part Cutaway `.glb` Catalog** | 8 beveled, smooth-shaded PBR assemblies (`OuterShell` + `Inner_*` internals) solving the *Hollow-Shell Cutaway Trap* under true animated `BOOLEAN DIFFERENCE` slicing. | `scripts/build_3d_asset_catalog.py`, `data/assets-3d/catalog.json` |
| **Word-Synced Voice, Captions & `+33 ms` Causal SFX** | Offline `faster-whisper` (`small.en`, CPU `int8`) millisecond word timestamps (deterministic syllable fallback), ASS karaoke captions rendered via `libass9` + offline SIL OFL fonts strictly inside `y <= 1248`, and `+33 ms` ("light arrives before sound") causal SFX offset. | `src/vi_automation/media/voice_worker.py`, `foley_mixer.py`, `packages/media-runner/render-worker.mjs`, `infra/docker/requirements-voice.txt`, `Dockerfile.renderer` |
| **Mode 1 Bridge (`agy` CLI → TUF Blender)** | Zero extra LLM API spend: author custom `bpy` animations or manifests with local `agy` CLI on Mac, unload Ollama VRAM (`keep_alive: 0`), execute inside `vi-blender-1` with `--background --factory-startup --disable-autoexec`, fetch midpoint PNGs for visual QA, and promote reusable `.glb` props. | `scripts/agy_tuf_blender_bridge.py`, `scripts/tuf_blender_mcp_tunnel.sh` |
| **Warm 9B Writers' Room & Pure Diagrams** | Keep `qwen3.5:9b` warm across multi-pass generation with guaranteed `keep_alive: 0` unload in `finally:`, error-guided JSON retry, Visual Continuity Bible, pure Pydantic `DiagramSpec`, and pure escaped React `<svg>` `<DiagramView />`. | `src/vi_automation/pipeline/cinema_director.py`, `diagram_spec.py`, `apps/web/components/DiagramView.tsx` |
| **Live Read-Only Second Brain Bridge & Concept Graph** | Read-only `:ro` mount of `TechRadarBrain` vault into `vi-api` via `FilesystemVaultReader` (hard-excluding `Clippings/`, symlinks, `> 200 KB`), offline Postgres `vi_kg_nodes`/`vi_kg_edges` 2-hop concept graph, `GET /v1/episodes/{id}/diagram`, and `GET /v1/graph`. | `compose.jarvis.yaml`, `src/vi_automation/api/app.py`, `src/vi_automation/sourcing/concept_graph.py` |
| **Creator Studio Polish & Mobile PWA** | Global `Cmd+K` Command Palette, installable standalone Tailscale mobile PWA (`manifest.webmanifest`), and Step 2 3D Scene Pack selector in `/create`. | `apps/web/components/CommandPalette.tsx`, `apps/web/public/manifest.webmanifest` |

---

## 2. Mode 1 vs. Mode 2 Authoring Flow

1. **Mode 1 — Frontier Craft ($0 Extra API Spend):**
   - Run `scripts/agy_tuf_blender_bridge.py --check` to verify `agy`, SSH, and `vi-blender-1`.
   - Render a bespoke script or `beat_manifest.json` on `jarvis`'s RTX 3060 with `--render-manifest` / `--render-script` (unloads Ollama VRAM first, enforces `--disable-autoexec`).
   - Promote winning multi-part `.glb` assemblies into the reusable catalog via `--promote-asset`.
   - Optional loopback-only MCP tunnel (`127.0.0.1:9876`): `./scripts/tuf_blender_mcp_tunnel.sh`.
2. **Mode 2 — 100% Autonomous Offline Factory (`jarvis`):**
   - Triggered from `/create` (`studio_style` + `genre_pack` + `render_mode`), compiling `CinemaScriptPlan` → `beat_manifest.json` → `vi-voice` (Kokoro + `faster-whisper`) → `vi-blender` (animated `.mp4` + midpoint PNGs) → `foley_mixer.py` (`+33 ms` causal SFX) → `vi-renderer` (60fps CFR + ASS captions).

---

## 3. Security & Supply-Chain Invariants Preserved

- **`VSEC-01` / `VSEC-02`:** Zero new published ports; `tuf_blender_mcp_tunnel.sh` binds strictly to `127.0.0.1:9876`.
- **`VSEC-06` / `VSEC-36`:** `vi-blender` and `vi-renderer` remain `network_mode: none`; all Blender invocations enforce `--background --factory-startup --disable-autoexec`.
- **`VSEC-16` / `SEC-24`:** `TechRadarBrain` vault is mounted `:ro`, read strictly via `FilesystemVaultReader` (zero `Clippings/`, zero symlinks, `.md <= 200 KB`).
- **`VSEC-24`:** Pure escaped React `<svg>` diagrams and `Cmd+K` palette with zero `dangerouslySetInnerHTML`, zero inline `style={{}}`, and zero external CDNs.
- **`VSEC-30`:** `faster-whisper` (`MIT`) pre-approved in `infra/policy/approved_deps.yaml` and pinned in `infra/docker/requirements-voice.txt`.
- **`VSEC-40`:** Warm 9B sessions always issue `keep_alive: 0` in `finally:` and Mode 1 bridge unloads Ollama before launching Blender.
