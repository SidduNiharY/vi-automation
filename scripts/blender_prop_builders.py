#!/usr/bin/env python3
"""Parametric animatable hero 3D props for Blender 4.5 LTS Stage Director (Phase 14).

Supports:
- `map_pin` (coral-red 3D pin + extruded floating city label + `pin_drop_bounce`)
- `jet_airliner` (glossy red commercial jet flying curved Bezier spline `fly_bezier_path`)
- `wall_clock` (brushed metal bezel, white dial, 3D numerals, diegetic brand text, ticking hands)
- `treadmill` (emerald-green frame, glowing `"12.00"` console readout, scrolling belt `belt_scroll`)
- `gift_box` (patterned wrap + gold ribbon & bow + `transfer_charA_to_charB` socket handoff)
- `smartphone`, `coffee_mug`
- Automatic fallback to Phase 13 `/opt/assets-3d/<asset_type>.glb` multi-part cutaways!
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

SUPPORTED_PROP_TYPES: tuple[str, ...] = (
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
)

SUPPORTED_PROP_MOTIONS: tuple[str, ...] = (
    "static",
    "transfer_charA_to_charB",
    "clock_fast_forward",
    "pin_drop_bounce",
    "fly_bezier_path",
    "pulse_scale",
    "spin_y",
    "belt_scroll",
)

DEFAULT_ASSETS_3D_DIR = Path("/opt/assets-3d")


def _pbr(
    bpy: Any,
    name: str,
    rgba: tuple[float, float, float, float],
    *,
    metallic: float = 0.0,
    roughness: float = 0.35,
    emission_rgba: tuple[float, float, float, float] | None = None,
    emission_strength: float = 0.0,
) -> Any:
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    if bsdf is not None:
        bsdf.inputs["Base Color"].default_value = rgba
        bsdf.inputs["Metallic"].default_value = metallic
        bsdf.inputs["Roughness"].default_value = roughness
        if emission_rgba is not None and emission_strength > 0.0:
            if "Emission Color" in bsdf.inputs:
                bsdf.inputs["Emission Color"].default_value = emission_rgba
            if "Emission Strength" in bsdf.inputs:
                bsdf.inputs["Emission Strength"].default_value = emission_strength
    return mat


def _finish(bpy: Any, obj: Any, mat: Any, *, parent: Any = None, bevel: float = 0.0) -> Any:
    if obj.type == "MESH":
        if bevel > 0.0:
            bev = obj.modifiers.new(name="Bevel", type="BEVEL")
            bev.width = bevel
            bev.segments = 2
            bev.limit_method = "ANGLE"
        if obj.data.materials:
            obj.data.materials[0] = mat
        else:
            obj.data.materials.append(mat)
        for poly in obj.data.polygons:
            poly.use_smooth = True
    if parent is not None:
        obj.parent = parent
    return obj


def _add_font_obj(
    bpy: Any,
    *,
    name: str,
    body: str,
    size: float,
    extrude: float,
    mat: Any,
    location: tuple[float, float, float],
    rot_deg: tuple[float, float, float] = (90.0, 0.0, 0.0),
    parent: Any = None,
) -> Any:
    curve = bpy.data.curves.new(name=f"{name}_Font", type="FONT")
    curve.body = " ".join(str(body or "").split()).strip()[:24]
    curve.align_x = "CENTER"
    curve.align_y = "CENTER"
    curve.size = size
    curve.extrude = extrude
    obj = bpy.data.objects.new(name, curve)
    bpy.context.collection.objects.link(obj)
    obj.location = location
    obj.rotation_euler = tuple(math.radians(a) for a in rot_deg)
    obj.data.materials.append(mat)
    if parent is not None:
        obj.parent = parent
    return obj


def _make_root(
    bpy: Any, name: str, location: tuple[float, float, float], yaw_deg: float = 0.0
) -> Any:
    root = bpy.data.objects.new(name, None)
    root.empty_display_type = "PLAIN_AXES"
    root.empty_display_size = 0.15
    root.location = location
    root.rotation_euler = (0.0, 0.0, math.radians(yaw_deg))
    bpy.context.collection.objects.link(root)
    return root


def _try_load_glb_prop(
    bpy: Any,
    *,
    prop_id: str,
    asset_type: str,
    location: tuple[float, float, float],
    yaw_deg: float,
    assets_dir: Path = DEFAULT_ASSETS_3D_DIR,
) -> dict[str, Any] | None:
    glb = assets_dir / f"{asset_type}.glb"
    if not glb.is_file():
        return None
    before = set(bpy.data.objects)
    try:
        bpy.ops.import_scene.gltf(filepath=str(glb))
    except Exception:
        return None
    imported = [o for o in bpy.data.objects if o not in before]
    if not imported:
        return None
    root = _make_root(bpy, f"Prop_{prop_id}_{asset_type}", location, yaw_deg)
    for obj in imported:
        if obj.parent is None:
            obj.parent = root
    return {
        "prop_id": prop_id,
        "asset_type": asset_type,
        "root": root,
        "parts": imported,
        "meta": {},
    }


def build_hero_prop(
    bpy: Any,
    *,
    prop_id: str,
    asset_type: str,
    location: tuple[float, float, float] = (0.0, 0.0, 0.0),
    yaw_deg: float = 0.0,
    label_text: str | None = None,
    diegetic_brand_text: str | None = None,
    assets_dir: Path = DEFAULT_ASSETS_3D_DIR,
) -> dict[str, Any]:
    """Build one animatable hero 3D prop and return `{prop_id, asset_type, root, parts, meta}`."""
    atype = asset_type.strip().lower()
    root = _make_root(bpy, f"Prop_{prop_id}_{atype}", location, yaw_deg)
    parts: list[Any] = []
    meta: dict[str, Any] = {}

    if atype == "map_pin":
        pin_m = _pbr(
            bpy,
            f"{prop_id}_PinRed",
            (0.95, 0.24, 0.22, 1.0),
            roughness=0.22,
            emission_rgba=(0.95, 0.24, 0.20, 1.0),
            emission_strength=1.2,
        )
        white_m = _pbr(
            bpy,
            f"{prop_id}_LabelWhite",
            (0.98, 0.99, 1.0, 1.0),
            roughness=0.20,
            emission_rgba=(1.0, 1.0, 1.0, 1.0),
            emission_strength=1.4,
        )
        bpy.ops.mesh.primitive_cone_add(
            vertices=28, radius1=0.14, radius2=0.01, depth=0.38, location=(0, 0, 0.19)
        )
        tip = bpy.context.active_object
        tip.rotation_euler = (math.pi, 0, 0)
        parts.append(_finish(bpy, tip, pin_m, parent=root))

        bpy.ops.mesh.primitive_uv_sphere_add(
            segments=24, ring_count=16, radius=0.17, location=(0, 0, 0.44)
        )
        head = bpy.context.active_object
        parts.append(_finish(bpy, head, pin_m, parent=root))

        bpy.ops.mesh.primitive_uv_sphere_add(
            segments=16, ring_count=12, radius=0.075, location=(0, -0.13, 0.44)
        )
        dot = bpy.context.active_object
        parts.append(_finish(bpy, dot, white_m, parent=root))

        city = label_text or "Buffalo"
        parts.append(
            _add_font_obj(
                bpy,
                name=f"{prop_id}_CityLabel",
                body=city,
                size=0.24,
                extrude=0.025,
                mat=white_m,
                location=(0.0, -0.05, 0.78),
                rot_deg=(90.0, 0.0, 0.0),
                parent=root,
            )
        )

    elif atype == "jet_airliner":
        red_m = _pbr(
            bpy, f"{prop_id}_JetRed", (0.84, 0.10, 0.12, 1.0), metallic=0.25, roughness=0.20
        )
        metal_m = _pbr(
            bpy, f"{prop_id}_JetMetal", (0.86, 0.89, 0.94, 1.0), metallic=0.82, roughness=0.22
        )
        glass_m = _pbr(
            bpy, f"{prop_id}_Cockpit", (0.08, 0.14, 0.24, 1.0), metallic=0.2, roughness=0.08
        )

        # Fuselage pointing along +X
        bpy.ops.mesh.primitive_cylinder_add(
            vertices=28, radius=0.14, depth=1.35, location=(0, 0, 0), rotation=(0, math.pi / 2, 0)
        )
        fuse = bpy.context.active_object
        parts.append(_finish(bpy, fuse, red_m, parent=root))
        bpy.ops.mesh.primitive_uv_sphere_add(
            segments=20, ring_count=12, radius=0.14, location=(0.67, 0, 0)
        )
        nose = bpy.context.active_object
        nose.scale = (1.6, 1.0, 1.0)
        bpy.ops.object.transform_apply(scale=True)
        parts.append(_finish(bpy, nose, red_m, parent=root))
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.56, 0, 0.08))
        cockpit = bpy.context.active_object
        cockpit.scale = (0.20, 0.18, 0.08)
        bpy.ops.object.transform_apply(scale=True)
        parts.append(_finish(bpy, cockpit, glass_m, parent=root, bevel=0.02))
        # Swept main wings + tailfin + twin engines
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.05, 0, -0.02))
        wings = bpy.context.active_object
        wings.scale = (0.34, 1.48, 0.04)
        bpy.ops.object.transform_apply(scale=True)
        parts.append(_finish(bpy, wings, metal_m, parent=root, bevel=0.01))
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(-0.58, 0, 0.22))
        tail = bpy.context.active_object
        tail.scale = (0.28, 0.04, 0.42)
        bpy.ops.object.transform_apply(scale=True)
        parts.append(_finish(bpy, tail, red_m, parent=root, bevel=0.01))
        for ey in (-0.36, 0.36):
            bpy.ops.mesh.primitive_cylinder_add(
                vertices=20,
                radius=0.065,
                depth=0.28,
                location=(0.10, ey, -0.09),
                rotation=(0, math.pi / 2, 0),
            )
            parts.append(_finish(bpy, bpy.context.active_object, metal_m, parent=root))

    elif atype == "wall_clock":
        bezel_m = _pbr(
            bpy, f"{prop_id}_Bezel", (0.76, 0.80, 0.86, 1.0), metallic=0.85, roughness=0.22
        )
        face_m = _pbr(bpy, f"{prop_id}_Face", (0.97, 0.97, 0.96, 1.0), roughness=0.28)
        ink_m = _pbr(bpy, f"{prop_id}_Ink", (0.06, 0.07, 0.09, 1.0), roughness=0.45)
        hand_red = _pbr(bpy, f"{prop_id}_RedHand", (0.86, 0.12, 0.12, 1.0), roughness=0.25)

        bpy.ops.mesh.primitive_torus_add(
            major_radius=0.38, minor_radius=0.045, location=(0, 0, 0), rotation=(math.pi / 2, 0, 0)
        )
        parts.append(_finish(bpy, bpy.context.active_object, bezel_m, parent=root))
        bpy.ops.mesh.primitive_cylinder_add(
            vertices=40,
            radius=0.37,
            depth=0.06,
            location=(0, 0.02, 0),
            rotation=(math.pi / 2, 0, 0),
        )
        parts.append(_finish(bpy, bpy.context.active_object, face_m, parent=root))

        # 12 tick marks + cardinal numerals
        for h in range(12):
            ang = math.radians(90.0 - h * 30.0)
            tx, tz = math.cos(ang) * 0.30, math.sin(ang) * 0.30
            bpy.ops.mesh.primitive_cube_add(size=1.0, location=(tx, -0.015, tz))
            tick = bpy.context.active_object
            tick.scale = (0.022 if h % 3 == 0 else 0.012, 0.015, 0.045 if h % 3 == 0 else 0.025)
            tick.rotation_euler = (0, math.radians(h * 30.0), 0)
            bpy.ops.object.transform_apply(scale=True)
            parts.append(_finish(bpy, tick, ink_m, parent=root))

        for label, lx, lz in (
            ("12", 0.0, 0.22),
            ("3", 0.22, 0.0),
            ("6", 0.0, -0.22),
            ("9", -0.22, 0.0),
        ):
            parts.append(
                _add_font_obj(
                    bpy,
                    name=f"{prop_id}_Num_{label}",
                    body=label,
                    size=0.085,
                    extrude=0.008,
                    mat=ink_m,
                    location=(lx, -0.022, lz),
                    parent=root,
                )
            )

        # Subtle diegetic brand dial text (e.g. "V&I STUDIO")
        brand = diegetic_brand_text or label_text or "V&I STUDIO"
        parts.append(
            _add_font_obj(
                bpy,
                name=f"{prop_id}_BrandText",
                body=brand,
                size=0.042,
                extrude=0.004,
                mat=ink_m,
                location=(0.0, -0.022, -0.10),
                parent=root,
            )
        )

        # Pivoted hour & minute hands for `clock_fast_forward` approaching 12:00
        hour_pivot = _make_root(bpy, f"{prop_id}_HourPivot", (0.0, -0.028, 0.0))
        hour_pivot.parent = root
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, 0.0, 0.09))
        hhand = bpy.context.active_object
        hhand.scale = (0.024, 0.012, 0.18)
        bpy.ops.object.transform_apply(scale=True)
        parts.append(_finish(bpy, hhand, ink_m, parent=hour_pivot))

        min_pivot = _make_root(bpy, f"{prop_id}_MinPivot", (0.0, -0.036, 0.0))
        min_pivot.parent = root
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, 0.0, 0.13))
        mhand = bpy.context.active_object
        mhand.scale = (0.016, 0.012, 0.26)
        bpy.ops.object.transform_apply(scale=True)
        parts.append(_finish(bpy, mhand, hand_red, parent=min_pivot))

        meta["hour_pivot"] = hour_pivot
        meta["min_pivot"] = min_pivot

    elif atype == "treadmill":
        frame_m = _pbr(
            bpy, f"{prop_id}_Emerald", (0.08, 0.54, 0.34, 1.0), metallic=0.25, roughness=0.30
        )
        belt_m = _pbr(bpy, f"{prop_id}_Belt", (0.07, 0.08, 0.10, 1.0), roughness=0.72)
        stripe_m = _pbr(bpy, f"{prop_id}_BeltStripe", (0.28, 0.32, 0.36, 1.0), roughness=0.6)
        led_m = _pbr(
            bpy,
            f"{prop_id}_LED",
            (0.20, 0.96, 0.64, 1.0),
            emission_rgba=(0.20, 0.98, 0.62, 1.0),
            emission_strength=4.5,
        )

        # Deck + side rails + upright console
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, 0.0, 0.09))
        deck = bpy.context.active_object
        deck.scale = (0.86, 1.80, 0.16)
        bpy.ops.object.transform_apply(scale=True)
        parts.append(_finish(bpy, deck, frame_m, parent=root, bevel=0.02))

        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, 0.0, 0.175))
        belt = bpy.context.active_object
        belt.scale = (0.66, 1.62, 0.02)
        bpy.ops.object.transform_apply(scale=True)
        parts.append(_finish(bpy, belt, belt_m, parent=root))

        # Animated belt cleats so motion is immediately readable on camera
        cleats: list[Any] = []
        for cidx in range(6):
            bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, -0.65 + cidx * 0.26, 0.188))
            cl = bpy.context.active_object
            cl.scale = (0.62, 0.035, 0.008)
            bpy.ops.object.transform_apply(scale=True)
            _finish(bpy, cl, stripe_m, parent=root)
            cleats.append(cl)
            parts.append(cl)

        for sx in (-0.39, 0.39):
            bpy.ops.mesh.primitive_cylinder_add(
                vertices=16,
                radius=0.035,
                depth=1.12,
                location=(sx, -0.76, 0.68),
                rotation=(0.15, 0, 0),
            )
            parts.append(_finish(bpy, bpy.context.active_object, frame_m, parent=root))
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, -0.82, 1.24))
        console = bpy.context.active_object
        console.scale = (0.86, 0.26, 0.22)
        console.rotation_euler = (math.radians(-28), 0, 0)
        bpy.ops.object.transform_apply(scale=True)
        parts.append(_finish(bpy, console, frame_m, parent=root, bevel=0.02))

        readout = label_text or "12.00"
        parts.append(
            _add_font_obj(
                bpy,
                name=f"{prop_id}_Readout",
                body=readout,
                size=0.14,
                extrude=0.006,
                mat=led_m,
                location=(0.0, -0.72, 1.32),
                rot_deg=(62.0, 0.0, 180.0),
                parent=root,
            )
        )
        meta["cleats"] = cleats

    elif atype == "gift_box":
        wrap_m = _pbr(bpy, f"{prop_id}_Wrap", (0.84, 0.14, 0.20, 1.0), roughness=0.42)
        rib_m = _pbr(
            bpy, f"{prop_id}_Ribbon", (0.96, 0.78, 0.24, 1.0), metallic=0.72, roughness=0.20
        )

        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, 0.0, 0.14))
        box = bpy.context.active_object
        box.scale = (0.30, 0.30, 0.26)
        bpy.ops.object.transform_apply(scale=True)
        parts.append(_finish(bpy, box, wrap_m, parent=root, bevel=0.012))

        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, 0.0, 0.28))
        lid = bpy.context.active_object
        lid.scale = (0.33, 0.33, 0.055)
        bpy.ops.object.transform_apply(scale=True)
        parts.append(_finish(bpy, lid, wrap_m, parent=root, bevel=0.01))

        # Crossed metallic gold ribbons + bow loops
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, 0.0, 0.16))
        r1 = bpy.context.active_object
        r1.scale = (0.34, 0.055, 0.31)
        bpy.ops.object.transform_apply(scale=True)
        parts.append(_finish(bpy, r1, rib_m, parent=root))
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, 0.0, 0.16))
        r2 = bpy.context.active_object
        r2.scale = (0.055, 0.34, 0.31)
        bpy.ops.object.transform_apply(scale=True)
        parts.append(_finish(bpy, r2, rib_m, parent=root))
        for bx, brot in ((-0.06, 25.0), (0.06, -25.0)):
            bpy.ops.mesh.primitive_torus_add(
                major_radius=0.055,
                minor_radius=0.018,
                location=(bx, 0.0, 0.33),
                rotation=(math.pi / 2, math.radians(brot), 0),
            )
            parts.append(_finish(bpy, bpy.context.active_object, rib_m, parent=root))

    elif atype == "smartphone":
        body_m = _pbr(
            bpy, f"{prop_id}_PhoneBody", (0.10, 0.12, 0.15, 1.0), metallic=0.82, roughness=0.22
        )
        scr_m = _pbr(
            bpy,
            f"{prop_id}_PhoneScr",
            (0.22, 0.68, 0.98, 1.0),
            emission_rgba=(0.24, 0.72, 1.0, 1.0),
            emission_strength=3.0,
        )
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, 0.08))
        phone = bpy.context.active_object
        phone.scale = (0.08, 0.012, 0.16)
        bpy.ops.object.transform_apply(scale=True)
        parts.append(_finish(bpy, phone, body_m, parent=root, bevel=0.008))
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, -0.007, 0.08))
        scr = bpy.context.active_object
        scr.scale = (0.070, 0.004, 0.142)
        bpy.ops.object.transform_apply(scale=True)
        parts.append(_finish(bpy, scr, scr_m, parent=root))

    elif atype == "coffee_mug":
        mug_m = _pbr(bpy, f"{prop_id}_Mug", (0.94, 0.92, 0.88, 1.0), roughness=0.22)
        bpy.ops.mesh.primitive_cylinder_add(
            vertices=24, radius=0.052, depth=0.11, location=(0, 0, 0.055)
        )
        parts.append(_finish(bpy, bpy.context.active_object, mug_m, parent=root))
        bpy.ops.mesh.primitive_torus_add(
            major_radius=0.035,
            minor_radius=0.010,
            location=(0.055, 0, 0.055),
            rotation=(math.pi / 2, 0, 0),
        )
        parts.append(_finish(bpy, bpy.context.active_object, mug_m, parent=root))

    else:
        # Phase 13 multi-part .glb mechanical/medical cutaway fallback
        bpy.data.objects.remove(root, do_unlink=True)
        glb_loaded = _try_load_glb_prop(
            bpy,
            prop_id=prop_id,
            asset_type=atype,
            location=location,
            yaw_deg=yaw_deg,
            assets_dir=assets_dir,
        )
        if glb_loaded is not None:
            return glb_loaded
        root = _make_root(bpy, f"Prop_{prop_id}_{atype}", location, yaw_deg)
        fallback_m = _pbr(
            bpy, f"{prop_id}_PropMat", (0.22, 0.62, 0.92, 1.0), metallic=0.45, roughness=0.30
        )
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=3, radius=0.34, location=(0, 0, 0.34))
        parts.append(_finish(bpy, bpy.context.active_object, fallback_m, parent=root))

    return {"prop_id": prop_id, "asset_type": atype, "root": root, "parts": parts, "meta": meta}


def animate_hero_prop(
    bpy: Any,
    prop_handle: dict[str, Any],
    *,
    motion: str,
    start_frame: int,
    end_frame: int,
    characters: dict[str, dict[str, Any]] | None = None,
    set_anchors: dict[str, Any] | None = None,
) -> None:
    """Animate one hero prop deterministically over `[start_frame, end_frame]`."""
    root = prop_handle["root"]
    meta = prop_handle.get("meta") or {}
    mid_frame = max(start_frame + 1, (start_frame + end_frame) // 2)
    m = motion.strip().lower()

    if m == "pin_drop_bounce":
        bx, by, bz = root.location
        for frame, z_off, sc in (
            (start_frame, 1.35, 0.25),
            (start_frame + max(2, (end_frame - start_frame) // 3), 0.0, 1.12),
            (mid_frame, 0.16, 0.96),
            (end_frame, 0.0, 1.0),
        ):
            root.location = (bx, by, bz + z_off)
            root.scale = (sc, sc, sc)
            root.keyframe_insert(data_path="location", frame=frame)
            root.keyframe_insert(data_path="scale", frame=frame)

    elif m == "fly_bezier_path":
        p0 = (-2.6, 0.9, 1.15)
        p1 = (2.6, -0.8, 1.15)
        if set_anchors:
            if "flight_path_start" in set_anchors:
                p0 = tuple(set_anchors["flight_path_start"].location)
            if "flight_path_end" in set_anchors:
                p1 = tuple(set_anchors["flight_path_end"].location)
        steps = 5
        for idx in range(steps + 1):
            t = idx / float(steps)
            frame = round(start_frame + t * (end_frame - start_frame))
            x = p0[0] + (p1[0] - p0[0]) * t
            y = p0[1] + (p1[1] - p0[1]) * t + math.sin(t * math.pi) * 0.55
            z = p0[2] + (p1[2] - p0[2]) * t + math.sin(t * math.pi) * 0.42
            yaw = math.atan2(p1[1] - p0[1], p1[0] - p0[0])
            bank = math.sin(t * math.pi) * math.radians(22.0)
            root.location = (x, y, z)
            root.rotation_euler = (bank, -math.radians(8.0) * math.cos(t * math.pi), yaw)
            root.keyframe_insert(data_path="location", frame=frame)
            root.keyframe_insert(data_path="rotation_euler", frame=frame)

    elif m == "clock_fast_forward":
        h_piv = meta.get("hour_pivot")
        m_piv = meta.get("min_pivot")
        if h_piv is not None and m_piv is not None:
            # Sweep from 11:52 -> 11:59:55 approaching midnight!
            h_piv.rotation_euler = (0.0, math.radians(-26.0), 0.0)
            h_piv.keyframe_insert(data_path="rotation_euler", frame=start_frame)
            h_piv.rotation_euler = (0.0, math.radians(-1.5), 0.0)
            h_piv.keyframe_insert(data_path="rotation_euler", frame=end_frame)

            m_piv.rotation_euler = (0.0, math.radians(-305.0), 0.0)
            m_piv.keyframe_insert(data_path="rotation_euler", frame=start_frame)
            m_piv.rotation_euler = (0.0, math.radians(355.0), 0.0)
            m_piv.keyframe_insert(data_path="rotation_euler", frame=end_frame)

    elif m == "belt_scroll":
        cleats = meta.get("cleats") or []
        span = max(1, end_frame - start_frame)
        for cidx, cl in enumerate(cleats):
            base_y = -0.65 + cidx * 0.26
            for step in range(9):
                t = step / 8.0
                frame = round(start_frame + t * span)
                y_pos = ((base_y + t * 1.56 + 0.78) % 1.56) - 0.78
                cl.location = (0.0, y_pos, 0.188)
                cl.keyframe_insert(data_path="location", frame=frame)

    elif m == "transfer_charA_to_charB":
        char_list = list((characters or {}).values())
        if len(char_list) >= 2:
            sock_a = char_list[0].get("hand_r_socket")
            sock_b = char_list[1].get("hand_r_socket")
            if sock_a is not None and sock_b is not None:
                c_a = root.constraints.new(type="COPY_LOCATION")
                c_a.name = "HoldBy_CharA"
                c_a.target = sock_a
                c_b = root.constraints.new(type="COPY_LOCATION")
                c_b.name = "HoldBy_CharB"
                c_b.target = sock_b

                # Smooth physical handoff at midpoint contact frame
                c_a.influence = 1.0
                c_b.influence = 0.0
                c_a.keyframe_insert(data_path="influence", frame=start_frame)
                c_b.keyframe_insert(data_path="influence", frame=start_frame)

                c_a.influence = 1.0
                c_b.influence = 0.0
                c_a.keyframe_insert(
                    data_path="influence", frame=max(start_frame + 1, mid_frame - 2)
                )
                c_b.keyframe_insert(
                    data_path="influence", frame=max(start_frame + 1, mid_frame - 2)
                )

                c_a.influence = 0.0
                c_b.influence = 1.0
                c_a.keyframe_insert(data_path="influence", frame=min(end_frame, mid_frame + 2))
                c_b.keyframe_insert(data_path="influence", frame=min(end_frame, mid_frame + 2))

                c_a.influence = 0.0
                c_b.influence = 1.0
                c_a.keyframe_insert(data_path="influence", frame=end_frame)
                c_b.keyframe_insert(data_path="influence", frame=end_frame)
                return
        # Fallback smooth arc slide if only 1 character present
        bx, by, bz = root.location
        root.location = (bx - 0.35, by, bz + 0.25)
        root.keyframe_insert(data_path="location", frame=start_frame)
        root.location = (bx + 0.35, by, bz + 0.25)
        root.keyframe_insert(data_path="location", frame=end_frame)

    elif m == "pulse_scale":
        for frame, sc in ((start_frame, 0.92), (mid_frame, 1.14), (end_frame, 0.98)):
            root.scale = (sc, sc, sc)
            root.keyframe_insert(data_path="scale", frame=frame)

    elif m == "spin_y":
        rx, ry, rz = root.rotation_euler
        root.rotation_euler = (rx, ry, rz)
        root.keyframe_insert(data_path="rotation_euler", frame=start_frame)
        root.rotation_euler = (rx, ry, rz + math.radians(180.0))
        root.keyframe_insert(data_path="rotation_euler", frame=end_frame)
