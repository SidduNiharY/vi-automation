# TechRadar Brain — Master Upgradation Roadmap (Post-Live Evolution)

> **Baseline:** `develop` @ `e61dfde` — **21/21 Docker services live & healthy** on ASUS TUF A15 (`jarvis`, RTX 3060 Laptop 6 GB VRAM, Tailscale HTTPS `https://jarvis.tail3f5210.ts.net`, Telegram bots `@siddu_techradar_bot` & `@siddu_tr_alerter_bot`).
>
> **Core Architectural Constraint:** Every upgrade preserves TechRadar Brain's **100% local-first, zero-cloud-data-leakage posture**, fits cleanly within **6 GB VRAM** (sequential single-model GPU scheduling + CPU audio), and maintains all **68 security controls (`SEC-01`–`SEC-68`)**, **9 `import-linter` contracts**, and **50/50 Compose policy tests**.

---

## Linked Deep-Dive Blueprints & Research

| Document | Scope |
|---|---|
| [docs/STAGE5_GRAPHRAG_AND_DIAGRAMS.md](STAGE5_GRAPHRAG_AND_DIAGRAMS.md) | Offline PostgreSQL GraphRAG (`0018_add_knowledge_graph.py`), 2-hop recursive CTE, `DiagramSpec`, and `/graph` FSRS mastery map |
| [docs/research/2026-12-30-agent-harness-and-rl-self-improvement.md](research/2026-12-30-agent-harness-and-rl-self-improvement.md) | Primary-source audit of TechRadar's Dual-LLM / CaMeL harness, 7 concrete SLM bugfixes, and RL/GEPA self-improvement on 6 GB VRAM |
| [docs/research/2026-12-31-3d-storytelling-video-pipelines-and-skills.md](research/2026-12-31-3d-storytelling-video-pipelines-and-skills.md) | Zack D. Films–style 3D explainer architecture: Mode 1 (`agy` CLI → TUF Blender, \$0 API spend) + Mode 2 (`gemma4:12b` + Composable Genre & 3D Motion Grammar) |
| [docs/TUF_GO_LIVE.md](TUF_GO_LIVE.md) | Production deployment runbook for ASUS TUF (`jarvis`) |

---

## Roadmap Summary (All 6 Upgradation Pillars)

| # | Pillar | Priority | Status | Effort | Primary Impact |
|---|---|---|---|---|---|
| **1** | [AI Brain & Self-Improving Agent Harness](#pillar-1--ai-brain--self-improving-agent-harness) | P0 | Planned | 2–3 PRs | Smarter, faster, self-improving 2B–4B local SLMs + zero silent bugs |
| **2** | [Jarvis Live Voice & Instant Intelligence](#pillar-2--jarvis-live-voice--instant-intelligence) | P0 | Partial (PR #45 live) | 2 PRs | Sub-second voice latency + live Jarvis wired to RAG vault & skills |
| **3** | [Learning, GraphRAG & Active Study](#pillar-3--learning-graphrag--active-study) | P1 / Future | Partial (SVG diagrams live) | 3–4 PRs | Live `/library` tracker, Active Study Autopilot, handwritten OCR; GraphRAG deferred to Shared Second Brain architecture (§7) |
| **4** | [3D Storytelling Explainer Studio (Mode 1 + Mode 2)](#pillar-4--3d-storytelling-explainer-studio-mode-1--mode-2) | P2 | Designed | 3 PRs | Topic-customized 3D study reels using TUF RTX 3060 Blender (OptiX/EEVEE) |
| **5** | [UI/UX Polish & Mobile Experience](#pillar-5--uiux-polish--mobile-experience) | P1 | Partial (`/ask`, `/jarvis`, `/models` live) | 2 PRs | Unified Midnight Aurora Glass design system, `Cmd+K` palette, mobile PWA |
| **6** | [TUF Reliability, Quiet Security & `v1.0` Release](#pillar-6--tuf-reliability-quiet-security--v10-release) | P0 | Partial | 1 PR + Host config | 24/7 awake server, zero false-positive Telegram alerts, tagged `v1.0` on `main` |
| **7** | [Future Upgradation: Cross-Project Second Brain & Shared GraphRAG](#pillar-7--future-upgradation-cross-project-second-brain--shared-graphrag) | Future | Deferred by Design | TBD | Avoid building GraphRAG twice across `TechRadarBrain` and the separate future `techradar` Second Brain project |

---

## Pillar 1 — AI Brain & Self-Improving Agent Harness

*Full primary-source analysis: [docs/research/2026-12-30-agent-harness-and-rl-self-improvement.md](research/2026-12-30-agent-harness-and-rl-self-improvement.md).*

### 1.1 Immediate Harness Bugfixes (Highest ROI for 2B–4B SLMs)
1. **Forward `think: false` in `LiteLLMCompleter`** ([src/techradar/llm/litellm.py](../src/techradar/llm/litellm.py)): `infra/models/roles.yaml` sets `think: false` on all 5 roles, but `litellm.py` does not forward it to Ollama — risking `qwen3.5:4b` burning `ROUTER_MAX_TOKENS=256` inside `<think>` tags before emitting JSON.
2. **Error-guided JSON self-correction in `complete_json()`** ([src/techradar/llm/client.py](../src/techradar/llm/client.py)): Pass sanitized Pydantic `ValidationError` field feedback on retry attempt 2 instead of resending an identical prompt blindly.
3. **Wire `style_examples` & `store_liked()`** ([src/techradar/profile/examples.py](../src/techradar/profile/examples.py) → [src/techradar/worker/ask_flow.py](../src/techradar/worker/ask_flow.py) & `bot/feedback_callbacks.py`): Activate the already-built `SEC-48`-compliant few-shot personalization loop so thumbs-up answers immediately teach your preferred explanation style.
4. **Strengthen RAG faithfulness verification** ([src/techradar/rag/answer.py](../src/techradar/rag/answer.py)): Upgrade `check_citations()` beyond `[C#]` index bounds to verify verbatim quote overlap / claim grounding (matching `pipeline/verify.py`).
5. **Fix `min_score` drop on `run_web_ask()` retry** ([src/techradar/worker/ask_flow.py](../src/techradar/worker/ask_flow.py)): Preserve per-book tuned `min_score` during the `rewrite=True, expand=True` fallback path.
6. **Simplify Jarvis 11-branch `RouterOut` schema** ([src/techradar/jarvis/router.py](../src/techradar/jarvis/router.py)): Two-stage intent classification → tight per-skill argument schema so 4B GBNF constrained decoding stops failing nested `model_validator` rules.

### 1.2 Local Model Roster & Reranker Readiness (TUF RTX 3060)
- Pull `gemma4:12b-it-qat` on TUF for the `night` role (deep synthesis, nightly GraphRAG extraction, prompt evolution, Mode 2 3D Creative Director).
- Mount offline `BAAI/bge-reranker-v2-m3` weights at `/opt/models/reranker` to upgrade from `LexicalFallbackReranker` to full cross-encoder semantic reranking on CPU (0 GB VRAM).
- Seed `techradar.model_registry` and `techradar.model_tests` so `/models` displays verified live benchmark cards alongside the per-task SLM selector.

### 1.3 Non-Parametric Self-Improvement & RLVR (0 GB Training VRAM)
- **Stage 1 (Reflexion Episodic Memory):** Feed sanitized failure summaries from `regression_cases` and `practice/mistakes.py` into bounded, owner-curated prompt tips (`SEC-48`/`SEC-49`).
- **Stage 2 (GEPA / MIPROv2 Reflective Prompt Evolution):** Run nightly on `gemma4:12b-it-qat` against `evals/sets/`, `BookEval`, and `regression_cases` using strictly **Verifiable Rewards (RLVR)** — exact citation bounds, Pydantic JSON validity, `BookEval` Recall@5, and zero-regression pass rate. Outperforms weight-level GRPO by 6–10% with 35× fewer rollouts and zero VRAM training overhead.
- **Stage 3 (Month 6+ Conditional Offline QLoRA ORPO / Reference-Free DPO):** Only after ≥6 months of owner-verified data (`05_Architecture.md` §8), train short-context (`seq_len <= 1024`, ~4.7–5.3 GB peak VRAM) 4-bit adapters offline, merge on CPU to GGUF `Q4_K_M`, and gate via `bench_job` + typed `<role>:<tag>` confirmation (`SEC-23`, `SEC-30`). *(Online GRPO is explicitly ruled out on 6 GB VRAM.)*

---

## Pillar 2 — Jarvis Live Voice & Instant Intelligence

*Status: Real-time WebRTC audio, click-unlocked 24 kHz Kokoro DataChannel playback, non-destructive VAD, Live Subtitles (CC), and per-session SLM picker shipped in PR #45.*

### 2.1 Sub-Second STT on TUF GPU (`faster-whisper` CUDA `int8_float16`)
- Currently `faster-whisper` runs on CPU (`int8`, ~1.5–2.5 s transcription latency).
- Load `faster-whisper-small.en` in CUDA `int8_float16` (~0.7–0.9 GB VRAM), which coexists comfortably alongside `qwen3.5:4b` (3.3 GB) or `gemma4:e2b-it-qat` (4.3 GB) inside 6 GB VRAM, cutting STT latency to **~200–350 ms**.

### 2.2 Bridge Live Voice (`voice-live`) to Your RAG Vault & Jarvis Skills
- Today, `voice_live/webrtc_peer.py` streams directly to Ollama without calling `jarvis/router.py` or searching your indexed books/notes.
- Wire `voice_live/webrtc_peer.py` through the already-built `ApiVoiceClient` UDS bridge (`voice_live/jarvis_mode.py`) → `jarvis/router.py` + `jarvis/turn.py` while keeping fast conversational streaming:
  - **Voice queries about your vault** automatically retrieve cited chunks via `tr_ro` and stream spoken answers + live Mermaid/SVG visuals to the `/jarvis` screen.
  - **Voice commands** (*"What's my study plan today?"*, *"Quiz me on GATE OS"*, *"Add revision task"*) invoke the 10 fixed skills with `SEC-45` content-blind routing and `SEC-46`/`SEC-56` spoken confirmation tickets.

### 2.3 Distributed Postgres `gpu_lease` Coordination
- Connect `voice_live`'s in-memory `GpuLeaseCoordinator` to the Postgres `gpu_lease` table (`src/techradar/db/models.py`) and check it before background `llm` / `night` worker jobs acquire Ollama — preventing mid-conversation VRAM swaps or latency spikes.

---

## Pillar 3 — Learning, GraphRAG & Active Study

*Detailed GraphRAG database/retrieval spec: [docs/STAGE5_GRAPHRAG_AND_DIAGRAMS.md](STAGE5_GRAPHRAG_AND_DIAGRAMS.md).*

### What Already Exists vs. What Pillar 3 Unlocks

| Capability | Already Built in Codebase | Missing / Upgraded in Pillar 3 |
|---|---|---|
| **Retrieval & Visual Answers** | Hybrid `pgvector` + `tsvector` RRF (`rag/retrieve.py`), pure-SVG `InteractiveDiagram` / `AnswerConceptMap` / `LivePipelineGraph` in `/ask` (PR #34) | **Offline Postgres GraphRAG** (`kg_nodes` + `kg_edges`, 2-hop recursive CTE, RRF merge), strict citation-linked `DiagramSpec` (`rag/diagram.py`), interactive **`/graph` Mastery Map** |
| **Library Ingestion** | Hardened upload (`POST /v1/library/uploads`), ClamAV, no-network Docling parser, chunking, `bge-m3` embeddings | **Live Ingestion Pipeline Tracker** (real-time stage-by-stage progress, page/chunk counters, error/quarantine visibility, auto-refresh) |
| **Active Study & Exams** | Quote-checked chapter flashcards (`practice/chapter_cards.py`), FSRS-6 + optimizer (`practice/fsrs.py`, `optimizer.py`), `TopicMastery` (`profile/mastery.py`), GATE/Govt syllabus/PYQ/mock modules (`exams/`) | **Closed-Loop Active Study Autopilot**: auto-link uploaded chapters ↔ syllabus topics ↔ PYQs ↔ mistakes; 1-click weak-node remediation sessions from `/graph` & `/today`; cross-book prerequisite detection |
| **Handwritten Notes & Whiteboards** | Sandboxed `reencode_image()` + RapidOCR (`parser/image.py`) for mock screenshots (`bot/mock_intake.py`) | **Handwritten Notes & Whiteboard Vision Capture**: Telegram/Web photo drop → ClamAV + no-network PNG re-encode → `Role.VISION` (`qwen3.5:4b`) Markdown + KaTeX math extraction → vault note + graph edges |

### Pillar 3 Sub-Components (4 Modules)
1. **P3.1 — Offline Postgres GraphRAG (`0018_add_knowledge_graph.py` + `night/graph_extract.py` + `rag/graph_retrieve.py`):**
   - Zero new Docker containers, zero new dependencies (`SEC-52`), zero reader tool bindings (`SEC-16`/`SEC-22`), `tr_ro` read-only / `tr_bot` zero-access (`SEC-50`).
   - Deterministic zero-LLM structural edges (`library_docs → library_chapters [part_of]`, `syllabus ↔ pyqs/flashcards [tested_in]`, existing `chains`/`timelines`) + single-chunk SLM concept/formula/causal extraction (`explains`, `depends_on`, `causes`, `contrasts_with`, `relates_to`).
   - Bounded 2-hop SQL recursive CTE (`<50 ms`, `flagged = FALSE` taint isolation) merged with vector + BM25 hits via RRF inside the existing `MAX_EXCERPTS = 6` / `8,192`-token budget (`SEC-41`).
2. **P3.2 — Interactive `/graph` FSRS Mastery Map & Citation-Linked Diagrams:**
   - Read-only `GET /v1/graph?q=&goal=&doc_id=&hops=2` enriched with live `TopicMastery` (`mastered` = emerald, `exam_ready` = cyan, `learning` = amber, `weak/mistake-heavy` = rose, `new` = zinc).
   - Pure React `<svg>` explorer (zero `dangerouslySetInnerHTML`, zero CDNs, `SEC-28`-compliant) with track/book filters, clickable node inspector drawer (linked chapters, prerequisites, weak PYQs, 1-click **"Study This Node"** / **"Ask Jarvis"** / **"Practice Cards"**).
   - Optional `rag/diagram.py` strict `DiagramSpec` endpoint (`POST /v1/answers/{id}/diagram`) linking diagram nodes directly to `[C1..C6]` citations.
3. **P3.3 — Live `/library` Ingestion Pipeline Tracker:**
   - Expose per-document ingestion phase telemetry (`queued → av_scan → parsing → chunking → embedding → graph_extract → ready | quarantined | failed`), page/chunk counts, and ETA via `GET /v1/library/docs` (read-only `tr_ro`).
   - Live auto-polling progress stepper on `/library` (Midnight Aurora Glass cards) so uploading a 300-page textbook gives immediate visual feedback instead of a static badge.
4. **P3.4 — Active Study Autopilot & Handwritten Vision Capture:**
   - **Auto-Study Kickstart:** Optional toggle on upload/parse completion to auto-map chapters to GATE/Govt-Bank syllabus nodes and pre-stage quote-checked flashcards & chapter summaries without manual clicking.
   - **Weak-Prerequisite Remediation Loop:** Surface *"Your missed GATE/Bank questions trace back to 2 weak prerequisite concepts"* on `/today` and `/graph`, launching a focused 10-minute drill (recap → PYQs → FSRS cards).
   - **Handwritten Notes & Whiteboard Capture:** Accept photos via Telegram (`note` caption or `/note`) and `/library` web dropzone → ClamAV + `network_mode: none` `reencode_image()` (`SEC-06`/`SEC-57`) → `Role.VISION` (`qwen3.5:4b`) extracts clean Markdown + KaTeX formulas → deterministic writer saves to vault → indexed into `chunks` & `kg_nodes`.

---

## Pillar 4 — 3D Storytelling Explainer Studio (Mode 1 + Mode 2)

*Full primary-source audit & Blender blueprint: [docs/research/2026-12-31-3d-storytelling-video-pipelines-and-skills.md](research/2026-12-31-3d-storytelling-video-pipelines-and-skills.md) (§6).*

### 4.1 Shared TUF 3D Render Engine (RTX 3060 OptiX / EEVEE Next)
- Install headless **Blender LTS** on TUF (`jarvis`), invoke strictly with `--background --factory-startup --disable-autoexec` (preventing `.blend` script execution), and call `free_gpu()` before rendering so Ollama releases VRAM cleanly (0 GB conflict).
- Pair with existing local **CPU Kokoro-82M TTS + Faster-Whisper word-level timestamps** (0 GB VRAM) + FFmpeg caption/foley muxing.
- Curated local `.glb` / `.blend` prop library (NIH 3D anatomy, Poly Haven, Sketchfab CC0, procedural Build123d mechanical/CS structures) with multi-part assemblies to avoid the "Hollow-Shell Cutaway Trap".

### 4.2 Mode 1 — Frontier Quality at \$0 Extra LLM API Spend (`agy` CLI → TUF Blender Bridge)
- Run locally installed **`agy` CLI** (`/Users/siddumanju/.local/bin/agy`) on your Mac to author custom `bpy` animations, complex shaders, and bespoke physics simulations using frontier models under your existing Antigravity plan.
- Connect over Tailscale SSH (`127.0.0.1:9876` loopback tunnel or headless `bpy` sync) to render on TUF's RTX 3060 GPU.
- Every custom 3D motion primitive perfected in Mode 1 is promoted into Mode 2's reusable library.

### 4.3 Mode 2 — 100% Offline TUF Automation with Composable Genre & 3D Motion Grammar
- **Two-SLM Pipeline (zero `bpy` syntax crashes):**
  - **`gemma4:12b-it-qat` (Creative Director):** Outputs strict `StoryPlan` JSON picking genre, camera choreography, cutaway timing, prop roles, and motion primitives per 1.5–3.0 s narration beat.
  - **`qwen3.5:4b` (Fast Schema Validator & Timing Guard):** Validates prop IDs, beat durations, and camera bounds before deterministic Python compiles the `bpy` scene.
- **Not Boring Rigid Templates — Composable 3D Motion Grammar:**
  - **5 Genre Direction Packs** (Medical/Anatomical Cutaway, Mechanical/Engineering Exploded, CS/Systems Data-Flow, Historical/Geo Tactical Map, Physics/Math Macro).
  - **20–25 Parameterized 3D Motion Primitives** (animated Boolean slice plane, spline particle stream, concentric explode/reassemble, spring-damped pop-in, macro camera dive, thermal/emissive pulse, orbital focus rack, etc.) mixed freely per topic and narration beat.
- **Study Reels Gallery in `apps/web`:** Browse, watch, and replay generated 30–60 s 3D topic explainers inside `/library` or `/reels`.

---

## Pillar 5 — UI/UX Polish & Mobile Experience

### 5.1 Complete Midnight Aurora Glass Theme Rollout
- Upgraded so far: `/ask`, `/jarvis`, `/models` (plus shared shell/cards).
- Upgrade remaining screens to the unified Midnight Aurora Glass visual system with zero `SEC-28` CSP regressions and zero Axe critical/serious accessibility violations:
  - `/today`, `/library`, `/practice`, `/exams`, `/progress`, `/world`, `/security`, `/profile`, `/settings`, `/quarantine`, and new `/graph`.

### 5.2 Global `Cmd+K` Command Palette
- Instant keyboard launcher anywhere in the web app: jump to any screen, search vault books/concepts (`GET /v1/graph` / `/ask`), start Jarvis live voice, switch active SLM role, or trigger a quick study quiz.

### 5.3 Installable Tailscale Mobile PWA
- Add `manifest.webmanifest`, app icons, touch-friendly bottom navigation bar, and safe mobile viewport polish so you can **"Add to Home Screen"** on iPhone/Android over Tailscale (`https://jarvis.tail3f5210.ts.net`) for one-tap Jarvis voice, flashcards, and Knowledge Map review anywhere.

---

## Pillar 6 — TUF Reliability, Quiet Security & `v1.0` Release

### 6.1 24/7 Unattended TUF Server Hardening (Host Commands)
- Mask Ubuntu auto-suspend/hibernation so `jarvis` never drops off Tailscale overnight:
  ```bash
  sudo systemctl mask sleep.target suspend.target hibernate.target hybrid-sleep.target
  ```
- Persist static `enp2s0` LAN IP/gateway via NetworkManager (`nmcli`) so reboots never lose default internet route.

### 6.2 Silence Final Benign Host Security Alerts (Without Weakening Controls)
- Allowlist two verified benign host runtime behaviors in Falco / GPU alerter rules (keeping all real intrusion alerts active):
  - `/usr/lib/ollama/llama-server` (Ollama's legitimate GPU worker process)
  - `/root/.nv/ComputeCache` (NVIDIA CUDA JIT kernel cache writes)

### 6.3 Full Gate Audit & `v1.0` Production Release
- Run full phase validation (`make lint`, `make test`, `make security`, `uv run --no-sync lint-imports`, `tests/security/test_compose_policy.py`, `make gate-1`..`make gate-12` verification).
- Open release PR from `develop` → `main` and tag **`v1.0.0`** once all live TUF checks and Pillar 1–6 milestones are verified.

---

## Pillar 7 — Future Upgradation: Cross-Project Second Brain & Shared GraphRAG

> **Decision Logged (2026-12-31):** Because a separate **`techradar`** project is planned as a future Second Brain, **do NOT build and maintain GraphRAG twice** across two separate repositories. Splitting a knowledge graph across two apps doubles engineering/maintenance overhead and fragments personal memory across isolated graphs.

### Architectural Options to Decide When Ready to Build

| Strategy | Best Fit | Architecture | Key Benefit |
|---|---|---|---|
| **Option A — Single TUF Brain Backend (API / MCP)** *(Recommended if both are personal)* | Both apps serve your own personal learning & memory on/via ASUS TUF | Build GraphRAG **once** inside `TechRadarBrain` on TUF and expose versioned endpoints (`/v1/graph`, `/v1/ask`, `/v1/ingest`, or a loopback/Tailscale MCP server). The future `techradar` project consumes it as a thin client/frontend. | 100% unified personal memory across apps; zero duplicate 6 GB VRAM contention; zero copy-pasted code. |
| **Option B — Standalone Reusable `graphrag` Package** | The future `techradar` project is a standalone product, public/open-source repo, or different deployment target | Build GraphRAG as a small, framework-agnostic Python package (`techradar-graphrag`) completely decoupled from Telegram/Exams/Voice, imported via pinned dependency (`SEC-52`) in both repos. | Fix or upgrade GraphRAG once and both projects inherit it, even with separate DBs, servers, or LLM backends. |
| **Option C — Consolidate Into One Unified Brain** | The separate `techradar` repo is an earlier prototype or personal v2 idea | Evolve live `TechRadarBrain` directly instead of splitting solo development effort across two overlapping Second Brain codebases. | Maximum velocity; reuses all 12 built phases, 68 `SEC-*` controls, live TUF infra, FSRS-6, and Jarvis voice. |

### Clean Decoupled Interface Contract (Required for Both Option A & Option B)
When we build GraphRAG in the future, isolate it behind **3 clean, reusable interfaces** so it never gets tangled into app-specific routes or bots:
1. **`GraphStore`**: Postgres `kg_nodes` + `kg_edges` schema (migration `0018_add_knowledge_graph.py`), least-privilege `tr_ro` read / `tr_app` write roles (`SEC-50`), taint filtering (`flagged = FALSE`), and bounded 2-hop recursive SQL CTE (`<50 ms`).
2. **`GraphExtractor`**: Takes any sanitized text chunk + any `Completer` LLM protocol (local Ollama `qwen3.5:4b` / `gemma4:12b-it-qat`, or cloud in external apps) → outputs strictly validated, link-free nodes & edges (`NoLinks`, deterministic slug deduplication).
3. **`GraphRetriever`**: Takes any query + hybrid vector/BM25 hits → fuses 2-hop graph neighbors via Reciprocal Rank Fusion (RRF) and returns bounded context chunks (`MAX_EXCERPTS = 6`, `<= 8,192` tokens per `SEC-41`) plus mastery-annotated subgraph JSON for `/graph` or any external UI.

### What Can Still Be Built Now in Pillar 3 Without Duplicating GraphRAG
Even while GraphRAG itself is parked under Future Upgradation (§7), the remaining Pillar 3 learning upgrades are **100% specific to `TechRadarBrain` and safe to build anytime without duplicating work**:
- **Live `/library` Ingestion Pipeline Tracker** (real-time Upload → ClamAV → Parser → Chunk/Embed → Ready progress).
- **Active Study Autopilot** (auto-kickstarting chapter flashcards & linking chapters to GATE/Govt-Bank syllabus & PYQs).
- **Handwritten Notes & Whiteboard Vision Capture** (Telegram/Web photo → ClamAV + `network_mode: none` PNG re-encode → local `qwen3.5:4b` Vision → Markdown + KaTeX vault note).

---

## Recommended Execution Order

```
Phase A (Now — Quick Wins & Reliability)
  ├── Pillar 6.1–6.2 : TUF always-awake + silence 2 benign alerts
  └── Pillar 1.1–1.2 : 6 SLM harness bugfixes + pull gemma4:12b-it-qat

Phase B (Voice, Active Study & UI Cohesion)
  ├── Pillar 3 (Non-Graph): Live /library tracker + Active Study Autopilot + Handwritten Vision OCR
  ├── Pillar 2       : CUDA faster-whisper + Voice-to-RAG/Skills bridge + gpu_lease
  └── Pillar 5       : Midnight Aurora Glass across all pages + Cmd+K + Mobile PWA

Phase C (Self-Improvement, 3D Studio & v1.0)
  ├── Pillar 1.3     : Reflexion + Nightly GEPA Prompt Evolution (RLVR)
  ├── Pillar 4       : TUF Blender 3D Storytelling Studio (Mode 1 agy + Mode 2 SLMs)
  └── Pillar 6.3     : Full Gate Sign-off -> v1.0.0 Release on main

Phase D (Future Upgradation — Cross-Project Second Brain)
  └── Pillar 7       : Shared GraphRAG (Option A TUF Brain API/MCP, Option B Reusable Package,
                       or Option C Unified Brain) + Interactive /graph FSRS Mastery Map
```
