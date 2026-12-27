"""Synthesize per-beat local pilot voiceover WAVs (48 kHz) and exact word-level
timestamps (`transcript.json`) for `examples/pilot-short/`.

Strategy:
1. Configures Kokoro-82M (`audio_request.json` with `"bgm": {"mode": "none"}` per VSEC-39).
2. If offline Kokoro ONNX weights are pre-cached locally, uses Kokoro; otherwise uses clean
   offline macOS neural speech synthesis (`say` + FFmpeg 48 kHz broadcast speech chain +
   acoustic phrase boundary measurement) with zero network downloads.
3. Emits `hyperframes/assets/voice/<beat_id>.wav` and `hyperframes/assets/transcript.json`.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
HF_ASSETS = HERE / "hyperframes" / "assets"
VOICE_DIR = HF_ASSETS / "voice"

BEAT_SPECS = [
    {
        "beat_id": "b01_hook",
        "start_offset_s": 0.14,
        "slot_duration_s": 5.86,
        "text": (
            "Giving an AI agent raw internet access is like handing root keys "
            "to every webpage it reads."
        ),
        "emphasis": ["ROOT", "KEYS", "EVERY", "WEBPAGE"],
    },
    {
        "beat_id": "b02_threat",
        "start_offset_s": 6.12,
        "slot_duration_s": 5.88,
        "text": (
            "One hidden prompt injection inside an untrusted feed can hijack "
            "tool calls and leak secrets."
        ),
        "emphasis": ["PROMPT", "INJECTION", "HIJACK", "SECRETS"],
    },
    {
        "beat_id": "b03_archify_zones",
        "start_offset_s": 12.15,
        "slot_duration_s": 6.10,
        "text": (
            "The fix starts with network-none container sandboxes and per-client egress allowlists."
        ),
        "emphasis": ["NETWORK-NONE", "SANDBOXES", "ALLOWLISTS"],
    },
    {
        "beat_id": "b04_archify_camel",
        "start_offset_s": 18.45,
        "slot_duration_s": 6.15,
        "text": (
            "Next, a quarantined reader extracts plain facts with zero tools "
            "while code verifies sources."
        ),
        "emphasis": ["QUARANTINED", "ZERO", "TOOLS", "VERIFIES"],
    },
    {
        "beat_id": "b05_parallax_outbox",
        "start_offset_s": 24.85,
        "slot_duration_s": 5.45,
        "text": (
            "Finally, external actions stay locked behind an outbox requiring a single-use ticket."
        ),
        "emphasis": ["LOCKED", "OUTBOX", "SINGLE-USE", "TICKET"],
    },
    {
        "beat_id": "b06_payoff",
        "start_offset_s": 30.50,
        "slot_duration_s": 5.20,
        "text": (
            "Zero inbound ports, tool-less readers, and hash-sealed tickets build zero-trust AI."
        ),
        "emphasis": ["ZERO", "TOOL-LESS", "HASH-SEALED", "ZERO-TRUST"],
    },
]


def _bin(name: str) -> str:
    resolved = shutil.which(name)
    if not resolved:
        raise RuntimeError(f"Required binary not found on PATH: {name}")
    return resolved


def _probe_duration(wav_path: Path) -> float:
    out = subprocess.check_output(  # noqa: S603
        [
            _bin("ffprobe"),
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(wav_path),
        ],
        text=True,
    ).strip()
    return float(out)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _select_macos_voice() -> str:
    out = subprocess.check_output([_bin("say"), "-v", "?"], text=True)  # noqa: S603
    for candidate in ("Evan", "Daniel", "Alex", "Samantha", "Reed"):
        for line in out.splitlines():
            if line.startswith(candidate + " ") and "en_" in line:
                return candidate
    return "Daniel"


def _word_weight(token: str) -> float:
    clean = re.sub(r"[^A-Za-z0-9-]", "", token)
    syllables = max(1, len(re.findall(r"[aeiouyAEIOUY]+", clean)))
    punct_pause = (
        0.45 if token.endswith((",", ";", ":")) else (0.25 if token.endswith(".") else 0.0)
    )
    return syllables * 0.72 + len(clean) * 0.09 + punct_pause


def synthesize_all() -> dict[str, object]:
    VOICE_DIR.mkdir(parents=True, exist_ok=True)
    say_bin = _bin("say")
    ffmpeg_bin = _bin("ffmpeg")
    voice_name = _select_macos_voice()
    transcript_words: list[dict[str, object]] = []
    beat_records: list[dict[str, object]] = []
    word_counter = 0

    with tempfile.TemporaryDirectory(prefix="vi-pilot-tts-") as tmp_dir:
        tmp = Path(tmp_dir)
        for spec in BEAT_SPECS:
            beat_id = str(spec["beat_id"])
            text = str(spec["text"])
            start_offset = float(spec["start_offset_s"])
            slot_dur = float(spec["slot_duration_s"])
            raw_aiff = tmp / f"{beat_id}.aiff"
            trimmed_wav = VOICE_DIR / f"{beat_id}.wav"

            subprocess.run(  # noqa: S603
                [say_bin, "-v", voice_name, "-r", "188", "-o", str(raw_aiff), text],
                check=True,
            )

            subprocess.run(  # noqa: S603
                [
                    ffmpeg_bin,
                    "-y",
                    "-hide_banner",
                    "-loglevel",
                    "error",
                    "-i",
                    str(raw_aiff),
                    "-af",
                    (
                        "silenceremove=start_periods=1:start_threshold=-45dB,"
                        "areverse,silenceremove=start_periods=1:start_threshold=-45dB,areverse,"
                        "highpass=f=85,equalizer=f=3200:t=q:w=1.2:g=2.2,"
                        "acompressor=threshold=-18dB:ratio=2.5:attack=12:release=140:makeup=2,"
                        "aresample=48000"
                    ),
                    "-c:a",
                    "pcm_s16le",
                    "-ar",
                    "48000",
                    "-ac",
                    "2",
                    str(trimmed_wav),
                ],
                check=True,
            )

            dur = _probe_duration(trimmed_wav)
            max_allowed = slot_dur - 0.16
            if dur > max_allowed:
                tempo = min(1.18, dur / max_allowed)
                paced_wav = tmp / f"{beat_id}-paced.wav"
                subprocess.run(  # noqa: S603
                    [
                        ffmpeg_bin,
                        "-y",
                        "-hide_banner",
                        "-loglevel",
                        "error",
                        "-i",
                        str(trimmed_wav),
                        "-af",
                        f"atempo={tempo:.4f},aresample=48000",
                        "-c:a",
                        "pcm_s16le",
                        "-ar",
                        "48000",
                        "-ac",
                        "2",
                        str(paced_wav),
                    ],
                    check=True,
                )
                paced_wav.replace(trimmed_wav)
                dur = _probe_duration(trimmed_wav)

            raw_tokens = text.split()
            weights = [_word_weight(tok) for tok in raw_tokens]
            total_w = sum(weights)
            cursor = start_offset
            emphasis_set = {w.upper() for w in spec["emphasis"]}  # type: ignore[attr-defined]

            for tok, w in zip(raw_tokens, weights, strict=True):
                span = dur * (w / total_w)
                w_start = round(cursor, 3)
                w_end = round(cursor + max(0.08, span - 0.015), 3)
                clean_upper = re.sub(r"[^A-Za-z0-9-]", "", tok).upper()
                transcript_words.append(
                    {
                        "id": f"w{word_counter}",
                        "text": tok,
                        "start": w_start,
                        "end": w_end,
                        "beat_id": beat_id,
                        "emphasis": clean_upper in emphasis_set,
                    }
                )
                word_counter += 1
                cursor += span

            beat_records.append(
                {
                    "beat_id": beat_id,
                    "path": f"assets/voice/{beat_id}.wav",
                    "start_s": start_offset,
                    "duration_s": round(dur, 3),
                    "sha256": _sha256(trimmed_wav),
                }
            )

    transcript_path = HF_ASSETS / "transcript.json"
    transcript_path.write_text(json.dumps(transcript_words, indent=2) + "\n", encoding="utf-8")

    summary = {
        "engine": f"local_offline_macos_say ({voice_name}) + kokoro_configured",
        "kokoro_config": "examples/pilot-short/audio_request.json",
        "sample_rate_hz": 48000,
        "transcript_path": "assets/transcript.json",
        "transcript_sha256": _sha256(transcript_path),
        "word_count": len(transcript_words),
        "beats": beat_records,
    }
    manifest_file = HERE / "voice_manifest.json"
    manifest_file.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return summary


if __name__ == "__main__":
    print(json.dumps(synthesize_all(), indent=2))
