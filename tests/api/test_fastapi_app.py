"""Tests for FastAPI backend (`vi-api`), Concept Studio, RL feedback, and 206 streaming."""

from __future__ import annotations

import hashlib
from pathlib import Path

import httpx
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from vi_automation.api import ApiState, create_api_app
from vi_automation.db.models import GenerationJob, HumanPreference, LoreEntry, StoryCluster
from vi_automation.db.session import create_sync_engine, init_db_schema

WEB_TOKEN = "web-bff-service-token-0123456789abcdef"
MAC_TOKEN = "mac-air-m4-service-token-abcdef0123456789"
SAMPLE_SHA = "e" * 64


def _make_app(tmp_path: Path, *, with_db: bool = False):
    session_factory = None
    if with_db:
        engine = create_sync_engine("sqlite:///:memory:")
        init_db_schema(engine)
        session_factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
        with session_factory() as session:
            session.add(
                StoryCluster(
                    cluster_key="cluster-db-01",
                    channel_profile_id="tech_ai_explainers",
                    canonical_title="DB Cluster: Zero-Trust Sandboxes",
                    summary="Verified cluster in SQLite/Postgres.",
                    distinct_domain_count=3,
                )
            )
            session.add(
                LoreEntry(
                    entry_key="lore-db-01",
                    world_slug="tether-zero",
                    kind="character",
                    name="Commander Mira",
                    summary="Orbital tether lead.",
                    is_canon=True,
                )
            )
            session.commit()

    review_out = tmp_path / "review-out"
    review_out.mkdir(parents=True, exist_ok=True)
    state = ApiState(
        web_service_token=WEB_TOKEN,
        mac_service_token=MAC_TOKEN,
        ticket_signing_secret="fastapi-ticket-hmac-signing-secret-key",
        allow_cloud_ai=False,
        profiles_dir=Path("config/profiles"),
        mac_uploads_dir=tmp_path / "mac-uploads",
        review_out_dir=review_out,
        session_factory=session_factory,
    )
    return create_api_app(state), state


async def test_health_and_constant_time_service_token_enforcement(tmp_path: Path) -> None:
    app, _ = _make_app(tmp_path)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://vi-api") as client:
        health_res = await client.get("/health")
        assert health_res.status_code == 200
        assert health_res.json()["model_free"] is True
        assert health_res.json()["allow_cloud_ai"] is False

        # Missing or wrong X-Service-Token fails closed with 401
        assert (await client.get("/v1/overview")).status_code == 401
        assert (
            await client.get("/v1/overview", headers={"X-Service-Token": "wrong-token"})
        ).status_code == 401

        # Valid X-Service-Token succeeds on both /v1/* and /api/v1/*
        ok_res = await client.get("/v1/overview", headers={"X-Service-Token": WEB_TOKEN})
        assert ok_res.status_code == 200
        assert ok_res.json()["tailscale_funnel_enabled"] is False

        profiles_res = await client.get("/api/v1/profiles", headers={"X-Service-Token": WEB_TOKEN})
        assert profiles_res.status_code == 200
        assert len(profiles_res.json()["profiles"]) == 3


async def test_two_step_single_use_ticket_mint_redeem_and_sha256_seal(tmp_path: Path) -> None:
    app, _ = _make_app(tmp_path)
    transport = httpx.ASGITransport(app=app)
    auth_headers = {
        "X-Service-Token": WEB_TOKEN,
        "X-Verified-Owner": "siddu@tailnet.ts.net",
    }

    async with httpx.AsyncClient(transport=transport, base_url="http://vi-api") as client:
        reg_res = await client.post(
            "/v1/episodes",
            headers=auth_headers,
            json={
                "episode_id": "ep-api-01",
                "channel_profile_id": "tech_ai_explainers",
                "title": "Zero-Trust AI Video Factory",
                "platform": "youtube_short",
                "artifact_sha256": SAMPLE_SHA,
                "contains_synthetic_media": False,
            },
        )
        assert reg_res.status_code == 201

        # Tampered SHA-256 at mint returns 409 Conflict
        bad_mint = await client.post(
            "/v1/tickets/mint",
            headers=auth_headers,
            json={
                "episode_id": "ep-api-01",
                "artifact_sha256": "f" * 64,
                "platform": "youtube_short",
                "action": "approve_draft",
            },
        )
        assert bad_mint.status_code == 409

        mint_res = await client.post(
            "/v1/tickets/mint",
            headers=auth_headers,
            json={
                "episode_id": "ep-api-01",
                "artifact_sha256": SAMPLE_SHA,
                "platform": "youtube_short",
                "action": "approve_scheduled",
            },
        )
        assert mint_res.status_code == 201
        ticket_id = mint_res.json()["ticket_id"]

        # Tampered SHA-256 at redeem returns 409 Conflict without consuming ticket
        tampered_redeem = await client.post(
            "/v1/tickets/redeem",
            headers=auth_headers,
            json={
                "ticket_id": ticket_id,
                "episode_id": "ep-api-01",
                "artifact_sha256": "0" * 64,
                "action": "approve_scheduled",
            },
        )
        assert tampered_redeem.status_code == 409

        # Valid redemption succeeds once
        redeem_ok = await client.post(
            "/v1/tickets/redeem",
            headers=auth_headers,
            json={
                "ticket_id": ticket_id,
                "episode_id": "ep-api-01",
                "artifact_sha256": SAMPLE_SHA,
                "action": "approve_scheduled",
            },
        )
        assert redeem_ok.status_code == 200
        assert redeem_ok.json()["status"] == "approved"

        # Second redemption of the same ticket returns 409 Conflict (single-use)
        replay_res = await client.post(
            "/v1/tickets/redeem",
            headers=auth_headers,
            json={
                "ticket_id": ticket_id,
                "episode_id": "ep-api-01",
                "artifact_sha256": SAMPLE_SHA,
                "action": "approve_scheduled",
            },
        )
        assert replay_res.status_code == 409


async def test_mac_upload_streaming_handoff_and_publish_bypass_block(tmp_path: Path) -> None:
    app, _ = _make_app(tmp_path)
    transport = httpx.ASGITransport(app=app)
    mac_headers = {"X-Service-Token": MAC_TOKEN}

    async with httpx.AsyncClient(transport=transport, base_url="http://vi-api") as client:
        # Path traversal filename is rejected with 400
        bad_file = await client.post(
            "/v1/mac/uploads",
            headers={**mac_headers, "X-Upload-Filename": "../secrets.txt"},
            content=b"payload",
        )
        assert bad_file.status_code == 400

        # Valid binary stream lands in data/mac-uploads/ with exact SHA-256 and 0600 mode
        raw_png = b"\x89PNG\r\n\x1a\nNANO_BANANA_HERO_FRAME"
        up_res = await client.post(
            "/api/mac/uploads",
            headers={**mac_headers, "X-Upload-Filename": "scene-01-hero.png"},
            content=raw_png,
        )
        assert up_res.status_code == 201
        body = up_res.json()
        assert body["sha256"] == hashlib.sha256(raw_png).hexdigest()
        assert body["intake_status"] == "queued_for_vi_intake_parser"
        staged_file = Path(body["staged_path"])
        assert staged_file.exists()
        assert (staged_file.stat().st_mode & 0o077) == 0

        # Direct publish bypass via /v1/mac/publish* or /api/mac/publish* is hard-blocked (403)
        assert (await client.post("/v1/mac/publish", headers=mac_headers)).status_code == 403
        assert (await client.post("/api/mac/publish/force", headers=mac_headers)).status_code == 403


async def test_concept_studio_jobs_and_rl_feedback_persisted_in_db(tmp_path: Path) -> None:
    app, state = _make_app(tmp_path, with_db=True)
    transport = httpx.ASGITransport(app=app)
    headers = {
        "X-Service-Token": WEB_TOKEN,
        "X-Verified-Owner": "siddu@tailnet.ts.net",
    }

    async with httpx.AsyncClient(transport=transport, base_url="http://vi-api") as client:
        # GET /v1/concepts reads DB story_clusters + lore_entries
        concepts_res = await client.get("/v1/concepts", headers=headers)
        assert concepts_res.status_code == 200
        concept_ids = {c["concept_id"] for c in concepts_res.json()["concepts"]}
        assert "cluster-db-01" in concept_ids
        assert "lore-db-01" in concept_ids

        # POST /v1/concepts/custom rejects non-HTTPS URLs and queues HTTPS URLs without fetching
        bad_custom = await client.post(
            "/v1/concepts/custom",
            headers=headers,
            json={
                "channel_profile_id": "tech_ai_explainers",
                "title": "Bad local scheme test",
                "source_urls": ["http://127.0.0.1:8000/secret"],
            },
        )
        assert bad_custom.status_code == 422

        custom_res = await client.post(
            "/v1/concepts/custom",
            headers=headers,
            json={
                "channel_profile_id": "tech_ai_explainers",
                "title": "How GEPA Evolves Video Prompts",
                "notes": "Focus on 35x fewer rollouts.",
                "source_urls": ["https://arxiv.org/abs/2507.19457"],
            },
        )
        assert custom_res.status_code == 201
        assert custom_res.json()["intake_status"] == "queued_for_vi_fetcher"

        # POST /v1/jobs/preview-hooks returns 5 hook candidates
        hooks_res = await client.post(
            "/v1/jobs/preview-hooks",
            headers=headers,
            json={
                "channel_profile_id": "tech_ai_explainers",
                "source_kind": "cluster",
                "concept_title": "Zero-Trust AI Sandboxes",
            },
        )
        assert hooks_res.status_code == 201
        hook_candidates = hooks_res.json()["hook_candidates"]
        assert len(hook_candidates) == 5

        # POST /v1/jobs/generate persists GenerationJob + 4 implicit hook preferences
        gen_res = await client.post(
            "/v1/jobs/generate",
            headers=headers,
            json={
                "channel_profile_id": "tech_ai_explainers",
                "source_kind": "cluster",
                "concept_title": "Zero-Trust AI Sandboxes",
                "hook_candidates": hook_candidates,
                "selected_hook_idx": 0,
                "recipe": {"target_format": "short_9x16", "fps": 60},
            },
        )
        assert gen_res.status_code == 201
        job_id = gen_res.json()["job_id"]

        # GET /v1/jobs and GET /v1/jobs/{job_id}
        list_res = await client.get("/v1/jobs", headers=headers)
        assert list_res.status_code == 200
        assert any(j["job_id"] == job_id for j in list_res.json()["jobs"])

        one_res = await client.get(f"/v1/jobs/{job_id}", headers=headers)
        assert one_res.status_code == 200
        assert one_res.json()["selected_hook_idx"] == 0

        # POST /v1/reviews/feedback and POST /v1/analytics/ab-winner persist HumanPreference rows
        fb_res = await client.post(
            "/v1/reviews/feedback",
            headers=headers,
            json={
                "episode_id": "ep-2026-pilot",
                "channel_profile_id": "tech_ai_explainers",
                "comparison_kind": "pairwise_ab",
                "chosen_ref": "ep-2026-pilot:variant_a",
                "rejected_ref": "ep-2026-pilot:variant_b",
                "reason_tags": ["banger_keep"],
            },
        )
        assert fb_res.status_code == 201

        ab_res = await client.post(
            "/v1/analytics/ab-winner",
            headers=headers,
            json={
                "episode_id": "ep-2026-pilot",
                "winner_variant": "curiosity_gap",
                "loser_variant": "bold_stat_diagram",
                "watch_time_share_pct": 61.2,
            },
        )
        assert ab_res.status_code == 201

    assert state.session_factory is not None
    with state.session_factory() as session:
        job_rows = session.scalars(select(GenerationJob)).all()
        pref_rows = session.scalars(select(HumanPreference)).all()
        assert len(job_rows) == 3  # custom_intake + preview_hooks + generate
        assert len(pref_rows) == 6  # 4 implicit hook picks + 1 review feedback + 1 studio A/B


async def test_media_streaming_206_partial_content_416_404_and_400_traversal(
    tmp_path: Path,
) -> None:
    app, state = _make_app(tmp_path)
    ep_dir = state.review_out_dir / "ep-stream-01"
    ep_dir.mkdir(parents=True, exist_ok=True)
    sample_mp4 = b"0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    (ep_dir / "short_9x16_proxy.mp4").write_bytes(sample_mp4)

    # Create a symlink pointing outside review_out_dir to verify O_NOFOLLOW rejection
    outside_secret = tmp_path / "outside.secret"
    outside_secret.write_bytes(b"TOP_SECRET")
    (ep_dir / "review-beats.jpg").symlink_to(outside_secret)

    transport = httpx.ASGITransport(app=app)
    headers = {"X-Service-Token": WEB_TOKEN}

    async with httpx.AsyncClient(transport=transport, base_url="http://vi-api") as client:
        # Unauthenticated fails closed (401)
        assert (await client.get("/v1/media/ep-stream-01/short_9x16_proxy")).status_code == 401

        # Full 200 GET
        full_res = await client.get("/v1/media/ep-stream-01/short_9x16_proxy", headers=headers)
        assert full_res.status_code == 200
        assert full_res.content == sample_mp4
        assert full_res.headers["accept-ranges"] == "bytes"
        assert full_res.headers["x-content-type-options"] == "nosniff"
        assert full_res.headers["cache-control"] == "private, no-store"

        # Single-range 206 Partial Content
        part_res = await client.get(
            "/v1/media/ep-stream-01/short_9x16_proxy",
            headers={**headers, "Range": "bytes=10-19"},
        )
        assert part_res.status_code == 206
        assert part_res.content == b"ABCDEFGHIJ"
        assert part_res.headers["content-range"] == f"bytes 10-19/{len(sample_mp4)}"
        assert part_res.headers["content-length"] == "10"

        # Out-of-bounds range returns 416 Range Not Satisfiable
        bad_range = await client.get(
            "/v1/media/ep-stream-01/short_9x16_proxy",
            headers={**headers, "Range": "bytes=999-1200"},
        )
        assert bad_range.status_code == 416

        # Multi-range returns 416
        multi_range = await client.get(
            "/v1/media/ep-stream-01/short_9x16_proxy",
            headers={**headers, "Range": "bytes=0-3, 5-8"},
        )
        assert multi_range.status_code == 416

        # Symlink escape rejected with 400
        symlink_res = await client.get("/v1/media/ep-stream-01/review_beats", headers=headers)
        assert symlink_res.status_code == 400

        # Invalid episode_id / dot-dot / uppercase / unknown variant -> 400
        assert (
            await client.get("/v1/media/..secrets/short_9x16_proxy", headers=headers)
        ).status_code == 400
        assert (
            await client.get("/v1/media/BAD_UPPER/short_9x16_proxy", headers=headers)
        ).status_code == 400
        assert (
            await client.get("/v1/media/ep-stream-01/arbitrary_file", headers=headers)
        ).status_code == 400

        # Missing variant returns 404
        assert (
            await client.get("/v1/media/ep-stream-01/long_16x9_proxy", headers=headers)
        ).status_code == 404
