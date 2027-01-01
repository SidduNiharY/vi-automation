"""Offline Postgres Concept Graph upserts & bounded 2-hop neighborhood queries (Phase 13).

Aligned with `docs/research/STAGE5_GRAPHRAG_AND_DIAGRAMS.md` (§3):
- Deterministic zero-LLM extraction connecting episodes, causal beat concepts, and
  read-only TechRadarBrain Second Brain notes (`VaultNote`, excluding `Clippings/`).
- Works identically on SQLite (fast offline unit tests) and PostgreSQL 18 (production).
- Enforces `flagged = False` taint exclusion on all read paths.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from vi_automation.db.models import ViKgEdge, ViKgNode
from vi_automation.sourcing.techradar_bridge import VaultNote, validate_vault_relative_path

_SLUG_CLEAN_RE = re.compile(r"[^a-z0-9]+")
_HTML_URL_RE = re.compile(r"(?:https?://\S+|<[^>]+>|javascript:\S+)", re.IGNORECASE)
_WIKILINK_RE = re.compile(r"\[\[([^\]|#]+)(?:\|[^\]]+)?\]\]")
_HEADING_RE = re.compile(r"^#{1,3}\s+(.+)$", re.MULTILINE)
_VALID_KINDS: frozenset[str] = frozenset(
    {"concept", "entity", "episode", "note", "topic", "event", "mechanism"}
)
_VALID_RELATIONS: frozenset[str] = frozenset(
    {"explains", "depends_on", "causes", "contrasts_with", "part_of", "covers", "relates_to"}
)


def _normalize_slug(text: str, *, prefix: str = "") -> str:
    cleaned = _HTML_URL_RE.sub(" ", text or "").strip().lower()
    slug = _SLUG_CLEAN_RE.sub("-", cleaned).strip("-")
    if not slug:
        slug = "node"
    full = f"{prefix}{slug}" if prefix else slug
    return full[:120]


def _sanitize_label(text: str, *, max_len: int = 80, fallback: str = "Concept") -> str:
    cleaned = _HTML_URL_RE.sub(" ", text or "")
    cleaned = cleaned.replace("<", " ").replace(">", " ")
    cleaned = " ".join(cleaned.split()).strip()
    if not cleaned:
        return fallback
    return cleaned[:max_len]


def _upsert_node(
    session: Session,
    *,
    slug: str,
    label: str,
    kind: str,
    channel_profile_id: str | None = None,
    source_ref: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> ViKgNode:
    safe_kind = kind if kind in _VALID_KINDS else "concept"
    safe_label = _sanitize_label(label)
    safe_slug = slug[:128]
    now = datetime.now(UTC)

    existing = session.scalar(select(ViKgNode).where(ViKgNode.slug == safe_slug))
    if existing is not None:
        existing.label = safe_label
        existing.kind = safe_kind
        if channel_profile_id:
            existing.channel_profile_id = channel_profile_id
        if source_ref:
            existing.source_ref = source_ref
        if metadata:
            merged = dict(existing.metadata_json or {})
            merged.update(metadata)
            existing.metadata_json = merged
        existing.updated_at = now
        session.flush()
        return existing

    node = ViKgNode(
        slug=safe_slug,
        label=safe_label,
        kind=safe_kind,
        channel_profile_id=channel_profile_id,
        source_ref=source_ref,
        metadata_json=dict(metadata or {}),
        flagged=False,
        created_at=now,
        updated_at=now,
    )
    session.add(node)
    session.flush()
    return node


def _upsert_edge(
    session: Session,
    *,
    src_id: int,
    dst_id: int,
    relation: str,
    source_ref: str,
    weight: float = 1.0,
    verified: bool = True,
) -> ViKgEdge | None:
    if src_id == dst_id:
        return None
    safe_rel = relation if relation in _VALID_RELATIONS else "relates_to"
    safe_weight = max(0.0, min(10.0, float(weight)))
    safe_ref = source_ref[:256]

    existing = session.scalar(
        select(ViKgEdge).where(
            ViKgEdge.src_id == src_id,
            ViKgEdge.dst_id == dst_id,
            ViKgEdge.relation == safe_rel,
            ViKgEdge.source_ref == safe_ref,
        )
    )
    if existing is not None:
        existing.weight = safe_weight
        existing.verified = verified
        session.flush()
        return existing

    edge = ViKgEdge(
        src_id=src_id,
        dst_id=dst_id,
        relation=safe_rel,
        weight=safe_weight,
        source_ref=safe_ref,
        verified=verified,
        flagged=False,
        created_at=datetime.now(UTC),
    )
    session.add(edge)
    session.flush()
    return edge


def upsert_episode_graph(
    session: Session,
    *,
    episode_id: str,
    title: str,
    beats: list[dict[str, Any]],
    channel_profile_id: str = "tech_ai_explainers",
) -> dict[str, int]:
    """Deterministically index an episode and its causal beat concepts into `vi_kg_*`."""
    ep_node = _upsert_node(
        session,
        slug=_normalize_slug(episode_id, prefix="ep:"),
        label=title,
        kind="episode",
        channel_profile_id=channel_profile_id,
        source_ref=episode_id,
        metadata={"episode_id": episode_id, "beat_count": len(beats)},
    )
    nodes_touched = 1
    edges_touched = 0
    prev_concept: ViKgNode | None = None

    for idx, beat in enumerate(beats[:16]):
        if not isinstance(beat, dict):
            continue
        act = str(beat.get("act") or "concept").strip().lower()
        caption = str(
            beat.get("on_screen_caption")
            or beat.get("on_screen_title")
            or beat.get("beat_id")
            or f"beat-{idx + 1}"
        ).strip()
        concept_kind = "mechanism" if act in {"escalation", "climax"} else "concept"
        concept_node = _upsert_node(
            session,
            slug=_normalize_slug(caption, prefix="concept:"),
            label=caption,
            kind=concept_kind,
            channel_profile_id=channel_profile_id,
            source_ref=episode_id,
            metadata={"act": act, "visual_engine": str(beat.get("visual_engine") or "")},
        )
        nodes_touched += 1
        if (
            _upsert_edge(
                session,
                src_id=ep_node.id,
                dst_id=concept_node.id,
                relation="explains" if act in {"escalation", "climax"} else "covers",
                source_ref=episode_id,
                weight=1.5 if act in {"hook", "climax"} else 1.0,
            )
            is not None
        ):
            edges_touched += 1

        if (
            prev_concept is not None
            and prev_concept.id != concept_node.id
            and _upsert_edge(
                session,
                src_id=prev_concept.id,
                dst_id=concept_node.id,
                relation=(
                    "causes" if act in {"escalation", "climax", "twist_loop"} else "relates_to"
                ),
                source_ref=episode_id,
                weight=1.2,
            )
            is not None
        ):
            edges_touched += 1
        prev_concept = concept_node

        scene_3d = beat.get("scene_3d")
        if isinstance(scene_3d, dict) and scene_3d.get("primary_prop"):
            prop_name = str(scene_3d["primary_prop"]).replace("_", " ").strip()
            prop_node = _upsert_node(
                session,
                slug=_normalize_slug(prop_name, prefix="entity:"),
                label=prop_name.title(),
                kind="entity",
                channel_profile_id=channel_profile_id,
                source_ref=episode_id,
            )
            nodes_touched += 1
            if (
                _upsert_edge(
                    session,
                    src_id=concept_node.id,
                    dst_id=prop_node.id,
                    relation="part_of",
                    source_ref=episode_id,
                    weight=1.0,
                )
                is not None
            ):
                edges_touched += 1

    return {"nodes_upserted": nodes_touched, "edges_upserted": edges_touched}


def upsert_vault_note_graph(
    session: Session,
    note: VaultNote | dict[str, Any],
    *,
    channel_profile_id: str | None = None,
) -> dict[str, int]:
    """Deterministically index a validated Second Brain `VaultNote` into `vi_kg_*`.

    Refuses any note path under `Clippings/` or violating `validate_vault_relative_path`.
    """
    if isinstance(note, VaultNote):
        rel_path = note.relative_path
        title = note.title
        frontmatter = note.frontmatter
        body = note.body
    else:
        rel_path = str(note.get("relative_path") or note.get("path") or "")
        title = str(note.get("title") or rel_path)
        frontmatter = note.get("frontmatter") if isinstance(note.get("frontmatter"), dict) else {}
        body = str(note.get("body") or "")

    validated_path = validate_vault_relative_path(rel_path).as_posix()
    note_node = _upsert_node(
        session,
        slug=_normalize_slug(validated_path.removesuffix(".md"), prefix="note:"),
        label=title,
        kind="note",
        channel_profile_id=channel_profile_id,
        source_ref=validated_path,
        metadata={"relative_path": validated_path},
    )
    nodes_touched = 1
    edges_touched = 0

    # Extract frontmatter tags
    raw_tags = frontmatter.get("tags") or []
    if isinstance(raw_tags, str):
        raw_tags = [t.strip() for t in raw_tags.split(",") if t.strip()]
    if isinstance(raw_tags, list):
        for tag in raw_tags[:10]:
            tag_str = str(tag).strip().lstrip("#")
            if not tag_str:
                continue
            topic_node = _upsert_node(
                session,
                slug=_normalize_slug(tag_str, prefix="topic:"),
                label=tag_str,
                kind="topic",
                channel_profile_id=channel_profile_id,
                source_ref=validated_path,
            )
            nodes_touched += 1
            if (
                _upsert_edge(
                    session,
                    src_id=note_node.id,
                    dst_id=topic_node.id,
                    relation="part_of",
                    source_ref=validated_path,
                    weight=1.0,
                )
                is not None
            ):
                edges_touched += 1

    # Extract wikilinks [[Concept]]
    for link_match in _WIKILINK_RE.findall(body)[:12]:
        target = link_match.strip()
        if not target or "clippings" in target.lower():
            continue
        linked_node = _upsert_node(
            session,
            slug=_normalize_slug(target, prefix="concept:"),
            label=target,
            kind="concept",
            channel_profile_id=channel_profile_id,
            source_ref=validated_path,
        )
        nodes_touched += 1
        if (
            _upsert_edge(
                session,
                src_id=note_node.id,
                dst_id=linked_node.id,
                relation="relates_to",
                source_ref=validated_path,
                weight=1.3,
            )
            is not None
        ):
            edges_touched += 1

    # Extract top markdown section headings (## Heading)
    for heading in _HEADING_RE.findall(body)[:8]:
        h_clean = heading.strip()
        if not h_clean or h_clean.lower() == title.strip().lower():
            continue
        h_node = _upsert_node(
            session,
            slug=_normalize_slug(h_clean, prefix="concept:"),
            label=h_clean,
            kind="concept",
            channel_profile_id=channel_profile_id,
            source_ref=validated_path,
        )
        nodes_touched += 1
        if (
            _upsert_edge(
                session,
                src_id=note_node.id,
                dst_id=h_node.id,
                relation="covers",
                source_ref=validated_path,
                weight=1.0,
            )
            is not None
        ):
            edges_touched += 1

    return {"nodes_upserted": nodes_touched, "edges_upserted": edges_touched}


def query_concept_subgraph(
    session: Session,
    *,
    query: str = "",
    limit_nodes: int = 60,
    limit_edges: int = 120,
) -> dict[str, Any]:
    """Bounded 2-hop neighborhood query over unflagged `vi_kg_nodes` & `vi_kg_edges`.

    Works identically on SQLite (tests) and PostgreSQL 18 (production) while excluding
    any flagged/tainted nodes or edges (`flagged = False`).
    """
    capped_nodes = max(1, min(int(limit_nodes), 120))
    capped_edges = max(1, min(int(limit_edges), 240))
    needle = query.strip()

    if needle:
        pattern = f"%{needle.lower()}%"
        seed_nodes = list(
            session.scalars(
                select(ViKgNode)
                .where(
                    ViKgNode.flagged.is_(False),
                    or_(
                        ViKgNode.slug.ilike(pattern),
                        ViKgNode.label.ilike(pattern),
                    ),
                )
                .order_by(ViKgNode.updated_at.desc())
                .limit(min(20, capped_nodes))
            ).all()
        )
        if not seed_nodes:
            return {"nodes": [], "edges": [], "source": "postgres_kg", "query": needle}

        collected_ids: set[int] = {n.id for n in seed_nodes}
        frontier: set[int] = set(collected_ids)
        collected_edges: dict[int, ViKgEdge] = {}

        # Bounded 2-hop traversal (excludes flagged edges & flagged neighbor nodes)
        for _hop in range(2):
            if not frontier or len(collected_ids) >= capped_nodes:
                break
            hop_edges = list(
                session.scalars(
                    select(ViKgEdge)
                    .where(
                        ViKgEdge.flagged.is_(False),
                        or_(
                            ViKgEdge.src_id.in_(frontier),
                            ViKgEdge.dst_id.in_(frontier),
                        ),
                    )
                    .order_by(ViKgEdge.weight.desc(), ViKgEdge.id.asc())
                    .limit(capped_edges)
                ).all()
            )
            next_frontier: set[int] = set()
            for edge in hop_edges:
                if len(collected_edges) < capped_edges:
                    collected_edges[edge.id] = edge
                for neighbor_id in (edge.src_id, edge.dst_id):
                    if neighbor_id not in collected_ids:
                        next_frontier.add(neighbor_id)

            if not next_frontier:
                break

            remaining_slots = capped_nodes - len(collected_ids)
            unflagged_neighbors = list(
                session.scalars(
                    select(ViKgNode)
                    .where(
                        ViKgNode.id.in_(next_frontier),
                        ViKgNode.flagged.is_(False),
                    )
                    .order_by(ViKgNode.updated_at.desc())
                    .limit(remaining_slots)
                ).all()
            )
            added_ids = {n.id for n in unflagged_neighbors}
            collected_ids.update(added_ids)
            frontier = added_ids

        nodes_rows = list(
            session.scalars(
                select(ViKgNode)
                .where(ViKgNode.id.in_(collected_ids), ViKgNode.flagged.is_(False))
                .order_by(ViKgNode.updated_at.desc())
                .limit(capped_nodes)
            ).all()
        )
        valid_ids = {n.id for n in nodes_rows}
        edges_rows = [
            e
            for e in collected_edges.values()
            if e.src_id in valid_ids and e.dst_id in valid_ids and not e.flagged
        ][:capped_edges]
    else:
        nodes_rows = list(
            session.scalars(
                select(ViKgNode)
                .where(ViKgNode.flagged.is_(False))
                .order_by(ViKgNode.updated_at.desc())
                .limit(capped_nodes)
            ).all()
        )
        valid_ids = {n.id for n in nodes_rows}
        if valid_ids:
            edges_rows = list(
                session.scalars(
                    select(ViKgEdge)
                    .where(
                        ViKgEdge.flagged.is_(False),
                        ViKgEdge.src_id.in_(valid_ids),
                        ViKgEdge.dst_id.in_(valid_ids),
                    )
                    .order_by(ViKgEdge.weight.desc(), ViKgEdge.id.asc())
                    .limit(capped_edges)
                ).all()
            )
        else:
            edges_rows = []

    id_to_slug = {n.id: n.slug for n in nodes_rows}
    return {
        "nodes": [
            {
                "id": n.slug,
                "db_id": n.id,
                "slug": n.slug,
                "label": n.label,
                "kind": n.kind,
                "channel_profile_id": n.channel_profile_id,
                "source_ref": n.source_ref,
                "metadata": n.metadata_json,
            }
            for n in nodes_rows
        ],
        "edges": [
            {
                "src": id_to_slug[e.src_id],
                "dst": id_to_slug[e.dst_id],
                "relation": e.relation,
                "weight": e.weight,
                "source_ref": e.source_ref,
                "verified": e.verified,
            }
            for e in edges_rows
            if e.src_id in id_to_slug and e.dst_id in id_to_slug
        ],
        "source": "postgres_kg",
        "query": needle,
    }
