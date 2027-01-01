"""Pure deterministic offline DiagramSpec validation & story-flow compiler (Phase 13).

Aligned with `docs/research/STAGE5_GRAPHRAG_AND_DIAGRAMS.md` (§4.1):
- Strict Pydantic v2 schema (`extra="forbid"`) for `flowchart | tree | comparison | timeline`.
- Zero LLM dependency, zero external CDNs, zero raw HTML / `<script>` / URLs.
- Rejects dangling edge endpoints and enforces acyclicity for `kind == "tree"`.
"""

from __future__ import annotations

import re
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

DiagramKind = Literal["flowchart", "tree", "comparison", "timeline"]

_NODE_ID_RE = re.compile(r"^[a-z0-9_]{1,24}$")
_URL_RE = re.compile(r"(?:https?://|ftp://|javascript:|data:|mailto:|www\.)", re.IGNORECASE)
_HTML_TAG_RE = re.compile(r"<[^>]+>|<\s*/?\s*script|on[a-z]+\s*=", re.IGNORECASE)
_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")


def _assert_safe_plain_text(value: str, *, field_name: str, max_len: int) -> str:
    cleaned = _CONTROL_RE.sub(" ", value).strip()
    if not cleaned:
        raise ValueError(f"{field_name} cannot be empty")
    if len(cleaned) > max_len:
        raise ValueError(f"{field_name} exceeds max length {max_len}")
    if _URL_RE.search(cleaned):
        raise ValueError(f"URLs are forbidden in {field_name}: {cleaned!r}")
    if _HTML_TAG_RE.search(cleaned) or "<" in cleaned or ">" in cleaned:
        raise ValueError(f"HTML/script markup is forbidden in {field_name}: {cleaned!r}")
    return cleaned


def sanitize_diagram_label(value: str, *, max_len: int = 44, fallback: str = "Step") -> str:
    """Sanitize arbitrary episode text into a clean, XSS/URL-free diagram label."""
    text = _CONTROL_RE.sub(" ", value or "")
    text = _HTML_TAG_RE.sub(" ", text)
    text = _URL_RE.sub("", text)
    text = text.replace("<", " ").replace(">", " ")
    text = " ".join(text.split()).strip()
    if not text:
        text = fallback
    if len(text) > max_len:
        text = text[: max_len - 1].rstrip() + "…"
    return text


class DiagramNode(BaseModel):
    """Single node inside an offline React `<svg>` DiagramSpec."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1, max_length=24, pattern=r"^[a-z0-9_]{1,24}$")
    label: str = Field(min_length=1, max_length=44)
    group: str | None = Field(default=None, max_length=24)
    citations: list[str] = Field(default_factory=list, max_length=8)
    detail: str | None = Field(default=None, max_length=160)

    @field_validator("label")
    @classmethod
    def _check_label(cls, value: str) -> str:
        return _assert_safe_plain_text(value, field_name="node.label", max_len=44)

    @field_validator("group")
    @classmethod
    def _check_group(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        return _assert_safe_plain_text(value, field_name="node.group", max_len=24)

    @field_validator("detail")
    @classmethod
    def _check_detail(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        return _assert_safe_plain_text(value, field_name="node.detail", max_len=160)

    @field_validator("citations")
    @classmethod
    def _check_citations(cls, value: list[str]) -> list[str]:
        return [
            _assert_safe_plain_text(item, field_name="node.citations", max_len=32) for item in value
        ]


class DiagramEdge(BaseModel):
    """Directed edge linking two validated DiagramNode IDs."""

    model_config = ConfigDict(extra="forbid")

    src: str = Field(min_length=1, max_length=24, pattern=r"^[a-z0-9_]{1,24}$")
    dst: str = Field(min_length=1, max_length=24, pattern=r"^[a-z0-9_]{1,24}$")
    label: str | None = Field(default=None, max_length=24)

    @field_validator("label")
    @classmethod
    def _check_edge_label(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        return _assert_safe_plain_text(value, field_name="edge.label", max_len=24)


class DiagramSpec(BaseModel):
    """Strict, XSS-free offline diagram specification rendered by pure React `<svg>`."""

    model_config = ConfigDict(extra="forbid")

    kind: DiagramKind = "flowchart"
    title: str = Field(min_length=1, max_length=80)
    nodes: list[DiagramNode] = Field(min_length=2, max_length=12)
    edges: list[DiagramEdge] = Field(min_length=1, max_length=18)

    @field_validator("title")
    @classmethod
    def _check_title(cls, value: str) -> str:
        return _assert_safe_plain_text(value, field_name="title", max_len=80)

    @model_validator(mode="after")
    def _validate_graph_structure(self) -> DiagramSpec:
        node_ids: list[str] = [n.id for n in self.nodes]
        id_set = set(node_ids)
        if len(id_set) != len(node_ids):
            raise ValueError("DiagramSpec contains duplicate node IDs")

        adj: dict[str, list[str]] = {nid: [] for nid in id_set}
        in_degree: dict[str, int] = {nid: 0 for nid in id_set}
        for edge in self.edges:
            if edge.src not in id_set or edge.dst not in id_set:
                raise ValueError(f"Edge ({edge.src} -> {edge.dst}) references unknown node ID")
            if edge.src == edge.dst and self.kind == "tree":
                raise ValueError(f"Self-loop on node {edge.src!r} is forbidden in tree diagrams")
            adj[edge.src].append(edge.dst)
            in_degree[edge.dst] += 1

        if self.kind == "tree":
            # Reject cycles using Kahn's algorithm / DFS 3-color cycle detection
            state: dict[str, int] = {nid: 0 for nid in id_set}

            def _has_cycle(u: str) -> bool:
                state[u] = 1
                for v in adj[u]:
                    if state[v] == 1:
                        return True
                    if state[v] == 0 and _has_cycle(v):
                        return True
                state[u] = 2
                return False

            for nid in id_set:
                if state[nid] == 0 and _has_cycle(nid):
                    raise ValueError("Cycles are strictly forbidden when kind='tree'")

        return self


def _edge_relation_label(prev_act: str, curr_act: str, music_state: str) -> str:
    if music_state == "silence_drop":
        return "silence drop"
    if curr_act == "twist_loop":
        return "twist"
    if curr_act == "climax":
        return "peaks"
    if curr_act == "escalation":
        return "triggers"
    if prev_act == "hook":
        return "opens"
    return "leads to"


def build_story_diagram(story_spec: dict[str, Any]) -> DiagramSpec:
    """Deterministically compile an episode's `story_spec_json` beats into a causal DiagramSpec."""
    raw_title = str(story_spec.get("title") or story_spec.get("episode_id") or "Story Flow")
    title = sanitize_diagram_label(raw_title, max_len=80, fallback="Story Flow")

    raw_beats = story_spec.get("beats")
    beats = [b for b in raw_beats if isinstance(b, dict)] if isinstance(raw_beats, list) else []

    if len(beats) < 2:
        # Clean deterministic 3-node fallback when beats are not yet populated
        hook_text = sanitize_diagram_label(
            str(story_spec.get("hook_text") or title), max_len=44, fallback="Opening Hook"
        )
        return DiagramSpec(
            kind="flowchart",
            title=title,
            nodes=[
                DiagramNode(id="beat_01", label=hook_text, group="hook", citations=["B1"]),
                DiagramNode(
                    id="beat_02",
                    label="Core Mechanism Reveal",
                    group="escalation",
                    citations=["B2"],
                ),
                DiagramNode(
                    id="beat_03",
                    label="Payoff & Loop",
                    group="twist_loop",
                    citations=["B3"],
                ),
            ],
            edges=[
                DiagramEdge(src="beat_01", dst="beat_02", label="triggers"),
                DiagramEdge(src="beat_02", dst="beat_03", label="resolves"),
            ],
        )

    # Cap to <= 12 nodes cleanly (sampling evenly if a 24-beat mini-film is passed)
    if len(beats) > 12:
        step = (len(beats) - 1) / 11.0
        selected_indices = sorted({round(i * step) for i in range(12)})
        selected_beats = [beats[i] for i in selected_indices][:12]
    else:
        selected_beats = beats

    nodes: list[DiagramNode] = []
    edges: list[DiagramEdge] = []
    prev_id: str | None = None
    prev_act = "hook"

    for idx, beat in enumerate(selected_beats):
        node_id = f"beat_{idx + 1:02d}"
        act = sanitize_diagram_label(str(beat.get("act") or "beat"), max_len=24, fallback="beat")
        raw_caption = str(
            beat.get("on_screen_caption")
            or beat.get("on_screen_title")
            or beat.get("narration")
            or f"Shot {idx + 1}"
        )
        label = sanitize_diagram_label(raw_caption, max_len=44, fallback=f"Shot {idx + 1}")
        engine = sanitize_diagram_label(
            str(beat.get("visual_engine") or beat.get("frame_style") or "visual"),
            max_len=24,
            fallback="visual",
        )
        narration = sanitize_diagram_label(
            str(beat.get("narration") or label), max_len=120, fallback=label
        )
        detail = sanitize_diagram_label(f"{engine}: {narration}", max_len=160, fallback=label)

        nodes.append(
            DiagramNode(
                id=node_id,
                label=label,
                group=act,
                citations=[f"B{idx + 1}"],
                detail=detail,
            )
        )
        if prev_id is not None:
            music_state = str(beat.get("music_state") or "pulse").strip().lower()
            edges.append(
                DiagramEdge(
                    src=prev_id,
                    dst=node_id,
                    label=_edge_relation_label(prev_act, act.lower(), music_state),
                )
            )
        prev_id = node_id
        prev_act = act.lower()

    return DiagramSpec(
        kind="flowchart",
        title=title,
        nodes=nodes,
        edges=edges[:18],
    )
