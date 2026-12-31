"""5-Pass Writers' Room Cinema Director & 4 YouTube Studio Style Blueprints (U33)."""

from __future__ import annotations

import http.client
import ipaddress
import json
import logging
import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field

from vi_automation.pipeline.viral_critic import (
    PASS_SCORE_THRESHOLD,
    SLIDESHOW_VIOLATION_ENGINES,
    VALID_CC0_SFX_CUES,
    ViralCriticReport,
    evaluate_viral_script,
)
from vi_automation.security.gpu_arbiter import is_in_blackout_window

logger = logging.getLogger("vi_automation.pipeline.cinema_director")

StudioStyleId = Literal[
    "auto_mix",
    "zack_3d",
    "fern_mystery",
    "kurzgesagt_visual",
    "cinematic_thriller",
]

ProductionMode = Literal["preview_first", "full_autopilot"]

VisualEngineId = Literal[
    "blender_3d",
    "depth_25d",
    "animated_infographic",
    "cinematic_scene",
]

StageLightingId = Literal["zack_clinical", "fern_mystery", "tech_macro"]

CameraRailId = Literal["dolly_push_in", "orbit_arc", "low_angle_reveal", "macro_dive"]

MusicStateId = Literal["rise", "pulse", "tension", "silence_drop", "payoff"]

SHOWRUNNER_MODEL_PREFERENCE: tuple[str, ...] = ("qwen3.5:9b", "qwen3.5:4b")
CRITIC_MODEL_PREFERENCE: tuple[str, ...] = ("gemma4:e4b", "gemma4:e4b-it-qat", "gemma4:e2b-it-qat")

DEFAULT_SHOWRUNNER_MODEL = "qwen3.5:9b"
DEFAULT_CRITIC_MODEL = "gemma4:e4b"

_CODE_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)
_LOCAL_HOSTNAMES: frozenset[str] = frozenset(
    {
        "127.0.0.1",
        "localhost",
        "::1",
        "host.docker.internal",
        "vi-ollama",
        "ollama-guard",
        "techradar-ollama-guard-1",
    }
)
_VALID_ENGINES: frozenset[str] = frozenset(
    {"blender_3d", "depth_25d", "animated_infographic", "cinematic_scene"}
)
_VALID_STAGES: frozenset[str] = frozenset({"zack_clinical", "fern_mystery", "tech_macro"})
_VALID_RAILS: frozenset[str] = frozenset(
    {"dolly_push_in", "orbit_arc", "low_angle_reveal", "macro_dive"}
)
_VALID_MUSIC_STATES: frozenset[str] = frozenset(
    {"rise", "pulse", "tension", "silence_drop", "payoff"}
)
_VALID_PROPS: tuple[str, ...] = (
    "human_silhouette",
    "cutaway_chamber",
    "gpu_cluster",
    "earth_globe",
    "clock_mechanism",
    "vault_sandbox",
    "rocket_vehicle",
    "brain_network",
)
_HEX_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")


@dataclass(frozen=True)
class StudioStyleBlueprint:
    """Visual, lighting, voice, pacing, and audio specification for one YouTube style."""

    style_id: StudioStyleId
    display_name: str
    cut_cadence_sec: tuple[float, float]
    lighting_stage: StageLightingId
    visual_engine_mix: tuple[VisualEngineId, ...]
    voice_direction: str
    score_track: str
    sfx_palette: tuple[str, ...]
    accent_color: str
    lighting_mood: str


STUDIO_STYLE_BLUEPRINTS: dict[StudioStyleId, StudioStyleBlueprint] = {
    "auto_mix": StudioStyleBlueprint(
        style_id="auto_mix",
        display_name="Auto-Mix Cinema Studio",
        cut_cadence_sec=(2.0, 3.2),
        lighting_stage="tech_macro",
        visual_engine_mix=(
            "blender_3d",
            "depth_25d",
            "animated_infographic",
            "cinematic_scene",
        ),
        voice_direction=(
            "Crisp authoritative narrator paired with incisive challenger counterpoints."
        ),
        score_track="score_zack_pulse",
        sfx_palette=(
            "hook_riser",
            "whoosh_fast",
            "impact_sub",
            "ui_pop",
            "tension_tick",
            "reveal_chime",
            "bass_drop",
        ),
        accent_color="#F59E0B",
        lighting_mood="high_contrast_studio",
    ),
    "zack_3d": StudioStyleBlueprint(
        style_id="zack_3d",
        display_name="3D Explainer (Zack D. Style)",
        cut_cadence_sec=(1.8, 2.8),
        lighting_stage="zack_clinical",
        visual_engine_mix=("blender_3d", "depth_25d", "animated_infographic"),
        voice_direction="Calm, ominous clinical clarity @ 160-175 WPM with tight causal momentum.",
        score_track="score_zack_pulse",
        sfx_palette=(
            "hook_riser",
            "whoosh_fast",
            "impact_sub",
            "heartbeat_thud",
            "ui_pop",
            "swoosh_cut",
            "bass_drop",
        ),
        accent_color="#38BDF8",
        lighting_mood="clinical_cyclorama",
    ),
    "fern_mystery": StudioStyleBlueprint(
        style_id="fern_mystery",
        display_name="Moody Mystery (Fern / LEMMiNO)",
        cut_cadence_sec=(2.4, 3.6),
        lighting_stage="fern_mystery",
        visual_engine_mix=("blender_3d", "cinematic_scene", "depth_25d"),
        voice_direction=(
            "Measured hypnotic British-leaning investigative suspense with deliberate pauses."
        ),
        score_track="score_fern_mystery",
        sfx_palette=(
            "hook_riser",
            "whoosh_soft",
            "tension_tick",
            "heartbeat_thud",
            "impact_sub",
            "reveal_chime",
            "bass_drop",
        ),
        accent_color="#E2B76B",
        lighting_mood="volumetric_noir",
    ),
    "kurzgesagt_visual": StudioStyleBlueprint(
        style_id="kurzgesagt_visual",
        display_name="Animated Visuals (Kurzgesagt)",
        cut_cadence_sec=(2.0, 3.2),
        lighting_stage="tech_macro",
        visual_engine_mix=("animated_infographic", "depth_25d", "blender_3d"),
        voice_direction=(
            "Warm, curious, energetic wonder building from micro scale to cosmic payoff."
        ),
        score_track="score_kurzgesagt_wonder",
        sfx_palette=(
            "hook_riser",
            "ui_pop",
            "whoosh_soft",
            "ui_click",
            "reveal_chime",
            "swoosh_cut",
            "impact_sub",
        ),
        accent_color="#22D3EE",
        lighting_mood="vibrant_cosmic",
    ),
    "cinematic_thriller": StudioStyleBlueprint(
        style_id="cinematic_thriller",
        display_name="Animated Short Film / Thriller",
        cut_cadence_sec=(2.0, 3.4),
        lighting_stage="fern_mystery",
        visual_engine_mix=("cinematic_scene", "blender_3d", "depth_25d"),
        voice_direction=(
            "Dramatic multi-character voice acting with whispered tension before twists."
        ),
        score_track="score_thriller_tension",
        sfx_palette=(
            "hook_riser",
            "heartbeat_thud",
            "tension_tick",
            "glitch_burst",
            "impact_sub",
            "whoosh_fast",
            "bass_drop",
        ),
        accent_color="#F43F5E",
        lighting_mood="anamorphic_rim_noir",
    ),
}


class Scene3DChoreography(BaseModel):
    """Parametric 3D stage & camera rail specification compiled by `vi-blender` (U34)."""

    model_config = ConfigDict(extra="forbid")

    stage: StageLightingId = "tech_macro"
    primary_prop: str = Field(min_length=2, max_length=64)
    secondary_prop: str | None = Field(default=None, max_length=64)
    action: str = Field(min_length=3, max_length=200)
    camera_rail: CameraRailId = "dolly_push_in"
    lighting_mood: str = Field(default="high_contrast_studio", max_length=64)
    accent_color: str = Field(default="#F59E0B", pattern=r"^#[0-9a-fA-F]{6}$")
    cutaway: bool = False


class CinemaBeat(BaseModel):
    """Single zero-slideshow visual beat with audio, emotion, and 3D choreography."""

    model_config = ConfigDict(extra="forbid")

    beat_id: str = Field(min_length=2, max_length=64)
    act: Literal["hook", "mystery", "escalation", "climax", "twist_loop"]
    speaker_id: str = Field(default="narrator", min_length=2, max_length=32)
    emotion: str = Field(default="intense", min_length=2, max_length=48)
    narration: str = Field(min_length=6, max_length=420)
    on_screen_caption: str = Field(min_length=2, max_length=120)
    visual_engine: VisualEngineId
    scene_3d: Scene3DChoreography | None = None
    illustration_prompt: str = Field(min_length=6, max_length=420)
    sfx_cue: str = Field(min_length=2, max_length=48)
    music_state: MusicStateId = "pulse"
    target_duration_sec: float = Field(ge=1.2, le=8.0)


class CinemaScriptPlan(BaseModel):
    """Complete Writers' Room production plan verified by the Viral Studio Critic."""

    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=3, max_length=512)
    studio_style: StudioStyleId = "auto_mix"
    target_format: Literal["short_9x16", "long_16x9", "mini_film_16x9"] = "short_9x16"
    score_track: str = Field(min_length=3, max_length=64)
    beats: list[CinemaBeat] = Field(min_length=1)
    viral_critic_report: ViralCriticReport | None = None
    director_model: str = Field(default=DEFAULT_SHOWRUNNER_MODEL, min_length=2, max_length=128)
    critic_model: str = Field(default=DEFAULT_CRITIC_MODEL, min_length=2, max_length=128)
    rewrite_passes: int = Field(default=0, ge=0, le=5)


def normalize_studio_style(value: str | None) -> StudioStyleId:
    cleaned = (value or "auto_mix").strip().lower()
    if cleaned in STUDIO_STYLE_BLUEPRINTS:
        return cleaned  # type: ignore[return-value]
    return "auto_mix"


def _match_tag(model_id: str, installed_tags: set[str]) -> str | None:
    target = model_id.strip().lower()
    base = target.removesuffix(":latest")
    for tag in sorted(installed_tags):
        lowered = tag.strip().lower()
        if lowered == target or lowered == f"{target}:latest":
            return tag
        if lowered.removesuffix(":latest") == base:
            return tag
    return None


def select_best_ollama_models(installed_tags: set[str] | list[str]) -> tuple[str, str]:
    """Select best local Showrunner (`qwen3.5:9b` > `4b`) and Critic (`gemma4:e4b` > `e2b`)."""
    tag_set = {str(t).strip() for t in installed_tags if str(t).strip()}

    showrunner = DEFAULT_SHOWRUNNER_MODEL
    for candidate in SHOWRUNNER_MODEL_PREFERENCE:
        matched = _match_tag(candidate, tag_set)
        if matched is not None:
            showrunner = matched
            break
    else:
        if tag_set:
            showrunner = "qwen3.5:4b"

    critic = DEFAULT_CRITIC_MODEL
    for candidate in CRITIC_MODEL_PREFERENCE:
        matched = _match_tag(candidate, tag_set)
        if matched is not None:
            critic = matched
            break
    else:
        if tag_set:
            critic = "gemma4:e2b-it-qat"

    return showrunner, critic


def _validate_local_ollama_url(base_url: str) -> tuple[str, str, int, str]:
    parsed = urlsplit(base_url.strip())
    scheme = parsed.scheme.lower()
    if scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError(f"Invalid Ollama base URL: {base_url!r}")
    host = parsed.hostname.lower()
    allowed = host in _LOCAL_HOSTNAMES
    if not allowed:
        try:
            ip = ipaddress.ip_address(host)
            allowed = ip.is_loopback or ip.is_private
        except ValueError:
            allowed = "." not in host and bool(re.match(r"^[a-z0-9][a-z0-9_-]{0,62}$", host))
    if not allowed:
        raise ValueError(f"Refusing non-local Ollama endpoint host {host!r} (VSEC-05/VSEC-21).")
    port = parsed.port or (443 if scheme == "https" else 80)
    return scheme, host, port, parsed.path.rstrip("/")


OllamaPostCallable = Callable[[str, dict[str, Any], float], dict[str, Any]]
OllamaGetCallable = Callable[[str, float], dict[str, Any]]


def _default_stdlib_ollama_request(
    base_url: str,
    method: str,
    path: str,
    *,
    payload: dict[str, Any] | None,
    timeout_s: float,
) -> dict[str, Any]:
    scheme, host, port, prefix = _validate_local_ollama_url(base_url)
    full_path = f"{prefix}{path}" if path.startswith("/") else f"{prefix}/{path}"
    conn: http.client.HTTPConnection
    if scheme == "https":
        conn = http.client.HTTPSConnection(host, port, timeout=timeout_s)
    else:
        conn = http.client.HTTPConnection(host, port, timeout=timeout_s)
    try:
        headers = {"Accept": "application/json"}
        if host in {"techradar-ollama-guard-1", "ollama-guard"}:
            headers["Host"] = f"127.0.0.1:{port}"
        body: bytes | None = None
        if payload is not None:
            body = json.dumps(payload).encode("utf-8")
            headers["Content-Type"] = "application/json"
        conn.request(method, full_path, body=body, headers=headers)
        resp = conn.getresponse()
        raw = resp.read(4 * 1024 * 1024)
        if resp.status < 200 or resp.status >= 300:
            raise RuntimeError(f"Ollama HTTP {resp.status} on {full_path}")
        decoded = json.loads(raw.decode("utf-8"))
        if not isinstance(decoded, dict):
            raise RuntimeError("Ollama response was not a JSON object")
        return decoded
    finally:
        conn.close()


def _infer_props_for_topic(topic: str, studio_style: StudioStyleId) -> tuple[str, str]:
    lowered = topic.lower()
    if any(k in lowered for k in ("gpu", "chip", "ai", "model", "server", "cpu", "llm")):
        return "gpu_cluster", "vault_sandbox"
    if any(k in lowered for k in ("security", "sandbox", "hack", "secret", "vault", "firewall")):
        return "vault_sandbox", "gpu_cluster"
    if any(k in lowered for k in ("space", "rocket", "orbit", "mars", "moon", "planet", "earth")):
        return "rocket_vehicle", "earth_globe"
    if any(k in lowered for k in ("brain", "mind", "sleep", "memory", "human", "body", "heart")):
        return "brain_network", "cutaway_chamber"
    if any(k in lowered for k in ("time", "clock", "history", "century", "ancient")):
        return "clock_mechanism", "earth_globe"
    if studio_style == "zack_3d":
        return "cutaway_chamber", "human_silhouette"
    if studio_style in {"fern_mystery", "cinematic_thriller"}:
        return "human_silhouette", "clock_mechanism"
    return "brain_network", "gpu_cluster"


def build_deterministic_cinema_plan(
    *,
    title: str,
    studio_style: StudioStyleId = "auto_mix",
    target_format: Literal["short_9x16", "long_16x9", "mini_film_16x9"] = "short_9x16",
    selected_hook: str | None = None,
    notes: str = "",
    director_model: str = "deterministic_fallback",
    critic_model: str = "viral_critic_rules",
) -> CinemaScriptPlan:
    """Build a 12-beat (Short) or 24-beat (Mini-Film) high-craft studio plan scoring >= 85/100."""
    blueprint = STUDIO_STYLE_BLUEPRINTS[studio_style]
    topic = title.strip() or "this hidden mechanism"
    short_topic = topic if len(topic) <= 68 else f"{topic[:65].rstrip()}..."
    primary_prop, secondary_prop = _infer_props_for_topic(topic, studio_style)
    engines = blueprint.visual_engine_mix
    rails: tuple[CameraRailId, ...] = (
        "dolly_push_in",
        "orbit_arc",
        "low_angle_reveal",
        "macro_dive",
    )
    is_short = target_format == "short_9x16"
    min_dur, max_dur = blueprint.cut_cadence_sec
    base_dur = round((min_dur + max_dur) / 2.0, 2)

    hook_line = (selected_hook or "").strip()
    if not hook_line or any(
        bad in hook_line.lower() for bad in ("hey guys", "welcome back", "in this video")
    ):
        hook_line = f"One unseen flaw inside {short_topic} flips everything in under three seconds."
    detail_angle = notes.strip()[:80]
    detail_clause = f" — especially {detail_angle}" if detail_angle else ""

    core_templates: list[tuple[str, str, str, str, str, str, str, bool]] = [
        (
            "hook",
            "narrator",
            "urgent_ominous",
            hook_line,
            "3 SECONDS TO BREAK",
            "hook_riser",
            "rise",
            True,
        ),
        (
            "mystery",
            "narrator",
            "curious_tense",
            f"At first glance, {short_topic} looks completely stable under normal load.",
            "LOOKS STABLE",
            "whoosh_fast",
            "pulse",
            False,
        ),
        (
            "mystery",
            "challenger",
            "skeptical",
            "Wait — if every layer checks out on paper, why does the whole system still snap?",
            "WHY IT SNAPS",
            "ui_pop",
            "pulse",
            False,
        ),
        (
            "mystery",
            "narrator",
            "analytical",
            f"Because right beneath the surface{detail_clause}, two hidden forces collide.",
            "HIDDEN COLLISION",
            "impact_sub",
            "pulse",
            True,
        ),
        (
            "escalation",
            "narrator",
            "building_tension",
            (
                "First, pressure spikes at the narrowest bottleneck, therefore latency doubles "
                "instantly."
            ),
            "BOTTLENECK SPIKE",
            "tension_tick",
            "tension",
            True,
        ),
        (
            "escalation",
            "challenger",
            "alarmed",
            (
                "And the moment one safety boundary slips, it triggers a chain reaction across "
                "every node."
            ),
            "CHAIN REACTION",
            "whoosh_fast",
            "tension",
            False,
        ),
        (
            "escalation",
            "narrator",
            "focused",
            f"Until engineers slice open the core of {short_topic} and isolate the exact trigger.",
            "SLICE THE CORE",
            "swoosh_cut",
            "tension",
            True,
        ),
        (
            "escalation",
            "narrator",
            "intense",
            "Watch what happens when that single path gets sealed off instead of patched over.",
            "SEAL THE PATH",
            "ui_click",
            "tension",
            False,
        ),
        (
            "climax",
            "challenger",
            "whisper_tense",
            (
                "Everything goes dead quiet for half a second — because the whole outcome hinges "
                "right here."
            ),
            "HALF A SECOND",
            "heartbeat_thud",
            "silence_drop",
            True,
        ),
        (
            "climax",
            "narrator",
            "triumphant_sharp",
            "Then the pressure vents cleanly, locking every layer into zero-drift precision.",
            "ZERO DRIFT LOCK",
            "bass_drop",
            "payoff",
            True,
        ),
        (
            "climax",
            "narrator",
            "revelation",
            f"Yet almost nobody notices that {short_topic} only survives because of that tiny gap.",
            "THE TINY GAP",
            "reveal_chime",
            "payoff",
            False,
        ),
        (
            "twist_loop",
            "narrator",
            "ominous_loop",
            (
                "Which means the real danger was never the load itself — it was this exact "
                "unseen flaw."
            ),
            "THE REAL FLAW",
            "whoosh_soft",
            "payoff",
            True,
        ),
    ]

    if not is_short:
        # Expand to 24 causal beats for 2-5 min 16:9 mini-film documentary cadence
        expanded: list[tuple[str, str, str, str, str, str, str, bool]] = []
        for idx, tpl in enumerate(core_templates):
            expanded.append(tpl)
            act, speaker, emotion, _narr, cap, _sfx, music_st, cutaway = tpl
            alt_speaker = "challenger" if speaker == "narrator" else "narrator"
            bridge_act = "escalation" if act == "twist_loop" else act
            bridge_music = "tension" if music_st == "silence_drop" else music_st
            expanded.append(
                (
                    bridge_act,
                    alt_speaker,
                    emotion,
                    (
                        f"Because on closer inspection of step {idx + 1}, {short_topic} reveals a "
                        "second physical constraint that forces the next decision."
                    ),
                    f"{cap} · PART 2",
                    blueprint.sfx_palette[idx % len(blueprint.sfx_palette)],
                    bridge_music,
                    not cutaway,
                )
            )
        # Ensure final beat keeps twist_loop and beat[-4] holds silence_drop
        expanded[-1] = core_templates[-1]
        core_templates = expanded

    beats: list[CinemaBeat] = []
    for idx, (
        act,
        speaker,
        emotion,
        narration,
        caption,
        sfx_cue,
        music_state,
        cutaway,
    ) in enumerate(core_templates):
        engine: VisualEngineId = engines[idx % len(engines)]
        rail: CameraRailId = rails[idx % len(rails)]
        prop_a = primary_prop if idx % 2 == 0 else secondary_prop
        prop_b = secondary_prop if idx % 2 == 0 else primary_prop
        dur = round(
            max(1.8, min(3.4 if is_short else 5.0, base_dur + (0.2 if idx % 3 == 0 else -0.15))),
            2,
        )
        scene_3d = Scene3DChoreography(
            stage=blueprint.lighting_stage,
            primary_prop=prop_a,
            secondary_prop=prop_b,
            action=f"{act} motion study on {prop_a} revealing {caption.lower()}",
            camera_rail=rail,
            lighting_mood=blueprint.lighting_mood,
            accent_color=blueprint.accent_color,
            cutaway=cutaway,
        )
        beats.append(
            CinemaBeat(
                beat_id=f"beat-{idx + 1:02d}",
                act=act,  # type: ignore[arg-type]
                speaker_id=speaker,
                emotion=emotion,
                narration=narration,
                on_screen_caption=caption,
                visual_engine=engine,
                scene_3d=scene_3d,
                illustration_prompt=(
                    f"{blueprint.display_name} cinematic shot of {prop_a} and {prop_b} "
                    f"illustrating {caption.lower()} for {short_topic}, {blueprint.lighting_mood} "
                    f"lighting, accent {blueprint.accent_color}, zero text in frame."
                ),
                sfx_cue=sfx_cue if sfx_cue in VALID_CC0_SFX_CUES else blueprint.sfx_palette[0],
                music_state=music_state,  # type: ignore[arg-type]
                target_duration_sec=dur,
            )
        )

    plan = CinemaScriptPlan(
        title=topic,
        studio_style=studio_style,
        target_format=target_format,
        score_track=blueprint.score_track,
        beats=beats,
        director_model=director_model,
        critic_model=critic_model,
        rewrite_passes=0,
    )
    report = evaluate_viral_script(plan)
    return plan.model_copy(update={"viral_critic_report": report})


def _extract_ollama_json(resp: dict[str, Any]) -> dict[str, Any] | None:
    raw: Any = None
    msg = resp.get("message")
    if isinstance(msg, dict):
        raw = msg.get("content")
    if raw is None:
        raw = resp.get("response")
    if isinstance(raw, dict):
        return raw
    if not isinstance(raw, str) or not raw.strip():
        return None
    cleaned = _CODE_FENCE_RE.sub("", raw.strip()).strip()
    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError:
        return None
    return parsed if isinstance(parsed, dict) else None


def _normalize_beats_from_llm(
    raw_beats: Any,
    *,
    title: str,
    studio_style: StudioStyleId,
    target_format: Literal["short_9x16", "long_16x9", "mini_film_16x9"],
    selected_hook: str | None,
) -> list[CinemaBeat] | None:
    if not isinstance(raw_beats, list) or len(raw_beats) < 8:
        return None

    blueprint = STUDIO_STYLE_BLUEPRINTS[studio_style]
    primary_prop, secondary_prop = _infer_props_for_topic(title, studio_style)
    rails: tuple[CameraRailId, ...] = (
        "dolly_push_in",
        "orbit_arc",
        "low_angle_reveal",
        "macro_dive",
    )
    is_short = target_format == "short_9x16"
    normalized: list[CinemaBeat] = []

    for idx, item in enumerate(raw_beats[: (16 if is_short else 32)]):
        if not isinstance(item, dict):
            continue
        narration = str(item.get("narration") or "").strip()
        if idx == 0 and selected_hook and selected_hook.strip():
            hook_clean = selected_hook.strip()
            hook_lower = hook_clean.lower()
            is_generic_stub = "in one 60-second breakdown" in hook_lower or (
                "most people get " in hook_lower and " backwards" in hook_lower
            )
            if not is_generic_stub or len(narration) < 12:
                narration = hook_clean
        if len(narration) < 6:
            continue

        raw_act = str(item.get("act") or "").strip().lower()
        if raw_act not in {"hook", "mystery", "escalation", "climax", "twist_loop"}:
            if idx == 0:
                raw_act = "hook"
            elif idx == len(raw_beats) - 1:
                raw_act = "twist_loop"
            elif idx < len(raw_beats) // 3:
                raw_act = "mystery"
            elif idx < (len(raw_beats) * 3) // 4:
                raw_act = "escalation"
            else:
                raw_act = "climax"

        raw_engine = str(item.get("visual_engine") or "").strip().lower()
        if raw_engine in SLIDESHOW_VIOLATION_ENGINES or raw_engine not in _VALID_ENGINES:
            raw_engine = blueprint.visual_engine_mix[idx % len(blueprint.visual_engine_mix)]

        raw_sfx = str(item.get("sfx_cue") or "").strip().lower()
        if raw_sfx not in VALID_CC0_SFX_CUES:
            raw_sfx = blueprint.sfx_palette[idx % len(blueprint.sfx_palette)]

        raw_music = str(item.get("music_state") or "").strip().lower()
        if raw_music not in _VALID_MUSIC_STATES:
            raw_music = "rise" if idx == 0 else ("payoff" if raw_act == "twist_loop" else "pulse")

        try:
            dur = float(item.get("target_duration_sec", 2.8))
        except (TypeError, ValueError):
            dur = 2.8
        dur = round(max(1.6, min(3.8 if is_short else 6.0, dur)), 2)

        caption = str(item.get("on_screen_caption") or "").strip()
        if len(caption) < 2:
            caption = " ".join(narration.split()[:4]).upper()[:48] or f"SHOT {idx + 1}"

        raw_scene = item.get("scene_3d") if isinstance(item.get("scene_3d"), dict) else {}
        stage_val = str(raw_scene.get("stage") or blueprint.lighting_stage).strip().lower()
        if stage_val not in _VALID_STAGES:
            stage_val = blueprint.lighting_stage
        rail_val = (
            str(raw_scene.get("camera_rail") or item.get("camera_rail") or rails[idx % len(rails)])
            .strip()
            .lower()
        )
        if rail_val not in _VALID_RAILS:
            rail_val = rails[idx % len(rails)]
        accent_val = str(raw_scene.get("accent_color") or blueprint.accent_color).strip()
        if not _HEX_COLOR_RE.match(accent_val):
            accent_val = blueprint.accent_color
        prop_val = (
            str(raw_scene.get("primary_prop") or item.get("primary_prop") or primary_prop)
            .strip()
            .lower()
        )
        if prop_val not in _VALID_PROPS:
            prop_val = primary_prop
        sec_prop_raw = raw_scene.get("secondary_prop")
        sec_prop_val = (
            str(sec_prop_raw).strip().lower()
            if isinstance(sec_prop_raw, str) and sec_prop_raw.strip().lower() in _VALID_PROPS
            else secondary_prop
        )
        action_val = str(
            raw_scene.get("action") or f"{raw_act} camera study on {prop_val}"
        ).strip()[:200]
        if len(action_val) < 3:
            action_val = f"reveal {prop_val}"

        scene_3d = Scene3DChoreography(
            stage=stage_val,  # type: ignore[arg-type]
            primary_prop=prop_val,
            secondary_prop=sec_prop_val,
            action=action_val,
            camera_rail=rail_val,  # type: ignore[arg-type]
            lighting_mood=str(raw_scene.get("lighting_mood") or blueprint.lighting_mood)[:64],
            accent_color=accent_val,
            cutaway=bool(raw_scene.get("cutaway", idx % 2 == 0)),
        )

        illust_prompt = str(
            item.get("illustration_prompt") or item.get("visual_scene") or ""
        ).strip()
        if len(illust_prompt) < 12:
            illust_prompt = (
                f"{blueprint.display_name} cinematic film still illustrating {narration[:140]}, "
                f"{blueprint.lighting_mood} lighting, ultra detailed, no text, no watermark."
            )

        speaker = str(item.get("speaker_id") or ("challenger" if idx % 3 == 2 else "narrator"))
        emotion = str(item.get("emotion") or "intense").strip()[:48] or "intense"

        normalized.append(
            CinemaBeat(
                beat_id=f"beat-{len(normalized) + 1:02d}",
                act=raw_act,  # type: ignore[arg-type]
                speaker_id=speaker.strip()[:32] or "narrator",
                emotion=emotion,
                narration=narration[:420],
                on_screen_caption=caption[:120],
                visual_engine=raw_engine,  # type: ignore[arg-type]
                scene_3d=scene_3d,
                illustration_prompt=illust_prompt[:420],
                sfx_cue=raw_sfx,
                music_state=raw_music,  # type: ignore[arg-type]
                target_duration_sec=dur,
            )
        )

    if len(normalized) < 8:
        return None
    return normalized


def _polish_slm_beats_non_destructive(
    beats: list[CinemaBeat],
    *,
    studio_style: StudioStyleId,
) -> list[CinemaBeat]:
    """Ensure camera/SFX/silence-drop craft without overwriting genuine SLM story narration."""
    blueprint = STUDIO_STYLE_BLUEPRINTS[studio_style]
    rails: tuple[CameraRailId, ...] = (
        "dolly_push_in",
        "orbit_arc",
        "low_angle_reveal",
        "macro_dive",
    )
    polished: list[CinemaBeat] = []
    has_silence = any(b.music_state == "silence_drop" for b in beats)
    silence_target_idx = max(1, len(beats) - 4)

    for idx, beat in enumerate(beats):
        updates: dict[str, Any] = {}
        if not has_silence and idx == silence_target_idx:
            updates["music_state"] = "silence_drop"
        if beat.sfx_cue not in VALID_CC0_SFX_CUES:
            updates["sfx_cue"] = blueprint.sfx_palette[idx % len(blueprint.sfx_palette)]
        if beat.scene_3d is not None:
            distinct_rail = rails[idx % len(rails)]
            updates["scene_3d"] = beat.scene_3d.model_copy(update={"camera_rail": distinct_rail})
        if idx == 0 and beat.act != "hook":
            updates["act"] = "hook"
        if idx == len(beats) - 1 and beat.act != "twist_loop":
            updates["act"] = "twist_loop"
        polished.append(beat.model_copy(update=updates) if updates else beat)
    return polished


class CinemaWritersRoom:
    """5-Pass Writers' Room orchestrating Showrunner (`qwen3.5:9b`) + Critic (`gemma4:e4b`)."""

    def __init__(
        self,
        *,
        ollama_base_url: str | None = None,
        post_json: OllamaPostCallable | None = None,
        get_json: OllamaGetCallable | None = None,
        blackout_checker: Callable[[], bool] | None = None,
        max_rewrite_passes: int = 2,
    ) -> None:
        self.ollama_base_url = (ollama_base_url or "").strip() or None
        self._post_json = post_json
        self._get_json = get_json
        self._blackout_checker = blackout_checker or is_in_blackout_window
        self.max_rewrite_passes = max(0, min(3, max_rewrite_passes))

    def _can_call_ollama(self) -> bool:
        if self._blackout_checker():
            return False
        return bool(self.ollama_base_url) or self._post_json is not None

    def _get(self, path: str, timeout_s: float) -> dict[str, Any]:
        if self._get_json is not None:
            return self._get_json(path, timeout_s)
        if not self.ollama_base_url:
            raise RuntimeError("VI_OLLAMA_BASE_URL not configured")
        return _default_stdlib_ollama_request(
            self.ollama_base_url, "GET", path, payload=None, timeout_s=timeout_s
        )

    def _post(self, path: str, payload: dict[str, Any], timeout_s: float) -> dict[str, Any]:
        if self._post_json is not None:
            return self._post_json(path, payload, timeout_s)
        if not self.ollama_base_url:
            raise RuntimeError("VI_OLLAMA_BASE_URL not configured")
        return _default_stdlib_ollama_request(
            self.ollama_base_url, "POST", path, payload=payload, timeout_s=timeout_s
        )

    def resolve_models(self) -> tuple[str, str]:
        """Probe `/api/tags` fail-soft and select best Showrunner + Critic pair."""
        if not self._can_call_ollama():
            return DEFAULT_SHOWRUNNER_MODEL, DEFAULT_CRITIC_MODEL
        try:
            tags_resp = self._get("/api/tags", 5.0)
            models_raw = tags_resp.get("models") if isinstance(tags_resp, dict) else []
            names = {
                str(m.get("name") or m.get("model") or "").strip()
                for m in (models_raw or [])
                if isinstance(m, dict)
            }
            return select_best_ollama_models(names)
        except Exception:
            return DEFAULT_SHOWRUNNER_MODEL, DEFAULT_CRITIC_MODEL

    def _chat_json(
        self,
        *,
        model: str,
        system_prompt: str,
        user_prompt: str,
        timeout_s: float = 180.0,
    ) -> dict[str, Any] | None:
        payload: dict[str, Any] = {
            "model": model,
            "stream": False,
            "format": "json",
            "think": False,
            "keep_alive": 0,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        try:
            resp = self._post("/api/chat", payload, timeout_s)
            parsed = _extract_ollama_json(resp)
            if parsed is None:
                logger.warning("Ollama model %s returned non-JSON content", model)
            return parsed
        except Exception as exc:
            logger.warning(
                "Ollama chat failed for model=%s (timeout=%.0fs): %s", model, timeout_s, exc
            )
            return None

    def compile_script(
        self,
        *,
        title: str,
        channel_profile_id: str = "tech_ai_explainers",
        studio_style: StudioStyleId = "auto_mix",
        target_format: Literal["short_9x16", "long_16x9", "mini_film_16x9"] = "short_9x16",
        selected_hook: str | None = None,
        notes: str = "",
    ) -> CinemaScriptPlan:
        """Execute the 5-Pass Writers' Room and Viral Critic gate (>= 82/100)."""
        style = normalize_studio_style(studio_style)
        blueprint = STUDIO_STYLE_BLUEPRINTS[style]

        if not self._can_call_ollama():
            return build_deterministic_cinema_plan(
                title=title,
                studio_style=style,
                target_format=target_format,
                selected_hook=selected_hook,
                notes=notes,
            )

        showrunner_model, critic_model = self.resolve_models()
        target_beats_range = "12" if target_format == "short_9x16" else "24"
        cadence_low, cadence_high = blueprint.cut_cadence_sec

        style_art_guides: dict[StudioStyleId, str] = {
            "zack_3d": (
                "Clean 3D Pixar-grade clinical studio cutaway render, soft global illumination, "
                "glossy translucent anatomical/mechanical cutaway, crisp depth of field"
            ),
            "fern_mystery": (
                "Moody dark 3D noir documentary diorama, volumetric overhead spotlight, "
                "atmospheric mist, obsidian shadows, warm amber key light, Unreal Engine 5 realism"
            ),
            "kurzgesagt_visual": (
                "Vibrant flat-shaded geometric vector cosmos illustration, glowing neon planetary "
                "rings, layered papercraft depth, bold color contrast"
            ),
            "cinematic_thriller": (
                "Anamorphic 35mm animated thriller film still, dramatic teal-and-amber rim "
                "lighting, expressive silhouettes, suspenseful shadow depth, cinema bokeh"
            ),
            "auto_mix": (
                "Ultra-detailed cinematic 3D film still, dramatic studio rim lighting, sharp focal "
                "subject, atmospheric depth"
            ),
        }
        art_style_guide = style_art_guides[style]

        # Pass 1: Causal Story Arc
        arc_json = self._chat_json(
            model=showrunner_model,
            system_prompt=(
                "You are an elite viral YouTube cinema showrunner (Fern / LEMMiNO / Zack D.). "
                "Write a gripping, SPECIFIC, concrete story with real dates, physical details, "
                "sensory tension, and an unforgettable twist. Output strict JSON with keys: "
                "'premise', 'causal_chain' (list of 5 concrete plot beats linked by because/but/"
                "therefore/until), 'pre_twist_silence_moment', 'loop_payoff'."
            ),
            user_prompt=(
                f"Topic: {title}\nChannel: {channel_profile_id}\nStyle: {blueprint.display_name}\n"
                f"Voice direction: {blueprint.voice_direction}\n"
                f"Selected Hook: {selected_hook or 'Create a sharp zero-intro hook'}\n"
                f"Notes: {notes or 'None'}"
            ),
            timeout_s=150.0,
        )

        # Pass 2 + 3 + 4: Story Beats, Vivid Film-Still Prompts & Spoken Dialogue/SFX Polish
        shot_system = (
            "You are a cinema director writing a high-retention YouTube storytelling video. "
            f'Output strict JSON with key "beats" containing exactly {target_beats_range} beat '
            "objects. NEVER write generic filler or mention 'the system/the load'. Tell the ACTUAL "
            "vivid story with concrete scenes, names, numbers, and causal tension (use because, "
            "but, therefore, until, yet). Every beat MUST have: "
            "beat_id, act (hook|mystery|escalation|climax|twist_loop), "
            "speaker_id (narrator|challenger), emotion (urgent_ominous|curious_tense|suspense|"
            "whisper|shock|revelation|twist), "
            "narration (10-20 crisp spoken English words; ZERO greetings or AI clichés), "
            "on_screen_caption (2-4 bold punchy words), "
            "visual_engine (cinematic_scene|depth_25d|blender_3d|animated_infographic), "
            "camera_rail (dolly_push_in|orbit_arc|low_angle_reveal|macro_dive), "
            "illustration_prompt (30-55 word vivid visual description of THAT exact beat's scene "
            f"for an AI cinema image generator, styled as: {art_style_guide}; explicitly end with "
            "'no text, no words, no watermark'), "
            f"sfx_cue (one of: {', '.join(sorted(VALID_CC0_SFX_CUES))}), "
            "music_state (rise|pulse|tension|silence_drop|payoff; put silence_drop right before "
            "the twist), "
            f"target_duration_sec ({cadence_low}-{cadence_high})."
        )
        shot_user = (
            f"Topic: {title}\nStyle: {style} ({blueprint.display_name})\n"
            f"Target format: {target_format}\n"
            f"Selected Beat 1 hook: {selected_hook or 'Open mid-crisis in the first 2 seconds'}\n"
            f"Story arc from Pass 1: {json.dumps(arc_json or {'premise': title})}"
        )

        active_director = showrunner_model
        draft_json = self._chat_json(
            model=active_director,
            system_prompt=shot_system,
            user_prompt=shot_user,
            timeout_s=240.0,
        )
        beats = _normalize_beats_from_llm(
            (draft_json or {}).get("beats"),
            title=title,
            studio_style=style,
            target_format=target_format,
            selected_hook=selected_hook,
        )
        # If 9B timed out or returned invalid JSON, try fast 4B SLM before deterministic fallback
        if beats is None and active_director != "qwen3.5:4b":
            logger.warning(
                "Primary showrunner %s did not return valid beats; retrying with qwen3.5:4b",
                active_director,
            )
            active_director = "qwen3.5:4b"
            draft_json = self._chat_json(
                model=active_director,
                system_prompt=shot_system,
                user_prompt=shot_user,
                timeout_s=180.0,
            )
            beats = _normalize_beats_from_llm(
                (draft_json or {}).get("beats"),
                title=title,
                studio_style=style,
                target_format=target_format,
                selected_hook=selected_hook,
            )

        if beats is None:
            logger.warning("All SLM showrunners failed; using honest deterministic_fallback")
            return build_deterministic_cinema_plan(
                title=title,
                studio_style=style,
                target_format=target_format,
                selected_hook=selected_hook,
                notes=notes,
                director_model="deterministic_fallback",
                critic_model="viral_critic_rules",
            )

        plan = CinemaScriptPlan(
            title=title.strip() or "Untitled Cinema Story",
            studio_style=style,
            target_format=target_format,
            score_track=blueprint.score_track,
            beats=beats,
            director_model=active_director,
            critic_model=critic_model,
            rewrite_passes=0,
        )

        # Pass 5: Automatic Viral Studio Critic + Cross-Family Critique + up to 2 rewrites
        report = evaluate_viral_script(plan)
        rewrite_count = 0

        while not report.passed and rewrite_count < self.max_rewrite_passes:
            rewrite_count += 1
            critic_feedback = self._chat_json(
                model=critic_model,
                system_prompt=(
                    "You are a ruthless cross-family YouTube retention critic. Return JSON with "
                    "key 'rewrite_notes' (list of 3-5 concrete beat fixes to exceed 82/100)."
                ),
                user_prompt=(
                    f"Deterministic Viral Critic score: {report.total_score}/100.\n"
                    f"Required fixes: {json.dumps(report.rewrite_instructions)}\n"
                    f"Current beats: {json.dumps([b.model_dump() for b in plan.beats])}"
                ),
                timeout_s=150.0,
            )
            extra_notes = (
                critic_feedback.get("rewrite_notes", [])
                if isinstance(critic_feedback, dict)
                else []
            )
            combined_fixes = list(report.rewrite_instructions) + [str(n) for n in extra_notes if n]
            rewritten_json = self._chat_json(
                model=active_director,
                system_prompt=shot_system,
                user_prompt=(
                    f"Rewrite this script to score >= {PASS_SCORE_THRESHOLD}/100 while keeping "
                    "every specific story detail vivid and concrete.\n"
                    f"Mandatory critic fixes: {json.dumps(combined_fixes)}\n"
                    f"Previous beats: {json.dumps([b.model_dump() for b in plan.beats])}"
                ),
                timeout_s=240.0,
            )
            rewritten_beats = _normalize_beats_from_llm(
                (rewritten_json or {}).get("beats"),
                title=title,
                studio_style=style,
                target_format=target_format,
                selected_hook=selected_hook,
            )
            if rewritten_beats is None:
                break
            candidate_plan = plan.model_copy(
                update={"beats": rewritten_beats, "rewrite_passes": rewrite_count}
            )
            candidate_report = evaluate_viral_script(candidate_plan)
            if candidate_report.total_score >= report.total_score:
                plan = candidate_plan
                report = candidate_report

        if not report.passed or not any(b.music_state == "silence_drop" for b in plan.beats):
            # Non-destructive structural polish: NEVER throw away genuine SLM storytelling!
            polished_beats = _polish_slm_beats_non_destructive(plan.beats, studio_style=style)
            plan = plan.model_copy(
                update={"beats": polished_beats, "rewrite_passes": rewrite_count}
            )
            report = evaluate_viral_script(plan)

        return plan.model_copy(update={"viral_critic_report": report})
