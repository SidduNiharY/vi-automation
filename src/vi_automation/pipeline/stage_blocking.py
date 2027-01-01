"""Audio-first 3D Stage-Direction DSL & Cinematography Validator (Phase 14).

Implements Section 3.4 & 3.5 of `06_Upgrades_3D_Character_Motion_Studio_Phase14.md`:
- Discrete FilmAgent named anchors (`SET_ANCHORS`) across 6 furnished 3D sets (zero raw XYZ).
- 11 atomic camera shot types + 7 camera motions + 4 stylized rigged human actors + 6 outfits +
  11 NLA action clips + 6 emotions + 13 hero props + 8 prop animations.
- Deterministic `validate_and_fix_blocking()` enforcing:
  1. Valid anchor remapping & zero character anchor collisions in the same shot.
  2. ZERO consecutive identical `(camera_shot_type, focus_target)` pairs.
  3. 180-degree rule shot-reverse-shot (`ots_right` <-> `ots_left` / `close_up_face`) on
     alternating 2-character speaking turns.
  4. Strict monotonic `start_s < end_s` non-overlapping shot timings.
- Topic- and beat-aware `build_deterministic_stage_blocking()` for both `explainer_3d`
  (`@zackdfilms` style) and `character_story_3d` (`@HisYTStory` style).
"""

from __future__ import annotations

import re
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

SetId = Literal[
    "set_living_room_warm",
    "set_airplane_cabin",
    "set_world_map_aerial",
    "set_office_desk",
    "set_street_sidewalk",
    "set_studio_limbo",
]

LightingPreset = Literal[
    "warm_indoor",
    "clean_studio",
    "daylight_aerial",
    "dramatic_rim",
    "night_suspense",
]

CameraShotType = Literal[
    "wide_establishing",
    "medium_two_shot",
    "medium_single",
    "ots_left",
    "ots_right",
    "close_up_face",
    "low_angle_hero",
    "high_angle_topdown",
    "macro_prop",
    "aerial_chase",
    "cutaway_xray",
]

CameraMotion = Literal[
    "static",
    "slow_push_in",
    "slow_pull_out",
    "dolly_track",
    "orbit_15deg",
    "snap_zoom_in",
    "handheld_micro_shake",
]

CharacterRigId = Literal[
    "stylized_male_a",
    "stylized_female_a",
    "stylized_male_b",
    "explainer_mannequin",
]

OutfitId = Literal[
    "casual_hoodie",
    "sport_runner",
    "smart_shirt",
    "lab_coat",
    "holiday_sweater",
    "suit_dark",
]

ActionClipId = Literal[
    "idle_breathe",
    "talk_gesture_calm",
    "talk_emphatic",
    "hand_over_object",
    "receive_object",
    "run_treadmill",
    "celebrate_arms_up",
    "point_at_target",
    "react_shock",
    "nod_agree",
    "walk_in",
]

EmotionId = Literal[
    "neutral",
    "curious",
    "happy",
    "worried",
    "shocked",
    "determined",
]

PropAssetType = Literal[
    "gift_box",
    "wall_clock",
    "map_pin",
    "jet_airliner",
    "treadmill",
    "smartphone",
    "coffee_mug",
    "heart_assembly",
    "jet_engine",
    "gpu_cluster",
    "vault_sandbox",
    "radar_bunker",
    "rocket_vehicle",
]

PropMotionId = Literal[
    "static",
    "transfer_charA_to_charB",
    "clock_fast_forward",
    "pin_drop_bounce",
    "fly_bezier_path",
    "pulse_scale",
    "spin_y",
    "belt_scroll",
]

SET_ANCHORS: dict[SetId, tuple[str, ...]] = {
    "set_living_room_warm": (
        "sofa_left",
        "sofa_right",
        "coffee_table_center",
        "tree_corner",
        "doorway_entry",
        "room_center",
    ),
    "set_airplane_cabin": (
        "aisle_front",
        "aisle_mid",
        "seat_window_left",
        "wall_clock_mount",
        "cabin_center",
    ),
    "set_world_map_aerial": (
        "globe_origin",
        "flight_path_start",
        "flight_path_end",
        "pin_primary",
        "pin_secondary",
    ),
    "set_office_desk": (
        "chair_behind_desk",
        "desk_front_guest",
        "desk_surface_center",
        "whiteboard_left",
    ),
    "set_street_sidewalk": (
        "sidewalk_left",
        "sidewalk_right",
        "crosswalk_center",
        "bench_seat",
    ),
    "set_studio_limbo": (
        "stage_center",
        "stage_left",
        "stage_right",
        "pedestal_macro",
    ),
}

SET_DEFAULT_LIGHTING: dict[SetId, LightingPreset] = {
    "set_living_room_warm": "warm_indoor",
    "set_airplane_cabin": "clean_studio",
    "set_world_map_aerial": "daylight_aerial",
    "set_office_desk": "clean_studio",
    "set_street_sidewalk": "daylight_aerial",
    "set_studio_limbo": "clean_studio",
}

_BRAND_SANITIZE_RE = re.compile(r"[^A-Za-z0-9 &\-]")
_CITY_NAME_RE = re.compile(
    r"\b(Buffalo|New York|Tokyo|London|Paris|Sydney|Samoa|Hawaii|Dubai|Chicago|"
    r"Los Angeles|Toronto|Boston|Seattle|Miami|Berlin|Rome|Cairo|Mumbai|Seoul)\b",
    re.IGNORECASE,
)

_ALT_SHOT_ROTATION: tuple[CameraShotType, ...] = (
    "medium_single",
    "low_angle_hero",
    "close_up_face",
    "wide_establishing",
    "high_angle_topdown",
    "medium_two_shot",
    "macro_prop",
)


def sanitize_diegetic_brand_text(value: str | None) -> str | None:
    """Keep diegetic in-world brand text short, clean, and safe (<= 24 chars)."""
    if not value:
        return None
    cleaned = _BRAND_SANITIZE_RE.sub("", value).strip()
    cleaned = " ".join(cleaned.split())[:24]
    return cleaned or None


class DiegeticBrandSpec(BaseModel):
    """Subtle in-world branding baked onto a prop dial or character sweater chest."""

    model_config = ConfigDict(extra="forbid")

    text: str = Field(min_length=1, max_length=24)
    placement: Literal["clock_dial", "sweater_chest", "treadmill_console", "prop_plaque"] = (
        "clock_dial"
    )

    @field_validator("text")
    @classmethod
    def _clean_text(cls, value: str) -> str:
        cleaned = sanitize_diegetic_brand_text(value)
        if not cleaned:
            raise ValueError("DiegeticBrandSpec.text must contain alphanumeric characters")
        return cleaned


class CharacterStageAction(BaseModel):
    """Single 3D rigged character placement, outfit, NLA clip, emotion, and lip-sync flag."""

    model_config = ConfigDict(extra="forbid")

    character_id: str = Field(min_length=2, max_length=32)
    rig: CharacterRigId = "stylized_male_a"
    outfit: OutfitId = "casual_hoodie"
    position_anchor: str = Field(min_length=2, max_length=64)
    facing_target: str = Field(default="camera", min_length=2, max_length=64)
    action_clip: ActionClipId = "idle_breathe"
    emotion: EmotionId = "neutral"
    speaks: bool = False
    diegetic_brand: DiegeticBrandSpec | None = None


class PropStageAction(BaseModel):
    """Single parametric or `.glb` hero prop placement, motion, and optional label/branding."""

    model_config = ConfigDict(extra="forbid")

    prop_id: str = Field(min_length=2, max_length=48)
    asset_type: PropAssetType
    position_anchor: str = Field(min_length=2, max_length=64)
    motion: PropMotionId = "static"
    label_text: str | None = Field(default=None, max_length=32)
    diegetic_brand: DiegeticBrandSpec | None = None
    attach_from_character: str | None = Field(default=None, max_length=32)
    attach_to_character: str | None = Field(default=None, max_length=32)


class ShotBlockingSpec(BaseModel):
    """One audio-locked 3D shot with set, lighting, camera framing, actors, and props."""

    model_config = ConfigDict(extra="forbid")

    shot_id: str = Field(min_length=2, max_length=64)
    beat_id: str = Field(min_length=2, max_length=64)
    start_s: float = Field(ge=0.0)
    end_s: float = Field(gt=0.0)
    set_id: SetId = "set_studio_limbo"
    lighting_preset: LightingPreset = "clean_studio"
    camera_shot_type: CameraShotType = "medium_single"
    camera_motion: CameraMotion = "slow_push_in"
    focus_target: str = Field(min_length=2, max_length=64)
    characters: list[CharacterStageAction] = Field(default_factory=list, max_length=4)
    props: list[PropStageAction] = Field(default_factory=list, max_length=6)
    narration: str = Field(default="", max_length=420)
    audio_track_ref: str | None = Field(default=None, max_length=128)
    safe_zone_headroom_y: tuple[int, int] = (288, 1050)


class EpisodeBlockingDSL(BaseModel):
    """Canonical Phase 14 v3.0 full-motion 3D stage-blocking specification."""

    model_config = ConfigDict(extra="forbid")

    schema_version: str = "3.0"
    episode_id: str = Field(min_length=2, max_length=128)
    title: str = Field(min_length=2, max_length=512)
    studio_style: str = Field(default="explainer_3d", min_length=2, max_length=64)
    aspect_ratio: Literal["9:16", "16:9"] = "9:16"
    width: int = Field(default=1080, ge=360, le=3840)
    height: int = Field(default=1920, ge=360, le=3840)
    fps: int = Field(default=24, ge=15, le=60)
    render_mode: Literal["stage_3d"] = "stage_3d"
    shots: list[ShotBlockingSpec] = Field(min_length=1)


def _valid_anchor_for_set(
    set_id: SetId,
    candidate: str,
    *,
    used_anchors: set[str] | None = None,
) -> str:
    anchors = SET_ANCHORS[set_id]
    occupied = used_anchors or set()
    if candidate in anchors and candidate not in occupied:
        return candidate
    for anchor in anchors:
        if anchor not in occupied:
            return anchor
    return anchors[0]


def _pick_non_repeating_shot_type(
    current: CameraShotType,
    prev_type: CameraShotType,
    *,
    has_two_chars: bool,
    has_props: bool,
    has_chars: bool,
) -> CameraShotType:
    if current != prev_type:
        return current
    candidates: list[CameraShotType] = []
    if has_two_chars:
        candidates.extend(["ots_right", "ots_left", "medium_two_shot", "close_up_face"])
    if has_chars:
        candidates.extend(["close_up_face", "medium_single", "low_angle_hero", "wide_establishing"])
    if has_props:
        candidates.extend(["macro_prop", "high_angle_topdown", "low_angle_hero"])
    candidates.extend(_ALT_SHOT_ROTATION)
    for cand in candidates:
        if cand != prev_type:
            return cand
    return "low_angle_hero" if prev_type != "low_angle_hero" else "medium_single"


def _primary_speaker_id(shot: ShotBlockingSpec) -> str | None:
    for char in shot.characters:
        if char.speaks:
            return char.character_id
    return None


def validate_and_fix_blocking(dsl: EpisodeBlockingDSL) -> EpisodeBlockingDSL:
    """Enforce anchor validity, collision prevention, 180-deg rule, anti-repeat, & timing lock."""
    fixed_shots: list[ShotBlockingSpec] = []
    cursor_s = 0.0
    prev_shot_type: CameraShotType | None = None
    prev_focus: str | None = None
    prev_speaker_id: str | None = None
    prev_ots_side: Literal["ots_left", "ots_right"] = "ots_left"

    for idx, shot in enumerate(dsl.shots):
        # 1. Monotonic non-overlapping timing lock (end_s > start_s)
        raw_dur = max(0.5, round(shot.end_s - shot.start_s, 3))
        start_s = round(max(cursor_s, shot.start_s), 3)
        end_s = round(
            max(start_s + 0.5, start_s + raw_dur if shot.end_s <= start_s else shot.end_s), 3
        )
        if start_s < cursor_s:
            start_s = cursor_s
        if end_s <= start_s:
            end_s = round(start_s + raw_dur, 3)
        cursor_s = end_s

        # 2. Valid anchors & zero character collision on the same anchor
        valid_anchors = SET_ANCHORS[shot.set_id]
        used_char_anchors: set[str] = set()
        fixed_chars: list[CharacterStageAction] = []
        for char in shot.characters:
            anchor = _valid_anchor_for_set(
                shot.set_id, char.position_anchor, used_anchors=used_char_anchors
            )
            used_char_anchors.add(anchor)
            fixed_chars.append(char.model_copy(update={"position_anchor": anchor}))

        fixed_props: list[PropStageAction] = []
        for prop in shot.props:
            p_anchor = (
                prop.position_anchor if prop.position_anchor in valid_anchors else valid_anchors[0]
            )
            fixed_props.append(prop.model_copy(update={"position_anchor": p_anchor}))

        shot_type: CameraShotType = shot.camera_shot_type
        focus_target = shot.focus_target
        speaker_id = _primary_speaker_id(shot)
        has_two_chars = len(fixed_chars) >= 2

        # 3. 180-degree rule shot-reverse-shot when 2 characters alternate speaking turns
        if (
            has_two_chars
            and speaker_id is not None
            and prev_speaker_id is not None
            and speaker_id != prev_speaker_id
        ):
            next_ots: Literal["ots_left", "ots_right"] = (
                "ots_right" if prev_ots_side == "ots_left" else "ots_left"
            )
            if (
                shot_type not in {"ots_left", "ots_right", "close_up_face"}
                or shot_type == prev_shot_type
            ):
                shot_type = next_ots if idx % 3 != 0 else "close_up_face"
            if shot_type in {"ots_left", "ots_right"}:
                prev_ots_side = shot_type
            focus_target = speaker_id
        elif shot_type in {"ots_left", "ots_right"}:
            prev_ots_side = shot_type

        # 4. ZERO back-to-back identical (camera_shot_type, focus_target)
        if (
            prev_shot_type is not None
            and shot_type == prev_shot_type
            and focus_target == prev_focus
        ):
            shot_type = _pick_non_repeating_shot_type(
                shot_type,
                prev_shot_type,
                has_two_chars=has_two_chars,
                has_props=bool(fixed_props),
                has_chars=bool(fixed_chars),
            )
            if shot_type in {"ots_left", "ots_right"}:
                prev_ots_side = shot_type

        # 5. Enforce 9:16 safe headroom bounds inside y in [288, 1050]
        y_top, y_bot = shot.safe_zone_headroom_y
        safe_headroom = (max(288, min(y_top, 600)), min(1050, max(y_bot, 720)))

        fixed_shot = shot.model_copy(
            update={
                "start_s": start_s,
                "end_s": end_s,
                "camera_shot_type": shot_type,
                "focus_target": focus_target,
                "characters": fixed_chars,
                "props": fixed_props,
                "safe_zone_headroom_y": safe_headroom,
            }
        )
        fixed_shots.append(fixed_shot)
        prev_shot_type = shot_type
        prev_focus = focus_target
        if speaker_id is not None:
            prev_speaker_id = speaker_id

    return dsl.model_copy(update={"shots": fixed_shots})


def _resolve_beat_timing(
    beat: dict[str, Any],
    timing_rec: dict[str, Any] | None,
    cursor_s: float,
) -> tuple[float, float]:
    rec = timing_rec or {}
    if "start_sec" in rec and "end_sec" in rec:
        s = max(cursor_s, float(rec["start_sec"]))
        e = max(s + 0.6, float(rec["end_sec"]))
        return round(s, 3), round(e, 3)
    if "start_ms" in rec and "end_ms" in rec:
        s = max(cursor_s, float(rec["start_ms"]) / 1000.0)
        e = max(s + 0.6, float(rec["end_ms"]) / 1000.0)
        return round(s, 3), round(e, 3)
    dur = float(rec.get("duration_sec") or beat.get("target_duration_sec") or 2.8)
    s = round(cursor_s, 3)
    e = round(s + max(0.8, dur), 3)
    return s, e


def _resolve_starting_set(starting_set: str, default_set: SetId) -> SetId:
    cleaned = (starting_set or "auto").strip().lower()
    if cleaned in SET_ANCHORS:
        return cleaned  # type: ignore[return-value]
    return default_set


def _extract_city_label(text: str, fallback: str = "Buffalo") -> str:
    match = _CITY_NAME_RE.search(text)
    if match:
        return match.group(1).title()[:32]
    return fallback


def _build_explainer_3d_shots(
    *,
    title: str,
    beats: list[dict[str, Any]],
    timing_by_id: dict[str, dict[str, Any]],
    timing_list: list[dict[str, Any]],
    cast_preset: str,
    starting_set: str,
    brand_text: str | None,
) -> list[ShotBlockingSpec]:
    """Deterministic `@zackdfilms`-style 3D explainer blocking (maps, clocks, runner, cutaways)."""
    actor_rig: CharacterRigId = (
        "explainer_mannequin" if cast_preset == "explainer_mannequin" else "stylized_male_a"
    )
    default_set = _resolve_starting_set(starting_set, "set_studio_limbo")
    title_l = title.lower()
    is_travel_theme = any(
        k in title_l for k in ("new year", "flight", "plane", "time zone", "jet", "fly", "world")
    )
    is_engine_theme = any(k in title_l for k in ("jet engine", "turbine", "blade", "compressor"))
    is_heart_theme = any(k in title_l for k in ("heart", "blood", "artery", "valve", "body"))
    is_ai_theme = any(k in title_l for k in ("sandbox", "gpu", "ai", "server", "firewall", "vault"))

    shots: list[ShotBlockingSpec] = []
    cursor_s = 0.0
    motions: tuple[CameraMotion, ...] = (
        "slow_push_in",
        "dolly_track",
        "orbit_15deg",
        "snap_zoom_in",
        "slow_pull_out",
    )

    for idx, beat in enumerate(beats):
        beat_id = str(beat.get("beat_id") or f"beat-{idx + 1:02d}")
        narration = str(beat.get("narration") or "").strip()
        text_l = f"{narration} {beat.get('on_screen_caption', '')}".lower()
        t_rec = timing_by_id.get(beat_id) or (timing_list[idx] if idx < len(timing_list) else None)
        start_s, end_s = _resolve_beat_timing(beat, t_rec, cursor_s)
        cursor_s = end_s
        cam_motion = motions[idx % len(motions)]
        brand_clock = (
            DiegeticBrandSpec(text=brand_text, placement="clock_dial") if brand_text else None
        )
        brand_treadmill = (
            DiegeticBrandSpec(text=brand_text, placement="treadmill_console")
            if brand_text
            else None
        )

        # 1. Explicit running / treadmill / celebration physical action takes top priority
        if any(
            k in text_l
            for k in (
                "treadmill",
                "run",
                "sprint",
                "mile",
                "cramp",
                "celebrat",
                "cheer",
                "aisle",
            )
        ):
            is_celebrate = any(
                k in text_l for k in ("celebrat", "cheer", "win", "twice", "finish", "made it")
            )
            is_shock = any(k in text_l for k in ("cramp", "fail", "snap", "crash", "wrong"))
            action_clip: ActionClipId = (
                "celebrate_arms_up"
                if is_celebrate
                else ("react_shock" if is_shock else "run_treadmill")
            )
            emotion: EmotionId = (
                "happy" if is_celebrate else ("shocked" if is_shock else "determined")
            )
            shot_type: CameraShotType = (
                "low_angle_hero"
                if is_celebrate
                else ("close_up_face" if idx % 3 == 2 else "medium_single")
            )
            shots.append(
                ShotBlockingSpec(
                    shot_id=f"shot_{idx + 1:02d}",
                    beat_id=beat_id,
                    start_s=start_s,
                    end_s=end_s,
                    set_id="set_airplane_cabin",
                    lighting_preset="clean_studio",
                    camera_shot_type=shot_type,
                    camera_motion=cam_motion,
                    focus_target="char_host",
                    characters=[
                        CharacterStageAction(
                            character_id="char_host",
                            rig=actor_rig,
                            outfit="sport_runner",
                            position_anchor="aisle_mid",
                            facing_target="camera",
                            action_clip=action_clip,
                            emotion=emotion,
                            speaks=False,
                        )
                    ],
                    props=[
                        PropStageAction(
                            prop_id="prop_treadmill_1",
                            asset_type="treadmill",
                            position_anchor="aisle_mid",
                            motion="belt_scroll",
                            label_text="12.00",
                            diegetic_brand=brand_treadmill,
                        )
                    ],
                    narration=narration,
                    audio_track_ref=f"beat_{beat_id}.wav",
                )
            )
            continue

        # 2. Explicit clock / 11:59 / countdown macro shot
        if any(k in text_l for k in ("clock", "11:59", "12:00", "tick", "countdown")):
            clock_set: SetId = (
                "set_airplane_cabin"
                if (is_travel_theme or default_set == "set_airplane_cabin")
                else "set_studio_limbo"
            )
            clock_anchor = (
                "wall_clock_mount" if clock_set == "set_airplane_cabin" else "pedestal_macro"
            )
            shots.append(
                ShotBlockingSpec(
                    shot_id=f"shot_{idx + 1:02d}",
                    beat_id=beat_id,
                    start_s=start_s,
                    end_s=end_s,
                    set_id=clock_set,
                    lighting_preset="clean_studio",
                    camera_shot_type="macro_prop",
                    camera_motion="slow_push_in",
                    focus_target="prop_clock_1",
                    characters=[],
                    props=[
                        PropStageAction(
                            prop_id="prop_clock_1",
                            asset_type="wall_clock",
                            position_anchor=clock_anchor,
                            motion="clock_fast_forward",
                            label_text="11:59",
                            diegetic_brand=brand_clock,
                        )
                    ],
                    narration=narration,
                    audio_track_ref=f"beat_{beat_id}.wav",
                )
            )
            continue

        # 3. Maps / flights / cities / time zones -> world_map_aerial
        if any(
            k in text_l
            for k in (
                "map",
                "city",
                "buffalo",
                "flight",
                "fly",
                "plane",
                "jet",
                "time zone",
                "east",
                "west",
                "border",
            )
        ) or (is_travel_theme and idx == 0):
            city = _extract_city_label(narration, fallback="Buffalo")
            shots.append(
                ShotBlockingSpec(
                    shot_id=f"shot_{idx + 1:02d}",
                    beat_id=beat_id,
                    start_s=start_s,
                    end_s=end_s,
                    set_id="set_world_map_aerial",
                    lighting_preset="daylight_aerial",
                    camera_shot_type="aerial_chase" if idx % 2 == 0 else "high_angle_topdown",
                    camera_motion="dolly_track" if idx % 2 == 0 else "slow_push_in",
                    focus_target="prop_jet_1" if idx % 2 == 0 else "prop_pin_1",
                    characters=[],
                    props=[
                        PropStageAction(
                            prop_id="prop_pin_1",
                            asset_type="map_pin",
                            position_anchor="pin_primary",
                            motion="pin_drop_bounce",
                            label_text=city,
                        ),
                        PropStageAction(
                            prop_id="prop_jet_1",
                            asset_type="jet_airliner",
                            position_anchor="flight_path_start",
                            motion="fly_bezier_path",
                        ),
                    ],
                    narration=narration,
                    audio_track_ref=f"beat_{beat_id}.wav",
                )
            )
            continue

        # 4. General time/midnight/hour beat -> macro wall clock
        if any(k in text_l for k in ("midnight", "minute", "second", "hour")):
            clock_set = (
                "set_airplane_cabin"
                if (is_travel_theme or default_set == "set_airplane_cabin")
                else "set_studio_limbo"
            )
            clock_anchor = (
                "wall_clock_mount" if clock_set == "set_airplane_cabin" else "pedestal_macro"
            )
            shots.append(
                ShotBlockingSpec(
                    shot_id=f"shot_{idx + 1:02d}",
                    beat_id=beat_id,
                    start_s=start_s,
                    end_s=end_s,
                    set_id=clock_set,
                    lighting_preset="clean_studio",
                    camera_shot_type="macro_prop",
                    camera_motion="slow_push_in",
                    focus_target="prop_clock_1",
                    characters=[],
                    props=[
                        PropStageAction(
                            prop_id="prop_clock_1",
                            asset_type="wall_clock",
                            position_anchor=clock_anchor,
                            motion="clock_fast_forward",
                            label_text="11:59",
                            diegetic_brand=brand_clock,
                        )
                    ],
                    narration=narration,
                    audio_track_ref=f"beat_{beat_id}.wav",
                )
            )
            continue

        # General cutaway / studio explanation beat (alternates host demo & cutaway_xray/macro_prop)
        hero_prop: PropAssetType = (
            "jet_engine"
            if is_engine_theme
            else (
                "heart_assembly"
                if is_heart_theme
                else (
                    "gpu_cluster"
                    if is_ai_theme
                    else ("wall_clock" if is_travel_theme else "vault_sandbox")
                )
            )
        )
        use_cutaway = idx % 2 == 1
        set_id: SetId = "set_airplane_cabin" if (is_travel_theme and idx >= 2) else default_set
        anchor_main = SET_ANCHORS[set_id][0]
        anchor_prop = SET_ANCHORS[set_id][-1]
        if use_cutaway:
            shots.append(
                ShotBlockingSpec(
                    shot_id=f"shot_{idx + 1:02d}",
                    beat_id=beat_id,
                    start_s=start_s,
                    end_s=end_s,
                    set_id=set_id,
                    lighting_preset=SET_DEFAULT_LIGHTING[set_id],
                    camera_shot_type="cutaway_xray" if idx % 4 == 1 else "macro_prop",
                    camera_motion="orbit_15deg" if idx % 4 == 1 else "slow_push_in",
                    focus_target="prop_hero_1",
                    characters=[],
                    props=[
                        PropStageAction(
                            prop_id="prop_hero_1",
                            asset_type=hero_prop,
                            position_anchor=anchor_prop,
                            motion="spin_y" if hero_prop == "jet_engine" else "pulse_scale",
                            diegetic_brand=brand_clock if hero_prop == "wall_clock" else None,
                        )
                    ],
                    narration=narration,
                    audio_track_ref=f"beat_{beat_id}.wav",
                )
            )
        else:
            host_action: ActionClipId = (
                "point_at_target"
                if idx % 4 == 0
                else ("celebrate_arms_up" if idx == len(beats) - 1 else "talk_emphatic")
            )
            host_shot: CameraShotType = (
                "wide_establishing"
                if idx == 0
                else ("low_angle_hero" if idx % 4 == 2 else "medium_single")
            )
            shots.append(
                ShotBlockingSpec(
                    shot_id=f"shot_{idx + 1:02d}",
                    beat_id=beat_id,
                    start_s=start_s,
                    end_s=end_s,
                    set_id=set_id,
                    lighting_preset=SET_DEFAULT_LIGHTING[set_id],
                    camera_shot_type=host_shot,
                    camera_motion=cam_motion,
                    focus_target="char_host",
                    characters=[
                        CharacterStageAction(
                            character_id="char_host",
                            rig=actor_rig,
                            outfit="sport_runner" if is_travel_theme else "smart_shirt",
                            position_anchor=anchor_main,
                            facing_target="camera",
                            action_clip=host_action,
                            emotion="curious" if idx < 3 else "determined",
                            speaks=True,
                        )
                    ],
                    props=[
                        PropStageAction(
                            prop_id="prop_hero_1",
                            asset_type=hero_prop,
                            position_anchor=anchor_prop,
                            motion="pulse_scale",
                        )
                    ],
                    narration=narration,
                    audio_track_ref=f"beat_{beat_id}.wav",
                )
            )

    return shots


def _build_character_story_3d_shots(
    *,
    title: str,
    beats: list[dict[str, Any]],
    timing_by_id: dict[str, dict[str, Any]],
    timing_list: list[dict[str, Any]],
    cast_preset: str,
    starting_set: str,
    brand_text: str | None,
) -> list[ShotBlockingSpec]:
    """Deterministic `@HisYTStory`-style 2-character story blocking with lip-sync & handoffs."""
    story_set = _resolve_starting_set(starting_set, "set_living_room_warm")
    anchors = SET_ANCHORS[story_set]
    anchor_a = anchors[0]
    anchor_b = anchors[1] if len(anchors) > 1 else anchors[0]
    anchor_prop = anchors[2] if len(anchors) > 2 else anchors[-1]

    title_l = title.lower()
    is_holiday = any(
        k in title_l for k in ("gift", "christmas", "holiday", "surprise", "present", "santa")
    )
    outfit_shared: OutfitId = "holiday_sweater" if is_holiday else "casual_hoodie"
    brand_chest = (
        DiegeticBrandSpec(text=brand_text, placement="sweater_chest") if brand_text else None
    )
    rig_b: CharacterRigId = "stylized_male_b" if cast_preset == "solo_host" else "stylized_female_a"

    shots: list[ShotBlockingSpec] = []
    cursor_s = 0.0
    motions: tuple[CameraMotion, ...] = (
        "slow_push_in",
        "static",
        "dolly_track",
        "slow_pull_out",
        "orbit_15deg",
    )

    for idx, beat in enumerate(beats):
        beat_id = str(beat.get("beat_id") or f"beat-{idx + 1:02d}")
        narration = str(beat.get("narration") or "").strip()
        speaker_raw = str(beat.get("speaker_id") or "narrator").strip().lower()
        text_l = f"{narration} {beat.get('on_screen_caption', '')}".lower()
        t_rec = timing_by_id.get(beat_id) or (timing_list[idx] if idx < len(timing_list) else None)
        start_s, end_s = _resolve_beat_timing(beat, t_rec, cursor_s)
        cursor_s = end_s

        # Alternate active speaker cleanly between char_a and char_b
        char_b_speaks = speaker_raw in {"challenger", "char_b", "partner", "expert"} or (
            speaker_raw == "narrator" and idx % 3 == 1
        )
        char_a_speaks = not char_b_speaks
        active_char_id = "char_b" if char_b_speaks else "char_a"

        is_gift_handoff = any(
            k in text_l
            for k in ("gift", "box", "present", "surprise", "hand", "give", "wrap", "open")
        )
        is_shock = any(
            k in text_l for k in ("shock", "wait", "what", "secret", "twist", "realized", "caught")
        )
        is_happy = any(
            k in text_l for k in ("smile", "laugh", "happy", "love", "cheer", "best", "finally")
        )

        # Shot selection covering establishing -> OTS shot-reverse-shot -> close-up -> handoff
        if idx == 0:
            shot_type: CameraShotType = "wide_establishing"
            focus_target = "char_a"
        elif is_gift_handoff and idx % 2 == 1:
            shot_type = "medium_two_shot"
            focus_target = "prop_gift_1"
        elif char_a_speaks:
            shot_type = "close_up_face" if (is_shock or idx % 4 == 2) else "ots_right"
            focus_target = "char_a"
        else:
            shot_type = "close_up_face" if (is_shock or idx % 4 == 3) else "ots_left"
            focus_target = "char_b"

        if is_gift_handoff:
            action_a: ActionClipId = "hand_over_object"
            action_b: ActionClipId = "receive_object"
        elif is_shock:
            action_a = "react_shock" if char_a_speaks else "talk_emphatic"
            action_b = "react_shock" if char_b_speaks else "nod_agree"
        else:
            action_a = "talk_emphatic" if char_a_speaks else "nod_agree"
            action_b = "talk_gesture_calm" if char_b_speaks else "idle_breathe"

        emo_a: EmotionId = (
            "shocked" if is_shock else ("happy" if is_happy or is_gift_handoff else "curious")
        )
        emo_b: EmotionId = (
            "shocked" if is_shock else ("happy" if is_happy or is_gift_handoff else "curious")
        )

        props: list[PropStageAction] = []
        if is_gift_handoff or is_holiday:
            props.append(
                PropStageAction(
                    prop_id="prop_gift_1",
                    asset_type="gift_box",
                    position_anchor=anchor_prop,
                    motion="transfer_charA_to_charB" if is_gift_handoff else "static",
                    attach_from_character="char_a" if is_gift_handoff else None,
                    attach_to_character="char_b" if is_gift_handoff else None,
                )
            )
        elif any(k in text_l for k in ("phone", "text", "message", "call")):
            props.append(
                PropStageAction(
                    prop_id="prop_phone_1",
                    asset_type="smartphone",
                    position_anchor=anchor_prop,
                    motion="pulse_scale",
                )
            )
        else:
            props.append(
                PropStageAction(
                    prop_id="prop_mug_1",
                    asset_type="coffee_mug",
                    position_anchor=anchor_prop,
                    motion="static",
                )
            )

        shots.append(
            ShotBlockingSpec(
                shot_id=f"shot_{idx + 1:02d}",
                beat_id=beat_id,
                start_s=start_s,
                end_s=end_s,
                set_id=story_set,
                lighting_preset=SET_DEFAULT_LIGHTING[story_set],
                camera_shot_type=shot_type,
                camera_motion=motions[idx % len(motions)],
                focus_target=focus_target if focus_target != "char_a" else active_char_id,
                characters=[
                    CharacterStageAction(
                        character_id="char_a",
                        rig="stylized_male_a",
                        outfit=outfit_shared,
                        position_anchor=anchor_a,
                        facing_target="char_b",
                        action_clip=action_a,
                        emotion=emo_a,
                        speaks=char_a_speaks,
                        diegetic_brand=brand_chest,
                    ),
                    CharacterStageAction(
                        character_id="char_b",
                        rig=rig_b,
                        outfit=outfit_shared,
                        position_anchor=anchor_b,
                        facing_target="char_a",
                        action_clip=action_b,
                        emotion=emo_b,
                        speaks=char_b_speaks,
                    ),
                ],
                props=props,
                narration=narration,
                audio_track_ref=f"beat_{beat_id}.wav",
            )
        )

    return shots


def build_deterministic_stage_blocking(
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
    """Compile topic- & beat-aware deterministic 3D blocking validated against cinema rules."""
    safe_beats = [b for b in beats if isinstance(b, dict)]
    if not safe_beats:
        safe_beats = [
            {
                "beat_id": "beat-01",
                "narration": title.strip() or "Watch how this unfolds.",
                "target_duration_sec": 3.0,
            }
        ]
    timing_list = [t for t in (beat_timings or []) if isinstance(t, dict)]
    timing_by_id = {str(t["beat_id"]): t for t in timing_list if t.get("beat_id")}
    brand = sanitize_diegetic_brand_text(diegetic_brand_text)
    style_clean = (studio_style or "explainer_3d").strip().lower()

    if style_clean == "character_story_3d":
        shots = _build_character_story_3d_shots(
            title=title,
            beats=safe_beats,
            timing_by_id=timing_by_id,
            timing_list=timing_list,
            cast_preset=cast_preset,
            starting_set=starting_set,
            brand_text=brand,
        )
    else:
        shots = _build_explainer_3d_shots(
            title=title,
            beats=safe_beats,
            timing_by_id=timing_by_id,
            timing_list=timing_list,
            cast_preset=cast_preset,
            starting_set=starting_set,
            brand_text=brand,
        )

    width, height = (1080, 1920) if aspect_ratio == "9:16" else (1920, 1080)
    dsl = EpisodeBlockingDSL(
        schema_version="3.0",
        episode_id=episode_id,
        title=title.strip() or "Untitled 3D Story",
        studio_style=style_clean,
        aspect_ratio=aspect_ratio,
        width=width,
        height=height,
        fps=fps,
        render_mode="stage_3d",
        shots=shots,
    )
    return validate_and_fix_blocking(dsl)
