"""Strict Protocol contracts for all dual-tier AI/media/publishing adapters."""

from __future__ import annotations

from pathlib import Path
from typing import Protocol, runtime_checkable

from vi_automation.schemas.analytics import AnalyticsWindow, EpisodeMetricsSnapshot
from vi_automation.schemas.profile import ChannelProfile
from vi_automation.schemas.publish import (
    ConfirmationTicket,
    PublishOutboxEntry,
    PublishReceipt,
    QAReport,
)
from vi_automation.schemas.story_spec import StorySpec


@runtime_checkable
class ScriptEngine(Protocol):
    """Generates a validated canonical StorySpec for a topic and channel profile."""

    async def draft_story_spec(
        self,
        topic: str,
        profile: ChannelProfile,
        source_context: list[str],
    ) -> StorySpec: ...


@runtime_checkable
class DiagramVideoEngine(Protocol):
    """Renders validated Archify choreography specs into 1080p60 MP4 clips."""

    async def render_diagram_clip(
        self,
        choreography_json: Path,
        output_mp4: Path,
        fps: int = 60,
    ) -> Path: ...


@runtime_checkable
class VoiceEngine(Protocol):
    """Synthesizes commercial-safe narration (supports U6 voice blending & speakers)."""

    async def synthesize(
        self,
        text: str,
        output_wav: Path,
        profile: ChannelProfile,
        speaker_id: str = "narrator",
    ) -> Path: ...


@runtime_checkable
class AlignmentEngine(Protocol):
    """Produces word-level timing alignments from rendered voiceover audio."""

    async def align_words(
        self,
        audio_path: Path,
        transcript: str,
    ) -> list[dict[str, float | str]]: ...


@runtime_checkable
class MusicEngine(Protocol):
    """Provides claim-free background music and procedural/CC0 SFX assets."""

    async def generate_bgm(
        self,
        mood_prompt: str,
        duration_s: float,
        output_wav: Path,
    ) -> Path: ...


@runtime_checkable
class ImageEngine(Protocol):
    """Generates original bespoke scene illustrations or character reference sheets."""

    async def generate_image(
        self,
        prompt: str,
        output_png: Path,
        width: int = 1080,
        height: int = 1920,
    ) -> Path: ...


@runtime_checkable
class MotionClipEngine(Protocol):
    """Creates 2.5D depth-parallax clips (Tier 1) or selective hero video clips (Tier 2)."""

    async def generate_motion_clip(
        self,
        prompt_or_image: str | Path,
        output_mp4: Path,
        duration_s: float = 5.0,
    ) -> Path: ...


@runtime_checkable
class CompositorEngine(Protocol):
    """Compiles and renders HyperFrames HTML+GSAP compositions to MP4."""

    async def render_composition(
        self,
        project_dir: Path,
        output_mp4: Path,
        width: int,
        height: int,
        fps: int = 30,
    ) -> Path: ...


@runtime_checkable
class ThumbnailEngine(Protocol):
    """Builds multi-variant thumbnail packs (U9) from rendered MP4 keyframes."""

    async def generate_thumbnails(
        self,
        video_mp4: Path,
        title: str,
        output_dir: Path,
        variants: int = 3,
    ) -> list[Path]: ...


@runtime_checkable
class QAEvaluator(Protocol):
    """Executes the 5-layer automated QA verification gate over a rendered master."""

    async def evaluate(
        self,
        spec: StorySpec,
        mp4_path: Path,
        composition_dir: Path | None = None,
    ) -> QAReport: ...


@runtime_checkable
class Publisher(Protocol):
    """Isolated Z3-Pub executor enforcing single-use ticket + SHA-256 verification."""

    async def publish(
        self,
        entry: PublishOutboxEntry,
        ticket: ConfirmationTicket,
        artifact_path: Path,
    ) -> PublishReceipt: ...


@runtime_checkable
class AnalyticsClient(Protocol):
    """Fetches YouTube Analytics / Instagram Insights snapshots using unified metrics."""

    async def fetch_metrics(
        self,
        receipt: PublishReceipt,
        window: AnalyticsWindow,
    ) -> EpisodeMetricsSnapshot: ...
