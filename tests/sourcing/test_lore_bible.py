"""Tests for Profile 3 air-gapped Lore Bible, U5 SHA-256 sheets, and narrative state machine."""

from __future__ import annotations

import pytest

from vi_automation.db.session import DatabaseManager
from vi_automation.sourcing.lore_bible import (
    CanonMutation,
    CharacterReferenceSheet,
    LoreBibleRepository,
    LoreState,
    LoreStateMachine,
    LoreTransitionError,
    SpeculativeEpisodeDraft,
)

SHEET_SHA = "1" * 64
WRONG_SHA = "2" * 64


def _seed_world(repo: LoreBibleRepository) -> None:
    repo.upsert_entry(
        entry_key="phys-ftl",
        world_slug="solaris-9",
        kind="physics",
        name="No Faster-Than-Light Comms",
        summary="All messages obey light-speed delay.",
        canon_facts={"forbidden_terms": ["instantaneous warp radio", "ftl telepathy"]},
        is_canon=True,
    )
    repo.register_character_sheet(
        "solaris-9",
        CharacterReferenceSheet(
            entity_key="char-kestrel",
            name="Commander Kestrel",
            sheet_path="data/lore/kestrel_3angle.png",
            sheet_sha256=SHEET_SHA,
            visual_dna_prompt="Weathered orbital engineer in amber EVA suit, scar on left brow",
            voice_profile_id="pilot",
        ),
        status="alive",
    )
    repo.upsert_entry(
        entry_key="char-vance",
        world_slug="solaris-9",
        kind="character",
        name="Dr. Vance",
        status="dead",
        summary="Lost during the Europa relay collapse.",
        is_canon=True,
    )
    repo.upsert_entry(
        entry_key="ev-001",
        world_slug="solaris-9",
        kind="timeline",
        name="Relay Collapse",
        epoch="Year 2144",
        seq_order=10,
        summary="Relay 4 goes silent.",
        is_canon=True,
    )


def test_lore_state_machine_full_lifecycle_and_hitl_gate() -> None:
    db = DatabaseManager("sqlite:///:memory:")
    db.create_all()

    with db.session() as session:
        repo = LoreBibleRepository(session)
        _seed_world(repo)
        sm = LoreStateMachine(repo, "solaris-9")

        # Illegal jump directly to audit fails
        with pytest.raises(LoreTransitionError):
            sm.run_audit()

        packet = sm.retrieve_continuity()
        assert sm.state == LoreState.CONTINUITY_RETRIEVE
        assert "char-vance" in packet.dead_or_destroyed_keys
        assert packet.character_sheets["char-kestrel"] == SHEET_SHA
        assert packet.max_seq_order == 10

        good_draft = SpeculativeEpisodeDraft(
            episode_id="scifi-ep-02",
            world_slug="solaris-9",
            arc_key="arc-relay",
            title="The 42-Minute Delay",
            narrative_structure="countdown",
            pov_entity_key="char-kestrel",
            speaking_entity_keys=["char-kestrel"],
            narration_summary="Kestrel waits 42 minutes for a light-speed beacon reply.",
            reference_sheet_sha256s={"char-kestrel": SHEET_SHA},
            proposed_mutations=[
                CanonMutation(
                    entity_key="ev-002",
                    kind="timeline",
                    name="Beacon Reply Received",
                    summary="A corrupted signal arrives from Relay 4.",
                    epoch="Year 2144",
                    seq_order=20,
                )
            ],
        )
        sm.submit_draft(good_draft)
        audit = sm.run_audit(last_narrative_structure="bottle")
        assert audit.passed is True
        assert sm.state == LoreState.CONTINUITY_AUDIT

        # HITL gate: human_approved=False refuses commit and leaves canon untouched!
        with pytest.raises(LoreTransitionError, match="human_approved=False"):
            sm.commit_canon(human_approved=False)
        assert len(repo.list_canon_entries("solaris-9", kind="timeline")) == 1

        # Approved commit updates canon cleanly and transitions to HITL_CANON_COMMIT
        committed = sm.commit_canon(human_approved=True)
        assert len(committed) == 1
        assert sm.state == LoreState.HITL_CANON_COMMIT
        assert len(repo.list_canon_entries("solaris-9", kind="timeline")) == 2

    db.dispose()


def test_lore_continuity_audit_catches_dead_speaker_physics_u5_and_repeat() -> None:
    db = DatabaseManager("sqlite:///:memory:")
    db.create_all()

    with db.session() as session:
        repo = LoreBibleRepository(session)
        _seed_world(repo)

        broken_draft = SpeculativeEpisodeDraft(
            episode_id="scifi-ep-bad",
            world_slug="solaris-9",
            arc_key="arc-relay",
            title="Impossible Call",
            narrative_structure="bottle",
            pov_entity_key="char-kestrel",
            speaking_entity_keys=["char-vance"],  # Dead character speaking!
            narration_summary=(
                "Vance calls Kestrel over instantaneous warp radio."  # Physics break!
            ),
            reference_sheet_sha256s={"char-kestrel": WRONG_SHA},  # U5 SHA mismatch!
            proposed_mutations=[
                CanonMutation(
                    entity_key="ev-backwards",
                    kind="timeline",
                    name="Out of order",
                    summary="Happens before seq 10",
                    seq_order=5,  # Non-monotonic!
                )
            ],
            embedding=[1.0, 0.0, 0.0],
        )

        audit = repo.audit_continuity(
            broken_draft,
            last_narrative_structure="bottle",  # Repeated structure!
            recent_episode_embeddings=[[0.99, 0.01, 0.0]],  # Cosine >= 0.78!
        )
        assert audit.passed is False
        joined = "\n".join(audit.violations)
        assert "Dead/destroyed entity 'char-vance'" in joined
        assert "Physics rule" in joined
        assert "U5 character sheet SHA-256 mismatch" in joined
        assert "Consecutive narrative_structure repetition" in joined
        assert "must exceed current canon max_seq_order=10" in joined
        assert "Draft embedding cosine" in joined

        # Flashback permits dead character speaking when other rules pass
        flashback = SpeculativeEpisodeDraft(
            episode_id="scifi-ep-fb",
            world_slug="solaris-9",
            arc_key="arc-relay",
            title="Before Europa",
            narrative_structure="epistolary_log",
            pov_entity_key="char-kestrel",
            speaking_entity_keys=["char-vance"],
            is_flashback=True,
            narration_summary="Recorded log from before the collapse.",
            reference_sheet_sha256s={"char-kestrel": SHEET_SHA},
        )
        fb_audit = repo.audit_continuity(flashback, last_narrative_structure="bottle")
        assert fb_audit.passed is True

    db.dispose()
