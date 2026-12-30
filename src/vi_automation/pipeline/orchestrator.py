"""Checkpoint-resumable story pipeline orchestrator (story -> verify -> dedup -> storyboard).

Supports both:
- Antigravity-authored StorySpec submissions (`ExecutionMode.ANTIGRAVITY_SPEC`).
- TUF autonomous local Ollama loops (`qwen3.5:4b` Reader/Script + `gemma4:e2b-it-qat` Verifier).
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from vi_automation.adapters.protocols import ScriptEngine
from vi_automation.db.models import Episode, EpisodeStageCheckpoint
from vi_automation.pipeline.dedup import (
    DedupAction,
    DedupDecision,
    DedupEngine,
    SQLAlchemyVectorBackend,
    text_to_deterministic_vector,
)
from vi_automation.pipeline.reader import QuarantinedReader
from vi_automation.pipeline.slm_director import FewShotExemplar, MultiPassScriptPipeline
from vi_automation.pipeline.verifier import FactVerifier
from vi_automation.pipeline.writer import StoryWriter
from vi_automation.schemas.intake import IntakeVerdict, SanitizedDocument
from vi_automation.schemas.profile import ChannelProfile
from vi_automation.schemas.story_spec import FactClaim, StorySpec

PIPELINE_STAGES: tuple[str, ...] = ("story", "audio", "assets", "render", "qa", "publish")


class ExecutionMode(StrEnum):
    """Supported Tier 1 / Tier 2 scripting orchestrator execution modes."""

    ANTIGRAVITY_SPEC = "antigravity_spec"
    LOCAL_OLLAMA_AUTONOMOUS = "local_ollama_autonomous"


class PipelineRunResult(BaseModel):
    """Outcome of running the checkpoint-resumable story pipeline."""

    model_config = ConfigDict(extra="forbid")

    episode_id: str
    mode: ExecutionMode
    completed_stages: list[str] = Field(default_factory=list)
    resumed_stages: list[str] = Field(default_factory=list)
    verified_claims_count: int = 0
    dedup_decisions: list[DedupDecision] = Field(default_factory=list)
    blocked_reason: str | None = None
    story_spec: StorySpec | None = None


class StoryPipelineOrchestrator:
    """Async checkpoint-resumable state orchestrator for story -> verify -> dedup -> storyboard."""

    def __init__(
        self,
        *,
        session: Session,
        reader: QuarantinedReader | None = None,
        verifier: FactVerifier | None = None,
        script_engine: ScriptEngine | None = None,
        multi_pass_director: MultiPassScriptPipeline | None = None,
        dedup_engine: DedupEngine | None = None,
        embedder: Callable[[str], list[float]] = text_to_deterministic_vector,
    ) -> None:
        self.session = session
        self.reader = reader
        self.verifier = verifier
        self.script_engine = script_engine
        self.multi_pass_director = multi_pass_director
        self.dedup_engine = dedup_engine or DedupEngine(SQLAlchemyVectorBackend(session))
        self.writer = StoryWriter(session)
        self.embedder = embedder

    def _ensure_placeholder_episode(
        self,
        episode_id: str,
        profile: ChannelProfile,
        title: str,
    ) -> Episode:
        existing = self.session.execute(
            select(Episode).where(Episode.episode_id == episode_id)
        ).scalar_one_or_none()
        if existing is not None:
            return existing
        ep = Episode(
            episode_id=episode_id,
            channel_profile_id=profile.profile_id,
            title=title,
            language_code=profile.language_code,
            status="draft",
            narrative_archetype="pending",
            hook_archetype="pending",
            hook_text="",
            story_spec_json={},
        )
        self.session.add(ep)
        self.session.flush()
        return ep

    def _get_completed_checkpoint(
        self, episode_id: str, stage: str
    ) -> EpisodeStageCheckpoint | None:
        cp = self.session.execute(
            select(EpisodeStageCheckpoint).where(
                EpisodeStageCheckpoint.episode_id == episode_id,
                EpisodeStageCheckpoint.stage == stage,
                EpisodeStageCheckpoint.status == "completed",
            )
        ).scalar_one_or_none()
        return cp

    async def run_autonomous(
        self,
        *,
        episode_id: str,
        topic: str,
        profile: ChannelProfile,
        source_docs: Sequence[SanitizedDocument],
        is_controversial: bool = False,
        few_shot_exemplars: Sequence[FewShotExemplar] = (),
    ) -> PipelineRunResult:
        """Run crash-safe resumable `story_read -> verify -> dedup -> storyboard` loop."""
        if (
            self.reader is None
            or self.verifier is None
            or (self.script_engine is None and self.multi_pass_director is None)
        ):
            raise RuntimeError(
                "Autonomous mode requires reader, verifier, and script_engine or "
                "multi_pass_director dependencies"
            )

        self._ensure_placeholder_episode(episode_id, profile, topic)
        completed_stages: list[str] = []
        resumed_stages: list[str] = []
        dedup_decisions: list[DedupDecision] = []

        clean_docs = [doc for doc in source_docs if doc.verdict == IntakeVerdict.CLEAN]

        # Stage 1: story_read (Quarantined Tool-less Reader)
        read_cp = self._get_completed_checkpoint(episode_id, "story_read")
        candidate_claims: list[FactClaim] = []
        if read_cp is not None:
            resumed_stages.append("story_read")
            candidate_claims = [
                FactClaim.model_validate(c) for c in read_cp.payload_json.get("claims", [])
            ]
        else:
            for doc in clean_docs:
                extracted = await self.reader.extract(doc)
                candidate_claims.extend(extracted.claims)
            self.writer.record_checkpoint(
                episode_id=episode_id,
                stage="story_read",
                status="completed",
                payload={"claims": [c.model_dump(mode="json") for c in candidate_claims]},
            )
            completed_stages.append("story_read")

        # Stage 2: verify (Cross-Family Verifier)
        verify_cp = self._get_completed_checkpoint(episode_id, "verify")
        verified_claims: list[FactClaim] = []
        if verify_cp is not None:
            resumed_stages.append("verify")
            verified_claims = [
                FactClaim.model_validate(c)
                for c in verify_cp.payload_json.get("verified_claims", [])
            ]
        else:
            for claim in candidate_claims:
                outcome = await self.verifier.verify_claim(
                    claim, source_docs, is_controversial=is_controversial
                )
                if outcome.verified and outcome.verified_claim is not None:
                    verified_claims.append(outcome.verified_claim)
            if not verified_claims:
                self.writer.record_checkpoint(
                    episode_id=episode_id,
                    stage="verify",
                    status="failed",
                    error_detail="Zero claims survived cross-family verification",
                )
                return PipelineRunResult(
                    episode_id=episode_id,
                    mode=ExecutionMode.LOCAL_OLLAMA_AUTONOMOUS,
                    completed_stages=completed_stages,
                    resumed_stages=resumed_stages,
                    verified_claims_count=0,
                    blocked_reason="zero_verified_claims",
                )
            self.writer.record_checkpoint(
                episode_id=episode_id,
                stage="verify",
                status="completed",
                payload={"verified_claims": [c.model_dump(mode="json") for c in verified_claims]},
            )
            completed_stages.append("verify")

        # Stage 3: dedup (L3 topic cooldown)
        topic_vec = self.embedder(topic)
        dedup_cp = self._get_completed_checkpoint(episode_id, "dedup")
        if dedup_cp is not None:
            resumed_stages.append("dedup")
        else:
            l3 = self.dedup_engine.check_l3_topic_cooldown(profile.profile_id, topic_vec)
            dedup_decisions.append(l3)
            if l3.action == DedupAction.BLOCK_TOPIC:
                self.writer.record_checkpoint(
                    episode_id=episode_id,
                    stage="dedup",
                    status="failed",
                    error_detail=l3.reason,
                )
                return PipelineRunResult(
                    episode_id=episode_id,
                    mode=ExecutionMode.LOCAL_OLLAMA_AUTONOMOUS,
                    completed_stages=completed_stages,
                    resumed_stages=resumed_stages,
                    verified_claims_count=len(verified_claims),
                    dedup_decisions=dedup_decisions,
                    blocked_reason=l3.reason,
                )
            self.writer.record_checkpoint(
                episode_id=episode_id,
                stage="dedup",
                status="completed",
                payload={"l3": l3.model_dump(mode="json")},
            )
            completed_stages.append("dedup")

        # Stage 4: storyboard (ScriptEngine + L4 hook check + Deterministic Writer commit)
        story_cp = self._get_completed_checkpoint(episode_id, "story")
        if story_cp is not None:
            resumed_stages.append("story")
            ep_row = self.session.execute(
                select(Episode).where(Episode.episode_id == episode_id)
            ).scalar_one()
            return PipelineRunResult(
                episode_id=episode_id,
                mode=ExecutionMode.LOCAL_OLLAMA_AUTONOMOUS,
                completed_stages=completed_stages,
                resumed_stages=resumed_stages,
                verified_claims_count=len(verified_claims),
                dedup_decisions=dedup_decisions,
                story_spec=StorySpec.model_validate(ep_row.story_spec_json),
            )

        if self.multi_pass_director is not None:
            mp_result = await self.multi_pass_director.generate_story_spec(
                episode_id=episode_id,
                topic=topic,
                profile=profile,
                verified_claims=verified_claims,
                exemplars=few_shot_exemplars,
            )
            draft_spec = mp_result.story_spec
        else:
            assert self.script_engine is not None
            context_lines = [f"{c.statement} (quote: {c.verbatim_quote})" for c in verified_claims]
            draft_spec = await self.script_engine.draft_story_spec(topic, profile, context_lines)
        # Attach verified claims & episode_id deterministically.
        updated_prov = draft_spec.provenance.model_copy(
            update={
                "claims": verified_claims,
                "source_excerpts": [doc.clean_text for doc in clean_docs],
            }
        )
        final_spec = draft_spec.model_copy(
            update={
                "episode_id": episode_id,
                "channel_profile_id": profile.profile_id,
                "provenance": updated_prov,
            }
        )

        hook_text = sorted(final_spec.beats, key=lambda b: b.order)[0].narration_text
        hook_vec = self.embedder(hook_text)
        l4 = self.dedup_engine.check_l4_hook_collision(profile.profile_id, hook_text, hook_vec)
        dedup_decisions.append(l4)
        if l4.action == DedupAction.REWRITE_HOOK:
            self.writer.record_checkpoint(
                episode_id=episode_id,
                stage="story",
                status="failed",
                error_detail=l4.reason,
            )
            return PipelineRunResult(
                episode_id=episode_id,
                mode=ExecutionMode.LOCAL_OLLAMA_AUTONOMOUS,
                completed_stages=completed_stages,
                resumed_stages=resumed_stages,
                verified_claims_count=len(verified_claims),
                dedup_decisions=dedup_decisions,
                blocked_reason=l4.reason,
            )

        self.writer.validate_and_commit_episode(
            final_spec,
            profile,
            topic_embedding=topic_vec,
            hook_embedding=hook_vec,
        )
        completed_stages.append("story")
        return PipelineRunResult(
            episode_id=episode_id,
            mode=ExecutionMode.LOCAL_OLLAMA_AUTONOMOUS,
            completed_stages=completed_stages,
            resumed_stages=resumed_stages,
            verified_claims_count=len(verified_claims),
            dedup_decisions=dedup_decisions,
            story_spec=final_spec,
        )

    async def run_antigravity_spec(
        self,
        *,
        spec: StorySpec,
        profile: ChannelProfile,
        reference_corpus: Sequence[str] = (),
    ) -> PipelineRunResult:
        """Validate, dedup-check, and checkpoint an Antigravity-authored StorySpec."""
        self._ensure_placeholder_episode(spec.episode_id, profile, spec.title)
        topic_vec = self.embedder(spec.title)
        hook_text = sorted(spec.beats, key=lambda b: b.order)[0].narration_text
        hook_vec = self.embedder(hook_text)

        l3 = self.dedup_engine.check_l3_topic_cooldown(profile.profile_id, topic_vec)
        l4 = self.dedup_engine.check_l4_hook_collision(profile.profile_id, hook_text, hook_vec)
        decisions = [l3, l4]

        for decision in decisions:
            if decision.action in {DedupAction.BLOCK_TOPIC, DedupAction.REWRITE_HOOK}:
                self.writer.record_checkpoint(
                    episode_id=spec.episode_id,
                    stage="dedup",
                    status="failed",
                    error_detail=decision.reason,
                )
                return PipelineRunResult(
                    episode_id=spec.episode_id,
                    mode=ExecutionMode.ANTIGRAVITY_SPEC,
                    verified_claims_count=len(spec.provenance.claims),
                    dedup_decisions=decisions,
                    blocked_reason=decision.reason,
                )

        self.writer.record_checkpoint(
            episode_id=spec.episode_id,
            stage="dedup",
            status="completed",
            payload={"decisions": [d.model_dump(mode="json") for d in decisions]},
        )
        self.writer.validate_and_commit_episode(
            spec,
            profile,
            topic_embedding=topic_vec,
            hook_embedding=hook_vec,
            reference_corpus=reference_corpus,
        )
        return PipelineRunResult(
            episode_id=spec.episode_id,
            mode=ExecutionMode.ANTIGRAVITY_SPEC,
            completed_stages=["dedup", "story"],
            verified_claims_count=len(spec.provenance.claims),
            dedup_decisions=decisions,
            story_spec=spec,
        )
