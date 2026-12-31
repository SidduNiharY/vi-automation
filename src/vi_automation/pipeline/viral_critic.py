"""Automatic Viral Studio Critic (0-100) enforcing YouTube storytelling benchmarks (U33)."""

from __future__ import annotations

import re
from typing import Any, Protocol

from pydantic import BaseModel, ConfigDict, Field

PASS_SCORE_THRESHOLD = 82

VALID_CC0_SFX_CUES: frozenset[str] = frozenset(
    {
        "hook_riser",
        "whoosh_fast",
        "whoosh_soft",
        "impact_sub",
        "ui_pop",
        "ui_click",
        "heartbeat_thud",
        "tension_tick",
        "glitch_burst",
        "reveal_chime",
        "swoosh_cut",
        "bass_drop",
    }
)

SLIDESHOW_VIOLATION_ENGINES: frozenset[str] = frozenset(
    {
        "text_slide",
        "card_only",
        "slide_card",
        "static_text",
        "title_card_only",
    }
)

_GREETING_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\bhey\s+guys\b", re.IGNORECASE),
    re.compile(r"\bwelcome\s+back\b", re.IGNORECASE),
    re.compile(r"\bin\s+this\s+video\b", re.IGNORECASE),
    re.compile(r"\btoday\s+we(?:'re|\s+are)\s+going\s+to\b", re.IGNORECASE),
    re.compile(r"\bhello\s+everyone\b", re.IGNORECASE),
    re.compile(r"\bwhat'?s\s+up\s+(?:guys|everyone)\b", re.IGNORECASE),
)

_OUTRO_FILLER_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\blike\s+and\s+subscribe\b", re.IGNORECASE),
    re.compile(r"\bhit\s+the\s+subscribe\b", re.IGNORECASE),
    re.compile(r"\bdon'?t\s+forget\s+to\s+subscribe\b", re.IGNORECASE),
    re.compile(r"\bsmash\s+that\s+like\b", re.IGNORECASE),
    re.compile(r"\bthanks?\s+for\s+watching\b", re.IGNORECASE),
)

_AI_CLICHE_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\bdelve\s+into\b", re.IGNORECASE),
    re.compile(r"\bin\s+conclusion\b", re.IGNORECASE),
    re.compile(r"\bgame\s*[- ]?changer\b", re.IGNORECASE),
    re.compile(r"\blet'?s\s+dive\s+in\b", re.IGNORECASE),
    re.compile(r"\bit(?:'s|\s+is)\s+important\s+to\s+note\b", re.IGNORECASE),
    re.compile(r"\btapestry\s+of\b", re.IGNORECASE),
)

_CAUSAL_CONNECTOR_RE = re.compile(
    r"\b(therefore|but|because|until|yet|instead|triggers?|forces?|causes?|so\s+when|which\s+means)\b",
    re.IGNORECASE,
)

_TENSION_HOOK_RE = re.compile(
    r"(\?|!|\b(never|stop|one|hidden|secret|breaks?|collapses?|happens?|kills?|traps?|"
    r"seconds?|inside|actually|wrong|impossible|disappears?|burns?|freezes?)\b|\d+)",
    re.IGNORECASE,
)

_REQUIRED_ACTS: frozenset[str] = frozenset(
    {"hook", "mystery", "escalation", "climax", "twist_loop"}
)


class _BeatLike(Protocol):
    beat_id: str
    act: str
    narration: str
    visual_engine: str
    scene_3d: Any
    sfx_cue: str
    music_state: str
    target_duration_sec: float


class _PlanLike(Protocol):
    title: str
    studio_style: str
    target_format: str
    beats: list[Any]


class ViralCriticReport(BaseModel):
    """Structured 0-100 quality audit against viral YouTube studio benchmarks (U33)."""

    model_config = ConfigDict(extra="forbid")

    total_score: int = Field(ge=0, le=100)
    hook_shock: int = Field(ge=0, le=25)
    causal_tension: int = Field(ge=0, le=25)
    visual_density: int = Field(ge=0, le=25)
    audio_sfx_craft: int = Field(ge=0, le=15)
    payoff_loop: int = Field(ge=0, le=10)
    passed: bool
    has_slideshow_violation: bool = False
    beat_count: int = Field(ge=0)
    avg_beat_duration_sec: float = Field(ge=0.0)
    distinct_visual_engines: list[str] = Field(default_factory=list)
    distinct_camera_rails: list[str] = Field(default_factory=list)
    cliche_hits: list[str] = Field(default_factory=list)
    strengths: list[str] = Field(default_factory=list)
    rewrite_instructions: list[str] = Field(default_factory=list)


def _beat_field(beat: Any, key: str, default: Any = "") -> Any:
    if isinstance(beat, dict):
        return beat.get(key, default)
    return getattr(beat, key, default)


def _extract_camera_rail(beat: Any) -> str:
    scene_3d = _beat_field(beat, "scene_3d", None)
    if isinstance(scene_3d, dict):
        return str(scene_3d.get("camera_rail") or "").strip().lower()
    if scene_3d is not None:
        return str(getattr(scene_3d, "camera_rail", "") or "").strip().lower()
    return ""


def evaluate_viral_script(plan: _PlanLike | dict[str, Any]) -> ViralCriticReport:
    """Grade a `CinemaScriptPlan` (0-100) across Hook, Causal Arc, Visuals, Audio, and Loop."""
    if isinstance(plan, dict):
        beats: list[Any] = list(plan.get("beats") or [])
        target_format = str(plan.get("target_format") or "short_9x16")
    else:
        beats = list(plan.beats)
        target_format = str(plan.target_format)

    is_short = target_format == "short_9x16"
    rewrite_instructions: list[str] = []
    strengths: list[str] = []

    if not beats:
        return ViralCriticReport(
            total_score=0,
            hook_shock=0,
            causal_tension=0,
            visual_density=0,
            audio_sfx_craft=0,
            payoff_loop=0,
            passed=False,
            has_slideshow_violation=True,
            beat_count=0,
            avg_beat_duration_sec=0.0,
            rewrite_instructions=["Generate at least 12 causal visual beats before rendering."],
        )

    narrations = [str(_beat_field(b, "narration", "")).strip() for b in beats]
    acts = [str(_beat_field(b, "act", "")).strip().lower() for b in beats]
    engines = [str(_beat_field(b, "visual_engine", "")).strip().lower() for b in beats]
    sfx_cues = [str(_beat_field(b, "sfx_cue", "")).strip().lower() for b in beats]
    music_states = [str(_beat_field(b, "music_state", "")).strip().lower() for b in beats]
    durations = [max(0.5, float(_beat_field(b, "target_duration_sec", 3.0) or 3.0)) for b in beats]
    camera_rails = [rail for rail in (_extract_camera_rail(b) for b in beats) if rail]

    beat_count = len(beats)
    avg_dur = round(sum(durations) / beat_count, 2)
    distinct_engines = sorted({e for e in engines if e})
    distinct_rails = sorted(set(camera_rails))

    # --- 1. Hook Shock (0-25) ---
    beat0_text = narrations[0]
    beat0_engine = engines[0]
    beat0_words = len(beat0_text.split())
    has_greeting = any(p.search(beat0_text) for p in _GREETING_PATTERNS)

    hook_score = 0
    if has_greeting:
        rewrite_instructions.append(
            "Beat 0 contains a forbidden greeting/intro ('hey guys', 'welcome back', "
            "'in this video'); replace with immediate visual action and stakes."
        )
    else:
        hook_score += 9
        if _TENSION_HOOK_RE.search(beat0_text):
            hook_score += 7
        else:
            rewrite_instructions.append(
                "Sharpen Beat 0 with concrete stakes, a number, or an immediate causal paradox."
            )
        if 6 <= beat0_words <= 24:
            hook_score += 4
        else:
            rewrite_instructions.append(
                f"Tighten Beat 0 narration ({beat0_words} words) to 6-24 punchy spoken words."
            )
        if beat0_engine not in SLIDESHOW_VIOLATION_ENGINES and bool(beat0_engine):
            hook_score += 5
        else:
            rewrite_instructions.append(
                "Beat 0 must open on an active visual shot (blender_3d/depth_25d), not a card."
            )
    hook_score = max(0, min(25, hook_score))
    if hook_score >= 21:
        strengths.append("Immediate zero-intro visual hook with clear causal stakes.")

    # --- 2. Causal Tension (0-25) ---
    causal_hits = sum(1 for text in narrations if _CAUSAL_CONNECTOR_RE.search(text))
    acts_present = {a for a in acts if a in _REQUIRED_ACTS}

    causal_score = 0
    if len(acts_present) >= 5:
        causal_score += 11
    elif len(acts_present) >= 3:
        causal_score += 7
        missing_acts = sorted(_REQUIRED_ACTS - acts_present)
        rewrite_instructions.append(
            f"Include full 5-act tension arc (missing acts: {', '.join(missing_acts)})."
        )
    else:
        causal_score += 3
        rewrite_instructions.append(
            "Replace flat listicle structure with hook -> mystery -> escalation -> climax -> "
            "twist_loop acts."
        )

    min_causal_links = 4 if beat_count >= 10 else 2
    if causal_hits >= min_causal_links:
        causal_score += 10
    elif causal_hits >= 2:
        causal_score += 6
        rewrite_instructions.append(
            "Link more beats with explicit causal pivots ('therefore', 'but', 'because', 'until')."
        )
    else:
        causal_score += 2
        rewrite_instructions.append(
            "Script reads like disconnected facts; rewrite transitions with 'but/therefore/until'."
        )

    # Reward multi-speaker / varied rhythm
    speakers = {str(_beat_field(b, "speaker_id", "narrator")).strip().lower() for b in beats}
    causal_score += 4 if len(speakers) >= 2 else 2
    causal_score = max(0, min(25, causal_score))
    if causal_score >= 21:
        strengths.append("Strong causal 'therefore/but' narrative progression across all 5 acts.")

    # --- 3. Visual Density & Zero-Slideshow Rule (0-25) ---
    has_slideshow_violation = any(e in SLIDESHOW_VIOLATION_ENGINES or not e for e in engines)
    min_cuts = 10 if is_short else 16
    max_avg_dur = 4.2 if is_short else 6.0

    visual_score = 0
    if has_slideshow_violation:
        rewrite_instructions.append(
            "ZERO-SLIDESHOW VIOLATION: Replace all 'text_slide'/'card_only' beats with real "
            "visual engines (blender_3d, depth_25d, animated_infographic, cinematic_scene)."
        )
        visual_score = 4
    else:
        visual_score += 9
        if beat_count >= min_cuts:
            visual_score += 6
        else:
            visual_score += 2
            rewrite_instructions.append(
                f"Increase visual cut density from {beat_count} to at least {min_cuts} beats."
            )
        if avg_dur <= max_avg_dur:
            visual_score += 5
        else:
            visual_score += 1
            rewrite_instructions.append(
                f"Average beat duration ({avg_dur:.1f}s) exceeds {max_avg_dur:.1f}s cap; tighten "
                "visual cuts."
            )
        if len(distinct_engines) >= 2 and (len(distinct_rails) >= 2 or len(distinct_engines) >= 3):
            visual_score += 5
        elif len(distinct_engines) >= 2 or len(distinct_rails) >= 2:
            visual_score += 3
            rewrite_instructions.append(
                "Mix at least 2 visual engines and 2 camera rails for sustained visual motion."
            )
        else:
            rewrite_instructions.append(
                "Avoid repeating one static visual engine/camera angle across the entire script."
            )
    visual_score = max(0, min(25, visual_score))
    if not has_slideshow_violation and visual_score >= 22:
        strengths.append(
            f"Zero-slideshow visual density ({beat_count} cuts, avg {avg_dur:.1f}s, "
            f"{len(distinct_engines)} engines)."
        )

    # --- 4. Audio & SFX Craft (0-15) ---
    valid_sfx_count = sum(1 for cue in sfx_cues if cue in VALID_CC0_SFX_CUES)
    sfx_ratio = valid_sfx_count / beat_count
    has_silence_drop = any(ms == "silence_drop" for ms in music_states)

    # Check if silence_drop sits near climax/twist (second half of script)
    silence_indices = [i for i, ms in enumerate(music_states) if ms == "silence_drop"]
    silence_well_placed = any(idx >= max(1, beat_count // 2) for idx in silence_indices)

    cliche_hits: list[str] = []
    full_script = " ".join(narrations)
    for pattern in _AI_CLICHE_PATTERNS:
        found = pattern.findall(full_script)
        for match in found:
            token = match if isinstance(match, str) else " ".join(match)
            if token.lower() not in cliche_hits:
                cliche_hits.append(token.lower())

    audio_score = 0
    if sfx_ratio >= 0.80:
        audio_score += 7
    elif sfx_ratio >= 0.50:
        audio_score += 4
        rewrite_instructions.append(
            f"Only {int(sfx_ratio * 100)}% of beats have valid CC0 SFX cues; raise to >= 80%."
        )
    else:
        audio_score += 1
        rewrite_instructions.append(
            "Add action-synced CC0 SFX cues (hook_riser, whoosh_fast, impact_sub, etc.) to >= 80% "
            "of beats."
        )

    if has_silence_drop and silence_well_placed:
        audio_score += 5
    elif has_silence_drop:
        audio_score += 3
        rewrite_instructions.append(
            "Place the 'silence_drop' music_state right before the climax or final twist."
        )
    else:
        rewrite_instructions.append(
            "Add a 'silence_drop' music_state beat immediately before the climax/twist for impact."
        )

    if not cliche_hits:
        audio_score += 3
    else:
        rewrite_instructions.append(
            f"Remove AI cliché filler phrases: {', '.join(cliche_hits[:4])}."
        )
    audio_score = max(0, min(15, audio_score))
    if audio_score >= 13:
        strengths.append("Synced CC0 micro-SFX + pre-twist silence drop with zero AI cliché slop.")

    # --- 5. Payoff & Seamless Loop Ending (0-10) ---
    last_text = narrations[-1]
    last_act = acts[-1]
    has_outro_filler = any(p.search(last_text) for p in _OUTRO_FILLER_PATTERNS)

    payoff_score = 0
    if has_outro_filler and is_short:
        rewrite_instructions.append(
            "Remove 'like and subscribe' / outro filler on Shorts; end on an abrupt twist or "
            "syntactic loop into Beat 0."
        )
        payoff_score = 1
    else:
        payoff_score += 4
        if last_act in {"twist_loop", "climax"}:
            payoff_score += 4
        else:
            rewrite_instructions.append(
                "Final beat should carry act='twist_loop' with a payoff that recontextualizes "
                "Beat 0."
            )
        if len(last_text.split()) >= 5 and (
            _CAUSAL_CONNECTOR_RE.search(last_text)
            or "?" in last_text
            or "—" in last_text
            or "exact" in last_text.lower()
            or "why" in last_text.lower()
            or "which" in last_text.lower()
        ):
            payoff_score += 2
        else:
            payoff_score += 1
    payoff_score = max(0, min(10, payoff_score))
    if payoff_score >= 8:
        strengths.append("Tight payoff / seamless loop ending without outro drop-off filler.")

    total_score = hook_score + causal_score + visual_score + audio_score + payoff_score
    passed = total_score >= PASS_SCORE_THRESHOLD and not has_slideshow_violation

    return ViralCriticReport(
        total_score=total_score,
        hook_shock=hook_score,
        causal_tension=causal_score,
        visual_density=visual_score,
        audio_sfx_craft=audio_score,
        payoff_loop=payoff_score,
        passed=passed,
        has_slideshow_violation=has_slideshow_violation,
        beat_count=beat_count,
        avg_beat_duration_sec=avg_dur,
        distinct_visual_engines=distinct_engines,
        distinct_camera_rails=distinct_rails,
        cliche_hits=cliche_hits,
        strengths=strengths,
        rewrite_instructions=rewrite_instructions,
    )
