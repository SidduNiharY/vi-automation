"""U1-U4 commercial-safe visual specs: Depth Anything V2 Small 2.5D, Matte, Maps, Manim, Looks."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from vi_automation.compliance.licenses import BannedLicenseError, validate_model_license

DEPTH_ANYTHING_V2_SMALL_MODEL = "depth-anything-v2-small-24.8m"
DEPTH_ANYTHING_V2_SMALL_LICENSE = "Apache-2.0"

_CHANNEL_LOOKS_JSON = (
    Path(__file__).resolve().parents[3]
    / "packages"
    / "media-runner"
    / "presets"
    / "channel-looks.json"
)

_FALLBACK_LOOK_PRESETS: dict[str, dict[str, Any]] = {
    "cobalt-studio": {
        "profile_id": "tech_ai_explainers",
        "label": "Cobalt Studio (Crisp Engineering Editorial)",
        "adjustments": {
            "exposure": 0.04,
            "contrast": 0.14,
            "highlights": -0.08,
            "shadows": 0.08,
            "temperature": -0.09,
            "vibrance": 0.12,
        },
        "details": {"sharpen": 0.16, "vignette": 0.18, "grain": 0.07},
        "palette": {"bg_primary": "#060b16", "accent_primary": "#22d3ee"},
    },
    "warm-archival": {
        "profile_id": "history_psych_stories",
        "label": "Warm Archival (16mm Documentary & Kodachrome)",
        "adjustments": {
            "exposure": 0.02,
            "contrast": 0.11,
            "highlights": -0.14,
            "shadows": 0.12,
            "temperature": 0.15,
            "saturation": -0.06,
            "vibrance": 0.08,
        },
        "details": {"vignette": 0.28, "grain": 0.16},
        "palette": {"bg_primary": "#120e0a", "accent_primary": "#f59e0b"},
    },
    "amber-cinema": {
        "profile_id": "scifi_original_shorts",
        "label": "Amber Cinema (Anamorphic Teal & Tungsten)",
        "adjustments": {
            "exposure": -0.02,
            "contrast": 0.19,
            "highlights": -0.06,
            "shadows": -0.05,
            "temperature": -0.04,
            "vibrance": 0.15,
        },
        "details": {"vignette": 0.25, "grain": 0.12},
        "palette": {"bg_primary": "#05080f", "accent_primary": "#fb923c"},
    },
    "neutral-studio": {
        "profile_id": "default",
        "label": "Neutral Broadcast Studio (Rec.709 Clean)",
        "adjustments": {
            "exposure": 0.0,
            "contrast": 0.08,
            "highlights": -0.05,
            "shadows": 0.05,
        },
        "details": {"vignette": 0.12, "grain": 0.04},
        "palette": {"bg_primary": "#090d16", "accent_primary": "#38bdf8"},
    },
}


class DepthParallaxSpec(BaseModel):
    """U2 2.5D WebGL depth-parallax parameters using Depth Anything V2 Small (Apache 2.0 ONLY)."""

    model_config = ConfigDict(extra="forbid")

    model_id: str = DEPTH_ANYTHING_V2_SMALL_MODEL
    license_code: str = DEPTH_ANYTHING_V2_SMALL_LICENSE
    source_image_path: str = Field(min_length=1)
    depth_map_path: str = Field(min_length=1)
    max_displacement_px: float = Field(default=28.0, ge=4.0, le=96.0)
    camera_pan_x: float = Field(default=0.06, ge=-0.25, le=0.25)
    camera_pan_y: float = Field(default=0.02, ge=-0.25, le=0.25)
    zoom_start: float = Field(default=1.02, ge=1.0, le=1.5)
    zoom_end: float = Field(default=1.10, ge=1.0, le=1.5)
    focal_plane: float = Field(default=0.45, ge=0.0, le=1.0)
    duration_s: float = Field(default=5.0, gt=0.0)
    hf_hub_offline: bool = True
    trust_remote_code: bool = False


class TextBehindSubjectSpec(BaseModel):
    """U2 HyperFrames remove-background (u2net) text-behind-subject depth layering spec."""

    model_config = ConfigDict(extra="forbid")

    matte_engine: str = Field(default="hyperframes-remove-background-u2net")
    matte_license_code: str = Field(default="Apache-2.0")
    subject_image_path: str = Field(min_length=1)
    background_image_path: str = Field(min_length=1)
    headline_text: str = Field(min_length=1, max_length=120)
    font_family: str = Field(default="Space Grotesk")
    font_license_code: str = Field(default="OFL-1.1")
    font_size_px: int = Field(default=136, ge=48, le=320)
    headline_y_px: int = Field(default=540, ge=120, le=1248)
    accent_color: str = Field(default="#22d3ee")
    depth_parallax: DepthParallaxSpec | None = None


class MapWaypoint(BaseModel):
    """Single geographic coordinate pinned on an offline U1 animated map."""

    model_config = ConfigDict(extra="forbid")

    label: str = Field(min_length=1)
    lon: float = Field(ge=-180.0, le=180.0)
    lat: float = Field(ge=-90.0, le=90.0)
    highlight_color: str = Field(default="#f59e0b")


class AnimatedMapSceneSpec(BaseModel):
    """U1 Vox-style offline Natural Earth (CC0) + D3-Geo (ISC) animated map spec (zero tiles)."""

    model_config = ConfigDict(extra="forbid")

    scene_id: str = Field(min_length=1)
    topojson_asset_path: str = Field(min_length=1)
    projection: str = Field(default="geoNaturalEarth1")
    waypoints: list[MapWaypoint] = Field(min_length=1)
    draw_route_arc: bool = True
    duration_s: float = Field(default=6.0, gt=0.0)
    data_license_code: str = Field(default="CC0")
    renderer_license_code: str = Field(default="ISC")
    offline_only: bool = True

    @field_validator("topojson_asset_path")
    @classmethod
    def _enforce_local_offline_asset(cls, value: str) -> str:
        lowered = value.strip().lower()
        if lowered.startswith(("http://", "https://", "//")):
            raise ValueError(
                f"VSEC-06 violation: U1 animated map must use local bundled TopoJSON, not {value!r}"
            )
        return value


class ManimClipSpec(BaseModel):
    """U3 Manim Community (MIT) procedural visual clip spec mounted into HyperFrames."""

    model_config = ConfigDict(extra="forbid")

    scene_class: str = Field(min_length=1)
    script_path: str = Field(min_length=1)
    output_mp4: str = Field(min_length=1)
    width: int = Field(default=1920, gt=0)
    height: int = Field(default=1080, gt=0)
    fps: int = Field(default=60, ge=24, le=60)
    license_code: str = Field(default="MIT")


class ChannelLookPreset(BaseModel):
    """U4 per-channel cinematic film look & visual unification preset."""

    model_config = ConfigDict(extra="forbid")

    preset_name: str = Field(min_length=1)
    profile_id: str = Field(min_length=1)
    label: str = Field(min_length=1)
    adjustments: dict[str, float] = Field(default_factory=dict)
    details: dict[str, float] = Field(default_factory=dict)
    palette: dict[str, str] = Field(default_factory=dict)


def build_depth_parallax_spec(
    *,
    source_image_path: str,
    depth_map_path: str,
    model_id: str = DEPTH_ANYTHING_V2_SMALL_MODEL,
    license_code: str = DEPTH_ANYTHING_V2_SMALL_LICENSE,
    max_displacement_px: float = 28.0,
    camera_pan_x: float = 0.06,
    camera_pan_y: float = 0.02,
    zoom_start: float = 1.02,
    zoom_end: float = 1.10,
    duration_s: float = 5.0,
) -> DepthParallaxSpec:
    """Validate depth model strictly against VSEC-39 (Small Apache 2.0 ONLY) and build spec."""
    validate_model_license(model_id, license_code)
    norm = model_id.strip().lower()
    if "depth-anything-v2" in norm and "small" not in norm:
        raise BannedLicenseError(
            f"VSEC-39 blocked depth model {model_id!r}: only Depth Anything V2 Small (24.8M, "
            "Apache-2.0) is commercial-cleared."
        )
    return DepthParallaxSpec(
        model_id=model_id,
        license_code=license_code,
        source_image_path=source_image_path,
        depth_map_path=depth_map_path,
        max_displacement_px=max_displacement_px,
        camera_pan_x=camera_pan_x,
        camera_pan_y=camera_pan_y,
        zoom_start=zoom_start,
        zoom_end=zoom_end,
        duration_s=duration_s,
    )


def build_text_behind_subject_spec(
    *,
    subject_image_path: str,
    background_image_path: str,
    headline_text: str,
    font_family: str = "Space Grotesk",
    headline_y_px: int = 540,
    depth_parallax: DepthParallaxSpec | None = None,
) -> TextBehindSubjectSpec:
    """Build U2 HyperFrames remove-background (u2net) text-behind-subject layering spec."""
    validate_model_license("u2net-matte", "Apache-2.0")
    validate_model_license(font_family, "OFL-1.1")
    return TextBehindSubjectSpec(
        subject_image_path=subject_image_path,
        background_image_path=background_image_path,
        headline_text=headline_text,
        font_family=font_family,
        headline_y_px=headline_y_px,
        depth_parallax=depth_parallax,
    )


def build_animated_map_spec(
    *,
    scene_id: str,
    waypoints: list[MapWaypoint],
    topojson_asset_path: str = "packages/media-runner/assets/geo/world-110m.topo.json",
    projection: str = "geoNaturalEarth1",
    duration_s: float = 6.0,
) -> AnimatedMapSceneSpec:
    """Build U1 offline Natural Earth (CC0) + D3-Geo (ISC) animated map scene spec."""
    validate_model_license("natural-earth-geodata", "CC0")
    validate_model_license("d3-geo", "ISC")
    return AnimatedMapSceneSpec(
        scene_id=scene_id,
        topojson_asset_path=topojson_asset_path,
        projection=projection,
        waypoints=waypoints,
        duration_s=duration_s,
    )


def build_manim_clip_spec(
    *,
    scene_class: str,
    script_path: str,
    output_mp4: str,
    width: int = 1920,
    height: int = 1080,
    fps: int = 60,
) -> ManimClipSpec:
    """Build U3 Manim Community (MIT) procedural visual clip spec."""
    validate_model_license("manim-community", "MIT")
    return ManimClipSpec(
        scene_class=scene_class,
        script_path=script_path,
        output_mp4=output_mp4,
        width=width,
        height=height,
        fps=fps,
    )


def get_channel_look_preset(preset_name: str) -> ChannelLookPreset:
    """Load U4 per-channel media-treatment grading preset matching channel-looks.json."""
    presets: dict[str, Any] = {}
    if _CHANNEL_LOOKS_JSON.is_file():
        raw = json.loads(_CHANNEL_LOOKS_JSON.read_text(encoding="utf-8"))
        for key, item in raw.get("presets", {}).items():
            mt = item.get("hyperframes_media_treatment", {})
            presets[key] = {
                "profile_id": item.get("profile_id", "default"),
                "label": item.get("label", key),
                "adjustments": mt.get("adjustments", {}),
                "details": mt.get("details", {}),
                "palette": item.get("palette", {}),
            }
    else:
        presets = _FALLBACK_LOOK_PRESETS

    if preset_name not in presets:
        raise KeyError(
            f"Unknown channel look preset {preset_name!r}; available: {sorted(presets.keys())}"
        )
    data = presets[preset_name]
    return ChannelLookPreset(
        preset_name=preset_name,
        profile_id=str(data["profile_id"]),
        label=str(data["label"]),
        adjustments={k: float(v) for k, v in data.get("adjustments", {}).items()},
        details={k: float(v) for k, v in data.get("details", {}).items()},
        palette={k: str(v) for k, v in data.get("palette", {}).items()},
    )
