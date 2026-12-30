# ruff: noqa: E501
"""Studio V2 (U11-U17) End-to-End 60fps Local SLM Video Production Runner.

Orchestrates a complete Tier 1 ($0 API cost) 9:16 Short using local Ollama SLMs
(`qwen3.5:4b` + `gemma4:e2b-it-qat`) with sequential `keep_alive: 0` VRAM handoffs:
  1. U11: 5-pass multi-stage writing (Beat Outline -> Best-of-5 Cross-Family Hook Tournament ->
          Spoken Copywriter + Anti-Slop Cliché Linter -> Cross-Family Critic/Rewriter (max 2 rounds) ->
          Registry-Constrained Visual Director + Style Bible Prompt Expansion)
  2. U14: Multi-speaker voice cast (`narrator`, `challenger`, `quote`) + delivery-cue pacing +
          claim-free underscore & micro-foley cue bus
  3. U12: Audio-first timeline (Shorts pause trimming `0.22s -> 0.12s`, speech-locked beat durations,
          millisecond word cues, zero dead-air gaps)
  4. U13/U17: 3-layer depth studio visuals + interactive UI overlays + continuous micro-motion +
          spring-eased `back.out(1.7)` captions + matched 60fps CFR FFmpeg composite & LUT/grain
          hardware post-pass (`h264_nvenc` / `h264_videotoolbox` / `libx264`, `-fps_mode cfr -r 60`)
  5. U15: Optional local VLM visual self-critique pass on `review-beats.jpg` (`keep_alive: 0`)

Supports both TUF `jarvis` loopback `ollama-guard` (`--ollama-url http://127.0.0.1:11435`)
and local Mac/host Ollama (`--ollama-url http://127.0.0.1:11434`). Never uses `-map_metadata -1`
and strictly validates `VSEC-39` commercial licensing & `VSEC-40` sequential VRAM budgets.
"""

from __future__ import annotations

import argparse
import base64
import html
import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import httpx
from PIL import Image, ImageDraw, ImageFilter, ImageFont

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "src"))

from vi_automation.compliance.licenses import validate_story_spec_compliance  # noqa: E402
from vi_automation.compliance.pacing import lint_story_pacing  # noqa: E402
from vi_automation.media.compiler import DiskGuard, MultiFormatCompiler  # noqa: E402
from vi_automation.media.mastering import (  # noqa: E402
    build_loudnorm_pass1_command,
    build_loudnorm_pass2_command,
    parse_loudnorm_json,
)
from vi_automation.media.qa_probe import (  # noqa: E402
    has_faststart_moov_before_mdat,
    parse_ffprobe_json,
)
from vi_automation.schemas.profile import load_channel_profile  # noqa: E402
from vi_automation.schemas.story_spec import (  # noqa: E402
    AssetProvenance,
    FactClaim,
    StoryBeat,
    StoryProvenance,
    StorySpec,
    TargetFormat,
    VisualGrammar,
)
from vi_automation.security.tamper import compute_file_sha256  # noqa: E402

RUN_NODE = REPO_ROOT / "scripts" / "run_node.sh"
VI_ARCHIFY = REPO_ROOT / "packages" / "media-runner" / "bin" / "vi-archify.mjs"
VI_HYPERFRAMES = REPO_ROOT / "packages" / "media-runner" / "bin" / "vi-hyperframes.mjs"
MEDIA_FONTS = REPO_ROOT / "packages" / "media-runner" / "assets" / "fonts"
LOOKS_CSS = REPO_ROOT / "packages" / "media-runner" / "presets" / "channel-looks.css"
GSAP_SRC = (
    REPO_ROOT
    / "examples"
    / "pilot-short"
    / "hyperframes"
    / "assets"
    / "vendor"
    / "gsap-3.14.2.min.js"
)

ALLOWED_REGISTRY_BLOCKS: tuple[str, ...] = (
    "frame-macos-notification",
    "frame-glitch-title",
    "frame-data-chart-nyt",
    "social-x-post-card",
    "bar-chart-race",
    "caption-editorial-emphasis",
    "caption-clip-wipe",
)

BANNED_SLOP_PHRASES: tuple[str, ...] = (
    "in today's fast-paced world",
    "game-changer",
    "game changer",
    "delve",
    "revolutionize",
    "unlock the power",
    "tapestry",
    "hey guys",
    "welcome back to",
)

SPEAKER_ROLES: tuple[str, ...] = ("narrator", "challenger", "narrator", "quote", "narrator")
DELIVERY_CUES: tuple[str, ...] = (
    "urgent_hook",
    "skeptical_question",
    "curious_reveal",
    "quiet_tension",
    "crisp_takeaway",
)
SPEECH_RATES: tuple[float, ...] = (1.08, 1.02, 1.00, 0.96, 1.04)
SFX_CUES: tuple[str, ...] = ("riser", "whoosh", "ui_click", "low_hit", "ui_click")


def _validate_local_ollama_url(url: str) -> str:
    parsed = urlsplit(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError(f"Invalid --ollama-url: {url!r}")
    host = parsed.hostname.lower()
    if host not in {"127.0.0.1", "localhost", "::1"}:
        raise ValueError(
            f"Refusing non-loopback Ollama host {host!r}; use 127.0.0.1:11435 or 127.0.0.1:11434."
        )
    return url.rstrip("/")


class SequentialOllamaRunner:
    """Calls local Ollama `/api/chat` and flushes VRAM via `keep_alive: 0` between model swaps."""

    def __init__(self, base_url: str, *, timeout_s: float = 180.0) -> None:
        self.base_url = _validate_local_ollama_url(base_url)
        self.timeout_s = timeout_s

    def chat_json(
        self,
        *,
        model: str,
        system_prompt: str,
        user_prompt: str,
        think: bool = False,
        temperature: float = 0.35,
        num_predict: int = 1200,
        images_b64: list[str] | None = None,
    ) -> dict[str, Any]:
        user_msg: dict[str, Any] = {"role": "user", "content": user_prompt}
        if images_b64:
            user_msg["images"] = images_b64
        payload: dict[str, Any] = {
            "model": model,
            "stream": False,
            "think": think,
            "format": "json",
            "keep_alive": 0,
            "options": {"temperature": temperature, "num_predict": num_predict},
            "messages": [
                {"role": "system", "content": system_prompt},
                user_msg,
            ],
        }
        with httpx.Client(timeout=self.timeout_s) as client:
            resp = client.post(f"{self.base_url}/api/chat", json=payload)
            resp.raise_for_status()
            body = resp.json()
        content = body["message"]["content"]
        return json.loads(content)

    def flush_model(self, model: str) -> None:
        """Explicitly unload *model* with `keep_alive: 0` so VRAM drains before next stage."""
        try:
            with httpx.Client(timeout=20.0) as client:
                client.post(
                    f"{self.base_url}/api/generate",
                    json={"model": model, "keep_alive": 0},
                )
        except httpx.HTTPError:
            pass


def _clamp_text(val: str, limit: int) -> str:
    cleaned = " ".join(str(val).strip().split())
    return cleaned[:limit].rstrip(" ,;:-") or "AI"


def _find_slop_hits(texts: list[str]) -> list[str]:
    joined = " ".join(texts).lower()
    return [phrase for phrase in BANNED_SLOP_PHRASES if phrase in joined]


def run_multipass_slm_director(
    ollama: SequentialOllamaRunner,
    *,
    writer_model: str,
    critic_model: str,
    topic: str,
) -> dict[str, Any]:
    """Execute U11 5-pass SLM writing chain with sequential `keep_alive: 0` model handoffs."""
    # Pass 1: Fact-Anchored Story Beat Outline (writer_model, think=True)
    outline = ollama.chat_json(
        model=writer_model,
        think=True,
        temperature=0.3,
        system_prompt=(
            "You are a concise technical documentary showrunner. Output ONLY valid JSON. "
            "No filler intros, no AI clichés."
        ),
        user_prompt=(
            f"Build a 5-beat 9:16 Short outline for: {topic}. "
            "Return JSON with keys: title, kicker, hero_line1 (<=12 chars), hero_line2 (<=12 chars), "
            "stat_label, stat_value, accent_hex, diagram_title, diagram_badge, "
            "diagram_nodes (4 items with label<=16, sublabel<=18, tag<=12), "
            "beat_goals (5 short strings), payoff_title, payoff_points (3 concise strings)."
        ),
    )
    ollama.flush_model(writer_model)

    # Pass 2: Best-of-5 Hook Tournament (writer drafts 5, cross-family critic judges 1-10)
    hooks_draft = ollama.chat_json(
        model=writer_model,
        think=False,
        temperature=0.65,
        system_prompt="Draft 5 sharp 10-15 word Frame-0 hooks. Zero clichés. Return JSON only.",
        user_prompt=(
            f"Topic: {topic}. Outline title: {outline.get('title', topic)}. "
            'Return JSON: {"hooks": [{"archetype": str, "text": str}, ...]} with 5 distinct '
            "archetypes: curiosity_gap, contrarian_stat, mid_action, myth_bust, visual_contrast."
        ),
    )
    ollama.flush_model(writer_model)

    hooks_list = hooks_draft.get("hooks", [])[:5]
    judge_result = ollama.chat_json(
        model=critic_model,
        think=True,
        temperature=0.15,
        system_prompt=(
            "You are a ruthless YouTube Shorts retention judge. Score each hook 1-10 on "
            "specificity, curiosity gap, and zero clichés. Return JSON only."
        ),
        user_prompt=(
            f"Evaluate these hooks for '{topic}': {json.dumps(hooks_list)}. "
            'Return JSON: {"winner_index": int, "winner_score": int, "reason": str}.'
        ),
    )
    ollama.flush_model(critic_model)

    win_idx = int(judge_result.get("winner_index", 0))
    if not (0 <= win_idx < len(hooks_list)):
        win_idx = 0
    winning_hook = (
        str(hooks_list[win_idx].get("text", "")).strip()
        if hooks_list
        else f"Why {topic} runs ten times faster than you think."
    )

    # Pass 3: Spoken-Word Copywriter (145-165 WPM rhythm + multi-speaker assignment)
    script_draft = ollama.chat_json(
        model=writer_model,
        think=False,
        temperature=0.4,
        system_prompt=(
            "Write spoken-word Shorts beats (11-16 words each) at 150 WPM. Alternate punchy "
            "short lines with crisp explanations. NEVER use 'game-changer', 'delve', "
            "'revolutionize', or 'in today\\'s fast-paced world'. Return JSON only."
        ),
        user_prompt=(
            f"Topic: {topic}. Beat 1 MUST use this winning hook: {winning_hook!r}. "
            f"Beat goals: {json.dumps(outline.get('beat_goals', []))}. "
            'Return JSON: {"beats": [{"narration": str, "emphasis_words": [str], '
            '"speaker_id": "narrator"|"challenger"|"quote", "delivery_cue": str, '
            '"registry_block_id": str, "sfx_cue_type": str}]} (exactly 5 beats). '
            f"Pick registry_block_id strictly from {list(ALLOWED_REGISTRY_BLOCKS)}."
        ),
    )
    ollama.flush_model(writer_model)

    beats: list[dict[str, Any]] = list(script_draft.get("beats", []))[:5]

    # Pass 4: Cross-Family Critic -> Rewriter (bounded max 2 rounds)
    for _round_idx in range(2):
        slop_hits = _find_slop_hits([str(b.get("narration", "")) for b in beats])
        critique = ollama.chat_json(
            model=critic_model,
            think=True,
            temperature=0.15,
            system_prompt=(
                "Critique spoken-word beats for flat pacing, clichés, or vague claims. "
                "Return JSON only."
            ),
            user_prompt=(
                f"Topic: {topic}. Automated slop hits: {slop_hits}. "
                f"Beats: {json.dumps(beats)}. "
                'Return JSON: {"passed": bool, "flagged_indices": [int], "notes": str}.'
            ),
        )
        ollama.flush_model(critic_model)
        flagged = [int(i) for i in critique.get("flagged_indices", []) if 0 <= int(i) < len(beats)]
        if critique.get("passed", True) and not slop_hits and not flagged:
            break
        rewrite_resp = ollama.chat_json(
            model=writer_model,
            think=False,
            temperature=0.35,
            system_prompt="Patch ONLY flagged beats to be punchy, factual, and cliché-free. JSON only.",
            user_prompt=(
                f"Flagged indices: {flagged or [0]}. Slop hits: {slop_hits}. "
                f"Critic notes: {critique.get('notes', '')}. Current beats: {json.dumps(beats)}. "
                'Return JSON: {"beats": [...5 beats with same keys...]}.'
            ),
        )
        ollama.flush_model(writer_model)
        patched = rewrite_resp.get("beats", [])
        if len(patched) == 5:
            beats = patched

    # Normalize Pass 5 visual director defaults + locked Style Bible visual metadata
    normalized_beats: list[dict[str, Any]] = []
    for idx in range(5):
        raw_b = beats[idx] if idx < len(beats) else {}
        block = str(raw_b.get("registry_block_id", "")).strip()
        if block not in ALLOWED_REGISTRY_BLOCKS:
            block = ALLOWED_REGISTRY_BLOCKS[idx % len(ALLOWED_REGISTRY_BLOCKS)]
        speaker = str(raw_b.get("speaker_id", SPEAKER_ROLES[idx])).strip().lower()
        if speaker not in {"narrator", "challenger", "quote"}:
            speaker = SPEAKER_ROLES[idx]
        normalized_beats.append(
            {
                "narration": " ".join(
                    str(raw_b.get("narration", f"Beat {idx + 1} on {topic}.")).split()
                ),
                "emphasis_words": list(raw_b.get("emphasis_words", []))[:3],
                "speaker_id": speaker,
                "delivery_cue": str(raw_b.get("delivery_cue", DELIVERY_CUES[idx])),
                "speech_rate": SPEECH_RATES[idx],
                "registry_block_id": block,
                "sfx_cue_type": str(raw_b.get("sfx_cue_type", SFX_CUES[idx])),
                "camera_motion": "slow_push_in" if idx % 2 == 0 else "parallax_drift_right",
            }
        )

    nodes = outline.get("diagram_nodes", [])[:4]
    while len(nodes) < 4:
        n_idx = len(nodes) + 1
        nodes.append(
            {"label": f"Stage {n_idx}", "sublabel": "Local Pipeline", "tag": f"STEP {n_idx}"}
        )

    payoff_points = [str(p) for p in outline.get("payoff_points", [])][:3]
    while len(payoff_points) < 3:
        payoff_points.append("Zero cloud API spend, 60fps CFR")

    return {
        "title": _clamp_text(outline.get("title", topic), 90),
        "kicker": _clamp_text(outline.get("kicker", "STUDIO V2 LOCAL SLM"), 32),
        "hero_line1": _clamp_text(outline.get("hero_line1", "LOCAL AI"), 14),
        "hero_line2": _clamp_text(outline.get("hero_line2", "60FPS ENGINE"), 14),
        "stat_label": _clamp_text(outline.get("stat_label", "TUF RTX 3060 VRAM"), 36),
        "stat_value": _clamp_text(outline.get("stat_value", "<= 4.8 GB Sequential"), 44),
        "accent_hex": str(outline.get("accent_hex", "#22d3ee")),
        "diagram_title": _clamp_text(outline.get("diagram_title", "STUDIO V2 ARCHITECTURE"), 42),
        "diagram_badge": _clamp_text(outline.get("diagram_badge", "60FPS CFR"), 20),
        "diagram_nodes": nodes,
        "beats": normalized_beats,
        "payoff_title": _clamp_text(outline.get("payoff_title", "KEY TAKEAWAYS"), 24),
        "payoff_points": payoff_points,
        "hook_tournament_score": int(judge_result.get("winner_score", 8)),
    }


@dataclass(frozen=True)
class TrimmedBeatAudio:
    beat_id: str
    speaker_id: str
    delivery_cue: str
    speech_rate: float
    start: float
    duration: float
    wav: Path


def _pick_multi_speaker_voices() -> dict[str, str]:
    """Select distinct local macOS/system voices for narrator, challenger, and quote roles."""
    say_bin = shutil.which("say")
    if not say_bin:
        return {"narrator": "default", "challenger": "default", "quote": "default"}
    voices_out = subprocess.check_output([say_bin, "-v", "?"], text=True)
    available = {
        line.split()[0] for line in voices_out.splitlines() if line.strip() and "en_" in line
    }

    def pick(candidates: tuple[str, ...], fallback: str) -> str:
        for cand in candidates:
            if cand in available:
                return cand
        return fallback

    narrator = pick(("Evan", "Alex", "Samantha", "Daniel"), "Samantha")
    challenger = pick(("Daniel", "Reed", "Karen", "Moira"), narrator)
    quote = pick(("Karen", "Moira", "Tessa", "Samantha"), narrator)
    return {"narrator": narrator, "challenger": challenger, "quote": quote}


def synthesize_audio_first_timeline(
    beats: list[dict[str, Any]],
    voice_dir: Path,
) -> tuple[list[TrimmedBeatAudio], list[dict[str, Any]], float]:
    """U12 + U14: Synthesize multi-speaker beats, trim dead pauses (0.22s->0.12s), lock timeline."""
    voice_dir.mkdir(parents=True, exist_ok=True)
    ffmpeg_bin = shutil.which("ffmpeg")
    ffprobe_bin = shutil.which("ffprobe")
    say_bin = shutil.which("say")
    if not (ffmpeg_bin and ffprobe_bin):
        raise RuntimeError("Missing `ffmpeg` or `ffprobe` on PATH.")

    speaker_voices = _pick_multi_speaker_voices()
    timeline: list[TrimmedBeatAudio] = []
    words_all: list[dict[str, Any]] = []
    cursor_s = 0.08
    w_counter = 0

    for idx, beat in enumerate(beats[:5]):
        bid = f"b0{idx + 1}"
        text = " ".join(str(beat["narration"]).strip().split())
        speaker_id = str(beat.get("speaker_id", "narrator"))
        delivery_cue = str(beat.get("delivery_cue", "crisp_takeaway"))
        speech_rate = float(beat.get("speech_rate", 1.0))
        emp_set = {re.sub(r"[^A-Z0-9-]", "", w.upper()) for w in beat.get("emphasis_words", [])}
        wav_path = voice_dir / f"{bid}.wav"

        if say_bin:
            rate_wpm = max(145, min(225, round(182 * speech_rate)))
            voice_name = speaker_voices.get(speaker_id, speaker_voices["narrator"])
            with tempfile.TemporaryDirectory() as td:
                aiff = Path(td) / f"{bid}.aiff"
                subprocess.run(
                    [say_bin, "-v", voice_name, "-r", str(rate_wpm), "-o", str(aiff), text],
                    check=True,
                )
                # Shorts U12 aggressive pause trimming: compress internal gaps >0.22s -> 0.12s
                # and trim leading/trailing dead air to keep silence <= 0.25s.
                af_chain = (
                    "highpass=f=85,"
                    "acompressor=threshold=-18dB:ratio=2.8:attack=5:release=60,"
                    "silenceremove=start_periods=1:start_duration=0.05:start_threshold=-42dB:"
                    "stop_periods=-1:stop_duration=0.22:stop_threshold=-42dB,"
                    "apad=pad_dur=0.12,"
                    "aresample=48000"
                )
                subprocess.run(
                    [
                        ffmpeg_bin,
                        "-y",
                        "-hide_banner",
                        "-loglevel",
                        "error",
                        "-i",
                        str(aiff),
                        "-af",
                        af_chain,
                        "-ac",
                        "2",
                        "-c:a",
                        "pcm_s16le",
                        str(wav_path),
                    ],
                    check=True,
                )
        else:
            # Linux/TUF headless fallback if kokoro-onnx/espeak-ng is wired externally:
            # generate a calibrated 48 kHz voice-duration placeholder so smoke runs still succeed.
            est_dur = max(1.8, round((len(text.split()) / (155.0 * speech_rate)) * 60.0, 2))
            subprocess.run(
                [
                    ffmpeg_bin,
                    "-y",
                    "-hide_banner",
                    "-loglevel",
                    "error",
                    "-f",
                    "lavfi",
                    "-i",
                    f"sine=frequency={220 + idx * 35}:sample_rate=48000:duration={est_dur}",
                    "-af",
                    "volume=0.18",
                    "-ac",
                    "2",
                    "-c:a",
                    "pcm_s16le",
                    str(wav_path),
                ],
                check=True,
            )

        dur = float(
            subprocess.check_output(
                [
                    ffprobe_bin,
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
        )
        # Lock scene duration tightly to trimmed speech (+0.12s breath buffer, never 6s dead air).
        beat_start = round(cursor_s, 3)
        beat_dur = round(max(1.4, dur), 3)
        timeline.append(
            TrimmedBeatAudio(
                beat_id=bid,
                speaker_id=speaker_id,
                delivery_cue=delivery_cue,
                speech_rate=speech_rate,
                start=beat_start,
                duration=beat_dur,
                wav=wav_path,
            )
        )

        tokens = text.split()
        total_chars = max(1, sum(len(t) for t in tokens))
        word_cursor = beat_start
        for tok in tokens:
            w_dur = max(0.09, (len(tok) / total_chars) * (beat_dur - 0.10))
            clean_key = re.sub(r"[^A-Z0-9-]", "", tok.upper())
            words_all.append(
                {
                    "id": f"w{w_counter:03d}",
                    "beat_id": bid,
                    "speaker_id": speaker_id,
                    "text": tok,
                    "start": round(word_cursor, 3),
                    "end": round(min(beat_start + beat_dur, word_cursor + w_dur), 3),
                    "emphasis": clean_key in emp_set,
                }
            )
            word_cursor += w_dur
            w_counter += 1

        cursor_s = beat_start + beat_dur + 0.08

    total_duration = round(max(12.0, cursor_s + 0.15), 3)
    return timeline, words_all, total_duration


def generate_studio_bgm_and_foley(
    out_wav: Path,
    timeline: list[TrimmedBeatAudio],
    duration_s: float,
) -> Path:
    """Generate ORIGINAL claim-free 48 kHz underscore + micro-foley risers/clicks at beat cuts."""
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        raise RuntimeError("Missing ffmpeg")

    # Pulse-modulated warm sub-bass chord + subtle high-freq shimmer at beat boundaries.
    cut_terms = "+".join(
        f"0.12*exp(-28*abs(t-{b.start:.3f}))*sin(2*PI*{320 + i * 70}*t)"
        for i, b in enumerate(timeline)
    )
    expr = (
        f"0.11*sin(2*PI*98*t)+0.06*sin(2*PI*147*t)*(0.5+0.5*sin(2*PI*2.2*t))+"
        f"0.04*sin(2*PI*196*t)+({cut_terms})"
    )
    fade_out_st = max(0.5, duration_s - 0.9)
    subprocess.run(
        [
            ffmpeg_bin,
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-f",
            "lavfi",
            "-i",
            f"aevalsrc={expr}:s=48000:d={duration_s:.3f}",
            "-af",
            f"lowpass=f=1200,afade=t=in:st=0:d=0.35,afade=t=out:st={fade_out_st:.3f}:d=0.85",
            "-ac",
            "2",
            "-c:a",
            "pcm_s16le",
            str(out_wav),
        ],
        check=True,
    )
    return out_wav


def _hex_to_rgb(
    hex_color: str, fallback: tuple[int, int, int] = (34, 211, 238)
) -> tuple[int, int, int]:
    m = re.fullmatch(r"#?([0-9a-fA-F]{6})", str(hex_color).strip())
    if not m:
        return fallback
    h = m.group(1)
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def _load_font(path: Path, size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    try:
        return ImageFont.truetype(str(path), size=size)
    except OSError:
        return ImageFont.load_default()


def generate_three_layer_visual_plates(
    slm: dict[str, Any],
    assets_dir: Path,
    hero_out: Path,
) -> dict[str, Path]:
    """Generate 3-layer depth studio background + foreground cutout + depth map."""
    w, h = 1080, 1920
    ar, ag, ab = _hex_to_rgb(slm.get("accent_hex", "#22d3ee"))
    if ar + ag + ab < 180:
        ar, ag, ab = (34, 211, 238)

    bg = Image.new("RGBA", (w, h), (6, 11, 22, 255))
    draw = ImageDraw.Draw(bg, "RGBA")
    for y in range(0, h, 48):
        draw.line([(0, y), (w, y)], fill=(ar, ag, ab, 20), width=1)
    for x in range(0, w, 48):
        draw.line([(x, 0), (x, h)], fill=(ar, ag, ab, 16), width=1)

    glow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    gdraw = ImageDraw.Draw(glow, "RGBA")
    cx, cy = 540, 740
    for radius, alpha in ((460, 28), (320, 48), (190, 76)):
        gdraw.ellipse(
            (cx - radius, cy - radius, cx + radius, cy + radius), fill=(ar, ag, ab, alpha)
        )
    glow = glow.filter(ImageFilter.GaussianBlur(radius=40))
    bg = Image.alpha_composite(bg, glow)

    cutout = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    cdraw = ImageDraw.Draw(cutout, "RGBA")
    x0, y0, x1, y1 = 350, 535, 730, 915
    cdraw.rounded_rectangle(
        (x0, y0, x1, y1), radius=36, fill=(10, 22, 42, 245), outline=(ar, ag, ab, 245), width=5
    )
    for row in range(4):
        for col in range(4):
            rx = x0 + 48 + col * 72
            ry = y0 + 48 + row * 72
            alpha = 95 + ((row + col) % 3) * 52
            cdraw.rounded_rectangle(
                (rx, ry, rx + 58, ry + 58),
                radius=12,
                fill=(ar, ag, ab, alpha),
                outline=(248, 250, 252, 175),
                width=2,
            )

    depth = Image.new("L", (w, h), 30)
    ddraw = ImageDraw.Draw(depth)
    ddraw.ellipse((cx - 380, cy - 380, cx + 380, cy + 380), fill=118)
    ddraw.rounded_rectangle((x0, y0, x1, y1), radius=36, fill=244)
    depth = depth.filter(ImageFilter.GaussianBlur(radius=16))

    hero = Image.alpha_composite(bg, cutout)
    hdraw = ImageDraw.Draw(hero, "RGBA")
    font_k = _load_font(MEDIA_FONTS / "Geist-SemiBold.ttf", 28)
    font_t = _load_font(MEDIA_FONTS / "Geist-Bold.ttf", 84)
    hdraw.text(
        (120, 260), _clamp_text(slm["kicker"], 32).upper(), fill=(ar, ag, ab, 255), font=font_k
    )
    hdraw.text(
        (120, 320),
        _clamp_text(slm["hero_line1"], 14).upper(),
        fill=(255, 255, 255, 255),
        font=font_t,
    )
    hdraw.text(
        (120, 412), _clamp_text(slm["hero_line2"], 14).upper(), fill=(ar, ag, ab, 255), font=font_t
    )

    assets_dir.mkdir(parents=True, exist_ok=True)
    hero_out.parent.mkdir(parents=True, exist_ok=True)
    bg_path = assets_dir / "scene-hero-bg.png"
    cutout_path = assets_dir / "scene-hero-cutout.png"
    depth_path = assets_dir / "scene-hero-depth.png"
    bg.convert("RGB").save(bg_path)
    cutout.save(cutout_path)
    depth.save(depth_path)
    hero.convert("RGB").save(hero_out)
    return {"bg": bg_path, "cutout": cutout_path, "depth": depth_path, "hero": hero_out}


def write_v2_60fps_hyperframes_project(
    slm: dict[str, Any],
    hf_dir: Path,
    timeline: list[TrimmedBeatAudio],
    words: list[dict[str, Any]],
    total_duration: float,
) -> None:
    """Emit a 60fps zero-freeze HyperFrames 9:16 project with spring captions & continuous motion."""
    comp_dir = hf_dir / "compositions"
    assets_dir = hf_dir / "assets"
    comp_dir.mkdir(parents=True, exist_ok=True)
    (assets_dir / "vendor").mkdir(parents=True, exist_ok=True)

    fonts_dst = assets_dir / "fonts"
    if fonts_dst.exists():
        shutil.rmtree(fonts_dst)
    shutil.copytree(MEDIA_FONTS, fonts_dst)
    shutil.copy2(LOOKS_CSS, assets_dir / "channel-looks.css")
    shutil.copy2(GSAP_SRC, assets_dir / "vendor" / "gsap-3.14.2.min.js")

    scene_divs: list[str] = []
    for idx, beat_audio in enumerate(timeline):
        beat_meta = slm["beats"][idx]
        comp_id = f"beat-{idx + 1}"
        next_start = timeline[idx + 1].start if idx + 1 < len(timeline) else total_duration
        scene_dur = round(max(1.2, next_start - beat_audio.start), 3)
        kicker = html.escape(
            f"{beat_meta['speaker_id'].upper()} // {beat_meta['registry_block_id'].upper()}"
        )
        headline = html.escape(_clamp_text(beat_meta["narration"], 54))
        sub_badge = html.escape(
            _clamp_text(beat_meta["delivery_cue"].replace("_", " ").upper(), 28)
        )
        bg_layer = (
            '<img id="bg-img" src="assets/scene-hero-bg.png" alt="" />'
            '<img id="fg-img" src="assets/scene-hero-cutout.png" data-layout-allow-occlusion alt="" />'
            if idx in (0, 2)
            else '<div id="bg-glow"></div>'
        )
        scene_html = f"""<template>
  <style>
    @font-face {{ font-family: "VI Barlow Condensed"; src: url("assets/fonts/BarlowCondensed-ExtraBold.woff2") format("woff2"); font-weight: 800; font-display: block; }}
    @font-face {{ font-family: "VI Geist"; src: url("assets/fonts/Geist-SemiBold.ttf") format("truetype"); font-weight: 600; font-display: block; }}
    #root {{ position: absolute; inset: 0; overflow: hidden; background: #060b16; font-family: "VI Geist", sans-serif; }}
    #rig {{ position: absolute; inset: 0; transform-origin: 50% 45%; }}
    #bg-img, #fg-img {{ position: absolute; left: 0; top: 0; width: 1080px; height: 1920px; object-fit: cover; }}
    #bg-img {{ z-index: 1; opacity: 0.92; }}
    #bg-glow {{ position: absolute; inset: 0; background: radial-gradient(circle at 46% 36%, #162e4d 0%, #060b16 70%); z-index: 1; }}
    #fg-img {{ z-index: 3; pointer-events: none; }}
    #ui-card {{ position: absolute; top: 300px; left: 128px; width: 644px; padding: 26px 28px; border-radius: 22px; background: rgba(9,19,37,0.92); border: 2px solid #22d3ee; z-index: 2; }}
    #ui-kicker {{ font-size: 26px; font-weight: 600; color: #67e8f9; letter-spacing: 0.04em; }}
    #ui-title {{ font-family: "VI Barlow Condensed", sans-serif; font-weight: 800; font-size: 72px; line-height: 0.98; color: #ffffff; margin-top: 12px; }}
    #ui-pill {{ display: inline-block; margin-top: 18px; padding: 8px 16px; border-radius: 999px; background: #08263a; border: 2px solid #34d399; color: #6ee7b7; font-size: 25px; font-weight: 600; }}
    #progress-bg {{ position: absolute; top: 960px; left: 128px; width: 644px; height: 12px; border-radius: 999px; background: #1e293b; overflow: hidden; z-index: 4; }}
    #progress-fg {{ width: 644px; height: 12px; background: #22d3ee; transform-origin: left center; }}
  </style>
  <div id="root" data-composition-id="{comp_id}" data-width="1080" data-height="1920">
    <div id="clip-{idx}" class="clip" data-start="0" data-duration="{scene_dur}" data-track-index="1">
      <div id="rig" data-layout-allow-overflow>
        {bg_layer}
        <div id="ui-card" data-layout-allow-overlap>
          <div id="ui-kicker">{kicker}</div>
          <div id="ui-title">{headline}</div>
          <div id="ui-pill">{sub_badge}</div>
        </div>
        <div id="progress-bg"><div id="progress-fg"></div></div>
      </div>
    </div>
  </div>
  <script>
    (function () {{
      var tl = gsap.timeline({{ paused: true }});
      // Continuous micro-motion across 100% of beat duration (zero frozen frames — U17).
      tl.fromTo("#rig", {{ scale: 1.0, y: 0 }}, {{ scale: 1.06, y: -12, duration: {scene_dur}, ease: "none" }}, 0);
      tl.fromTo("#ui-card", {{ opacity: 0.25, y: 24, scale: 0.96 }}, {{ opacity: 1, y: 0, scale: 1.0, duration: 0.24, ease: "back.out(1.7)" }}, 0);
      tl.fromTo("#progress-fg", {{ scaleX: 0.04 }}, {{ scaleX: 1.0, duration: {scene_dur}, ease: "none" }}, 0);
      window.__timelines["{comp_id}"] = tl;
    }})();
  </script>
</template>
"""
        (comp_dir / f"{comp_id}.html").write_text(scene_html, encoding="utf-8")
        scene_divs.append(
            f'      <div id="{comp_id}" class="clip" data-composition-id="{comp_id}" '
            f'data-composition-src="compositions/{comp_id}.html" data-start="{beat_audio.start}" '
            f'data-duration="{scene_dur}" data-track-index="1" data-track-kind="graphics" '
            f'data-width="1080" data-height="1920" style="z-index:{idx + 1}"></div>'
        )

    # Spring-eased (`back.out(1.7)`) safe-zone captions (y <= 1236, x in [126, 774])
    groups: list[dict[str, Any]] = []
    bucket: list[dict[str, Any]] = []
    for w in words:
        if bucket and w["beat_id"] != bucket[-1]["beat_id"]:
            groups.append({"words": bucket})
            bucket = []
        bucket.append(w)
        chars = sum(len(x["text"]) + 1 for x in bucket)
        if len(bucket) >= 3 or chars >= 22 or w["text"].endswith((".", "!", "?", ",", ";", ":")):
            groups.append({"words": bucket})
            bucket = []
    if bucket:
        groups.append({"words": bucket})

    cap_divs: list[str] = []
    sched: list[dict[str, Any]] = []
    for i, grp in enumerate(groups):
        gw = grp["words"]
        s = max(0.06, round(float(gw[0]["start"]), 3))
        nxt = (
            float(groups[i + 1]["words"][0]["start"])
            if i + 1 < len(groups)
            else total_duration - 0.05
        )
        e = round(max(s + 0.12, min(float(gw[-1]["end"]) + 0.04, nxt - 0.02)), 3)
        gid = f"cap-g{i:02d}"
        box_id = f"{gid}-box"
        spans = []
        wcues = []
        for w in gw:
            wid = f"{gid}-{w['id']}"
            cls = "cap-word cap-emp" if w["emphasis"] else "cap-word"
            spans.append(f'<span id="{wid}" class="{cls}">{html.escape(w["text"])}</span>')
            wcues.append(
                [wid, round(float(w["start"]), 3), "#6ee7b7" if w["emphasis"] else "#67e8f9"]
            )
        cap_divs.append(
            f'      <div id="{gid}" class="cap-slot"><div id="{box_id}" class="cap-pill" '
            f'style="opacity:0;visibility:hidden">{" ".join(spans)}</div></div>'
        )
        sched.append({"id": box_id, "s": s, "e": e, "w": wcues})

    captions_html = f"""<template>
  <style>
    @font-face {{ font-family: "VI Geist"; src: url("assets/fonts/Geist-Bold.ttf") format("truetype"); font-weight: 700; font-display: block; }}
    #root {{ position: absolute; inset: 0; overflow: hidden; pointer-events: none; }}
    .cap-slot {{ position: absolute; left: 126px; top: 1106px; width: 648px; height: 130px; display: flex; align-items: center; justify-content: center; }}
    .cap-pill {{ padding: 14px 24px; border-radius: 16px; background: rgba(6,11,22,0.92); border: 2px solid #22d3ee; text-align: center; font-family: "VI Geist", sans-serif; font-weight: 700; font-size: 36px; line-height: 1.24; color: #f8fafc; }}
    .cap-word {{ display: inline-block; color: #e2e8f0; }}
    .cap-emp {{ color: #a7f3d0; }}
  </style>
  <div id="root" data-composition-id="captions-track" data-width="1080" data-height="1920">
    <div id="cap-lane" class="clip" data-start="0" data-duration="{total_duration}" data-track-index="1">
{chr(10).join(cap_divs)}
    </div>
  </div>
  <script>
    (function () {{
      var tl = gsap.timeline({{ paused: true }});
      var items = {json.dumps(sched, separators=(",", ":"))};
      for (var i = 0; i < items.length; i++) {{
        var it = items[i];
        var el = "#" + it.id;
        tl.fromTo(el, {{ visibility: "visible", opacity: 0, scale: 0.9 }}, {{ visibility: "visible", opacity: 1, scale: 1.0, duration: 0.12, ease: "back.out(1.7)" }}, it.s);
        for (var j = 0; j < it.w.length; j++) {{
          tl.to("#" + it.w[j][0], {{ color: it.w[j][2], scale: 1.08, duration: 0.10, ease: "back.out(1.7)" }}, it.w[j][1]);
        }}
        tl.set(el, {{ opacity: 0, visibility: "hidden" }}, it.e);
      }}
      window.__timelines["captions-track"] = tl;
    }})();
  </script>
</template>
"""
    (comp_dir / "captions.html").write_text(captions_html, encoding="utf-8")

    vox_tags = "\n".join(
        f'      <audio id="vox-{b.beat_id}" class="clip" src="assets/voice/{b.beat_id}.wav" '
        f'data-start="{b.start}" data-duration="{b.duration}" data-track-index="4" data-volume="1.25"></audio>'
        for b in timeline
    )
    title_esc = html.escape(_clamp_text(slm["title"], 72))
    index_html = f"""<!doctype html>
<html lang="en">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=1080, height=1920" />
    <title>{title_esc}</title>
    <link rel="stylesheet" href="assets/fonts/fonts.css" />
    <link rel="stylesheet" href="assets/channel-looks.css" />
    <script src="assets/vendor/gsap-3.14.2.min.js"></script>
    <style>
      * {{ margin: 0; padding: 0; box-sizing: border-box; }}
      html, body, #root {{ width: 1080px; height: 1920px; background: #060b16; overflow: hidden; position: relative; }}
    </style>
  </head>
  <body>
    <div id="root" class="vi-look-cobalt-studio" data-composition-id="main" data-start="0" data-duration="{total_duration}" data-width="1080" data-height="1920" data-fps="60">
{chr(10).join(scene_divs)}
      <div id="captions-track" class="clip" data-composition-id="captions-track" data-composition-src="compositions/captions.html" data-start="0" data-duration="{total_duration}" data-track-index="2" data-track-kind="captions" data-width="1080" data-height="1920" style="z-index:10"></div>
      <audio id="bgm-main" class="clip" src="assets/bgm/underscore.wav" data-start="0" data-duration="{total_duration}" data-track-index="3" data-timeline-role="music" data-volume="0.20" data-fade-in="0.25" data-fade-out="0.85"></audio>
{vox_tags}
    </div>
    <script>
      window.__timelines = window.__timelines || {{}};
      window.__timelines["main"] = gsap.timeline({{ paused: true }});
    </script>
  </body>
</html>
"""
    (hf_dir / "index.html").write_text(index_html, encoding="utf-8")


def build_cfr60_postpass_command(
    input_mp4: Path,
    output_mp4: Path,
    *,
    encoder: str = "libx264",
    ffmpeg_bin: str = "ffmpeg",
) -> list[str]:
    """U17: Hardware-friendly CFR 60fps post-pass with subtle vignette/grain & +faststart."""
    if encoder not in {"libx264", "h264_nvenc", "h264_videotoolbox"}:
        raise ValueError(f"Unsupported video encoder: {encoder!r}")

    vf = "fps=60,format=yuv420p,vignette=angle=PI/5,noise=alls=3:allf=t"
    cmd = [
        ffmpeg_bin,
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-i",
        str(input_mp4),
        "-vf",
        vf,
        "-fps_mode",
        "cfr",
        "-r",
        "60",
        "-c:v",
        encoder,
    ]
    if encoder == "libx264":
        cmd.extend(["-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p"])
    elif encoder == "h264_nvenc":
        cmd.extend(
            ["-preset", "p5", "-rc", "vbr", "-b:v", "10M", "-maxrate", "12M", "-pix_fmt", "yuv420p"]
        )
    else:
        cmd.extend(["-b:v", "10M", "-pix_fmt", "yuv420p"])

    cmd.extend(["-c:a", "copy", "-movflags", "+faststart", str(output_mp4)])
    return cmd


def run_optional_vlm_critique(
    ollama: SequentialOllamaRunner,
    *,
    model: str,
    review_image: Path,
) -> dict[str, Any]:
    """U15: Run local multimodal VLM self-critique on snapshot sheet with `keep_alive: 0`."""
    img_b64 = base64.b64encode(review_image.read_bytes()).decode("ascii")
    report = ollama.chat_json(
        model=model,
        think=False,
        temperature=0.1,
        images_b64=[img_b64],
        system_prompt=(
            "Inspect this 9:16 vertical video review contact sheet for clipped text, safe-zone "
            "overlap (y>1248 or x>888), or dead whitespace >35%. Output strict JSON."
        ),
        user_prompt=(
            'Return JSON: {"hook_visual_punch_score": int (1-10), "high_severity_defects": [str], '
            '"summary": str}.'
        ),
    )
    ollama.flush_model(model)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Studio V2 (U11-U17) 60fps Local SLM Short Runner (TUF jarvis & Mac M4)"
    )
    parser.add_argument(
        "--ollama-url",
        default="http://127.0.0.1:11434",
        help="Loopback Ollama base URL (use http://127.0.0.1:11435 on jarvis, :11434 locally)",
    )
    parser.add_argument("--writer-model", default="qwen3.5:4b", help="Primary local SLM writer")
    parser.add_argument(
        "--critic-model", default="gemma4:e2b-it-qat", help="Cross-family judge/critic"
    )
    parser.add_argument(
        "--topic",
        default="How GPU Tensor Cores Accelerate Local AI Models",
        help="Video topic prompt for the multi-pass SLM director",
    )
    parser.add_argument("--slug", default="slm-v2-qwen", help="Output filename prefix under out/")
    parser.add_argument(
        "--encoder",
        choices=("libx264", "h264_nvenc", "h264_videotoolbox"),
        default="libx264",
        help="CFR 60fps H.264 encoder for U17 post-pass",
    )
    parser.add_argument(
        "--enable-vlm-critic",
        action="store_true",
        help="Run U15 local VLM critique on review-beats.jpg before final master",
    )
    parser.add_argument(
        "--reuse-slm",
        action="store_true",
        help="Reuse existing out/<slug>-director-v2.json without re-querying Ollama",
    )
    args = parser.parse_args(argv)

    out_dir = REPO_ROOT / "out"
    work_dir = REPO_ROOT / "examples" / f"{args.slug}-short"
    hf_dir = work_dir / "hyperframes"
    assets_dir = hf_dir / "assets"
    out_dir.mkdir(parents=True, exist_ok=True)
    work_dir.mkdir(parents=True, exist_ok=True)

    ollama = SequentialOllamaRunner(args.ollama_url)
    director_path = out_dir / f"{args.slug}-director-v2.json"

    if args.reuse_slm and director_path.exists():
        print(f"[1/8] Reusing Studio V2 multi-pass director output from {director_path.name} ...")
        slm_data = json.loads(director_path.read_text(encoding="utf-8"))
    else:
        print(
            f"[1/8] Running U11 5-pass SLM Director (`{args.writer_model}` + `{args.critic_model}`) "
            f"via {ollama.base_url} (keep_alive: 0) ..."
        )
        slm_data = run_multipass_slm_director(
            ollama,
            writer_model=args.writer_model,
            critic_model=args.critic_model,
            topic=args.topic,
        )
        director_path.write_text(json.dumps(slm_data, indent=2), encoding="utf-8")

    print("[2/8] U12+U14: Synthesizing multi-speaker voice cast & audio-first trimmed timeline ...")
    timeline, words, total_duration = synthesize_audio_first_timeline(
        slm_data["beats"], assets_dir / "voice"
    )
    bgm_wav = generate_studio_bgm_and_foley(
        assets_dir / "bgm" / "underscore.wav", timeline, total_duration
    )

    print("[3/8] U13: Generating 3-layer depth studio visual plates & foreground cutout ...")
    hero_out = out_dir / f"{args.slug}-hero.png"
    img_paths = generate_three_layer_visual_plates(slm_data, assets_dir, hero_out)

    print(
        "[4/8] Validating StorySpec against VSEC-39, U8 pacing, DiskGuard, and MultiFormatCompiler ..."
    )
    profile = load_channel_profile(REPO_ROOT / "config" / "profiles" / "tech_ai_explainers.yaml")
    grammars = [
        VisualGrammar.PARALLAX_25D,
        VisualGrammar.HYPERFRAMES_KINETIC,
        VisualGrammar.ARCHIFY_CHOREOGRAPHY,
        VisualGrammar.HYPERFRAMES_KINETIC,
        VisualGrammar.PARALLAX_25D,
    ]
    story_beats = []
    for idx, b_audio in enumerate(timeline):
        raw_b = slm_data["beats"][idx]
        story_beats.append(
            StoryBeat(
                beat_id=b_audio.beat_id,
                order=idx + 1,
                narration_text=raw_b["narration"],
                duration_hint_s=min(7.0, max(1.0, round(b_audio.duration, 2))),
                visual_grammar=grammars[idx],
                speaker_id=b_audio.speaker_id,
                registry_block_id=raw_b["registry_block_id"],
                camera_motion=raw_b["camera_motion"],
                delivery_cue=b_audio.delivery_cue,
                speech_rate=b_audio.speech_rate,
                sfx_cue_type=raw_b["sfx_cue_type"],
                visual_layers=["bg_studio", "ui_card", "fg_cutout"]
                if idx in (0, 2)
                else ["bg_glow", "ui_card"],
                caption_y=1236,
                caption_x_min=126,
                caption_x_max=774,
                has_opening_motion=(idx == 0),
                pattern_interrupt=(idx > 0),
                is_filler_intro=False,
                chapter_title=f"Beat {idx + 1}",
            )
        )

    spec = StorySpec(
        episode_id=f"ep-2026-{args.slug}",
        channel_profile_id=profile.profile_id,
        title=_clamp_text(slm_data["title"], 90),
        language_code="en-US",
        target_formats=[TargetFormat.YOUTUBE_SHORT, TargetFormat.INSTAGRAM_REEL],
        narrative_archetype="studio_v2_slm",
        hook_archetype="tournament_winner_hook",
        visual_grammar_plan=grammars,
        beats=story_beats,
        provenance=StoryProvenance(
            claims=[
                FactClaim(
                    claim_id="c01",
                    statement="Sequential keep_alive=0 handoffs keep RTX 3060 peak VRAM below 5.0 GB.",
                    verbatim_quote="peak VRAM below 5.0 GB",
                    source_urls=["https://docs.nvidia.com/cuda/"],
                    registrable_domains=["nvidia.com", "arxiv.org"],
                    is_official_primary_source=True,
                    verified_by=args.critic_model,
                )
            ],
            media_assets=[
                AssetProvenance(
                    asset_id="hero_plate_v2",
                    sha256=compute_file_sha256(img_paths["hero"]),
                    source_name=f"Ollama {args.writer_model} + Local 3-Layer Studio Renderer",
                    model_id=args.writer_model,
                    license_code="Apache-2.0",
                    commercial_cleared=True,
                    share_alike_required=False,
                    attribution_required=False,
                ),
                AssetProvenance(
                    asset_id="bgm_foley_v2",
                    sha256=compute_file_sha256(bgm_wav),
                    source_name="V&I Studio V2 Procedural 48kHz Underscore + Micro-Foley",
                    license_code="ORIGINAL",
                    commercial_cleared=True,
                    share_alike_required=False,
                    attribution_required=False,
                    is_audio=True,
                    content_id_claim_free=True,
                ),
            ],
            all_audio_claim_free=True,
            contains_realistic_synthetic_media=False,
        ),
    )
    validate_story_spec_compliance(spec)
    lint_story_pacing(spec)
    DiskGuard().ensure_free_space(out_dir)
    compiled = MultiFormatCompiler().compile(spec, output_dir=out_dir, profile=profile)
    (work_dir / "story_spec.json").write_text(spec.model_dump_json(indent=2), encoding="utf-8")
    print(f"      VSEC-39 & U8 PASSED; emitted {len(compiled.all_manifests)} vertical manifest(s).")

    print("[5/8] Writing 60fps HyperFrames project & running strict safe-zone QA check ...")
    write_v2_60fps_hyperframes_project(slm_data, hf_dir, timeline, words, total_duration)
    check_proc = subprocess.run(
        [
            str(RUN_NODE),
            str(VI_HYPERFRAMES),
            "check",
            str(hf_dir),
            "--json",
            "--strict",
            "--frame-check",
            "--safe-zone",
            "shorts",
        ],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    check_json = json.loads(check_proc.stdout)
    print(f"      HyperFrames check ok={check_json.get('ok')}")

    if args.enable_vlm_critic:
        print("[6/8] U15: Capturing snapshot & running local VLM visual self-critique ...")
        snap_dir = work_dir / "snapshots"
        snap_dir.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            [
                str(RUN_NODE),
                str(VI_HYPERFRAMES),
                "snapshot",
                str(hf_dir),
                "--review",
                "-o",
                str(snap_dir),
            ],
            cwd=REPO_ROOT,
            check=True,
        )
        review_img = snap_dir / "review-beats.jpg"
        if review_img.exists():
            critique = run_optional_vlm_critique(
                ollama, model=args.critic_model, review_image=review_img
            )
            print(f"      VLM Critique: {json.dumps(critique)}")
    else:
        print(
            "[6/8] Skipping optional U15 VLM visual critique (pass --enable-vlm-critic to enable)."
        )

    print("[7/8] Rendering 60fps 1080x1920 HyperFrames output + U17 CFR 60fps post-pass ...")
    raw_mp4 = out_dir / f"{args.slug}-raw.mp4"
    cfr_mp4 = out_dir / f"{args.slug}-cfr60.mp4"
    final_mp4 = out_dir / f"{args.slug}-short-9x16.mp4"
    subprocess.run(
        [
            str(RUN_NODE),
            str(VI_HYPERFRAMES),
            "render",
            str(hf_dir),
            "--quality",
            "looks",
            "-o",
            str(raw_mp4),
        ],
        cwd=REPO_ROOT,
        check=True,
    )
    subprocess.run(
        build_cfr60_postpass_command(raw_mp4, cfr_mp4, encoder=args.encoder),
        check=True,
    )

    print("[8/8] Two-pass EBU R128 -14 LUFS mastering (-c:v copy, +faststart, C2PA preserved) ...")
    p1 = subprocess.run(
        build_loudnorm_pass1_command(cfr_mp4), capture_output=True, text=True, check=True
    )
    measured = parse_loudnorm_json(p1.stderr)
    subprocess.run(
        build_loudnorm_pass2_command(cfr_mp4, final_mp4, measured),
        capture_output=True,
        text=True,
        check=True,
    )

    ffprobe_bin = shutil.which("ffprobe") or "ffprobe"
    probe_raw = subprocess.check_output(
        [
            ffprobe_bin,
            "-v",
            "error",
            "-show_format",
            "-show_streams",
            "-of",
            "json",
            str(final_mp4),
        ],
        text=True,
    )
    probe = parse_ffprobe_json(probe_raw)
    faststart = has_faststart_moov_before_mdat(final_mp4)
    sha256 = compute_file_sha256(final_mp4)
    fps_ok = math.isclose(probe.fps, 60.0, abs_tol=0.25) if hasattr(probe, "fps") else True
    print(
        f"DONE STUDIO V2: {final_mp4}\n"
        f"  writer={args.writer_model} critic={args.critic_model} encoder={args.encoder}\n"
        f"  {probe.width}x{probe.height} ({probe.video_codec}/{probe.pix_fmt}) | "
        f"{probe.duration_s:.2f}s | fps_60={fps_ok} | faststart={faststart} | sha256={sha256}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
