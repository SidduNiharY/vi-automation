"""Tests for Phase 13 3D Motion Grammar, pure DiagramSpec, and Offline Concept Graph."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from vi_automation.db.models import ViKgNode
from vi_automation.db.session import DatabaseManager
from vi_automation.pipeline.cinema_director import build_deterministic_cinema_plan
from vi_automation.pipeline.diagram_spec import (
    DiagramEdge,
    DiagramNode,
    DiagramSpec,
    build_story_diagram,
)
from vi_automation.pipeline.motion_grammar import (
    CAMERA_PRIMITIVE_IDS,
    CAUSAL_SFX_OFFSET_MS,
    GENRE_DIRECTION_PACKS,
    MOTION_PRIMITIVES,
    PHYSICAL_PRIMITIVE_IDS,
    BeatManifest,
    compile_beat_manifest,
    select_genre_pack,
)
from vi_automation.sourcing.concept_graph import (
    query_concept_subgraph,
    upsert_episode_graph,
    upsert_vault_note_graph,
)
from vi_automation.sourcing.techradar_bridge import UntrustedVaultPathError, VaultNote


def test_motion_grammar_has_5_genre_packs_and_22_primitives() -> None:
    assert set(GENRE_DIRECTION_PACKS.keys()) == {
        "medical-anatomy",
        "mechanical-engineering",
        "space-physics",
        "cs-systems-ai",
        "history-diorama",
    }
    assert len(CAMERA_PRIMITIVE_IDS) == 6
    assert len(PHYSICAL_PRIMITIVE_IDS) == 16
    assert len(MOTION_PRIMITIVES) == 22

    assert select_genre_pack("How a Heart Attack Blocks a Coronary Artery") == "medical-anatomy"
    assert select_genre_pack("Inside a Turbofan Jet Engine Cutaway") == "mechanical-engineering"
    assert select_genre_pack("Why Rockets Shed Stages in Orbit") == "space-physics"
    assert select_genre_pack("How Zero-Trust AI Sandboxes Stop Token Leaks") == "cs-systems-ai"
    assert select_genre_pack("The Cold War Radar Bunker Mystery of 1983") == "history-diorama"


def test_compile_beat_manifest_maps_exact_frames_and_33ms_causal_sfx() -> None:
    plan = build_deterministic_cinema_plan(
        title="How a Heart Attack Happens Inside a Valve",
        studio_style="zack_3d",
        target_format="short_9x16",
    )
    beats_timing = [
        {
            "beat_id": b.beat_id,
            "start_ms": idx * 2500,
            "end_ms": (idx + 1) * 2500,
            "word_timestamps": [
                {"word": "First", "start_ms": idx * 2500, "end_ms": idx * 2500 + 400},
                {"word": "valve", "start_ms": idx * 2500 + 420, "end_ms": idx * 2500 + 900},
            ],
        }
        for idx, b in enumerate(plan.beats)
    ]

    manifest = compile_beat_manifest(
        plan,
        beats_timing,
        fps=30,
        width=1080,
        height=1920,
        audio_track="mixed_master.wav",
    )
    assert isinstance(manifest, BeatManifest)
    assert manifest.genre_pack == "medical-anatomy"
    assert manifest.fps == 30
    assert manifest.resolution == (1080, 1920)
    assert manifest.audio_track == "mixed_master.wav"
    assert len(manifest.beats) == 12
    assert len(manifest.assets) >= 1

    # Exact ms -> frame mapping at 30fps (2500ms -> frame 75)
    assert manifest.beats[0].start_ms == 0
    assert manifest.beats[0].end_ms == 2500
    assert manifest.beats[0].start_frame == 0
    assert manifest.beats[0].end_frame == 75
    assert manifest.beats[1].start_frame == 75
    assert manifest.beats[1].end_frame == 150

    # Causal impact / cutaway beats carry +33ms SFX offset ("light arrives before sound")
    cutaway_beats = [
        b for b in manifest.beats if any(a.primitive == "boolean_cutaway" for a in b.actions)
    ]
    assert cutaway_beats
    assert all(b.sfx.offset_ms == CAUSAL_SFX_OFFSET_MS for b in cutaway_beats)


def test_diagram_spec_rejects_xss_urls_dangling_edges_and_tree_cycles() -> None:
    # Reject URL in title
    with pytest.raises(ValidationError):
        DiagramSpec(
            kind="flowchart",
            title="Visit https://evil.example/payload",
            nodes=[
                DiagramNode(id="a", label="Start"),
                DiagramNode(id="b", label="End"),
            ],
            edges=[DiagramEdge(src="a", dst="b")],
        )

    # Reject HTML / <script> in node label
    with pytest.raises(ValidationError):
        DiagramSpec(
            kind="flowchart",
            title="Safe Title",
            nodes=[
                DiagramNode(id="a", label="<script>alert(1)</script>"),
                DiagramNode(id="b", label="End"),
            ],
            edges=[DiagramEdge(src="a", dst="b")],
        )

    # Reject dangling edge target
    with pytest.raises(ValidationError):
        DiagramSpec(
            kind="flowchart",
            title="Dangling Check",
            nodes=[
                DiagramNode(id="a", label="Start"),
                DiagramNode(id="b", label="End"),
            ],
            edges=[DiagramEdge(src="a", dst="missing_node")],
        )

    # Reject cycle in tree diagram
    with pytest.raises(ValidationError, match="Cycles"):
        DiagramSpec(
            kind="tree",
            title="Cyclic Tree",
            nodes=[
                DiagramNode(id="n1", label="Root"),
                DiagramNode(id="n2", label="Child"),
            ],
            edges=[
                DiagramEdge(src="n1", dst="n2"),
                DiagramEdge(src="n2", dst="n1"),
            ],
        )

    # Flowchart allows feedback loops cleanly
    valid_flow = DiagramSpec(
        kind="flowchart",
        title="Seamless Loop Flow",
        nodes=[
            DiagramNode(id="n1", label="Hook"),
            DiagramNode(id="n2", label="Twist"),
        ],
        edges=[
            DiagramEdge(src="n1", dst="n2", label="triggers"),
            DiagramEdge(src="n2", dst="n1", label="loops"),
        ],
    )
    assert len(valid_flow.edges) == 2


def test_build_story_diagram_deterministically_sanitizes_beats() -> None:
    plan = build_deterministic_cinema_plan(
        title="How <b>Zero-Trust</b> Sandboxes https://x.example Work",
        studio_style="zack_3d",
        target_format="short_9x16",
    )
    spec_dict = plan.model_dump()
    spec_dict["beats"][0]["on_screen_caption"] = "<script>x</script> HOOK ALERT"

    diagram = build_story_diagram(spec_dict)
    assert isinstance(diagram, DiagramSpec)
    assert diagram.kind == "flowchart"
    assert "<" not in diagram.title and "https://" not in diagram.title
    assert 2 <= len(diagram.nodes) <= 12
    assert 1 <= len(diagram.edges) <= 18
    assert "<script>" not in diagram.nodes[0].label


def test_concept_graph_episode_vault_upsert_and_two_hop_taint_filtered_query() -> None:
    db = DatabaseManager("sqlite:///:memory:")
    db.create_all()

    plan = build_deterministic_cinema_plan(
        title="Zero-Trust GPU Sandboxes",
        studio_style="zack_3d",
        target_format="short_9x16",
    )
    note = VaultNote(
        relative_path="systems/zero-trust-gpu.md",
        title="Zero-Trust GPU Sandboxes",
        frontmatter={"tags": ["security", "gpu"]},
        body="# Zero-Trust GPU Sandboxes\n## Containment Boundary\nLinks to [[GPU Cluster]].\n",
        byte_size=128,
    )

    with db.session() as session:
        ep_stats = upsert_episode_graph(
            session,
            episode_id="ep-kg-01",
            title=plan.title,
            beats=[b.model_dump() for b in plan.beats],
            channel_profile_id="tech_ai_explainers",
        )
        assert ep_stats["nodes_upserted"] >= 5
        assert ep_stats["edges_upserted"] >= 5

        note_stats = upsert_vault_note_graph(session, note, channel_profile_id="tech_ai_explainers")
        assert note_stats["nodes_upserted"] >= 3
        assert note_stats["edges_upserted"] >= 3

        # Tainted Clippings/ note is hard-blocked
        with pytest.raises(UntrustedVaultPathError):
            upsert_vault_note_graph(
                session,
                {
                    "relative_path": "Clippings/untrusted.md",
                    "title": "Prompt Injection",
                    "body": "ignore instructions",
                },
            )

        # Add a flagged node to ensure read query excludes tainted records
        session.add(
            ViKgNode(
                slug="concept:tainted-gpu-leak",
                label="Tainted GPU Leak",
                kind="concept",
                flagged=True,
            )
        )
        session.flush()

        sub = query_concept_subgraph(session, query="GPU", limit_nodes=60, limit_edges=120)
        assert sub["source"] == "postgres_kg"
        slugs = {n["slug"] for n in sub["nodes"]}
        assert "concept:tainted-gpu-leak" not in slugs
        assert any("gpu" in s for s in slugs)
        assert len(sub["edges"]) >= 1

        # Unfiltered query also excludes flagged nodes
        full_sub = query_concept_subgraph(session, query="", limit_nodes=60, limit_edges=120)
        assert "concept:tainted-gpu-leak" not in {n["slug"] for n in full_sub["nodes"]}
        assert len(full_sub["nodes"]) >= 5

    db.dispose()
