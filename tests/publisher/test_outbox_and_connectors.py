"""Tests for isolated Z3-Pub OutboxPublisher, DryRunPackager, YouTube v3, and IG Path A/B1."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pytest

from tests.fakes import FakePublisher, make_sample_story_spec
from vi_automation.publisher import (
    CriticalTamperAlert,
    DryRunPackager,
    FunnelForbiddenError,
    InMemoryIdempotencyStore,
    InstagramPathAResumablePublisher,
    InstagramPathB1R2Publisher,
    InstagramReelsPublisher,
    OAuthTokenMonitor,
    OutboxPublisher,
    TicketValidationError,
    WarmupCadenceExceededError,
    WarmupJitterScheduler,
    YouTubeResumablePublisher,
    sign_confirmation_ticket,
)
from vi_automation.schemas.profile import load_channel_profile
from vi_automation.schemas.publish import (
    ConfirmationTicket,
    OAuthTokenStatus,
    Platform,
    PublishOutboxEntry,
    PublishStatus,
)
from vi_automation.schemas.story_spec import AssetProvenance
from vi_automation.security.tamper import TamperMismatchError

SIGNING_SECRET = "test-outbox-ticket-hmac-secret-0123456789"
OWNER_LOGIN = "siddu@tailnet.ts.net"


def _write_mp4(
    tmp_path: Path, name: str = "master.mp4", payload: bytes = b"MP4_MASTER_BYTES"
) -> tuple[Path, str]:
    p = tmp_path / name
    p.write_bytes(payload)
    return p, hashlib.sha256(payload).hexdigest()


def _make_outbox_and_ticket(
    *,
    episode_id: str,
    platform: Platform,
    sha256_hex: str,
    now: datetime,
    ticket_id: str = "tkt_001",
    privacy_status: str = "private",
    ttl_minutes: int = 30,
) -> tuple[PublishOutboxEntry, ConfirmationTicket]:
    entry = PublishOutboxEntry(
        outbox_id=f"out-{episode_id}-{platform.value}",
        episode_id=episode_id,
        platform=platform,
        artifact_path=f"approved/{episode_id}.mp4",
        artifact_sha256=sha256_hex,
        status=PublishStatus.APPROVED,
        ticket_id=ticket_id,
        scheduled_for=now + timedelta(hours=4),
        contains_synthetic_media=True,
        title="Zero-Trust Sandboxes Explained",
        description="Deep dive into network_mode: none.",
        tags=["security", "ai"],
        created_at=now,
        updated_at=now,
    )
    expires_at = now + timedelta(minutes=ttl_minutes)
    sig = sign_confirmation_ticket(
        signing_secret=SIGNING_SECRET,
        ticket_id=ticket_id,
        episode_id=episode_id,
        platform=platform,
        artifact_sha256=sha256_hex,
        privacy_status=privacy_status,
        approved_by=OWNER_LOGIN,
        expires_at=expires_at,
    )
    ticket = ConfirmationTicket(
        ticket_id=ticket_id,
        episode_id=episode_id,
        platform=platform,
        artifact_sha256=sha256_hex,
        privacy_status=privacy_status,  # type: ignore[arg-type]
        approved_by=OWNER_LOGIN,
        created_at=now,
        expires_at=expires_at,
        signature=sig,
    )
    return entry, ticket


class CountingPublisher(FakePublisher):
    def __init__(self) -> None:
        self.calls = 0

    async def publish(self, entry, ticket, artifact_path):
        self.calls += 1
        return await super().publish(entry, ticket, artifact_path)


async def test_1byte_mp4_tamper_aborts_before_any_connector_call(tmp_path: Path) -> None:
    now = datetime(2026, 12, 26, 12, 0, tzinfo=UTC)
    mp4_path, original_sha = _write_mp4(tmp_path, payload=b"CLEAN_APPROVED_MP4_STREAM")
    entry, ticket = _make_outbox_and_ticket(
        episode_id="ep-tamper",
        platform=Platform.YOUTUBE_SHORT,
        sha256_hex=original_sha,
        now=now,
    )

    # Mutate a single byte on disk AFTER ticket approval (TOCTOU attack).
    mp4_path.write_bytes(b"CLEAN_APPROVED_MP4_STREAN")

    alerts: list[CriticalTamperAlert] = []
    connector = CountingPublisher()
    outbox = OutboxPublisher(
        connectors={Platform.YOUTUBE_SHORT: connector},
        signing_secret=SIGNING_SECRET,
        expected_owner=OWNER_LOGIN,
        alert_sink=alerts.append,
        clock=lambda: now + timedelta(minutes=1),
    )

    with pytest.raises(TamperMismatchError):
        await outbox.execute(entry=entry, ticket=ticket, artifact_path=mp4_path)

    assert connector.calls == 0
    assert len(alerts) == 1
    assert alerts[0].episode_id == "ep-tamper"


async def test_expired_reused_and_forged_tickets_rejected_and_idempotency_enforced(
    tmp_path: Path,
) -> None:
    now = datetime(2026, 12, 26, 12, 0, tzinfo=UTC)
    mp4_path, sha = _write_mp4(tmp_path)
    entry, ticket = _make_outbox_and_ticket(
        episode_id="ep-idem",
        platform=Platform.YOUTUBE_SHORT,
        sha256_hex=sha,
        now=now,
        ttl_minutes=10,
    )

    connector = CountingPublisher()
    store = InMemoryIdempotencyStore()

    # 1. Expired ticket rejected
    expired_outbox = OutboxPublisher(
        connectors={Platform.YOUTUBE_SHORT: connector},
        store=store,
        signing_secret=SIGNING_SECRET,
        expected_owner=OWNER_LOGIN,
        clock=lambda: now + timedelta(minutes=15),
    )
    with pytest.raises(TicketValidationError, match="expired"):
        await expired_outbox.execute(entry=entry, ticket=ticket, artifact_path=mp4_path)
    assert connector.calls == 0

    # 2. Forged signature rejected
    forged_ticket = ticket.model_copy(update={"signature": "0" * 64})
    live_outbox = OutboxPublisher(
        connectors={Platform.YOUTUBE_SHORT: connector},
        store=store,
        signing_secret=SIGNING_SECRET,
        expected_owner=OWNER_LOGIN,
        clock=lambda: now + timedelta(minutes=2),
    )
    with pytest.raises(TicketValidationError, match="Invalid HMAC signature"):
        await live_outbox.execute(entry=entry, ticket=forged_ticket, artifact_path=mp4_path)
    assert connector.calls == 0

    # 3. Valid upload succeeds once
    receipt_1 = await live_outbox.execute(entry=entry, ticket=ticket, artifact_path=mp4_path)
    assert connector.calls == 1

    # 4. Duplicate retry with identical (episode_id, platform, artifact_sha256) is idempotent no-op
    receipt_2 = await live_outbox.execute(entry=entry, ticket=ticket, artifact_path=mp4_path)
    assert receipt_2.receipt_id == receipt_1.receipt_id
    assert connector.calls == 1

    # 5. Attempting to reuse the consumed ticket_id for another outbox entry fails closed
    other_mp4, other_sha = _write_mp4(tmp_path, "ep2.mp4", b"SECOND_EPISODE_BYTES")
    other_entry, _ = _make_outbox_and_ticket(
        episode_id="ep-second",
        platform=Platform.YOUTUBE_SHORT,
        sha256_hex=other_sha,
        now=now,
        ticket_id=ticket.ticket_id,
    )
    with pytest.raises(TicketValidationError, match="already consumed"):
        await live_outbox.execute(entry=other_entry, ticket=ticket, artifact_path=other_mp4)


async def test_warmup_cadence_limiter_and_schedule_jitter(tmp_path: Path) -> None:
    now = datetime(2026, 12, 26, 12, 0, tzinfo=UTC)
    profile = load_channel_profile(Path("config/profiles/tech_ai_explainers.yaml"))
    # Force strict max_daily_uploads=1 to test G4 cap
    strict_profile = profile.model_copy(
        update={
            "warmup_cadence": profile.warmup_cadence.model_copy(update={"max_daily_uploads": 1})
        }
    )

    scheduler = WarmupJitterScheduler()
    for _ in range(25):
        jittered_dt, offset = scheduler.apply_schedule_jitter(now, strict_profile.jitter_minutes)
        assert (
            strict_profile.jitter_minutes.min_minutes
            <= abs(offset)
            <= strict_profile.jitter_minutes.max_minutes
        )
        assert jittered_dt == now + timedelta(minutes=offset)

    connector = CountingPublisher()
    outbox = OutboxPublisher(
        connectors={Platform.YOUTUBE_SHORT: connector},
        signing_secret=SIGNING_SECRET,
        expected_owner=OWNER_LOGIN,
        scheduler=scheduler,
        clock=lambda: now,
    )

    mp4_1, sha_1 = _write_mp4(tmp_path, "v1.mp4", b"VIDEO_ONE")
    e1, t1 = _make_outbox_and_ticket(
        episode_id="ep-w1",
        platform=Platform.YOUTUBE_SHORT,
        sha256_hex=sha_1,
        now=now,
        ticket_id="tkt_w1",
    )
    await outbox.execute(entry=e1, ticket=t1, artifact_path=mp4_1, profile=strict_profile)

    mp4_2, sha_2 = _write_mp4(tmp_path, "v2.mp4", b"VIDEO_TWO")
    e2, t2 = _make_outbox_and_ticket(
        episode_id="ep-w2",
        platform=Platform.YOUTUBE_SHORT,
        sha256_hex=sha_2,
        now=now,
        ticket_id="tkt_w2",
    )
    with pytest.raises(WarmupCadenceExceededError, match="G4 warm-up cap reached"):
        await outbox.execute(entry=e2, ticket=t2, artifact_path=mp4_2, profile=strict_profile)


def test_oauth_token_monitor_google_7d_testing_and_meta_day45_refresh() -> None:
    now = datetime(2026, 12, 26, 12, 0, tzinfo=UTC)
    monitor = OAuthTokenMonitor(meta_refresh_day=45, telegram_warn_days=10, google_warn_hours=48)

    google_testing = OAuthTokenStatus(
        provider="google_youtube",
        mode="testing",
        issued_at=now - timedelta(days=6),
        expires_at=now + timedelta(hours=24),
    )
    g_eval = monitor.evaluate(google_testing, now=now)
    assert g_eval.needs_refresh is True
    assert g_eval.warning_message is not None
    assert "Testing" in g_eval.warning_message

    meta_day46 = OAuthTokenStatus(
        provider="meta_instagram",
        mode="long_lived_60d",
        issued_at=now - timedelta(days=46),
        expires_at=now + timedelta(days=14),
        refresh_at_day=45,
    )
    m_eval = monitor.evaluate(meta_day46, now=now)
    assert m_eval.needs_refresh is True
    assert m_eval.warning_message is not None
    assert "Day 46.0" in m_eval.warning_message


def test_dry_run_packager_emits_chapters_attributions_and_multilang_srt(tmp_path: Path) -> None:
    mp4_path, sha = _write_mp4(tmp_path, "pilot.mp4", b"PILOT_DRYRUN_MP4")
    spec = make_sample_story_spec(
        episode_id="ep-dryrun-01",
        contains_realistic_synthetic_media=True,
        media_assets=[
            AssetProvenance(
                asset_id="sfx-bell",
                source_name="Openverse Brass Bell",
                license_code="CC-BY-4.0",
                sha256="b" * 64,
                is_audio=True,
                attribution_required=True,
                attribution_text="Bell SFX by StudioAuthor (CC BY 4.0)",
            )
        ],
    )
    spec.beats[0].chapter_title = "The Zero-Trust Premise"
    spec.beats[1].chapter_title = "Squid Per-IP Isolation"

    packager = DryRunPackager(output_root=tmp_path / "exports")
    bundle = packager.package_story_spec(
        spec=spec,
        source_mp4=mp4_path,
        expected_sha256=sha,
        translations_by_lang={"es": {"b0": "Por que los agentes necesitan cajas de arena."}},
    )

    assert bundle.video_mp4.exists()
    assert set(bundle.caption_files.keys()) == {"en", "es", "pt", "hi", "te"}
    assert "Por que los agentes" in bundle.caption_files["es"].read_text(encoding="utf-8")

    desc = bundle.description_txt.read_text(encoding="utf-8")
    assert "00:00 The Zero-Trust Premise" in desc
    assert "00:05 Squid Per-IP Isolation" in desc
    assert "Bell SFX by StudioAuthor (CC BY 4.0)" in desc

    meta = json.loads(bundle.metadata_json.read_text(encoding="utf-8"))
    assert meta["youtube"]["containsSyntheticMedia"] is True
    assert meta["instagram"]["is_ai_generated"] is True


async def test_youtube_resumable_uploader_synthetic_flag_thumbnail_and_srt(tmp_path: Path) -> None:
    now = datetime(2026, 12, 26, 12, 0, tzinfo=UTC)
    mp4_path, sha = _write_mp4(tmp_path, "yt.mp4", b"YT_MP4_PAYLOAD_123456")
    thumb_path = tmp_path / "thumb.png"
    thumb_path.write_bytes(b"\x89PNG\r\n\x1a\nTHUMB")
    es_srt = tmp_path / "es.srt"
    es_srt.write_text("1\n00:00:00,000 --> 00:00:04,000\nHola mundo\n", encoding="utf-8")

    entry, ticket = _make_outbox_and_ticket(
        episode_id="ep-yt-01",
        platform=Platform.YOUTUBE_SHORT,
        sha256_hex=sha,
        now=now,
        privacy_status="scheduled",
    )

    seen_calls: list[tuple[str, str]] = []
    captured_video_meta: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen_calls.append((request.method, str(request.url)))
        if request.url.host == "oauth2.googleapis.com":
            return httpx.Response(200, json={"access_token": "yt-access-tok"})
        if request.url.path == "/upload/youtube/v3/videos" and request.method == "POST":
            captured_video_meta.update(json.loads(request.content.decode("utf-8")))
            return httpx.Response(
                200,
                headers={
                    "Location": "https://www.googleapis.com/upload/youtube/v3/videos?upload_id=sess99"
                },
            )
        if request.url.path == "/upload/youtube/v3/videos" and request.method == "PUT":
            return httpx.Response(200, json={"id": "ytVid_777"})
        if request.url.path == "/upload/youtube/v3/thumbnails/set":
            return httpx.Response(200, json={"items": []})
        if request.url.path == "/upload/youtube/v3/captions":
            return httpx.Response(200, json={"id": "cap_es"})
        return httpx.Response(404)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as mock_client:
        publisher = YouTubeResumablePublisher(
            client_id="cid",
            client_secret="csec",
            refresh_token="rtok",
            http_client=mock_client,
            oauth_audit_verified=True,
        )
        receipt = await publisher.publish(
            entry,
            ticket,
            mp4_path,
            thumbnail_path=thumb_path,
            caption_srt_by_lang={"es": es_srt},
        )

    assert receipt.remote_id == "ytVid_777"
    assert receipt.privacy_status == "scheduled"
    status_obj = captured_video_meta["status"]
    assert isinstance(status_obj, dict)
    assert status_obj["containsSyntheticMedia"] is True
    assert "publishAt" in status_obj
    assert any(path.endswith("thumbnails/set?videoId=ytVid_777") for _, path in seen_calls)
    assert any("/upload/youtube/v3/captions" in path for _, path in seen_calls)


class FakeR2Stager:
    def __init__(self, *, bad_host: bool = False) -> None:
        self.staged_keys: list[str] = []
        self.deleted_keys: list[str] = []
        self.last_ttl: int | None = None
        self.bad_host = bad_host

    async def put_and_presign(
        self, *, object_key: str, payload: bytes, ttl_seconds: int = 900
    ) -> str:
        self.staged_keys.append(object_key)
        self.last_ttl = ttl_seconds
        if self.bad_host:
            return f"https://jarvis.tailnet.ts.net:8443/{object_key}"
        return f"https://acct123.r2.cloudflarestorage.com/vi-staging/{object_key}?X-Amz-Expires={ttl_seconds}"

    async def delete_object(self, *, object_key: str) -> None:
        self.deleted_keys.append(object_key)


async def test_instagram_path_a_rupload_and_path_b1_r2_immediate_delete_and_funnel_ban(
    tmp_path: Path,
) -> None:
    now = datetime(2026, 12, 26, 12, 0, tzinfo=UTC)
    mp4_path, sha = _write_mp4(tmp_path, "reel.mp4", b"IG_REEL_MP4_BYTES")
    entry, ticket = _make_outbox_and_ticket(
        episode_id="ep-ig-01",
        platform=Platform.INSTAGRAM_REEL,
        sha256_hex=sha,
        now=now,
    )

    # 1. Permanently reject Tailscale Funnel (VSEC-01)
    with pytest.raises(FunnelForbiddenError):
        InstagramReelsPublisher(mode="tailscale-funnel")

    # 2. Path A: graph.facebook.com + rupload.facebook.com
    rupload_seen = False

    def path_a_handler(req: httpx.Request) -> httpx.Response:
        nonlocal rupload_seen
        if req.url.host == "graph.facebook.com" and req.url.path.endswith("/media"):
            assert "is_ai_generated=true" in req.content.decode("utf-8")
            return httpx.Response(
                200,
                json={
                    "id": "cont_101",
                    "uri": "https://rupload.facebook.com/ig-api-upload/v27.0/cont_101",
                },
            )
        if req.url.host == "rupload.facebook.com":
            rupload_seen = True
            assert req.headers["Authorization"] == "OAuth ig-tok"
            return httpx.Response(200, json={"success": True})
        if req.url.host == "graph.facebook.com" and req.url.path.endswith("/cont_101"):
            return httpx.Response(200, json={"status_code": "FINISHED"})
        if req.url.host == "graph.facebook.com" and req.url.path.endswith("/media_publish"):
            return httpx.Response(200, json={"id": "igMedia_555"})
        return httpx.Response(404)

    async with httpx.AsyncClient(transport=httpx.MockTransport(path_a_handler)) as client_a:
        pub_a = InstagramReelsPublisher(
            mode="rupload",
            path_a=InstagramPathAResumablePublisher(
                ig_user_id="1784140000",
                access_token="ig-tok",
                http_client=client_a,
            ),
        )
        rcpt_a = await pub_a.publish(entry, ticket, mp4_path)
    assert rupload_seen is True
    assert rcpt_a.remote_id == "igMedia_555"

    # 3. Path B1: R2 15-min SigV4 URL + guaranteed immediate DeleteObject on success AND error
    r2_ok = FakeR2Stager()

    def path_b_ok_handler(req: httpx.Request) -> httpx.Response:
        if req.url.path.endswith("/media"):
            return httpx.Response(200, json={"id": "cont_r2"})
        if req.url.path.endswith("/cont_r2"):
            return httpx.Response(200, json={"status_code": "FINISHED"})
        if req.url.path.endswith("/media_publish"):
            return httpx.Response(200, json={"id": "igMedia_R2_999"})
        return httpx.Response(404)

    async with httpx.AsyncClient(transport=httpx.MockTransport(path_b_ok_handler)) as client_b:
        pub_b = InstagramReelsPublisher(
            mode="r2",
            path_b1=InstagramPathB1R2Publisher(
                ig_user_id="1784140000",
                access_token="ig-tok",
                r2_stager=r2_ok,
                http_client=client_b,
            ),
        )
        rcpt_b = await pub_b.publish(entry, ticket, mp4_path)
    assert rcpt_b.remote_id == "igMedia_R2_999"
    assert r2_ok.last_ttl == 900
    assert r2_ok.deleted_keys == r2_ok.staged_keys

    # Also prove DeleteObject runs even if Meta container processing fails with ERROR
    r2_err = FakeR2Stager()

    def path_b_err_handler(req: httpx.Request) -> httpx.Response:
        if req.url.path.endswith("/media"):
            return httpx.Response(200, json={"id": "cont_fail"})
        return httpx.Response(200, json={"status_code": "ERROR", "status": "codec error"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(path_b_err_handler)) as client_err:
        pub_err = InstagramPathB1R2Publisher(
            ig_user_id="1784140000",
            access_token="ig-tok",
            r2_stager=r2_err,
            http_client=client_err,
        )
        with pytest.raises(RuntimeError, match="status_code=ERROR"):
            await pub_err.publish(entry, ticket, mp4_path)
    assert r2_err.deleted_keys == r2_err.staged_keys
