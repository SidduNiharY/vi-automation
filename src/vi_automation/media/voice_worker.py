"""Offline multi-speaker studio voice worker (`python -m vi_automation.media.voice_worker`, U32).

Watches `/data/render-bundles/*/voice_request.json` inside `vi-voice-1` (`HF_HUB_OFFLINE=1`):
1. Primary engine: **Real Kokoro-82M ONNX** (`kokoro_onnx.Kokoro` on Python 3.12) using local
   `/opt/models/kokoro-v1.0.onnx` + `/opt/models/voices-v1.0.bin`, routing `studio_style`,
   `speaker_id`, and `emotion` to calibrated studio voices & natural inter-beat pauses
   (`120ms` rapid Zack cut vs `320ms` pre-twist dramatic pause).
2. Studio vocal polish via FFmpeg (`highpass=f=75`, warmth + presence EQ, `acompressor`,
   `loudnorm=I=-16:TP=-1.5:LRA=9`) into 48 kHz stereo `narration.wav` + `beats_timing.json`.
3. Emergency fallback ONLY if `kokoro_onnx` or ONNX files are absent: `espeak-ng` CLI
   (or deterministic WAV cadence if neither is present).
"""

from __future__ import annotations

import array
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
ZACK_RAPID_PAUSE_MS = 120
DRAMATIC_PRE_TWIST_PAUSE_MS = 320

STUDIO_NARRATOR_VOICES: dict[str, tuple[str, float]] = {
    "zack_3d": ("am_michael", 1.04),
    "explainer_3d": ("am_michael", 1.04),
    "character_story_3d": ("am_adam", 1.01),
    "fern_mystery": ("bm_george", 0.94),
    "kurzgesagt_visual": ("af_bella", 1.02),
    "cinematic_thriller": ("am_adam", 0.97),
    "auto_mix": ("am_michael", 1.02),
}

KOKORO_ROLE_VOICES: dict[str, tuple[str, float]] = {
    "narrator": ("am_adam", 1.02),
    "challenger": ("af_heart", 1.05),
    "expert": ("bm_daniel", 0.96),
    "quote": ("bm_george", 0.96),
}

EMOTION_SPEED_MULTIPLIER: dict[str, float] = {
    "shock": 1.06,
    "urgent": 1.05,
    "excited": 1.04,
    "curious": 1.01,
    "neutral": 1.00,
    "analytical": 0.99,
    "warm": 0.98,
    "wonder": 0.97,
    "ominous": 0.93,
    "suspense": 0.92,
    "whisper": 0.90,
    "revelation": 0.95,
    "twist": 0.96,
}

ESPEAK_SPEAKER_ARGS: dict[str, tuple[str, str, str]] = {
    "narrator": ("en-us+m3", "42", "165"),
    "challenger": ("en-us+f3", "62", "172"),
    "expert": ("en-gb+m2", "38", "158"),
    "quote": ("en-gb+m2", "36", "155"),
}

_SAFE_EPISODE_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{2,127}$")
_SAFE_BEAT_RE = re.compile(r"^[a-zA-Z0-9_-]{1,64}$")
_VOWEL_GROUP_RE = re.compile(r"[aeiouy]+", re.IGNORECASE)
_DRAMATIC_EMOTIONS: frozenset[str] = frozenset({"twist", "revelation", "shock", "ominous"})
_DRAMATIC_ACTS: frozenset[str] = frozenset({"climax", "twist", "twist_loop", "payoff"})


def _estimate_word_syllables(word: str) -> float:
    """Estimate relative spoken weight of one word for deterministic syllable alignment."""
    cleaned = re.sub(r"[^a-zA-Z0-9]", "", word)
    if not cleaned:
        return 0.6
    if cleaned.isdigit():
        return max(1.0, len(cleaned) * 0.9)
    groups = _VOWEL_GROUP_RE.findall(cleaned)
    count = max(1, len(groups))
    if cleaned.lower().endswith("e") and count > 1:
        count -= 1
    punct_bonus = (
        0.35
        if word.endswith((",", ";", ":", "—", "-"))
        else (0.55 if word.endswith((".", "!", "?")) else 0.0)
    )
    return float(count) + punct_bonus


def align_words_syllable_fallback(
    text: str,
    *,
    beat_start_sec: float,
    beat_duration_sec: float,
) -> list[dict[str, Any]]:
    """Deterministic syllable-weighted millisecond word timestamps spanning exact WAV duration."""
    words = [tok for tok in text.split() if tok.strip()]
    if not words:
        return []
    start_ms = max(0, round(beat_start_sec * 1000))
    total_ms = max(len(words) * 40, round(max(0.1, beat_duration_sec) * 1000))
    weights = [_estimate_word_syllables(w) for w in words]
    total_weight = sum(weights) or float(len(words))

    aligned: list[dict[str, Any]] = []
    cursor_ms = float(start_ms)
    end_limit_ms = start_ms + total_ms
    for idx, (word, weight) in enumerate(zip(words, weights, strict=True)):
        w_start = round(cursor_ms)
        if idx == len(words) - 1:
            w_end = max(w_start + 30, end_limit_ms)
        else:
            span = (weight / total_weight) * total_ms
            cursor_ms += span
            w_end = max(w_start + 30, min(end_limit_ms, round(cursor_ms)))
        aligned.append({"word": word, "start_ms": int(w_start), "end_ms": int(w_end)})
    return aligned


def _load_whisper_aligner(models_dir: Path) -> Any | None:
    """Load local offline `faster-whisper` (`small.en`, CPU int8) when installed & present."""
    model_dir = models_dir / "faster-whisper-small-en"
    if not model_dir.is_dir() or not (model_dir / "model.bin").is_file():
        return None
    try:
        from faster_whisper import WhisperModel  # type: ignore[import-not-found]
    except ImportError:
        return None
    try:
        model = WhisperModel(
            str(model_dir),
            device="cpu",
            compute_type="int8",
            local_files_only=True,
        )
        logger.info("Loaded offline faster-whisper aligner from %s", model_dir)
        return model
    except Exception:
        logger.warning("Failed initializing faster-whisper; using syllable fallback", exc_info=True)
        return None


def align_beat_words(
    wav_path: Path,
    text: str,
    *,
    beat_start_sec: float,
    beat_duration_sec: float,
    whisper_model: Any | None = None,
) -> tuple[list[dict[str, Any]], str]:
    """Extract millisecond `word_timestamps` via offline `faster-whisper` or syllable fallback."""
    if whisper_model is not None and wav_path.is_file():
        try:
            segments, _info = whisper_model.transcribe(
                str(wav_path),
                language="en",
                word_timestamps=True,
                vad_filter=False,
            )
            offset_ms = round(beat_start_sec * 1000)
            extracted: list[dict[str, Any]] = []
            for seg in segments:
                for item in getattr(seg, "words", None) or []:
                    token = str(getattr(item, "word", "")).strip()
                    if not token:
                        continue
                    w_start = max(offset_ms, offset_ms + round(float(item.start) * 1000))
                    w_end = max(w_start + 30, offset_ms + round(float(item.end) * 1000))
                    extracted.append({"word": token, "start_ms": w_start, "end_ms": w_end})
            if extracted:
                return extracted, "faster-whisper"
        except Exception:
            logger.debug("faster-whisper alignment fallback for %s", wav_path, exc_info=True)

    return (
        align_words_syllable_fallback(
            text, beat_start_sec=beat_start_sec, beat_duration_sec=beat_duration_sec
        ),
        "syllable-weighted",
    )


def resolve_kokoro_voice(
    *,
    speaker_id: str = "narrator",
    studio_style: str = "auto_mix",
    emotion: str = "neutral",
) -> tuple[str, float]:
    """Select studio Kokoro voice ID and calibrated speed for `(speaker_id, style, emotion)`."""
    role = speaker_id.strip().lower() or "narrator"
    style = studio_style.strip().lower() or "auto_mix"
    emo = emotion.strip().lower() or "neutral"

    if role == "narrator":
        voice_name, base_speed = STUDIO_NARRATOR_VOICES.get(style, ("am_adam", 1.02))
    else:
        voice_name, base_speed = KOKORO_ROLE_VOICES.get(
            role, STUDIO_NARRATOR_VOICES.get(style, ("am_adam", 1.02))
        )

    mult = EMOTION_SPEED_MULTIPLIER.get(emo, 1.0)
    final_speed = round(max(0.82, min(1.18, base_speed * mult)), 3)
    return voice_name, final_speed


def resolve_inter_beat_pause_sec(
    *,
    studio_style: str,
    current_beat: dict[str, Any],
    next_beat: dict[str, Any] | None,
    default_pause_ms: int = DEFAULT_PAUSE_MS,
) -> float:
    """Compute emotion-aware inter-beat pause (120ms rapid Zack cut vs 320ms pre-twist drop)."""
    if next_beat is not None:
        next_music = str(next_beat.get("music_state") or "").strip().lower()
        next_emotion = str(next_beat.get("emotion") or "").strip().lower()
        next_act = str(next_beat.get("act") or "").strip().lower()
        if (
            next_music == "silence_drop"
            or next_emotion in _DRAMATIC_EMOTIONS
            or next_act in _DRAMATIC_ACTS
        ):
            return DRAMATIC_PRE_TWIST_PAUSE_MS / 1000.0

    cur_emotion = str(current_beat.get("emotion") or "").strip().lower()
    if cur_emotion in {"suspense", "ominous", "whisper"}:
        return 0.26

    if studio_style.strip().lower() in {"zack_3d", "explainer_3d"}:
        return ZACK_RAPID_PAUSE_MS / 1000.0

    clamped_ms = max(80, min(500, int(default_pause_ms)))
    return clamped_ms / 1000.0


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
    freq_map = {"narrator": 165.0, "challenger": 230.0, "expert": 150.0, "quote": 140.0}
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


def _float_samples_to_pcm16_bytes(samples: Any) -> bytes:
    """Convert numpy float32 array or Python iterable to little-endian 16-bit PCM bytes quickly."""
    try:
        import numpy as np  # type: ignore[import-not-found]

        arr = np.asarray(samples, dtype=np.float32)
        clipped = np.clip(arr, -1.0, 1.0)
        return bytes((clipped * 32767.0).astype("<i2").tobytes())
    except ImportError:
        buf = array.array(
            "h",
            (max(-32767, min(32767, int(max(-1.0, min(1.0, float(s))) * 32767))) for s in samples),
        )
        return buf.tobytes()


def _patch_phonemizer_for_noexec_tmp() -> None:
    """Load immutable libespeak-ng directly instead of copying .so into noexec /tmp (VSEC-07)."""
    try:
        import ctypes

        import phonemizer.backend.espeak.api as espeak_api  # type: ignore[import-not-found]
    except ImportError:
        return

    if getattr(espeak_api.EspeakAPI, "_vi_noexec_patched", False):
        return

    def _noexec_init(self: Any, library: Any, data_path: Any) -> None:
        self._library = None
        self._tempdir = None
        encoded_data = str(data_path).encode("utf-8") if data_path is not None else None
        try:
            espeak = ctypes.cdll.LoadLibrary(str(library))
            library_path = self._shared_library_path(espeak)
        except OSError as error:
            raise RuntimeError(f"failed to load espeak library: {error}") from None

        self._library = espeak
        self._library_path = library_path
        try:
            if self._library.espeak_Initialize(0x02, 0, encoded_data, 0) <= 0:
                raise RuntimeError("failed to initialize espeak shared library")
        except AttributeError:
            raise RuntimeError("failed to load espeak library") from None

    espeak_api.EspeakAPI.__init__ = _noexec_init
    espeak_api.EspeakAPI._vi_noexec_patched = True


def _patch_kokoro_input_dtypes(engine: Any) -> None:
    """Fix kokoro-onnx 0.4.9 passing int32 speed to ONNX v1.0 graphs expecting float32."""
    sess = getattr(engine, "sess", None)
    if sess is None or not hasattr(sess, "get_inputs"):
        return
    try:
        input_types = {inp.name: str(inp.type) for inp in sess.get_inputs()}
    except Exception:
        return
    if "input_ids" not in input_types or "float" not in input_types.get("speed", ""):
        return

    import types

    import numpy as np  # type: ignore[import-not-found]

    try:
        from kokoro_onnx.config import (  # type: ignore[import-not-found]
            MAX_PHONEME_LENGTH,
            SAMPLE_RATE,
        )
    except ImportError:
        MAX_PHONEME_LENGTH = 510
        SAMPLE_RATE = 24000

    def _patched_create_audio(
        self: Any, phonemes: str, voice: Any, speed: float
    ) -> tuple[Any, int]:
        trimmed = phonemes[:MAX_PHONEME_LENGTH]
        tokens = np.array(self.tokenizer.tokenize(trimmed), dtype=np.int64)
        voice_idx = min(len(tokens), len(voice) - 1) if len(voice) > 0 else 0
        style_vec = np.asarray(voice[voice_idx], dtype=np.float32)
        if style_vec.ndim == 1:
            style_vec = style_vec.reshape(1, -1)
        inputs = {
            "input_ids": np.array([[0, *tokens, 0]], dtype=np.int64),
            "style": style_vec,
            "speed": np.array([speed], dtype=np.float32),
        }
        audio = self.sess.run(None, inputs)[0]
        return np.asarray(audio, dtype=np.float32).reshape(-1), SAMPLE_RATE

    engine._create_audio = types.MethodType(_patched_create_audio, engine)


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
        logger.warning("kokoro_onnx package not installed in this Python runtime")
        return None
    try:
        _patch_phonemizer_for_noexec_tmp()
        engine = Kokoro(str(model_path), str(voices_path))
        _patch_kokoro_input_dtypes(engine)
        logger.info("Loaded real Kokoro-82M ONNX from %s", model_path)
        return engine
    except Exception:
        logger.warning("Failed initializing Kokoro ONNX; using emergency fallback", exc_info=True)
        return None


def _polish_wav_with_ffmpeg(raw_wav: Path, polished_wav: Path) -> Path:
    """Apply studio vocal EQ + compression + loudnorm and output 48 kHz 16-bit stereo PCM WAV."""
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        shutil.copyfile(raw_wav, polished_wav)
        return polished_wav

    af_chain = (
        "highpass=f=75,"
        "equalizer=f=220:t=q:w=1.2:g=2,"
        "equalizer=f=3200:t=q:w=1.4:g=2.5,"
        "acompressor=threshold=-18dB:ratio=2.8:attack=10:release=140,"
        "loudnorm=I=-16:TP=-1.5:LRA=9"
    )
    argv = [
        ffmpeg_bin,
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-threads",
        "2",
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
        simple_argv = [
            ffmpeg_bin,
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-threads",
            "2",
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
    studio_style: str,
    emotion: str,
    duration_hint_s: float,
    output_wav: Path,
    kokoro_engine: Any | None,
    work_dir: Path,
) -> tuple[str, str, str]:
    """Synthesize one beat to 48 kHz stereo PCM WAV; returns `(engine, license_code, voice_id)`."""
    raw_wav = work_dir / f"{output_wav.stem}_raw.wav"
    clean_text = " ".join(text.split()).strip() or "Studio narration beat."

    if kokoro_engine is not None:
        voice_name, speed = resolve_kokoro_voice(
            speaker_id=speaker_id,
            studio_style=studio_style,
            emotion=emotion,
        )
        lang = "en-gb" if voice_name.startswith(("bm_", "bf_")) else "en-us"
        try:
            samples, sample_rate = kokoro_engine.create(
                clean_text, voice=voice_name, speed=speed, lang=lang
            )
        except Exception:
            # Retry with en-us if specific voice/lang pair isn't present in custom voice pack
            samples, sample_rate = kokoro_engine.create(
                clean_text, voice="am_adam", speed=speed, lang="en-us"
            )
            voice_name = "am_adam"
        pcm_bytes = _float_samples_to_pcm16_bytes(samples)
        with wave.open(str(raw_wav), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(int(sample_rate))
            wf.writeframes(pcm_bytes)
        _polish_wav_with_ffmpeg(raw_wav, output_wav)
        return "kokoro-onnx", "Apache-2.0", voice_name

    # Emergency fallback ONLY when kokoro_onnx or ONNX files are absent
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
            return "espeak-ng", "ORIGINAL", voice_id

    _write_synthetic_speech_placeholder_wav(
        output_wav,
        max(1.2, min(4.5, duration_hint_s)),
        speaker_id=speaker_id,
    )
    return "procedural-fallback", "ORIGINAL", f"synth-{speaker_id}"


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
    whisper_model: Any | None = None,
) -> dict[str, Any]:
    """Process one `voice_request.json` and atomically emit `narration.wav`, timings & result."""
    req = json.loads(request_path.read_text(encoding="utf-8"))
    episode_id = str(req.get("episode_id") or request_path.parent.name).strip()
    if not _SAFE_EPISODE_RE.match(episode_id):
        raise ValueError(f"Unsafe episode_id in voice request: {episode_id!r}")

    beats = list(req.get("beats") or [])
    if not beats:
        raise ValueError(f"voice_request.json for {episode_id} has no beats")

    studio_style = str(req.get("studio_style") or "auto_mix").strip().lower()
    default_pause_ms = int(req.get("pause_ms", DEFAULT_PAUSE_MS))
    ep_out_dir = voice_out_dir / episode_id
    ep_out_dir.mkdir(parents=True, exist_ok=True)

    resolved_kokoro = (
        kokoro_engine if kokoro_engine is not None else _load_kokoro_engine(models_dir)
    )
    resolved_whisper = (
        whisper_model if whisper_model is not None else _load_whisper_aligner(models_dir)
    )
    used_engine = "espeak-ng"
    used_license = "ORIGINAL"
    alignment_engine = "syllable-weighted"

    with tempfile.TemporaryDirectory(prefix=f"vi-voice-{episode_id}-") as tmp_dir_str:
        work_dir = Path(tmp_dir_str)
        concat_parts: list[Path] = []
        timings: list[dict[str, Any]] = []
        beat_wav_files: dict[str, str] = {}
        cursor = 0.0

        for idx, beat in enumerate(beats):
            raw_bid = str(beat.get("beat_id") or f"b{idx + 1:02d}").strip()
            beat_id = raw_bid if _SAFE_BEAT_RE.match(raw_bid) else f"b{idx + 1:02d}"
            speaker_id = str(beat.get("speaker_id") or "narrator").strip().lower()
            emotion = str(beat.get("emotion") or "neutral").strip().lower()
            narration = str(beat.get("narration") or "").strip()
            hint_s = float(beat.get("target_duration_sec") or beat.get("duration_hint_s") or 3.0)

            beat_wav = work_dir / f"{beat_id}.wav"
            used_engine, used_license, voice_id = _synthesize_beat_wav(
                text=narration,
                speaker_id=speaker_id,
                studio_style=studio_style,
                emotion=emotion,
                duration_hint_s=hint_s,
                output_wav=beat_wav,
                kokoro_engine=resolved_kokoro,
                work_dir=work_dir,
            )
            # Phase 14: persist individual beat WAV slice for offline Rhubarb lip-sync
            beat_wav_fname = f"beat_{beat_id}.wav"
            beat_wav_dst = ep_out_dir / beat_wav_fname
            shutil.copyfile(beat_wav, beat_wav_dst)
            os.chmod(beat_wav_dst, 0o644)
            beat_wav_files[beat_id] = beat_wav_fname

            dur = _wav_duration_sec(beat_wav)
            start_sec = round(cursor, 4)
            end_sec = round(cursor + dur, 4)
            word_timestamps, alignment_engine = align_beat_words(
                beat_wav,
                narration,
                beat_start_sec=start_sec,
                beat_duration_sec=dur,
                whisper_model=resolved_whisper,
            )
            concat_parts.append(beat_wav)
            cursor += dur

            pause_after_sec = 0.0
            if idx < len(beats) - 1:
                pause_after_sec = resolve_inter_beat_pause_sec(
                    studio_style=studio_style,
                    current_beat=beat,
                    next_beat=beats[idx + 1],
                    default_pause_ms=default_pause_ms,
                )
                pause_wav = work_dir / f"pause_{idx:03d}.wav"
                _write_silence_wav(pause_wav, pause_after_sec)
                concat_parts.append(pause_wav)
                cursor += pause_after_sec

            timings.append(
                {
                    "beat_id": beat_id,
                    "speaker_id": speaker_id,
                    "voice_id": voice_id,
                    "emotion": emotion,
                    "narration": narration,
                    "wav_file": beat_wav_fname,
                    "start_sec": start_sec,
                    "end_sec": end_sec,
                    "start_ms": round(start_sec * 1000),
                    "end_ms": round(end_sec * 1000),
                    "duration_sec": round(dur, 4),
                    "pause_after_sec": round(pause_after_sec, 4),
                    "word_timestamps": word_timestamps,
                }
            )

        narration_wav = ep_out_dir / "narration.wav"
        _concatenate_stereo_wavs(concat_parts, narration_wav)

    total_duration = round(_wav_duration_sec(narration_wav), 4)
    timing_doc = {
        "schema_version": "1.2",
        "episode_id": episode_id,
        "studio_style": studio_style,
        "engine": used_engine,
        "alignment_engine": alignment_engine,
        "sample_rate_hz": TARGET_SAMPLE_RATE,
        "total_duration_sec": total_duration,
        "beats": timings,
    }
    _atomic_write_json(ep_out_dir / "beats_timing.json", timing_doc)

    result_doc = {
        "schema_version": "1.2",
        "status": "ok",
        "episode_id": episode_id,
        "studio_style": studio_style,
        "engine": used_engine,
        "alignment_engine": alignment_engine,
        "license_code": "Apache-2.0" if used_engine == "kokoro-onnx" else "ORIGINAL",
        "sample_rate_hz": TARGET_SAMPLE_RATE,
        "total_duration_sec": total_duration,
        "beat_count": len(timings),
        "narration_wav": str(narration_wav),
        "narration_sha256": _sha256_file(narration_wav),
        "beat_wav_files": beat_wav_files,
        "raw_license_detail": used_license,
    }
    _atomic_write_json(ep_out_dir / "voice_result.json", result_doc)
    logger.info(
        "Synthesized %s via %s (style=%s, %d beats, %.2fs)",
        episode_id,
        used_engine,
        studio_style,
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
                    "schema_version": "1.1",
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
            if kokoro_engine is None:
                # Re-check lazily in case models were provisioned after container start
                kokoro_engine = _load_kokoro_engine(models_dir)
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
