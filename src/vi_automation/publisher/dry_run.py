"""Zero-OAuth Local Dry-Run Packager emitting MP4, chapters, attributions, and multi-lang SRTs."""

from __future__ import annotations

import json
import shutil
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from vi_automation.compliance.disclosure import evaluate_synthetic_disclosure
from vi_automation.compliance.licenses import validate_story_spec_compliance
from vi_automation.schemas.publish import (
    ConfirmationTicket,
    PublishOutboxEntry,
    PublishReceipt,
)
from vi_automation.schemas.story_spec import StoryBeat, StorySpec
from vi_automation.security.tamper import verify_publish_seal

DEFAULT_SUBTITLE_LANGUAGES: tuple[str, ...] = ("en", "es", "pt", "hi", "te")


@dataclass(frozen=True, slots=True)
class DryRunExportBundle:
    """Filesystem layout produced by DryRunPackager for offline inspection or manual upload."""

    export_dir: Path
    video_mp4: Path
    metadata_json: Path
    description_txt: Path
    caption_files: dict[str, Path]
    artifact_sha256: str


def _format_chapter_clock(seconds: float) -> str:
    total_sec = max(0, round(seconds))
    hours, rem = divmod(total_sec, 3600)
    minutes, secs = divmod(rem, 60)
    if hours > 0:
        return f"{hours:d}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"


def format_srt_timestamp(seconds: float) -> str:
    """Format seconds as SubRip `HH:MM:SS,mmm` timestamp."""
    clamped = max(0.0, seconds)
    total_ms = round(clamped * 1000)
    hours, rem_ms = divmod(total_ms, 3_600_000)
    minutes, rem_ms = divmod(rem_ms, 60_000)
    secs, millis = divmod(rem_ms, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"


def build_youtube_chapters(beats: list[StoryBeat]) -> list[str]:
    """Generate YouTube-compliant timestamped chapter lines (`00:00 Intro` first, U10)."""
    if not beats:
        return []

    lines: list[str] = []
    cursor_s = 0.0
    ordered = sorted(beats, key=lambda b: b.order)
    for idx, beat in enumerate(ordered):
        if idx == 0:
            title = beat.chapter_title or "Intro"
            lines.append(f"00:00 {title}")
        elif beat.chapter_title:
            lines.append(f"{_format_chapter_clock(cursor_s)} {beat.chapter_title}")
        cursor_s += beat.duration_hint_s
    return lines


def render_srt_captions(
    beats: list[StoryBeat],
    *,
    translated_lines: dict[str, str] | None = None,
) -> str:
    """Compile ordered StoryBeats into a valid UTF-8 `.srt` subtitle track (U10)."""
    ordered = sorted(beats, key=lambda b: b.order)
    blocks: list[str] = []
    cursor_s = 0.0
    for idx, beat in enumerate(ordered, start=1):
        start_ts = format_srt_timestamp(cursor_s)
        end_ts = format_srt_timestamp(cursor_s + beat.duration_hint_s)
        text = (
            translated_lines[beat.beat_id].strip()
            if translated_lines and beat.beat_id in translated_lines
            else beat.narration_text.strip()
        )
        blocks.append(f"{idx}\n{start_ts} --> {end_ts}\n{text}\n")
        cursor_s += beat.duration_hint_s
    return "\n".join(blocks)


def build_full_description(
    *,
    base_description: str,
    chapters: list[str],
    attribution_lines: list[str],
) -> str:
    """Compose YouTube/Instagram description with U10 Chapters and VSEC-39 attributions."""
    sections: list[str] = []
    if base_description.strip():
        sections.append(base_description.strip())
    if chapters:
        sections.append("Chapters:\n" + "\n".join(chapters))
    if attribution_lines:
        sections.append(
            "Credits & Licenses:\n" + "\n".join(f"- {line}" for line in attribution_lines)
        )
    return "\n\n".join(sections)


class DryRunPackager:
    """Exports tamper-verified master MP4 + metadata + chapters + multi-lang `.srt` locally."""

    def __init__(self, *, output_root: Path) -> None:
        self.output_root = output_root

    def package_story_spec(
        self,
        *,
        spec: StorySpec,
        source_mp4: Path,
        expected_sha256: str,
        base_description: str = "",
        translations_by_lang: dict[str, dict[str, str]] | None = None,
        languages: tuple[str, ...] = DEFAULT_SUBTITLE_LANGUAGES,
    ) -> DryRunExportBundle:
        """Validate VSEC-39 + SHA-256 and write a complete offline upload package."""
        verified_sha = verify_publish_seal(
            source_mp4,
            expected_artifact_sha256=expected_sha256,
            ticket_artifact_sha256=expected_sha256,
        )
        attributions = validate_story_spec_compliance(spec)
        disclosure = evaluate_synthetic_disclosure(spec)
        chapters = build_youtube_chapters(spec.beats)
        full_description = build_full_description(
            base_description=base_description or spec.title,
            chapters=chapters,
            attribution_lines=attributions,
        )

        export_dir = self.output_root / spec.episode_id
        captions_dir = export_dir / "captions"
        captions_dir.mkdir(parents=True, exist_ok=True)

        dest_mp4 = export_dir / f"{spec.episode_id}.mp4"
        if source_mp4.resolve() != dest_mp4.resolve():
            shutil.copy2(source_mp4, dest_mp4)

        caption_files: dict[str, Path] = {}
        for lang in languages:
            lang_map = (translations_by_lang or {}).get(lang)
            srt_body = render_srt_captions(spec.beats, translated_lines=lang_map)
            srt_path = captions_dir / f"{spec.episode_id}.{lang}.srt"
            srt_path.write_text(srt_body, encoding="utf-8")
            caption_files[lang] = srt_path

        description_txt = export_dir / "description.txt"
        description_txt.write_text(full_description, encoding="utf-8")

        metadata = {
            "episode_id": spec.episode_id,
            "channel_profile_id": spec.channel_profile_id,
            "title": spec.title,
            "language_code": spec.language_code,
            "target_formats": [fmt.value for fmt in spec.target_formats],
            "artifact_sha256": verified_sha,
            "youtube": {
                "privacyStatus": "private",
                "containsSyntheticMedia": disclosure.youtube_contains_synthetic_media,
                "chapters": chapters,
                "captionLanguages": list(caption_files.keys()),
            },
            "instagram": {
                "media_type": "REELS",
                "is_ai_generated": disclosure.instagram_is_ai_generated,
            },
            "attributions": attributions,
            "packaged_at": datetime.now(UTC).isoformat(),
        }
        metadata_json = export_dir / "metadata.json"
        metadata_json.write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")

        return DryRunExportBundle(
            export_dir=export_dir,
            video_mp4=dest_mp4,
            metadata_json=metadata_json,
            description_txt=description_txt,
            caption_files=caption_files,
            artifact_sha256=verified_sha,
        )

    async def publish(
        self,
        entry: PublishOutboxEntry,
        ticket: ConfirmationTicket,
        artifact_path: Path,
    ) -> PublishReceipt:
        """Publisher Protocol implementation writing a dry-run receipt without network calls."""
        verified_sha = verify_publish_seal(
            artifact_path,
            expected_artifact_sha256=entry.artifact_sha256,
            ticket_artifact_sha256=ticket.artifact_sha256,
        )
        export_dir = self.output_root / entry.episode_id
        export_dir.mkdir(parents=True, exist_ok=True)
        dest_mp4 = export_dir / artifact_path.name
        if artifact_path.resolve() != dest_mp4.resolve():
            shutil.copy2(artifact_path, dest_mp4)

        manifest_path = export_dir / "outbox_manifest.json"
        manifest_path.write_text(
            json.dumps(
                {
                    "outbox_id": entry.outbox_id,
                    "episode_id": entry.episode_id,
                    "platform": entry.platform.value,
                    "artifact_sha256": verified_sha,
                    "privacy_status": ticket.privacy_status,
                    "contains_synthetic_media": entry.contains_synthetic_media,
                    "title": entry.title,
                    "description": entry.description,
                    "tags": entry.tags,
                },
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )

        return PublishReceipt(
            receipt_id=f"dryrun-{uuid.uuid4().hex[:12]}",
            outbox_id=entry.outbox_id,
            episode_id=entry.episode_id,
            platform=entry.platform,
            artifact_sha256=verified_sha,
            idempotency_key=entry.idempotency_key,
            remote_id=f"local:{dest_mp4.name}",
            remote_url=dest_mp4.as_uri(),
            privacy_status=ticket.privacy_status,
            contains_synthetic_media=entry.contains_synthetic_media,
            published_at=datetime.now(UTC),
        )
