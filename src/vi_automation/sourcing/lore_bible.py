"""Profile 3 (scifi_original_shorts) 100% air-gapped Postgres Lore Bible & State Machine.

Zero external scraping or network imports. Implements:
- Persistent World / Character / Timeline / Physics canon stored in `lore_entries`.
- U5 Character & Prop Reference Sheet SHA-256 integrity tracking.
- Deterministic Narrative State Machine:
  SEED_SELECT -> CONTINUITY_RETRIEVE -> DRAFT_AND_MUTATE -> CONTINUITY_AUDIT -> HITL_CANON_COMMIT.
"""

from __future__ import annotations

import hashlib
import math
import re
from collections.abc import Sequence
from enum import StrEnum
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from vi_automation.db.models import LoreEntry

_SHA256_RE = re.compile(r"^[0-9a-fA-F]{64}$")


class LoreState(StrEnum):
    """Deterministic lifecycle states for Profile 3 serialized storytelling."""

    SEED_SELECT = "SEED_SELECT"
    CONTINUITY_RETRIEVE = "CONTINUITY_RETRIEVE"
    DRAFT_AND_MUTATE = "DRAFT_AND_MUTATE"
    CONTINUITY_AUDIT = "CONTINUITY_AUDIT"
    HITL_CANON_COMMIT = "HITL_CANON_COMMIT"


_ALLOWED_TRANSITIONS: dict[LoreState, set[LoreState]] = {
    LoreState.SEED_SELECT: {LoreState.CONTINUITY_RETRIEVE},
    LoreState.CONTINUITY_RETRIEVE: {LoreState.DRAFT_AND_MUTATE},
    LoreState.DRAFT_AND_MUTATE: {LoreState.CONTINUITY_AUDIT},
    LoreState.CONTINUITY_AUDIT: {LoreState.HITL_CANON_COMMIT, LoreState.DRAFT_AND_MUTATE},
    LoreState.HITL_CANON_COMMIT: {LoreState.SEED_SELECT},
}


class LoreTransitionError(RuntimeError):
    """Raised on illegal state machine transitions or unapproved canon commits."""


class CharacterReferenceSheet(BaseModel):
    """U5 immutable character/prop visual reference sheet tracked by SHA-256."""

    model_config = ConfigDict(extra="forbid")

    entity_key: str = Field(min_length=1)
    name: str = Field(min_length=1)
    sheet_path: str = Field(min_length=1)
    sheet_sha256: str = Field(min_length=64, max_length=64)
    visual_dna_prompt: str = Field(min_length=1)
    voice_profile_id: str | None = None

    @field_validator("sheet_sha256")
    @classmethod
    def _validate_sha256(cls, value: str) -> str:
        if not _SHA256_RE.match(value):
            raise ValueError("sheet_sha256 must be a 64-character hex digest")
        return value.lower()


class CanonMutation(BaseModel):
    """Proposed world/character/timeline mutation produced by a draft episode."""

    model_config = ConfigDict(extra="forbid")

    entity_key: str = Field(min_length=1)
    kind: str = Field(min_length=1)
    name: str = Field(min_length=1)
    new_status: str | None = None
    summary: str = Field(min_length=1)
    epoch: str | None = None
    seq_order: int = Field(default=0, ge=0)
    canon_facts_patch: dict[str, Any] = Field(default_factory=dict)


class SpeculativeEpisodeDraft(BaseModel):
    """Profile 3 episode draft audited before human approval and canon commit."""

    model_config = ConfigDict(extra="forbid")

    episode_id: str = Field(min_length=1)
    world_slug: str = Field(min_length=1)
    arc_key: str = Field(min_length=1)
    title: str = Field(min_length=1)
    narrative_structure: str = Field(min_length=1)
    pov_entity_key: str = Field(min_length=1)
    speaking_entity_keys: list[str] = Field(default_factory=list)
    is_flashback: bool = False
    narration_summary: str = Field(min_length=1)
    reference_sheet_sha256s: dict[str, str] = Field(default_factory=dict)
    proposed_mutations: list[CanonMutation] = Field(default_factory=list)
    embedding: list[float] | None = None


class ContinuityPacket(BaseModel):
    """Bounded canonical context retrieved before drafting an episode."""

    model_config = ConfigDict(extra="forbid")

    world_slug: str
    physics_rules: list[dict[str, Any]] = Field(default_factory=list)
    dead_or_destroyed_keys: list[str] = Field(default_factory=list)
    active_entities: list[dict[str, Any]] = Field(default_factory=list)
    timeline_events: list[dict[str, Any]] = Field(default_factory=list)
    character_sheets: dict[str, str] = Field(default_factory=dict)
    max_seq_order: int = 0


class ContinuityAuditResult(BaseModel):
    """Deterministic audit verdict blocking dead-character speech, physics breaks, and U5 drift."""

    model_config = ConfigDict(extra="forbid")

    passed: bool
    violations: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    checked_entities: list[str] = Field(default_factory=list)


def compute_file_sha256(path: Path) -> str:
    """Compute SHA-256 digest of a local character/prop reference sheet."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _cosine(a: Sequence[float], b: Sequence[float]) -> float:
    if len(a) != len(b) or not a:
        return 0.0
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)


class LoreBibleRepository:
    """SQLAlchemy-backed repository for Profile 3 air-gapped Lore Bible canon."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def upsert_entry(
        self,
        *,
        entry_key: str,
        world_slug: str,
        kind: str,
        name: str,
        status: str = "active",
        epoch: str | None = None,
        seq_order: int = 0,
        summary: str = "",
        visual_dna_prompt: str | None = None,
        voice_profile_id: str | None = None,
        character_sheet_path: str | None = None,
        character_sheet_sha256: str | None = None,
        canon_facts: dict[str, Any] | None = None,
        is_canon: bool = True,
        source_episode_id: str | None = None,
        embedding: list[float] | None = None,
    ) -> LoreEntry:
        """Insert or update a LoreEntry with optional U5 reference sheet SHA-256 validation."""
        if character_sheet_sha256 is not None and not _SHA256_RE.match(character_sheet_sha256):
            raise ValueError("character_sheet_sha256 must be a 64-character hex digest")

        existing = self.session.execute(
            select(LoreEntry).where(LoreEntry.entry_key == entry_key)
        ).scalar_one_or_none()
        if existing is None:
            entry = LoreEntry(
                entry_key=entry_key,
                world_slug=world_slug,
                kind=kind,
                name=name,
                status=status,
                epoch=epoch,
                seq_order=seq_order,
                summary=summary,
                visual_dna_prompt=visual_dna_prompt,
                voice_profile_id=voice_profile_id,
                character_sheet_path=character_sheet_path,
                character_sheet_sha256=(
                    character_sheet_sha256.lower() if character_sheet_sha256 else None
                ),
                canon_facts=canon_facts or {},
                is_canon=is_canon,
                source_episode_id=source_episode_id,
                embedding=embedding,
            )
            self.session.add(entry)
            self.session.flush()
            return entry

        existing.world_slug = world_slug
        existing.kind = kind
        existing.name = name
        existing.status = status
        existing.epoch = epoch
        existing.seq_order = seq_order
        existing.summary = summary
        existing.visual_dna_prompt = visual_dna_prompt
        existing.voice_profile_id = voice_profile_id
        existing.character_sheet_path = character_sheet_path
        existing.character_sheet_sha256 = (
            character_sheet_sha256.lower() if character_sheet_sha256 else None
        )
        existing.canon_facts = canon_facts if canon_facts is not None else existing.canon_facts
        existing.is_canon = is_canon
        existing.source_episode_id = source_episode_id
        if embedding is not None:
            existing.embedding = embedding
        self.session.flush()
        return existing

    def register_character_sheet(
        self,
        world_slug: str,
        sheet: CharacterReferenceSheet,
        *,
        status: str = "alive",
        summary: str = "",
    ) -> LoreEntry:
        """Persist a canonical character/prop entry with its U5 reference sheet SHA-256."""
        return self.upsert_entry(
            entry_key=sheet.entity_key,
            world_slug=world_slug,
            kind="character",
            name=sheet.name,
            status=status,
            summary=summary,
            visual_dna_prompt=sheet.visual_dna_prompt,
            voice_profile_id=sheet.voice_profile_id,
            character_sheet_path=sheet.sheet_path,
            character_sheet_sha256=sheet.sheet_sha256,
            is_canon=True,
        )

    def list_canon_entries(self, world_slug: str, kind: str | None = None) -> list[LoreEntry]:
        stmt = select(LoreEntry).where(
            LoreEntry.world_slug == world_slug,
            LoreEntry.is_canon.is_(True),
        )
        if kind is not None:
            stmt = stmt.where(LoreEntry.kind == kind)
        stmt = stmt.order_by(LoreEntry.seq_order.asc(), LoreEntry.id.asc())
        return list(self.session.execute(stmt).scalars().all())

    def retrieve_continuity_packet(
        self,
        world_slug: str,
        *,
        query_embedding: Sequence[float] | None = None,
        top_k: int = 10,
    ) -> ContinuityPacket:
        """Load hard physics rules, dead entities, character sheets, and top-k canon entries."""
        entries = self.list_canon_entries(world_slug)
        physics_rules: list[dict[str, Any]] = []
        dead_keys: list[str] = []
        active_entities: list[dict[str, Any]] = []
        timeline_events: list[dict[str, Any]] = []
        character_sheets: dict[str, str] = {}
        max_seq = 0

        scored_entries = entries
        if query_embedding is not None:
            scored_entries = sorted(
                entries,
                key=lambda e: _cosine(query_embedding, e.embedding or []),
                reverse=True,
            )

        for entry in entries:
            if entry.seq_order > max_seq:
                max_seq = entry.seq_order
            if entry.character_sheet_sha256:
                character_sheets[entry.entry_key] = entry.character_sheet_sha256
            if entry.kind == "physics":
                physics_rules.append(
                    {
                        "entry_key": entry.entry_key,
                        "name": entry.name,
                        "summary": entry.summary,
                        "canon_facts": entry.canon_facts,
                    }
                )
            elif entry.kind == "timeline":
                timeline_events.append(
                    {
                        "entry_key": entry.entry_key,
                        "epoch": entry.epoch,
                        "seq_order": entry.seq_order,
                        "summary": entry.summary,
                    }
                )
            elif entry.status in {"dead", "destroyed"}:
                dead_keys.append(entry.entry_key)

        for entry in scored_entries:
            if entry.kind in {
                "character",
                "faction",
                "artifact",
                "location",
                "tech",
            } and entry.status not in {"dead", "destroyed"}:
                active_entities.append(
                    {
                        "entry_key": entry.entry_key,
                        "name": entry.name,
                        "status": entry.status,
                        "summary": entry.summary,
                        "character_sheet_sha256": entry.character_sheet_sha256,
                    }
                )
            if len(active_entities) >= top_k:
                break

        return ContinuityPacket(
            world_slug=world_slug,
            physics_rules=physics_rules,
            dead_or_destroyed_keys=dead_keys,
            active_entities=active_entities,
            timeline_events=timeline_events,
            character_sheets=character_sheets,
            max_seq_order=max_seq,
        )

    def audit_continuity(
        self,
        draft: SpeculativeEpisodeDraft,
        *,
        last_narrative_structure: str | None = None,
        recent_episode_embeddings: Sequence[Sequence[float]] = (),
        max_similarity: float = 0.78,
    ) -> ContinuityAuditResult:
        """Audit a draft against dead characters, physics rules, U5 sheets, and repetition."""
        packet = self.retrieve_continuity_packet(draft.world_slug)
        violations: list[str] = []
        warnings: list[str] = []

        # 1. Dead/destroyed characters cannot speak or act as POV unless flashback.
        referenced = list(dict.fromkeys([draft.pov_entity_key, *draft.speaking_entity_keys]))
        dead_set = set(packet.dead_or_destroyed_keys)
        if not draft.is_flashback:
            for key in referenced:
                if key in dead_set:
                    violations.append(
                        f"Dead/destroyed entity {key!r} cannot speak or be POV outside a flashback"
                    )

        # 2. Hard physics rule violations (forbidden phrases in canon_facts.forbidden_terms).
        text_lower = f"{draft.title} {draft.narration_summary}".lower()
        for rule in packet.physics_rules:
            forbidden_terms = rule.get("canon_facts", {}).get("forbidden_terms") or []
            for term in forbidden_terms:
                if str(term).lower() in text_lower:
                    violations.append(
                        f"Physics rule {rule['name']!r} violated by forbidden term {term!r}"
                    )

        # 3. U5 Character/Prop Reference Sheet SHA-256 verification.
        for key in referenced:
            expected_sha = packet.character_sheets.get(key)
            if expected_sha is not None:
                provided_sha = draft.reference_sheet_sha256s.get(key)
                if not provided_sha:
                    violations.append(
                        f"U5 missing canonical reference_sheet_sha256 for entity {key!r}"
                    )
                elif provided_sha.lower() != expected_sha.lower():
                    violations.append(
                        f"U5 character sheet SHA-256 mismatch for {key!r}: "
                        f"expected {expected_sha}, got {provided_sha}"
                    )

        # 4. Anti-repetition of narrative structure across consecutive episodes.
        if last_narrative_structure and draft.narrative_structure == last_narrative_structure:
            violations.append(
                f"Consecutive narrative_structure repetition blocked: {draft.narrative_structure!r}"
            )

        # 5. Timeline monotonicity for non-flashback timeline mutations.
        if not draft.is_flashback:
            for mut in draft.proposed_mutations:
                if mut.kind == "timeline" and mut.seq_order <= packet.max_seq_order:
                    violations.append(
                        f"Timeline mutation {mut.entity_key!r} seq_order={mut.seq_order} "
                        f"must exceed current canon max_seq_order={packet.max_seq_order}"
                    )

        # 6. Semantic beat repetition check (< 0.78 cosine against recent episodes).
        if draft.embedding is not None:
            for idx, prev_vec in enumerate(recent_episode_embeddings):
                sim = _cosine(draft.embedding, prev_vec)
                if sim >= max_similarity:
                    violations.append(
                        f"Draft embedding cosine {sim:.3f} >= {max_similarity:.2f} "
                        f"against recent episode index {idx}"
                    )

        return ContinuityAuditResult(
            passed=not violations,
            violations=violations,
            warnings=warnings,
            checked_entities=referenced,
        )

    def commit_canon_mutations(
        self,
        draft: SpeculativeEpisodeDraft,
        audit_result: ContinuityAuditResult,
        *,
        human_approved: bool,
    ) -> list[LoreEntry]:
        """HITL gate: commit proposed mutations ONLY when audit passed AND human approved."""
        if not audit_result.passed:
            raise LoreTransitionError(
                f"Cannot commit canon for {draft.episode_id!r}: continuity audit failed "
                f"({'; '.join(audit_result.violations)})"
            )
        if not human_approved:
            raise LoreTransitionError(
                f"Cannot commit canon for {draft.episode_id!r}: "
                "human_approved=False (HITL required)"
            )

        committed: list[LoreEntry] = []
        for mut in draft.proposed_mutations:
            existing = self.session.execute(
                select(LoreEntry).where(LoreEntry.entry_key == mut.entity_key)
            ).scalar_one_or_none()
            merged_facts = dict(existing.canon_facts) if existing else {}
            merged_facts.update(mut.canon_facts_patch)
            entry = self.upsert_entry(
                entry_key=mut.entity_key,
                world_slug=draft.world_slug,
                kind=mut.kind,
                name=mut.name,
                status=mut.new_status or (existing.status if existing else "active"),
                epoch=mut.epoch or (existing.epoch if existing else None),
                seq_order=mut.seq_order or (existing.seq_order if existing else 0),
                summary=mut.summary,
                visual_dna_prompt=existing.visual_dna_prompt if existing else None,
                voice_profile_id=existing.voice_profile_id if existing else None,
                character_sheet_path=existing.character_sheet_path if existing else None,
                character_sheet_sha256=existing.character_sheet_sha256 if existing else None,
                canon_facts=merged_facts,
                is_canon=True,
                source_episode_id=draft.episode_id,
            )
            committed.append(entry)
        return committed


class LoreStateMachine:
    """Deterministic Profile 3 state machine enforcing ordered transitions & HITL canon commits."""

    def __init__(self, repo: LoreBibleRepository, world_slug: str) -> None:
        self.repo = repo
        self.world_slug = world_slug
        self.state: LoreState = LoreState.SEED_SELECT
        self.history: list[LoreState] = [LoreState.SEED_SELECT]
        self.packet: ContinuityPacket | None = None
        self.draft: SpeculativeEpisodeDraft | None = None
        self.audit_result: ContinuityAuditResult | None = None

    def _transition(self, target: LoreState) -> None:
        allowed = _ALLOWED_TRANSITIONS.get(self.state, set())
        if target not in allowed:
            raise LoreTransitionError(
                f"Illegal LoreStateMachine transition {self.state.value} -> {target.value}"
            )
        self.state = target
        self.history.append(target)

    def retrieve_continuity(
        self,
        *,
        query_embedding: Sequence[float] | None = None,
        top_k: int = 10,
    ) -> ContinuityPacket:
        self._transition(LoreState.CONTINUITY_RETRIEVE)
        self.packet = self.repo.retrieve_continuity_packet(
            self.world_slug, query_embedding=query_embedding, top_k=top_k
        )
        return self.packet

    def submit_draft(self, draft: SpeculativeEpisodeDraft) -> SpeculativeEpisodeDraft:
        if draft.world_slug != self.world_slug:
            raise LoreTransitionError(
                f"Draft world_slug {draft.world_slug!r} != state machine world {self.world_slug!r}"
            )
        self._transition(LoreState.DRAFT_AND_MUTATE)
        self.draft = draft
        self.audit_result = None
        return draft

    def run_audit(
        self,
        *,
        last_narrative_structure: str | None = None,
        recent_episode_embeddings: Sequence[Sequence[float]] = (),
    ) -> ContinuityAuditResult:
        if self.draft is None:
            raise LoreTransitionError("No draft submitted before CONTINUITY_AUDIT")
        self._transition(LoreState.CONTINUITY_AUDIT)
        self.audit_result = self.repo.audit_continuity(
            self.draft,
            last_narrative_structure=last_narrative_structure,
            recent_episode_embeddings=recent_episode_embeddings,
        )
        return self.audit_result

    def commit_canon(self, *, human_approved: bool) -> list[LoreEntry]:
        if self.draft is None or self.audit_result is None:
            raise LoreTransitionError("Cannot commit canon without an audited draft")
        committed = self.repo.commit_canon_mutations(
            self.draft, self.audit_result, human_approved=human_approved
        )
        self._transition(LoreState.HITL_CANON_COMMIT)
        return committed
