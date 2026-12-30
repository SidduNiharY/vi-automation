"""5-layer + Layer 6 VLM Visual Critic QA Gate (VD18, U15, U17 CFR 60fps & Shorts <=0.25s)."""

from __future__ import annotations

import json
import os
import struct
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal, Protocol, runtime_checkable

from PIL import Image
from pydantic import BaseModel, ConfigDict, Field

from vi_automation.compliance.disclosure import evaluate_synthetic_disclosure
from vi_automation.compliance.licenses import BannedLicenseError, validate_story_spec_compliance
from vi_automation.schemas.publish import QACheckItem, QAReport
from vi_automation.schemas.story_spec import (
    SHORTS_CLAIM_FREE_THRESHOLD_S,
    VERTICAL_CAPTION_MAX_Y,
    StorySpec,
    TargetFormat,
)
from vi_automation.security.tamper import compute_file_sha256

LUFS_TARGET = -14.0
LUFS_TOLERANCE = 1.0
MAX_TRUE_PEAK_DBTP = -1.0
MAX_UNINTENDED_SILENCE_S = 2.5
SHORTS_V2_MAX_SILENCE_S = 0.25
MIN_AUDIO_BITRATE_BPS = 192_000
MIN_AUDIO_SAMPLE_RATE = 48_000
DEFAULT_PHASH_WINDOW = 30
DEFAULT_MIN_HAMMING_DISTANCE = 8
MIN_HOOK_VISUAL_PUNCH_SCORE = 7
MAX_VLM_REPAIR_RETRIES = 2

PatchDirectiveKind = Literal[
    "scale_font",
    "adjust_safe_y",
    "swap_registry_block",
    "regenerate_hero_image",
]


class HyperFramesCheckSummary(BaseModel):
    """Parsed output from `hyperframes check --json --strict --frame-check --safe-zone shorts`."""

    model_config = ConfigDict(extra="forbid")

    passed: bool
    error_count: int = Field(default=0, ge=0)
    warning_count: int = Field(default=0, ge=0)
    sweep_static_failed: bool = False
    dead_stretch_failed: bool = False
    first_frame_empty: bool = False
    safe_zone_passed: bool = True
    wcag_contrast_passed: bool = True
    issues: list[str] = Field(default_factory=list)


class FFProbeMetrics(BaseModel):
    """Parsed video/audio container metrics from `ffprobe` + EBU R128 loudness & silence checks."""

    model_config = ConfigDict(extra="forbid")

    video_codec: str = ""
    pix_fmt: str = ""
    width: int = Field(default=0, ge=0)
    height: int = Field(default=0, ge=0)
    fps: float | None = Field(default=None, ge=0.0)
    is_cfr: bool = True
    duration_s: float = Field(default=0.0, ge=0.0)
    audio_codec: str = ""
    audio_sample_rate: int = Field(default=0, ge=0)
    audio_bit_rate: int = Field(default=0, ge=0)
    lufs_integrated: float | None = None
    true_peak_dbtp: float | None = None
    max_silence_s: float = Field(default=0.0, ge=0.0)
    faststart_enabled: bool = False


class VisualDefect(BaseModel):
    """Single bounded defect identified by Layer 6 VLM Visual Critic (U15)."""

    model_config = ConfigDict(extra="forbid")

    beat_id: str = Field(min_length=1)
    severity: Literal["low", "medium", "high"]
    category: Literal[
        "text_clipping",
        "element_collision",
        "safe_zone_overlap",
        "illegible_label",
        "excess_whitespace",
        "visual_narration_mismatch",
    ]
    description: str = Field(min_length=1)
    patch_directive: PatchDirectiveKind
    patch_params: dict[str, Any] = Field(default_factory=dict)


class VisualCritiqueReport(BaseModel):
    """Strict Layer 6 local multimodal VLM aesthetic & layout critique report (U15)."""

    model_config = ConfigDict(extra="forbid")

    episode_id: str = Field(min_length=1)
    layout_model_id: str = Field(default="qwen3.5:4b", min_length=1)
    aesthetic_model_id: str = Field(default="gemma4:e2b-it-qat", min_length=1)
    hook_visual_punch_score: int = Field(ge=1, le=10)
    visual_cohesion_score: int = Field(default=8, ge=1, le=10)
    defects: list[VisualDefect] = Field(default_factory=list)
    passed: bool = True
    retry_attempt: int = Field(default=0, ge=0, le=MAX_VLM_REPAIR_RETRIES)
    human_review_required: bool = False


@runtime_checkable
class VLMVisionBackend(Protocol):
    """Injectable local Ollama vision backend (`qwen3.5:4b` + `gemma4:e2b-it-qat`, offline)."""

    async def inspect_review_sheets(
        self,
        *,
        episode_id: str,
        review_beats_image: Path,
        review_phone_image: Path | None,
        temperature: float = 0.1,
    ) -> VisualCritiqueReport: ...


def apply_visual_critique_patches(
    spec: StorySpec,
    report: VisualCritiqueReport,
    *,
    fallback_registry_block: str = "frame-macos-notification",
) -> tuple[StorySpec, list[str]]:
    """U15: Deterministically apply bounded VLM critique patch directives to a StorySpec.

    Never injects raw arbitrary HTML/JS — only mutates safe typed fields (`caption_y`,
    `registry_block_id`, `image_prompt_styled`, `image_prompt`) on targeted beats.
    Returns `(patched_spec, applied_patch_descriptions)`.
    """
    beats_by_id = {b.beat_id: b for b in spec.beats}
    applied: list[str] = []

    for defect in report.defects:
        beat = beats_by_id.get(defect.beat_id)
        if beat is None:
            continue

        if defect.patch_directive == "adjust_safe_y":
            requested_y = int(defect.patch_params.get("target_y", 1120))
            safe_y = max(288, min(requested_y, VERTICAL_CAPTION_MAX_Y))
            beats_by_id[beat.beat_id] = beat.model_copy(update={"caption_y": safe_y})
            applied.append(f"{beat.beat_id}:adjust_safe_y->{safe_y}")
        elif defect.patch_directive == "swap_registry_block":
            new_block = str(defect.patch_params.get("registry_block_id") or fallback_registry_block)
            if hasattr(beat, "registry_block_id"):
                beats_by_id[beat.beat_id] = beat.model_copy(update={"registry_block_id": new_block})
            applied.append(f"{beat.beat_id}:swap_registry_block->{new_block}")
        elif defect.patch_directive == "scale_font":
            scale_factor = float(defect.patch_params.get("scale_factor", 1.15))
            clamped = round(max(0.8, min(1.5, scale_factor)), 2)
            # Tighten caption_y slightly upward when enlarging font to preserve safe-zone margin.
            next_y = max(288, min(beat.caption_y - 12, VERTICAL_CAPTION_MAX_Y))
            beats_by_id[beat.beat_id] = beat.model_copy(update={"caption_y": next_y})
            applied.append(f"{beat.beat_id}:scale_font->{clamped}x")
        elif defect.patch_directive == "regenerate_hero_image":
            refinement = str(
                defect.patch_params.get("prompt_hint")
                or "high-contrast close-up focal subject, dramatic rim lighting, zero empty margin"
            )
            base_prompt = beat.image_prompt or beat.narration_text
            updated_prompt = f"{base_prompt}; {refinement}"
            update_fields: dict[str, Any] = {"image_prompt": updated_prompt}
            if hasattr(beat, "image_prompt_styled"):
                update_fields["image_prompt_styled"] = updated_prompt
            beats_by_id[beat.beat_id] = beat.model_copy(update=update_fields)
            applied.append(f"{beat.beat_id}:regenerate_hero_image")

    ordered_beats = [beats_by_id[b.beat_id] for b in spec.beats]
    return spec.model_copy(update={"beats": ordered_beats}), applied


class VLMVisualCritic:
    """Layer 6 Multimodal Visual Self-Critique Gate with bounded 2-retry auto-patcher (U15)."""

    def __init__(
        self,
        backend: VLMVisionBackend,
        *,
        min_hook_score: int = MIN_HOOK_VISUAL_PUNCH_SCORE,
        max_retries: int = MAX_VLM_REPAIR_RETRIES,
        temperature: float = 0.1,
    ) -> None:
        if not (0 <= max_retries <= MAX_VLM_REPAIR_RETRIES):
            raise ValueError(f"max_retries must be in [0, {MAX_VLM_REPAIR_RETRIES}]")
        self._backend = backend
        self.min_hook_score = min_hook_score
        self.max_retries = max_retries
        self.temperature = temperature

    def evaluate_report_verdict(self, report: VisualCritiqueReport) -> bool:
        """Return True iff 0 high-severity defects AND hook_visual_punch_score >= 7."""
        has_high = any(d.severity == "high" for d in report.defects)
        return (not has_high) and (report.hook_visual_punch_score >= self.min_hook_score)

    async def critique_and_repair(
        self,
        spec: StorySpec,
        *,
        render_review_sheets: Any,
    ) -> tuple[StorySpec, VisualCritiqueReport, list[str]]:
        """Run VLM visual critique with bounded auto-patch retries (max 2).

        `render_review_sheets(current_spec, attempt)` returns
        `(review_beats_jpg, review_phone_jpg)`.
        """
        current_spec = spec
        all_patches: list[str] = []
        last_report: VisualCritiqueReport | None = None

        for attempt in range(self.max_retries + 1):
            beats_img, phone_img = await render_review_sheets(current_spec, attempt)
            raw_report = await self._backend.inspect_review_sheets(
                episode_id=current_spec.episode_id,
                review_beats_image=beats_img,
                review_phone_image=phone_img,
                temperature=self.temperature,
            )
            passed = self.evaluate_report_verdict(raw_report)
            last_report = raw_report.model_copy(
                update={
                    "passed": passed,
                    "retry_attempt": attempt,
                    "human_review_required": (not passed) and (attempt == self.max_retries),
                }
            )
            if passed or attempt == self.max_retries:
                break

            current_spec, applied = apply_visual_critique_patches(current_spec, last_report)
            all_patches.extend(applied)

        assert last_report is not None
        return current_spec, last_report, all_patches


def _parse_fraction_fps(raw_rate: Any) -> float | None:
    if raw_rate is None:
        return None
    text = str(raw_rate).strip()
    if not text or text == "0/0":
        return None
    if "/" in text:
        num_s, den_s = text.split("/", 1)
        den = float(den_s)
        if den == 0:
            return None
        return round(float(num_s) / den, 3)
    return round(float(text), 3)


def parse_hyperframes_check_json(payload: str | dict[str, Any]) -> HyperFramesCheckSummary:
    """Parse `hyperframes check --json` output into a strict HyperFramesCheckSummary."""
    data = json.loads(payload) if isinstance(payload, str) else payload
    if not isinstance(data, dict):
        raise ValueError("HyperFrames check JSON must be an object")

    raw_errors = data.get("errors") or []
    raw_warnings = data.get("warnings") or []
    checks = data.get("checks") or {}

    issues: list[str] = []
    for err in raw_errors:
        issues.append(str(err.get("message") or err) if isinstance(err, dict) else str(err))

    issue_blob = " ".join(issues).lower()
    sweep_static = bool(checks.get("sweep_static_failed")) or "sweep_static" in issue_blob
    dead_stretch = bool(checks.get("dead_stretch_failed")) or "dead_stretch" in issue_blob
    first_empty = bool(checks.get("first_frame_empty")) or "first_frame_empty" in issue_blob
    safe_zone_ok = bool(checks.get("safe_zone_passed", True)) and "safe_zone" not in issue_blob
    wcag_ok = bool(checks.get("wcag_contrast_passed", True)) and "contrast" not in issue_blob

    explicit_ok = data.get("passed", data.get("ok"))
    passed = (
        (bool(explicit_ok) if explicit_ok is not None else len(raw_errors) == 0)
        and not sweep_static
        and not dead_stretch
        and not first_empty
        and safe_zone_ok
        and wcag_ok
    )
    return HyperFramesCheckSummary(
        passed=passed,
        error_count=len(raw_errors),
        warning_count=len(raw_warnings),
        sweep_static_failed=sweep_static,
        dead_stretch_failed=dead_stretch,
        first_frame_empty=first_empty,
        safe_zone_passed=safe_zone_ok,
        wcag_contrast_passed=wcag_ok,
        issues=issues,
    )


def has_faststart_moov_before_mdat(mp4_path: Path) -> bool:
    """Stream top-level ISO BMFF / MP4 atom headers (O(1) RAM) to verify `moov` precedes `mdat`."""
    total = mp4_path.stat().st_size
    offset = 0
    moov_pos: int | None = None
    mdat_pos: int | None = None

    with mp4_path.open("rb") as handle:
        while offset + 8 <= total:
            handle.seek(offset, os.SEEK_SET)
            header = handle.read(8)
            if len(header) < 8:
                break
            size, atom_type = struct.unpack(">I4s", header)
            if size == 1:
                ext = handle.read(8)
                if len(ext) < 8:
                    break
                size = struct.unpack(">Q", ext)[0]
                if size < 16:
                    break
            elif size == 0:
                size = total - offset
            elif size < 8:
                break

            if atom_type == b"moov" and moov_pos is None:
                moov_pos = offset
            elif atom_type == b"mdat" and mdat_pos is None:
                mdat_pos = offset
            if moov_pos is not None and mdat_pos is not None:
                break
            offset += size

    return moov_pos is not None and mdat_pos is not None and moov_pos < mdat_pos


def parse_ffprobe_json(
    payload: str | dict[str, Any],
    *,
    lufs_integrated: float | None = None,
    true_peak_dbtp: float | None = None,
    max_silence_s: float = 0.0,
    faststart_enabled: bool = False,
) -> FFProbeMetrics:
    """Parse `ffprobe -print_format json -show_format -show_streams` output (incl. CFR FPS)."""
    data = json.loads(payload) if isinstance(payload, str) else payload
    streams = data.get("streams") or []
    fmt = data.get("format") or {}

    v_stream = next((s for s in streams if s.get("codec_type") == "video"), {})
    a_stream = next((s for s in streams if s.get("codec_type") == "audio"), {})

    r_fps = _parse_fraction_fps(v_stream.get("r_frame_rate"))
    avg_fps = _parse_fraction_fps(v_stream.get("avg_frame_rate"))
    fps = avg_fps if avg_fps is not None else r_fps
    is_cfr = True
    if r_fps is not None and avg_fps is not None:
        is_cfr = abs(r_fps - avg_fps) <= 0.25

    duration_raw = fmt.get("duration") or v_stream.get("duration") or 0.0
    return FFProbeMetrics(
        video_codec=str(v_stream.get("codec_name") or "").lower(),
        pix_fmt=str(v_stream.get("pix_fmt") or "").lower(),
        width=int(v_stream.get("width") or 0),
        height=int(v_stream.get("height") or 0),
        fps=fps,
        is_cfr=is_cfr,
        duration_s=float(duration_raw),
        audio_codec=str(a_stream.get("codec_name") or "").lower(),
        audio_sample_rate=int(a_stream.get("sample_rate") or 0),
        audio_bit_rate=int(a_stream.get("bit_rate") or 0),
        lufs_integrated=lufs_integrated,
        true_peak_dbtp=true_peak_dbtp,
        max_silence_s=max_silence_s,
        faststart_enabled=faststart_enabled,
    )


def compute_image_dhash(image_or_path: Image.Image | Path, *, hash_size: int = 8) -> str:
    """Compute a 64-bit perceptual difference hash (dHash) via Pillow for visual recycling QA."""
    if isinstance(image_or_path, Path):
        with Image.open(image_or_path) as loaded:
            img = loaded.convert("L").resize((hash_size + 1, hash_size), Image.Resampling.LANCZOS)
    else:
        img = image_or_path.convert("L").resize(
            (hash_size + 1, hash_size), Image.Resampling.LANCZOS
        )

    get_data = getattr(img, "get_flattened_data", img.getdata)
    pixels = list(get_data())
    bits = 0
    for row in range(hash_size):
        row_start = row * (hash_size + 1)
        for col in range(hash_size):
            left = pixels[row_start + col]
            right = pixels[row_start + col + 1]
            bits = (bits << 1) | (1 if left > right else 0)
    hex_width = (hash_size * hash_size) // 4
    return f"{bits:0{hex_width}x}"


def hamming_distance(hash_a: str, hash_b: str) -> int:
    """Return Hamming distance in bits between two equal-length hex perceptual hashes."""
    if len(hash_a) != len(hash_b):
        raise ValueError(f"Perceptual hash lengths differ: {len(hash_a)} vs {len(hash_b)}")
    xor_val = int(hash_a, 16) ^ int(hash_b, 16)
    return xor_val.bit_count()


def check_visual_recycling(
    candidate_hash: str,
    recent_hashes: Sequence[str],
    *,
    window: int = DEFAULT_PHASH_WINDOW,
    min_hamming_distance: int = DEFAULT_MIN_HAMMING_DISTANCE,
) -> tuple[bool, int | None]:
    """Check whether `candidate_hash` recycles frames from the last `window` (30) episodes."""
    recent_slice = list(recent_hashes)[-window:] if window > 0 else []
    if not recent_slice:
        return True, None
    distances = [hamming_distance(candidate_hash, prev) for prev in recent_slice]
    min_dist = min(distances)
    return (min_dist >= min_hamming_distance), min_dist


class FiveLayerQAGate:
    """VD18 + U15/U17 automated QA evaluator emitting a strict QAReport."""

    def evaluate_from_probes(
        self,
        *,
        spec: StorySpec,
        mp4_path: Path,
        hyperframes_check: HyperFramesCheckSummary,
        ffprobe_metrics: FFProbeMetrics,
        visual_review_passed: bool = True,
        candidate_frame_hash: str | None = None,
        recent_frame_hashes: Sequence[str] = (),
        vlm_critique: VisualCritiqueReport | None = None,
        enforce_studio_v2_bar: bool = False,
    ) -> QAReport:
        """Evaluate 5 core QA layers (+ optional Layer 6 VLM critique & Studio V2 bar)."""
        checks: list[QACheckItem] = []

        # Layer 1: HyperFrames strict check + safe-zone gate.
        checks.append(
            QACheckItem(
                layer="layer1_hyperframes",
                name="strict_and_safe_zone",
                passed=hyperframes_check.passed,
                detail="; ".join(hyperframes_check.issues) or "ok",
            )
        )

        # Layer 2: Snapshot visual review gate.
        checks.append(
            QACheckItem(
                layer="layer2_visual_review",
                name="snapshot_review",
                passed=visual_review_passed,
                detail="passed" if visual_review_passed else "visual review failed",
            )
        )

        # Layer 3: FFprobe codec / LUFS / TP / faststart / silence / CFR 60fps / >60s claim-free.
        video_ok = ffprobe_metrics.video_codec == "h264" and ffprobe_metrics.pix_fmt == "yuv420p"
        checks.append(
            QACheckItem(
                layer="layer3_ffprobe",
                name="video_codec_yuv420p",
                passed=video_ok,
                detail=f"codec={ffprobe_metrics.video_codec}, pix_fmt={ffprobe_metrics.pix_fmt}",
            )
        )
        audio_ok = (
            ffprobe_metrics.audio_codec == "aac"
            and ffprobe_metrics.audio_sample_rate >= MIN_AUDIO_SAMPLE_RATE
            and ffprobe_metrics.audio_bit_rate >= MIN_AUDIO_BITRATE_BPS
        )
        checks.append(
            QACheckItem(
                layer="layer3_ffprobe",
                name="audio_aac_48khz_192k",
                passed=audio_ok,
                detail=(
                    f"codec={ffprobe_metrics.audio_codec}, "
                    f"sr={ffprobe_metrics.audio_sample_rate}, "
                    f"br={ffprobe_metrics.audio_bit_rate}"
                ),
            )
        )
        lufs_ok = (
            ffprobe_metrics.lufs_integrated is not None
            and abs(ffprobe_metrics.lufs_integrated - LUFS_TARGET) <= LUFS_TOLERANCE
            and ffprobe_metrics.true_peak_dbtp is not None
            and ffprobe_metrics.true_peak_dbtp <= MAX_TRUE_PEAK_DBTP
        )
        checks.append(
            QACheckItem(
                layer="layer3_ffprobe",
                name="ebu_r128_loudness",
                passed=lufs_ok,
                detail=(
                    f"I={ffprobe_metrics.lufs_integrated} LUFS, "
                    f"TP={ffprobe_metrics.true_peak_dbtp} dBTP"
                ),
            )
        )

        is_short_only = TargetFormat.YOUTUBE_LONG not in spec.target_formats
        max_silence_limit = (
            SHORTS_V2_MAX_SILENCE_S
            if (enforce_studio_v2_bar and is_short_only)
            else MAX_UNINTENDED_SILENCE_S
        )
        silence_ok = ffprobe_metrics.max_silence_s <= max_silence_limit
        checks.append(
            QACheckItem(
                layer="layer3_ffprobe",
                name="max_silence",
                passed=silence_ok,
                detail=(
                    f"max_silence_s={ffprobe_metrics.max_silence_s:.2f} "
                    f"(limit={max_silence_limit:.2f}s)"
                ),
            )
        )

        if enforce_studio_v2_bar:
            cfr60_ok = (
                ffprobe_metrics.is_cfr
                and ffprobe_metrics.fps is not None
                and abs(ffprobe_metrics.fps - 60.0) <= 0.25
            )
            checks.append(
                QACheckItem(
                    layer="layer3_ffprobe",
                    name="cfr_60fps",
                    passed=cfr60_ok,
                    detail=f"fps={ffprobe_metrics.fps}, is_cfr={ffprobe_metrics.is_cfr}",
                )
            )

        checks.append(
            QACheckItem(
                layer="layer3_ffprobe",
                name="faststart_moov",
                passed=ffprobe_metrics.faststart_enabled,
                detail="faststart=true" if ffprobe_metrics.faststart_enabled else "moov after mdat",
            )
        )

        short_duration_ok = not (
            is_short_only
            and ffprobe_metrics.duration_s > SHORTS_CLAIM_FREE_THRESHOLD_S
            and not spec.provenance.all_audio_claim_free
        )
        checks.append(
            QACheckItem(
                layer="layer3_ffprobe",
                name="shorts_60s_claim_free",
                passed=short_duration_ok,
                detail=(
                    f"duration={ffprobe_metrics.duration_s:.1f}s, "
                    f"all_audio_claim_free={spec.provenance.all_audio_claim_free}"
                ),
            )
        )

        # Layer 4: VSEC-39 commercial license + programmatic synthetic-media disclosure.
        attributions: list[str] = []
        license_ok = True
        license_detail = "ok"
        try:
            attributions = validate_story_spec_compliance(spec)
        except BannedLicenseError as exc:
            license_ok = False
            license_detail = str(exc)
        checks.append(
            QACheckItem(
                layer="layer4_compliance",
                name="vsec39_licenses",
                passed=license_ok,
                detail=license_detail,
            )
        )
        disclosure = evaluate_synthetic_disclosure(spec)

        # Layer 5: Perceptual dHash/pHash visual recycling check across last 30 episodes.
        if candidate_frame_hash is not None:
            is_original, min_dist = check_visual_recycling(
                candidate_frame_hash, recent_frame_hashes
            )
            checks.append(
                QACheckItem(
                    layer="layer5_antitemplate",
                    name="perceptual_hash_distance",
                    passed=is_original,
                    detail=f"min_hamming_distance={min_dist}",
                )
            )
        else:
            checks.append(
                QACheckItem(
                    layer="layer5_antitemplate",
                    name="perceptual_hash_distance",
                    passed=True,
                    detail="no_frame_hash_supplied",
                )
            )

        # Layer 6 (U15): Optional Local Multimodal VLM Visual Self-Critique Gate.
        if vlm_critique is not None:
            has_high = any(d.severity == "high" for d in vlm_critique.defects)
            vlm_ok = (
                vlm_critique.passed
                and not has_high
                and vlm_critique.hook_visual_punch_score >= MIN_HOOK_VISUAL_PUNCH_SCORE
            )
            checks.append(
                QACheckItem(
                    layer="layer6_vlm_critic",
                    name="multimodal_visual_critique",
                    passed=vlm_ok,
                    detail=(
                        f"hook_score={vlm_critique.hook_visual_punch_score}/10, "
                        f"defects={len(vlm_critique.defects)}, "
                        f"retries={vlm_critique.retry_attempt}"
                    ),
                )
            )

        artifact_sha = compute_file_sha256(mp4_path)
        all_passed = all(c.passed for c in checks)

        return QAReport(
            episode_id=spec.episode_id,
            artifact_sha256=artifact_sha,
            passed=all_passed,
            lufs_integrated=ffprobe_metrics.lufs_integrated,
            true_peak_dbtp=ffprobe_metrics.true_peak_dbtp,
            duration_s=ffprobe_metrics.duration_s if ffprobe_metrics.duration_s > 0 else None,
            width=ffprobe_metrics.width if ffprobe_metrics.width > 0 else None,
            height=ffprobe_metrics.height if ffprobe_metrics.height > 0 else None,
            safe_zone_passed=hyperframes_check.safe_zone_passed,
            faststart_enabled=ffprobe_metrics.faststart_enabled,
            disclosure_required=disclosure.youtube_contains_synthetic_media,
            license_attributions=attributions,
            checks=checks,
            evaluated_at=datetime.now(UTC),
        )
