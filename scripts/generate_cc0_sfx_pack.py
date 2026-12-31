#!/usr/bin/env python3
"""Pure-stdlib CC0-1.0 Cinema Studio Foley & Musical Score Pack generator (U36).

Generates 16 broadcast-ready 48 kHz stereo 16-bit PCM WAV assets with zero external
dependencies and zero raw single-tone beeps:
  - 12 tactile Foley hits/transitions (enveloped swept oscillators + resonant filtered noise)
  - 4 multi-layered 30s musical score loops matched to the 4 YouTube studio blueprints
  - SHA-256 manifest.json tagged `"license": "CC0-1.0"`
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import random
import struct
import wave
from pathlib import Path
from typing import Any

SAMPLE_RATE = 48_000
TWO_PI = 2.0 * math.pi


def _clamp(x: float, lo: float = -1.0, hi: float = 1.0) -> float:
    return lo if x < lo else (hi if x > hi else x)


def _soft_clip(x: float, drive: float = 1.4) -> float:
    return math.tanh(x * drive) / math.tanh(drive)


def _write_stereo_wav(path: Path, left: list[float], right: list[float]) -> tuple[str, float]:
    """Write 48 kHz 16-bit stereo WAV atomically and return (sha256, duration_s)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    n = min(len(left), len(right))
    peak = max(1e-9, *(abs(left[i]) for i in range(n)), *(abs(right[i]) for i in range(n)))
    norm = min(0.92 / peak, 1.0) if peak > 0.92 else 1.0

    pcm = bytearray(n * 4)
    for i in range(n):
        l_s = int(_clamp(left[i] * norm) * 32767.0)
        r_s = int(_clamp(right[i] * norm) * 32767.0)
        struct.pack_into("<hh", pcm, i * 4, l_s, r_s)

    tmp_path = path.with_suffix(".wav.tmp")
    with wave.open(str(tmp_path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(bytes(pcm))
    os.replace(tmp_path, path)

    sha = hashlib.sha256(path.read_bytes()).hexdigest()
    return sha, round(n / SAMPLE_RATE, 3)


class _OnePoleLP:
    def __init__(self, cutoff_hz: float) -> None:
        rc = 1.0 / (TWO_PI * max(20.0, cutoff_hz))
        dt = 1.0 / SAMPLE_RATE
        self.alpha = dt / (rc + dt)
        self.y = 0.0

    def process(self, x: float) -> float:
        self.y += self.alpha * (x - self.y)
        return self.y


class _StateVarBP:
    """Light Chamberlin state-variable bandpass for air/whoosh sweeps."""

    def __init__(self) -> None:
        self.low = 0.0
        self.band = 0.0

    def process(self, x: float, cutoff_hz: float, q: float = 2.0) -> float:
        f = 2.0 * math.sin(math.pi * min(cutoff_hz, SAMPLE_RATE * 0.4) / SAMPLE_RATE)
        damp = 1.0 / max(0.5, q)
        self.low += f * self.band
        high = x - self.low - damp * self.band
        self.band += f * high
        return self.band


def _gen_hook_riser() -> tuple[list[float], list[float]]:
    dur = 1.6
    n = int(SAMPLE_RATE * dur)
    rng = random.Random(101)  # noqa: S311
    bp_l, bp_r = _StateVarBP(), _StateVarBP()
    left, right = [0.0] * n, [0.0] * n
    ph1 = ph2 = 0.0
    for i in range(n):
        u = i / n
        env = (u**2.1) * (1.0 - max(0.0, (u - 0.94) / 0.06))
        f1 = 55.0 * (6.0**u)
        f2 = f1 * 1.498
        ph1 += TWO_PI * f1 / SAMPLE_RATE
        ph2 += TWO_PI * f2 / SAMPLE_RATE
        sub = 0.45 * math.sin(ph1) + 0.25 * math.sin(ph2)
        air_cut = 280.0 * (18.0**u)
        nl = bp_l.process(rng.uniform(-1.0, 1.0), air_cut, q=2.8)
        nr = bp_r.process(rng.uniform(-1.0, 1.0), air_cut * 1.08, q=2.8)
        left[i] = _soft_clip(env * (sub + 0.65 * nl), 1.3) * 0.82
        right[i] = _soft_clip(env * (sub + 0.65 * nr), 1.3) * 0.82
    return left, right


def _gen_whoosh(dur: float, f_lo: float, f_hi: float, seed: int) -> tuple[list[float], list[float]]:
    n = int(SAMPLE_RATE * dur)
    rng = random.Random(seed)  # noqa: S311
    bp_l, bp_r = _StateVarBP(), _StateVarBP()
    left, right = [0.0] * n, [0.0] * n
    for i in range(n):
        u = i / n
        env = math.sin(math.pi * u) ** 1.65
        sweep = math.sin(math.pi * u)
        cut = f_lo + (f_hi - f_lo) * sweep
        pan = 0.35 + 0.3 * u
        sig_l = bp_l.process(rng.uniform(-1.0, 1.0), cut, q=1.8)
        sig_r = bp_r.process(rng.uniform(-1.0, 1.0), cut * 1.06, q=1.8)
        left[i] = _soft_clip(env * sig_l * (1.2 - pan), 1.5) * 0.85
        right[i] = _soft_clip(env * sig_r * (0.2 + pan), 1.5) * 0.85
    return left, right


def _gen_impact_sub() -> tuple[list[float], list[float]]:
    dur = 1.15
    n = int(SAMPLE_RATE * dur)
    rng = random.Random(104)  # noqa: S311
    lp = _OnePoleLP(520.0)
    left, right = [0.0] * n, [0.0] * n
    ph = 0.0
    for i in range(n):
        t = i / SAMPLE_RATE
        freq = 36.0 + 135.0 * math.exp(-t * 16.0)
        ph += TWO_PI * freq / SAMPLE_RATE
        body = math.sin(ph) * math.exp(-t * 3.8)
        punch = lp.process(rng.uniform(-1.0, 1.0)) * math.exp(-t * 38.0) * 0.9
        sig = _soft_clip(0.85 * body + 0.45 * punch, 1.8) * 0.88
        left[i] = sig
        right[i] = sig * 0.97
    return left, right


def _gen_bass_drop() -> tuple[list[float], list[float]]:
    dur = 1.4
    n = int(SAMPLE_RATE * dur)
    left, right = [0.0] * n, [0.0] * n
    ph = 0.0
    for i in range(n):
        t = i / SAMPLE_RATE
        u = t / dur
        freq = 110.0 * math.exp(-t * 2.8) + 28.0
        ph += TWO_PI * freq / SAMPLE_RATE
        attack = min(1.0, t / 0.012)
        env = attack * ((1.0 - u) ** 1.7)
        harm = math.sin(ph) + 0.28 * math.sin(2.0 * ph) + 0.1 * math.sin(3.0 * ph)
        left[i] = _soft_clip(env * harm * 0.72, 1.7) * 0.86
        right[i] = _soft_clip(env * harm * 0.72, 1.7) * 0.84
    return left, right


def _gen_ui_pop() -> tuple[list[float], list[float]]:
    dur = 0.18
    n = int(SAMPLE_RATE * dur)
    left, right = [0.0] * n, [0.0] * n
    ph = 0.0
    for i in range(n):
        t = i / SAMPLE_RATE
        freq = 420.0 + 520.0 * math.exp(-t * 48.0)
        ph += TWO_PI * freq / SAMPLE_RATE
        env = min(1.0, t / 0.004) * math.exp(-t * 26.0)
        sig = (0.75 * math.sin(ph) + 0.2 * math.sin(2.02 * ph)) * env
        left[i] = sig * 0.82
        right[i] = sig * 0.78
    return left, right


def _gen_ui_click() -> tuple[list[float], list[float]]:
    dur = 0.09
    n = int(SAMPLE_RATE * dur)
    rng = random.Random(106)  # noqa: S311
    bp = _StateVarBP()
    left, right = [0.0] * n, [0.0] * n
    for i in range(n):
        t = i / SAMPLE_RATE
        env = math.exp(-t * 140.0)
        transient = bp.process(rng.uniform(-1.0, 1.0), 2600.0, q=3.2) * env
        wood = math.sin(TWO_PI * 1480.0 * t) * math.exp(-t * 110.0) * 0.5
        sig = _soft_clip(transient * 1.4 + wood, 1.5) * 0.82
        left[i] = sig
        right[i] = sig * 0.94
    return left, right


def _gen_heartbeat_thud() -> tuple[list[float], list[float]]:
    dur = 0.9
    n = int(SAMPLE_RATE * dur)
    left, right = [0.0] * n, [0.0] * n
    ph1 = ph2 = 0.0
    for i in range(n):
        t = i / SAMPLE_RATE
        sig = 0.0
        if t >= 0.0:
            f1 = 42.0 + 78.0 * math.exp(-t * 22.0)
            ph1 += TWO_PI * f1 / SAMPLE_RATE
            sig += math.sin(ph1) * math.exp(-t * 10.5) * 0.95
        if t >= 0.24:
            t2 = t - 0.24
            f2 = 38.0 + 62.0 * math.exp(-t2 * 24.0)
            ph2 += TWO_PI * f2 / SAMPLE_RATE
            sig += math.sin(ph2) * math.exp(-t2 * 12.0) * 0.72
        out = _soft_clip(sig, 1.6) * 0.88
        left[i] = out
        right[i] = out
    return left, right


def _gen_tension_tick() -> tuple[list[float], list[float]]:
    dur = 0.22
    n = int(SAMPLE_RATE * dur)
    rng = random.Random(108)  # noqa: S311
    bp = _StateVarBP()
    left, right = [0.0] * n, [0.0] * n
    for i in range(n):
        t = i / SAMPLE_RATE
        hit = bp.process(rng.uniform(-1.0, 1.0), 3400.0, q=5.0) * math.exp(-t * 180.0)
        metal = (
            math.sin(TWO_PI * 1920.0 * t) * 0.4 + math.sin(TWO_PI * 2890.0 * t) * 0.25
        ) * math.exp(-t * 75.0)
        sig = _soft_clip(hit * 1.5 + metal, 1.4) * 0.75
        left[i] = sig * 0.92
        right[i] = sig
    return left, right


def _gen_glitch_burst() -> tuple[list[float], list[float]]:
    dur = 0.34
    n = int(SAMPLE_RATE * dur)
    rng = random.Random(109)  # noqa: S311
    left, right = [0.0] * n, [0.0] * n
    gate = 1.0
    freq = 640.0
    ph = 0.0
    for i in range(n):
        t = i / SAMPLE_RATE
        if i % 680 == 0:
            gate = 1.0 if rng.random() > 0.32 else 0.0
            freq = rng.choice([220.0, 480.0, 910.0, 1680.0, 2400.0])
        ph += TWO_PI * freq / SAMPLE_RATE
        env = math.sin(math.pi * (t / dur)) ** 0.8
        sq = 1.0 if math.sin(ph) >= 0 else -1.0
        noise = rng.uniform(-0.7, 0.7)
        sig = gate * env * (0.42 * sq + 0.38 * noise)
        left[i] = _soft_clip(sig, 1.9) * 0.7
        right[i] = _soft_clip(sig * (0.85 if (i // 450) % 2 else 1.0), 1.9) * 0.7
    return left, right


def _gen_reveal_chime() -> tuple[list[float], list[float]]:
    dur = 1.65
    n = int(SAMPLE_RATE * dur)
    left, right = [0.0] * n, [0.0] * n
    freqs = (523.25, 659.25, 783.99, 1046.5, 1318.5)
    for i in range(n):
        t = i / SAMPLE_RATE
        sl = sr = 0.0
        for idx, f in enumerate(freqs):
            delay = idx * 0.042
            if t >= delay:
                dt = t - delay
                env = min(1.0, dt / 0.008) * math.exp(-dt * (2.6 + idx * 0.35))
                tone = math.sin(TWO_PI * f * dt) + 0.25 * math.sin(TWO_PI * f * 2.0 * dt)
                pan = idx / max(1, len(freqs) - 1)
                sl += tone * env * (1.0 - 0.5 * pan)
                sr += tone * env * (0.5 + 0.5 * pan)
        left[i] = _soft_clip(sl * 0.34, 1.2)
        right[i] = _soft_clip(sr * 0.34, 1.2)
    return left, right


def _gen_score_zack_pulse(dur: float = 30.0) -> tuple[list[float], list[float]]:
    """Tight rhythmic marimba/pluck pulse + warm sub bass (Zack D. Films energy)."""
    n = int(SAMPLE_RATE * dur)
    left, right = [0.0] * n, [0.0] * n
    step_s = 0.25  # 120 BPM eighth notes
    notes = (220.0, 261.63, 329.63, 293.66, 220.0, 329.63, 392.0, 329.63)
    bass_notes = (55.0, 55.0, 65.41, 65.41, 49.0, 49.0, 55.0, 65.41)
    lp_l, lp_r = _OnePoleLP(2200.0), _OnePoleLP(2200.0)
    for i in range(n):
        t = i / SAMPLE_RATE
        step = int(t / step_s)
        lt = t - step * step_s
        pluck_f = notes[step % len(notes)]
        pluck_env = math.exp(-lt * 16.0)
        pluck = (
            math.sin(TWO_PI * pluck_f * lt) + 0.35 * math.sin(TWO_PI * pluck_f * 2.0 * lt)
        ) * pluck_env

        bar_step = int(t / 1.0) % len(bass_notes)
        bf = bass_notes[bar_step]
        b_env = 0.55 + 0.45 * math.exp(-(t % 0.5) * 9.0)
        sub = (math.sin(TWO_PI * bf * t) + 0.22 * math.sin(TWO_PI * bf * 2.0 * t)) * b_env

        fade = min(1.0, t / 0.5, (dur - t) / 0.5)
        pan_l = 0.72 if step % 2 == 0 else 0.45
        pan_r = 0.45 if step % 2 == 0 else 0.72
        left[i] = fade * lp_l.process(0.36 * sub + 0.42 * pluck * pan_l)
        right[i] = fade * lp_r.process(0.36 * sub + 0.42 * pluck * pan_r)
    return left, right


def _gen_score_fern_mystery(dur: float = 30.0) -> tuple[list[float], list[float]]:
    """Deep minor cinematic pad progression + slow breathing atmospheric swell."""
    n = int(SAMPLE_RATE * dur)
    left, right = [0.0] * n, [0.0] * n
    chords = (
        (110.0, 130.81, 164.81, 220.0),  # Am
        (87.31, 130.81, 174.61, 207.65),  # Fm/F
        (98.0, 123.47, 146.83, 196.0),  # G
        (82.41, 123.47, 164.81, 196.0),  # Em
    )
    lp_l, lp_r = _OnePoleLP(950.0), _OnePoleLP(980.0)
    for i in range(n):
        t = i / SAMPLE_RATE
        chord_idx = int(t / 7.5) % len(chords)
        chord_t = t % 7.5
        swell = 0.55 + 0.45 * math.sin(math.pi * (chord_t / 7.5))
        pad_l = pad_r = 0.0
        for j, f in enumerate(chords[chord_idx]):
            det = 1.0 + (j - 1.5) * 0.0024
            pad_l += math.sin(TWO_PI * f * det * t) + 0.18 * math.sin(TWO_PI * f * 0.5 * t)
            pad_r += math.sin(TWO_PI * f * (2.0 - det) * t) + 0.18 * math.sin(TWO_PI * f * 0.5 * t)
        drone = 0.25 * math.sin(TWO_PI * 55.0 * t)
        fade = min(1.0, t / 0.8, (dur - t) / 0.8)
        left[i] = fade * lp_l.process(0.18 * swell * pad_l + drone)
        right[i] = fade * lp_r.process(0.18 * swell * pad_r + drone)
    return left, right


def _gen_score_kurzgesagt_wonder(dur: float = 30.0) -> tuple[list[float], list[float]]:
    """Warm major-7th arpeggiated synth chords + bright harmonic shimmer."""
    n = int(SAMPLE_RATE * dur)
    left, right = [0.0] * n, [0.0] * n
    chords = (
        (261.63, 329.63, 392.0, 493.88),  # Cmaj7
        (220.0, 261.63, 329.63, 392.0),  # Am7
        (174.61, 220.0, 261.63, 329.63),  # Fmaj7
        (196.0, 246.94, 293.66, 392.0),  # G
    )
    arp_s = 0.25
    lp_l, lp_r = _OnePoleLP(2600.0), _OnePoleLP(2650.0)
    for i in range(n):
        t = i / SAMPLE_RATE
        chord = chords[int(t / 7.5) % len(chords)]
        arp_step = int(t / arp_s)
        lt = t - arp_step * arp_s
        af = chord[arp_step % 4]
        arp = (math.sin(TWO_PI * af * lt) + 0.2 * math.sin(TWO_PI * af * 2.0 * lt)) * math.exp(
            -lt * 10.0
        )
        pad = sum(math.sin(TWO_PI * (f * 0.5) * t) for f in chord[:3]) * 0.14
        shimmer = (
            math.sin(TWO_PI * chord[3] * 2.0 * t) * 0.04 * (0.5 + 0.5 * math.sin(TWO_PI * 0.2 * t))
        )
        fade = min(1.0, t / 0.6, (dur - t) / 0.6)
        left[i] = fade * lp_l.process(pad + shimmer + 0.34 * arp * (0.85 if arp_step % 2 else 0.55))
        right[i] = fade * lp_r.process(
            pad + shimmer + 0.34 * arp * (0.55 if arp_step % 2 else 0.85)
        )
    return left, right


def _gen_score_thriller_tension(dur: float = 30.0) -> tuple[list[float], list[float]]:
    """Suspenseful pulsing low strings/synth tension chord progression."""
    n = int(SAMPLE_RATE * dur)
    left, right = [0.0] * n, [0.0] * n
    lp_l, lp_r = _OnePoleLP(1100.0), _OnePoleLP(1120.0)
    roots = (55.0, 58.27, 51.91, 55.0)  # A1 -> Bb1 -> Ab1 -> A1
    for i in range(n):
        t = i / SAMPLE_RATE
        root = roots[int(t / 7.5) % len(roots)]
        pulse = 0.45 + 0.55 * (math.exp(-(t % 0.5) * 8.5))
        saw_like = (
            math.sin(TWO_PI * root * t)
            + 0.5 * math.sin(TWO_PI * root * 2.0 * t)
            + 0.25 * math.sin(TWO_PI * root * 3.0 * t)
            + 0.15 * math.sin(TWO_PI * root * 4.0 * t)
        ) * pulse
        tritone = (
            math.sin(TWO_PI * (root * 2.828) * t) * 0.18 * (0.6 + 0.4 * math.sin(TWO_PI * 0.3 * t))
        )
        tick = 0.0
        tick_t = t % 0.5
        if tick_t < 0.015:
            tick = math.sin(TWO_PI * 1750.0 * tick_t) * math.exp(-tick_t * 210.0) * 0.18
        fade = min(1.0, t / 0.6, (dur - t) / 0.6)
        left[i] = fade * lp_l.process(0.28 * saw_like + tritone + tick * 0.85)
        right[i] = fade * lp_r.process(0.28 * saw_like + tritone * 0.92 + tick)
    return left, right


def generate_pack(out_dir: Path, *, readonly: bool = False) -> dict[str, Any]:
    """Generate all 12 Foley WAVs, 4 score loops, and manifest.json into *out_dir*."""
    out_dir.mkdir(parents=True, exist_ok=True)
    specs: list[tuple[str, str, list[str], Any]] = [
        ("hook_riser.wav", "sfx", ["hook", "riser", "transition"], _gen_hook_riser),
        (
            "whoosh_fast.wav",
            "sfx",
            ["whoosh", "cut", "fast"],
            lambda: _gen_whoosh(0.42, 240.0, 3200.0, 102),
        ),
        (
            "whoosh_soft.wav",
            "sfx",
            ["whoosh", "soft", "reveal"],
            lambda: _gen_whoosh(0.75, 180.0, 1600.0, 103),
        ),
        ("impact_sub.wav", "sfx", ["impact", "sub", "twist"], _gen_impact_sub),
        ("ui_pop.wav", "sfx", ["ui", "pop", "caption"], _gen_ui_pop),
        ("ui_click.wav", "sfx", ["ui", "click", "tick"], _gen_ui_click),
        ("heartbeat_thud.wav", "sfx", ["tension", "heartbeat", "suspense"], _gen_heartbeat_thud),
        ("tension_tick.wav", "sfx", ["clock", "tick", "countdown"], _gen_tension_tick),
        ("glitch_burst.wav", "sfx", ["glitch", "tech", "error"], _gen_glitch_burst),
        ("reveal_chime.wav", "sfx", ["chime", "reveal", "wonder"], _gen_reveal_chime),
        (
            "swoosh_cut.wav",
            "sfx",
            ["swoosh", "cut", "camera"],
            lambda: _gen_whoosh(0.28, 420.0, 4600.0, 111),
        ),
        ("bass_drop.wav", "sfx", ["drop", "bass", "climax"], _gen_bass_drop),
        ("score_zack_pulse.wav", "score", ["zack_3d", "pulse", "loop"], _gen_score_zack_pulse),
        (
            "score_fern_mystery.wav",
            "score",
            ["fern_mystery", "dark", "loop"],
            _gen_score_fern_mystery,
        ),
        (
            "score_kurzgesagt_wonder.wav",
            "score",
            ["kurzgesagt_visual", "wonder", "loop"],
            _gen_score_kurzgesagt_wonder,
        ),
        (
            "score_thriller_tension.wav",
            "score",
            ["cinematic_thriller", "tension", "loop"],
            _gen_score_thriller_tension,
        ),
    ]

    assets: dict[str, dict[str, Any]] = {}
    for filename, kind, tags, fn in specs:
        left, right = fn()
        target = out_dir / filename
        sha256, duration_s = _write_stereo_wav(target, left, right)
        if readonly:
            os.chmod(target, 0o444)
        key = target.stem
        assets[key] = {
            "id": key,
            "filename": filename,
            "kind": kind,
            "tags": tags,
            "duration_s": duration_s,
            "sample_rate": SAMPLE_RATE,
            "channels": 2,
            "sha256": sha256,
            "license": "CC0-1.0",
            "commercial_cleared": True,
            "content_id_claim_free": True,
        }

    manifest: dict[str, Any] = {
        "schema_version": 1,
        "pack_id": "vi-cinema-cc0-foley-v1",
        "license": "CC0-1.0",
        "sample_rate": SAMPLE_RATE,
        "channels": 2,
        "count": len(assets),
        "assets": assets,
    }
    manifest_path = out_dir / "manifest.json"
    tmp_manifest = out_dir / "manifest.json.tmp"
    tmp_manifest.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(tmp_manifest, manifest_path)
    if readonly:
        os.chmod(manifest_path, 0o444)
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Generate offline CC0-1.0 Studio Foley & Score Pack"
    )
    parser.add_argument("--out-dir", type=Path, default=Path("data/sfx-pack"))
    parser.add_argument("--readonly", action="store_true", help="Chmod generated files 0444")
    args = parser.parse_args(argv)

    manifest = generate_pack(args.out_dir, readonly=args.readonly)
    print(f"OK [CC0-1.0]: Generated {manifest['count']} WAV assets in {args.out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
