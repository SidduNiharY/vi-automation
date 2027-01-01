"""U36 Cinema Studio CC0 Foley + Musical Score Audio Bus Mixer (zero 110 Hz sine hum).

Reads `/opt/sfx-pack/manifest.json` (generated offline by `scripts/generate_cc0_sfx_pack.py`),
constructs a bounded-thread multi-bus FFmpeg `filter_complex` mixing:
1. Clean 48 kHz stereo `narration.wav` vocal lead,
2. Style-matched CC0 musical score loop (`score_zack_pulse`, `score_fern_mystery`,
   `score_kurzgesagt_wonder`, `score_thriller_tension`) ducked `-14 dB` under voice via
   `sidechaincompress` WITH automatic `0.40s` volume mute (`volume=0:enable='between(...)'`)
   immediately before every beat with `music_state == "silence_drop"`,
3. Action-synced tactile CC0 micro-SFX positioned at exact beat start milliseconds via `adelay`,
4. Final EBU R128 `loudnorm=I=-14:TP=-1.2:LRA=11` mastering into 48 kHz stereo `mixed_master.wav`.
"""

from __future__ import annotations

import json
import logging
import os
import shutil
import subprocess
import tempfile
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from vi_automation.media.mastering import assert_metadata_preserved

logger = logging.getLogger("vi_automation.media.foley_mixer")

DEFAULT_SFX_PACK_DIRS: tuple[Path, ...] = (
    Path("/opt/sfx-pack"),
    Path("data/sfx-pack"),
)
TARGET_SAMPLE_RATE_HZ = 48000
SILENCE_DROP_LEAD_SEC = 0.40
DEFAULT_CAUSAL_OFFSET_MS = 33

# "Light arrives before sound" (+1 frame @ 30fps) for impact/cutaway/reveal hits (§2.2 & §3.5)
CAUSAL_OFFSET_SFX_CUES: frozenset[str] = frozenset(
    {
        "impact_sub",
        "bass_drop",
        "reveal_chime",
        "ui_pop",
        "heartbeat_thud",
        "glitch_burst",
    }
)

STYLE_SCORE_TRACKS: dict[str, str] = {
    "zack_3d": "score_zack_pulse",
    "fern_mystery": "score_fern_mystery",
    "kurzgesagt_visual": "score_kurzgesagt_wonder",
    "cinematic_thriller": "score_thriller_tension",
    "auto_mix": "score_zack_pulse",
}

SFX_CUE_ALIASES: dict[str, str] = {
    "riser": "hook_riser",
    "hook_riser": "hook_riser",
    "whoosh": "whoosh_fast",
    "whoosh_fast": "whoosh_fast",
    "whoosh_soft": "whoosh_soft",
    "low_hit": "impact_sub",
    "impact": "impact_sub",
    "impact_sub": "impact_sub",
    "ui_pop": "ui_pop",
    "pop": "ui_pop",
    "ui_click": "ui_click",
    "click": "ui_click",
    "heartbeat": "heartbeat_thud",
    "heartbeat_thud": "heartbeat_thud",
    "tick": "tension_tick",
    "clock_tick": "tension_tick",
    "tension_tick": "tension_tick",
    "glitch": "glitch_burst",
    "glitch_burst": "glitch_burst",
    "chime": "reveal_chime",
    "reveal_chime": "reveal_chime",
    "swoosh": "swoosh_cut",
    "swoosh_cut": "swoosh_cut",
    "bass_drop": "bass_drop",
    "drop": "bass_drop",
}


class FoleyMixBeatEvent(BaseModel):
    """Single beat's audio timing & SFX/music directives for cinema mastering."""

    model_config = ConfigDict(extra="ignore")

    beat_id: str = Field(min_length=1)
    start_sec: float = Field(ge=0.0)
    duration_sec: float = Field(gt=0.0)
    sfx_cue: str | None = None
    music_state: str = Field(default="normal")


class CinemaMixResult(BaseModel):
    """Summary emitted after mixing `mixed_master.wav`."""

    model_config = ConfigDict(extra="forbid")

    output_wav: str
    score_track: str | None = None
    sfx_placed_count: int = 0
    causal_offset_ms: int = DEFAULT_CAUSAL_OFFSET_MS
    silence_drop_windows: list[tuple[float, float]] = Field(default_factory=list)
    ffmpeg_argv: list[str] = Field(default_factory=list)
    license_code: str = "CC0-1.0"


def resolve_sfx_pack_dir(explicit_dir: Path | None = None) -> Path | None:
    """Locate offline CC0 SFX pack directory containing `manifest.json`."""
    candidates: list[Path] = []
    if explicit_dir is not None:
        candidates.append(explicit_dir)
    env_dir = os.environ.get("VI_SFX_PACK_DIR", "").strip()
    if env_dir:
        candidates.append(Path(env_dir))
    candidates.extend(DEFAULT_SFX_PACK_DIRS)
    for folder in candidates:
        if (folder / "manifest.json").is_file():
            return folder
    return None


def load_sfx_pack_manifest(sfx_pack_dir: Path) -> dict[str, Path]:
    """Parse `manifest.json` (and scan WAV files) into a normalized `{stem: abs_path}` map."""
    index: dict[str, Path] = {}
    manifest_path = sfx_pack_dir / "manifest.json"
    if manifest_path.is_file():
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
        entries: list[Any] = []
        if isinstance(data, dict):
            for key in ("files", "assets", "sfx", "scores", "items"):
                val = data.get(key)
                if isinstance(val, list):
                    entries.extend(val)
                elif isinstance(val, dict):
                    for name, item in val.items():
                        if isinstance(item, dict):
                            entries.append({"id": name, **item})
                        elif isinstance(item, str):
                            entries.append({"id": name, "file": item})
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            rel = str(entry.get("file") or entry.get("path") or entry.get("filename") or "").strip()
            if not rel:
                continue
            resolved = (sfx_pack_dir / rel).resolve()
            if resolved.is_relative_to(sfx_pack_dir.resolve()) and resolved.is_file():
                stem = resolved.stem.lower()
                index[stem] = resolved
                entry_id = str(entry.get("id") or entry.get("name") or "").strip().lower()
                if entry_id:
                    index[entry_id] = resolved

    # Also index any directly present .wav files inside sfx_pack_dir (failsafe)
    for wav in sorted(sfx_pack_dir.glob("*.wav")):
        if wav.is_file():
            index.setdefault(wav.stem.lower(), wav.resolve())
    return index


def compute_silence_drop_windows(
    beats: Sequence[FoleyMixBeatEvent],
    *,
    drop_sec: float = SILENCE_DROP_LEAD_SEC,
) -> list[tuple[float, float]]:
    """Compute `[t0, t1]` windows where music mutes cleanly right before `silence_drop` beats."""
    windows: list[tuple[float, float]] = []
    for beat in beats:
        if beat.music_state.strip().lower() == "silence_drop":
            t1 = round(max(0.05, beat.start_sec), 3)
            t0 = round(max(0.0, t1 - drop_sec), 3)
            if t1 > t0:
                windows.append((t0, t1))
    return windows


def _reject_dash(path: Path) -> str:
    text = str(path)
    if text.startswith("-"):
        raise ValueError(f"FFmpeg path argument cannot start with '-': {text!r}")
    return text


def build_cinema_audio_mix_command(
    *,
    narration_wav: Path,
    output_wav: Path,
    beats: Sequence[FoleyMixBeatEvent],
    studio_style: str = "auto_mix",
    score_track_override: str | None = None,
    sfx_pack_dir: Path | None = None,
    ffmpeg_bin: str = "ffmpeg",
    score_gain_db: float = -16.0,
    sfx_gain_db: float = -10.0,
    duck_threshold_linear: float = 0.035,
    duck_ratio: float = 5.5,
    causal_offset_ms: int = DEFAULT_CAUSAL_OFFSET_MS,
) -> tuple[list[str], str | None, int, list[tuple[float, float]]]:
    """Build bounded-thread multi-bus FFmpeg command mixing voice + CC0 score + synced micro-SFX.

    Applies `+causal_offset_ms` (`+33 ms`, +1 frame at 30 fps) on impact/cutaway/reveal cues so
    visual motion arrives before transient sound ("light arrives before sound").
    Returns `(argv, resolved_score_name, sfx_placed_count, silence_drop_windows)`.
    """
    narr_str = _reject_dash(narration_wav)
    out_str = _reject_dash(output_wav)
    pack_dir = resolve_sfx_pack_dir(sfx_pack_dir)
    pack_index = load_sfx_pack_manifest(pack_dir) if pack_dir is not None else {}

    # Resolve style-matched CC0 score track
    desired_score = (
        score_track_override.strip().lower().removesuffix(".wav")
        if score_track_override
        else STYLE_SCORE_TRACKS.get(studio_style.strip().lower(), "score_zack_pulse")
    )
    score_path = pack_index.get(desired_score)
    resolved_score_name = desired_score if score_path is not None else None

    # Resolve action-synced CC0 SFX events (cap at 24 cues to keep filtergraph lean)
    safe_causal_ms = max(0, int(causal_offset_ms))
    sfx_events: list[tuple[Path, int]] = []
    for beat in beats:
        if len(sfx_events) >= 24:
            break
        raw_cue = (beat.sfx_cue or "").strip().lower().removesuffix(".wav")
        if not raw_cue or raw_cue == "none":
            continue
        canonical = SFX_CUE_ALIASES.get(raw_cue, raw_cue)
        sfx_path = pack_index.get(canonical) or pack_index.get(raw_cue)
        if sfx_path is not None:
            extra_ms = safe_causal_ms if canonical in CAUSAL_OFFSET_SFX_CUES else 0
            delay_ms = max(0, round(beat.start_sec * 1000) + extra_ms)
            sfx_events.append((sfx_path, delay_ms))

    silence_windows = compute_silence_drop_windows(beats)

    argv: list[str] = [
        ffmpeg_bin,
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-threads",
        "2",
        "-filter_threads",
        "1",
        "-filter_complex_threads",
        "1",
        "-i",
        narr_str,
    ]

    if score_path is None and not sfx_events:
        # Pure vocal master to -14 LUFS (zero synthetic sine wave!)
        argv.extend(
            [
                "-af",
                "aformat=sample_rates=48000:channel_layouts=stereo,loudnorm=I=-14:TP=-1.2:LRA=11",
                "-ar",
                str(TARGET_SAMPLE_RATE_HZ),
                "-ac",
                "2",
                "-c:a",
                "pcm_s16le",
                out_str,
            ]
        )
        assert_metadata_preserved(argv)
        return argv, None, 0, silence_windows

    filter_parts: list[str] = []
    mix_inputs: list[str] = ["[vo_mix]"]
    next_input_idx = 1

    if score_path is not None:
        argv.extend(["-stream_loop", "-1", "-i", _reject_dash(score_path)])
        score_idx = next_input_idx
        next_input_idx += 1

        filter_parts.append(
            "[0:a]aformat=sample_rates=48000:channel_layouts=stereo,asplit=2[vo_sc][vo_mix]"
        )
        score_chain = (
            f"[{score_idx}:a]aformat=sample_rates=48000:channel_layouts=stereo,"
            f"volume={score_gain_db:.1f}dB"
        )
        for t0, t1 in silence_windows:
            score_chain += f",volume=0:enable='between(t,{t0:.3f},{t1:.3f})'"
        score_chain += "[score_pre]"
        filter_parts.append(score_chain)
        filter_parts.append(
            f"[score_pre][vo_sc]sidechaincompress=threshold={duck_threshold_linear:.4f}:"
            f"ratio={duck_ratio:.1f}:attack=15:release=240[score_ducked]"
        )
        mix_inputs.append("[score_ducked]")
    else:
        filter_parts.append("[0:a]aformat=sample_rates=48000:channel_layouts=stereo[vo_mix]")

    for sfx_i, (sfx_path, delay_ms) in enumerate(sfx_events):
        argv.extend(["-i", _reject_dash(sfx_path)])
        in_idx = next_input_idx
        next_input_idx += 1
        label = f"[sfx{sfx_i}]"
        filter_parts.append(
            f"[{in_idx}:a]aformat=sample_rates=48000:channel_layouts=stereo,"
            f"volume={sfx_gain_db:.1f}dB,adelay={delay_ms}|{delay_ms}{label}"
        )
        mix_inputs.append(label)

    filter_parts.append(
        f"{''.join(mix_inputs)}amix=inputs={len(mix_inputs)}:duration=first:"
        f"dropout_transition=2:normalize=0,loudnorm=I=-14:TP=-1.2:LRA=11[aout]"
    )

    argv.extend(
        [
            "-filter_complex",
            ";".join(filter_parts),
            "-map",
            "[aout]",
            "-ar",
            str(TARGET_SAMPLE_RATE_HZ),
            "-ac",
            "2",
            "-c:a",
            "pcm_s16le",
            out_str,
        ]
    )
    assert_metadata_preserved(argv)
    return argv, resolved_score_name, len(sfx_events), silence_windows


def mix_cinema_audio(
    *,
    narration_wav: Path,
    output_wav: Path,
    beats: Sequence[FoleyMixBeatEvent],
    studio_style: str = "auto_mix",
    score_track_override: str | None = None,
    sfx_pack_dir: Path | None = None,
    ffmpeg_bin: str = "ffmpeg",
    causal_offset_ms: int = DEFAULT_CAUSAL_OFFSET_MS,
) -> CinemaMixResult:
    """Execute FFmpeg cinema multi-bus mix atomically into `output_wav` (48 kHz stereo)."""
    output_wav.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".vi-mix-", suffix=".wav", dir=str(output_wav.parent))
    os.close(fd)
    tmp_wav = Path(tmp_name)

    argv, score_name, sfx_count, silence_windows = build_cinema_audio_mix_command(
        narration_wav=narration_wav,
        output_wav=tmp_wav,
        beats=beats,
        studio_style=studio_style,
        score_track_override=score_track_override,
        sfx_pack_dir=sfx_pack_dir,
        ffmpeg_bin=ffmpeg_bin,
        causal_offset_ms=causal_offset_ms,
    )
    try:
        resolved_ffmpeg = shutil.which(ffmpeg_bin)
        if not resolved_ffmpeg:
            shutil.copyfile(narration_wav, tmp_wav)
        else:
            proc = subprocess.run(argv, capture_output=True, text=True, check=False)  # noqa: S603
            if proc.returncode != 0 or not tmp_wav.exists() or tmp_wav.stat().st_size <= 44:
                raise RuntimeError(f"Cinema audio mix FFmpeg failed: {proc.stderr.strip()}")
        os.chmod(tmp_wav, 0o644)
        os.replace(tmp_wav, output_wav)
    except Exception:
        tmp_wav.unlink(missing_ok=True)
        raise

    return CinemaMixResult(
        output_wav=str(output_wav),
        score_track=score_name,
        sfx_placed_count=sfx_count,
        causal_offset_ms=max(0, int(causal_offset_ms)),
        silence_drop_windows=silence_windows,
        ffmpeg_argv=argv,
        license_code="CC0-1.0",
    )
