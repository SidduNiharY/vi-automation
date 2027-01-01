"""Composable 3D Motion Grammar, 5 Genre Direction Packs, and BeatManifest compiler (Phase 13).

Implements §3.5, §4.3, and §6.6 of the 3D storytelling pipeline research spec:
- 5 Genre Direction Packs (`medical-anatomy`, `mechanical-engineering`, `space-physics`,
  `cs-systems-ai`, `history-diorama`) with studio lighting, lens, shader, world, and accent presets.
- 22 Parameterized 3D Motion Primitives (6 camera + 16 physical/story motion primitives).
- Canonical `BeatManifest` Pydantic v2 contract (`extra="forbid"`) mapping exact audio
  `start_ms`/`end_ms` -> `start_frame`/`end_frame` and applying `+33 ms` causal SFX offset
  ("light arrives before sound") on impact/cutaway/reveal cues.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

GenrePackId = Literal[
    "medical-anatomy",
    "mechanical-engineering",
    "space-physics",
    "cs-systems-ai",
    "history-diorama",
]

CameraPrimitiveId = Literal[
    "dolly_dive",
    "macro_rack_focus",
    "whip_pan",
    "orbit_reveal",
    "impact_shake",
    "tube_flythrough",
]

PhysicalPrimitiveId = Literal[
    "boolean_cutaway",
    "exploded_assembly",
    "oscillate_piston",
    "rotate_gears",
    "pulse_organ",
    "flow_particles",
    "heat_ramp",
    "fracture_shatter",
    "x_ray_ghost",
    "spring_pop_in",
    "emissive_highlight",
    "scale_pulse",
    "tilt_reveal",
    "orbit_ring",
    "laser_scan",
    "pressure_swell",
]

MotionPrimitiveId = Literal[
    # 6 Camera Primitives
    "dolly_dive",
    "macro_rack_focus",
    "whip_pan",
    "orbit_reveal",
    "impact_shake",
    "tube_flythrough",
    # 16 Physical & Story Motion Primitives
    "boolean_cutaway",
    "exploded_assembly",
    "oscillate_piston",
    "rotate_gears",
    "pulse_organ",
    "flow_particles",
    "heat_ramp",
    "fracture_shatter",
    "x_ray_ghost",
    "spring_pop_in",
    "emissive_highlight",
    "scale_pulse",
    "tilt_reveal",
    "orbit_ring",
    "laser_scan",
    "pressure_swell",
]

CAUSAL_SFX_OFFSET_MS = 33

CAUSAL_IMPACT_SFX_CUES: frozenset[str] = frozenset(
    {
        "impact_sub",
        "bass_drop",
        "reveal_chime",
        "ui_pop",
        "heartbeat_thud",
        "glitch_burst",
        "swoosh_cut",
    }
)


@dataclass(frozen=True)
class GenreDirectionPack:
    """Visual direction preset governing 3D lighting, lens, shaders, world, and camera feel."""

    pack_id: GenrePackId
    display_name: str
    lighting_rig: str
    lens_mm: float
    shader_preset: str
    world_style: str
    accent_color: str
    secondary_color: str
    camera_feel: str
    default_assets: tuple[str, ...]
    default_primitives: tuple[MotionPrimitiveId, ...]


GENRE_DIRECTION_PACKS: dict[GenrePackId, GenreDirectionPack] = {
    "medical-anatomy": GenreDirectionPack(
        pack_id="medical-anatomy",
        display_name="Medical & Anatomy",
        lighting_rig="zack_clinical",
        lens_mm=85.0,
        shader_preset="organic_sss_clinical",
        world_style="bright_cyclorama_rim",
        accent_color="#EF4444",
        secondary_color="#38BDF8",
        camera_feel="clinical_macro_precision",
        default_assets=("heart_assembly", "brain_network"),
        default_primitives=(
            "pulse_organ",
            "boolean_cutaway",
            "flow_particles",
            "tube_flythrough",
            "pressure_swell",
        ),
    ),
    "mechanical-engineering": GenreDirectionPack(
        pack_id="mechanical-engineering",
        display_name="Mechanical & Engineering",
        lighting_rig="zack_clinical",
        lens_mm=50.0,
        shader_preset="brushed_metal_pbr",
        world_style="blueprint_grid_studio",
        accent_color="#F59E0B",
        secondary_color="#38BDF8",
        camera_feel="precision_ortho_to_persp",
        default_assets=("jet_engine", "clock_mechanism"),
        default_primitives=(
            "exploded_assembly",
            "rotate_gears",
            "oscillate_piston",
            "boolean_cutaway",
            "heat_ramp",
        ),
    ),
    "space-physics": GenreDirectionPack(
        pack_id="space-physics",
        display_name="Space & Physics",
        lighting_rig="tech_macro",
        lens_mm=24.0,
        shader_preset="cosmic_solar_rim",
        world_style="deep_void_starfield",
        accent_color="#22D3EE",
        secondary_color="#F97316",
        camera_feel="wide_orbital_tracking",
        default_assets=("rocket_vehicle", "orbit_ring"),
        default_primitives=(
            "orbit_reveal",
            "orbit_ring",
            "flow_particles",
            "heat_ramp",
            "fracture_shatter",
        ),
    ),
    "cs-systems-ai": GenreDirectionPack(
        pack_id="cs-systems-ai",
        display_name="CS, Systems & AI",
        lighting_rig="tech_macro",
        lens_mm=35.0,
        shader_preset="aurora_glass_emissive",
        world_style="midnight_obsidian_turntable",
        accent_color="#38BDF8",
        secondary_color="#A855F7",
        camera_feel="crisp_architectural_dolly",
        default_assets=("gpu_cluster", "vault_sandbox"),
        default_primitives=(
            "laser_scan",
            "x_ray_ghost",
            "flow_particles",
            "emissive_highlight",
            "spring_pop_in",
        ),
    ),
    "history-diorama": GenreDirectionPack(
        pack_id="history-diorama",
        display_name="History & Mystery Diorama",
        lighting_rig="fern_mystery",
        lens_mm=65.0,
        shader_preset="tactile_matte_wood_stone",
        world_style="golden_hour_tabletop_noir",
        accent_color="#E2B76B",
        secondary_color="#94A3B8",
        camera_feel="miniature_tilt_shift_sweep",
        default_assets=("radar_bunker", "clock_mechanism"),
        default_primitives=(
            "tilt_reveal",
            "macro_rack_focus",
            "orbit_reveal",
            "emissive_highlight",
            "impact_shake",
        ),
    ),
}


@dataclass(frozen=True)
class MotionPrimitiveSpec:
    """Metadata and default parameters for one composable 3D motion primitive."""

    primitive_id: MotionPrimitiveId
    category: Literal["camera", "physical"]
    description: str
    default_params: dict[str, Any]
    causal_impact: bool = False


MOTION_PRIMITIVES: dict[MotionPrimitiveId, MotionPrimitiveSpec] = {
    # --- 6 Camera Primitives ---
    "dolly_dive": MotionPrimitiveSpec(
        primitive_id="dolly_dive",
        category="camera",
        description="Continuous Bezier camera push diving directly into the subject interior.",
        default_params={"depth": 0.55, "ease": "cubic_in_out"},
    ),
    "macro_rack_focus": MotionPrimitiveSpec(
        primitive_id="macro_rack_focus",
        category="camera",
        description="Shallow depth-of-field focus pull shifting from foreground to target part.",
        default_params={"from_distance_m": 1.6, "to_distance_m": 0.45, "fstop": 2.0},
    ),
    "whip_pan": MotionPrimitiveSpec(
        primitive_id="whip_pan",
        category="camera",
        description="Fast kinetic yaw sweep transitioning energy between spatial zones.",
        default_params={"angle_deg": 42.0, "ease": "expo_in_out"},
    ),
    "orbit_reveal": MotionPrimitiveSpec(
        primitive_id="orbit_reveal",
        category="camera",
        description="Smooth elevated arc orbiting around the hero assembly.",
        default_params={"angle_deg": 55.0, "elevation_deg": 18.0},
    ),
    "impact_shake": MotionPrimitiveSpec(
        primitive_id="impact_shake",
        category="camera",
        description="Damped micro camera tremor emphasizing physical collision or failure.",
        default_params={"amplitude": 0.045, "decay": 0.85, "frequency_hz": 18.0},
        causal_impact=True,
    ),
    "tube_flythrough": MotionPrimitiveSpec(
        primitive_id="tube_flythrough",
        category="camera",
        description="Spline-tracked internal channel flythrough for vessels, ducts, or buses.",
        default_params={"speed": 1.0, "roll_deg": 8.0},
    ),
    # --- 16 Physical & Story Motion Primitives ---
    "boolean_cutaway": MotionPrimitiveSpec(
        primitive_id="boolean_cutaway",
        category="physical",
        description="Animated Boolean DIFFERENCE slice with distinct interior cross-section cap.",
        default_params={"axis": "+Y", "progress": [0.0, 0.58], "cap_material": "cross_section"},
        causal_impact=True,
    ),
    "exploded_assembly": MotionPrimitiveSpec(
        primitive_id="exploded_assembly",
        category="physical",
        description="Separates nested multi-part sub-meshes radially to expose internal hierarchy.",
        default_params={"spread": 0.45, "order": "outward"},
        causal_impact=True,
    ),
    "oscillate_piston": MotionPrimitiveSpec(
        primitive_id="oscillate_piston",
        category="physical",
        description="Sinusoidal linear reciprocation for mechanical pistons, valves, or actuators.",
        default_params={"rpm": 120.0, "stroke": 0.14, "axis": "Z"},
    ),
    "rotate_gears": MotionPrimitiveSpec(
        primitive_id="rotate_gears",
        category="physical",
        description="Meshed rotational drive spinning turbines, gears, or clock escapements.",
        default_params={"rpm": 90.0, "ratio": 1.5, "axis": "Z"},
    ),
    "pulse_organ": MotionPrimitiveSpec(
        primitive_id="pulse_organ",
        category="physical",
        description="Rhythmic organic systole/diastole contraction driven by physiological BPM.",
        default_params={"bpm": 72.0, "amplitude": 0.07},
        causal_impact=True,
    ),
    "flow_particles": MotionPrimitiveSpec(
        primitive_id="flow_particles",
        category="physical",
        description="Instanced particle stream traveling along a causal curve (blood/air/packets).",
        default_params={"count": 48, "speed": 1.2, "color": "#38BDF8"},
    ),
    "heat_ramp": MotionPrimitiveSpec(
        primitive_id="heat_ramp",
        category="physical",
        description="Thermal shader color ramp transitioning cool baseline to incandescent peak.",
        default_params={"color_start": "#2563EB", "color_end": "#F97316", "intensity": 3.0},
    ),
    "fracture_shatter": MotionPrimitiveSpec(
        primitive_id="fracture_shatter",
        category="physical",
        description="Controlled stress crack and radial shard separation at failure point.",
        default_params={"impulse": 0.65, "shards": 12},
        causal_impact=True,
    ),
    "x_ray_ghost": MotionPrimitiveSpec(
        primitive_id="x_ray_ghost",
        category="physical",
        description="Fades outer shell into translucent Fresnel x-ray exposing internal cores.",
        default_params={"opacity": 0.22, "fresnel_power": 2.4},
    ),
    "spring_pop_in": MotionPrimitiveSpec(
        primitive_id="spring_pop_in",
        category="physical",
        description="Elastic overshoot scale entrance snapping a prop into focus.",
        default_params={"overshoot": 1.14, "damping": 0.72},
        causal_impact=True,
    ),
    "emissive_highlight": MotionPrimitiveSpec(
        primitive_id="emissive_highlight",
        category="physical",
        description="Illuminates a specific internal component with controlled emissive glow.",
        default_params={"color": "#F59E0B", "intensity": 2.8},
        causal_impact=True,
    ),
    "scale_pulse": MotionPrimitiveSpec(
        primitive_id="scale_pulse",
        category="physical",
        description="Clean rhythmic emphasis pulse synced to spoken key metric or beat.",
        default_params={"amplitude": 0.08, "cycles": 2},
    ),
    "tilt_reveal": MotionPrimitiveSpec(
        primitive_id="tilt_reveal",
        category="physical",
        description="Controlled diorama pitch/yaw tilt bringing silhouette out of shadow.",
        default_params={"pitch_deg": 14.0, "yaw_deg": 20.0},
    ),
    "orbit_ring": MotionPrimitiveSpec(
        primitive_id="orbit_ring",
        category="physical",
        description="Rotating holographic or planetary telemetry rings orbiting hero core.",
        default_params={"speed_deg_s": 45.0, "tilt_deg": 22.0},
    ),
    "laser_scan": MotionPrimitiveSpec(
        primitive_id="laser_scan",
        category="physical",
        description="Sweeping glowing volumetric inspection plane scanning across geometry.",
        default_params={"axis": "Z", "color": "#22D3EE", "sweep_cycles": 1},
    ),
    "pressure_swell": MotionPrimitiveSpec(
        primitive_id="pressure_swell",
        category="physical",
        description="Progressive radial inflation visualizing internal pressure buildup.",
        default_params={"scale_peak": 1.18, "warning_color": "#EF4444"},
        causal_impact=True,
    ),
}

CAMERA_PRIMITIVE_IDS: frozenset[str] = frozenset(
    pid for pid, spec in MOTION_PRIMITIVES.items() if spec.category == "camera"
)
PHYSICAL_PRIMITIVE_IDS: frozenset[str] = frozenset(
    pid for pid, spec in MOTION_PRIMITIVES.items() if spec.category == "physical"
)


class BeatActionSpec(BaseModel):
    """Single parameterized 3D motion primitive bound to a beat target."""

    model_config = ConfigDict(extra="forbid")

    target: str = Field(min_length=2, max_length=64)
    primitive: MotionPrimitiveId
    params: dict[str, Any] = Field(default_factory=dict)


class BeatCameraSpec(BaseModel):
    """Beat camera choreography combining a camera primitive and lens focal length."""

    model_config = ConfigDict(extra="forbid")

    primitive: CameraPrimitiveId = "dolly_dive"
    lens_mm: float = Field(default=50.0, ge=14.0, le=200.0)
    params: dict[str, Any] = Field(default_factory=dict)


class BeatSfxSpec(BaseModel):
    """Action-synced SFX cue with causal +33 ms offset on impact/cutaway/reveal moments."""

    model_config = ConfigDict(extra="forbid")

    cue: str = Field(min_length=2, max_length=64)
    offset_ms: int = Field(default=0, ge=0, le=500)
    gain_db: float = Field(default=-6.0, ge=-36.0, le=6.0)


class BeatWordTimestamp(BaseModel):
    """Millisecond-accurate word timing entry for captions and causal motion alignment."""

    model_config = ConfigDict(extra="forbid")

    word: str = Field(min_length=1, max_length=64)
    start_ms: int = Field(ge=0)
    end_ms: int = Field(ge=0)

    @model_validator(mode="after")
    def _validate_bounds(self) -> BeatWordTimestamp:
        if self.end_ms < self.start_ms:
            raise ValueError("word end_ms must be >= start_ms")
        return self


class BeatManifestBeat(BaseModel):
    """Single frame-exact beat inside canonical `beat_manifest.json`."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=2, max_length=64)
    act: Literal["hook", "mystery", "escalation", "climax", "twist_loop"]
    anchor_word: str = Field(default="", max_length=64)
    narration: str = Field(min_length=1, max_length=420)
    on_screen_caption: str = Field(default="", max_length=120)
    visual_engine: str = Field(min_length=2, max_length=48)
    start_ms: int = Field(ge=0)
    end_ms: int = Field(gt=0)
    start_frame: int = Field(ge=0)
    end_frame: int = Field(gt=0)
    camera: BeatCameraSpec
    actions: list[BeatActionSpec] = Field(min_length=1)
    sfx: BeatSfxSpec
    music_state: Literal["rise", "pulse", "tension", "silence_drop", "payoff"] = "pulse"
    word_timestamps: list[BeatWordTimestamp] = Field(default_factory=list)

    @model_validator(mode="after")
    def _validate_timing(self) -> BeatManifestBeat:
        if self.end_ms <= self.start_ms:
            raise ValueError(f"Beat {self.id}: end_ms ({self.end_ms}) must exceed start_ms")
        if self.end_frame <= self.start_frame:
            raise ValueError(
                f"Beat {self.id}: end_frame ({self.end_frame}) must exceed start_frame"
            )
        return self


class BeatManifestAsset(BaseModel):
    """Normalized 3D asset reference declared in `beat_manifest.json`."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=2, max_length=64)
    role: Literal["primary", "secondary"] = "primary"
    normalize_height_m: float = Field(default=0.25, gt=0.01, le=50.0)
    cutaway_outer_only: bool = True


class BeatManifest(BaseModel):
    """Canonical audio-locked 3D production manifest consumed by `vi-blender` & `vi-renderer`."""

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal["1.0"] = "1.0"
    title: str = Field(min_length=2, max_length=512)
    genre_pack: GenrePackId
    studio_style: str = Field(default="auto_mix", min_length=2, max_length=64)
    fps: int = Field(default=30, ge=24, le=60)
    resolution: tuple[int, int] = (1080, 1920)
    audio_track: str = Field(default="mixed_master.wav", min_length=1, max_length=256)
    lighting_rig: str = Field(default="tech_macro", min_length=2, max_length=64)
    shader_preset: str = Field(default="aurora_glass_emissive", min_length=2, max_length=64)
    world_style: str = Field(default="midnight_obsidian_turntable", min_length=2, max_length=64)
    accent_color: str = Field(default="#38BDF8", pattern=r"^#[0-9a-fA-F]{6}$")
    assets: list[BeatManifestAsset] = Field(default_factory=list)
    beats: list[BeatManifestBeat] = Field(min_length=1)


def select_genre_pack(title: str, studio_style: str = "auto_mix") -> GenrePackId:
    """Deterministically route a topic + studio style to one of the 5 Genre Direction Packs."""
    text = title.strip().lower()
    style = (studio_style or "auto_mix").strip().lower()

    if any(
        k in text
        for k in (
            "heart",
            "brain",
            "organ",
            "blood",
            "artery",
            "valve",
            "lung",
            "cell",
            "dna",
            "sleep",
            "body",
            "muscle",
            "surgery",
            "anatomy",
            "nerve",
            "medical",
            "immune",
            "virus",
        )
    ):
        return "medical-anatomy"

    if any(
        k in text
        for k in (
            "engine",
            "turbine",
            "piston",
            "gear",
            "bridge",
            "submarine",
            "hull",
            "implosion",
            "valve",
            "hydraulic",
            "clock",
            "mechanical",
            "aircraft",
            "reactor",
            "brake",
            "motor",
        )
    ):
        return "mechanical-engineering"

    if any(
        k in text
        for k in (
            "space",
            "rocket",
            "orbit",
            "tether",
            "planet",
            "mars",
            "moon",
            "black hole",
            "gravity",
            "star",
            "quantum",
            "photon",
            "laser",
            "physics",
            "nuclear",
            "fusion",
            "asteroid",
        )
    ):
        return "space-physics"

    if any(
        k in text
        for k in (
            "history",
            "ancient",
            "roman",
            "bunker",
            "cold war",
            "radar",
            "mystery",
            "disappeared",
            "shipwreck",
            "century",
            "empire",
            "archaeolog",
            "expedition",
            "heist",
            "detective",
        )
    ):
        return "history-diorama"

    if any(
        k in text
        for k in (
            "ai",
            "llm",
            "gpu",
            "cpu",
            "sandbox",
            "zero-trust",
            "docker",
            "kernel",
            "database",
            "postgres",
            "algorithm",
            "compiler",
            "network",
            "firewall",
            "agent",
            "token",
            "cipher",
            "encryption",
            "b+ tree",
            "server",
        )
    ):
        return "cs-systems-ai"

    if style == "fern_mystery":
        return "history-diorama"
    if style == "zack_3d":
        return "mechanical-engineering"
    if style == "kurzgesagt_visual":
        return "space-physics"
    if style == "cinematic_thriller":
        return "history-diorama"
    return "cs-systems-ai"


def _field(obj: Any, key: str, default: Any = None) -> Any:
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)


def _map_camera_primitive(rail: str, idx: int, act: str) -> CameraPrimitiveId:
    mapping: dict[str, CameraPrimitiveId] = {
        "dolly_push_in": "dolly_dive",
        "dolly_dive": "dolly_dive",
        "macro_dive": "macro_rack_focus",
        "macro_rack_focus": "macro_rack_focus",
        "orbit_arc": "orbit_reveal",
        "orbit_reveal": "orbit_reveal",
        "low_angle_reveal": "whip_pan" if act == "escalation" else "orbit_reveal",
        "whip_pan": "whip_pan",
        "impact_shake": "impact_shake",
        "tube_flythrough": "tube_flythrough",
    }
    if act == "climax" and idx % 2 == 0:
        return "impact_shake"
    return mapping.get(rail.strip().lower(), "dolly_dive")


def _extract_anchor_word(narration: str, words: list[BeatWordTimestamp]) -> str:
    if words:
        for w in words:
            cleaned = w.word.strip(".,!?;:\"'—-")
            if len(cleaned) >= 4:
                return cleaned
        return words[0].word[:64]
    for token in narration.split():
        cleaned = token.strip(".,!?;:\"'—-")
        if len(cleaned) >= 4:
            return cleaned[:64]
    return (narration.split()[0] if narration.split() else "beat")[:64]


def _normalize_word_timestamps(
    raw_words: Any, start_ms: int, end_ms: int, narration: str
) -> list[BeatWordTimestamp]:
    parsed: list[BeatWordTimestamp] = []
    if isinstance(raw_words, list):
        for item in raw_words:
            if not isinstance(item, dict):
                continue
            word = str(item.get("word") or "").strip()
            if not word:
                continue
            try:
                w_start = max(0, int(item.get("start_ms", start_ms)))
                w_end = max(w_start, int(item.get("end_ms", w_start + 120)))
            except (TypeError, ValueError):
                continue
            parsed.append(BeatWordTimestamp(word=word[:64], start_ms=w_start, end_ms=w_end))
    if parsed:
        return parsed

    tokens = [t for t in narration.split() if t.strip()]
    if not tokens:
        return []
    span = max(1, end_ms - start_ms)
    step = span / len(tokens)
    synthetic: list[BeatWordTimestamp] = []
    for idx, token in enumerate(tokens):
        w_start = round(start_ms + idx * step)
        w_end = round(start_ms + (idx + 1) * step)
        synthetic.append(
            BeatWordTimestamp(word=token[:64], start_ms=w_start, end_ms=max(w_start, w_end))
        )
    return synthetic


def compile_beat_manifest(
    plan: Any,
    beats_timing: list[dict[str, Any]] | None = None,
    *,
    fps: int = 30,
    width: int = 1080,
    height: int = 1920,
    audio_track: str = "mixed_master.wav",
) -> BeatManifest:
    """Compile a `CinemaScriptPlan` + voice `beats_timing` into a frame-exact `BeatManifest`."""
    title = str(_field(plan, "title", "Untitled Story")).strip() or "Untitled Story"
    studio_style = str(_field(plan, "studio_style", "auto_mix")).strip().lower()
    raw_genre = _field(plan, "genre_pack", None)
    genre_pack: GenrePackId = (
        raw_genre
        if isinstance(raw_genre, str) and raw_genre in GENRE_DIRECTION_PACKS
        else select_genre_pack(title, studio_style)
    )
    pack = GENRE_DIRECTION_PACKS[genre_pack]
    plan_beats = list(_field(plan, "beats", []) or [])
    if not plan_beats:
        raise ValueError("Cannot compile BeatManifest from a plan with zero beats.")

    timing_by_id: dict[str, dict[str, Any]] = {}
    timing_list = list(beats_timing or [])
    for item in timing_list:
        if isinstance(item, dict) and item.get("beat_id"):
            timing_by_id[str(item["beat_id"])] = item

    seen_assets: dict[str, BeatManifestAsset] = {}
    manifest_beats: list[BeatManifestBeat] = []
    cursor_ms = 0

    for idx, beat in enumerate(plan_beats):
        beat_id = str(_field(beat, "beat_id", f"beat-{idx + 1:02d}"))
        act = str(_field(beat, "act", "escalation")).strip().lower()
        if act not in {"hook", "mystery", "escalation", "climax", "twist_loop"}:
            act = "escalation"
        narration = str(_field(beat, "narration", "")).strip() or f"Shot {idx + 1}."
        caption = str(_field(beat, "on_screen_caption", "")).strip()
        visual_engine = str(_field(beat, "visual_engine", "blender_3d")).strip().lower()
        sfx_cue = str(_field(beat, "sfx_cue", "whoosh_fast")).strip().lower()
        music_state = str(_field(beat, "music_state", "pulse")).strip().lower()
        if music_state not in {"rise", "pulse", "tension", "silence_drop", "payoff"}:
            music_state = "pulse"

        t_rec = timing_by_id.get(beat_id) or (
            timing_list[idx]
            if idx < len(timing_list) and isinstance(timing_list[idx], dict)
            else {}
        )
        if "start_ms" in t_rec and "end_ms" in t_rec:
            start_ms = max(0, round(float(t_rec["start_ms"])))
            end_ms = max(start_ms + 200, round(float(t_rec["end_ms"])))
        elif "start_sec" in t_rec and "end_sec" in t_rec:
            start_ms = max(0, round(float(t_rec["start_sec"]) * 1000.0))
            end_ms = max(start_ms + 200, round(float(t_rec["end_sec"]) * 1000.0))
        else:
            dur_s = float(
                t_rec.get("duration_sec") or _field(beat, "target_duration_sec", 2.8) or 2.8
            )
            start_ms = cursor_ms
            end_ms = start_ms + max(400, round(dur_s * 1000.0))
        cursor_ms = max(cursor_ms, end_ms)

        start_frame = round((start_ms / 1000.0) * fps)
        end_frame = max(start_frame + 1, round((end_ms / 1000.0) * fps))

        scene_3d = _field(beat, "scene_3d", None)
        primary_prop = (
            str(_field(scene_3d, "primary_prop", "") or pack.default_assets[0]).strip().lower()
        )
        secondary_prop_raw = _field(scene_3d, "secondary_prop", None)
        secondary_prop = (
            str(secondary_prop_raw).strip().lower()
            if isinstance(secondary_prop_raw, str) and secondary_prop_raw.strip()
            else (pack.default_assets[1] if len(pack.default_assets) > 1 else None)
        )
        seen_assets.setdefault(
            primary_prop,
            BeatManifestAsset(id=primary_prop, role="primary", cutaway_outer_only=True),
        )
        if secondary_prop:
            seen_assets.setdefault(
                secondary_prop,
                BeatManifestAsset(id=secondary_prop, role="secondary", cutaway_outer_only=False),
            )

        raw_rail = str(_field(scene_3d, "camera_rail", "dolly_push_in") or "dolly_push_in")
        raw_primitives = _field(scene_3d, "motion_primitives", None) or []

        cam_prim: CameraPrimitiveId | None = None
        actions: list[BeatActionSpec] = []
        if isinstance(raw_primitives, list):
            for prim in raw_primitives:
                p_name = str(prim).strip().lower()
                if p_name in CAMERA_PRIMITIVE_IDS and cam_prim is None:
                    cam_prim = p_name  # type: ignore[assignment]
                elif p_name in PHYSICAL_PRIMITIVE_IDS:
                    spec = MOTION_PRIMITIVES[p_name]  # type: ignore[index]
                    actions.append(
                        BeatActionSpec(
                            target=primary_prop,
                            primitive=p_name,  # type: ignore[arg-type]
                            params=dict(spec.default_params),
                        )
                    )

        if cam_prim is None:
            cam_prim = _map_camera_primitive(raw_rail, idx, act)

        if not actions:
            cutaway_flag = bool(_field(scene_3d, "cutaway", False))
            if cutaway_flag:
                cut_spec = MOTION_PRIMITIVES["boolean_cutaway"]
                actions.append(
                    BeatActionSpec(
                        target=primary_prop,
                        primitive="boolean_cutaway",
                        params=dict(cut_spec.default_params),
                    )
                )
            default_phys = pack.default_primitives[idx % len(pack.default_primitives)]
            if default_phys in PHYSICAL_PRIMITIVE_IDS and not any(
                a.primitive == default_phys for a in actions
            ):
                phys_spec = MOTION_PRIMITIVES[default_phys]
                actions.append(
                    BeatActionSpec(
                        target=secondary_prop or primary_prop,
                        primitive=default_phys,
                        params=dict(phys_spec.default_params),
                    )
                )
            if not actions:
                hl_spec = MOTION_PRIMITIVES["emissive_highlight"]
                actions.append(
                    BeatActionSpec(
                        target=primary_prop,
                        primitive="emissive_highlight",
                        params=dict(hl_spec.default_params),
                    )
                )

        has_causal_action = (
            any(MOTION_PRIMITIVES[a.primitive].causal_impact for a in actions)
            or MOTION_PRIMITIVES[cam_prim].causal_impact
        )
        offset_ms = (
            CAUSAL_SFX_OFFSET_MS if (sfx_cue in CAUSAL_IMPACT_SFX_CUES or has_causal_action) else 0
        )

        word_ts = _normalize_word_timestamps(
            t_rec.get("word_timestamps"), start_ms, end_ms, narration
        )
        anchor_word = _extract_anchor_word(narration, word_ts)

        manifest_beats.append(
            BeatManifestBeat(
                id=beat_id,
                act=act,  # type: ignore[arg-type]
                anchor_word=anchor_word,
                narration=narration[:420],
                on_screen_caption=caption[:120],
                visual_engine=visual_engine,
                start_ms=start_ms,
                end_ms=end_ms,
                start_frame=start_frame,
                end_frame=end_frame,
                camera=BeatCameraSpec(
                    primitive=cam_prim,
                    lens_mm=pack.lens_mm,
                    params=dict(MOTION_PRIMITIVES[cam_prim].default_params),
                ),
                actions=actions,
                sfx=BeatSfxSpec(
                    cue=sfx_cue,
                    offset_ms=offset_ms,
                    gain_db=-4.0 if offset_ms > 0 else -6.0,
                ),
                music_state=music_state,  # type: ignore[arg-type]
                word_timestamps=word_ts,
            )
        )

    return BeatManifest(
        title=title,
        genre_pack=genre_pack,
        studio_style=studio_style,
        fps=fps,
        resolution=(width, height),
        audio_track=audio_track,
        lighting_rig=pack.lighting_rig,
        shader_preset=pack.shader_preset,
        world_style=pack.world_style,
        accent_color=pack.accent_color,
        assets=list(seen_assets.values()),
        beats=manifest_beats,
    )
