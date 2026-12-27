"""Tests for model-free FastAPI backend (`vi-api`) and Mac upload streaming bridge."""

from __future__ import annotations

import hashlib
from pathlib import Path

import httpx

from vi_automation.api import ApiState, create_api_app

WEB_TOKEN = "web-bff-service-token-0123456789abcdef"
MAC_TOKEN = "mac-air-m4-service-token-abcdef0123456789"
SAMPLE_SHA = "e" * 64


def _make_app(tmp_path: Path):
    state = ApiState(
        web_service_token=WEB_TOKEN,
        mac_service_token=MAC_TOKEN,
        ticket_signing_secret="fastapi-ticket-hmac-signing-secret-key",
        allow_cloud_ai=False,
        profiles_dir=Path("config/profiles"),
        mac_uploads_dir=tmp_path / "mac-uploads",
    )
    return create_api_app(state)


async def test_health_and_constant_time_service_token_enforcement(tmp_path: Path) -> None:
    transport = httpx.ASGITransport(app=_make_app(tmp_path))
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
    transport = httpx.ASGITransport(app=_make_app(tmp_path))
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
    transport = httpx.ASGITransport(app=_make_app(tmp_path))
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
