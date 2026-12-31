"""U23 Verbal RL (Reflexion): Beat-cliff causal critique memory & semantic retrieval."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from vi_automation.analytics.cliff_attribution import BeatCliffAttribution
from vi_automation.pipeline.dedup import cosine_similarity, text_to_deterministic_vector


class ReflexionEntry(BaseModel):
    """Single episodic causal lesson stored after beat-cliff or rewatch-spike analysis."""

    model_config = ConfigDict(extra="forbid")

    entry_id: str = Field(min_length=1)
    episode_id: str = Field(min_length=1)
    channel_profile_id: str = Field(min_length=1)
    topic: str = Field(min_length=1)
    valence: Literal["winning_lesson", "failure_critique"]
    cliff_tags: list[str] = Field(default_factory=list)
    reflection_text: str = Field(min_length=1)
    real_reward: float = Field(ge=0.0, le=1.0)
    topic_embedding: list[float] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class ReflexionRetrieval(BaseModel):
    """Top semantically relevant winning lessons & critiques for Pass 3/4 prompt injection."""

    model_config = ConfigDict(extra="forbid")

    winning_lessons: list[ReflexionEntry] = Field(default_factory=list)
    failure_critiques: list[ReflexionEntry] = Field(default_factory=list)


def build_causal_cliff_reflection(
    *,
    episode_id: str,
    channel_profile_id: str,
    topic: str,
    attributions: Sequence[BeatCliffAttribution],
    real_reward: float,
    topic_embedding: Sequence[float] | None = None,
) -> ReflexionEntry:
    """Distill beat-cliff attributions into a crisp 2-sentence causal Reflexion lesson."""
    hook_cliffs = [a for a in attributions if a.cliff_tag == "hook_cliff"]
    mid_drops = [a for a in attributions if a.cliff_tag == "mid_drop"]
    rewatches = [a for a in attributions if a.cliff_tag == "rewatch_spike"]

    if hook_cliffs or mid_drops:
        valence: Literal["winning_lesson", "failure_critique"] = "failure_critique"
        tags = sorted({a.cliff_tag for a in (*hook_cliffs, *mid_drops)})
        parts: list[str] = []
        if hook_cliffs:
            hc = hook_cliffs[0]
            parts.append(
                f"Opening beat {hc.beat_id} triggered a hook_cliff "
                f"(end retention {hc.retention_end_ratio:.0%}, grammar={hc.visual_grammar}, "
                f"block={hc.registry_block_id}); tighten 0-2s visual motion and specificity."
            )
        if mid_drops:
            md = max(mid_drops, key=lambda x: x.drop_velocity_per_s)
            parts.append(
                f"Mid-episode beat {md.beat_id} ({md.start_s:.1f}s-{md.end_s:.1f}s) spiked drop "
                f"velocity ({md.drop_velocity_per_s:.3f}/s, grammar={md.visual_grammar}); "
                "inject a concrete number or visual pattern interrupt earlier."
            )
        text = " ".join(parts[:2])
    elif rewatches:
        valence = "winning_lesson"
        tags = ["rewatch_spike"]
        best = min(rewatches, key=lambda x: x.drop_velocity_per_s)
        text = (
            f"Beat {best.beat_id} ({best.visual_grammar}, block={best.registry_block_id}) "
            f"generated a rewatch_spike (velocity {best.drop_velocity_per_s:.3f}/s). "
            "Replicate this visual density and pacing contrast on similar topics."
        )
    else:
        valence = "winning_lesson" if real_reward >= 0.65 else "failure_critique"
        tags = ["stable"]
        if valence == "winning_lesson":
            text = (
                f"Episode {episode_id} held stable retention (R_real={real_reward:.2f}) without "
                "cliff drops. Preserve current hook specificity while rotating visual grammar."
            )
        else:
            text = (
                f"Episode {episode_id} had flat retention (R_real={real_reward:.2f}). "
                "Increase concrete curiosity tension and vocal pacing contrast."
            )

    vec = (
        [float(v) for v in topic_embedding]
        if topic_embedding is not None
        else text_to_deterministic_vector(topic, dim=64)
    )
    return ReflexionEntry(
        entry_id=f"refl-{episode_id}",
        episode_id=episode_id,
        channel_profile_id=channel_profile_id,
        topic=topic,
        valence=valence,
        cliff_tags=tags,
        reflection_text=text,
        real_reward=max(0.0, min(1.0, real_reward)),
        topic_embedding=vec,
    )


class ReflexionMemoryStore:
    """In-memory / serializable episodic reflection store for Pass 3 & Pass 4 retrieval."""

    def __init__(self, entries: Sequence[ReflexionEntry] = ()) -> None:
        self._entries: list[ReflexionEntry] = list(entries)

    def add(self, entry: ReflexionEntry) -> None:
        self._entries.append(entry)

    def retrieve_for_topic(
        self,
        *,
        channel_profile_id: str,
        topic: str,
        topic_embedding: Sequence[float] | None = None,
        top_winners: int = 2,
        top_failures: int = 2,
    ) -> ReflexionRetrieval:
        """Retrieve most relevant winning lessons and failure critiques for `topic`."""
        scoped = [e for e in self._entries if e.channel_profile_id == channel_profile_id]
        if not scoped:
            return ReflexionRetrieval()

        dim = len(scoped[0].topic_embedding) if scoped[0].topic_embedding else 64
        query_vec = (
            [float(v) for v in topic_embedding]
            if topic_embedding is not None
            else text_to_deterministic_vector(topic, dim=dim)
        )

        def _score(entry: ReflexionEntry) -> tuple[float, float]:
            sim = (
                cosine_similarity(query_vec, entry.topic_embedding)
                if len(entry.topic_embedding) == len(query_vec)
                else 0.0
            )
            return (sim, entry.real_reward)

        winners = sorted(
            [e for e in scoped if e.valence == "winning_lesson"],
            key=_score,
            reverse=True,
        )[:top_winners]
        failures = sorted(
            [e for e in scoped if e.valence == "failure_critique"],
            key=lambda e: (_score(e)[0], -e.real_reward),
            reverse=True,
        )[:top_failures]

        return ReflexionRetrieval(winning_lessons=winners, failure_critiques=failures)
