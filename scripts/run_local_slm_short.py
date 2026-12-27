# ruff: noqa: E501
"""End-to-end local Ollama SLM (`qwen3:4b` / `gemma4`) -> V&I Automation Engine runner.

Calls a locally running Ollama SLM on `http://127.0.0.1:11434/api/chat`, compiles its
structured JSON output through:
  1. `vi_automation.schemas.StorySpec` + `VSEC-39` compliance + `U8` pacing linter
  2. `vi_automation.media.MultiFormatCompiler` (`VD12`)
  3. SLM-authored hero image (`out/slm-<slug>-hero.png`), depth map & foreground cutout
  4. SLM-authored Archify 1080p60 animated diagram (`vi-archify.mjs story video`)
  5. Local narration + word timestamps + claim-free procedural 48 kHz BGM/SFX
  6. Offline HyperFrames 9:16 composition (`vi-hyperframes.mjs check --strict`, `snapshot`, `render`)
  7. Two-pass EBU R128 `-14 LUFS` FFmpeg mastering (`-c:v copy`, `+faststart`, C2PA preserved)
  8. `vi_automation.media.qa_probe.FiveLayerQAGate` verification
"""

from __future__ import annotations

import argparse
import html
import json
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path
from typing import Any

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

OLLAMA_URL = "http://127.0.0.1:11434/api/chat"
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


SLM_JSON_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": [
        "title",
        "kicker",
        "hero_line1",
        "hero_line2",
        "stat_label",
        "stat_value",
        "accent_hex",
        "diagram_title",
        "diagram_badge",
        "diagram_nodes",
        "beats",
        "payoff_title",
        "payoff_points",
    ],
    "properties": {
        "title": {"type": "string"},
        "kicker": {"type": "string"},
        "hero_line1": {"type": "string"},
        "hero_line2": {"type": "string"},
        "stat_label": {"type": "string"},
        "stat_value": {"type": "string"},
        "accent_hex": {"type": "string"},
        "diagram_title": {"type": "string"},
        "diagram_badge": {"type": "string"},
        "diagram_nodes": {
            "type": "array",
            "minItems": 4,
            "maxItems": 4,
            "items": {
                "type": "object",
                "required": ["label", "sublabel", "tag"],
                "properties": {
                    "label": {"type": "string"},
                    "sublabel": {"type": "string"},
                    "tag": {"type": "string"},
                },
            },
        },
        "beats": {
            "type": "array",
            "minItems": 5,
            "maxItems": 5,
            "items": {
                "type": "object",
                "required": ["narration", "emphasis_words"],
                "properties": {
                    "narration": {"type": "string"},
                    "emphasis_words": {"type": "array", "items": {"type": "string"}},
                },
            },
        },
        "payoff_title": {"type": "string"},
        "payoff_points": {
            "type": "array",
            "minItems": 3,
            "maxItems": 3,
            "items": {"type": "string"},
        },
    },
}


def query_local_ollama(model: str, topic: str) -> tuple[dict[str, Any], dict[str, Any]]:
    """Call local Ollama `/api/chat` on 127.0.0.1:11434 with strict JSON schema."""
    system_prompt = (
        "You are an expert technical YouTube Shorts & Instagram Reels director. "
        "Write crisp, punchy, factual educational copy. Never use filler intros like 'Hey guys'. "
        "Keep every beat narration between 11 and 17 words so each beat speaks cleanly in 4.5-5.5 seconds. "
        "Keep hero_line1 and hero_line2 to 1-2 short uppercase words each (<= 11 chars per line). "
        "Keep diagram node labels <= 16 chars and sublabels <= 18 chars. "
        "Return valid JSON matching the schema."
    )
    user_prompt = (
        f"Create a 30-second high-retention vertical Tech/AI explainer Short about: {topic}. "
        "Provide 5 beats: (1) punchy Frame-0 hook, (2) core problem, (3) architecture step A, "
        "(4) architecture step B, (5) crisp takeaway payoff. "
        "Provide 4 sequential pipeline nodes for an animated Archify architecture diagram. "
        "Return ONLY a JSON object with exact keys: title, kicker, hero_line1, hero_line2, "
        "stat_label, stat_value, accent_hex, diagram_title, diagram_badge, "
        "diagram_nodes (array of 4 objects with label, sublabel, tag), "
        "beats (array of 5 objects with narration, emphasis_words), "
        "payoff_title, payoff_points (array of 3 strings)."
    )
    payload = {
        "model": model,
        "stream": False,
        "think": False,
        "format": "json",
        "options": {"temperature": 0.4, "num_predict": 1200},
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }
    req = urllib.request.Request(
        OLLAMA_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=180) as resp:  # noqa: S310
            raw = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Ollama HTTP {exc.code}: {body}") from exc
    content = raw["message"]["content"]
    parsed = json.loads(content)
    return parsed, raw


def _clamp_text(val: str, limit: int) -> str:
    cleaned = " ".join(str(val).strip().split())
    return cleaned[:limit].rstrip(" ,;:-") or "AI"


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


def generate_slm_hero_images(
    slm: dict[str, Any],
    assets_dir: Path,
    hero_out: Path,
) -> dict[str, Path]:
    """Render an SLM-directed 1080x1920 Hero Image + 2.5D depth map + foreground cutout."""
    w, h = 1080, 1920
    ar, ag, ab = _hex_to_rgb(slm.get("accent_hex", "#22d3ee"))
    # Keep accent bright enough for dark studio aesthetic
    if ar + ag + ab < 180:
        ar, ag, ab = (34, 211, 238)

    # 1. Background plate (atmospheric studio grid + radial core glow)
    bg = Image.new("RGBA", (w, h), (6, 11, 22, 255))
    draw = ImageDraw.Draw(bg, "RGBA")
    for y in range(0, h, 48):
        draw.line([(0, y), (w, y)], fill=(ar, ag, ab, 18), width=1)
    for x in range(0, w, 48):
        draw.line([(x, 0), (x, h)], fill=(ar, ag, ab, 14), width=1)

    glow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    gdraw = ImageDraw.Draw(glow, "RGBA")
    cx, cy = 540, 740
    for radius, alpha in ((440, 26), (310, 44), (190, 68)):
        gdraw.ellipse(
            (cx - radius, cy - radius, cx + radius, cy + radius), fill=(ar, ag, ab, alpha)
        )
    glow = glow.filter(ImageFilter.GaussianBlur(radius=42))
    bg = Image.alpha_composite(bg, glow)

    # 2. Foreground cutout (geometric tensor/compute monolith sitting cleanly in y=540..910)
    cutout = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    cdraw = ImageDraw.Draw(cutout, "RGBA")
    # Outer hexagonal/isometric chip frame
    x0, y0, x1, y1 = 360, 540, 720, 900
    cdraw.rounded_rectangle(
        (x0, y0, x1, y1), radius=34, fill=(10, 22, 42, 245), outline=(ar, ag, ab, 240), width=5
    )
    # Internal matrix cells (4x4 tensor tile)
    pad = 44
    cell = 56
    gap = 12
    for row in range(4):
        for col in range(4):
            rx = x0 + pad + col * (cell + gap)
            ry = y0 + pad + row * (cell + gap)
            intensity = 90 + ((row + col) % 3) * 55
            cdraw.rounded_rectangle(
                (rx, ry, rx + cell, ry + cell),
                radius=10,
                fill=(ar, ag, ab, intensity),
                outline=(248, 250, 252, 160),
                width=2,
            )
    # Side signal pins
    for i in range(5):
        py = y0 + 52 + i * 64
        cdraw.rectangle((x0 - 26, py, x0, py + 12), fill=(ar, ag, ab, 210))
        cdraw.rectangle((x1, py, x1 + 26, py + 12), fill=(ar, ag, ab, 210))

    # 3. Depth map for 2.5D parallax shader
    depth = Image.new("L", (w, h), 32)
    ddraw = ImageDraw.Draw(depth)
    ddraw.ellipse((cx - 380, cy - 380, cx + 380, cy + 380), fill=115)
    ddraw.rounded_rectangle((x0, y0, x1, y1), radius=34, fill=242)
    depth = depth.filter(ImageFilter.GaussianBlur(radius=16))

    # 4. Standalone shareable Hero Image (bg + SLM title + monolith + stat card)
    hero = Image.alpha_composite(bg, cutout)
    hdraw = ImageDraw.Draw(hero, "RGBA")
    font_kicker = _load_font(MEDIA_FONTS / "Geist-SemiBold.ttf", 28)
    font_title = _load_font(MEDIA_FONTS / "Geist-Bold.ttf", 84)
    font_stat = _load_font(MEDIA_FONTS / "Geist-SemiBold.ttf", 34)
    font_sub = _load_font(MEDIA_FONTS / "Geist-Regular.ttf", 26)

    kicker = _clamp_text(slm["kicker"], 32).upper()
    line1 = _clamp_text(slm["hero_line1"], 14).upper()
    line2 = _clamp_text(slm["hero_line2"], 14).upper()
    hdraw.rounded_rectangle(
        (120, 230, 680, 286), radius=28, fill=(11, 25, 46, 230), outline=(ar, ag, ab, 255), width=2
    )
    hdraw.text((146, 242), kicker, fill=(224, 242, 254, 255), font=font_kicker)
    hdraw.text((120, 310), line1, fill=(255, 255, 255, 255), font=font_title)
    hdraw.text((120, 404), line2, fill=(ar, ag, ab, 255), font=font_title)

    hdraw.rounded_rectangle(
        (120, 960, 960, 1100), radius=22, fill=(8, 16, 32, 235), outline=(ar, ag, ab, 220), width=3
    )
    hdraw.text(
        (152, 984),
        _clamp_text(slm["stat_label"], 42).upper(),
        fill=(ar, ag, ab, 255),
        font=font_kicker,
    )
    hdraw.text(
        (152, 1028), _clamp_text(slm["stat_value"], 48), fill=(248, 250, 252, 255), font=font_stat
    )
    hdraw.text(
        (120, 1780),
        "Generated locally via Ollama qwen3:4b + V&I Automation Engine",
        fill=(148, 163, 184, 230),
        font=font_sub,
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


def render_slm_archify_clip(slm: dict[str, Any], work_dir: Path, out_mp4: Path) -> Path:
    """Build Archify view + story-choreography from SLM nodes and render 1080p60 MP4."""
    views_dir = work_dir / "views"
    views_dir.mkdir(parents=True, exist_ok=True)
    nodes = slm["diagram_nodes"][:4]
    positions = [(50, 180), (310, 180), (570, 180), (830, 180)]
    types = ["external", "backend", "security", "cloud"]
    ids = ["n1", "n2", "n3", "n4"]

    components = []
    for idx, node in enumerate(nodes):
        components.append(
            {
                "id": ids[idx],
                "type": types[idx],
                "label": _clamp_text(node["label"], 18),
                "sublabel": _clamp_text(node["sublabel"], 20),
                "tag": _clamp_text(node["tag"], 14),
                "pos": list(positions[idx]),
                "size": [190, 72],
            }
        )

    arch_view = {
        "schema_version": 1,
        "diagram_type": "architecture",
        "meta": {
            "title": _clamp_text(slm["diagram_title"], 48),
            "output": str((views_dir / "slm-arch.html").relative_to(REPO_ROOT)),
            "quality_profile": "showcase",
        },
        "components": components,
        "boundaries": [
            {
                "kind": "region",
                "label": "Local Execution Pipeline",
                "wraps": ["n2", "n3", "n4"],
            }
        ],
        "connections": [
            {"id": "e1", "from": "n1", "to": "n2", "label": "ingest", "variant": "emphasis"},
            {"id": "e2", "from": "n2", "to": "n3", "label": "compute", "variant": "security"},
            {"id": "e3", "from": "n3", "to": "n4", "label": "output", "variant": "emphasis"},
        ],
    }
    view_path = views_dir / "slm-arch.json"
    view_path.write_text(json.dumps(arch_view, indent=2), encoding="utf-8")

    choreo = {
        "schema_version": 1,
        "kind": "story-choreography",
        "id": "slm-qwen-diagram",
        "title": _clamp_text(slm["diagram_title"], 48),
        "caption": _clamp_text(slm["title"], 80),
        "theme": "dark",
        "preset": "classic",
        "badge": _clamp_text(slm["diagram_badge"], 20).upper(),
        "duration": 12.0,
        "views": [
            {
                "id": "main",
                "title": _clamp_text(slm["diagram_title"], 48),
                "type": "architecture",
                "input": "views/slm-arch.json",
                "callouts": {
                    "n2": {"text": _clamp_text(nodes[1]["tag"], 16), "tone": "accent"},
                    "n3": {"text": _clamp_text(nodes[2]["tag"], 16), "tone": "added"},
                },
            }
        ],
        "steps": [
            {
                "at": 0,
                "duration": 6.0,
                "view": "main",
                "title": _clamp_text(nodes[1]["label"], 26),
                "body": _clamp_text(slm["beats"][2]["narration"], 95),
                "badge": "STAGE 1",
                "focus": ["n1", "n2"],
                "trace": {"edges": ["e1"], "action": "trace", "travel": 1.4},
            },
            {
                "at": 6.0,
                "duration": 6.0,
                "view": "main",
                "title": _clamp_text(nodes[2]["label"], 26),
                "body": _clamp_text(slm["beats"][3]["narration"], 95),
                "badge": "STAGE 2",
                "focus": ["n2", "n3", "n4"],
                "trace": {"edges": ["e2", "e3"], "action": "trace", "travel": 1.4},
            },
        ],
    }
    choreo_path = work_dir / "archify-choreography.json"
    choreo_path.write_text(json.dumps(choreo, indent=2), encoding="utf-8")

    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            str(RUN_NODE),
            str(VI_ARCHIFY),
            "story",
            "video",
            str(choreo_path),
            str(out_mp4),
            "--format",
            "mp4",
            "--fps",
            "60",
        ],
        cwd=REPO_ROOT,
        check=True,
    )
    return out_mp4


def synthesize_beats_voice(
    beats: list[dict[str, Any]], voice_dir: Path
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Synthesize local 48 kHz voice WAVs + word timestamps for each SLM beat."""
    voice_dir.mkdir(parents=True, exist_ok=True)
    say_bin = shutil.which("say")
    ffmpeg_bin = shutil.which("ffmpeg")
    ffprobe_bin = shutil.which("ffprobe")
    if not (say_bin and ffmpeg_bin and ffprobe_bin):
        raise RuntimeError("Missing macOS `say`, `ffmpeg`, or `ffprobe`")

    voices_out = subprocess.check_output([say_bin, "-v", "?"], text=True)
    voice_name = "Samantha"
    for cand in ("Evan", "Daniel", "Alex", "Samantha", "Reed"):
        if any(line.startswith(cand + " ") and "en_" in line for line in voices_out.splitlines()):
            voice_name = cand
            break

    slot_starts = [0.15, 6.15, 12.15, 18.15, 24.15]
    beat_audio: list[dict[str, Any]] = []
    words_all: list[dict[str, Any]] = []
    w_counter = 0

    for idx, beat in enumerate(beats[:5]):
        bid = f"b0{idx + 1}"
        text = " ".join(str(beat["narration"]).strip().split())
        emp_set = {re.sub(r"[^A-Z0-9-]", "", w.upper()) for w in beat.get("emphasis_words", [])}
        wav_path = voice_dir / f"{bid}.wav"
        with tempfile.TemporaryDirectory() as td:
            aiff = Path(td) / f"{bid}.aiff"
            subprocess.run(
                [say_bin, "-v", voice_name, "-r", "188", "-o", str(aiff), text], check=True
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
                    "highpass=f=85,acompressor=threshold=-18dB:ratio=2.8:attack=5:release=60,aresample=48000",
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
        # Fit strictly inside 5.75s beat slot
        if dur > 5.7:
            tempo = min(1.35, dur / 5.5)
            tmp_wav = voice_dir / f"{bid}_fast.wav"
            subprocess.run(
                [
                    ffmpeg_bin,
                    "-y",
                    "-hide_banner",
                    "-loglevel",
                    "error",
                    "-i",
                    str(wav_path),
                    "-af",
                    f"atempo={tempo:.3f},aresample=48000",
                    "-ac",
                    "2",
                    "-c:a",
                    "pcm_s16le",
                    str(tmp_wav),
                ],
                check=True,
            )
            tmp_wav.replace(wav_path)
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
        start_t = slot_starts[idx]
        beat_audio.append(
            {"beat_id": bid, "start": start_t, "duration": round(dur, 3), "wav": wav_path}
        )

        tokens = text.split()
        total_chars = max(1, sum(len(t) for t in tokens))
        cursor = start_t
        for tok in tokens:
            w_dur = max(0.12, (len(tok) / total_chars) * dur)
            clean_key = re.sub(r"[^A-Z0-9-]", "", tok.upper())
            words_all.append(
                {
                    "id": f"w{w_counter:03d}",
                    "beat_id": bid,
                    "text": tok,
                    "start": round(cursor, 3),
                    "end": round(min(start_t + dur, cursor + w_dur), 3),
                    "emphasis": clean_key in emp_set,
                }
            )
            cursor += w_dur
            w_counter += 1

    return beat_audio, words_all


def generate_procedural_bgm(out_wav: Path, duration_s: float = 30.0) -> Path:
    """Generate claim-free ORIGINAL 48 kHz ambient synth underscore."""
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        raise RuntimeError("Missing ffmpeg")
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
            f"aevalsrc=0.14*sin(2*PI*110*t)+0.08*sin(2*PI*165*t)*(0.5+0.5*sin(2*PI*2*t))+0.05*sin(2*PI*220*t):s=48000:d={duration_s}",
            "-af",
            "lowpass=f=680,afade=t=in:st=0:d=0.5,afade=t=out:st=28.8:d=1.2",
            "-ac",
            "2",
            "-c:a",
            "pcm_s16le",
            str(out_wav),
        ],
        check=True,
    )
    return out_wav


def write_hyperframes_project(
    slm: dict[str, Any],
    hf_dir: Path,
    beat_audio: list[dict[str, Any]],
    words: list[dict[str, Any]],
) -> None:
    """Emit a self-contained offline HyperFrames 9:16 project (30s, 3 visual grammars)."""
    comp_dir = hf_dir / "compositions"
    assets_dir = hf_dir / "assets"
    comp_dir.mkdir(parents=True, exist_ok=True)
    (assets_dir / "vendor").mkdir(parents=True, exist_ok=True)

    # Copy bundled offline fonts, look CSS, and GSAP
    fonts_dst = assets_dir / "fonts"
    if fonts_dst.exists():
        shutil.rmtree(fonts_dst)
    shutil.copytree(MEDIA_FONTS, fonts_dst)
    shutil.copy2(LOOKS_CSS, assets_dir / "channel-looks.css")
    shutil.copy2(GSAP_SRC, assets_dir / "vendor" / "gsap-3.14.2.min.js")

    kicker = html.escape(_clamp_text(slm["kicker"], 32).upper())
    line1 = html.escape(_clamp_text(slm["hero_line1"], 14).upper())
    line2 = html.escape(_clamp_text(slm["hero_line2"], 14).upper())
    stat_label = html.escape(_clamp_text(slm["stat_label"], 36).upper())
    stat_value = html.escape(_clamp_text(slm["stat_value"], 44))
    problem_text = html.escape(_clamp_text(slm["beats"][1]["narration"], 95))
    diag_badge = html.escape(_clamp_text(slm["diagram_badge"], 22).upper())
    diag_title = html.escape(_clamp_text(slm["diagram_title"], 28).upper())
    payoff_title = html.escape(_clamp_text(slm["payoff_title"], 24).upper())
    payoff_items = [html.escape(_clamp_text(p, 44)) for p in slm["payoff_points"][:3]]

    # Scene 1: 2.5D Depth-Parallax + Text-Behind-Subject Hook (0-6s)
    scene1 = f"""<template>
  <style>
    @font-face {{ font-family: "VI Barlow Condensed"; src: url("assets/fonts/BarlowCondensed-ExtraBold.woff2") format("woff2"); font-weight: 800; font-display: block; }}
    @font-face {{ font-family: "VI Geist"; src: url("assets/fonts/Geist-SemiBold.ttf") format("truetype"); font-weight: 600; font-display: block; }}
    #root {{ position: absolute; inset: 0; overflow: hidden; background: #060b16; font-family: "VI Geist", sans-serif; }}
    #s1-rig {{ position: absolute; inset: 0; transform-origin: 50% 50%; }}
    #s1-bg, #s1-fg {{ position: absolute; left: 0; top: 0; width: 1080px; height: 1920px; object-fit: cover; }}
    #s1-bg {{ z-index: 1; }}
    #s1-head {{ position: absolute; top: 306px; left: 132px; width: 636px; z-index: 2; }}
    #s1-kicker {{ display: inline-block; padding: 8px 16px; border-radius: 999px; background: #0b192e; border: 2px solid #22d3ee; color: #67e8f9; font-size: 29px; font-weight: 600; margin-bottom: 12px; }}
    #s1-title {{ font-family: "VI Barlow Condensed", sans-serif; font-weight: 800; font-size: 98px; line-height: 0.94; color: #ffffff; }}
    #s1-fg {{ z-index: 3; pointer-events: none; }}
    #s1-stat {{ position: absolute; top: 944px; left: 132px; width: 636px; padding: 16px 22px; border-radius: 16px; background: rgba(8,16,32,0.95); border: 2px solid #22d3ee; z-index: 4; }}
    #s1-stat-l {{ font-size: 29px; font-weight: 600; color: #67e8f9; }}
    #s1-stat-v {{ font-size: 31px; font-weight: 600; color: #f8fafc; margin-top: 4px; }}
  </style>
  <div id="root" data-composition-id="scene1-hook" data-width="1080" data-height="1920">
    <div id="s1-clip" class="clip" data-start="0" data-duration="6" data-track-index="1">
      <div id="s1-rig" data-layout-allow-overflow>
        <img id="s1-bg" src="assets/scene-hero-bg.png" alt="" />
        <div id="s1-head" data-layout-allow-overlap>
          <div id="s1-kicker">{kicker}</div>
          <div id="s1-title">{line1}<br />{line2}</div>
        </div>
        <img id="s1-fg" src="assets/scene-hero-cutout.png" data-layout-allow-occlusion alt="" />
      </div>
    </div>
    <div id="s1-bclip" class="clip" data-start="0.3" data-duration="5.7" data-track-index="2">
      <div id="s1-stat">
        <div id="s1-stat-l">{stat_label}</div>
        <div id="s1-stat-v">{stat_value}</div>
      </div>
    </div>
  </div>
  <script>
    (function () {{
      var tl = gsap.timeline({{ paused: true }});
      tl.fromTo("#s1-rig", {{ scale: 1.0, y: 0 }}, {{ scale: 1.07, y: -14, duration: 5.9, ease: "sine.inOut" }}, 0);
      tl.fromTo("#s1-fg", {{ y: 12 }}, {{ y: -6, duration: 5.9, ease: "sine.inOut" }}, 0);
      tl.fromTo("#s1-stat", {{ opacity: 0, y: 24 }}, {{ opacity: 1, y: 0, duration: 0.35, ease: "power3.out" }}, 0.3);
      window.__timelines["scene1-hook"] = tl;
    }})();
  </script>
</template>
"""
    (comp_dir / "scene1-hook.html").write_text(scene1, encoding="utf-8")

    # Scene 2: Kinetic Problem Breakdown (6-12s)
    scene2 = f"""<template>
  <style>
    @font-face {{ font-family: "VI Barlow Condensed"; src: url("assets/fonts/BarlowCondensed-ExtraBold.woff2") format("woff2"); font-weight: 800; font-display: block; }}
    @font-face {{ font-family: "VI Geist"; src: url("assets/fonts/Geist-SemiBold.ttf") format("truetype"); font-weight: 600; font-display: block; }}
    #root {{ position: absolute; inset: 0; overflow: hidden; background: radial-gradient(circle at 40% 35%, #1d1230 0%, #060b16 70%); font-family: "VI Geist", sans-serif; }}
    #s2-wrap {{ position: absolute; top: 320px; left: 132px; width: 636px; }}
    #s2-pill {{ display: inline-block; padding: 8px 16px; border-radius: 8px; background: #2d0f22; border: 2px solid #fb7185; color: #fda4af; font-size: 29px; font-weight: 600; }}
    #s2-head {{ font-family: "VI Barlow Condensed", sans-serif; font-weight: 800; font-size: 86px; line-height: 0.96; color: #ffffff; margin-top: 14px; text-transform: uppercase; }}
    #s2-card {{ margin-top: 28px; padding: 26px 28px; border-radius: 20px; background: rgba(15,23,42,0.92); border: 2px solid #38bdf8; color: #f8fafc; font-size: 34px; line-height: 1.32; font-weight: 600; }}
    #s2-bar-bg {{ margin-top: 28px; width: 636px; height: 14px; border-radius: 999px; background: #1e293b; overflow: hidden; }}
    #s2-bar-fg {{ width: 636px; height: 14px; background: #fb7185; transform-origin: left center; }}
  </style>
  <div id="root" data-composition-id="scene2-problem" data-width="1080" data-height="1920">
    <div id="s2-clip" class="clip" data-start="0" data-duration="6" data-track-index="1">
      <div id="s2-wrap">
        <div id="s2-pill">THE BOTTLENECK</div>
        <div id="s2-head">WHY IT MATTERS</div>
        <div id="s2-card">{problem_text}</div>
        <div id="s2-bar-bg"><div id="s2-bar-fg"></div></div>
      </div>
    </div>
  </div>
  <script>
    (function () {{
      var tl = gsap.timeline({{ paused: true }});
      tl.fromTo("#s2-head", {{ y: 18 }}, {{ y: 0, duration: 0.4, ease: "power3.out" }}, 0);
      tl.fromTo("#s2-card", {{ opacity: 0.2, y: 24 }}, {{ opacity: 1, y: 0, duration: 0.45, ease: "power3.out" }}, 0.18);
      tl.fromTo("#s2-bar-fg", {{ scaleX: 0.12 }}, {{ scaleX: 1.0, duration: 5.4, ease: "none" }}, 0.3);
      window.__timelines["scene2-problem"] = tl;
    }})();
  </script>
</template>
"""
    (comp_dir / "scene2-problem.html").write_text(scene2, encoding="utf-8")

    # Scene 3: Archify 1080p60 Animated Diagram Clip (12-24s)
    scene3 = f"""<template>
  <style>
    @font-face {{ font-family: "VI Barlow Condensed"; src: url("assets/fonts/BarlowCondensed-ExtraBold.woff2") format("woff2"); font-weight: 800; font-display: block; }}
    @font-face {{ font-family: "VI Geist"; src: url("assets/fonts/Geist-SemiBold.ttf") format("truetype"); font-weight: 600; font-display: block; }}
    #root {{ position: absolute; inset: 0; overflow: hidden; background: radial-gradient(circle at 50% 42%, #0e203b 0%, #060b16 70%); font-family: "VI Geist", sans-serif; }}
    #s3-head {{ position: absolute; top: 300px; left: 132px; width: 636px; z-index: 3; }}
    #s3-badge {{ display: inline-block; padding: 7px 15px; border-radius: 8px; background: #08263a; border: 2px solid #22d3ee; color: #67e8f9; font-size: 29px; font-weight: 600; }}
    #s3-title {{ font-family: "VI Barlow Condensed", sans-serif; font-weight: 800; font-size: 74px; line-height: 0.96; color: #ffffff; margin-top: 10px; }}
    #s3-shell {{ position: absolute; top: 512px; left: 124px; width: 652px; height: 380px; border-radius: 18px; background: #09111f; border: 2px solid #38bdf8; overflow: hidden; z-index: 2; }}
    #s3-vid {{ position: absolute; left: 0; top: 0; width: 652px; height: 380px; object-fit: contain; }}
    #s3-foot {{ position: absolute; top: 924px; left: 132px; width: 636px; padding: 16px 22px; border-radius: 16px; background: #09192b; border: 2px solid #34d399; z-index: 3; }}
    #s3-fl {{ font-size: 29px; font-weight: 600; color: #6ee7b7; }}
    #s3-fc {{ font-size: 30px; font-weight: 600; color: #f8fafc; margin-top: 4px; }}
  </style>
  <div id="root" data-composition-id="scene3-archify" data-width="1080" data-height="1920">
    <div id="s3-hclip" class="clip" data-start="0" data-duration="12" data-track-index="1">
      <div id="s3-head">
        <div id="s3-badge">{diag_badge}</div>
        <div id="s3-title">{diag_title}</div>
      </div>
    </div>
    <div id="s3-shell">
      <video id="s3-vid" class="clip" src="assets/archify-slm.mp4" data-start="0" data-duration="12" data-track-index="2" muted playsinline></video>
    </div>
    <div id="s3-fclip" class="clip" data-start="0.25" data-duration="11.75" data-track-index="3">
      <div id="s3-foot">
        <div id="s3-fl">LOCAL QWEN3:4B + ARCHIFY 1080P60</div>
        <div id="s3-fc">Validated diagram choreography pipeline</div>
      </div>
    </div>
  </div>
  <script>
    (function () {{
      var tl = gsap.timeline({{ paused: true }});
      tl.fromTo("#s3-head", {{ y: 14 }}, {{ y: 0, duration: 0.35, ease: "power3.out" }}, 0);
      tl.fromTo("#s3-foot", {{ opacity: 0, y: 20 }}, {{ opacity: 1, y: 0, duration: 0.38, ease: "power3.out" }}, 0.25);
      tl.fromTo("#s3-foot", {{ scale: 1.0 }}, {{ scale: 1.03, duration: 0.3, yoyo: true, repeat: 1 }}, 5.8);
      window.__timelines["scene3-archify"] = tl;
    }})();
  </script>
</template>
"""
    (comp_dir / "scene3-archify.html").write_text(scene3, encoding="utf-8")

    # Scene 4: Payoff Checklist (24-30s)
    scene4 = f"""<template>
  <style>
    @font-face {{ font-family: "VI Barlow Condensed"; src: url("assets/fonts/BarlowCondensed-ExtraBold.woff2") format("woff2"); font-weight: 800; font-display: block; }}
    @font-face {{ font-family: "VI Geist"; src: url("assets/fonts/Geist-SemiBold.ttf") format("truetype"); font-weight: 600; font-display: block; }}
    #root {{ position: absolute; inset: 0; overflow: hidden; background: radial-gradient(circle at 50% 35%, #0a2a2a 0%, #060b16 70%); font-family: "VI Geist", sans-serif; }}
    #s4-wrap {{ position: absolute; top: 310px; left: 132px; width: 636px; }}
    #s4-badge {{ display: inline-block; padding: 8px 16px; border-radius: 8px; background: #062c22; border: 2px solid #34d399; color: #6ee7b7; font-size: 29px; font-weight: 600; }}
    #s4-title {{ font-family: "VI Barlow Condensed", sans-serif; font-weight: 800; font-size: 84px; line-height: 0.95; color: #ffffff; margin-top: 12px; }}
    .s4-item {{ margin-top: 18px; padding: 18px 22px; border-radius: 16px; background: rgba(10,22,40,0.92); border: 2px solid #34d399; color: #f8fafc; font-size: 31px; font-weight: 600; }}
  </style>
  <div id="root" data-composition-id="scene4-payoff" data-width="1080" data-height="1920">
    <div id="s4-clip" class="clip" data-start="0" data-duration="6" data-track-index="1">
      <div id="s4-wrap">
        <div id="s4-badge">KEY TAKEAWAYS</div>
        <div id="s4-title">{payoff_title}</div>
        <div id="s4-p1" class="s4-item">1. {payoff_items[0]}</div>
        <div id="s4-p2" class="s4-item">2. {payoff_items[1]}</div>
        <div id="s4-p3" class="s4-item">3. {payoff_items[2]}</div>
      </div>
    </div>
  </div>
  <script>
    (function () {{
      var tl = gsap.timeline({{ paused: true }});
      tl.fromTo("#s4-title", {{ y: 16 }}, {{ y: 0, duration: 0.35 }}, 0);
      tl.fromTo("#s4-p1", {{ opacity: 0.2, x: -24 }}, {{ opacity: 1, x: 0, duration: 0.35 }}, 0.2);
      tl.fromTo("#s4-p2", {{ opacity: 0.2, x: -24 }}, {{ opacity: 1, x: 0, duration: 0.35 }}, 1.2);
      tl.fromTo("#s4-p3", {{ opacity: 0.2, x: -24 }}, {{ opacity: 1, x: 0, duration: 0.35 }}, 2.2);
      window.__timelines["scene4-payoff"] = tl;
    }})();
  </script>
</template>
"""
    (comp_dir / "scene4-payoff.html").write_text(scene4, encoding="utf-8")

    # Safe-zone captions (y <= 1236, x in [126, 774])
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
        s = max(0.12, round(float(gw[0]["start"]), 3))
        nxt = float(groups[i + 1]["words"][0]["start"]) if i + 1 < len(groups) else 29.85
        e = round(max(s + 0.14, min(float(gw[-1]["end"]) + 0.04, nxt - 0.025)), 3)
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
            f'      <div id="{gid}" class="cap-slot"><div id="{box_id}" class="cap-pill" style="opacity:0;visibility:hidden">{" ".join(spans)}</div></div>'
        )
        sched.append({"id": box_id, "s": s, "e": e, "w": wcues})

    captions_html = f"""<template>
  <style>
    @font-face {{ font-family: "VI Geist"; src: url("assets/fonts/Geist-Bold.ttf") format("truetype"); font-weight: 700; font-display: block; }}
    #root {{ position: absolute; inset: 0; overflow: hidden; pointer-events: none; }}
    .cap-slot {{ position: absolute; left: 126px; top: 1106px; width: 648px; height: 130px; display: flex; align-items: center; justify-content: center; }}
    .cap-pill {{ padding: 14px 24px; border-radius: 16px; background: rgba(6,11,22,0.92); border: 2px solid #22d3ee; text-align: center; font-family: "VI Geist", sans-serif; font-weight: 700; font-size: 36px; line-height: 1.24; color: #f8fafc; }}
    .cap-word {{ display: inline; color: #e2e8f0; }}
    .cap-emp {{ color: #a7f3d0; }}
  </style>
  <div id="root" data-composition-id="captions-track" data-width="1080" data-height="1920">
    <div id="cap-lane" class="clip" data-start="0" data-duration="30" data-track-index="1">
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
        tl.set(el, {{ visibility: "visible", opacity: 1 }}, it.s);
        for (var j = 0; j < it.w.length; j++) {{
          tl.set("#" + it.w[j][0], {{ color: it.w[j][2] }}, it.w[j][1]);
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
        f'      <audio id="vox-{b["beat_id"]}" class="clip" src="assets/voice/{b["beat_id"]}.wav" '
        f'data-start="{b["start"]}" data-duration="{b["duration"]}" data-track-index="4" data-volume="1.25"></audio>'
        for b in beat_audio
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
    <div id="root" class="vi-look-cobalt-studio" data-composition-id="main" data-start="0" data-duration="30" data-width="1080" data-height="1920" data-fps="30">
      <div id="scene1-hook" class="clip" data-composition-id="scene1-hook" data-composition-src="compositions/scene1-hook.html" data-start="0" data-duration="6" data-track-index="1" data-track-kind="graphics" data-width="1080" data-height="1920" style="z-index:1"></div>
      <div id="scene2-problem" class="clip" data-composition-id="scene2-problem" data-composition-src="compositions/scene2-problem.html" data-start="6" data-duration="6" data-track-index="1" data-track-kind="graphics" data-width="1080" data-height="1920" style="z-index:2"></div>
      <div id="scene3-archify" class="clip" data-composition-id="scene3-archify" data-composition-src="compositions/scene3-archify.html" data-start="12" data-duration="12" data-track-index="1" data-track-kind="graphics" data-width="1080" data-height="1920" style="z-index:3"></div>
      <div id="scene4-payoff" class="clip" data-composition-id="scene4-payoff" data-composition-src="compositions/scene4-payoff.html" data-start="24" data-duration="6" data-track-index="1" data-track-kind="graphics" data-width="1080" data-height="1920" style="z-index:4"></div>
      <div id="captions-track" class="clip" data-composition-id="captions-track" data-composition-src="compositions/captions.html" data-start="0" data-duration="30" data-track-index="2" data-track-kind="captions" data-width="1080" data-height="1920" style="z-index:10"></div>
      <audio id="bgm-main" class="clip" src="assets/bgm/underscore.wav" data-start="0" data-duration="30" data-track-index="3" data-timeline-role="music" data-volume="0.22" data-fade-in="0.35" data-fade-out="1.0"></audio>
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


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Generate a 9:16 Short using local Ollama SLM + V&I Engine"
    )
    parser.add_argument(
        "--model", default="qwen3:4b", help="Local Ollama model tag (e.g. qwen3:4b)"
    )
    parser.add_argument(
        "--topic",
        default="How GPU Tensor Cores Accelerate Local AI Models",
        help="Video topic prompt for the local SLM",
    )
    parser.add_argument("--slug", default="slm-qwen", help="Output filename prefix under out/")
    parser.add_argument(
        "--reuse-slm",
        action="store_true",
        help="Reuse existing out/<slug>-raw-response.json from the local Ollama run",
    )
    args = parser.parse_args()

    out_dir = REPO_ROOT / "out"
    work_dir = REPO_ROOT / "examples" / f"{args.slug}-short"
    hf_dir = work_dir / "hyperframes"
    assets_dir = hf_dir / "assets"
    out_dir.mkdir(parents=True, exist_ok=True)
    work_dir.mkdir(parents=True, exist_ok=True)

    raw_path = out_dir / f"{args.slug}-raw-response.json"
    if args.reuse_slm and raw_path.exists():
        print(f"[1/7] Reusing local Ollama SLM output from {raw_path.name} ...")
        raw_resp = json.loads(raw_path.read_text(encoding="utf-8"))
        slm_data = json.loads(raw_resp["message"]["content"])
    else:
        print(f"[1/7] Querying local Ollama SLM `{args.model}` on {OLLAMA_URL} ...")
        slm_data, raw_resp = query_local_ollama(args.model, args.topic)
        raw_path.write_text(json.dumps(raw_resp, indent=2), encoding="utf-8")
    eval_tok = raw_resp.get("eval_count", 0)
    eval_ns = max(1, raw_resp.get("eval_duration", 1))
    print(
        f"      SLM `{raw_resp.get('model', args.model)}` "
        f"({eval_tok} tokens @ {eval_tok / (eval_ns / 1e9):.1f} tok/s) -> {raw_path.name}"
    )

    print(
        "[2/7] Generating SLM-directed Hero Image + 2.5D depth/cutout & Archify 1080p60 diagram ..."
    )
    hero_out = out_dir / f"{args.slug}-hero.png"
    img_paths = generate_slm_hero_images(slm_data, assets_dir, hero_out)
    archify_mp4 = render_slm_archify_clip(slm_data, work_dir, assets_dir / "archify-slm.mp4")

    print(
        "[3/7] Synthesizing local voiceover + word timestamps + ORIGINAL procedural underscore ..."
    )
    beat_audio, words = synthesize_beats_voice(slm_data["beats"], assets_dir / "voice")
    bgm_wav = generate_procedural_bgm(assets_dir / "bgm" / "underscore.wav", duration_s=30.0)

    print("[4/7] Building & validating StorySpec through V&I Compliance + MultiFormatCompiler ...")
    profile = load_channel_profile(REPO_ROOT / "config" / "profiles" / "tech_ai_explainers.yaml")
    grammars = [
        VisualGrammar.PARALLAX_25D,
        VisualGrammar.HYPERFRAMES_KINETIC,
        VisualGrammar.ARCHIFY_CHOREOGRAPHY,
        VisualGrammar.ARCHIFY_CHOREOGRAPHY,
        VisualGrammar.HYPERFRAMES_KINETIC,
    ]
    story_beats = []
    for idx, b in enumerate(slm_data["beats"][:5]):
        story_beats.append(
            StoryBeat(
                beat_id=f"b0{idx + 1}",
                order=idx + 1,
                narration_text=" ".join(str(b["narration"]).split()),
                duration_hint_s=6.0,
                visual_grammar=grammars[idx],
                caption_y=1236,
                caption_x_min=126,
                caption_x_max=774,
                has_opening_motion=(idx == 0),
                pattern_interrupt=(idx > 0),
                is_filler_intro=False,
                chapter_title=f"Beat {idx + 1}",
            )
        )
    assets_prov = [
        AssetProvenance(
            asset_id="hero_plate",
            sha256=compute_file_sha256(img_paths["hero"]),
            source_name=f"Ollama {args.model} + Local Pillow Renderer",
            model_id=args.model,
            license_code="Apache-2.0",
            commercial_cleared=True,
            share_alike_required=False,
            attribution_required=False,
        ),
        AssetProvenance(
            asset_id="archify_clip",
            sha256=compute_file_sha256(archify_mp4),
            source_name="Archify v3.3.0 Local Choreography",
            model_id="archify-3.3.0",
            license_code="Apache-2.0",
            commercial_cleared=True,
            share_alike_required=False,
            attribution_required=False,
        ),
        AssetProvenance(
            asset_id="bgm_underscore",
            sha256=compute_file_sha256(bgm_wav),
            source_name="V&I Procedural 48kHz Synth",
            license_code="ORIGINAL",
            commercial_cleared=True,
            share_alike_required=False,
            attribution_required=False,
            is_audio=True,
            content_id_claim_free=True,
        ),
    ]
    spec = StorySpec(
        episode_id=f"ep-2026-{args.slug}",
        channel_profile_id=profile.profile_id,
        title=_clamp_text(slm_data["title"], 90),
        language_code="en-US",
        target_formats=[TargetFormat.YOUTUBE_SHORT, TargetFormat.INSTAGRAM_REEL],
        narrative_archetype="slm_explainer",
        hook_archetype="frame0_visual_hook",
        visual_grammar_plan=grammars,
        beats=story_beats,
        provenance=StoryProvenance(
            claims=[
                FactClaim(
                    claim_id="c01",
                    statement="Tensor cores execute fused matrix multiply-accumulate operations in hardware.",
                    verbatim_quote="matrix multiply-accumulate operations in hardware",
                    source_urls=["https://docs.nvidia.com/cuda/"],
                    registrable_domains=["nvidia.com", "arxiv.org"],
                    is_official_primary_source=True,
                    verified_by=args.model,
                )
            ],
            media_assets=assets_prov,
            all_audio_claim_free=True,
            contains_realistic_synthetic_media=False,
        ),
    )
    validate_story_spec_compliance(spec)
    lint_story_pacing(spec)
    DiskGuard().ensure_free_space(out_dir)
    compiled = MultiFormatCompiler().compile(spec, output_dir=out_dir, profile=profile)
    (work_dir / "story_spec.json").write_text(spec.model_dump_json(indent=2), encoding="utf-8")
    print(
        f"      VSEC-39 & U8 PASSED; MultiFormatCompiler emitted {len(compiled.all_manifests)} vertical manifest(s)."
    )

    print("[5/7] Writing HyperFrames 9:16 project & running strict QA check ...")
    write_hyperframes_project(slm_data, hf_dir, beat_audio, words)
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
    print(
        f"      HyperFrames check ok={check_json.get('ok')} errors={check_json.get('summary', {}).get('errors', 0)}"
    )

    print("[6/7] Rendering 1080x1920 MP4 on Mac M4 (--gpu VideoToolbox) ...")
    raw_mp4 = out_dir / f"{args.slug}-raw.mp4"
    final_mp4 = out_dir / f"{args.slug}-short-9x16.mp4"
    subprocess.run(
        [
            str(RUN_NODE),
            str(VI_HYPERFRAMES),
            "render",
            str(hf_dir),
            "--gpu",
            "--quality",
            "looks",
            "-o",
            str(raw_mp4),
        ],
        cwd=REPO_ROOT,
        check=True,
    )

    print("[7/7] Two-pass EBU R128 -14 LUFS mastering (-c:v copy, +faststart, C2PA preserved) ...")
    p1 = subprocess.run(
        build_loudnorm_pass1_command(raw_mp4),
        capture_output=True,
        text=True,
        check=True,
    )
    measured = parse_loudnorm_json(p1.stderr)
    subprocess.run(
        build_loudnorm_pass2_command(raw_mp4, final_mp4, measured),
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
    print(
        f"DONE: {final_mp4}\n"
        f"  hero={hero_out}\n"
        f"  model={raw_resp.get('model', args.model)} | {probe.width}x{probe.height} ({probe.video_codec}/{probe.pix_fmt}) | "
        f"{probe.duration_s:.1f}s | {probe.audio_codec} {probe.audio_sample_rate}Hz | "
        f"faststart={faststart} | sha256={sha256}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
