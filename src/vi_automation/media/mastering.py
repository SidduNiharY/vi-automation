"""Two-pass EBU R128 mastering, U17 60fps CFR hardware post-pass & FFmpeg track compositing."""

from __future__ import annotations

import asyncio
import json
import re
from collections.abc import Sequence
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from vi_automation.media.archify_runner import SubprocessExecutor

TARGET_LUFS = -14.0
TARGET_TRUE_PEAK_DBTP = -1.0
TARGET_LRA = 11.0
MIN_AUDIO_BITRATE_KBPS = 192
AUDIO_SAMPLE_RATE_HZ = 48000

HardwareVideoEncoder = Literal["h264_nvenc", "h264_videotoolbox", "libx264"]
ProxyOrientation = Literal["vertical", "horizontal"]
ShotDetectBackend = Literal["ffmpeg_scdet", "pyscenedetect"]

_LOUDNORM_JSON_RE = re.compile(r"\{[^{}]*\"input_i\"[^{}]*\}", re.DOTALL)
_SCDET_LINE_RE = re.compile(
    r"lavfi\.scd\.score:\s*(?P<score>[0-9.]+).*?lavfi\.scd\.time:\s*(?P<time>[0-9.]+)"
)


class MetadataStripForbiddenError(ValueError):
    """Raised if an FFmpeg command attempts to strip C2PA/IPTC metadata (VD17)."""


class ShotBoundary(BaseModel):
    """Detected B-roll shot cut returned by FFmpeg `scdet` or PySceneDetect."""

    model_config = ConfigDict(extra="forbid")

    frame: int = Field(ge=0)
    timestamp_s: float = Field(ge=0.0)
    score: float = Field(ge=0.0)


class LoudnormMeasurements(BaseModel):
    """Pass-1 EBU R128 loudness statistics emitted by FFmpeg `loudnorm=print_format=json`."""

    model_config = ConfigDict(extra="ignore")

    input_i: float
    input_tp: float
    input_lra: float
    input_thresh: float
    target_offset: float = 0.0


class MasteringResult(BaseModel):
    """Structured result of running two-pass EBU R128 audio mastering."""

    model_config = ConfigDict(extra="forbid")

    output_mp4: str
    pass1_measurements: LoudnormMeasurements
    pass1_argv: list[str] = Field(default_factory=list)
    pass2_argv: list[str] = Field(default_factory=list)
    metadata_preserved: bool = True
    faststart_enabled: bool = True


class OverlayTrackSegment(BaseModel):
    """Single pre-rendered clip (Archify/Manim/B-roll) composited natively in FFmpeg (U17)."""

    model_config = ConfigDict(extra="forbid")

    clip_path: str = Field(min_length=1)
    start_s: float = Field(ge=0.0)
    end_s: float = Field(gt=0.0)
    x_px: int = Field(default=0, ge=0)
    y_px: int = Field(default=0, ge=0)
    width_px: int | None = Field(default=None, gt=0)
    height_px: int | None = Field(default=None, gt=0)
    use_xfade: bool = False
    xfade_duration_s: float = Field(default=0.25, ge=0.05, le=1.5)


class _AsyncExecExecutor:
    async def run(self, argv: list[str], *, cwd: Path | None = None) -> tuple[int, str, str]:
        proc = await asyncio.create_subprocess_exec(
            *argv,
            cwd=str(cwd) if cwd else None,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout_b, stderr_b = await proc.communicate()
        return (
            proc.returncode if proc.returncode is not None else 1,
            stdout_b.decode("utf-8", errors="replace"),
            stderr_b.decode("utf-8", errors="replace"),
        )


def _reject_leading_dash(path: Path | str, label: str) -> str:
    text = str(path)
    if text.startswith("-"):
        raise ValueError(f"{label} passed to FFmpeg cannot start with '-': {text!r}")
    return text


def assert_metadata_preserved(argv: Sequence[str]) -> None:
    """VD17 guard: forbid stripping container/C2PA/IPTC metadata in any FFmpeg invocation."""
    args = list(argv)
    for idx, flag in enumerate(args):
        if flag == "-map_metadata" and idx + 1 < len(args) and args[idx + 1].strip() == "-1":
            raise MetadataStripForbiddenError(
                "VD17 violation: FFmpeg metadata stripping is forbidden; "
                "C2PA/IPTC provenance metadata must be preserved."
            )


def parse_loudnorm_json(ffmpeg_stderr: str) -> LoudnormMeasurements:
    """Extract and validate Pass-1 loudnorm JSON metrics from FFmpeg stderr."""
    matches = _LOUDNORM_JSON_RE.findall(ffmpeg_stderr)
    if not matches:
        raise ValueError("FFmpeg Pass-1 output did not contain loudnorm JSON measurements")
    payload = json.loads(matches[-1])
    return LoudnormMeasurements(
        input_i=float(payload["input_i"]),
        input_tp=float(payload["input_tp"]),
        input_lra=float(payload["input_lra"]),
        input_thresh=float(payload["input_thresh"]),
        target_offset=float(payload.get("target_offset", 0.0)),
    )


def build_ducking_filter(
    *,
    threshold_db: float = -28.0,
    ratio: float = 6.0,
    attack_ms: float = 15.0,
    release_ms: float = 220.0,
    bgm_gain_db: float = -14.0,
) -> str:
    """Build FFmpeg `sidechaincompress` filter graph ducking BGM under primary voiceover."""
    threshold_linear = round(10 ** (threshold_db / 20.0), 6)
    return (
        f"[1:a]volume={bgm_gain_db}dB[bgm_lvl];"
        f"[0:a]asplit=2[vo_sc][vo_mix];"
        f"[bgm_lvl][vo_sc]sidechaincompress=threshold={threshold_linear}:ratio={ratio}:"
        f"attack={attack_ms}:release={release_ms}[bgm_ducked];"
        f"[vo_mix][bgm_ducked]amix=inputs=2:duration=first:dropout_transition=2[aout]"
    )


def build_cfr60_hardware_postpass_command(
    input_mp4: Path,
    output_mp4: Path,
    *,
    ffmpeg_bin: str = "ffmpeg",
    encoder: HardwareVideoEncoder = "h264_nvenc",
    fps: int = 60,
    lut3d_cube_path: Path | None = None,
    grain_strength: int = 4,
    vignette_angle: float = 0.35,
    video_bitrate_mbps: int = 10,
    crf: int = 18,
) -> list[str]:
    """U17: Build matched 60fps CFR hardware post-pass with lut3d, subtle grain & vignette.

    Strips expensive full-frame CSS/SVG filters out of headless Chromium and applies grading +
    film grain + vignette in one GPU-accelerated FFmpeg pass (`h264_nvenc`, `h264_videotoolbox`,
    or `libx264`), preserving C2PA/IPTC metadata and `+faststart`.
    """
    in_str = _reject_leading_dash(input_mp4, "input_mp4")
    out_str = _reject_leading_dash(output_mp4, "output_mp4")
    if fps < 24 or fps > 60:
        raise ValueError(f"Unsupported target fps: {fps}")
    if not (8 <= video_bitrate_mbps <= 16):
        raise ValueError(f"video_bitrate_mbps ({video_bitrate_mbps}) must be in [8, 16] Mbps")

    vf_parts: list[str] = [f"fps={fps}"]
    if lut3d_cube_path is not None:
        lut_str = _reject_leading_dash(lut3d_cube_path, "lut3d_cube_path")
        escaped_lut = lut_str.replace(":", "\\:")
        vf_parts.append(f"lut3d=file='{escaped_lut}'")
    if grain_strength > 0:
        vf_parts.append(f"noise=alls={grain_strength}:allf=t+u")
    if vignette_angle > 0.0:
        vf_parts.append(f"vignette=angle={vignette_angle:.3f}")
    vf_parts.append("format=yuv420p")

    argv = [
        ffmpeg_bin,
        "-hide_banner",
        "-y",
        "-i",
        in_str,
        "-vf",
        ",".join(vf_parts),
        "-fps_mode",
        "cfr",
        "-r",
        str(fps),
        "-c:v",
        encoder,
    ]

    if encoder == "h264_nvenc":
        argv.extend(
            [
                "-preset",
                "p5",
                "-rc",
                "vbr",
                "-cq",
                str(crf),
                "-b:v",
                f"{video_bitrate_mbps}M",
                "-maxrate",
                f"{min(16, video_bitrate_mbps + 2)}M",
                "-bufsize",
                f"{video_bitrate_mbps * 2}M",
            ]
        )
    elif encoder == "h264_videotoolbox":
        argv.extend(
            [
                "-allow_sw",
                "1",
                "-b:v",
                f"{video_bitrate_mbps}M",
                "-maxrate",
                f"{min(16, video_bitrate_mbps + 2)}M",
            ]
        )
    else:
        argv.extend(["-preset", "medium", "-crf", str(crf)])

    argv.extend(
        [
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "copy",
            "-map_metadata",
            "0",
            "-movflags",
            "+faststart",
            out_str,
        ]
    )
    assert_metadata_preserved(argv)
    return argv


def build_ffmpeg_track_composite_command(
    base_video: Path,
    segments: Sequence[OverlayTrackSegment],
    output_mp4: Path,
    *,
    ffmpeg_bin: str = "ffmpeg",
    encoder: HardwareVideoEncoder = "libx264",
    fps: int = 60,
    crf: int = 18,
    video_bitrate_mbps: int = 10,
) -> list[str]:
    """U17: Composite pre-rendered Archify/Manim/B-roll clips natively in FFmpeg (zero Chrome seek).

    Replaces headless Chromium `<video>` frame seeking with exact FFmpeg `overlay`
    (`enable=between`) filtergraphs at locked CFR 60fps while preserving C2PA and `+faststart`.
    """
    base_str = _reject_leading_dash(base_video, "base_video")
    out_str = _reject_leading_dash(output_mp4, "output_mp4")
    if not segments:
        raise ValueError("build_ffmpeg_track_composite_command requires >= 1 OverlayTrackSegment")

    argv = [ffmpeg_bin, "-hide_banner", "-y", "-i", base_str]
    filter_lines: list[str] = [f"[0:v]fps={fps},setpts=PTS-STARTPTS[base0]"]
    current_label = "base0"

    for idx, seg in enumerate(segments, start=1):
        clip_str = _reject_leading_dash(seg.clip_path, f"segment[{idx}].clip_path")
        argv.extend(["-i", clip_str])

        prep_filters = [f"fps={fps}", f"setpts=PTS-STARTPTS+{seg.start_s:.4f}/TB"]
        if seg.width_px and seg.height_px:
            prep_filters.append(f"scale={seg.width_px}:{seg.height_px}:flags=lanczos")
        clip_label = f"clip{idx}"
        next_label = f"comp{idx}"
        filter_lines.append(f"[{idx}:v]{','.join(prep_filters)}[{clip_label}]")
        filter_lines.append(
            f"[{current_label}][{clip_label}]overlay=x={seg.x_px}:y={seg.y_px}:"
            f"enable='between(t,{seg.start_s:.4f},{seg.end_s:.4f})':eof_action=pass[{next_label}]"
        )
        current_label = next_label

    filter_lines.append(f"[{current_label}]format=yuv420p[vout]")

    argv.extend(
        [
            "-filter_complex",
            ";".join(filter_lines),
            "-map",
            "[vout]",
            "-map",
            "0:a?",
            "-fps_mode",
            "cfr",
            "-r",
            str(fps),
            "-c:v",
            encoder,
        ]
    )
    if encoder == "h264_nvenc":
        argv.extend(["-preset", "p5", "-cq", str(crf), "-b:v", f"{video_bitrate_mbps}M"])
    elif encoder == "h264_videotoolbox":
        argv.extend(["-allow_sw", "1", "-b:v", f"{video_bitrate_mbps}M"])
    else:
        argv.extend(["-preset", "medium", "-crf", str(crf)])

    argv.extend(
        [
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "copy",
            "-map_metadata",
            "0",
            "-movflags",
            "+faststart",
            out_str,
        ]
    )
    assert_metadata_preserved(argv)
    return argv


def build_loudnorm_pass1_command(
    input_media: Path,
    *,
    ffmpeg_bin: str = "ffmpeg",
    target_i: float = TARGET_LUFS,
    target_tp: float = TARGET_TRUE_PEAK_DBTP,
    target_lra: float = TARGET_LRA,
) -> list[str]:
    """Build Pass-1 EBU R128 analysis argv (no output file written)."""
    in_str = _reject_leading_dash(input_media, "input_media")
    argv = [
        ffmpeg_bin,
        "-hide_banner",
        "-y",
        "-i",
        in_str,
        "-af",
        f"loudnorm=I={target_i}:TP={target_tp}:LRA={target_lra}:print_format=json",
        "-f",
        "null",
        "-",
    ]
    assert_metadata_preserved(argv)
    return argv


def build_loudnorm_pass2_command(
    input_media: Path,
    output_mp4: Path,
    measurements: LoudnormMeasurements,
    *,
    ffmpeg_bin: str = "ffmpeg",
    target_i: float = TARGET_LUFS,
    target_tp: float = TARGET_TRUE_PEAK_DBTP,
    target_lra: float = TARGET_LRA,
    audio_bitrate_kbps: int = MIN_AUDIO_BITRATE_KBPS,
    bgm_wav: Path | None = None,
) -> list[str]:
    """Build Pass-2 mastering argv: -c:v copy, linear loudnorm, AAC 48kHz >=192k, +faststart."""
    if audio_bitrate_kbps < MIN_AUDIO_BITRATE_KBPS:
        raise ValueError(
            f"Audio bitrate {audio_bitrate_kbps} kbps is below required minimum "
            f"{MIN_AUDIO_BITRATE_KBPS} kbps"
        )
    in_str = _reject_leading_dash(input_media, "input_media")
    out_str = _reject_leading_dash(output_mp4, "output_mp4")

    loudnorm_filter = (
        f"loudnorm=I={target_i}:TP={target_tp}:LRA={target_lra}:"
        f"measured_I={measurements.input_i}:"
        f"measured_TP={measurements.input_tp}:"
        f"measured_LRA={measurements.input_lra}:"
        f"measured_thresh={measurements.input_thresh}:"
        f"offset={measurements.target_offset}:linear=true"
    )

    argv = [ffmpeg_bin, "-hide_banner", "-y", "-i", in_str]
    if bgm_wav is not None:
        bgm_str = _reject_leading_dash(bgm_wav, "bgm_wav")
        duck = build_ducking_filter()
        argv.extend(
            [
                "-i",
                bgm_str,
                "-filter_complex",
                f"{duck};[aout]{loudnorm_filter}[amastered]",
                "-map",
                "0:v:0",
                "-map",
                "[amastered]",
            ]
        )
    else:
        argv.extend(["-af", loudnorm_filter])

    argv.extend(
        [
            "-c:v",
            "copy",
            "-c:a",
            "aac",
            "-ar",
            str(AUDIO_SAMPLE_RATE_HZ),
            "-ac",
            "2",
            "-b:a",
            f"{audio_bitrate_kbps}k",
            "-map_metadata",
            "0",
            "-movflags",
            "+faststart",
            out_str,
        ]
    )
    assert_metadata_preserved(argv)
    return argv


def build_review_proxy_720p_command(
    input_mp4: Path,
    output_mp4: Path,
    *,
    orientation: ProxyOrientation = "vertical",
    ffmpeg_bin: str = "ffmpeg",
    fps: int = 30,
    crf: int = 26,
    audio_bitrate_kbps: int = 128,
) -> list[str]:
    """U20/U21: Build lightweight 720p review proxy (`720x1280` or `1280x720`, 30fps, CRF 26).

    Optimized for low-bandwidth HTTP 206 streaming over private Tailscale while preserving
    `+faststart` moov placement and C2PA/IPTC container metadata.
    """
    in_str = _reject_leading_dash(input_mp4, "input_mp4")
    out_str = _reject_leading_dash(output_mp4, "output_mp4")
    if orientation == "vertical":
        width, height = 720, 1280
    elif orientation == "horizontal":
        width, height = 1280, 720
    else:
        raise ValueError(f"Unsupported review proxy orientation: {orientation!r}")

    if not (15 <= fps <= 60):
        raise ValueError(f"Review proxy fps ({fps}) must be in [15, 60]")
    if not (18 <= crf <= 35):
        raise ValueError(f"Review proxy crf ({crf}) must be in [18, 35]")
    if not (64 <= audio_bitrate_kbps <= 256):
        raise ValueError(
            f"Review proxy audio_bitrate_kbps ({audio_bitrate_kbps}) must be in [64, 256]"
        )

    vf = (
        f"scale={width}:{height}:force_original_aspect_ratio=decrease,"
        f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:black,"
        f"fps={fps},format=yuv420p"
    )
    argv = [
        ffmpeg_bin,
        "-hide_banner",
        "-y",
        "-i",
        in_str,
        "-vf",
        vf,
        "-fps_mode",
        "cfr",
        "-r",
        str(fps),
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        str(crf),
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-ar",
        str(AUDIO_SAMPLE_RATE_HZ),
        "-ac",
        "2",
        "-b:a",
        f"{audio_bitrate_kbps}k",
        "-map_metadata",
        "0",
        "-movflags",
        "+faststart",
        out_str,
    ]
    assert_metadata_preserved(argv)
    return argv


def detect_shot_boundaries_command(
    input_media: Path,
    *,
    backend: ShotDetectBackend = "ffmpeg_scdet",
    threshold: float = 12.0,
    ffmpeg_bin: str = "ffmpeg",
    scenedetect_bin: str = "scenedetect",
    output_csv: Path | None = None,
) -> list[str]:
    """U18: Build PySceneDetect or FFmpeg `scdet` shot-boundary command for B-roll subclipping."""
    in_str = _reject_leading_dash(input_media, "input_media")
    if threshold <= 0.0:
        raise ValueError(f"Shot detection threshold must be positive, got {threshold}")

    if backend == "ffmpeg_scdet":
        argv = [
            ffmpeg_bin,
            "-hide_banner",
            "-i",
            in_str,
            "-vf",
            f"scdet=threshold={threshold:.2f}:sc_pass=0",
            "-an",
            "-f",
            "null",
            "-",
        ]
        assert_metadata_preserved(argv)
        return argv

    if backend == "pyscenedetect":
        argv = [
            scenedetect_bin,
            "-i",
            in_str,
            "detect-content",
            "--threshold",
            f"{threshold:.2f}",
            "list-scenes",
        ]
        if output_csv is not None:
            csv_str = _reject_leading_dash(output_csv, "output_csv")
            argv.extend(["-f", csv_str])
        return argv

    raise ValueError(f"Unsupported shot boundary detection backend: {backend!r}")


def parse_ffmpeg_scdet_output(ffmpeg_stderr: str, *, fps: float = 30.0) -> list[ShotBoundary]:
    """Parse FFmpeg `scdet` stderr lines into typed `ShotBoundary` cuts."""
    boundaries: list[ShotBoundary] = []
    for match in _SCDET_LINE_RE.finditer(ffmpeg_stderr):
        score = float(match.group("score"))
        ts = float(match.group("time"))
        boundaries.append(
            ShotBoundary(
                frame=max(0, round(ts * fps)),
                timestamp_s=round(ts, 4),
                score=round(score, 4),
            )
        )
    return boundaries


class AudioMasteringRunner:
    """Runs two-pass EBU R128 mastering via exec-form FFmpeg preserving C2PA/IPTC metadata."""

    def __init__(
        self,
        *,
        ffmpeg_bin: str = "ffmpeg",
        executor: SubprocessExecutor | None = None,
    ) -> None:
        self.ffmpeg_bin = ffmpeg_bin
        self._executor: SubprocessExecutor = executor or _AsyncExecExecutor()

    async def master_mp4(
        self,
        input_mp4: Path,
        output_mp4: Path,
        *,
        bgm_wav: Path | None = None,
        audio_bitrate_kbps: int = MIN_AUDIO_BITRATE_KBPS,
    ) -> MasteringResult:
        """Execute Pass-1 loudness measurement and Pass-2 linear -14 LUFS mastering."""
        output_mp4.parent.mkdir(parents=True, exist_ok=True)
        pass1_argv = build_loudnorm_pass1_command(input_mp4, ffmpeg_bin=self.ffmpeg_bin)
        code1, _out1, err1 = await self._executor.run(pass1_argv)
        if code1 != 0:
            raise RuntimeError(f"FFmpeg loudnorm pass 1 failed (exit {code1}): {err1.strip()}")

        measurements = parse_loudnorm_json(err1)
        pass2_argv = build_loudnorm_pass2_command(
            input_mp4,
            output_mp4,
            measurements,
            ffmpeg_bin=self.ffmpeg_bin,
            audio_bitrate_kbps=audio_bitrate_kbps,
            bgm_wav=bgm_wav,
        )
        code2, _out2, err2 = await self._executor.run(pass2_argv)
        if code2 != 0:
            raise RuntimeError(f"FFmpeg loudnorm pass 2 failed (exit {code2}): {err2.strip()}")

        return MasteringResult(
            output_mp4=str(output_mp4),
            pass1_measurements=measurements,
            pass1_argv=pass1_argv,
            pass2_argv=pass2_argv,
            metadata_preserved=True,
            faststart_enabled=True,
        )
