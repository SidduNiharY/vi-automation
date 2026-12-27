"""Tests for 4-Tier Semantic Deduplication (L1 exact, L2 0.90, L3 0.82/180d, L4 0.78)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from vi_automation.db.models import Episode, RawDocument, StoryCluster
from vi_automation.db.session import DatabaseManager
from vi_automation.pipeline.dedup import (
    DedupAction,
    DedupEngine,
    InMemoryVectorBackend,
    SQLAlchemyVectorBackend,
    VectorRecord,
    canonicalize_url,
    cosine_similarity,
    text_to_deterministic_vector,
)


def _unit_vec_with_cosine(target_cos: float, dim: int = 1024) -> list[float]:
    """Build a 1024-dim unit vector having exact cosine `target_cos` with basis e_0."""
    vec = [0.0] * dim
    vec[0] = target_cos
    vec[1] = (1.0 - target_cos * target_cos) ** 0.5
    return vec


def test_canonicalize_url_and_1024dim_cosine_math() -> None:
    u1 = canonicalize_url("HTTPS://Example.COM/article/?utm_source=hn&id=42#top")
    u2 = canonicalize_url("https://example.com/article?id=42&fbclid=xyz")
    assert u1 == u2 == "https://example.com/article?id=42"

    e0 = [1.0] + [0.0] * 1023
    v90 = _unit_vec_with_cosine(0.90)
    assert abs(cosine_similarity(e0, v90) - 0.90) < 1e-6
    assert len(text_to_deterministic_vector("hello world")) == 1024


def test_four_tier_dedup_thresholds_in_memory() -> None:
    now = datetime(2026, 12, 26, 12, 0, tzinfo=UTC)
    backend = InMemoryVectorBackend()
    e0 = tuple([1.0] + [0.0] * 1023)

    # Seed L1, L2, L3, L4 records
    backend.add_raw("raw-1", "https://arxiv.org/abs/2503.18813?utm_medium=rss", "a" * 64)
    backend.cluster_vectors.append(
        VectorRecord(
            record_id="cl-1",
            embedding=e0,
            created_at=now - timedelta(days=2),
            channel_profile_id="tech_ai_explainers",
        )
    )
    backend.episode_topic_vectors.append(
        VectorRecord(
            record_id="ep-old-1",
            embedding=e0,
            created_at=now - timedelta(days=90),
            channel_profile_id="tech_ai_explainers",
        )
    )
    backend.hook_vectors.append(
        VectorRecord(
            record_id="ep-old-1",
            embedding=e0,
            created_at=now - timedelta(days=10),
            channel_profile_id="tech_ai_explainers",
            text="Did you know sandboxes stop prompt injection dead in its tracks?",
        )
    )

    engine = DedupEngine(backend)

    # L1: URL tracking params stripped -> exact match skip; SHA-256 exact match skip
    assert (
        engine.check_l1_exact("https://arxiv.org/abs/2503.18813", "f" * 64).action
        == DedupAction.SKIP
    )
    assert engine.check_l1_exact("https://new.example.org/x", "a" * 64).action == DedupAction.SKIP
    assert engine.check_l1_exact("https://new.example.org/x", "f" * 64).action == DedupAction.ALLOW

    # L2: >= 0.90 merges cluster; 0.85 stays novel
    assert (
        engine.check_l2_cluster(_unit_vec_with_cosine(0.91), now=now).action
        == DedupAction.MERGE_CLUSTER
    )
    assert engine.check_l2_cluster(_unit_vec_with_cosine(0.85), now=now).action == DedupAction.ALLOW

    # L3: >= 0.82 blocks within 180d; 0.78 asks for sequel delta; >180d expires cleanly
    l3_block = engine.check_l3_topic_cooldown(
        "tech_ai_explainers", _unit_vec_with_cosine(0.83), now=now
    )
    assert l3_block.action == DedupAction.BLOCK_TOPIC
    l3_sequel = engine.check_l3_topic_cooldown(
        "tech_ai_explainers", _unit_vec_with_cosine(0.78), now=now
    )
    assert l3_sequel.action == DedupAction.REQUIRE_SEQUEL_DELTA
    l3_sequel_ok = engine.check_l3_topic_cooldown(
        "tech_ai_explainers",
        _unit_vec_with_cosine(0.78),
        has_verified_fact_delta=True,
        now=now,
    )
    assert l3_sequel_ok.action == DedupAction.ALLOW
    # After 181 days, same topic is allowed again
    l3_expired = engine.check_l3_topic_cooldown(
        "tech_ai_explainers",
        _unit_vec_with_cosine(0.95),
        now=now + timedelta(days=95),
    )
    assert l3_expired.action == DedupAction.ALLOW

    # L4: >= 0.78 cosine OR > 25% 3-gram overlap forces hook rewrite
    l4_cos = engine.check_l4_hook_collision(
        "tech_ai_explainers", "Completely fresh wording here", _unit_vec_with_cosine(0.79)
    )
    assert l4_cos.action == DedupAction.REWRITE_HOOK
    l4_tri = engine.check_l4_hook_collision(
        "tech_ai_explainers",
        "Did you know sandboxes stop prompt injection everywhere today?",
        _unit_vec_with_cosine(0.10),
    )
    assert l4_tri.action == DedupAction.REWRITE_HOOK
    l4_ok = engine.check_l4_hook_collision(
        "tech_ai_explainers",
        "Three cables under the ocean carry ninety percent of finance.",
        _unit_vec_with_cosine(0.20),
    )
    assert l4_ok.action == DedupAction.ALLOW


def test_sqlalchemy_vector_backend_end_to_end() -> None:
    db = DatabaseManager("sqlite:///:memory:")
    db.create_all()
    now = datetime.now(UTC)
    e0 = [1.0] + [0.0] * 1023

    with db.session() as session:
        session.add(
            RawDocument(
                canonical_url="https://example.org/story",
                raw_url="https://example.org/story",
                source_name="rss",
                registrable_domain="example.org",
                sha256="d" * 64,
                mime_type="text/html",
                byte_size=123,
                raw_path="data/raw/story.html",
            )
        )
        session.add(
            StoryCluster(
                cluster_key="cl-db-1",
                channel_profile_id="tech_ai_explainers",
                canonical_title="Cluster 1",
                centroid_embedding=e0,
                created_at=now,
            )
        )
        session.add(
            Episode(
                episode_id="ep-db-1",
                channel_profile_id="tech_ai_explainers",
                title="Episode 1",
                narrative_archetype="explainer",
                hook_archetype="question",
                hook_text="Why do satellites fall slowly?",
                topic_embedding=e0,
                hook_embedding=e0,
                story_spec_json={},
                created_at=now,
            )
        )
        session.flush()

        engine = DedupEngine(SQLAlchemyVectorBackend(session))
        assert (
            engine.check_l1_exact("https://example.org/story?utm_source=x", "0" * 64).action
            == DedupAction.SKIP
        )
        assert (
            engine.check_l2_cluster(_unit_vec_with_cosine(0.92)).action == DedupAction.MERGE_CLUSTER
        )
        assert (
            engine.check_l3_topic_cooldown("tech_ai_explainers", _unit_vec_with_cosine(0.84)).action
            == DedupAction.BLOCK_TOPIC
        )
        assert (
            engine.check_l4_hook_collision(
                "tech_ai_explainers", "Fresh words", _unit_vec_with_cosine(0.80)
            ).action
            == DedupAction.REWRITE_HOOK
        )

    db.dispose()
