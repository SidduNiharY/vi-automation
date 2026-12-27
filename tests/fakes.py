"""Deterministic offline fake implementations for every adapter Protocol."""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from pathlib import Path

from vi_automation.schemas.analytics import AnalyticsWindow, EpisodeMetricsSnapshot
from vi_automation.schemas.profile import ChannelProfile
from vi_automation.schemas.publish import (
    ConfirmationTicket,
    PublishOutboxEntry,
    PublishReceipt,
    QACheckItem,
    QAReport,
)
from vi_automation.schemas.story_spec import (
    AssetProvenance,
    FactClaim,
    StoryBeat,
    StoryProvenance,
    StorySpec,
    TargetFormat,
    VisualGrammar,
)

FAKE_SHA256 = "a" * 64


def make_sample_story_spec(
    *,
    episode_id: str = "ep-001",
    target_formats: list[TargetFormat] | None = None,
    grammars: list[VisualGrammar] | None = None,
    caption_y: int = 1120,
    caption_x_min: int = 120,
    caption_x_max: int = 888,
    duration_per_beat_s: float = 5.0,
    all_audio_claim_free: bool = True,
    contains_realistic_synthetic_media: bool = False,
    seamless_loop: bool = False,
    media_assets: list[AssetProvenance] | None = None,
    claims: list[FactClaim] | None = None,
    source_excerpts: list[str] | None = None,
    is_filler_intro: bool = False,
    has_opening_motion: bool = True,
) -> StorySpec:
    formats = target_formats or [TargetFormat.YOUTUBE_SHORT, TargetFormat.INSTAGRAM_REEL]
    beat_grammars = grammars or [
        VisualGrammar.ARCHIFY_CHOREOGRAPHY,
        VisualGrammar.PARALLAX_25D,
        VisualGrammar.HYPERFRAMES_KINETIC,
    ]
    beats = [
        StoryBeat(
            beat_id=f"b{idx}",
            order=idx,
            narration_text=(
                f"Beat {idx} explores why isolated sandboxes stop prompt injection cascades."
            ),
            duration_hint_s=duration_per_beat_s,
            visual_grammar=grammar,
            speaker_id="narrator",
            caption_y=caption_y,
            caption_x_min=caption_x_min,
            caption_x_max=caption_x_max,
            has_opening_motion=(has_opening_motion if idx == 0 else False),
            pattern_interrupt=(idx > 0),
            is_filler_intro=(is_filler_intro if idx == 0 else False),
        )
        for idx, grammar in enumerate(beat_grammars)
    ]
    provenance = StoryProvenance(
        claims=claims
        if claims is not None
        else [
            FactClaim(
                claim_id="c1",
                statement="No-network containers block outbound sockets at kernel level.",
                verbatim_quote="network_mode: none removes the container network stack.",
                source_urls=["https://docs.docker.com/engine/network/"],
                registrable_domains=["docker.com"],
                is_official_primary_source=True,
                verified_by="gemma4:e2b-it-qat",
            )
        ],
        media_assets=media_assets
        if media_assets is not None
        else [
            AssetProvenance(
                asset_id="vo-1",
                source_name="Kokoro-82M-ONNX",
                model_id="Kokoro-82M-ONNX",
                license_code="Apache-2.0",
                sha256=FAKE_SHA256,
                is_audio=True,
                content_id_claim_free=all_audio_claim_free,
            )
        ],
        contains_realistic_synthetic_media=contains_realistic_synthetic_media,
        all_audio_claim_free=all_audio_claim_free,
        source_excerpts=source_excerpts or [],
    )
    return StorySpec(
        episode_id=episode_id,
        channel_profile_id="tech_ai_explainers",
        title="Why AI Agents Need Zero-Trust Sandboxes",
        target_formats=formats,
        narrative_archetype="explainer_reveal",
        hook_archetype="contrarian_question",
        visual_grammar_plan=beat_grammars,
        beats=beats,
        provenance=provenance,
        contains_realistic_synthetic_media=contains_realistic_synthetic_media,
        seamless_loop=seamless_loop,
    )


class FakeScriptEngine:
    async def draft_story_spec(
        self,
        topic: str,
        profile: ChannelProfile,
        source_context: list[str],
    ) -> StorySpec:
        return make_sample_story_spec(episode_id=f"{profile.profile_id}-fake")


class FakeDiagramVideoEngine:
    async def render_diagram_clip(
        self,
        choreography_json: Path,
        output_mp4: Path,
        fps: int = 60,
    ) -> Path:
        output_mp4.parent.mkdir(parents=True, exist_ok=True)
        output_mp4.write_bytes(b"FAKE_ARCHIFY_MP4")
        return output_mp4


class FakeVoiceEngine:
    async def synthesize(
        self,
        text: str,
        output_wav: Path,
        profile: ChannelProfile,
        speaker_id: str = "narrator",
    ) -> Path:
        output_wav.parent.mkdir(parents=True, exist_ok=True)
        output_wav.write_bytes(b"RIFF_FAKE_WAV")
        return output_wav


class FakeAlignmentEngine:
    async def align_words(
        self,
        audio_path: Path,
        transcript: str,
    ) -> list[dict[str, float | str]]:
        words = transcript.split()
        return [
            {"word": w, "start": round(i * 0.4, 2), "end": round((i + 1) * 0.4, 2)}
            for i, w in enumerate(words)
        ]


class FakeMusicEngine:
    async def generate_bgm(
        self,
        mood_prompt: str,
        duration_s: float,
        output_wav: Path,
    ) -> Path:
        output_wav.parent.mkdir(parents=True, exist_ok=True)
        output_wav.write_bytes(b"RIFF_FAKE_BGM")
        return output_wav


class FakeImageEngine:
    async def generate_image(
        self,
        prompt: str,
        output_png: Path,
        width: int = 1080,
        height: int = 1920,
    ) -> Path:
        output_png.parent.mkdir(parents=True, exist_ok=True)
        output_png.write_bytes(b"\x89PNG\r\n\x1a\nFAKE")
        return output_png


class FakeMotionClipEngine:
    async def generate_motion_clip(
        self,
        prompt_or_image: str | Path,
        output_mp4: Path,
        duration_s: float = 5.0,
    ) -> Path:
        output_mp4.parent.mkdir(parents=True, exist_ok=True)
        output_mp4.write_bytes(b"FAKE_MOTION_MP4")
        return output_mp4


class FakeCompositorEngine:
    async def render_composition(
        self,
        project_dir: Path,
        output_mp4: Path,
        width: int,
        height: int,
        fps: int = 30,
    ) -> Path:
        output_mp4.parent.mkdir(parents=True, exist_ok=True)
        output_mp4.write_bytes(b"FAKE_COMPOSITE_MP4")
        return output_mp4


class FakeThumbnailEngine:
    async def generate_thumbnails(
        self,
        video_mp4: Path,
        title: str,
        output_dir: Path,
        variants: int = 3,
    ) -> list[Path]:
        output_dir.mkdir(parents=True, exist_ok=True)
        outputs: list[Path] = []
        for idx in range(variants):
            p = output_dir / f"thumb-{idx + 1}.png"
            p.write_bytes(b"\x89PNG\r\n\x1a\nTHUMB")
            outputs.append(p)
        return outputs


class FakeQAEvaluator:
    async def evaluate(
        self,
        spec: StorySpec,
        mp4_path: Path,
        composition_dir: Path | None = None,
    ) -> QAReport:
        digest = hashlib.sha256(mp4_path.read_bytes()).hexdigest()
        return QAReport(
            episode_id=spec.episode_id,
            artifact_sha256=digest,
            passed=True,
            lufs_integrated=-14.0,
            true_peak_dbtp=-1.2,
            duration_s=spec.total_duration_s,
            width=1080,
            height=1920,
            safe_zone_passed=True,
            faststart_enabled=True,
            disclosure_required=spec.contains_realistic_synthetic_media,
            checks=[QACheckItem(layer="ffprobe", name="loudness", passed=True)],
            evaluated_at=datetime.now(UTC),
        )


class FakePublisher:
    async def publish(
        self,
        entry: PublishOutboxEntry,
        ticket: ConfirmationTicket,
        artifact_path: Path,
    ) -> PublishReceipt:
        actual_sha = hashlib.sha256(artifact_path.read_bytes()).hexdigest()
        if actual_sha != ticket.artifact_sha256 or actual_sha != entry.artifact_sha256:
            raise ValueError("SHA-256 tamper seal mismatch")
        if ticket.consumed:
            raise ValueError("Confirmation ticket already consumed")
        return PublishReceipt(
            receipt_id=f"rcpt-{entry.episode_id}",
            outbox_id=entry.outbox_id,
            episode_id=entry.episode_id,
            platform=entry.platform,
            artifact_sha256=actual_sha,
            idempotency_key=entry.idempotency_key,
            remote_id="fake-remote-123",
            remote_url="https://example.invalid/watch/fake-remote-123",
            privacy_status=ticket.privacy_status,
            contains_synthetic_media=entry.contains_synthetic_media,
            published_at=datetime.now(UTC),
        )


class FakeAnalyticsClient:
    async def fetch_metrics(
        self,
        receipt: PublishReceipt,
        window: AnalyticsWindow,
    ) -> EpisodeMetricsSnapshot:
        return EpisodeMetricsSnapshot(
            snapshot_id=f"snap-{receipt.episode_id}-{window.value}",
            episode_id=receipt.episode_id,
            platform=receipt.platform,
            window=window,
            creator_content_type="SHORTS",
            views=1250,
            average_view_percentage=94.2,
            subscribers_gained=18,
            reels_skip_rate=0.28,
            ig_reels_avg_watch_time_s=24.5,
            reach=1100,
            saved=42,
            shares=19,
            captured_at=datetime.now(UTC),
        )
