# Stage 5 Upgrade Plan: Offline Postgres GraphRAG & Native Visual Diagrams

> **Prerequisite:** Complete **Stage 4 Live Go-Live** on the ASUS TUF (`jarvis`) using [TUF_GO_LIVE.md](TUF_GO_LIVE.md) and sign Gates `1`→`12` in [docs/security/gates.md](security/gates.md) before starting Stage 5.
>
> **Core Principle:** Put the structural intelligence in **PostgreSQL + deterministic Python + pure React SVG** — keep the local **7B/8B Ollama SLM** on small, strict JSON jobs with **zero tool bindings**, **zero new containers**, **zero cloud dependencies**, and **zero `SEC-*` regressions**.

---

## 1. Why Stage 5 (And Why Native Instead of IDE Plugins)

IDE agent plugins (such as `graphify`, `archify`, or `understand-anything`) are built for cloud frontier LLMs with huge context windows, open tool-calling loops, and host shell/internet access. On an offline **RTX 3060 (6 GB VRAM)** running local 7B/8B models inside TechRadar Brain's security boundary:

- Giant `SKILL.md` prompts + tool schemas consume the `8,192`-token context budget (`SEC-41`) before RAG excerpts even enter the prompt.
- Multi-step open tool loops compound errors on small models and violate **Reader Isolation** (`SEC-16` / `SEC-22`).
- Cloud/CDN dependencies violate **Squid Egress** (`SEC-05`) and **Strict CSP** (`SEC-28`).

Stage 5 delivers the **exact two superpowers** natively inside TechRadar Brain:

1. **Upgrade A — Offline PostgreSQL GraphRAG:** Connect concepts, chapters, formulas, quiz mistakes, timelines, and daily briefings across your entire vault using Postgres tables + recursive CTEs (`<50 ms`, zero extra VRAM).
2. **Upgrade B — Native Offline Visual Diagrams & Interactive Knowledge Map:** Render clean, citation-linked diagrams in `/ask` and an interactive mastery-colored Knowledge Map in `apps/web` using pure escaped React `<svg>` (zero `dangerouslySetInnerHTML`, zero `unsafe-eval`, zero external CDNs).

---

## 2. Architecture Overview

```mermaid
flowchart LR
    subgraph Night["Night Window Worker (tr_app, offline)"]
        Chunks["Indexed Chunks + Verified Briefings"]
        Extractor["night/graph_extract.py (1 chunk -> complete_json)"]
        Norm["Deterministic Slug & Taint Filter (flagged=false only)"]
    end

    subgraph DB["PostgreSQL (existing container)"]
        Vec["chunks (pgvector + tsvector)"]
        KG["kg_nodes + kg_edges (2-hop recursive CTE)"]
        FSRS["flashcards / mastery / syllabus"]
    end

    subgraph ReadPath["Ask & Map Read Path (tr_ro, zero tools)"]
        Retrieve["rag/retrieve.py (Hybrid Vector + Keyword + 2-Hop KG)"]
        Answer["rag/answer.py (cited answer within 8,192-token budget)"]
        Diagram["rag/diagram.py (strict DiagramSpec JSON via complete_json)"]
    end

    subgraph Web["apps/web (Next.js 16 BFF, SEC-28 strict CSP)"]
        AskUI["/ask -> DiagramView.tsx (Pure React SVG)"]
        GraphUI["/graph -> KnowledgeMap.tsx (Mastery-colored Explorer)"]
    end

    Chunks --> Extractor --> Norm --> KG
    Vec --> Retrieve
    KG --> Retrieve
    Retrieve --> Answer --> Diagram
    Diagram --> AskUI
    KG --> GraphUI
    FSRS --> GraphUI
```

### Existing Repo Foundations Reused
- **Strict JSON + label sanitization idiom:** [src/techradar/night/chains.py](../src/techradar/night/chains.py) (`complete_json`, `NoLinks`, `SAFE_MARKS`, `_URL`, `_MERMAID_WORDS`, `wrap_untrusted`).
- **Context budget & grounded retrieval:** [src/techradar/rag/answer.py](../src/techradar/rag/answer.py), [src/techradar/rag/retrieve.py](../src/techradar/rag/retrieve.py), [src/techradar/rag/expand.py](../src/techradar/rag/expand.py), [src/techradar/rag/budget.py](../src/techradar/rag/budget.py) (`MAX_EXCERPTS = 6`, `8,192`-token cap).
- **Existing night-window infrastructure:** [src/techradar/night/window.py](../src/techradar/night/window.py), [src/techradar/night/grounding.py](../src/techradar/night/grounding.py), [src/techradar/night/timelines.py](../src/techradar/night/timelines.py), [src/techradar/night/glossary.py](../src/techradar/night/glossary.py).

---

## 3. Upgrade A: Offline PostgreSQL GraphRAG

### A.1 Database Migration (`0018_add_knowledge_graph.py`)
Create migration `src/techradar/db/migrations/versions/0018_add_knowledge_graph.py` chaining directly from `0017_add_tr_bot_role`:

- **`techradar.kg_nodes`**
  - `id BIGSERIAL PRIMARY KEY`
  - `slug TEXT NOT NULL UNIQUE` (normalized lowercase ASCII/Unicode identifier, max 120 chars)
  - `label TEXT NOT NULL` (plain sanitized text, max 80 chars)
  - `kind TEXT NOT NULL CHECK (kind IN ('concept', 'entity', 'formula', 'chapter', 'topic', 'event'))`
  - `goal TEXT NULL` (optional track tag: `dev`, `gate`, `gov`, `current`, `english`, or `NULL` for cross-track)
  - `source_doc_id BIGINT NULL REFERENCES techradar.library_docs(id) ON DELETE SET NULL`
  - `flagged BOOLEAN NOT NULL DEFAULT FALSE`
  - `created_at TIMESTAMPTZ NOT NULL DEFAULT now()`
  - `updated_at TIMESTAMPTZ NOT NULL DEFAULT now()`
- **`techradar.kg_edges`**
  - `id BIGSERIAL PRIMARY KEY`
  - `src_id BIGINT NOT NULL REFERENCES techradar.kg_nodes(id) ON DELETE CASCADE`
  - `dst_id BIGINT NOT NULL REFERENCES techradar.kg_nodes(id) ON DELETE CASCADE`
  - `relation TEXT NOT NULL CHECK (relation IN ('explains', 'depends_on', 'causes', 'contrasts_with', 'part_of', 'tested_in', 'relates_to'))`
  - `weight REAL NOT NULL DEFAULT 1.0 CHECK (weight >= 0.0 AND weight <= 10.0)`
  - `chunk_id BIGINT NULL REFERENCES techradar.chunks(id) ON DELETE CASCADE`
  - `verified BOOLEAN NOT NULL DEFAULT FALSE`
  - `flagged BOOLEAN NOT NULL DEFAULT FALSE`
  - `created_at TIMESTAMPTZ NOT NULL DEFAULT now()`
  - `UNIQUE (src_id, dst_id, relation, chunk_id)`
- **Indexes:**
  - `kg_nodes (slug)`, `kg_nodes (kind)`, `kg_nodes (source_doc_id)`
  - `kg_edges (src_id, flagged)`, `kg_edges (dst_id, flagged)`, `kg_edges (chunk_id)`
- **Least-Privilege Role Grants (`SEC-50`):**
  - `tr_app`: `SELECT, INSERT, UPDATE, DELETE` + sequence `USAGE`
  - `tr_ro`: `SELECT` only
  - `tr_bot`: **explicitly zero access** (keep `bot` isolated to its minimal table allowlist)

### A.2 Night-Window Graph Extractor (`src/techradar/night/graph_extract.py`)
Runs inside the existing night window (`night/window.py`) — never blocks daytime interactive `/ask` or Jarvis:

1. **Input selection:** Query newly indexed, unflagged chunks (`chunks.flagged = FALSE`, `doc.flagged = FALSE`) and verified daily briefings that have not yet been graph-extracted.
2. **Taint isolation:** Never extract edges from quarantined, unverified-flagged, or injection-flagged chunks (`injection_flags(text)` non-empty). If a document is later flagged/deleted, cascade-mark or delete its `kg_edges`.
3. **SLM-friendly single-chunk extraction:**
   - Send **one chunk at a time** wrapped in `wrap_untrusted(...)` using `complete_json(Role.NIGHT, ...)` with a strict Pydantic schema:
     - `nodes`: at most **5** (`label <= 60 chars`, `kind` enum, `NoLinks`)
     - `edges`: at most **5** (`src_label`, `dst_label`, `relation` enum, `NoLinks`)
   - Deterministic Python sanitizes every label (reusing the plain-character policy from `night/chains.py`), merges duplicates by normalized `slug` (aligning with existing `glossary` terms), and upserts into `kg_nodes` / `kg_edges`.
4. **Deterministic zero-LLM edges (always 100% accurate):**
   - Automatically link `library_docs` → `library_chapters` (`part_of`), `syllabus` topics → `pyqs` / `flashcards` (`tested_in`), and existing `night/chains.py` / `night/timelines.py` records into the graph with `verified = TRUE`.

### A.3 Hybrid Vector + 2-Hop SQL Graph Retrieval (`src/techradar/rag/graph_retrieve.py` & `retrieve.py`)
Runs strictly as `tr_ro` with **zero reader tool bindings** (`SEC-16` / `SEC-22`):

1. Run existing `retrieve()` (hybrid `pgvector` + `tsvector` keyword search).
2. Extract candidate node slugs from the user's question + top-2 vector hit titles via fast SQL matching against `kg_nodes (WHERE flagged = FALSE)`.
3. Execute a **bounded 2-hop PostgreSQL recursive CTE** (`LIMIT 20` neighbors, `WHERE e.flagged = FALSE`, honoring `verified_only` and `doc_id` scope filters when set).
4. Fetch the highest-weight linked chunks from those connected nodes, merge with vector hits via Reciprocal Rank Fusion (RRF), and pass through the existing `rag/rerank.py`, `rag/expand.py`, and `rag/budget.py` (**still capped at `MAX_EXCERPTS = 6` and `8,192` tokens per `SEC-41`**).

---

## 4. Upgrade B: Native Offline Visual Diagrams & Knowledge Map

### B.1 Structured Diagram Generator (`src/techradar/rag/diagram.py`)
Triggered on demand when the user clicks **"Explain Visually"** on an answered question in `/ask` (or views a chapter summary):

- **Strict Pydantic schema (`DiagramSpec`):**
  - `kind`: `"flowchart" | "tree" | "comparison" | "timeline"`
  - `title`: plain text, `<= 80 chars`, `NoLinks`
  - `nodes`: `2..12` items, each `{ id: "^[a-z0-9_]{1,24}$", label: "<= 44 chars", group?: "<= 24 chars", citations: list[str] }`
  - `edges`: `1..18` items, each `{ src: id, dst: id, label?: "<= 24 chars" }`
- **Deterministic validation before returning/storing:**
  - Verify every `edge.src` and `edge.dst` exists in `nodes`.
  - Verify every `citation` references a real excerpt ID (`C1..C6`) from the grounded answer.
  - Reject cycles when `kind == "tree"`.
  - Strip/reject URLs, HTML tags, `<script>`, and unsafe punctuation (same strict sanitization as `night/chains.py`).
  - If the SLM fails validation after 1 retry, fail closed and return `null` cleanly so the text answer stays intact.
- **Persistence & API (`src/techradar/api/routes/ask.py` & `graph.py`):**
  - Optional nullable `diagram_json JSONB` column on `answers` (or `POST /v1/answers/{id}/diagram` generating/caching via worker).
  - Read-only `GET /v1/graph?q=&goal=&doc_id=&hops=2` (uses `tr_ro` session) returning capped `{ nodes, edges }` (max 80 nodes, 160 edges) enriched with FSRS mastery state (`mastered | due | weak | new`).

### B.2 Pure Offline React SVG Components (`apps/web`)
Zero Mermaid runtime `eval()`, zero external CDN scripts/fonts, **zero `dangerouslySetInnerHTML`** (`SEC-28`):

1. **`apps/web/src/lib/diagram-layout.ts`** (pure deterministic TypeScript + Vitest unit tests):
   - Layered topological layout for `flowchart` / `tree` (left-to-right or top-to-bottom).
   - Two/three-column aligned layout for `comparison`.
   - Horizontal milestone track for `timeline`.
   - Zero external npm dependencies required (keeps `approved_deps.yaml` untouched unless a vetted layout lib is explicitly desired).
2. **`apps/web/src/components/diagrams/DiagramView.tsx`**:
   - Renders pure React `<svg>` (`<rect>`, `<path>`, `<text>` — React escapes all text automatically).
   - Matches TechRadar's dark obsidian-emerald theme, honors `prefers-reduced-motion`, includes keyboard-accessible zoom/reset and local **Download `.svg`** export (Blob URL allowed by existing `img-src 'self' data: blob:` CSP).
   - Clicking a node highlights its linked citations `[C1]` in the answer text.
3. **`apps/web/src/app/ask/page.tsx`**:
   - Add an **"Explain Visually"** button on grounded answers that calls `/api/answers/[id]/diagram` (with CSRF `x-tr-request: 1` per `SEC-54`) and renders `<DiagramView />` above/beside the cited text.
4. **`apps/web/src/app/graph/page.tsx` + `apps/web/src/app/api/graph/route.ts`**:
   - New **Knowledge Map** screen in the sidebar navigation (`Study` section).
   - Filter by learning track (`dev`, `gate`, `gov`, `current`, `english`), book, or search term.
   - Node colors reflect live FSRS mastery (emerald = mastered, amber = due, rose = weak, zinc = unreviewed).
   - Clicking a node opens a side drawer with connected concepts, source chapters, and one-click links to `/library`, `/practice`, or `/ask?q=...`.

---

## 5. Non-Negotiable Security & Isolation Checklist

Every Stage 5 PR must keep all existing security gates green:

- [ ] **Zero new Docker containers or published host ports** (`SEC-02`, `SEC-07`, `test_compose_policy.py`).
- [ ] **Zero new domains in `infra/squid/allowlist.txt`** (`SEC-05`).
- [ ] **Zero new unapproved dependencies** — Stage 5 is designed for **0 new Python or npm packages** (`SEC-52`, `scripts/check_deps.py`).
- [ ] **Zero reader tool bindings** — graph retrieval and diagram generation remain deterministic Python wrappers around `complete_json` (`SEC-16`, `SEC-22`).
- [ ] **Context cap preserved** — hybrid GraphRAG still enforces `MAX_EXCERPTS = 6` and `<= 8,192` tokens (`SEC-41`).
- [ ] **Taint propagation** — flagged/quarantined chunks never enter `kg_nodes`/`kg_edges` or diagrams (`SEC-37`, `SEC-38`).
- [ ] **Strict `SEC-28` frontend safety** — pure React `<svg>` text nodes only; zero `dangerouslySetInnerHTML`, zero `unsafe-eval`, zero external URLs; Playwright + `@axe-core/playwright` zero critical/serious violations on `/ask` and `/graph`.
- [ ] **Least-privilege Postgres (`SEC-50`)** — `tr_ro` read-only on `kg_nodes`/`kg_edges`; `tr_bot` has zero access (verified in `tests/db/test_roles.py`).
- [ ] **Import Linter Contracts** — all `9/9` contracts kept (`uv run --no-sync lint-imports`).

---

## 6. Phased PR Execution Plan (Post–Stage 4 Go-Live)

Ship Stage 5 in **3 small, independent, auditable PRs** onto `develop`:

| PR | Branch | Scope | Verification Criteria |
|---|---|---|---|
| **Stage 5 PR 1** | `feat/stage5-visual-diagrams` | `rag/diagram.py` (`DiagramSpec` + validator), `/v1/answers/{id}/diagram`, BFF route, `lib/diagram-layout.ts`, `components/diagrams/DiagramView.tsx`, `/ask` "Explain Visually" UI | Unit tests for malformed/cyclic/XSS/URL diagram payloads; Vitest layout & SVG escaping tests; `make lint`, `lint-imports` 9/9, `make security`, Playwright + Axe on `/ask` |
| **Stage 5 PR 2** | `feat/stage5-knowledge-graph-db` | Alembic `0018_add_knowledge_graph.py`, ORM models, `night/graph_extract.py` (deterministic + single-chunk night extractor), taint/cascade cleanup, `tests/db/test_roles.py` assertions | `make test-db` (incl. `tr_ro` write-denied & `tr_bot` denied on `kg_*`), tainted-chunk exclusion tests, idempotent re-extraction tests, `make lint`, `lint-imports` 9/9 |
| **Stage 5 PR 3** | `feat/stage5-graphrag-and-map-ui` | `rag/graph_retrieve.py` (2-hop SQL CTE + RRF merge in `retrieve.py`), `GET /v1/graph`, BFF `/api/graph`, `/graph` Knowledge Map page + sidebar nav, Playwright + Axe tests | `make test`, `make test-db`, `rag-eval` before/after comparison on multi-hop cross-book questions on TUF, Playwright + Axe zero critical/serious violations on `/graph` |

---

## 7. Measuring Success on the TUF (RTX 3060)

Before keeping GraphRAG enabled by default on `/ask`, verify on live hardware:

1. **Latency budget:** 2-hop Postgres CTE adds `< 50 ms` to `/ask` retrieval; total answer + optional diagram fits comfortably inside existing timeouts on RTX 3060 6 GB.
2. **Quality win (`rag-eval`):** Create 10–15 multi-hop cross-book/cross-briefing evaluation questions and confirm Hybrid Vector + GraphRAG improves grounded citation recall without increasing unsupported claims.
3. **Diagram pass rate:** Track valid `DiagramSpec` first-pass rate across local Ollama models (`bench_job` / logs) — target `>= 90%` valid JSON on first try with `100%` safe fallback on invalid output.
