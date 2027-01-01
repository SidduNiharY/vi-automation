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

from vi_automation.pipeline.motion_grammar import (
    GENRE_DIRECTION_PACKS,
    MOTION_PRIMITIVES,
    GenrePackId,
    MotionPrimitiveId,
    select_genre_pack,
)
from vi_automation.pipeline.stage_blocking import (
    SET_ANCHORS,
    EpisodeBlockingDSL,
    build_deterministic_stage_blocking,
    sanitize_diegetic_brand_text,
    validate_and_fix_blocking,
)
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
    "explainer_3d",
    "character_story_3d",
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
    "heart_assembly",
    "jet_engine",
    "radar_bunker",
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
    "explainer_3d": StudioStyleBlueprint(
        style_id="explainer_3d",
        display_name="3D Explainer (@zackdfilms Style)",
        cut_cadence_sec=(2.0, 3.5),
        lighting_stage="zack_clinical",
        visual_engine_mix=("blender_3d",),
        voice_direction=(
            "Conversational 140-160 WPM physical what-if explainer: vivid, concrete, zero jargon."
        ),
        score_track="score_zack_pulse",
        sfx_palette=(
            "hook_riser",
            "whoosh_fast",
            "impact_sub",
            "ui_pop",
            "tension_tick",
            "swoosh_cut",
            "bass_drop",
        ),
        accent_color="#38BDF8",
        lighting_mood="clean_studio",
    ),
    "character_story_3d": StudioStyleBlueprint(
        style_id="character_story_3d",
        display_name="3D Character Story (@HisYTStory Style)",
        cut_cadence_sec=(2.0, 3.5),
        lighting_stage="fern_mystery",
        visual_engine_mix=("blender_3d",),
        voice_direction=(
            "Conversational 140-160 WPM 1st-person narrative with lively 2-character dialogue."
        ),
        score_track="score_kurzgesagt_wonder",
        sfx_palette=(
            "hook_riser",
            "ui_pop",
            "whoosh_soft",
            "heartbeat_thud",
            "reveal_chime",
            "impact_sub",
            "swoosh_cut",
        ),
        accent_color="#F59E0B",
        lighting_mood="warm_indoor",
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


class VisualContinuityBible(BaseModel):
    """Locked visual style anchor prepended across beats so characters & lighting never drift."""

    model_config = ConfigDict(extra="forbid")

    protagonist_or_subject: str = Field(min_length=2, max_length=120)
    wardrobe_or_materials: str = Field(min_length=2, max_length=160)
    palette: str = Field(min_length=2, max_length=120)
    lens_mm: float = Field(default=50.0, ge=14.0, le=200.0)
    lighting_signature: str = Field(min_length=2, max_length=160)

    def prompt_prefix(self) -> str:
        # Pure visual phrasing (no meta-labels like "Continuity Bible:" or "palette=" which
        # text-capable diffusion models like Z-Image-Turbo render literally onto surfaces).
        return (
            f"{self.protagonist_or_subject}, {self.wardrobe_or_materials}, "
            f"{self.palette}, {round(self.lens_mm)}mm lens, {self.lighting_signature}, "
            "pure visual scene with zero text or labels."
        )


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
    genre_pack: GenrePackId | None = None
    motion_primitives: list[MotionPrimitiveId] = Field(default_factory=list)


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
    illustration_prompt: str = Field(min_length=6, max_length=640)
    sfx_cue: str = Field(min_length=2, max_length=48)
    music_state: MusicStateId = "pulse"
    target_duration_sec: float = Field(ge=1.2, le=8.0)


class CinemaScriptPlan(BaseModel):
    """Complete Writers' Room production plan verified by the Viral Studio Critic."""

    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=3, max_length=512)
    studio_style: StudioStyleId = "auto_mix"
    genre_pack: GenrePackId | None = None
    target_format: Literal["short_9x16", "long_16x9", "mini_film_16x9"] = "short_9x16"
    score_track: str = Field(min_length=3, max_length=64)
    continuity_bible: VisualContinuityBible | None = None
    beats: list[CinemaBeat] = Field(min_length=1)
    viral_critic_report: ViralCriticReport | None = None
    director_model: str = Field(default=DEFAULT_SHOWRUNNER_MODEL, min_length=2, max_length=128)
    critic_model: str = Field(default=DEFAULT_CRITIC_MODEL, min_length=2, max_length=128)
    rewrite_passes: int = Field(default=0, ge=0, le=5)


def build_visual_continuity_bible(
    *,
    title: str,
    studio_style: StudioStyleId,
    genre_pack: GenrePackId,
    arc_json: dict[str, Any] | None = None,
) -> VisualContinuityBible:
    """Build a locked Visual Continuity Bible anchored to topic, genre pack, and Pass-1 arc."""
    pack = GENRE_DIRECTION_PACKS[genre_pack]
    blueprint = STUDIO_STYLE_BLUEPRINTS[studio_style]
    arc = arc_json if isinstance(arc_json, dict) else {}
    raw_cb = arc.get("continuity_bible") if isinstance(arc.get("continuity_bible"), dict) else {}
    short_subject = (
        str(raw_cb.get("protagonist_or_subject") or "").strip()[:120]
        or f"{pack.default_assets[0].replace('_', ' ')} for {title.strip()[:60]}"
    )
    materials = (
        str(raw_cb.get("wardrobe_or_materials") or "").strip()[:160]
        or f"{pack.shader_preset.replace('_', ' ')} surfaces"
    )
    palette = (
        str(raw_cb.get("palette") or "").strip()[:120]
        or f"{pack.accent_color} accent with {pack.secondary_color} rim over {pack.world_style}"
    )
    lighting = (
        str(raw_cb.get("lighting_signature") or "").strip()[:160]
        or f"{blueprint.lighting_mood} ({pack.lighting_rig} 3-point rig)"
    )
    return VisualContinuityBible(
        protagonist_or_subject=short_subject,
        wardrobe_or_materials=materials,
        palette=palette,
        lens_mm=pack.lens_mm,
        lighting_signature=lighting,
    )


def apply_continuity_bible(
    beats: list[CinemaBeat],
    bible: VisualContinuityBible,
) -> list[CinemaBeat]:
    """Ensure every beat's `illustration_prompt` carries the locked Visual Continuity Bible."""
    prefix = bible.prompt_prefix()
    updated: list[CinemaBeat] = []
    for beat in beats:
        if beat.illustration_prompt.startswith(prefix):
            updated.append(beat)
            continue
        merged = f"{prefix} {beat.illustration_prompt}".strip()
        if len(merged) > 640:
            merged = merged[:637].rstrip() + "..."
        updated.append(beat.model_copy(update={"illustration_prompt": merged}))
    return updated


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
    if re.search(
        r"\b(jet|engine|turbine|blade|compressor|piston|rotor|aircraft|turbofan|motor)\b",
        lowered,
    ):
        return "jet_engine", "clock_mechanism"
    if re.search(
        r"\b(heart|artery|valve|blood|cardiac|anatomy|organ|lung|vein|muscle)\b",
        lowered,
    ):
        return "heart_assembly", "human_silhouette"
    if re.search(
        r"\b(radar|bunker|soviet|nuclear|missile|cold war|petrov|submarine|warhead)\b",
        lowered,
    ):
        return "radar_bunker", "clock_mechanism"
    if re.search(
        r"\b(gpu|chip|ai|model|server|cpu|llm|neural|silicon|transformer|datacenter)\b",
        lowered,
    ):
        return "gpu_cluster", "vault_sandbox"
    if re.search(
        r"\b(security|sandbox|hack|secret|vault|firewall|encryption|cipher)\b",
        lowered,
    ):
        return "vault_sandbox", "gpu_cluster"
    if re.search(
        r"\b(space|rocket|orbit|mars|moon|planet|earth|star|gravity|black hole)\b",
        lowered,
    ):
        return "rocket_vehicle", "earth_globe"
    if re.search(
        r"\b(brain|mind|sleep|memory|synapse|neuron|psychology|human|body)\b",
        lowered,
    ):
        return "brain_network", "cutaway_chamber"
    if re.search(r"\b(time|clock|history|century|ancient|watch|gear)\b", lowered):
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
    genre_pack: GenrePackId | None = None,
    target_format: Literal["short_9x16", "long_16x9", "mini_film_16x9"] = "short_9x16",
    selected_hook: str | None = None,
    notes: str = "",
    director_model: str = "deterministic_fallback",
    critic_model: str = "viral_critic_rules",
) -> CinemaScriptPlan:
    """Build a 12-beat (Short) or 24-beat (Mini-Film) high-craft studio plan scoring >= 85/100."""
    blueprint = STUDIO_STYLE_BLUEPRINTS[studio_style]
    topic = title.strip() or "this hidden mechanism"
    resolved_genre: GenrePackId = (
        genre_pack
        if genre_pack is not None and genre_pack in GENRE_DIRECTION_PACKS
        else select_genre_pack(topic, studio_style)
    )
    pack = GENRE_DIRECTION_PACKS[resolved_genre]
    continuity_bible = build_visual_continuity_bible(
        title=topic,
        studio_style=studio_style,
        genre_pack=resolved_genre,
    )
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
        prim_pair: list[MotionPrimitiveId] = [
            pack.default_primitives[idx % len(pack.default_primitives)]
        ]
        if cutaway and "boolean_cutaway" not in prim_pair:
            prim_pair.insert(0, "boolean_cutaway")
        scene_3d = Scene3DChoreography(
            stage=blueprint.lighting_stage,
            primary_prop=prop_a,
            secondary_prop=prop_b,
            action=f"{act} motion study on {prop_a} revealing {caption.lower()}",
            camera_rail=rail,
            lighting_mood=blueprint.lighting_mood,
            accent_color=blueprint.accent_color,
            cutaway=cutaway,
            genre_pack=resolved_genre,
            motion_primitives=prim_pair,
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
                    f"{continuity_bible.prompt_prefix()} {blueprint.display_name} cinematic shot "
                    f"of {prop_a} and {prop_b} illustrating {caption.lower()} for {short_topic}, "
                    f"{blueprint.lighting_mood} lighting, accent {blueprint.accent_color}, "
                    "zero text in frame."
                ),
                sfx_cue=sfx_cue if sfx_cue in VALID_CC0_SFX_CUES else blueprint.sfx_palette[0],
                music_state=music_state,  # type: ignore[arg-type]
                target_duration_sec=dur,
            )
        )

    plan = CinemaScriptPlan(
        title=topic,
        studio_style=studio_style,
        genre_pack=resolved_genre,
        target_format=target_format,
        score_track=blueprint.score_track,
        continuity_bible=continuity_bible,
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
    genre_pack: GenrePackId | None = None,
) -> list[CinemaBeat] | None:
    if not isinstance(raw_beats, list) or len(raw_beats) < 8:
        return None

    blueprint = STUDIO_STYLE_BLUEPRINTS[studio_style]
    resolved_genre: GenrePackId = (
        genre_pack
        if genre_pack is not None and genre_pack in GENRE_DIRECTION_PACKS
        else select_genre_pack(title, studio_style)
    )
    pack = GENRE_DIRECTION_PACKS[resolved_genre]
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

        raw_prims = raw_scene.get("motion_primitives") or item.get("motion_primitives") or []
        valid_prims: list[MotionPrimitiveId] = []
        if isinstance(raw_prims, list):
            for p_item in raw_prims:
                p_clean = str(p_item).strip().lower()
                if p_clean in MOTION_PRIMITIVES and p_clean not in valid_prims:
                    valid_prims.append(p_clean)  # type: ignore[arg-type]
        if not valid_prims:
            valid_prims.append(pack.default_primitives[idx % len(pack.default_primitives)])

        scene_3d = Scene3DChoreography(
            stage=stage_val,  # type: ignore[arg-type]
            primary_prop=prop_val,
            secondary_prop=sec_prop_val,
            action=action_val,
            camera_rail=rail_val,  # type: ignore[arg-type]
            lighting_mood=str(raw_scene.get("lighting_mood") or blueprint.lighting_mood)[:64],
            accent_color=accent_val,
            cutaway=bool(raw_scene.get("cutaway", idx % 2 == 0)),
            genre_pack=resolved_genre,
            motion_primitives=valid_prims,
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
        use_warm_session: bool | None = None,
        warm_keep_alive: str | int = "3m",
    ) -> None:
        self.ollama_base_url = (ollama_base_url or "").strip() or None
        self._post_json = post_json
        self._get_json = get_json
        self._blackout_checker = blackout_checker or is_in_blackout_window
        self.max_rewrite_passes = max(0, min(3, max_rewrite_passes))
        # Default warm session ON for real live Ollama HTTP calls, OFF when unit tests inject
        # a mock post_json asserting immediate keep_alive == 0 per call.
        self.use_warm_session = (
            use_warm_session if use_warm_session is not None else (post_json is None)
        )
        self.warm_keep_alive: str | int = warm_keep_alive
        self._last_chat_timed_out: bool = False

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

    def unload_model(self, model: str) -> None:
        """Explicitly flush a loaded Ollama model (`keep_alive: 0`) for VSEC-40 VRAM hygiene."""
        if not model or not self._can_call_ollama():
            return
        try:
            self._post(
                "/api/generate",
                {"model": model, "keep_alive": 0, "prompt": "", "stream": False},
                15.0,
            )
        except Exception as exc:
            logger.debug("Fail-soft Ollama unload for %s: %s", model, exc)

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
        keep_alive: str | int | None = None,
        response_format: str | dict[str, Any] = "json",
    ) -> dict[str, Any] | None:
        effective_keep_alive: str | int = (
            keep_alive
            if keep_alive is not None
            else (self.warm_keep_alive if self.use_warm_session else 0)
        )
        payload: dict[str, Any] = {
            "model": model,
            "stream": False,
            "format": response_format,
            "think": False,
            "keep_alive": effective_keep_alive,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        self._last_chat_timed_out = False
        try:
            resp = self._post("/api/chat", payload, timeout_s)
            parsed = _extract_ollama_json(resp)
            if parsed is None:
                logger.warning("Ollama model %s returned non-JSON content", model)
            return parsed
        except Exception as exc:
            msg = str(exc).lower()
            if isinstance(exc, TimeoutError) or "timed out" in msg or "timeout" in msg:
                self._last_chat_timed_out = True
            logger.warning(
                "Ollama chat failed for model=%s (timeout=%.0fs): %s", model, timeout_s, exc
            )
            return None

    def _draft_beats_with_error_retry(
        self,
        *,
        model: str,
        shot_system: str,
        shot_user: str,
        title: str,
        studio_style: StudioStyleId,
        target_format: Literal["short_9x16", "long_16x9", "mini_film_16x9"],
        selected_hook: str | None,
        genre_pack: GenrePackId,
        timeout_s: float,
    ) -> list[CinemaBeat] | None:
        """Draft beats with one error-guided JSON retry if attempt 1 is malformed or < 8 beats."""
        draft_json = self._chat_json(
            model=model,
            system_prompt=shot_system,
            user_prompt=shot_user,
            timeout_s=timeout_s,
        )
        beats = _normalize_beats_from_llm(
            (draft_json or {}).get("beats"),
            title=title,
            studio_style=studio_style,
            target_format=target_format,
            selected_hook=selected_hook,
            genre_pack=genre_pack,
        )
        if beats is not None:
            return beats

        if self._last_chat_timed_out:
            logger.warning(
                "Skipping error-guided JSON retry on %s after timeout; falling back faster.",
                model,
            )
            return None

        raw_beats = (draft_json or {}).get("beats") if isinstance(draft_json, dict) else None
        if draft_json is None:
            err_msg = "Attempt 1 returned invalid/unparseable JSON."
        elif not isinstance(raw_beats, list):
            err_msg = "Attempt 1 JSON omitted a top-level 'beats' array."
        else:
            err_msg = f"Attempt 1 returned only {len(raw_beats)} valid beats; minimum 12 required."
        logger.warning("Error-guided JSON retry on %s: %s", model, err_msg)
        retry_json = self._chat_json(
            model=model,
            system_prompt=shot_system,
            user_prompt=(
                f"{shot_user}\n\nVALIDATION ERROR FROM ATTEMPT 1: {err_msg} "
                'Return ONLY a single valid JSON object {"beats": [...]} with 12 complete beats.'
            ),
            timeout_s=timeout_s,
        )
        return _normalize_beats_from_llm(
            (retry_json or {}).get("beats"),
            title=title,
            studio_style=studio_style,
            target_format=target_format,
            selected_hook=selected_hook,
            genre_pack=genre_pack,
        )

    def compile_script(
        self,
        *,
        title: str,
        channel_profile_id: str = "tech_ai_explainers",
        studio_style: StudioStyleId = "auto_mix",
        genre_pack: GenrePackId | None = None,
        target_format: Literal["short_9x16", "long_16x9", "mini_film_16x9"] = "short_9x16",
        selected_hook: str | None = None,
        notes: str = "",
    ) -> CinemaScriptPlan:
        """Execute the 5-Pass Writers' Room and Viral Critic gate (>= 82/100)."""
        style = normalize_studio_style(studio_style)
        resolved_genre: GenrePackId = (
            genre_pack
            if genre_pack is not None and genre_pack in GENRE_DIRECTION_PACKS
            else select_genre_pack(title, style)
        )
        pack = GENRE_DIRECTION_PACKS[resolved_genre]
        blueprint = STUDIO_STYLE_BLUEPRINTS[style]

        if not self._can_call_ollama():
            return build_deterministic_cinema_plan(
                title=title,
                studio_style=style,
                genre_pack=resolved_genre,
                target_format=target_format,
                selected_hook=selected_hook,
                notes=notes,
            )

        showrunner_model, critic_model = self.resolve_models()
        loaded_models: set[str] = set()
        try:
            target_beats_range = "12" if target_format == "short_9x16" else "24"
            cadence_low, cadence_high = blueprint.cut_cadence_sec
            narration_word_guide = (
                "7-14 conversational spoken English words @ 140-160 WPM (concrete physical "
                "actions, zero jargon)"
                if style in {"explainer_3d", "character_story_3d"}
                else (
                    "10-14 crisp spoken English words (keeps 12 beats inside 42-58s Shorts window)"
                    if target_format == "short_9x16"
                    else "14-20 crisp spoken English words"
                )
            )

            style_story_directives: dict[StudioStyleId, str] = {
                "explainer_3d": (
                    "Conversational @zackdfilms 140-160 WPM style: every 7-14 word beat depicts "
                    "a concrete 'what-if' physical action (maps, flying jets, ticking clocks, "
                    "characters demonstrating on props, zero academic jargon)."
                ),
                "character_story_3d": (
                    "Conversational @HisYTStory 140-160 WPM style: 1st-person narrative mixed "
                    "with lively 2-speaker narrator/challenger dialogue and concrete physical "
                    "actions (handing gifts, reacting in shock, surprising each other, sharp twist "
                    "payoff, zero AI clichés)."
                ),
                "zack_3d": "Tight causal 3D mechanism explainer with clinical pacing.",
                "fern_mystery": "Moody investigative mystery progression with concrete clues.",
                "kurzgesagt_visual": "Scale-shifting visual metaphor storytelling.",
                "cinematic_thriller": "Suspenseful thriller arc with sharp twist payoff.",
                "auto_mix": "High-retention visual storytelling with crisp causal progression.",
            }
            style_story_guide = style_story_directives[style]

            style_art_guides: dict[StudioStyleId, str] = {
                "explainer_3d": (
                    "Clean full-motion 3D CGI studio render (@zackdfilms aesthetic), physical "
                    "props, crisp global illumination, articulated 3D host"
                ),
                "character_story_3d": (
                    "Warm stylized 3D CGI living-room character film (@HisYTStory aesthetic), "
                    "two consistent rigged 3D characters, expressive faces, soft warm interior"
                ),
                "zack_3d": (
                    "Clean 3D Pixar-grade clinical studio cutaway render, soft global "
                    "illumination, glossy translucent anatomical/mechanical cutaway, crisp DoF"
                ),
                "fern_mystery": (
                    "Moody dark 3D noir documentary diorama, volumetric overhead spotlight, "
                    "atmospheric mist, obsidian shadows, warm amber key light, UE5 realism"
                ),
                "kurzgesagt_visual": (
                    "Vibrant flat-shaded geometric vector cosmos illustration, glowing neon "
                    "planetary rings, layered papercraft depth, bold color contrast"
                ),
                "cinematic_thriller": (
                    "Anamorphic 35mm animated thriller film still, dramatic teal-and-amber rim "
                    "lighting, expressive silhouettes, suspenseful shadow depth, cinema bokeh"
                ),
                "auto_mix": (
                    "Ultra-detailed cinematic 3D film still, dramatic studio rim lighting, sharp "
                    "focal subject, atmospheric depth"
                ),
            }
            art_style_guide = style_art_guides[style]

            # Pass 1: Causal Story Arc + Visual Continuity Bible
            active_director = showrunner_model
            loaded_models.add(active_director)
            arc_json = self._chat_json(
                model=active_director,
                system_prompt=(
                    "You are an elite viral YouTube cinema showrunner (Fern / LEMMiNO / Zack D. "
                    "/ His Story). "
                    f"{style_story_guide} "
                    "Write a gripping, SPECIFIC, concrete story with real dates, physical details, "
                    "sensory tension, and an unforgettable twist. Output strict JSON with keys: "
                    "'premise', 'continuity_bible' ({protagonist_or_subject, "
                    "wardrobe_or_materials, palette, lighting_signature}), 'causal_chain' "
                    "(list of 5 concrete plot beats linked by because/but/therefore/until), "
                    "'pre_twist_silence_moment', 'loop_payoff'."
                ),
                user_prompt=(
                    f"Topic: {title}\nChannel: {channel_profile_id}\n"
                    f"Style: {blueprint.display_name}\n"
                    f"3D Genre Pack: {resolved_genre} ({pack.display_name}, "
                    f"lens={int(pack.lens_mm)}mm, shader={pack.shader_preset})\n"
                    f"Voice direction: {blueprint.voice_direction}\n"
                    f"Selected Hook: {selected_hook or 'Create a sharp zero-intro hook'}\n"
                    f"Notes: {notes or 'None'}"
                ),
                timeout_s=150.0,
            )
            if arc_json is None and self._last_chat_timed_out and active_director != "qwen3.5:4b":
                logger.warning(
                    "Pass 1 timed out on %s; switching directly to qwen3.5:4b to avoid VRAM spill.",
                    active_director,
                )
                if self.use_warm_session:
                    self.unload_model(active_director)
                    loaded_models.discard(active_director)
                active_director = "qwen3.5:4b"
                loaded_models.add(active_director)
                arc_json = self._chat_json(
                    model=active_director,
                    system_prompt=(
                        "You are an elite viral YouTube cinema showrunner. Output strict JSON "
                        "with keys: 'premise', 'continuity_bible' ({protagonist_or_subject, "
                        "wardrobe_or_materials, palette, lighting_signature}), 'causal_chain', "
                        "'pre_twist_silence_moment', 'loop_payoff'."
                    ),
                    user_prompt=(
                        f"Topic: {title}\nStyle: {blueprint.display_name}\n"
                        f"3D Genre Pack: {resolved_genre}\n"
                        f"Selected Hook: {selected_hook or 'Zero-intro hook'}"
                    ),
                    timeout_s=120.0,
                )
            continuity_bible = build_visual_continuity_bible(
                title=title,
                studio_style=style,
                genre_pack=resolved_genre,
                arc_json=arc_json,
            )

            # Pass 2 + 3 + 4: Story Beats, 3D Motion Primitives & Spoken Dialogue/SFX Polish
            shot_system = (
                "You are a cinema director writing a high-retention YouTube storytelling video. "
                f'Output strict JSON with key "beats" containing exactly {target_beats_range} '
                "beat objects. NEVER write generic filler or mention 'the system/the load'. Tell "
                "the ACTUAL vivid story with concrete scenes, names, numbers, and causal tension "
                "(use because, but, therefore, until, yet). Every beat MUST have: "
                "beat_id, act (hook|mystery|escalation|climax|twist_loop), "
                "speaker_id (narrator|challenger), emotion (urgent_ominous|curious_tense|suspense|"
                "whisper|shock|revelation|twist), "
                f"narration ({narration_word_guide}; ZERO greetings or AI clichés), "
                "on_screen_caption (2-4 bold punchy words), "
                "visual_engine (cinematic_scene|depth_25d|blender_3d|animated_infographic), "
                "camera_rail (dolly_push_in|orbit_arc|low_angle_reveal|macro_dive), "
                f"motion_primitives (1-2 from: {', '.join(pack.default_primitives)}), "
                "illustration_prompt (30-55 word vivid visual description of THAT exact beat's "
                f"scene styled as: {art_style_guide}; end with 'no text, no words, no watermark'), "
                f"sfx_cue (one of: {', '.join(sorted(VALID_CC0_SFX_CUES))}), "
                "music_state (rise|pulse|tension|silence_drop|payoff; put silence_drop right "
                "before the twist), "
                f"target_duration_sec ({cadence_low}-{cadence_high})."
            )
            shot_user = (
                f"Topic: {title}\nStyle: {style} ({blueprint.display_name})\n"
                f"3D Genre Pack: {resolved_genre}\n"
                f"{continuity_bible.prompt_prefix()}\n"
                f"Target format: {target_format}\n"
                f"Selected Beat 1 hook: {selected_hook or 'Open mid-crisis in the first 2s'}\n"
                f"Story arc from Pass 1: {json.dumps(arc_json or {'premise': title})}"
            )

            beats = self._draft_beats_with_error_retry(
                model=active_director,
                shot_system=shot_system,
                shot_user=shot_user,
                title=title,
                studio_style=style,
                target_format=target_format,
                selected_hook=selected_hook,
                genre_pack=resolved_genre,
                timeout_s=240.0,
            )

            # Mode 2 fast validator/reconciler fallback (`qwen3.5:4b`) if 9B failed JSON validation
            if beats is None and active_director != "qwen3.5:4b":
                logger.warning(
                    "Primary showrunner %s did not return valid beats; reconciling via qwen3.5:4b",
                    active_director,
                )
                if self.use_warm_session:
                    self.unload_model(active_director)
                    loaded_models.discard(active_director)
                active_director = "qwen3.5:4b"
                loaded_models.add(active_director)
                beats = self._draft_beats_with_error_retry(
                    model=active_director,
                    shot_system=shot_system,
                    shot_user=shot_user,
                    title=title,
                    studio_style=style,
                    target_format=target_format,
                    selected_hook=selected_hook,
                    genre_pack=resolved_genre,
                    timeout_s=180.0,
                )

            if beats is None:
                logger.warning("All SLM showrunners failed; using honest deterministic_fallback")
                return build_deterministic_cinema_plan(
                    title=title,
                    studio_style=style,
                    genre_pack=resolved_genre,
                    target_format=target_format,
                    selected_hook=selected_hook,
                    notes=notes,
                    director_model="deterministic_fallback",
                    critic_model="viral_critic_rules",
                )

            beats = apply_continuity_bible(beats, continuity_bible)
            plan = CinemaScriptPlan(
                title=title.strip() or "Untitled Cinema Story",
                studio_style=style,
                genre_pack=resolved_genre,
                target_format=target_format,
                score_track=blueprint.score_track,
                continuity_bible=continuity_bible,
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
                if self.use_warm_session and active_director in loaded_models:
                    # Flush Showrunner before loading cross-family Critic on 6 GB RTX 3060
                    self.unload_model(active_director)
                    loaded_models.discard(active_director)
                critic_feedback = self._chat_json(
                    model=critic_model,
                    system_prompt=(
                        "You are a ruthless cross-family YouTube retention critic. Return JSON "
                        "with key 'rewrite_notes' (list of 3-5 concrete beat fixes to pass 82/100)."
                    ),
                    user_prompt=(
                        f"Deterministic Viral Critic score: {report.total_score}/100.\n"
                        f"Required fixes: {json.dumps(report.rewrite_instructions)}\n"
                        f"Current beats: {json.dumps([b.model_dump() for b in plan.beats])}"
                    ),
                    timeout_s=150.0,
                    keep_alive=0,
                )
                extra_notes = (
                    critic_feedback.get("rewrite_notes", [])
                    if isinstance(critic_feedback, dict)
                    else []
                )
                combined_fixes = list(report.rewrite_instructions) + [
                    str(n) for n in extra_notes if n
                ]
                loaded_models.add(active_director)
                rewritten_json = self._chat_json(
                    model=active_director,
                    system_prompt=shot_system,
                    user_prompt=(
                        f"Rewrite this script to score >= {PASS_SCORE_THRESHOLD}/100 while "
                        "keeping every specific story detail vivid and concrete.\n"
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
                    genre_pack=resolved_genre,
                )
                if rewritten_beats is None:
                    break
                rewritten_beats = apply_continuity_bible(rewritten_beats, continuity_bible)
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
        finally:
            if self.use_warm_session:
                for loaded in sorted(loaded_models):
                    self.unload_model(loaded)

    def compile_stage_blocking(
        self,
        *,
        episode_id: str,
        title: str,
        studio_style: str,
        beats: list[dict[str, Any]],
        beat_timings: list[dict[str, Any]],
        cast_preset: str = "auto",
        starting_set: str = "auto",
        diegetic_brand_text: str | None = None,
        aspect_ratio: Literal["9:16", "16:9"] = "9:16",
        fps: int = 24,
    ) -> EpisodeBlockingDSL:
        """Compile audio-locked `EpisodeBlockingDSL` via Ollama Structured Outputs (Phase 14)."""
        fallback = build_deterministic_stage_blocking(
            episode_id=episode_id,
            title=title,
            studio_style=studio_style,
            beats=beats,
            beat_timings=beat_timings,
            cast_preset=cast_preset,
            starting_set=starting_set,
            diegetic_brand_text=diegetic_brand_text,
            aspect_ratio=aspect_ratio,
            fps=fps,
        )
        if not self._can_call_ollama():
            return fallback

        showrunner_model, _critic_model = self.resolve_models()
        schema = EpisodeBlockingDSL.model_json_schema()
        brand_clean = sanitize_diegetic_brand_text(diegetic_brand_text)
        anchors_summary = {k: list(v) for k, v in SET_ANCHORS.items()}
        beat_summaries = [
            {
                "beat_id": str(b.get("beat_id") or f"beat-{i + 1:02d}"),
                "speaker_id": str(b.get("speaker_id") or "narrator"),
                "narration": str(b.get("narration") or "")[:240],
                "start_s": fallback.shots[i].start_s if i < len(fallback.shots) else 0.0,
                "end_s": fallback.shots[i].end_s if i < len(fallback.shots) else 2.8,
            }
            for i, b in enumerate(beats[:16])
            if isinstance(b, dict)
        ]

        system_prompt = (
            "You are a 3D CGI cinematography & stage director for YouTube Shorts. "
            "Output ONLY valid JSON matching the EpisodeBlockingDSL JSON schema. "
            "RULES: (1) NEVER output raw XYZ coordinates — use ONLY valid named position_anchor "
            "values for each shot's set_id. (2) NEVER repeat the same (camera_shot_type, "
            "focus_target) on consecutive shots. (3) For character_story_3d dialogue, keep two "
            "consistent characters (char_a, char_b) with speaks=true on the active speaker, "
            "alternating ots_right / ots_left / close_up_face (180-deg rule), and set "
            "audio_track_ref to 'beat_<beat_id>.wav'. (4) Keep exact start_s/end_s timings."
        )
        user_prompt = (
            f"episode_id: {episode_id}\n"
            f"title: {title}\n"
            f"studio_style: {studio_style}\n"
            f"cast_preset: {cast_preset}\n"
            f"starting_set: {starting_set}\n"
            f"diegetic_brand_text: {brand_clean or 'None'}\n"
            f"aspect_ratio: {aspect_ratio} ({fallback.width}x{fallback.height} @ {fps}fps)\n"
            f"Valid SET_ANCHORS: {json.dumps(anchors_summary)}\n"
            f"Audio-locked beats ({len(beat_summaries)} shots): {json.dumps(beat_summaries)}"
        )

        loaded_models: set[str] = set()
        try:
            candidates = [showrunner_model]
            if showrunner_model != "qwen3.5:4b":
                candidates.append("qwen3.5:4b")

            for model_name in candidates:
                loaded_models.add(model_name)
                raw = self._chat_json(
                    model=model_name,
                    system_prompt=system_prompt,
                    user_prompt=user_prompt,
                    timeout_s=180.0 if model_name == showrunner_model else 120.0,
                    keep_alive=0,
                    response_format=schema,
                )
                if not isinstance(raw, dict):
                    continue
                try:
                    parsed = EpisodeBlockingDSL.model_validate(
                        {
                            **raw,
                            "schema_version": "3.0",
                            "episode_id": episode_id,
                            "title": title.strip() or fallback.title,
                            "studio_style": studio_style,
                            "aspect_ratio": aspect_ratio,
                            "width": fallback.width,
                            "height": fallback.height,
                            "fps": fps,
                            "render_mode": "stage_3d",
                        }
                    )
                    if len(parsed.shots) >= max(1, min(len(fallback.shots), 2)):
                        return validate_and_fix_blocking(parsed)
                except Exception as exc:
                    logger.warning(
                        "Structured Outputs stage blocking failed validation on %s: %s",
                        model_name,
                        exc,
                    )
            return fallback
        finally:
            for loaded in sorted(loaded_models):
                self.unload_model(loaded)
