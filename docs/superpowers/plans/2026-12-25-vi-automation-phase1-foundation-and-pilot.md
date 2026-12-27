# Phase 1 Implementation Plan — Foundation, Schemas, License Gate & Live Mac Pilot

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Bootstrap the `V&I Automation` monorepo with TechRadarBrain-grade supply-chain and linting gates, define the canonical `StorySpec`, `ChannelProfile`, and `VSEC-39` Commercial License Enforcer, wire Tier-1 (`free_local`) / Tier-2 (`pro_monetized`) adapter `Protocol`s and Antigravity's `vi-director` skill, and produce **one end-to-end verified 9:16 Pilot Short on MacBook Air M4** combining Archify (`v3.3.0`), Nano Banana scene art, HyperFrames (`v0.10.43`), local Kokoro TTS + Parakeet timestamps, and two-pass `-14 LUFS` FFmpeg mastering.

**Architecture:** Python 3.14+ package `vi_automation` (`uv`, Pydantic v2, Ruff, `pytest`, `import-linter`) with strict Protocol boundaries between domain logic and media runners, paired with a pinned Node `v22.21.1` wrapper (`scripts/run_node.sh`) invoking local Archify and HyperFrames plugin CLIs. Cloud AI stays disabled (`VI_ALLOW_CLOUD_AI=false`), and every unit test runs offline against `tests/fakes.py`.

**Tech Stack:** Python `>=3.14`, `uv`, Pydantic v2, PyYAML, Ruff, `pytest`, `import-linter`, Node `v22.21.1`, HyperFrames `v0.10.43`, Archify `v3.3.0`, FFmpeg `8.1.1`.

**Spec:** [01_Idea_Monetization_and_Story_Pipeline.md](../../../01_Idea_Monetization_and_Story_Pipeline.md) · [02_Architecture_Security_and_Networking.md](../../../02_Architecture_Security_and_Networking.md) · [03_Media_Tier_Matrix_and_Plugins.md](../../../03_Media_Tier_Matrix_and_Plugins.md) · [2026-12-25-vi-automation-00-overview.md](2026-12-25-vi-automation-00-overview.md)

---

## Global Constraints

1. Pin Node.js to `22.21.1` (`.nvmrc` + `scripts/run_node.sh`); never rely on default macOS PATH `node v20.19.6`.
2. `VI_ALLOW_CLOUD_AI=false` by default (`VSEC-28`); requesting a Tier 2 cloud adapter while `false` MUST raise `CloudAIDisabledError`.
3. Every external model/media/music dependency MUST pass `VSEC-39` (`validate_commercial_asset()` / `validate_model_license()`): reject `CC-BY-NC`, `CC BY-SA`, `OmniVoice`, `F5-TTS`, `edge-tts`, `MusicGen`, `Pixabay Audio`, `FLUX.1-dev`, `SDXL Turbo`, `Depth Anything V2 Base/Large/Giant`, `Reddit`, `pytrends`, and `Sora 2`.
4. All unit tests run offline via `tests/fakes.py` with zero external HTTP calls or secrets.
5. Every Python dependency must be listed in `infra/policy/approved_deps.yaml` (`VSEC-30`) and verified by `scripts/check_deps.py`.
6. All HyperFrames CLI invocations MUST go through the pinned plugin launcher `node /Users/siddumanju/.gemini/config/plugins/hyperframes/skills/hyperframes/scripts/plugin-cli.mjs` under Node `v22.21.1`, never bare `npx hyperframes`.
7. Mastered pilot MP4 MUST satisfy: `1080×1920`, H.264 `yuv420p`, AAC 48 kHz ≥ 192 kbps, `-movflags +faststart`, EBU R128 `I = -14.0 ± 1.0 LUFS`, `TP ≤ -1.0 dBTP`, captions inside `y ≤ 1248`, and zero `hyperframes check --json --strict --safe-zone shorts` errors.

---

## Review Focus

1. **Silent fallback to NC `musicgen-small` or NC `OmniVoice` when running unauthenticated Tier 1 audio:** Pinned in Task 3 (`test_license_enforcer.py` + `test_adapter_registry.py`) requiring explicit music/voice provider pinning and throwing `BannedLicenseError` on any NC model ID.
2. **Wrong Node.js binary (`v20.19.6` on PATH) causing opaque HyperFrames crashes:** Pinned in Task 1 (`scripts/run_node.sh` version assertion `>= 22.19` + `tests/test_runtime_wrappers.py`).
3. **`StorySpec` missing vertical safe-zone or visual-grammar variety allowing templated slideshow output:** Pinned in Task 2 (`tests/schemas/test_story_spec.py` rejecting single-grammar episodes and captions below `y = 1248` or missing `provenance` fields).
4. **Accidental Tier 2 cloud API activation or secret leakage during Tier 1 runs:** Pinned in Task 4 (`tests/adapters/test_tier_router.py` asserting `CloudAIDisabledError` when `VI_ALLOW_CLOUD_AI=false`) and Task 1 (`gitleaks` + `.gitignore` blocking `secrets/`).
5. **FFmpeg mastering pass accidentally stripping C2PA/IPTC metadata or breaking `faststart` moov placement:** Pinned in Task 5 (`tests/media/test_mastering.py` asserting `-movflags +faststart`, no `-map_metadata -1`, and `-14 LUFS` two-pass filter construction).

---

### Task 1: Repo Scaffold, Node `v22.21.1` Wrapper & Supply-Chain Policy Gates

**Files:**
- Create: `.nvmrc`, `.gitignore`, `pyproject.toml`, `Makefile`, `infra/policy/approved_deps.yaml`, `scripts/run_node.sh`, `scripts/check_deps.py`, `scripts/check_skills.py`, `src/vi_automation/__init__.py`
- Test: `tests/test_runtime_wrappers.py`, `tests/security/test_policy_scripts.py`

**Interfaces:**
- Produces:
  - `scripts/run_node.sh` (resolves Node `>= 22.19`, prefers `~/.nvm/versions/node/v22.21.1/bin/node`, exits non-zero if `< 22.19`)
  - `scripts/check_deps.py` -> `check_approved_deps(pyproject_path: Path, approved_path: Path) -> list[str]`
  - `scripts/check_skills.py` -> `check_agents_allowlist(agents_path: Path) -> list[str]`
  - `make lint`, `make test`, `make security`, `make gate-1`

- [ ] **Step 1: Write the failing tests**
  - Create `tests/test_runtime_wrappers.py` asserting `scripts/run_node.sh -v` exits `0` and stdout starts with `v22.` (or `>= 22.19`).
  - Create `tests/security/test_policy_scripts.py` asserting `check_approved_deps()` returns `[]` for approved deps and flags any unapproved package added to a synthetic `pyproject.toml`, and `check_agents_allowlist()` validates `AGENTS.md` MCP/skills markers.

- [ ] **Step 2: Run tests to verify they fail**
  - Run: `uv run pytest tests/test_runtime_wrappers.py tests/security/test_policy_scripts.py -v`
  - Expected: FAIL (`pyproject.toml` / scripts missing).

- [ ] **Step 3: Create scaffold, `.nvmrc`, `pyproject.toml`, `Makefile`, `approved_deps.yaml`, and scripts**
  - `.nvmrc`: `22.21.1`.
  - `.gitignore`: ignore `secrets/*`, `!secrets/.gitkeep`, `.env`, `data/`, `.archify/`, `.hyperframes/`, `out/`, `.venv/`, `__pycache__/`, `.DS_Store`.
  - `pyproject.toml`: `requires-python = ">=3.14"`, minimal core deps (`pydantic`, `pyyaml`), dev deps (`pytest`, `ruff`, `import-linter`), Ruff config + `import-linter` contract (`[tool.importlinter]` ensuring `vi_automation.schemas` and `vi_automation.compliance` have zero imports from `vi_automation.publisher` or `vi_automation.adapters`).
  - `scripts/run_node.sh` (`chmod +x`): checks `VI_NODE_BIN`, then `~/.nvm/versions/node/v22.21.1/bin/node`, then `node` on PATH; verifies major >= 22 (and if 22, minor >= 19) before `exec`.
  - `scripts/check_deps.py` & `scripts/check_skills.py`: strict allowlist validators exiting `0` on clean and `1` on any unapproved entry.
  - `Makefile`: targets `lint`, `test`, `security`, `gate-1`.

- [ ] **Step 4: Run tests and lint to verify they pass**
  - Run: `uv sync && make lint test`
  - Expected: PASS (`0` errors, Node `v22.21.1` verified).

- [ ] **Step 5: Commit**
  - `git init` (if not yet initialized) and commit: `feat(foundation): scaffold repo, Node 22.21.1 wrapper, and dependency policy gates`

---

### Task 2: Canonical `StorySpec`, `ChannelProfile` & Starter Profile Configs

**Files:**
- Create: `src/vi_automation/schemas/__init__.py`, `src/vi_automation/schemas/profile.py`, `src/vi_automation/schemas/story_spec.py`, `config/profiles/tech_ai_explainers.yaml`, `config/profiles/history_psych_stories.yaml`, `config/profiles/scifi_original_shorts.yaml`
- Test: `tests/schemas/test_story_spec.py`, `tests/schemas/test_profiles.py`

**Interfaces:**
- Produces:
  - `ChannelProfile` (`profile_id`, `display_name`, `language_code`, `niche`, `default_formats`, `allowed_visual_grammars`, `sourcing_mode`, `voice_preset`, `autopublish_enabled: bool = False`)
  - `load_channel_profile(path: Path) -> ChannelProfile`
  - `VisualGrammar(StrEnum)` (`ARCHIFY_CHOREOGRAPHY`, `HYPERFRAMES_KINETIC`, `PARALLAX_25D`, `ARCHIVAL_BROLL`, `AI_VIDEO_CLIP`)
  - `TargetFormat(StrEnum)` (`YOUTUBE_LONG`, `YOUTUBE_SHORT`, `INSTAGRAM_REEL`)
  - `AssetProvenance`, `FactClaim`, `StoryBeat`, `DerivedShortCandidate`, `StorySpec` (`ConfigDict(extra="forbid")`, enforcing `>= 2` distinct `VisualGrammar` values for Shorts and `>= 3` for Long-Form, non-empty provenance/claims for factual profiles, vertical caption safe-zone `y <= 1248`, and explicit `contains_realistic_synthetic_media: bool`)

- [ ] **Step 1: Write the failing tests**
  - `tests/schemas/test_story_spec.py`:
    - `test_valid_longform_with_derived_shorts_parses`
    - `test_rejects_single_visual_grammar_slideshow` (anti-slop invariant)
    - `test_rejects_vertical_caption_below_safe_zone` (`caption_y > 1248`)
    - `test_rejects_extra_fields_and_unverified_claims`
  - `tests/schemas/test_profiles.py`:
    - `test_all_three_starter_profiles_load_with_autopublish_disabled`
    - `test_scifi_profile_is_airgapped_sourcing_mode`

- [ ] **Step 2: Run tests to verify they fail**
  - Run: `uv run pytest tests/schemas/ -v`
  - Expected: FAIL (`ModuleNotFoundError`).

- [ ] **Step 3: Implement `profile.py`, `story_spec.py`, and the 3 YAML starter profiles**
  - Use `StrEnum`, strict `ConfigDict(extra="forbid")`, and `@model_validator(mode="after")` for visual-grammar diversity, safe-zone checks, and Shorts duration warnings (`> 60s` requires `all_audio_claim_free=True`).
  - Write `tech_ai_explainers.yaml`, `history_psych_stories.yaml`, and `scifi_original_shorts.yaml` matching `01_Idea_Monetization_and_Story_Pipeline.md §2` (`language_code: "en-US"`, `autopublish_enabled: false`).

- [ ] **Step 4: Run tests to verify they pass**
  - Run: `uv run pytest tests/schemas/ -v && make lint`
  - Expected: PASS.

- [ ] **Step 5: Commit**
  - `feat(schemas): add canonical StorySpec, ChannelProfile models, and 3 starter configs`

---

### Task 3: Commercial License, Content ID & Anti-Template Enforcer (`VSEC-39`)

**Files:**
- Create: `src/vi_automation/compliance/__init__.py`, `src/vi_automation/compliance/licenses.py`, `src/vi_automation/compliance/rotation.py`, `scripts/check_licenses.py`
- Test: `tests/compliance/test_license_enforcer.py`, `tests/compliance/test_rotation_ledger.py`

**Interfaces:**
- Consumes: `AssetProvenance`, `StorySpec`, `VisualGrammar` from `vi_automation.schemas.story_spec`
- Produces:
  - `BannedLicenseError(ValueError)`
  - `validate_model_license(model_id: str, license_code: str) -> None`
  - `validate_asset_provenance(asset: AssetProvenance) -> None`
  - `validate_story_spec_compliance(spec: StorySpec) -> list[str]` (hard-raises `BannedLicenseError` on violations, returns required attribution lines)
  - `check_visual_grammar_rotation(candidate_seq: list[VisualGrammar], recent_sequences: list[list[VisualGrammar]], window: int = 5) -> None`

- [ ] **Step 1: Write the failing tests**
  - `tests/compliance/test_license_enforcer.py`:
    - Parametrized test proving EVERY banned model/source (`k2-fsa/OmniVoice`, `F5-TTS`, `edge-tts`, `facebook/musicgen-small`, `pixabay_audio`, `FLUX.1-dev`, `sdxl-turbo`, `depth-anything-v2-base`, `depth-anything-v2-large`, `sora-2`, `reddit_free`, `pytrends`) raises `BannedLicenseError`.
    - Test proving `CC-BY-SA-4.0` (`share_alike_required=True`) raises `BannedLicenseError`, while `CC0`, `PDM`, `Apache-2.0`, `MIT`, `CC-BY-4.0`, `US-GOV-PD`, `PEXELS`, `ORIGINAL` pass and emit formatted attribution lines where `attribution_required=True`.
    - Test proving a Short `> 60s` with any unverified audio track raises `BannedLicenseError`.
  - `tests/compliance/test_rotation_ledger.py`:
    - Test proving repeating the exact `VisualGrammar` sequence of any of the last 5 episodes raises `TemplateRepetitionError`.

- [ ] **Step 2: Run tests to verify they fail**
  - Run: `uv run pytest tests/compliance/ -v`
  - Expected: FAIL.

- [ ] **Step 3: Implement `licenses.py`, `rotation.py`, and `scripts/check_licenses.py`**
  - Encode exact allowlist and denylist sets from `03_Media_Tier_Matrix_and_Plugins.md §2` with case-insensitive normalized matching.

- [ ] **Step 4: Run tests to verify they pass**
  - Run: `uv run pytest tests/compliance/ -v && make lint`
  - Expected: PASS.

- [ ] **Step 5: Commit**
  - `security(compliance): enforce VSEC-39 commercial license, Content ID, and anti-template rotation gates`

---

### Task 4: Dual-Tier Adapter Protocols, Tier Router (`VSEC-28`) & Deterministic Test Fakes

**Files:**
- Create: `src/vi_automation/adapters/__init__.py`, `src/vi_automation/adapters/protocols.py`, `src/vi_automation/adapters/router.py`, `tests/fakes.py`
- Test: `tests/adapters/test_tier_router.py`

**Interfaces:**
- Consumes: `StorySpec`, `ChannelProfile`, `validate_model_license`
- Produces:
  - `CloudAIDisabledError(PermissionError)`
  - Protocols: `ScriptEngine`, `DiagramVideoEngine`, `VoiceEngine`, `AlignmentEngine`, `MusicEngine`, `ImageEngine`, `MotionClipEngine`, `CompositorEngine`, `QAEvaluator`, `Publisher`
  - `AdapterConfig(allow_cloud_ai: bool = False, tier: Literal["free_local", "pro_monetized"] = "free_local", ...)`
  - `resolve_tier_adapters(config: AdapterConfig) -> AdapterBundle`
  - Complete offline fake implementations in `tests/fakes.py`

- [ ] **Step 1: Write the failing tests**
  - `tests/adapters/test_tier_router.py`:
    - `test_default_config_selects_free_local_tier_and_blocks_cloud`
    - `test_requesting_pro_monetized_with_allow_cloud_ai_false_raises_CloudAIDisabledError`
    - `test_requesting_pro_monetized_with_allow_cloud_ai_true_selects_cloud_stubs`
    - `test_tier_router_validates_every_configured_model_against_vsec39`

- [ ] **Step 2: Run tests to verify they fail**
  - Run: `uv run pytest tests/adapters/ -v`
  - Expected: FAIL.

- [ ] **Step 3: Implement `protocols.py`, `router.py`, and `tests/fakes.py`**
  - Ensure `AdapterConfig` reads `VI_ALLOW_CLOUD_AI` (strictly `false` unless explicitly `"true"`), validates every configured model ID through `validate_model_license()`, and never imports cloud SDKs when `allow_cloud_ai=False`.

- [ ] **Step 4: Run tests to verify they pass**
  - Run: `uv run pytest tests/adapters/ -v && make lint`
  - Expected: PASS.

- [ ] **Step 5: Commit**
  - `feat(adapters): define dual-tier media protocols, fail-closed VSEC-28 router, and offline fakes`

---

### Task 5: Local Media Runners (Archify, HyperFrames, EBU R128 Mastering & `ffprobe` Validator)

**Files:**
- Create: `src/vi_automation/media/__init__.py`, `src/vi_automation/media/archify_runner.py`, `src/vi_automation/media/hyperframes_runner.py`, `src/vi_automation/media/mastering.py`, `src/vi_automation/media/qa_probe.py`
- Test: `tests/media/test_runners.py`, `tests/media/test_mastering.py`

**Interfaces:**
- Consumes: `scripts/run_node.sh`, `StorySpec`
- Produces:
  - `build_archify_video_cmd(choreography_json: Path, output_mp4: Path, fps: int = 60) -> list[str]` & `render_archify_clip(...) -> Path`
  - `build_hyperframes_cmd(subcommand: list[str], plugin_cli: Path) -> list[str]` (always uses `scripts/run_node.sh` + pinned `plugin-cli.mjs`, never bare `npx`)
  - `build_loudnorm_pass1_cmd(input_mp4: Path) -> list[str]` & `build_loudnorm_pass2_cmd(input_mp4: Path, output_mp4: Path, measured: LoudnormStats) -> list[str]` (uses `-c:v copy`, `I=-14:TP=-1.0:LRA=11`, AAC 48 kHz 192k, `-movflags +faststart`, and NEVER `-map_metadata -1`)
  - `validate_rendered_mp4(mp4_path: Path, expected_width: int, expected_height: int, max_duration_s: float) -> MediaProbeReport`

- [ ] **Step 1: Write the failing tests**
  - `tests/media/test_runners.py`: verifies exact argv construction for Archify `story video` and HyperFrames `check --json --strict --safe-zone shorts` / `render --quality looks`, asserting `scripts/run_node.sh` is always `argv[0]` and `plugin-cli.mjs` is used.
  - `tests/media/test_mastering.py`: verifies two-pass EBU R128 filter string, `-c:v copy`, `-movflags +faststart`, absence of `-map_metadata -1`, and `MediaProbeReport` rejection of wrong resolution, non-48 kHz audio, or out-of-range LUFS.

- [ ] **Step 2: Run tests to verify they fail**
  - Run: `uv run pytest tests/media/ -v`
  - Expected: FAIL.

- [ ] **Step 3: Implement `archify_runner.py`, `hyperframes_runner.py`, `mastering.py`, and `qa_probe.py`**
  - Use `subprocess.run(..., shell=False, check=True)` exclusively (zero `shell=True`).

- [ ] **Step 4: Run tests to verify they pass**
  - Run: `uv run pytest tests/media/ -v && make lint`
  - Expected: PASS.

- [ ] **Step 5: Commit**
  - `feat(media): add pinned Archify/HyperFrames runners, EBU R128 mastering, and ffprobe QA`

---

### Task 6: Antigravity `vi-director` Skill & End-to-End Live 9:16 Pilot Short on Mac M4

**Files:**
- Create: `.antigravity/skills/vi-director/SKILL.md`, `examples/pilot-short/story_spec.json`, `examples/pilot-short/archify-choreography.json`, `examples/pilot-short/hyperframes/` (root `index.html` + `compositions/*.html`)
- Test: Live verification run (`make gate-1` + real Mac M4 render → `out/pilot-short-9x16.mp4`)

**Interfaces:**
- Consumes: `StorySpec`, `validate_story_spec_compliance`, `archify_runner`, `hyperframes_runner`, `mastering`, `qa_probe`
- Produces:
  - Reusable `.antigravity/skills/vi-director/SKILL.md` guiding Antigravity through Tier-1 zero-cost end-to-end production (Research → `StorySpec` → License Gate → Nano Banana art + Archify 1080p60 clip + Kokoro TTS + Parakeet timestamps → HyperFrames composition → `check --strict` + `snapshot --review` → `-14 LUFS` mastering → Canva thumbnail → Dry-run export package).
  - Verified live rendered `out/pilot-short-9x16.mp4` (`1080×1920`, ~30–45s, Tech & AI Visual Explainer profile).

- [ ] **Step 1: Author `.antigravity/skills/vi-director/SKILL.md`**
  - Encode the full Tier-1 zero-cost production loop, citing `AGENTS.md` rules, Node `v22.21.1`, `VSEC-39` license checks, anti-template visual diversity, and synthetic-media disclosure metadata.

- [ ] **Step 2: Author and validate `examples/pilot-short/story_spec.json`**
  - Validate via Python CLI: `uv run python -m vi_automation.compliance.validate examples/pilot-short/story_spec.json`
  - Expected: PASS (`>= 3` visual grammars: Archify choreography + Nano Banana illustrated 2.5D scene + HyperFrames kinetic typography/captions; `VSEC-39` clean).

- [ ] **Step 3: Render live Archify 1080p60 clip, Nano Banana scene art, and local Kokoro TTS + Parakeet timestamps on Mac M4**
  - Render `archify-choreography.json` → `examples/pilot-short/hyperframes/assets/archify-clip.mp4`.
  - Generate 1 bespoke scene illustration via Antigravity `image-generator` (Nano Banana) → `assets/scene-hero.png`.
  - Generate local Apache 2.0 Kokoro narration + Parakeet word timestamps via HyperFrames `media-use` (explicitly pinning `provider: kokoro` and claim-free SFX/CC0 BGM — never `musicgen-small`).

- [ ] **Step 4: Assemble HyperFrames `9:16` composition, run automated QA, render, master, and visually inspect**
  - Run `scripts/run_node.sh <HF_CLI> check examples/pilot-short/hyperframes --json --strict --frame-check --safe-zone shorts` → expect `0` errors.
  - Run `scripts/run_node.sh <HF_CLI> snapshot examples/pilot-short/hyperframes --review --json` and inspect generated review sheets with `read_file`.
  - Run `scripts/run_node.sh <HF_CLI> render examples/pilot-short/hyperframes --gpu --quality looks -o out/pilot-raw.mp4`, then two-pass EBU R128 mastering → `out/pilot-short-9x16.mp4`.
  - Run `validate_rendered_mp4(Path("out/pilot-short-9x16.mp4"), 1080, 1920, 60.0)` → expect PASS (`-14.0 ± 1.0 LUFS`, `faststart=True`, `yuv420p`, `48000 Hz`).

- [ ] **Step 5: Run full `make gate-1` and commit**
  - Run: `make gate-1`
  - Expected: ALL checks green (Ruff, `lint-imports`, pytest, `check_deps.py`, `check_skills.py`, `check_licenses.py`, Gitleaks).
  - Commit: `feat(pilot): add vi-director skill and verified Tier-1 9:16 pilot Short pipeline`
