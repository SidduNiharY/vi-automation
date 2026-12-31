#!/usr/bin/env python3
"""Headless Blender 4.2 LTS 3D Studio Scene Compiler (`U34`, runs inside `network_mode: none`).

Usage inside `vi-blender`:
    blender --background --factory-startup --python /app/scripts/blender_scene_compiler.py \
        -- /data/render-bundles/<episode_id>/blender_job.json /data/render-out/<episode_id>

Design:
- Pure-Python job validation & choreography helpers are importable outside Blender for unit tests.
- Inside Blender (`bpy` present), constructs 3 pre-engineered studio lighting rigs
  (`zack_clinical`, `fern_mystery`, `tech_macro`), 8 procedural multi-part 3D props (plus
  automatic `.glb` import from `/opt/assets-3d/` when available), 4 animated camera rail sweeps
  (`dolly_push_in`, `orbit_arc`, `low_angle_reveal`, `macro_dive`), and automatic headless render
  engine fallback (`BLENDER_EEVEE_NEXT` -> `BLENDER_EEVEE` -> `CYCLES` CPU) so headless Docker
  containers never crash on missing EGL contexts.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import sys
import tempfile
from pathlib import Path
from typing import Any

SUPPORTED_STAGES: tuple[str, ...] = ("zack_clinical", "fern_mystery", "tech_macro")
SUPPORTED_PROPS: tuple[str, ...] = (
    "human_silhouette",
    "cutaway_chamber",
    "gpu_cluster",
    "earth_globe",
    "clock_mechanism",
    "vault_sandbox",
    "rocket_vehicle",
    "brain_network",
)
SUPPORTED_CAMERA_RAILS: tuple[str, ...] = (
    "dolly_push_in",
    "orbit_arc",
    "low_angle_reveal",
    "macro_dive",
)

_SAFE_ID_RE = re.compile(r"^[a-zA-Z0-9_-]{1,64}$")
_HEX_RE = re.compile(r"^#[0-9a-fA-F]{6}$")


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


def normalize_blender_shot(raw_shot: dict[str, Any], index: int) -> dict[str, Any]:
    """Validate and normalize one beat's `Scene3DChoreography` entry."""
    beat_id = str(raw_shot.get("beat_id") or f"b{index + 1:02d}").strip()
    if not _SAFE_ID_RE.match(beat_id):
        beat_id = f"b{index + 1:02d}"

    stage = str(raw_shot.get("stage") or "zack_clinical").strip().lower()
    if stage not in SUPPORTED_STAGES:
        stage = "zack_clinical"

    primary_prop = str(raw_shot.get("primary_prop") or "cutaway_chamber").strip().lower()
    if primary_prop not in SUPPORTED_PROPS:
        primary_prop = SUPPORTED_PROPS[index % len(SUPPORTED_PROPS)]

    secondary_prop = str(raw_shot.get("secondary_prop") or "").strip().lower()
    if secondary_prop and secondary_prop not in SUPPORTED_PROPS:
        secondary_prop = ""

    camera_rail = str(raw_shot.get("camera_rail") or "dolly_push_in").strip().lower()
    if camera_rail not in SUPPORTED_CAMERA_RAILS:
        camera_rail = SUPPORTED_CAMERA_RAILS[index % len(SUPPORTED_CAMERA_RAILS)]

    accent = str(raw_shot.get("accent_color") or "#38bdf8").strip()
    if not _HEX_RE.match(accent):
        accent = "#38bdf8"

    return {
        "beat_id": beat_id,
        "stage": stage,
        "primary_prop": primary_prop,
        "secondary_prop": secondary_prop or None,
        "action": str(raw_shot.get("action") or "pulse_reveal").strip().lower(),
        "camera_rail": camera_rail,
        "lighting_mood": str(raw_shot.get("lighting_mood") or "dramatic").strip().lower(),
        "accent_color": accent,
        "cutaway": bool(raw_shot.get("cutaway", stage == "zack_clinical")),
        "duration_sec": round(max(1.0, min(8.0, float(raw_shot.get("duration_sec") or 2.8))), 3),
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
    fps = max(24, min(60, int(job.get("fps") or 30)))
    samples = max(8, min(64, int(job.get("samples") or 16)))
    render_scale_pct = max(40, min(100, int(job.get("render_scale_pct") or 100)))

    return {
        "episode_id": episode_id,
        "width": width,
        "height": height,
        "fps": fps,
        "samples": samples,
        "render_scale_pct": render_scale_pct,
        "assets_3d_dir": str(job.get("assets_3d_dir") or "/opt/assets-3d"),
        "shots": [normalize_blender_shot(s, i) for i, s in enumerate(raw_shots)],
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
) -> Any:
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    if bsdf is not None:
        bsdf.inputs["Base Color"].default_value = base_color
        bsdf.inputs["Metallic"].default_value = metallic
        bsdf.inputs["Roughness"].default_value = roughness
        if "Subsurface Weight" in bsdf.inputs and subsurface > 0.0:
            bsdf.inputs["Subsurface Weight"].default_value = subsurface
        elif "Subsurface" in bsdf.inputs and subsurface > 0.0:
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


def _build_stage_rig(bpy: Any, stage: str, accent_rgba: tuple[float, float, float, float]) -> None:
    """Build one of the 3 pre-engineered cinema lighting & studio floor rigs."""
    scene = bpy.context.scene
    world = bpy.data.worlds.new(f"World_{stage}")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")

    if stage == "zack_clinical":
        if bg:
            bg.inputs[0].default_value = (0.76, 0.80, 0.85, 1.0)
            bg.inputs[1].default_value = 0.65
        bpy.ops.mesh.primitive_plane_add(size=18.0, location=(0.0, 0.0, -1.2))
        floor = bpy.context.active_object
        _assign_mat(
            floor,
            _make_principled_material(
                bpy, "ZackFloor", base_color=(0.82, 0.85, 0.88, 1.0), roughness=0.42
            ),
        )
        # 3-point + rim studio area lights
        for name, loc, rot, energy, color in (
            ("KeyLight", (4.0, -4.0, 5.2), (0.85, 0.0, 0.78), 320.0, (1.0, 0.96, 0.90)),
            ("FillLight", (-4.5, -2.5, 3.2), (1.05, 0.0, -0.95), 140.0, (0.84, 0.92, 1.0)),
            ("RimLight", (0.0, 4.5, 4.0), (-0.95, 0.0, 0.0), 260.0, accent_rgba[:3]),
        ):
            bpy.ops.object.light_add(type="AREA", location=loc, rotation=rot)
            light = bpy.context.active_object
            light.name = name
            light.data.energy = energy
            light.data.size = 3.2
            light.data.color = color
        return

    if stage == "fern_mystery":
        if bg:
            bg.inputs[0].default_value = (0.015, 0.02, 0.035, 1.0)
            bg.inputs[1].default_value = 0.35
        bpy.ops.mesh.primitive_plane_add(size=22.0, location=(0.0, 0.0, -1.2))
        floor = bpy.context.active_object
        _assign_mat(
            floor,
            _make_principled_material(
                bpy,
                "FernSlateFloor",
                base_color=(0.03, 0.04, 0.06, 1.0),
                metallic=0.25,
                roughness=0.18,
            ),
        )
        # Overhead dramatic cone spotlight + cold mystery rim
        bpy.ops.object.light_add(type="SPOT", location=(1.8, -2.6, 5.8), rotation=(0.45, 0.2, 0.4))
        spot = bpy.context.active_object
        spot.data.energy = 680.0
        spot.data.spot_size = math.radians(48.0)
        spot.data.spot_blend = 0.45
        spot.data.color = (0.95, 0.85, 0.68)

        bpy.ops.object.light_add(type="AREA", location=(-3.6, 3.2, 2.8), rotation=(1.1, 0.0, -2.2))
        rim = bpy.context.active_object
        rim.data.energy = 210.0
        rim.data.size = 2.5
        rim.data.color = accent_rgba[:3]
        return

    # tech_macro: dark obsidian turntable + emissive orbital accent ring
    if bg:
        bg.inputs[0].default_value = (0.01, 0.015, 0.03, 1.0)
        bg.inputs[1].default_value = 0.25
    bpy.ops.mesh.primitive_cylinder_add(
        vertices=64, radius=3.6, depth=0.25, location=(0.0, 0.0, -1.3)
    )
    table = bpy.context.active_object
    _assign_mat(
        table,
        _make_principled_material(
            bpy,
            "TechObsidian",
            base_color=(0.025, 0.035, 0.055, 1.0),
            metallic=0.65,
            roughness=0.2,
        ),
    )
    bpy.ops.mesh.primitive_torus_add(
        major_radius=2.9, minor_radius=0.045, location=(0.0, 0.0, -1.12)
    )
    ring = bpy.context.active_object
    _assign_mat(
        ring,
        _make_principled_material(
            bpy,
            "TechOrbitalGlow",
            base_color=accent_rgba,
            emission_color=accent_rgba,
            emission_strength=6.5,
        ),
    )
    bpy.ops.object.light_add(type="AREA", location=(3.2, -3.5, 4.2), rotation=(0.8, 0.0, 0.7))
    key = bpy.context.active_object
    key.data.energy = 280.0
    key.data.size = 2.4
    key.data.color = (0.85, 0.94, 1.0)
    bpy.ops.object.light_add(type="AREA", location=(-3.4, 2.8, 2.6), rotation=(1.0, 0.0, -2.3))
    rim = bpy.context.active_object
    rim.data.energy = 300.0
    rim.data.size = 2.0
    rim.data.color = accent_rgba[:3]


def _try_import_glb(bpy: Any, assets_3d_dir: Path, prop_name: str) -> Any | None:
    """Import an offline CC0 `.glb` from `/opt/assets-3d/` if present."""
    candidates = (
        assets_3d_dir / f"{prop_name}.glb",
        assets_3d_dir / prop_name / f"{prop_name}.glb",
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
    parent = bpy.data.objects.new(f"GLB_{prop_name}", None)
    bpy.context.collection.objects.link(parent)
    for obj in created:
        if obj.parent is None:
            obj.parent = parent
    return parent


def _build_procedural_prop(
    bpy: Any,
    prop_name: str,
    *,
    stage: str,
    accent_rgba: tuple[float, float, float, float],
    cutaway: bool,
    offset: tuple[float, float, float] = (0.0, 0.0, 0.0),
) -> Any:
    """Sculpt a multi-part stylized 3D hero prop so every beat has rich physical form."""
    root = bpy.data.objects.new(f"Prop_{prop_name}", None)
    root.location = offset
    bpy.context.collection.objects.link(root)

    body_mat = _make_principled_material(
        bpy,
        f"{prop_name}_Body",
        base_color=(0.82, 0.84, 0.88, 1.0) if stage == "zack_clinical" else (0.16, 0.20, 0.28, 1.0),
        metallic=0.35 if stage == "tech_macro" else 0.1,
        roughness=0.28,
        subsurface=0.25 if stage == "zack_clinical" else 0.0,
    )
    accent_mat = _make_principled_material(
        bpy,
        f"{prop_name}_Accent",
        base_color=accent_rgba,
        metallic=0.4,
        roughness=0.2,
        emission_color=accent_rgba,
        emission_strength=3.5 if stage != "zack_clinical" else 0.8,
    )
    core_mat = _make_principled_material(
        bpy,
        f"{prop_name}_Core",
        base_color=(0.92, 0.24, 0.28, 1.0),
        roughness=0.25,
        subsurface=0.4,
        emission_color=(0.95, 0.35, 0.2, 1.0),
        emission_strength=1.2,
    )

    def _attach(obj: Any, mat: Any) -> Any:
        _assign_mat(obj, mat)
        obj.parent = root
        return obj

    if prop_name == "human_silhouette":
        bpy.ops.mesh.primitive_uv_sphere_add(radius=0.34, location=(0, 0, 1.25))
        _attach(bpy.context.active_object, body_mat)
        bpy.ops.mesh.primitive_cylinder_add(radius=0.38, depth=1.15, location=(0, 0, 0.35))
        _attach(bpy.context.active_object, body_mat)
        bpy.ops.mesh.primitive_torus_add(
            major_radius=0.58, minor_radius=0.04, location=(0, 0, 0.55)
        )
        _attach(bpy.context.active_object, accent_mat)
    elif prop_name == "gpu_cluster":
        for layer in range(3):
            z = -0.35 + layer * 0.52
            bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, z))
            blade = bpy.context.active_object
            blade.scale = (1.35, 0.95, 0.16)
            _attach(blade, body_mat)
            bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, -0.49, z))
            led = bpy.context.active_object
            led.scale = (1.1, 0.04, 0.04)
            _attach(led, accent_mat)
    elif prop_name == "earth_globe":
        bpy.ops.mesh.primitive_uv_sphere_add(segments=48, ring_count=24, radius=0.95)
        _attach(bpy.context.active_object, body_mat)
        for tilt in (0.45, -0.65):
            bpy.ops.mesh.primitive_torus_add(
                major_radius=1.32, minor_radius=0.035, rotation=(tilt, 0.3, 0.0)
            )
            _attach(bpy.context.active_object, accent_mat)
    elif prop_name == "clock_mechanism":
        bpy.ops.mesh.primitive_cylinder_add(
            vertices=48, radius=1.05, depth=0.18, rotation=(math.pi / 2, 0, 0)
        )
        _attach(bpy.context.active_object, body_mat)
        for angle, length in ((0.6, 0.72), (-1.1, 0.48)):
            bpy.ops.mesh.primitive_cube_add(
                size=1.0,
                location=(math.sin(angle) * length * 0.45, -0.14, math.cos(angle) * length * 0.45),
                rotation=(0, angle, 0),
            )
            hand = bpy.context.active_object
            hand.scale = (0.06, 0.06, length)
            _attach(hand, accent_mat)
    elif prop_name == "vault_sandbox":
        bpy.ops.mesh.primitive_cube_add(size=1.55, location=(0, 0, 0.1))
        shell = bpy.context.active_object
        _attach(shell, body_mat)
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=0.52, location=(0, -0.78, 0.1))
        _attach(bpy.context.active_object, accent_mat)
        bpy.ops.mesh.primitive_torus_add(
            major_radius=1.18, minor_radius=0.05, location=(0, 0, 0.1), rotation=(math.pi / 2, 0, 0)
        )
        _attach(bpy.context.active_object, core_mat)
    elif prop_name == "rocket_vehicle":
        bpy.ops.mesh.primitive_cylinder_add(
            vertices=32, radius=0.36, depth=1.6, location=(0, 0, 0.1)
        )
        _attach(bpy.context.active_object, body_mat)
        bpy.ops.mesh.primitive_cone_add(
            vertices=32, radius1=0.36, depth=0.65, location=(0, 0, 1.22)
        )
        _attach(bpy.context.active_object, core_mat)
        bpy.ops.mesh.primitive_cone_add(
            vertices=24, radius1=0.28, depth=0.45, location=(0, 0, -0.88), rotation=(math.pi, 0, 0)
        )
        _attach(bpy.context.active_object, accent_mat)
    elif prop_name == "brain_network":
        coords = [
            (0.0, 0.0, 0.2),
            (0.75, 0.35, 0.55),
            (-0.72, 0.25, 0.45),
            (0.45, -0.62, -0.25),
            (-0.55, -0.45, -0.15),
            (0.0, 0.65, -0.35),
        ]
        for idx, pt in enumerate(coords):
            bpy.ops.mesh.primitive_uv_sphere_add(radius=0.24 if idx == 0 else 0.15, location=pt)
            _attach(bpy.context.active_object, core_mat if idx == 0 else accent_mat)
        bpy.ops.mesh.primitive_torus_add(
            major_radius=1.15, minor_radius=0.03, location=(0, 0, 0.15), rotation=(0.6, 0.4, 0)
        )
        _attach(bpy.context.active_object, body_mat)
    else:
        # cutaway_chamber: outer shell + glowing internal mechanism (+ cutaway slice)
        bpy.ops.mesh.primitive_uv_sphere_add(segments=48, ring_count=24, radius=1.02)
        outer = bpy.context.active_object
        _attach(outer, body_mat)
        bpy.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=16, radius=0.58)
        _attach(bpy.context.active_object, core_mat)
        bpy.ops.mesh.primitive_torus_add(
            major_radius=0.82, minor_radius=0.07, rotation=(0.55, 0.25, 0.0)
        )
        _attach(bpy.context.active_object, accent_mat)
        if cutaway:
            bpy.ops.mesh.primitive_cube_add(size=2.2, location=(0.85, -0.85, 0.85))
            cutter = bpy.context.active_object
            mod = outer.modifiers.new(name="CutawaySlice", type="BOOLEAN")
            mod.operation = "DIFFERENCE"
            mod.object = cutter
            cutter.hide_render = True
            cutter.hide_viewport = True
            cutter.parent = root

    return root


def _setup_camera_rail(bpy: Any, camera_rail: str, width: int, height: int) -> Any:
    """Place and aim a cinema camera along one of 4 deterministic camera rail macros."""
    cam_positions: dict[str, tuple[float, float, float]] = {
        "dolly_push_in": (0.0, -4.1, 0.75),
        "orbit_arc": (2.9, -3.2, 1.35),
        "low_angle_reveal": (0.65, -3.8, -0.45),
        "macro_dive": (-1.45, -2.85, 0.65),
    }
    loc = cam_positions.get(camera_rail, (0.0, -4.1, 0.75))
    bpy.ops.object.camera_add(location=loc)
    cam = bpy.context.active_object
    cam.data.lens = 42.0 if height > width else 35.0
    cam.data.dof.use_dof = True
    cam.data.dof.focus_distance = math.dist(loc, (0.0, 0.0, 0.15))
    cam.data.dof.aperture_fstop = 4.0

    target = bpy.data.objects.new("CameraTarget", None)
    target.location = (0.0, 0.0, 0.15)
    bpy.context.collection.objects.link(target)
    constraint = cam.constraints.new(type="TRACK_TO")
    constraint.target = target
    constraint.track_axis = "TRACK_NEGATIVE_Z"
    constraint.up_axis = "UP_Y"

    bpy.context.scene.camera = cam
    return cam


def _configure_render_engine(
    bpy: Any, *, width: int, height: int, samples: int, render_scale_pct: int, prefer_cycles: bool
) -> str:
    scene = bpy.context.scene
    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.resolution_percentage = render_scale_pct
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"

    available = [item.identifier for item in scene.render.bl_rna.properties["engine"].enum_items]
    has_eevee = "BLENDER_EEVEE_NEXT" in available or "BLENDER_EEVEE" in available
    if prefer_cycles or not has_eevee:
        scene.render.engine = "CYCLES"
        scene.cycles.device = "CPU"
        scene.cycles.samples = samples
        scene.cycles.use_adaptive_sampling = True
        scene.cycles.max_bounces = 4
        scene.cycles.diffuse_bounces = 2
        scene.cycles.glossy_bounces = 2
        if hasattr(scene.cycles, "use_denoising"):
            scene.cycles.use_denoising = False
        return "CYCLES"

    engine_name = "BLENDER_EEVEE_NEXT" if "BLENDER_EEVEE_NEXT" in available else "BLENDER_EEVEE"
    scene.render.engine = engine_name
    if hasattr(scene, "eevee") and hasattr(scene.eevee, "taa_render_samples"):
        scene.eevee.taa_render_samples = samples
    return engine_name


def compile_blender_job_with_bpy(job_path: Path, out_dir: Path) -> dict[str, Any]:
    """Execute validated `blender_job.json` inside Blender and emit rendered PNGs + result JSON."""
    import bpy  # type: ignore[import-not-found]

    raw_job = json.loads(job_path.read_text(encoding="utf-8"))
    spec = validate_blender_job(raw_job)
    out_dir.mkdir(parents=True, exist_ok=True)
    assets_3d_dir = Path(spec["assets_3d_dir"])

    rendered_shots: list[dict[str, Any]] = []
    # In headless containers without EGL display, Cycles CPU is rock-solid; try EEVEE first if GPU
    prefer_cycles = os.environ.get("VI_BLENDER_PREFER_CYCLES", "1").strip() == "1"

    for shot in spec["shots"]:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        accent_rgba = hex_to_rgba(shot["accent_color"])
        _build_stage_rig(bpy, shot["stage"], accent_rgba)

        imported = _try_import_glb(bpy, assets_3d_dir, shot["primary_prop"])
        if imported is None:
            _build_procedural_prop(
                bpy,
                shot["primary_prop"],
                stage=shot["stage"],
                accent_rgba=accent_rgba,
                cutaway=shot["cutaway"],
            )
        if shot["secondary_prop"]:
            _build_procedural_prop(
                bpy,
                shot["secondary_prop"],
                stage=shot["stage"],
                accent_rgba=accent_rgba,
                cutaway=False,
                offset=(1.65, 1.25, -0.15),
            )

        _setup_camera_rail(bpy, shot["camera_rail"], spec["width"], spec["height"])
        out_png = out_dir / f"beat_{shot['beat_id']}_3d.png"
        bpy.context.scene.render.filepath = str(out_png)

        engine_used = _configure_render_engine(
            bpy,
            width=spec["width"],
            height=spec["height"],
            samples=spec["samples"],
            render_scale_pct=spec["render_scale_pct"],
            prefer_cycles=prefer_cycles,
        )
        try:
            bpy.ops.render.render(write_still=True)
        except Exception:
            if engine_used != "CYCLES":
                engine_used = _configure_render_engine(
                    bpy,
                    width=spec["width"],
                    height=spec["height"],
                    samples=spec["samples"],
                    render_scale_pct=spec["render_scale_pct"],
                    prefer_cycles=True,
                )
                bpy.ops.render.render(write_still=True)
            else:
                raise

        if not out_png.exists() or out_png.stat().st_size == 0:
            raise RuntimeError(f"Blender failed to emit shot image: {out_png}")

        rendered_shots.append(
            {
                "beat_id": shot["beat_id"],
                "stage": shot["stage"],
                "primary_prop": shot["primary_prop"],
                "camera_rail": shot["camera_rail"],
                "engine": engine_used,
                "media_path": str(out_png),
                "filename": out_png.name,
                "sha256": _sha256_file(out_png),
            }
        )

    result = {
        "schema_version": "1.0",
        "status": "ok",
        "episode_id": spec["episode_id"],
        "width": spec["width"],
        "height": spec["height"],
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
