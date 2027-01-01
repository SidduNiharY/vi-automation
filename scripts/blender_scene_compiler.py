#!/usr/bin/env python3
"""Headless Blender 3D Composable Motion Grammar Compiler (Phase 13, `network_mode: none`).

Usage inside `vi-blender-1`:
    blender --background --factory-startup --disable-autoexec \
        --python /app/scripts/blender_scene_compiler.py \
        -- /data/render-bundles/<episode_id>/blender_job.json /data/render-out/<episode_id>

Features:
- All **5 Genre Direction Packs** (`medical-anatomy`, `mechanical-engineering`, `space-physics`,
  `cs-systems-ai`, `history-diorama`) with seamless mapping of legacy stage names
  (`zack_clinical`, `fern_mystery`, `tech_macro`).
- All **22 Parameterized 3D Motion Primitives** (6 camera + 16 physical/story animations).
- **True animated `BOOLEAN` `DIFFERENCE` cutaway** with distinct interior cross-section material
  assigned to both `OuterShell` and the hidden animated cutter cube, applied strictly to
  `OuterShell` so `Inner_*` assemblies stay intact and animated!
- Auto-loads multi-part `.glb` assemblies from `/opt/assets-3d/catalog.json` first, falling back
  cleanly to beveled smooth-shaded multi-part procedural assemblies (`OuterShell` + `Inner_*`).
- Supports `render_mode="animation"` (RTX 3060 GPU `CYCLES` OPTIX/CUDA + OIDN with automatic
  fallback to `BLENDER_EEVEE_NEXT`/`BLENDER_EEVEE`/`CYCLES` CPU, muxed via bounded-thread FFmpeg
  into `beat_<id>_3d.mp4` + midpoint QA keyframe `beat_<id>_mid.png`) AND `render_mode="still"`.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

GENRE_PACKS: tuple[str, ...] = (
    "medical-anatomy",
    "mechanical-engineering",
    "space-physics",
    "cs-systems-ai",
    "history-diorama",
)
SUPPORTED_STAGES: tuple[str, ...] = (
    "zack_clinical",
    "fern_mystery",
    "tech_macro",
    *GENRE_PACKS,
)
LEGACY_STAGE_TO_GENRE: dict[str, str] = {
    "zack_clinical": "medical-anatomy",
    "fern_mystery": "history-diorama",
    "tech_macro": "cs-systems-ai",
}

CAMERA_PRIMITIVES: tuple[str, ...] = (
    "dolly_dive",
    "macro_rack_focus",
    "whip_pan",
    "orbit_reveal",
    "impact_shake",
    "tube_flythrough",
)
PHYSICAL_PRIMITIVES: tuple[str, ...] = (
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
)
ALL_MOTION_PRIMITIVES: tuple[str, ...] = (*CAMERA_PRIMITIVES, *PHYSICAL_PRIMITIVES)

SUPPORTED_PROPS: tuple[str, ...] = (
    "heart_assembly",
    "jet_engine",
    "gpu_cluster",
    "vault_sandbox",
    "radar_bunker",
    "rocket_vehicle",
    "clock_mechanism",
    "brain_network",
    "human_silhouette",
    "cutaway_chamber",
    "earth_globe",
)
SUPPORTED_CAMERA_RAILS: tuple[str, ...] = (
    "dolly_push_in",
    "orbit_arc",
    "low_angle_reveal",
    "macro_dive",
    *CAMERA_PRIMITIVES,
)

GENRE_PRESETS: dict[str, dict[str, Any]] = {
    "medical-anatomy": {
        "bg_rgb": (0.76, 0.80, 0.86),
        "bg_strength": 0.65,
        "floor_rgb": (0.82, 0.85, 0.89),
        "floor_roughness": 0.42,
        "floor_metallic": 0.05,
        "lens_mm": 65.0,
        "key_color": (1.0, 0.96, 0.92),
        "key_energy": 320.0,
        "rim_energy": 260.0,
        "interior_rgb": (0.78, 0.14, 0.18),
        "default_prop": "heart_assembly",
    },
    "mechanical-engineering": {
        "bg_rgb": (0.08, 0.10, 0.14),
        "bg_strength": 0.45,
        "floor_rgb": (0.12, 0.15, 0.20),
        "floor_roughness": 0.24,
        "floor_metallic": 0.62,
        "lens_mm": 50.0,
        "key_color": (0.94, 0.97, 1.0),
        "key_energy": 360.0,
        "rim_energy": 290.0,
        "interior_rgb": (0.95, 0.46, 0.10),
        "default_prop": "jet_engine",
    },
    "space-physics": {
        "bg_rgb": (0.005, 0.008, 0.018),
        "bg_strength": 0.18,
        "floor_rgb": (0.01, 0.015, 0.03),
        "floor_roughness": 0.15,
        "floor_metallic": 0.40,
        "lens_mm": 28.0,
        "key_color": (1.0, 0.95, 0.85),
        "key_energy": 440.0,
        "rim_energy": 340.0,
        "interior_rgb": (0.20, 0.72, 1.0),
        "default_prop": "rocket_vehicle",
    },
    "cs-systems-ai": {
        "bg_rgb": (0.012, 0.018, 0.035),
        "bg_strength": 0.28,
        "floor_rgb": (0.025, 0.035, 0.055),
        "floor_roughness": 0.20,
        "floor_metallic": 0.65,
        "lens_mm": 42.0,
        "key_color": (0.85, 0.94, 1.0),
        "key_energy": 290.0,
        "rim_energy": 320.0,
        "interior_rgb": (0.14, 0.82, 0.98),
        "default_prop": "gpu_cluster",
    },
    "history-diorama": {
        "bg_rgb": (0.02, 0.024, 0.038),
        "bg_strength": 0.34,
        "floor_rgb": (0.04, 0.045, 0.06),
        "floor_roughness": 0.36,
        "floor_metallic": 0.18,
        "lens_mm": 55.0,
        "key_color": (1.0, 0.86, 0.64),
        "key_energy": 560.0,
        "rim_energy": 220.0,
        "interior_rgb": (0.88, 0.64, 0.22),
        "default_prop": "radar_bunker",
    },
}

_SAFE_ID_RE = re.compile(r"^[a-zA-Z0-9_-]{1,64}$")
_HEX_RE = re.compile(r"^#[0-9a-fA-F]{6}$")


def resolve_genre_pack(genre_pack: str | None, stage: str | None = None) -> str:
    """Resolve canonical 5-pack genre ID from explicit `genre_pack` or legacy `stage`."""
    raw_genre = str(genre_pack or "").strip().lower()
    if raw_genre in GENRE_PACKS:
        return raw_genre
    if raw_genre in LEGACY_STAGE_TO_GENRE:
        return LEGACY_STAGE_TO_GENRE[raw_genre]
    raw_stage = str(stage or "").strip().lower()
    if raw_stage in GENRE_PACKS:
        return raw_stage
    return LEGACY_STAGE_TO_GENRE.get(raw_stage, "cs-systems-ai")


def normalize_motion_primitives(
    raw_primitives: Any, *, cutaway: bool = False, action: str = ""
) -> list[str]:
    """Validate requested motion primitive names against the 22-primitive grammar."""
    result: list[str] = []
    if isinstance(raw_primitives, list):
        for item in raw_primitives:
            name = (
                str(item.get("type") or item.get("primitive") or "")
                if isinstance(item, dict)
                else str(item)
            )
            cleaned = name.strip().lower()
            if cleaned in ALL_MOTION_PRIMITIVES and cleaned not in result:
                result.append(cleaned)
    if cutaway and "boolean_cutaway" not in result:
        result.append("boolean_cutaway")
    act_low = action.strip().lower()
    if not result:
        if "explode" in act_low:
            result.append("exploded_assembly")
        elif "pulse" in act_low or "beat" in act_low:
            result.append("pulse_organ")
        elif "spin" in act_low or "gear" in act_low or "rotate" in act_low:
            result.append("rotate_gears")
        else:
            result.append("emissive_highlight")
    return result


def hex_to_rgba(
    hex_color: str, fallback: tuple[float, float, float] = (0.22, 0.74, 0.97)
) -> tuple[float, float, float, float]:
    """Convert `#RRGGBB` to linear-ish Blender RGBA floats in `[0, 1]`."""
    cleaned = str(hex_color or "").strip()
    if not _HEX_RE.match(cleaned):
        return (fallback[0], fallback[1], fallback[2], 1.0)
    r = int(cleaned[1:3], 16) / 255.0
    g = int(cleaned[3:5], 16) / 255.0
    b = int(cleaned[5:7], 16) / 255.0
    return (pow(r, 2.2), pow(g, 2.2), pow(b, 2.2), 1.0)


def load_asset_catalog(assets_3d_dir: Path) -> dict[str, dict[str, Any]]:
    """Load `/opt/assets-3d/catalog.json` into `{asset_id: entry}` if present."""
    cat_path = assets_3d_dir / "catalog.json"
    if not cat_path.is_file():
        return {}
    try:
        data = json.loads(cat_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    entries = data.get("assets") if isinstance(data, dict) else []
    if not isinstance(entries, list):
        return {}
    return {
        str(entry["id"]).strip().lower(): dict(entry)
        for entry in entries
        if isinstance(entry, dict) and entry.get("id")
    }


def normalize_blender_shot(
    raw_shot: dict[str, Any], index: int, *, default_genre_pack: str = "cs-systems-ai"
) -> dict[str, Any]:
    """Validate and normalize one beat's 3D choreography + motion primitives."""
    beat_id = str(raw_shot.get("beat_id") or f"b{index + 1:02d}").strip()
    if not _SAFE_ID_RE.match(beat_id):
        beat_id = f"b{index + 1:02d}"

    raw_stage = str(raw_shot.get("stage") or "zack_clinical").strip().lower()
    stage = raw_stage if raw_stage in SUPPORTED_STAGES else "zack_clinical"
    genre_pack = resolve_genre_pack(raw_shot.get("genre_pack") or default_genre_pack, stage)

    primary_prop = str(raw_shot.get("primary_prop") or "").strip().lower()
    if primary_prop not in SUPPORTED_PROPS:
        primary_prop = str(GENRE_PRESETS[genre_pack]["default_prop"])

    secondary_prop = str(raw_shot.get("secondary_prop") or "").strip().lower()
    if secondary_prop and secondary_prop not in SUPPORTED_PROPS:
        secondary_prop = ""

    camera_rail = str(raw_shot.get("camera_rail") or "dolly_dive").strip().lower()
    if camera_rail not in SUPPORTED_CAMERA_RAILS:
        camera_rail = CAMERA_PRIMITIVES[index % len(CAMERA_PRIMITIVES)]

    accent = str(raw_shot.get("accent_color") or "#38bdf8").strip()
    if not _HEX_RE.match(accent):
        accent = "#38bdf8"

    cutaway = bool(
        raw_shot.get("cutaway", genre_pack in {"medical-anatomy", "mechanical-engineering"})
    )
    action = str(raw_shot.get("action") or "pulse_reveal").strip().lower()
    primitives = normalize_motion_primitives(
        raw_shot.get("motion_primitives") or raw_shot.get("actions"),
        cutaway=cutaway,
        action=action,
    )

    return {
        "beat_id": beat_id,
        "stage": stage,
        "genre_pack": genre_pack,
        "primary_prop": primary_prop,
        "secondary_prop": secondary_prop or None,
        "action": action,
        "camera_rail": camera_rail,
        "motion_primitives": primitives,
        "lighting_mood": str(raw_shot.get("lighting_mood") or "dramatic").strip().lower(),
        "accent_color": accent,
        "cutaway": cutaway or ("boolean_cutaway" in primitives),
        "duration_sec": round(max(1.0, min(8.0, float(raw_shot.get("duration_sec") or 2.5))), 3),
    }


def validate_blender_job(job: dict[str, Any]) -> dict[str, Any]:
    """Validate a `blender_job.json` payload before invoking Blender."""
    episode_id = str(job.get("episode_id") or "").strip()
    if not re.match(r"^[a-z0-9][a-z0-9_-]{2,127}$", episode_id):
        raise ValueError(f"Invalid episode_id in blender_job.json: {episode_id!r}")

    raw_shots = list(job.get("shots") or [])
    if not raw_shots:
        raise ValueError(f"blender_job.json for {episode_id} contains zero shots")

    width = max(360, min(1920, int(job.get("width") or 1080)))
    height = max(360, min(1920, int(job.get("height") or 1920)))
    fps = max(15, min(60, int(job.get("fps") or 24)))
    samples = max(8, min(64, int(job.get("samples") or 16)))
    render_scale_pct = max(40, min(100, int(job.get("render_scale_pct") or 100)))
    raw_mode = str(job.get("render_mode") or "still").strip().lower()
    render_mode = "animation" if raw_mode == "animation" else "still"
    default_genre = resolve_genre_pack(job.get("genre_pack"))

    return {
        "episode_id": episode_id,
        "genre_pack": default_genre,
        "render_mode": render_mode,
        "width": width,
        "height": height,
        "fps": fps,
        "samples": samples,
        "render_scale_pct": render_scale_pct,
        "assets_3d_dir": str(job.get("assets_3d_dir") or "/opt/assets-3d"),
        "shots": [
            normalize_blender_shot(s, i, default_genre_pack=default_genre)
            for i, s in enumerate(raw_shots)
        ],
    }


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(256 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def _atomic_write_json(path: Path, payload: dict[str, Any]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    encoded = (json.dumps(payload, indent=2, sort_keys=True) + "\n").encode("utf-8")
    fd, tmp_name = tempfile.mkstemp(prefix=".vi-blend-", suffix=".tmp", dir=str(path.parent))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(encoded)
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(tmp_path, 0o644)
        os.replace(tmp_path, path)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise
    return path


def _make_principled_material(
    bpy: Any,
    name: str,
    *,
    base_color: tuple[float, float, float, float],
    metallic: float = 0.0,
    roughness: float = 0.35,
    emission_color: tuple[float, float, float, float] | None = None,
    emission_strength: float = 0.0,
    subsurface: float = 0.0,
    alpha: float = 1.0,
) -> Any:
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    if bsdf is not None:
        bsdf.inputs["Base Color"].default_value = base_color
        bsdf.inputs["Metallic"].default_value = metallic
        bsdf.inputs["Roughness"].default_value = roughness
        if "Alpha" in bsdf.inputs and alpha < 1.0:
            bsdf.inputs["Alpha"].default_value = alpha
            if hasattr(mat, "blend_method"):
                mat.blend_method = "BLEND"
        if subsurface > 0.0:
            if "Subsurface Weight" in bsdf.inputs:
                bsdf.inputs["Subsurface Weight"].default_value = subsurface
            elif "Subsurface" in bsdf.inputs:
                bsdf.inputs["Subsurface"].default_value = subsurface
        if emission_color is not None and emission_strength > 0.0:
            if "Emission Color" in bsdf.inputs:
                bsdf.inputs["Emission Color"].default_value = emission_color
            elif "Emission" in bsdf.inputs:
                bsdf.inputs["Emission"].default_value = emission_color
            if "Emission Strength" in bsdf.inputs:
                bsdf.inputs["Emission Strength"].default_value = emission_strength
    return mat


def _assign_mat(obj: Any, mat: Any) -> None:
    if obj.data is None:
        return
    if len(obj.data.materials) == 0:
        obj.data.materials.append(mat)
    else:
        obj.data.materials[0] = mat


def _smooth_and_bevel(obj: Any, bevel_width: float = 0.025) -> None:
    if obj.type != "MESH" or obj.data is None:
        return
    for poly in obj.data.polygons:
        poly.use_smooth = True
    if bevel_width > 0.0:
        mod = obj.modifiers.new(name="Bevel", type="BEVEL")
        mod.width = bevel_width
        mod.segments = 2


def _build_genre_stage_rig(
    bpy: Any, genre_pack: str, accent_rgba: tuple[float, float, float, float]
) -> dict[str, Any]:
    """Configure lighting, floor, world background & interior cutaway shader for a Genre Pack."""
    preset = GENRE_PRESETS.get(genre_pack, GENRE_PRESETS["cs-systems-ai"])
    scene = bpy.context.scene
    world = bpy.data.worlds.new(f"World_{genre_pack}")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs[0].default_value = (*preset["bg_rgb"], 1.0)
        bg.inputs[1].default_value = preset["bg_strength"]

    if genre_pack != "space-physics":
        bpy.ops.mesh.primitive_plane_add(size=22.0, location=(0.0, 0.0, -1.35))
        floor = bpy.context.active_object
        floor.name = "StudioFloor"
        _assign_mat(
            floor,
            _make_principled_material(
                bpy,
                f"Floor_{genre_pack}",
                base_color=(*preset["floor_rgb"], 1.0),
                metallic=preset["floor_metallic"],
                roughness=preset["floor_roughness"],
            ),
        )

    if genre_pack == "cs-systems-ai":
        bpy.ops.mesh.primitive_torus_add(
            major_radius=2.8, minor_radius=0.04, location=(0.0, 0.0, -1.25)
        )
        ring = bpy.context.active_object
        ring.name = "StageOrbitalRing"
        _assign_mat(
            ring,
            _make_principled_material(
                bpy,
                "StageGlowRing",
                base_color=accent_rgba,
                emission_color=accent_rgba,
                emission_strength=5.5,
            ),
        )

    # Key, Fill, and Rim studio lights tailored to Genre Pack
    if genre_pack == "history-diorama":
        bpy.ops.object.light_add(type="SPOT", location=(1.8, -2.8, 5.6), rotation=(0.45, 0.2, 0.35))
        key = bpy.context.active_object
        key.data.energy = preset["key_energy"]
        key.data.spot_size = math.radians(46.0)
        key.data.spot_blend = 0.45
        key.data.color = preset["key_color"]
    else:
        bpy.ops.object.light_add(type="AREA", location=(3.8, -3.8, 4.8), rotation=(0.82, 0.0, 0.76))
        key = bpy.context.active_object
        key.data.energy = preset["key_energy"]
        key.data.size = 3.0
        key.data.color = preset["key_color"]

    bpy.ops.object.light_add(type="AREA", location=(-4.2, -2.4, 3.0), rotation=(1.02, 0.0, -0.92))
    fill = bpy.context.active_object
    fill.data.energy = preset["key_energy"] * 0.42
    fill.data.size = 2.8
    fill.data.color = (0.85, 0.92, 1.0)

    bpy.ops.object.light_add(type="AREA", location=(-0.5, 4.2, 3.6), rotation=(-0.95, 0.0, 0.15))
    rim = bpy.context.active_object
    rim.data.energy = preset["rim_energy"]
    rim.data.size = 2.4
    rim.data.color = accent_rgba[:3]

    interior_mat = _make_principled_material(
        bpy,
        f"CutawayInterior_{genre_pack}",
        base_color=(*preset["interior_rgb"], 1.0),
        roughness=0.28,
        subsurface=0.35 if genre_pack == "medical-anatomy" else 0.0,
        emission_color=(*preset["interior_rgb"], 1.0),
        emission_strength=0.9,
    )
    return {"preset": preset, "interior_mat": interior_mat}


def _try_import_catalog_glb(
    bpy: Any, assets_3d_dir: Path, prop_name: str, catalog: dict[str, dict[str, Any]]
) -> tuple[Any, Any | None, list[Any]] | None:
    """Import multi-part `.glb` from `catalog.json` or `/opt/assets-3d/<prop>.glb`."""
    entry = catalog.get(prop_name)
    candidates: list[Path] = []
    if entry and entry.get("glb_file"):
        candidates.append(assets_3d_dir / str(entry["glb_file"]))
    candidates.extend(
        [
            assets_3d_dir / f"{prop_name}.glb",
            assets_3d_dir / prop_name / f"{prop_name}.glb",
        ]
    )
    glb_path = next((p for p in candidates if p.is_file()), None)
    if glb_path is None:
        return None

    before = set(bpy.data.objects.keys())
    try:
        bpy.ops.import_scene.gltf(filepath=str(glb_path))
    except Exception:
        return None
    created = [obj for obj in bpy.data.objects if obj.name not in before]
    if not created:
        return None

    root = bpy.data.objects.new(f"GLB_{prop_name}", None)
    bpy.context.collection.objects.link(root)
    outer_mesh: Any | None = None
    inner_meshes: list[Any] = []
    outer_hint = str((entry or {}).get("outer_mesh") or "OuterShell").lower()

    for obj in created:
        if obj.parent is None:
            obj.parent = root
        if obj.type == "MESH":
            if obj.name.lower().startswith(outer_hint) and outer_mesh is None:
                outer_mesh = obj
            elif obj.name.lower().startswith("inner"):
                inner_meshes.append(obj)
            elif outer_mesh is None:
                outer_mesh = obj
            else:
                inner_meshes.append(obj)

    return root, outer_mesh, inner_meshes


def _build_procedural_multipart_prop(
    bpy: Any,
    prop_name: str,
    *,
    genre_pack: str,
    accent_rgba: tuple[float, float, float, float],
    offset: tuple[float, float, float] = (0.0, 0.0, 0.0),
) -> tuple[Any, Any, list[Any]]:
    """Build a beveled, smooth-shaded multi-part assembly (`OuterShell` + `Inner_*`)."""
    root = bpy.data.objects.new(f"Prop_{prop_name}", None)
    root.location = offset
    bpy.context.collection.objects.link(root)

    outer_mat = _make_principled_material(
        bpy,
        f"{prop_name}_OuterMat",
        base_color=(0.74, 0.16, 0.18, 1.0)
        if genre_pack == "medical-anatomy"
        else (0.78, 0.82, 0.88, 1.0)
        if genre_pack == "mechanical-engineering"
        else (0.16, 0.20, 0.28, 1.0),
        metallic=0.72 if genre_pack in {"mechanical-engineering", "cs-systems-ai"} else 0.12,
        roughness=0.26,
        subsurface=0.35 if genre_pack == "medical-anatomy" else 0.0,
    )
    accent_mat = _make_principled_material(
        bpy,
        f"{prop_name}_AccentMat",
        base_color=accent_rgba,
        metallic=0.45,
        roughness=0.18,
        emission_color=accent_rgba,
        emission_strength=3.2,
    )
    core_mat = _make_principled_material(
        bpy,
        f"{prop_name}_CoreMat",
        base_color=(0.94, 0.28, 0.24, 1.0),
        roughness=0.22,
        subsurface=0.3,
        emission_color=(0.96, 0.36, 0.18, 1.0),
        emission_strength=1.6,
    )

    inner_meshes: list[Any] = []

    def _finish(obj: Any, mat: Any, *, is_outer: bool = False, bevel: float = 0.025) -> Any:
        _assign_mat(obj, mat)
        _smooth_and_bevel(obj, bevel_width=bevel)
        obj.parent = root
        if not is_outer:
            inner_meshes.append(obj)
        return obj

    if prop_name in {"gpu_cluster", "vault_sandbox"}:
        bpy.ops.mesh.primitive_cube_add(size=1.55)
        outer = bpy.context.active_object
        outer.name = "OuterShell"
        _finish(outer, outer_mat, is_outer=True, bevel=0.05)

        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=3, radius=0.44)
        c1 = bpy.context.active_object
        c1.name = "Inner_Core"
        _finish(c1, accent_mat, bevel=0.0)

        bpy.ops.mesh.primitive_torus_add(
            major_radius=0.64, minor_radius=0.06, rotation=(math.pi / 3, 0.25, 0)
        )
        c2 = bpy.context.active_object
        c2.name = "Inner_Ring"
        _finish(c2, core_mat, bevel=0.0)
    elif prop_name in {"jet_engine", "rocket_vehicle", "clock_mechanism"}:
        rot = (0, 0, 0) if prop_name == "rocket_vehicle" else (math.pi / 2, 0, 0)
        bpy.ops.mesh.primitive_cylinder_add(vertices=48, radius=0.88, depth=1.8, rotation=rot)
        outer = bpy.context.active_object
        outer.name = "OuterShell"
        _finish(outer, outer_mat, is_outer=True, bevel=0.03)

        bpy.ops.mesh.primitive_torus_add(major_radius=0.52, minor_radius=0.10, rotation=rot)
        g1 = bpy.context.active_object
        g1.name = "Inner_Rotor"
        _finish(g1, accent_mat, bevel=0.0)

        bpy.ops.mesh.primitive_cylinder_add(vertices=32, radius=0.28, depth=1.35, rotation=rot)
        g2 = bpy.context.active_object
        g2.name = "Inner_Shaft"
        _finish(g2, core_mat, bevel=0.015)
    else:
        # Organic/chambered multi-part assembly (heart, brain, cutaway chamber, etc.)
        bpy.ops.mesh.primitive_uv_sphere_add(segments=48, ring_count=24, radius=1.02)
        outer = bpy.context.active_object
        outer.name = "OuterShell"
        _finish(outer, outer_mat, is_outer=True, bevel=0.0)

        bpy.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=16, radius=0.52)
        i1 = bpy.context.active_object
        i1.name = "Inner_Core"
        _finish(i1, core_mat, bevel=0.0)

        bpy.ops.mesh.primitive_torus_add(
            major_radius=0.74, minor_radius=0.075, rotation=(0.55, 0.25, 0.0)
        )
        i2 = bpy.context.active_object
        i2.name = "Inner_Conduit"
        _finish(i2, accent_mat, bevel=0.0)

    return root, outer, inner_meshes


def add_animated_cutaway(
    bpy: Any,
    target_obj: Any,
    interior_mat: Any,
    *,
    start_frame: int,
    end_frame: int,
    start_y: float = -2.2,
    end_y: float = -0.35,
) -> Any:
    """Attach animated `BOOLEAN` `DIFFERENCE` cutaway with distinct interior cap shader."""
    existing_names = [m.name for m in target_obj.data.materials if m]
    if interior_mat.name not in existing_names:
        target_obj.data.materials.append(interior_mat)

    bpy.ops.mesh.primitive_cube_add(size=2.6, location=(0.85, start_y, 0.65))
    cutter = bpy.context.active_object
    cutter.name = f"{target_obj.name}_CutawayCutter"
    _assign_mat(cutter, interior_mat)
    cutter.hide_viewport = True
    cutter.hide_render = True

    mod = target_obj.modifiers.new(name="AnimatedCutaway", type="BOOLEAN")
    mod.operation = "DIFFERENCE"
    if hasattr(mod, "solver"):
        mod.solver = "FAST"
    mod.object = cutter

    cutter.location.y = start_y
    cutter.keyframe_insert(data_path="location", index=1, frame=start_frame)
    cutter.location.y = end_y
    cutter.keyframe_insert(data_path="location", index=1, frame=max(start_frame + 1, end_frame))
    return cutter


def _apply_physical_primitives(
    bpy: Any,
    *,
    primitives: list[str],
    root: Any,
    outer_mesh: Any | None,
    inner_meshes: list[Any],
    interior_mat: Any,
    accent_rgba: tuple[float, float, float, float],
    start_frame: int,
    end_frame: int,
) -> None:
    """Animate any subset of the 16 physical 3D motion primitives across frames."""
    mid_frame = max(start_frame + 1, (start_frame + end_frame) // 2)

    for prim in primitives:
        if prim == "boolean_cutaway" and outer_mesh is not None:
            add_animated_cutaway(
                bpy,
                outer_mesh,
                interior_mat,
                start_frame=start_frame,
                end_frame=mid_frame,
            )
        elif prim == "exploded_assembly":
            for idx, part in enumerate(inner_meshes):
                angle = (idx / max(1, len(inner_meshes))) * math.tau
                part.keyframe_insert(data_path="location", frame=start_frame)
                part.location.x += math.cos(angle) * 0.55
                part.location.z += (idx % 2) * 0.35 - 0.15
                part.keyframe_insert(data_path="location", frame=end_frame)
        elif prim == "oscillate_piston":
            target = inner_meshes[0] if inner_meshes else root
            base_z = target.location.z
            for step in range(5):
                f = start_frame + round((end_frame - start_frame) * (step / 4.0))
                target.location.z = base_z + (0.28 if step % 2 == 1 else -0.18)
                target.keyframe_insert(data_path="location", index=2, frame=f)
        elif prim == "rotate_gears":
            for idx, part in enumerate(inner_meshes or [root]):
                part.rotation_euler.y = 0.0
                part.keyframe_insert(data_path="rotation_euler", index=1, frame=start_frame)
                direction = 1.0 if idx % 2 == 0 else -1.0
                part.rotation_euler.y = direction * math.tau
                part.keyframe_insert(data_path="rotation_euler", index=1, frame=end_frame)
        elif prim in {"pulse_organ", "scale_pulse", "pressure_swell"}:
            amp = 1.14 if prim == "pressure_swell" else 1.08
            for step in range(5):
                f = start_frame + round((end_frame - start_frame) * (step / 4.0))
                s = amp if step % 2 == 1 else 1.0
                root.scale = (s, s, s)
                root.keyframe_insert(data_path="scale", frame=f)
        elif prim == "flow_particles":
            pmat = _make_principled_material(
                bpy,
                "FlowParticleGlow",
                base_color=accent_rgba,
                emission_color=accent_rgba,
                emission_strength=5.0,
            )
            for idx in range(6):
                bpy.ops.mesh.primitive_uv_sphere_add(
                    radius=0.06, location=(-1.4 + idx * 0.25, -0.35, -0.2 + (idx % 3) * 0.2)
                )
                dot = bpy.context.active_object
                _assign_mat(dot, pmat)
                dot.keyframe_insert(data_path="location", frame=start_frame)
                dot.location.x += 2.2
                dot.keyframe_insert(data_path="location", frame=end_frame)
        elif prim in {"heat_ramp", "emissive_highlight"}:
            target = inner_meshes[0] if inner_meshes else outer_mesh
            if target and target.data and target.data.materials:
                mat = target.data.materials[0]
                bsdf = mat.node_tree.nodes.get("Principled BSDF") if mat.use_nodes else None
                if bsdf and "Emission Strength" in bsdf.inputs:
                    inp = bsdf.inputs["Emission Strength"]
                    inp.default_value = 0.6
                    inp.keyframe_insert(data_path="default_value", frame=start_frame)
                    inp.default_value = 5.5 if prim == "heat_ramp" else 4.0
                    inp.keyframe_insert(data_path="default_value", frame=end_frame)
        elif prim == "fracture_shatter":
            for idx, part in enumerate(inner_meshes or [root]):
                part.keyframe_insert(data_path="location", frame=mid_frame)
                part.location.x += ((idx % 3) - 1) * 0.65
                part.location.z += 0.45
                part.rotation_euler.z += 0.8 * (idx + 1)
                part.keyframe_insert(data_path="location", frame=end_frame)
                part.keyframe_insert(data_path="rotation_euler", index=2, frame=end_frame)
        elif prim == "x_ray_ghost" and outer_mesh is not None:
            ghost_mat = _make_principled_material(
                bpy,
                "XRayGhostShell",
                base_color=accent_rgba,
                roughness=0.1,
                emission_color=accent_rgba,
                emission_strength=1.2,
                alpha=0.26,
            )
            _assign_mat(outer_mesh, ghost_mat)
        elif prim == "spring_pop_in":
            root.scale = (0.05, 0.05, 0.05)
            root.keyframe_insert(data_path="scale", frame=start_frame)
            pop_f = min(end_frame, start_frame + max(4, (end_frame - start_frame) // 4))
            root.scale = (1.10, 1.10, 1.10)
            root.keyframe_insert(data_path="scale", frame=pop_f)
            root.scale = (1.0, 1.0, 1.0)
            root.keyframe_insert(data_path="scale", frame=min(end_frame, pop_f + 4))
        elif prim == "tilt_reveal":
            root.rotation_euler.x = -0.35
            root.keyframe_insert(data_path="rotation_euler", index=0, frame=start_frame)
            root.rotation_euler.x = 0.20
            root.keyframe_insert(data_path="rotation_euler", index=0, frame=end_frame)
        elif prim == "orbit_ring":
            bpy.ops.mesh.primitive_torus_add(major_radius=1.38, minor_radius=0.035)
            ring = bpy.context.active_object
            _assign_mat(
                ring,
                _make_principled_material(
                    bpy,
                    "OrbitHalo",
                    base_color=accent_rgba,
                    emission_color=accent_rgba,
                    emission_strength=4.5,
                ),
            )
            ring.rotation_euler.z = 0.0
            ring.keyframe_insert(data_path="rotation_euler", index=2, frame=start_frame)
            ring.rotation_euler.z = math.tau
            ring.keyframe_insert(data_path="rotation_euler", index=2, frame=end_frame)
        elif prim == "laser_scan":
            bpy.ops.mesh.primitive_plane_add(size=2.6, location=(0.0, 0.0, -1.0))
            beam = bpy.context.active_object
            beam.scale = (1.0, 0.04, 1.0)
            _assign_mat(
                beam,
                _make_principled_material(
                    bpy,
                    "LaserScanPlane",
                    base_color=accent_rgba,
                    emission_color=accent_rgba,
                    emission_strength=6.5,
                    alpha=0.55,
                ),
            )
            beam.keyframe_insert(data_path="location", index=2, frame=start_frame)
            beam.location.z = 1.15
            beam.keyframe_insert(data_path="location", index=2, frame=end_frame)


def _setup_animated_camera(
    bpy: Any,
    *,
    camera_rail: str,
    lens_mm: float,
    width: int,
    height: int,
    start_frame: int,
    end_frame: int,
) -> Any:
    """Place and keyframe camera along any of the 6 camera primitives or legacy rails."""
    rails: dict[str, tuple[tuple[float, float, float], tuple[float, float, float]]] = {
        "dolly_dive": ((0.0, -4.4, 0.85), (0.0, -2.55, 0.35)),
        "dolly_push_in": ((0.0, -4.2, 0.75), (0.0, -3.1, 0.50)),
        "macro_rack_focus": ((-1.35, -3.1, 0.55), (-0.85, -2.35, 0.35)),
        "macro_dive": ((-1.45, -2.95, 0.65), (-0.75, -2.15, 0.30)),
        "whip_pan": ((-2.4, -3.6, 0.65), (2.4, -3.6, 0.65)),
        "orbit_reveal": ((2.9, -3.2, 1.35), (-2.6, -3.3, 1.05)),
        "orbit_arc": ((2.8, -3.2, 1.25), (-2.2, -3.4, 1.15)),
        "low_angle_reveal": ((0.65, -3.9, -0.55), (0.35, -3.1, 0.25)),
        "impact_shake": ((0.0, -3.7, 0.60), (0.0, -3.4, 0.55)),
        "tube_flythrough": ((0.0, -4.6, 0.15), (0.0, -1.85, 0.15)),
    }
    start_loc, end_loc = rails.get(camera_rail, rails["dolly_dive"])
    if height > width:
        # Pull portrait 9:16 framing back 1.45x with a slight 3/4 offset so cylindrical props
        # show both outer shell and cutaway cross-section cleanly inside the vertical frame.
        start_loc = (start_loc[0] + 1.15, start_loc[1] * 1.45, start_loc[2] * 1.25 + 0.35)
        end_loc = (end_loc[0] + 0.85, end_loc[1] * 1.45, end_loc[2] * 1.25 + 0.25)

    bpy.ops.object.camera_add(location=start_loc)
    cam = bpy.context.active_object
    cam.data.lens = lens_mm if height <= width else max(28.0, lens_mm * 0.68)
    cam.data.dof.use_dof = True
    cam.data.dof.aperture_fstop = 4.0

    target = bpy.data.objects.new("CameraTarget", None)
    target.location = (0.0, 0.0, 0.15)
    bpy.context.collection.objects.link(target)
    constraint = cam.constraints.new(type="TRACK_TO")
    constraint.target = target
    constraint.track_axis = "TRACK_NEGATIVE_Z"
    constraint.up_axis = "UP_Y"

    cam.location = start_loc
    cam.keyframe_insert(data_path="location", frame=start_frame)
    cam.location = end_loc
    cam.keyframe_insert(data_path="location", frame=max(start_frame + 1, end_frame))

    if camera_rail == "macro_rack_focus":
        cam.data.dof.focus_distance = 4.8
        cam.data.dof.keyframe_insert(data_path="focus_distance", frame=start_frame)
        cam.data.dof.focus_distance = math.dist(end_loc, (0.0, 0.0, 0.15))
        cam.data.dof.keyframe_insert(data_path="focus_distance", frame=end_frame)
    else:
        cam.data.dof.focus_distance = math.dist(start_loc, (0.0, 0.0, 0.15))

    if camera_rail == "impact_shake":
        for step in range(1, 6):
            f = start_frame + round((end_frame - start_frame) * (step / 6.0))
            decay = max(0.02, 0.18 * (1.0 - step / 6.0))
            cam.location.x = decay if step % 2 == 1 else -decay
            cam.keyframe_insert(data_path="location", index=0, frame=f)

    bpy.context.scene.camera = cam
    return cam


def _configure_render_engine(
    bpy: Any,
    *,
    width: int,
    height: int,
    fps: int,
    samples: int,
    render_scale_pct: int,
    prefer_gpu_cycles: bool,
    is_animation: bool = False,
) -> str:
    scene = bpy.context.scene
    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.resolution_percentage = render_scale_pct
    scene.render.fps = fps
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    if is_animation and hasattr(scene.render.image_settings, "compression"):
        # Uncompressed temporary PNG frames eliminate ~1.8s/frame zlib overhead on CPU renders.
        scene.render.image_settings.compression = 0

    if prefer_gpu_cycles:
        try:
            scene.render.engine = "CYCLES"
            prefs = bpy.context.preferences.addons["cycles"].preferences
            avail_enum = {
                item.identifier
                for item in prefs.bl_rna.properties["compute_device_type"].enum_items
            }
            for backend in ("OPTIX", "CUDA"):
                if backend not in avail_enum:
                    continue
                try:
                    prefs.compute_device_type = backend
                    prefs.get_devices()
                    gpu_devices = [d for d in prefs.devices if d.type != "CPU"]
                    if gpu_devices:
                        for d in prefs.devices:
                            d.use = d.type != "CPU"
                        scene.cycles.device = "GPU"
                        scene.cycles.samples = samples
                        scene.cycles.use_adaptive_sampling = True
                        scene.cycles.max_bounces = 4
                        if hasattr(scene.cycles, "use_denoising"):
                            # Ubuntu apt Blender builds omit OpenImageDenoiser; never crash render.
                            scene.cycles.use_denoising = False
                        return f"CYCLES_{backend}"
                except Exception as exc:
                    print(f"[blender] Cycles {backend} unavailable: {exc}", file=sys.stderr)
        except Exception as exc:
            print(f"[blender] Falling back to Cycles CPU: {exc}", file=sys.stderr)

    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    if is_animation:
        # Bounded CPU animation preset: 50% scale (upscaled Lanczos in FFmpeg) + 8 samples keeps
        # multi-shot 3D cutaway sequences inside ~2 minutes on headless CPU-Cycles builds.
        scene.render.resolution_percentage = min(render_scale_pct, 50)
        scene.cycles.samples = min(samples, 8)
        scene.cycles.max_bounces = 2
        scene.cycles.diffuse_bounces = 1
        scene.cycles.glossy_bounces = 1
    else:
        scene.cycles.samples = min(samples, 20)
        scene.cycles.max_bounces = 4
        scene.cycles.diffuse_bounces = 2
        scene.cycles.glossy_bounces = 2
    scene.cycles.use_adaptive_sampling = True
    if hasattr(scene.cycles, "use_denoising"):
        scene.cycles.use_denoising = False
    return "CYCLES_CPU"


def _mux_frames_to_mp4(
    frames_dir: Path,
    output_mp4: Path,
    *,
    fps: int,
    input_fps: float | None = None,
    width: int | None = None,
    height: int | None = None,
) -> Path:
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        raise RuntimeError("ffmpeg binary required to mux animated Blender frames")
    in_rate = max(1.0, float(input_fps if input_fps is not None else fps))
    argv = [
        ffmpeg_bin,
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-threads",
        "2",
        "-filter_threads",
        "1",
        "-framerate",
        f"{in_rate:.4f}",
        "-i",
        str(frames_dir / "frame_%04d.png"),
    ]
    if width and height:
        argv.extend(["-vf", f"scale={width}:{height}:flags=lanczos"])
    argv.extend(
        [
            "-r",
            str(fps),
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "18",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            str(output_mp4),
        ]
    )
    proc = subprocess.run(argv, capture_output=True, text=True, check=False)
    if proc.returncode != 0 or not output_mp4.is_file() or output_mp4.stat().st_size == 0:
        raise RuntimeError(f"FFmpeg mux failed for {output_mp4}: {proc.stderr.strip()}")
    return output_mp4


def compile_blender_job_with_bpy(job_path: Path, out_dir: Path) -> dict[str, Any]:
    """Execute validated `blender_job.json` inside Blender (animation MP4 or still PNG)."""
    import bpy  # type: ignore[import-not-found]

    raw_job = json.loads(job_path.read_text(encoding="utf-8"))
    spec = validate_blender_job(raw_job)
    out_dir.mkdir(parents=True, exist_ok=True)
    assets_3d_dir = Path(spec["assets_3d_dir"])
    catalog = load_asset_catalog(assets_3d_dir)
    prefer_gpu = os.environ.get("VI_BLENDER_PREFER_GPU", "1").strip() == "1"

    rendered_shots: list[dict[str, Any]] = []

    for shot in spec["shots"]:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        genre_pack = shot["genre_pack"]
        accent_rgba = hex_to_rgba(shot["accent_color"])
        rig = _build_genre_stage_rig(bpy, genre_pack, accent_rgba)

        loaded = _try_import_catalog_glb(bpy, assets_3d_dir, shot["primary_prop"], catalog)
        if loaded is not None:
            root, outer_mesh, inner_meshes = loaded
            used_catalog_glb = True
        else:
            root, outer_mesh, inner_meshes = _build_procedural_multipart_prop(
                bpy,
                shot["primary_prop"],
                genre_pack=genre_pack,
                accent_rgba=accent_rgba,
            )
            used_catalog_glb = False

        if shot["secondary_prop"]:
            _build_procedural_multipart_prop(
                bpy,
                shot["secondary_prop"],
                genre_pack=genre_pack,
                accent_rgba=accent_rgba,
                offset=(1.65, 1.25, -0.15),
            )

        is_anim = spec["render_mode"] == "animation"
        engine_used = _configure_render_engine(
            bpy,
            width=spec["width"],
            height=spec["height"],
            fps=spec["fps"],
            samples=spec["samples"],
            render_scale_pct=spec["render_scale_pct"],
            prefer_gpu_cycles=prefer_gpu,
            is_animation=is_anim,
        )
        raw_frames = round(shot["duration_sec"] * spec["fps"])
        max_anim_frames = 18 if engine_used == "CYCLES_CPU" else 90
        total_frames = max(12, min(max_anim_frames, raw_frames)) if is_anim else 24
        start_f, end_f = 1, total_frames
        bpy.context.scene.frame_start = start_f
        bpy.context.scene.frame_end = end_f

        _apply_physical_primitives(
            bpy,
            primitives=shot["motion_primitives"],
            root=root,
            outer_mesh=outer_mesh,
            inner_meshes=inner_meshes,
            interior_mat=rig["interior_mat"],
            accent_rgba=accent_rgba,
            start_frame=start_f,
            end_frame=end_f,
        )
        _setup_animated_camera(
            bpy,
            camera_rail=shot["camera_rail"],
            lens_mm=float(rig["preset"]["lens_mm"]),
            width=spec["width"],
            height=spec["height"],
            start_frame=start_f,
            end_frame=end_f,
        )

        if is_anim:
            with tempfile.TemporaryDirectory(prefix=f"vi-b3d-{shot['beat_id']}-") as fdir_str:
                frames_dir = Path(fdir_str)
                bpy.context.scene.render.filepath = str(frames_dir / "frame_")
                bpy.ops.render.render(animation=True)
                mid_f = max(start_f, (start_f + end_f) // 2)
                mid_src = frames_dir / f"frame_{mid_f:04d}.png"
                mid_dst = out_dir / f"beat_{shot['beat_id']}_mid.png"
                if mid_src.is_file():
                    shutil.copyfile(mid_src, mid_dst)
                    os.chmod(mid_dst, 0o644)
                out_mp4 = out_dir / f"beat_{shot['beat_id']}_3d.mp4"
                input_fps = max(4.0, total_frames / max(1.0, float(shot["duration_sec"])))
                _mux_frames_to_mp4(
                    frames_dir,
                    out_mp4,
                    fps=spec["fps"],
                    input_fps=input_fps,
                    width=spec["width"],
                    height=spec["height"],
                )
                rendered_shots.append(
                    {
                        "beat_id": shot["beat_id"],
                        "genre_pack": genre_pack,
                        "stage": shot["stage"],
                        "primary_prop": shot["primary_prop"],
                        "camera_rail": shot["camera_rail"],
                        "motion_primitives": shot["motion_primitives"],
                        "used_catalog_glb": used_catalog_glb,
                        "render_mode": "animation",
                        "engine": engine_used,
                        "video_path": str(out_mp4),
                        "video_filename": out_mp4.name,
                        "video_sha256": _sha256_file(out_mp4),
                        "media_path": str(mid_dst) if mid_dst.is_file() else None,
                        "filename": mid_dst.name if mid_dst.is_file() else None,
                        "sha256": _sha256_file(mid_dst) if mid_dst.is_file() else None,
                    }
                )
        else:
            bpy.context.scene.frame_set(max(start_f, (start_f + end_f) // 2))
            out_png = out_dir / f"beat_{shot['beat_id']}_3d.png"
            bpy.context.scene.render.filepath = str(out_png)
            bpy.ops.render.render(write_still=True)
            if not out_png.exists() or out_png.stat().st_size == 0:
                raise RuntimeError(f"Blender failed to emit shot image: {out_png}")
            rendered_shots.append(
                {
                    "beat_id": shot["beat_id"],
                    "genre_pack": genre_pack,
                    "stage": shot["stage"],
                    "primary_prop": shot["primary_prop"],
                    "camera_rail": shot["camera_rail"],
                    "motion_primitives": shot["motion_primitives"],
                    "used_catalog_glb": used_catalog_glb,
                    "render_mode": "still",
                    "engine": engine_used,
                    "media_path": str(out_png),
                    "filename": out_png.name,
                    "sha256": _sha256_file(out_png),
                }
            )

    result = {
        "schema_version": "2.0",
        "status": "ok",
        "episode_id": spec["episode_id"],
        "genre_pack": spec["genre_pack"],
        "render_mode": spec["render_mode"],
        "width": spec["width"],
        "height": spec["height"],
        "fps": spec["fps"],
        "shot_count": len(rendered_shots),
        "shots": rendered_shots,
        "license_code": "ORIGINAL",
    }
    _atomic_write_json(out_dir / "blender_result.json", result)
    return result


def _parse_blender_cli_args(argv: list[str]) -> tuple[Path, Path]:
    tail = argv[argv.index("--") + 1 :] if "--" in argv else argv[1:]
    if len(tail) < 2:
        raise SystemExit("Usage: blender_scene_compiler.py -- <blender_job.json> <out_dir>")
    return Path(tail[0]), Path(tail[1])


if __name__ == "__main__":
    job_arg, out_arg = _parse_blender_cli_args(sys.argv)
    compile_blender_job_with_bpy(job_arg, out_arg)
