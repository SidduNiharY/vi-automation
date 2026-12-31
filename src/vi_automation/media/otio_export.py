"""Pure-Python OpenTimelineIO (`.otio` Timeline.1, Apache 2.0 compatible) exporter.

Exports a canonical `StorySpec` or `AudioFirstCompilePlan` directly to an OpenTimelineIO
`Timeline.1` JSON file so flagship episodes can open cleanly in DaVinci Resolve with zero
unapproved pip dependencies (`VSEC-30`).
"""

from __future__ import annotations

import json
import os
import tempfile
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from vi_automation.media.compiler import AudioFirstCompilePlan
from vi_automation.schemas.story_spec import StorySpec, TargetFormat

OTIO_TIMELINE_SCHEMA = "Timeline.1"


def rational_time(seconds: float, rate: float = 60.0) -> dict[str, Any]:
    """Encode a timestamp or duration as an OTIO `RationalTime.1` object."""
    if rate <= 0.0:
        raise ValueError(f"OTIO rate must be positive, got {rate}")
    frames = round(max(0.0, float(seconds)) * float(rate), 4)
    return {
        "OTIO_SCHEMA": "RationalTime.1",
        "rate": float(rate),
        "value": frames,
    }


def time_range(start_s: float, duration_s: float, rate: float = 60.0) -> dict[str, Any]:
    """Encode an OTIO `TimeRange.1` spanning `[start_s, start_s + duration_s]`."""
    return {
        "OTIO_SCHEMA": "TimeRange.1",
        "start_time": rational_time(start_s, rate),
        "duration": rational_time(max(0.0, duration_s), rate),
    }


def _media_reference(path: Path | str | None, duration_s: float, rate: float) -> dict[str, Any]:
    if path is None:
        return {
            "OTIO_SCHEMA": "MissingReference.1",
            "metadata": {},
            "name": "",
            "available_range": time_range(0.0, duration_s, rate),
        }
    target = Path(path)
    target_url = target.resolve().as_uri() if target.is_absolute() else str(path)
    return {
        "OTIO_SCHEMA": "ExternalReference.1",
        "metadata": {},
        "name": target.name,
        "target_url": target_url,
        "available_range": time_range(0.0, duration_s, rate),
    }


def _make_marker(
    name: str,
    start_s: float,
    *,
    rate: float,
    color: str = "CYAN",
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "OTIO_SCHEMA": "Marker.1",
        "name": name,
        "color": color,
        "marked_range": time_range(start_s, 0.0, rate),
        "metadata": metadata or {},
    }


def _make_clip(
    name: str,
    duration_s: float,
    *,
    rate: float,
    source_start_s: float = 0.0,
    media_path: Path | str | None = None,
    markers: list[dict[str, Any]] | None = None,
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "OTIO_SCHEMA": "Clip.1",
        "name": name,
        "source_range": time_range(source_start_s, duration_s, rate),
        "media_reference": _media_reference(media_path, source_start_s + duration_s, rate),
        "effects": [],
        "markers": markers or [],
        "metadata": metadata or {},
    }


def _make_gap(duration_s: float, *, rate: float) -> dict[str, Any]:
    return {
        "OTIO_SCHEMA": "Gap.1",
        "name": "Gap",
        "source_range": time_range(0.0, duration_s, rate),
        "effects": [],
        "markers": [],
        "metadata": {},
    }


def _make_track(
    name: str,
    kind: str,
    children: list[dict[str, Any]],
    *,
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "OTIO_SCHEMA": "Track.1",
        "name": name,
        "kind": kind,
        "children": children,
        "effects": [],
        "markers": [],
        "metadata": metadata or {},
    }


def export_story_spec_to_otio(
    spec: StorySpec,
    *,
    fps: int | None = None,
    audio_first_plan: AudioFirstCompilePlan | None = None,
    media_paths: Mapping[str, Path | str] | None = None,
    voiceover_path: Path | str | None = None,
    bgm_path: Path | str | None = None,
) -> dict[str, Any]:
    """Export a canonical `StorySpec` (optionally timed by `AudioFirstCompilePlan`) to OTIO."""
    is_long = TargetFormat.YOUTUBE_LONG in spec.target_formats
    if audio_first_plan is not None:
        rate = float(audio_first_plan.format_spec.fps)
        width = audio_first_plan.format_spec.width
        height = audio_first_plan.format_spec.height
        target_format = audio_first_plan.format_spec.target_format.value
    else:
        rate = float(fps if fps is not None else (30 if is_long else 60))
        width, height = (1920, 1080) if is_long else (1080, 1920)
        target_format = spec.target_formats[0].value

    timing_by_beat = (
        {beat.beat_id: beat for beat in audio_first_plan.timeline.beats}
        if audio_first_plan is not None
        else {}
    )
    media_map = dict(media_paths or {})

    v1_clips: list[dict[str, Any]] = []
    v2_overlays: list[dict[str, Any]] = []
    a1_voice: list[dict[str, Any]] = []
    a2_foley: list[dict[str, Any]] = []
    global_markers: list[dict[str, Any]] = []

    cursor_s = 0.0
    for beat in sorted(spec.beats, key=lambda b: b.order):
        timed = timing_by_beat.get(beat.beat_id)
        duration_s = timed.duration_s if timed is not None else beat.duration_hint_s
        beat_start_s = timed.start_s if timed is not None else cursor_s

        beat_markers: list[dict[str, Any]] = []
        if beat.chapter_title:
            global_markers.append(
                _make_marker(
                    beat.chapter_title,
                    beat_start_s,
                    rate=rate,
                    color="GREEN",
                    metadata={"beat_id": beat.beat_id, "kind": "chapter"},
                )
            )
        if beat.pattern_interrupt:
            beat_markers.append(
                _make_marker(
                    f"PatternInterrupt:{beat.beat_id}",
                    0.0,
                    rate=rate,
                    color="ORANGE",
                    metadata={"beat_id": beat.beat_id},
                )
            )

        clip_media = media_map.get(beat.beat_id)
        if clip_media is None and beat.asset_ids:
            clip_media = media_map.get(beat.asset_ids[0])

        v1_clips.append(
            _make_clip(
                f"{beat.beat_id} [{beat.visual_grammar.value}]",
                duration_s,
                rate=rate,
                media_path=clip_media,
                markers=beat_markers,
                metadata={
                    "beat_id": beat.beat_id,
                    "visual_grammar": beat.visual_grammar.value,
                    "speaker_id": beat.speaker_id,
                    "camera_motion": beat.camera_motion,
                    "registry_block_id": beat.registry_block_id,
                },
            )
        )

        if beat.registry_block_id:
            v2_overlays.append(
                _make_clip(
                    f"UI:{beat.registry_block_id}",
                    duration_s,
                    rate=rate,
                    metadata={
                        "beat_id": beat.beat_id,
                        "registry_block_id": beat.registry_block_id,
                        "caption_y": beat.caption_y,
                    },
                )
            )
        else:
            v2_overlays.append(_make_gap(duration_s, rate=rate))

        a1_voice.append(
            _make_clip(
                f"VO:{beat.beat_id}:{beat.speaker_id}",
                duration_s,
                rate=rate,
                source_start_s=beat_start_s if voiceover_path is not None else 0.0,
                media_path=voiceover_path,
                metadata={
                    "beat_id": beat.beat_id,
                    "speaker_id": beat.speaker_id,
                    "narration_text": beat.narration_text,
                    "delivery_cue": beat.delivery_cue,
                },
            )
        )

        cue = beat.sfx_cue_type or beat.sfx_cue
        if cue:
            a2_foley.append(
                _make_clip(
                    f"SFX:{cue}",
                    min(duration_s, 1.0),
                    rate=rate,
                    media_path=media_map.get(f"sfx:{cue}"),
                    metadata={"beat_id": beat.beat_id, "sfx_cue": cue},
                )
            )
            if duration_s > 1.0:
                a2_foley.append(_make_gap(duration_s - 1.0, rate=rate))
        else:
            a2_foley.append(_make_gap(duration_s, rate=rate))

        cursor_s = beat_start_s + duration_s

    total_duration_s = (
        audio_first_plan.timeline.total_duration_s if audio_first_plan is not None else cursor_s
    )

    if audio_first_plan is not None:
        for interrupt in audio_first_plan.pattern_interrupts:
            global_markers.append(
                _make_marker(
                    f"{interrupt.kind}:{interrupt.trigger_word or interrupt.beat_id}",
                    interrupt.timestamp_s,
                    rate=rate,
                    color="YELLOW",
                    metadata={
                        "beat_id": interrupt.beat_id,
                        "kind": interrupt.kind,
                        "trigger_word": interrupt.trigger_word,
                    },
                )
            )

    tracks = [
        _make_track("V1 - Visuals", "Video", v1_clips),
        _make_track("V2 - Graphics & Captions", "Video", v2_overlays),
        _make_track("A1 - Voiceover", "Audio", a1_voice),
        _make_track("A2 - Foley & SFX", "Audio", a2_foley),
    ]
    if bgm_path is not None and total_duration_s > 0.0:
        tracks.append(
            _make_track(
                "A3 - BGM Underscore",
                "Audio",
                [
                    _make_clip(
                        "BGM Underscore",
                        total_duration_s,
                        rate=rate,
                        media_path=bgm_path,
                        metadata={"target_lufs": -14.0},
                    )
                ],
            )
        )

    return {
        "OTIO_SCHEMA": OTIO_TIMELINE_SCHEMA,
        "name": spec.title,
        "global_start_time": rational_time(0.0, rate),
        "metadata": {
            "vi_automation": {
                "episode_id": spec.episode_id,
                "channel_profile_id": spec.channel_profile_id,
                "schema_version": spec.schema_version,
                "target_format": target_format,
                "fps": int(rate),
                "width": width,
                "height": height,
                "contains_realistic_synthetic_media": spec.contains_realistic_synthetic_media,
                "total_duration_s": round(total_duration_s, 4),
            }
        },
        "tracks": {
            "OTIO_SCHEMA": "Stack.1",
            "name": "tracks",
            "children": tracks,
            "effects": [],
            "markers": global_markers,
            "metadata": {},
        },
    }


def export_compile_plan_to_otio(
    plan: AudioFirstCompilePlan,
    *,
    title: str | None = None,
    media_paths: Mapping[str, Path | str] | None = None,
    voiceover_path: Path | str | None = None,
    bgm_path: Path | str | None = None,
) -> dict[str, Any]:
    """Export an `AudioFirstCompilePlan` directly to an OpenTimelineIO `Timeline.1` dict."""
    rate = float(plan.format_spec.fps)
    media_map = dict(media_paths or {})

    v1_clips: list[dict[str, Any]] = []
    a1_voice: list[dict[str, Any]] = []
    global_markers: list[dict[str, Any]] = []

    for beat in plan.timeline.beats:
        speaker_id = beat.words[0].speaker_id if beat.words else "narrator"
        v1_clips.append(
            _make_clip(
                f"{beat.beat_id}",
                beat.duration_s,
                rate=rate,
                media_path=media_map.get(beat.beat_id),
                metadata={
                    "beat_id": beat.beat_id,
                    "speaker_id": speaker_id,
                    "word_count": len(beat.words),
                },
            )
        )
        a1_voice.append(
            _make_clip(
                f"VO:{beat.beat_id}:{speaker_id}",
                beat.duration_s,
                rate=rate,
                source_start_s=beat.start_s if voiceover_path is not None else 0.0,
                media_path=voiceover_path or beat.wav_path,
                metadata={"beat_id": beat.beat_id, "speaker_id": speaker_id},
            )
        )

    for interrupt in plan.pattern_interrupts:
        global_markers.append(
            _make_marker(
                f"{interrupt.kind}:{interrupt.trigger_word or interrupt.beat_id}",
                interrupt.timestamp_s,
                rate=rate,
                color="YELLOW",
                metadata={"beat_id": interrupt.beat_id, "kind": interrupt.kind},
            )
        )

    tracks = [
        _make_track("V1 - Visuals", "Video", v1_clips),
        _make_track("A1 - Voiceover", "Audio", a1_voice),
    ]
    if bgm_path is not None and plan.timeline.total_duration_s > 0.0:
        tracks.append(
            _make_track(
                "A2 - BGM Underscore",
                "Audio",
                [
                    _make_clip(
                        "BGM Underscore",
                        plan.timeline.total_duration_s,
                        rate=rate,
                        media_path=bgm_path,
                    )
                ],
            )
        )

    return {
        "OTIO_SCHEMA": OTIO_TIMELINE_SCHEMA,
        "name": title or plan.episode_id,
        "global_start_time": rational_time(0.0, rate),
        "metadata": {
            "vi_automation": {
                "episode_id": plan.episode_id,
                "target_format": plan.format_spec.target_format.value,
                "fps": plan.format_spec.fps,
                "width": plan.format_spec.width,
                "height": plan.format_spec.height,
                "total_duration_s": round(plan.timeline.total_duration_s, 4),
            }
        },
        "tracks": {
            "OTIO_SCHEMA": "Stack.1",
            "name": "tracks",
            "children": tracks,
            "effects": [],
            "markers": global_markers,
            "metadata": {},
        },
    }


def write_otio_file(otio_doc: Mapping[str, Any], output_path: Path) -> Path:
    """Atomically serialize an OTIO `Timeline.1` JSON document to disk."""
    if otio_doc.get("OTIO_SCHEMA") != OTIO_TIMELINE_SCHEMA:
        raise ValueError(f"Expected OTIO_SCHEMA={OTIO_TIMELINE_SCHEMA!r}")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    encoded = (json.dumps(otio_doc, indent=2) + "\n").encode("utf-8")
    fd, tmp_name = tempfile.mkstemp(prefix=".vi-otio-", suffix=".tmp", dir=str(output_path.parent))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(encoded)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, output_path)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise
    return output_path
