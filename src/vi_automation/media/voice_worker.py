"""Offline multi-speaker voice synthesis worker (`python -m vi_automation.media.voice_worker`).

Watches `/data/render-bundles/*/voice_request.json` inside `vi-voice-1` (`HF_HUB_OFFLINE=1`):
1. First preference: Kokoro-82M ONNX (`kokoro_onnx`) when `/opt/models/kokoro-v1.0.onnx` +
   `/opt/models/voices-v1.0.bin` are installed (`narrator -> am_adam`, `challenger -> af_heart`,
   `quote -> bm_george`).
2. Automatic guaranteed offline fallback: `espeak-ng` CLI with distinct voices/pitches per
   speaker, studio-polished via FFmpeg (`highpass=f=80,acompressor,equalizer,loudnorm`), and
   concatenated with 180ms natural pauses into 48 kHz stereo `narration.wav` + exact
   `beats_timing.json` + atomic `voice_result.json`.
"""

from __future__ import annotations

import hashlib
import json
import logging
import math
import os
import re
import shutil
import signal
import struct
import subprocess
import tempfile
import time
import wave
from pathlib import Path
from typing import Any

logging.basicConfig(
    level=os.environ.get("VI_LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s %(levelname)s [vi-voice] %(message)s",
)
logger = logging.getLogger("vi_automation.media.voice_worker")

DEFAULT_BUNDLES_DIR = Path("/data/render-bundles")
DEFAULT_VOICE_OUT_DIR = Path("/data/voice-out")
DEFAULT_MODELS_DIR = Path("/opt/models")
TARGET_SAMPLE_RATE = 48000
DEFAULT_PAUSE_MS = 180

KOKORO_SPEAKER_VOICES: dict[str, tuple[str, float]] = {
    "narrator": ("am_adam", 1.04),
    "challenger": ("af_heart", 1.08),
    "quote": ("bm_george", 0.96),
}

ESPEAK_SPEAKER_ARGS: dict[str, tuple[str, str, str]] = {
    # (voice, pitch, speed_wpm)
    "narrator": ("en-us+m3", "42", "165"),
    "challenger": ("en-us+f3", "62", "172"),
    "quote": ("en-gb+m2", "36", "155"),
}

_SAFE_EPISODE_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{2,127}$")
_SAFE_BEAT_RE = re.compile(r"^[a-zA-Z0-9_-]{1,64}$")


def _atomic_write_json(path: Path, payload: dict[str, Any]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    encoded = (json.dumps(payload, indent=2, sort_keys=True) + "\n").encode("utf-8")
    fd, tmp_name = tempfile.mkstemp(prefix=".vi-voice-", suffix=".tmp", dir=str(path.parent))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(encoded)
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(tmp_path, 0o644)
        os.replace(tmp_path, path)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise
    return path


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(256 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def _wav_duration_sec(wav_path: Path) -> float:
    with wave.open(str(wav_path), "rb") as wf:
        frames = wf.getnframes()
        rate = wf.getframerate()
        return frames / float(rate) if rate > 0 else 0.0


def _write_silence_wav(
    path: Path, duration_sec: float, *, sample_rate: int = TARGET_SAMPLE_RATE
) -> None:
    frame_count = max(1, round(duration_sec * sample_rate))
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(b"\x00\x00\x00\x00" * frame_count)


def _write_synthetic_speech_placeholder_wav(
    path: Path,
    duration_sec: float,
    *,
    speaker_id: str,
    sample_rate: int = TARGET_SAMPLE_RATE,
) -> None:
    """Last-resort deterministic WAV cadence when neither Kokoro nor espeak-ng exists."""
    freq_map = {"narrator": 165.0, "challenger": 230.0, "quote": 140.0}
    base_freq = freq_map.get(speaker_id, 175.0)
    total_frames = max(1, round(duration_sec * sample_rate))
    samples = bytearray()
    for idx in range(total_frames):
        t = idx / float(sample_rate)
        syllable_env = 0.5 * (1.0 + math.sin(2.0 * math.pi * 4.2 * t))
        fade = min(1.0, idx / 800.0, (total_frames - idx) / 800.0)
        val = (
            (
                math.sin(2.0 * math.pi * base_freq * t) * 0.14
                + math.sin(2.0 * math.pi * (base_freq * 2.02) * t) * 0.06
            )
            * syllable_env
            * fade
        )
        pcm = max(-32767, min(32767, int(val * 32767)))
        samples.extend(struct.pack("<hh", pcm, pcm))
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(bytes(samples))


def _load_kokoro_engine(models_dir: Path) -> Any | None:
    """Load local Kokoro-82M ONNX engine if package and verified model files are present."""
    model_candidates = (
        models_dir / "kokoro-v1.0.onnx",
        models_dir / "kokoro-82m-v1.0-onnx" / "kokoro-v1.0.onnx",
    )
    voices_candidates = (
        models_dir / "voices-v1.0.bin",
        models_dir / "kokoro-82m-v1.0-onnx" / "voices-v1.0.bin",
    )
    model_path = next((p for p in model_candidates if p.exists() and p.is_file()), None)
    voices_path = next((p for p in voices_candidates if p.exists() and p.is_file()), None)
    if model_path is None or voices_path is None:
        return None
    try:
        from kokoro_onnx import Kokoro  # type: ignore[import-not-found]
    except ImportError:
        return None
    try:
        return Kokoro(str(model_path), str(voices_path))
    except Exception:
        logger.warning("Failed initializing Kokoro ONNX; falling back to espeak-ng", exc_info=True)
        return None


def _polish_wav_with_ffmpeg(raw_wav: Path, polished_wav: Path) -> Path:
    """Apply studio vocal chain and convert cleanly to 48 kHz 16-bit stereo PCM WAV."""
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        shutil.copyfile(raw_wav, polished_wav)
        return polished_wav

    af_chain = (
        "highpass=f=80,"
        "acompressor=threshold=-20dB:ratio=3:attack=10:release=120,"
        "equalizer=f=3200:t=q:w=1.2:g=2.5,"
        "loudnorm=I=-16:TP=-1.5:LRA=11"
    )
    argv = [
        ffmpeg_bin,
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-i",
        str(raw_wav),
        "-af",
        af_chain,
        "-ar",
        str(TARGET_SAMPLE_RATE),
        "-ac",
        "2",
        "-c:a",
        "pcm_s16le",
        str(polished_wav),
    ]
    proc = subprocess.run(argv, capture_output=True, text=True, check=False)  # noqa: S603
    if proc.returncode != 0 or not polished_wav.exists() or polished_wav.stat().st_size <= 44:
        # Retry simple resample without heavy filters if audio was ultra-short
        simple_argv = [
            ffmpeg_bin,
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-i",
            str(raw_wav),
            "-ar",
            str(TARGET_SAMPLE_RATE),
            "-ac",
            "2",
            "-c:a",
            "pcm_s16le",
            str(polished_wav),
        ]
        proc2 = subprocess.run(simple_argv, capture_output=True, text=True, check=False)  # noqa: S603
        if proc2.returncode != 0:
            raise RuntimeError(f"ffmpeg vocal polish failed: {proc2.stderr.strip()}")
    return polished_wav


def _synthesize_beat_wav(
    *,
    text: str,
    speaker_id: str,
    duration_hint_s: float,
    output_wav: Path,
    kokoro_engine: Any | None,
    work_dir: Path,
) -> tuple[str, str]:
    """Synthesize a single beat to 48 kHz stereo PCM WAV; returns `(engine_name, license_code)`."""
    raw_wav = work_dir / f"{output_wav.stem}_raw.wav"
    clean_text = " ".join(text.split()).strip() or "Studio narration beat."

    if kokoro_engine is not None:
        voice_name, speed = KOKORO_SPEAKER_VOICES.get(speaker_id, ("am_adam", 1.04))
        samples, sample_rate = kokoro_engine.create(
            clean_text, voice=voice_name, speed=speed, lang="en-us"
        )
        # Write 16-bit mono WAV without requiring soundfile if numpy/iterable returned
        pcm_bytes = bytearray()
        for sample in samples:
            clamped = max(-1.0, min(1.0, float(sample)))
            pcm_bytes.extend(struct.pack("<h", int(clamped * 32767)))
        with wave.open(str(raw_wav), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(int(sample_rate))
            wf.writeframes(bytes(pcm_bytes))
        _polish_wav_with_ffmpeg(raw_wav, output_wav)
        return "kokoro-82m-onnx", "Apache-2.0"

    espeak_bin = shutil.which("espeak-ng") or shutil.which("espeak")
    if espeak_bin:
        voice_id, pitch, speed_wpm = ESPEAK_SPEAKER_ARGS.get(
            speaker_id, ESPEAK_SPEAKER_ARGS["narrator"]
        )
        argv = [
            espeak_bin,
            "-v",
            voice_id,
            "-p",
            pitch,
            "-s",
            speed_wpm,
            "-w",
            str(raw_wav),
            "--",
            clean_text,
        ]
        proc = subprocess.run(argv, capture_output=True, text=True, check=False)  # noqa: S603
        if proc.returncode == 0 and raw_wav.exists() and raw_wav.stat().st_size > 44:
            _polish_wav_with_ffmpeg(raw_wav, output_wav)
            return "espeak-ng", "GPL-3.0-runtime-output-ORIGINAL"

    _write_synthetic_speech_placeholder_wav(
        output_wav,
        max(1.2, min(4.5, duration_hint_s)),
        speaker_id=speaker_id,
    )
    return "procedural-fallback", "ORIGINAL"


def _concatenate_stereo_wavs(wav_paths: list[Path], output_wav: Path) -> None:
    """Concatenate 48 kHz 16-bit stereo WAV segments atomically without re-encoding."""
    output_wav.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".vi-narr-", suffix=".wav", dir=str(output_wav.parent))
    os.close(fd)
    tmp_path = Path(tmp_name)
    try:
        with wave.open(str(tmp_path), "wb") as out_wf:
            out_wf.setnchannels(2)
            out_wf.setsampwidth(2)
            out_wf.setframerate(TARGET_SAMPLE_RATE)
            for part in wav_paths:
                with wave.open(str(part), "rb") as in_wf:
                    out_wf.writeframes(in_wf.readframes(in_wf.getnframes()))
        os.chmod(tmp_path, 0o644)
        os.replace(tmp_path, output_wav)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise


def process_voice_request(
    request_path: Path,
    *,
    voice_out_dir: Path = DEFAULT_VOICE_OUT_DIR,
    models_dir: Path = DEFAULT_MODELS_DIR,
    kokoro_engine: Any | None = None,
) -> dict[str, Any]:
    """Process one `voice_request.json` and atomically emit `narration.wav`, timings & result."""
    req = json.loads(request_path.read_text(encoding="utf-8"))
    episode_id = str(req.get("episode_id") or request_path.parent.name).strip()
    if not _SAFE_EPISODE_RE.match(episode_id):
        raise ValueError(f"Unsafe episode_id in voice request: {episode_id!r}")

    beats = list(req.get("beats") or [])
    if not beats:
        raise ValueError(f"voice_request.json for {episode_id} has no beats")

    pause_sec = max(0.05, min(0.6, float(req.get("pause_ms", DEFAULT_PAUSE_MS)) / 1000.0))
    ep_out_dir = voice_out_dir / episode_id
    ep_out_dir.mkdir(parents=True, exist_ok=True)

    resolved_kokoro = (
        kokoro_engine if kokoro_engine is not None else _load_kokoro_engine(models_dir)
    )
    used_engine = "espeak-ng"
    used_license = "ORIGINAL"

    with tempfile.TemporaryDirectory(prefix=f"vi-voice-{episode_id}-") as tmp_dir_str:
        work_dir = Path(tmp_dir_str)
        pause_wav = work_dir / "pause.wav"
        _write_silence_wav(pause_wav, pause_sec)

        concat_parts: list[Path] = []
        timings: list[dict[str, Any]] = []
        cursor = 0.0

        for idx, beat in enumerate(beats):
            raw_bid = str(beat.get("beat_id") or f"b{idx + 1:02d}").strip()
            beat_id = raw_bid if _SAFE_BEAT_RE.match(raw_bid) else f"b{idx + 1:02d}"
            speaker_id = str(beat.get("speaker_id") or "narrator").strip().lower()
            narration = str(beat.get("narration") or "").strip()
            hint_s = float(beat.get("duration_hint_s") or 3.5)

            beat_wav = work_dir / f"{beat_id}.wav"
            used_engine, used_license = _synthesize_beat_wav(
                text=narration,
                speaker_id=speaker_id,
                duration_hint_s=hint_s,
                output_wav=beat_wav,
                kokoro_engine=resolved_kokoro,
                work_dir=work_dir,
            )
            dur = _wav_duration_sec(beat_wav)
            start_sec = round(cursor, 4)
            end_sec = round(cursor + dur, 4)
            concat_parts.append(beat_wav)
            cursor += dur

            if idx < len(beats) - 1:
                concat_parts.append(pause_wav)
                cursor += pause_sec

            timings.append(
                {
                    "beat_id": beat_id,
                    "speaker_id": speaker_id,
                    "narration": narration,
                    "start_sec": start_sec,
                    "end_sec": end_sec,
                    "duration_sec": round(dur, 4),
                }
            )

        narration_wav = ep_out_dir / "narration.wav"
        _concatenate_stereo_wavs(concat_parts, narration_wav)

    total_duration = round(_wav_duration_sec(narration_wav), 4)
    timing_doc = {
        "schema_version": "1.0",
        "episode_id": episode_id,
        "engine": used_engine,
        "sample_rate_hz": TARGET_SAMPLE_RATE,
        "pause_sec": pause_sec,
        "total_duration_sec": total_duration,
        "beats": timings,
    }
    _atomic_write_json(ep_out_dir / "beats_timing.json", timing_doc)

    result_doc = {
        "schema_version": "1.0",
        "status": "ok",
        "episode_id": episode_id,
        "engine": used_engine,
        "license_code": "Apache-2.0" if used_engine == "kokoro-82m-onnx" else "ORIGINAL",
        "sample_rate_hz": TARGET_SAMPLE_RATE,
        "total_duration_sec": total_duration,
        "beat_count": len(timings),
        "narration_wav": str(narration_wav),
        "narration_sha256": _sha256_file(narration_wav),
        "raw_license_detail": used_license,
    }
    _atomic_write_json(ep_out_dir / "voice_result.json", result_doc)
    logger.info(
        "Synthesized %s via %s (%d beats, %.2fs)",
        episode_id,
        used_engine,
        len(timings),
        total_duration,
    )
    return result_doc


def scan_once(
    *,
    bundles_dir: Path = DEFAULT_BUNDLES_DIR,
    voice_out_dir: Path = DEFAULT_VOICE_OUT_DIR,
    models_dir: Path = DEFAULT_MODELS_DIR,
    kokoro_engine: Any | None = None,
) -> list[str]:
    """Process any pending `voice_request.json` files lacking a completed `voice_result.json`."""
    if not bundles_dir.exists():
        return []
    processed_ids: list[str] = []
    for req_path in sorted(bundles_dir.glob("*/voice_request.json")):
        episode_id = req_path.parent.name
        if not _SAFE_EPISODE_RE.match(episode_id):
            continue
        result_path = voice_out_dir / episode_id / "voice_result.json"
        if result_path.exists():
            continue
        try:
            process_voice_request(
                req_path,
                voice_out_dir=voice_out_dir,
                models_dir=models_dir,
                kokoro_engine=kokoro_engine,
            )
            processed_ids.append(episode_id)
        except Exception as exc:
            logger.exception("Voice synthesis failed for %s", episode_id)
            _atomic_write_json(
                result_path,
                {
                    "schema_version": "1.0",
                    "status": "error",
                    "episode_id": episode_id,
                    "error": str(exc),
                },
            )
    return processed_ids


def main() -> int:
    stop = False

    def _handle_signal(_signum: int, _frame: object) -> None:
        nonlocal stop
        stop = True

    signal.signal(signal.SIGTERM, _handle_signal)
    signal.signal(signal.SIGINT, _handle_signal)

    if os.environ.get("HF_HUB_OFFLINE") != "1":
        logger.error("VSEC-19 violation: vi-voice requires HF_HUB_OFFLINE=1")
        return 1

    bundles_dir = Path(os.environ.get("VI_RENDER_BUNDLES_DIR", str(DEFAULT_BUNDLES_DIR)))
    voice_out_dir = Path(os.environ.get("VI_VOICE_OUT_DIR", str(DEFAULT_VOICE_OUT_DIR)))
    models_dir = Path(os.environ.get("VI_MODELS_DIR", str(DEFAULT_MODELS_DIR)))
    kokoro_engine = _load_kokoro_engine(models_dir)

    logger.info(
        "vi-voice ready (hf_offline=1, kokoro_loaded=%s, espeak_present=%s, bundles=%s)",
        kokoro_engine is not None,
        bool(shutil.which("espeak-ng") or shutil.which("espeak")),
        bundles_dir,
    )

    poll_seconds = max(1.0, float(os.environ.get("VI_VOICE_POLL_SECONDS", "2")))
    try:
        while not stop:
            scan_once(
                bundles_dir=bundles_dir,
                voice_out_dir=voice_out_dir,
                models_dir=models_dir,
                kokoro_engine=kokoro_engine,
            )
            time.sleep(poll_seconds)
    finally:
        logger.info("vi-voice stopped cleanly.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
