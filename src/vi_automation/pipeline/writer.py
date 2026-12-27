"""Deterministic Writer committing verified claims, stories, episodes, and rotation history."""

from __future__ import annotations

import hashlib
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from vi_automation.compliance.disclosure import evaluate_synthetic_disclosure
from vi_automation.compliance.licenses import validate_story_spec_compliance
from vi_automation.compliance.pacing import check_script_originality, lint_story_pacing
from vi_automation.compliance.rotation import check_visual_grammar_rotation
from vi_automation.db.models import (
    Episode,
    EpisodeStageCheckpoint,
    MediaAssetLedger,
    StoryCluster,
    VerifiedClaim,
    VisualRotationHistoryRow,
)
from vi_automation.schemas.profile import ChannelProfile
from vi_automation.schemas.story_spec import FactClaim, StorySpec, VisualGrammar


def _layout_fingerprint(spec: StorySpec) -> str:
    payload = "|".join(
        [
            spec.narrative_archetype,
            spec.hook_archetype,
            *(g.value for g in spec.visual_grammar_plan),
        ]
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


class StoryWriter:
    """Deterministic Python writer with zero LLM/network side effects (CaMeL Writer)."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def upsert_story_cluster(
        self,
        *,
        cluster_key: str,
        channel_profile_id: str,
        canonical_title: str,
        summary: str = "",
        centroid_embedding: list[float] | None = None,
        distinct_domain_count: int = 1,
    ) -> StoryCluster:
        existing = self.session.execute(
            select(StoryCluster).where(StoryCluster.cluster_key == cluster_key)
        ).scalar_one_or_none()
        if existing is None:
            cluster = StoryCluster(
                cluster_key=cluster_key,
                channel_profile_id=channel_profile_id,
                canonical_title=canonical_title,
                summary=summary,
                centroid_embedding=centroid_embedding,
                document_count=1,
                distinct_domain_count=distinct_domain_count,
                status="open",
            )
            self.session.add(cluster)
            self.session.flush()
            return cluster

        existing.document_count += 1
        existing.distinct_domain_count = max(existing.distinct_domain_count, distinct_domain_count)
        if centroid_embedding is not None:
            existing.centroid_embedding = centroid_embedding
        self.session.flush()
        return existing

    def commit_verified_claims(
        self,
        claims: Sequence[FactClaim],
        *,
        story_cluster: StoryCluster | None = None,
        episode: Episode | None = None,
        subject_prefix: str = "claim",
        is_controversial: bool = False,
    ) -> list[VerifiedClaim]:
        """Persist verified FactClaim entries (refusing any flagged_untrusted claim)."""
        persisted: list[VerifiedClaim] = []
        for claim in claims:
            if claim.flagged_untrusted:
                raise ValueError(f"Writer refused flagged_untrusted claim {claim.claim_id!r}")
            existing = self.session.execute(
                select(VerifiedClaim).where(VerifiedClaim.claim_id == claim.claim_id)
            ).scalar_one_or_none()
            if existing is not None:
                if episode is not None:
                    existing.episode_id = episode.id
                persisted.append(existing)
                continue
            row = VerifiedClaim(
                claim_id=claim.claim_id,
                story_cluster_id=story_cluster.id if story_cluster else None,
                episode_id=episode.id if episode else None,
                subject_key=f"{subject_prefix}:{claim.claim_id}",
                statement=claim.statement,
                verbatim_quote=claim.verbatim_quote,
                source_urls=list(claim.source_urls),
                registrable_domains=list(claim.registrable_domains),
                is_official_primary_source=claim.is_official_primary_source,
                is_controversial=is_controversial,
                verified_by=claim.verified_by,
            )
            self.session.add(row)
            persisted.append(row)
        self.session.flush()
        return persisted

    def recent_visual_grammar_sequences(
        self, channel_profile_id: str, *, window: int = 5
    ) -> list[list[VisualGrammar]]:
        """Load the last `window` visual-grammar sequences for a profile (oldest first)."""
        rows = (
            self.session.execute(
                select(VisualRotationHistoryRow)
                .where(VisualRotationHistoryRow.channel_profile_id == channel_profile_id)
                .order_by(
                    VisualRotationHistoryRow.recorded_at.desc(), VisualRotationHistoryRow.id.desc()
                )
                .limit(window)
            )
            .scalars()
            .all()
        )
        rows.reverse()
        return [[VisualGrammar(g) for g in row.visual_grammar_sequence] for row in rows]

    def validate_and_commit_episode(
        self,
        spec: StorySpec,
        profile: ChannelProfile,
        *,
        story_cluster: StoryCluster | None = None,
        topic_embedding: list[float] | None = None,
        hook_embedding: list[float] | None = None,
        reference_corpus: Sequence[str] = (),
        rotation_window: int = 5,
    ) -> tuple[Episode, list[str]]:
        """Run VSEC-39, U8 pacing, G5 8-gram originality, and rotation checks, then persist."""
        # 1. VSEC-39 commercial license & audio claim-free check.
        attributions = validate_story_spec_compliance(spec)

        # 2. U8 pacing, 3-second hook, and pattern-interrupt check.
        pacing_notes = lint_story_pacing(spec)

        # 3. G5 <= 15% 8-gram anti-plagiarism check.
        full_narration = " ".join(beat.narration_text for beat in spec.beats)
        references = [*spec.provenance.source_excerpts, *reference_corpus]
        if references:
            check_script_originality(
                script_text=full_narration,
                reference_texts=references,
                max_overlap=profile.max_8gram_overlap,
            )

        # 4. Anti-template visual-grammar rotation check.
        recent_sequences = self.recent_visual_grammar_sequences(
            profile.profile_id, window=rotation_window
        )
        check_visual_grammar_rotation(
            spec.visual_grammar_plan, recent_sequences, window=rotation_window
        )

        # 5. Programmatic synthetic-media disclosure evaluation.
        disclosure = evaluate_synthetic_disclosure(spec)
        if (
            disclosure.youtube_contains_synthetic_media
            and not spec.contains_realistic_synthetic_media
        ):
            spec = spec.model_copy(update={"contains_realistic_synthetic_media": True})

        first_beat_text = sorted(spec.beats, key=lambda b: b.order)[0].narration_text
        existing = self.session.execute(
            select(Episode).where(Episode.episode_id == spec.episode_id)
        ).scalar_one_or_none()
        if existing is None:
            episode = Episode(
                episode_id=spec.episode_id,
                channel_profile_id=profile.profile_id,
                story_cluster_id=story_cluster.id if story_cluster else None,
                title=spec.title,
                language_code=spec.language_code,
                status="storyboarding",
                narrative_archetype=spec.narrative_archetype,
                hook_archetype=spec.hook_archetype,
                hook_text=first_beat_text,
                topic_embedding=topic_embedding,
                hook_embedding=hook_embedding,
                story_spec_json=spec.model_dump(mode="json"),
                contains_realistic_synthetic_media=spec.contains_realistic_synthetic_media,
                seamless_loop=spec.seamless_loop,
            )
            self.session.add(episode)
            self.session.flush()
        else:
            episode = existing
            episode.title = spec.title
            episode.story_spec_json = spec.model_dump(mode="json")
            episode.hook_text = first_beat_text
            episode.topic_embedding = topic_embedding
            episode.hook_embedding = hook_embedding
            episode.contains_realistic_synthetic_media = spec.contains_realistic_synthetic_media
            episode.status = "storyboarding"
            self.session.flush()

        # Persist verified claims and media asset ledger entries attached to StorySpec.
        if spec.provenance.claims:
            self.commit_verified_claims(
                spec.provenance.claims,
                story_cluster=story_cluster,
                episode=episode,
                subject_prefix=spec.episode_id,
            )
        for asset in spec.provenance.media_assets:
            exists_asset = self.session.execute(
                select(MediaAssetLedger).where(MediaAssetLedger.asset_id == asset.asset_id)
            ).scalar_one_or_none()
            if exists_asset is None:
                self.session.add(
                    MediaAssetLedger(
                        asset_id=asset.asset_id,
                        episode_id=episode.id,
                        asset_sha256=asset.sha256,
                        source_platform=asset.source_name,
                        source_url=asset.source_url,
                        model_id=asset.model_id,
                        license_code=asset.license_code,
                        commercial_cleared=asset.commercial_cleared,
                        share_alike_required=asset.share_alike_required,
                        attribution_required=asset.attribution_required,
                        attribution_line=asset.attribution_text,
                        is_audio=asset.is_audio,
                        content_id_claim_free=asset.content_id_claim_free,
                        is_synthetic_realistic=asset.is_synthetic_realistic,
                        intake_verdict="clean",
                    )
                )

        # Record visual-grammar rotation ledger row.
        existing_rot = self.session.execute(
            select(VisualRotationHistoryRow).where(
                VisualRotationHistoryRow.episode_id == spec.episode_id
            )
        ).scalar_one_or_none()
        if existing_rot is None:
            self.session.add(
                VisualRotationHistoryRow(
                    episode_id=spec.episode_id,
                    channel_profile_id=profile.profile_id,
                    narrative_archetype=spec.narrative_archetype,
                    hook_archetype=spec.hook_archetype,
                    visual_grammar_sequence=[g.value for g in spec.visual_grammar_plan],
                    layout_fingerprint=_layout_fingerprint(spec),
                )
            )

        self.record_checkpoint(
            episode_id=spec.episode_id,
            stage="story",
            status="completed",
            payload={"attributions": attributions, "pacing_notes": pacing_notes},
        )
        self.session.flush()
        return episode, [*attributions, *pacing_notes]

    def record_checkpoint(
        self,
        *,
        episode_id: str,
        stage: str,
        status: str,
        artifact_sha256: str | None = None,
        payload: dict[str, Any] | None = None,
        error_detail: str | None = None,
    ) -> EpisodeStageCheckpoint:
        """Atomically insert or update an EpisodeStageCheckpoint row for crash-safe resume."""
        existing = self.session.execute(
            select(EpisodeStageCheckpoint).where(
                EpisodeStageCheckpoint.episode_id == episode_id,
                EpisodeStageCheckpoint.stage == stage,
            )
        ).scalar_one_or_none()
        now = datetime.now(UTC)
        if existing is None:
            cp = EpisodeStageCheckpoint(
                episode_id=episode_id,
                stage=stage,
                status=status,
                artifact_sha256=artifact_sha256,
                payload_json=payload or {},
                error_detail=error_detail,
                started_at=now,
                completed_at=now if status == "completed" else None,
            )
            self.session.add(cp)
            self.session.flush()
            return cp

        existing.status = status
        if artifact_sha256 is not None:
            existing.artifact_sha256 = artifact_sha256
        if payload is not None:
            existing.payload_json = payload
        existing.error_detail = error_detail
        if status == "completed":
            existing.completed_at = now
        self.session.flush()
        return existing
