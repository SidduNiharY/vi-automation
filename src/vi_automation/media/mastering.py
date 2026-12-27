"""Two-pass EBU R128 loudness mastering, ducking, faststart, and C2PA metadata guard (VD17)."""

from __future__ import annotations

import asyncio
import json
import re
from collections.abc import Sequence
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from vi_automation.media.archify_runner import SubprocessExecutor

TARGET_LUFS = -14.0
TARGET_TRUE_PEAK_DBTP = -1.0
TARGET_LRA = 11.0
MIN_AUDIO_BITRATE_KBPS = 192
AUDIO_SAMPLE_RATE_HZ = 48000

_LOUDNORM_JSON_RE = re.compile(r"\{[^{}]*\"input_i\"[^{}]*\}", re.DOTALL)


class MetadataStripForbiddenError(ValueError):
    """Raised if an FFmpeg command attempts to strip C2PA/IPTC metadata (VD17)."""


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


def build_loudnorm_pass1_command(
    input_media: Path,
    *,
    ffmpeg_bin: str = "ffmpeg",
    target_i: float = TARGET_LUFS,
    target_tp: float = TARGET_TRUE_PEAK_DBTP,
    target_lra: float = TARGET_LRA,
) -> list[str]:
    """Build Pass-1 EBU R128 analysis argv (no output file written)."""
    if str(input_media).startswith("-"):
        raise ValueError(f"Input path cannot start with '-': {input_media!s}")
    argv = [
        ffmpeg_bin,
        "-hide_banner",
        "-y",
        "-i",
        str(input_media),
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
    if str(input_media).startswith("-") or str(output_mp4).startswith("-"):
        raise ValueError("Media paths passed to FFmpeg cannot start with '-'")

    loudnorm_filter = (
        f"loudnorm=I={target_i}:TP={target_tp}:LRA={target_lra}:"
        f"measured_I={measurements.input_i}:"
        f"measured_TP={measurements.input_tp}:"
        f"measured_LRA={measurements.input_lra}:"
        f"measured_thresh={measurements.input_thresh}:"
        f"offset={measurements.target_offset}:linear=true"
    )

    argv = [ffmpeg_bin, "-hide_banner", "-y", "-i", str(input_media)]
    if bgm_wav is not None:
        if str(bgm_wav).startswith("-"):
            raise ValueError("BGM path passed to FFmpeg cannot start with '-'")
        duck = build_ducking_filter()
        argv.extend(
            [
                "-i",
                str(bgm_wav),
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
            str(output_mp4),
        ]
    )
    assert_metadata_preserved(argv)
    return argv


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
