#!/usr/bin/env python3
"""Rigged 3D human actors, outfits & furnished named-anchor sets for Blender 4.5 LTS (Phase 14).

Runs inside headless Blender (`bpy`) and also exports pure-Python metadata (`SET_ANCHORS`,
`CHARACTER_RIG_SPECS`, `OUTFIT_PALETTES`, `resolve_anchor_transform()`) so unit tests can
validate all actors, outfits, and set anchors with zero Blender binary required.

Security & Licensing (`VSEC-39`, `VSEC-19`):
- 100% procedural ORIGINAL geometry + optional local `:ro` CC0/private `.glb`/`.blend`
  overrides under `/opt/assets-3d/characters/` or `/opt/assets-3d/private-mixamo/`.
- Zero network calls, zero external URLs.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

# Canonical named anchor coordinates `(x, y, z, yaw_deg)` per furnished 3D set.
# Coordinates match `SET_ANCHORS` in `src/vi_automation/pipeline/stage_blocking.py`.
SET_ANCHOR_TRANSFORMS: dict[str, dict[str, tuple[float, float, float, float]]] = {
    "set_living_room_warm": {
        "sofa_left": (-0.56, 0.05, 0.0, 18.0),
        "sofa_right": (0.56, 0.05, 0.0, -18.0),
        "coffee_table_center": (0.0, -0.82, 0.48, 0.0),
        "tree_corner": (-2.05, 1.85, 0.0, -35.0),
        "doorway_entry": (1.85, -1.55, 0.0, -135.0),
        "room_center": (0.0, -0.20, 0.0, 0.0),
    },
    "set_airplane_cabin": {
        "aisle_front": (0.0, 1.05, 0.0, 0.0),
        "aisle_mid": (0.0, -0.10, 0.0, 0.0),
        "seat_window_left": (-1.12, 0.15, 0.0, 75.0),
        "wall_clock_mount": (0.0, 2.05, 1.72, 0.0),
        "cabin_center": (0.0, 0.15, 0.0, 0.0),
    },
    "set_world_map_aerial": {
        "globe_origin": (0.0, 0.0, 0.0, 0.0),
        "flight_path_start": (-2.6, 0.9, 1.15, 15.0),
        "flight_path_end": (2.6, -0.8, 1.15, -15.0),
        "pin_primary": (-0.45, 0.25, 0.45, 0.0),
        "pin_secondary": (1.45, -0.55, 0.45, 0.0),
    },
    "set_office_desk": {
        "chair_behind_desk": (0.0, 0.55, 0.0, 0.0),
        "desk_front_guest": (0.0, -1.15, 0.0, 180.0),
        "desk_surface_center": (0.0, -0.25, 0.78, 0.0),
        "whiteboard_left": (-1.85, 1.25, 0.0, -40.0),
    },
    "set_street_sidewalk": {
        "sidewalk_left": (-0.85, 0.0, 0.0, 20.0),
        "sidewalk_right": (0.85, 0.0, 0.0, -20.0),
        "crosswalk_center": (0.0, -0.45, 0.0, 0.0),
        "bench_seat": (-1.45, 0.85, 0.0, -18.0),
    },
    "set_studio_limbo": {
        "stage_center": (0.0, 0.0, 0.0, 0.0),
        "stage_left": (-0.82, 0.12, 0.0, 18.0),
        "stage_right": (0.82, 0.12, 0.0, -18.0),
        "pedestal_macro": (0.0, 0.0, 0.72, 0.0),
    },
}

SET_ANCHORS: dict[str, tuple[str, ...]] = {
    sid: tuple(anchors.keys()) for sid, anchors in SET_ANCHOR_TRANSFORMS.items()
}

CHARACTER_RIG_SPECS: dict[str, dict[str, Any]] = {
    "stylized_male_a": {
        "height_m": 1.76,
        "shoulder_half_w": 0.23,
        "skin_rgba": (0.86, 0.66, 0.54, 1.0),
        "hair_rgba": (0.76, 0.34, 0.11, 1.0),  # Expressive warm copper-orange curls
        "hair_style": "curly_tuft",
        "eye_rgba": (0.16, 0.58, 0.28, 1.0),  # Expressive green eyes
        "brow_rgba": (0.58, 0.24, 0.08, 1.0),
        "mouth_rgba": (0.48, 0.14, 0.16, 1.0),
    },
    "stylized_female_a": {
        "height_m": 1.66,
        "shoulder_half_w": 0.19,
        "skin_rgba": (0.89, 0.71, 0.60, 1.0),
        "hair_rgba": (0.24, 0.13, 0.08, 1.0),  # Rich warm chestnut bob
        "hair_style": "bob",
        "eye_rgba": (0.18, 0.42, 0.68, 1.0),
        "brow_rgba": (0.20, 0.11, 0.07, 1.0),
        "mouth_rgba": (0.68, 0.22, 0.26, 1.0),
    },
    "stylized_male_b": {
        "height_m": 1.79,
        "shoulder_half_w": 0.24,
        "skin_rgba": (0.58, 0.39, 0.27, 1.0),
        "hair_rgba": (0.07, 0.07, 0.08, 1.0),
        "hair_style": "short_crop",
        "eye_rgba": (0.16, 0.11, 0.08, 1.0),
        "brow_rgba": (0.06, 0.06, 0.07, 1.0),
        "mouth_rgba": (0.44, 0.18, 0.17, 1.0),
    },
    "explainer_mannequin": {
        "height_m": 1.74,
        "shoulder_half_w": 0.22,
        "skin_rgba": (0.84, 0.87, 0.91, 1.0),  # Crisp Zack-style studio figure
        "hair_rgba": (0.18, 0.24, 0.32, 1.0),
        "hair_style": "sculpted_cap",
        "eye_rgba": (0.10, 0.48, 0.88, 1.0),
        "brow_rgba": (0.16, 0.20, 0.28, 1.0),
        "mouth_rgba": (0.22, 0.26, 0.34, 1.0),
    },
}

OUTFIT_PALETTES: dict[str, dict[str, Any]] = {
    "casual_hoodie": {
        "top_rgba": (0.14, 0.34, 0.62, 1.0),
        "bottom_rgba": (0.15, 0.18, 0.26, 1.0),
        "shoe_rgba": (0.90, 0.92, 0.94, 1.0),
        "accent_rgba": (0.92, 0.94, 0.98, 1.0),
        "sleeves": "long",
        "shorts": False,
        "roughness": 0.72,
    },
    "sport_runner": {
        "top_rgba": (0.78, 0.11, 0.12, 1.0),  # Zack D. red runner tank + red shorts
        "bottom_rgba": (0.72, 0.09, 0.10, 1.0),
        "shoe_rgba": (0.95, 0.96, 0.98, 1.0),
        "accent_rgba": (0.96, 0.96, 0.98, 1.0),
        "sleeves": "tank",
        "shorts": True,
        "roughness": 0.52,
    },
    "smart_shirt": {
        "top_rgba": (0.88, 0.92, 0.96, 1.0),
        "bottom_rgba": (0.18, 0.22, 0.30, 1.0),
        "shoe_rgba": (0.22, 0.14, 0.10, 1.0),
        "accent_rgba": (0.16, 0.36, 0.62, 1.0),
        "sleeves": "long",
        "shorts": False,
        "roughness": 0.58,
    },
    "lab_coat": {
        "top_rgba": (0.94, 0.96, 0.98, 1.0),
        "bottom_rgba": (0.14, 0.22, 0.34, 1.0),
        "shoe_rgba": (0.16, 0.18, 0.22, 1.0),
        "accent_rgba": (0.14, 0.62, 0.88, 1.0),
        "sleeves": "long",
        "shorts": False,
        "roughness": 0.48,
    },
    "holiday_sweater": {
        "top_rgba": (0.72, 0.12, 0.15, 1.0),  # Festive red/green patterned sweater
        "bottom_rgba": (0.11, 0.40, 0.22, 1.0),
        "shoe_rgba": (0.88, 0.86, 0.80, 1.0),
        "accent_rgba": (0.16, 0.56, 0.26, 1.0),
        "sleeves": "long",
        "shorts": False,
        "roughness": 0.85,
        "knit_stripe": True,
    },
    "suit_dark": {
        "top_rgba": (0.10, 0.12, 0.17, 1.0),
        "bottom_rgba": (0.09, 0.11, 0.15, 1.0),
        "shoe_rgba": (0.07, 0.07, 0.08, 1.0),
        "accent_rgba": (0.76, 0.16, 0.20, 1.0),
        "sleeves": "long",
        "shorts": False,
        "roughness": 0.42,
    },
}

DEFAULT_CHARACTERS_DIR = Path("/opt/assets-3d/characters")
DEFAULT_SETS_DIR = Path("/opt/assets-3d/sets")


def resolve_anchor_transform(set_id: str, anchor: str) -> tuple[float, float, float, float]:
    """Return `(x, y, z, yaw_deg)` for a named anchor inside `set_id`, fail-safe."""
    anchors = SET_ANCHOR_TRANSFORMS.get(set_id) or SET_ANCHOR_TRANSFORMS["set_studio_limbo"]
    if anchor in anchors:
        return anchors[anchor]
    return next(iter(anchors.values()))


def _make_pbr_material(
    bpy: Any,
    name: str,
    rgba: tuple[float, float, float, float],
    *,
    metallic: float = 0.0,
    roughness: float = 0.45,
    subsurface: float = 0.0,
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
        if subsurface > 0.0 and "Subsurface Weight" in bsdf.inputs:
            bsdf.inputs["Subsurface Weight"].default_value = subsurface
        if emission_rgba is not None and emission_strength > 0.0:
            if "Emission Color" in bsdf.inputs:
                bsdf.inputs["Emission Color"].default_value = emission_rgba
            if "Emission Strength" in bsdf.inputs:
                bsdf.inputs["Emission Strength"].default_value = emission_strength
    return mat


def _shade_smooth_and_assign(
    bpy: Any,
    obj: Any,
    mat: Any,
    *,
    bevel_width: float = 0.0,
    bevel_segments: int = 2,
) -> Any:
    if obj.type == "MESH":
        if bevel_width > 0.0:
            bev = obj.modifiers.new(name="Bevel", type="BEVEL")
            bev.width = bevel_width
            bev.segments = bevel_segments
            bev.limit_method = "ANGLE"
        if obj.data.materials:
            obj.data.materials[0] = mat
        else:
            obj.data.materials.append(mat)
        for poly in obj.data.polygons:
            poly.use_smooth = True
    return obj


def _parent_to_bone(
    obj: Any,
    armature: Any,
    bone_name: str,
    armature_loc: tuple[float, float, float],
    armature_rot: tuple[float, float, float] = (0.0, 0.0, 0.0),
) -> None:
    """Place `obj` at exact upright armature-space `(armature_loc, armature_rot)` on `bone_name`.

    Blender `BONE` parenting positions children relative to the bone's TAIL in bone-local axes
    (`+Y` along bone). Setting `matrix_parent_inverse` to the inverse of the bone-tail matrix
    while `armature` is at identity makes `obj`'s rest-pose world transform equal its exact upright
    armature-space `(armature_loc, armature_rot)` with zero 90-degree twist or detachment.
    """
    from mathutils import Matrix  # type: ignore[import-not-found]

    bone = armature.data.bones[bone_name]
    bone_tail_mat = bone.matrix_local @ Matrix.Translation((0.0, bone.length, 0.0))
    obj.location = armature_loc
    obj.rotation_euler = armature_rot
    obj.parent = armature
    obj.parent_type = "BONE"
    obj.parent_bone = bone_name
    obj.matrix_parent_inverse = bone_tail_mat.inverted()


def _create_empty(
    bpy: Any, name: str, location: tuple[float, float, float], size: float = 0.12
) -> Any:
    empty = bpy.data.objects.new(name, None)
    empty.empty_display_type = "PLAIN_AXES"
    empty.empty_display_size = size
    empty.location = location
    bpy.context.collection.objects.link(empty)
    return empty


def _add_diegetic_text(
    bpy: Any,
    *,
    name: str,
    body: str,
    size: float,
    extrude: float,
    mat: Any,
) -> Any:
    clean = " ".join(str(body or "").split()).strip()[:24]
    if not clean:
        return None
    curve = bpy.data.curves.new(name=f"{name}_Curve", type="FONT")
    curve.body = clean
    curve.align_x = "CENTER"
    curve.align_y = "CENTER"
    curve.size = size
    curve.extrude = extrude
    obj = bpy.data.objects.new(name, curve)
    bpy.context.collection.objects.link(obj)
    obj.data.materials.append(mat)
    return obj


def _try_import_optional_character_asset(
    bpy: Any,
    *,
    rig_id: str,
    char_id: str,
    characters_dir: Path = DEFAULT_CHARACTERS_DIR,
) -> dict[str, Any] | None:
    """Attempt to import optional pre-baked CC0 `.glb` character if present on disk."""
    glb_path = characters_dir / f"{rig_id}.glb"
    if not glb_path.is_file():
        return None
    before = set(bpy.data.objects)
    try:
        bpy.ops.import_scene.gltf(filepath=str(glb_path))
    except Exception:
        return None
    imported = [o for o in bpy.data.objects if o not in before]
    armature = next((o for o in imported if o.type == "ARMATURE"), None)
    if armature is None:
        return None
    armature.name = f"Char_{char_id}_Armature"
    hand_r = _create_empty(bpy, f"{char_id}_hand_R_socket", (0.28, -0.15, 0.98), size=0.08)
    hand_l = _create_empty(bpy, f"{char_id}_hand_L_socket", (-0.28, -0.15, 0.98), size=0.08)
    if "Hand_R" in armature.data.bones:
        hr_tail = armature.data.bones["Hand_R"].tail_local
        _parent_to_bone(hand_r, armature, "Hand_R", (hr_tail.x, hr_tail.y, hr_tail.z))
    else:
        hand_r.parent = armature
    if "Hand_L" in armature.data.bones:
        hl_tail = armature.data.bones["Hand_L"].tail_local
        _parent_to_bone(hand_l, armature, "Hand_L", (hl_tail.x, hl_tail.y, hl_tail.z))
    else:
        hand_l.parent = armature
    return {
        "char_id": char_id,
        "rig_id": rig_id,
        "root": armature,
        "armature": armature,
        "head_obj": next((o for o in imported if "head" in o.name.lower()), armature),
        "jaw_obj": None,
        "brow_l": None,
        "brow_r": None,
        "lid_l": None,
        "lid_r": None,
        "hand_r_socket": hand_r,
        "hand_l_socket": hand_l,
        "parts": imported,
        "source": str(glb_path),
    }


def build_stylized_character(
    bpy: Any,
    *,
    char_id: str,
    rig_id: str = "stylized_male_a",
    outfit: str = "casual_hoodie",
    location: tuple[float, float, float] = (0.0, 0.0, 0.0),
    yaw_deg: float = 0.0,
    diegetic_brand_text: str | None = None,
    characters_dir: Path = DEFAULT_CHARACTERS_DIR,
) -> dict[str, Any]:
    """Build a smooth-shaded, articulated 3D character with full humanoid armature & facial rig.

    Returns a structured handle dict with `armature`, `head_obj`, `jaw_obj`, `brow_l/r`,
    `lid_l/r`, `hand_r_socket`, `hand_l_socket`, and `height_m`.
    """
    spec = CHARACTER_RIG_SPECS.get(rig_id) or CHARACTER_RIG_SPECS["stylized_male_a"]
    palette = OUTFIT_PALETTES.get(outfit) or OUTFIT_PALETTES["casual_hoodie"]

    external = _try_import_optional_character_asset(
        bpy, rig_id=rig_id, char_id=char_id, characters_dir=characters_dir
    )
    if external is not None:
        external["root"].location = location
        external["root"].rotation_euler = (0.0, 0.0, math.radians(yaw_deg))
        external["height_m"] = float(spec["height_m"])
        return external

    scale = float(spec["height_m"]) / 1.76
    sh_w = float(spec["shoulder_half_w"]) * scale

    # Materials
    skin_mat = _make_pbr_material(
        bpy, f"{char_id}_Skin", spec["skin_rgba"], roughness=0.42, subsurface=0.18
    )
    hair_mat = _make_pbr_material(bpy, f"{char_id}_Hair", spec["hair_rgba"], roughness=0.55)
    top_mat = _make_pbr_material(
        bpy, f"{char_id}_Top", palette["top_rgba"], roughness=palette["roughness"]
    )
    bot_mat = _make_pbr_material(
        bpy, f"{char_id}_Bottom", palette["bottom_rgba"], roughness=palette["roughness"]
    )
    shoe_mat = _make_pbr_material(bpy, f"{char_id}_Shoe", palette["shoe_rgba"], roughness=0.38)
    accent_mat = _make_pbr_material(
        bpy, f"{char_id}_Accent", palette["accent_rgba"], roughness=0.48
    )
    eye_white_mat = _make_pbr_material(
        bpy, f"{char_id}_Sclera", (0.97, 0.98, 0.99, 1.0), roughness=0.12
    )
    iris_mat = _make_pbr_material(bpy, f"{char_id}_Iris", spec["eye_rgba"], roughness=0.10)
    pupil_mat = _make_pbr_material(bpy, f"{char_id}_Pupil", (0.02, 0.02, 0.03, 1.0), roughness=0.08)
    brow_mat = _make_pbr_material(bpy, f"{char_id}_Brow", spec["brow_rgba"], roughness=0.6)
    mouth_mat = _make_pbr_material(bpy, f"{char_id}_Mouth", spec["mouth_rgba"], roughness=0.35)
    teeth_mat = _make_pbr_material(bpy, f"{char_id}_Teeth", (0.96, 0.95, 0.92, 1.0), roughness=0.20)

    # 1. Build humanoid ARMATURE at identity so every mesh attaches in exact armature space
    arm_data = bpy.data.armatures.new(f"{char_id}_ArmatureData")
    armature = bpy.data.objects.new(f"Char_{char_id}_Armature", arm_data)
    bpy.context.collection.objects.link(armature)
    armature.location = (0.0, 0.0, 0.0)
    armature.rotation_euler = (0.0, 0.0, 0.0)

    bpy.context.view_layer.objects.active = armature
    bpy.ops.object.mode_set(mode="EDIT")
    eb = arm_data.edit_bones

    def _add_bone(
        name: str,
        head: tuple[float, float, float],
        tail: tuple[float, float, float],
        parent_name: str | None = None,
    ) -> Any:
        b = eb.new(name)
        b.head = (head[0] * scale, head[1] * scale, head[2] * scale)
        b.tail = (tail[0] * scale, tail[1] * scale, tail[2] * scale)
        if parent_name is not None:
            b.parent = eb[parent_name]
        return b

    sh_x = sh_w / scale
    _add_bone("Hips", (0.0, 0.0, 0.92), (0.0, 0.0, 1.04))
    _add_bone("Spine", (0.0, 0.0, 1.04), (0.0, 0.0, 1.24), "Hips")
    _add_bone("Chest", (0.0, 0.0, 1.24), (0.0, 0.0, 1.44), "Spine")
    _add_bone("Neck", (0.0, 0.0, 1.44), (0.0, 0.0, 1.52), "Chest")
    _add_bone("Head", (0.0, 0.0, 1.52), (0.0, 0.0, 1.76), "Neck")

    for side, sign in (("L", -1.0), ("R", 1.0)):
        sx = sign * sh_x
        _add_bone(f"UpperArm_{side}", (sx, 0.0, 1.40), (sx + sign * 0.05, 0.0, 1.12), "Chest")
        _add_bone(
            f"Forearm_{side}",
            (sx + sign * 0.05, 0.0, 1.12),
            (sx + sign * 0.06, -0.04, 0.86),
            f"UpperArm_{side}",
        )
        _add_bone(
            f"Hand_{side}",
            (sx + sign * 0.06, -0.04, 0.86),
            (sx + sign * 0.06, -0.06, 0.76),
            f"Forearm_{side}",
        )
        hx = sign * 0.11
        _add_bone(f"Thigh_{side}", (hx, 0.0, 0.90), (hx, 0.0, 0.48), "Hips")
        _add_bone(f"Shin_{side}", (hx, 0.0, 0.48), (hx, 0.0, 0.08), f"Thigh_{side}")
        _add_bone(f"Foot_{side}", (hx, 0.0, 0.08), (hx, -0.14, 0.02), f"Shin_{side}")

    bpy.ops.object.mode_set(mode="OBJECT")
    armature.rotation_mode = "XYZ"
    for pbone in armature.pose.bones:
        pbone.rotation_mode = "XYZ"

    parts: list[Any] = []

    def _add_part(
        prim: str,
        name: str,
        bone: str,
        *,
        size_xyz: tuple[float, float, float],
        arm_loc: tuple[float, float, float],
        arm_rot_deg: tuple[float, float, float] = (0.0, 0.0, 0.0),
        mat: Any = top_mat,
        bevel: float = 0.0,
    ) -> Any:
        if prim == "sphere":
            bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=16, radius=1.0)
        elif prim == "cyl":
            bpy.ops.mesh.primitive_cylinder_add(vertices=20, radius=1.0, depth=1.0)
        else:
            bpy.ops.mesh.primitive_cube_add(size=1.0)
        obj = bpy.context.active_object
        obj.name = f"{char_id}_{name}"
        obj.scale = (size_xyz[0] * scale, size_xyz[1] * scale, size_xyz[2] * scale)
        bpy.ops.object.transform_apply(scale=True)
        _shade_smooth_and_assign(bpy, obj, mat, bevel_width=bevel)
        _parent_to_bone(
            obj,
            armature,
            bone,
            (arm_loc[0] * scale, arm_loc[1] * scale, arm_loc[2] * scale),
            tuple(math.radians(a) for a in arm_rot_deg),
        )
        parts.append(obj)
        return obj

    # Torso, pelvis & optional festive sweater stripe / diegetic chest emblem (upright +Z, front -Y)
    _add_part(
        "sphere",
        "Pelvis",
        "Hips",
        size_xyz=(0.165, 0.125, 0.115),
        arm_loc=(0.0, 0.0, 0.95),
        mat=bot_mat,
    )
    _add_part(
        "cyl",
        "Waist",
        "Spine",
        size_xyz=(0.15, 0.115, 0.25),
        arm_loc=(0.0, 0.0, 1.13),
        mat=top_mat,
    )
    chest_mesh = _add_part(
        "sphere",
        "Chest",
        "Chest",
        size_xyz=(0.195, 0.132, 0.185),
        arm_loc=(0.0, 0.0, 1.33),
        mat=top_mat,
    )
    if palette.get("knit_stripe"):
        _add_part(
            "cyl",
            "SweaterBand",
            "Chest",
            size_xyz=(0.198, 0.136, 0.065),
            arm_loc=(0.0, 0.0, 1.29),
            mat=accent_mat,
        )
    if diegetic_brand_text:
        emblem = _add_diegetic_text(
            bpy,
            name=f"{char_id}_ChestBrand",
            body=diegetic_brand_text,
            size=0.055 * scale,
            extrude=0.004 * scale,
            mat=accent_mat,
        )
        if emblem is not None:
            _parent_to_bone(
                emblem,
                armature,
                "Chest",
                (0.0, -0.138 * scale, 1.35 * scale),
                (math.pi / 2.0, 0.0, 0.0),
            )
            parts.append(emblem)

    _add_part(
        "cyl",
        "Neck",
        "Neck",
        size_xyz=(0.056, 0.056, 0.11),
        arm_loc=(0.0, 0.0, 1.49),
        mat=skin_mat,
    )

    # Head centered at z=1.635 with face facing -Y toward camera
    head_obj = _add_part(
        "sphere",
        "Head",
        "Head",
        size_xyz=(0.118, 0.126, 0.138),
        arm_loc=(0.0, 0.0, 1.635),
        mat=skin_mat,
    )
    # Nose & Ears
    _add_part(
        "sphere",
        "Nose",
        "Head",
        size_xyz=(0.017, 0.024, 0.024),
        arm_loc=(0.0, -0.125, 1.622),
        mat=skin_mat,
    )
    for side, sign in (("L", -1.0), ("R", 1.0)):
        _add_part(
            "sphere",
            f"Ear_{side}",
            "Head",
            size_xyz=(0.018, 0.024, 0.032),
            arm_loc=(sign * 0.118, 0.0, 1.635),
            mat=skin_mat,
        )
        ex = sign * 0.044
        _add_part(
            "sphere",
            f"EyeWhite_{side}",
            "Head",
            size_xyz=(0.024, 0.018, 0.024),
            arm_loc=(ex, -0.105, 1.662),
            mat=eye_white_mat,
        )
        _add_part(
            "sphere",
            f"Iris_{side}",
            "Head",
            size_xyz=(0.014, 0.010, 0.015),
            arm_loc=(ex, -0.118, 1.662),
            mat=iris_mat,
        )
        _add_part(
            "sphere",
            f"Pupil_{side}",
            "Head",
            size_xyz=(0.008, 0.006, 0.008),
            arm_loc=(ex, -0.124, 1.662),
            mat=pupil_mat,
        )

    # Eyelids & Eyebrows cleanly above the eyes on -Y face plane
    lid_l = _add_part(
        "sphere",
        "Eyelid_L",
        "Head",
        size_xyz=(0.026, 0.020, 0.011),
        arm_loc=(-0.044, -0.106, 1.680),
        mat=skin_mat,
    )
    lid_r = _add_part(
        "sphere",
        "Eyelid_R",
        "Head",
        size_xyz=(0.026, 0.020, 0.011),
        arm_loc=(0.044, -0.106, 1.680),
        mat=skin_mat,
    )
    brow_l = _add_part(
        "cube",
        "Brow_L",
        "Head",
        size_xyz=(0.042, 0.014, 0.012),
        arm_loc=(-0.044, -0.118, 1.698),
        mat=brow_mat,
        bevel=0.003,
    )
    brow_r = _add_part(
        "cube",
        "Brow_R",
        "Head",
        size_xyz=(0.042, 0.014, 0.012),
        arm_loc=(0.044, -0.118, 1.698),
        mat=brow_mat,
        bevel=0.003,
    )

    # Articulated Mouth / Jaw & Teeth on lower face (-Y front, scales vertically on Z for visemes)
    jaw_obj = _add_part(
        "sphere",
        "Mouth_Jaw",
        "Head",
        size_xyz=(0.036, 0.016, 0.014),
        arm_loc=(0.0, -0.114, 1.572),
        mat=mouth_mat,
    )
    _add_part(
        "cube",
        "Teeth",
        "Head",
        size_xyz=(0.036, 0.012, 0.008),
        arm_loc=(0.0, -0.107, 1.578),
        mat=teeth_mat,
    )

    # Stylized Hair volume sitting cleanly atop Head (z = 1.71..1.77)
    hair_style = str(spec.get("hair_style") or "short_crop")
    if hair_style == "curly_tuft":
        _add_part(
            "sphere",
            "HairCrown",
            "Head",
            size_xyz=(0.128, 0.130, 0.095),
            arm_loc=(0.0, 0.018, 1.720),
            mat=hair_mat,
        )
        for idx, (hx, hy, hz, hr) in enumerate(
            [
                (-0.062, -0.072, 1.742, 0.052),
                (0.0, -0.082, 1.758, 0.058),
                (0.062, -0.072, 1.742, 0.052),
                (-0.095, -0.018, 1.710, 0.048),
                (0.095, -0.018, 1.710, 0.048),
            ]
        ):
            _add_part(
                "sphere",
                f"HairCurl_{idx}",
                "Head",
                size_xyz=(hr, hr, hr),
                arm_loc=(hx, hy, hz),
                mat=hair_mat,
            )
    elif hair_style == "bob":
        _add_part(
            "sphere",
            "HairCrown",
            "Head",
            size_xyz=(0.136, 0.142, 0.115),
            arm_loc=(0.0, 0.020, 1.712),
            mat=hair_mat,
        )
        _add_part(
            "cyl",
            "HairSideL",
            "Head",
            size_xyz=(0.046, 0.054, 0.19),
            arm_loc=(-0.108, 0.008, 1.610),
            mat=hair_mat,
        )
        _add_part(
            "cyl",
            "HairSideR",
            "Head",
            size_xyz=(0.046, 0.054, 0.19),
            arm_loc=(0.108, 0.008, 1.610),
            mat=hair_mat,
        )
        _add_part(
            "sphere",
            "HairBack",
            "Head",
            size_xyz=(0.128, 0.105, 0.135),
            arm_loc=(0.0, 0.072, 1.622),
            mat=hair_mat,
        )
    else:
        _add_part(
            "sphere",
            "HairCap",
            "Head",
            size_xyz=(0.126, 0.130, 0.092),
            arm_loc=(0.0, 0.016, 1.714),
            mat=hair_mat,
        )

    # Limbs aligned smoothly along exact bone midpoints (vertical +Z cylinders, connected joints!)
    upper_arm_mat = skin_mat if palette["sleeves"] == "tank" else top_mat
    forearm_mat = skin_mat if palette["sleeves"] == "tank" else top_mat
    shin_mat = skin_mat if palette["shorts"] else bot_mat

    for side, sign in (("L", -1.0), ("R", 1.0)):
        sx = sign * sh_x
        hx = sign * 0.11
        # Shoulder joint sphere for seamless torso-to-arm silhouette
        _add_part(
            "sphere",
            f"Shoulder_{side}",
            f"UpperArm_{side}",
            size_xyz=(0.058, 0.056, 0.058),
            arm_loc=(sx, 0.0, 1.39),
            mat=upper_arm_mat,
        )
        _add_part(
            "cyl",
            f"UpperArm_{side}",
            f"UpperArm_{side}",
            size_xyz=(0.048, 0.048, 0.28),
            arm_loc=(sx + sign * 0.025, 0.0, 1.26),
            arm_rot_deg=(0.0, sign * -9.0, 0.0),
            mat=upper_arm_mat,
        )
        _add_part(
            "cyl",
            f"Forearm_{side}",
            f"Forearm_{side}",
            size_xyz=(0.040, 0.040, 0.26),
            arm_loc=(sx + sign * 0.055, -0.02, 0.99),
            arm_rot_deg=(8.0, 0.0, 0.0),
            mat=forearm_mat,
        )
        _add_part(
            "sphere",
            f"Hand_{side}",
            f"Hand_{side}",
            size_xyz=(0.042, 0.052, 0.048),
            arm_loc=(sx + sign * 0.06, -0.05, 0.81),
            mat=skin_mat,
        )
        _add_part(
            "cyl",
            f"Thigh_{side}",
            f"Thigh_{side}",
            size_xyz=(0.072, 0.072, 0.42),
            arm_loc=(hx, 0.0, 0.69),
            mat=bot_mat,
        )
        _add_part(
            "cyl",
            f"Shin_{side}",
            f"Shin_{side}",
            size_xyz=(0.054, 0.054, 0.40),
            arm_loc=(hx, 0.0, 0.28),
            mat=shin_mat,
        )
        _add_part(
            "cube",
            f"Foot_{side}",
            f"Foot_{side}",
            size_xyz=(0.092, 0.21, 0.072),
            arm_loc=(hx, -0.05, 0.04),
            mat=shoe_mat,
            bevel=0.015,
        )

    # Hand socket empties for physical prop transfers (gift_box, coffee_mug, smartphone)
    hand_r_socket = _create_empty(bpy, f"{char_id}_hand_R_socket", (0.0, 0.0, 0.0), size=0.07)
    _parent_to_bone(
        hand_r_socket, armature, "Hand_R", ((sh_x + 0.06) * scale, -0.10 * scale, 0.78 * scale)
    )
    hand_l_socket = _create_empty(bpy, f"{char_id}_hand_L_socket", (0.0, 0.0, 0.0), size=0.07)
    _parent_to_bone(
        hand_l_socket, armature, "Hand_L", (-(sh_x + 0.06) * scale, -0.10 * scale, 0.78 * scale)
    )

    # Now position & rotate the assembled armature at its named anchor transform
    armature.location = location
    armature.rotation_euler = (0.0, 0.0, math.radians(yaw_deg))

    return {
        "char_id": char_id,
        "rig_id": rig_id,
        "outfit": outfit,
        "height_m": float(spec["height_m"]),
        "root": armature,
        "armature": armature,
        "chest_obj": chest_mesh,
        "head_obj": head_obj,
        "jaw_obj": jaw_obj,
        "brow_l": brow_l,
        "brow_r": brow_r,
        "lid_l": lid_l,
        "lid_r": lid_r,
        "hand_r_socket": hand_r_socket,
        "hand_l_socket": hand_l_socket,
        "parts": parts,
        "source": "procedural_stylized_rig",
    }


def _add_area_light(
    bpy: Any,
    name: str,
    *,
    location: tuple[float, float, float],
    rotation_deg: tuple[float, float, float],
    energy: float,
    color: tuple[float, float, float],
    size: float = 2.5,
) -> Any:
    ldata = bpy.data.lights.new(name=name, type="AREA")
    ldata.energy = energy
    ldata.color = color
    ldata.size = size
    lobj = bpy.data.objects.new(name=name, object_data=ldata)
    bpy.context.collection.objects.link(lobj)
    lobj.location = location
    lobj.rotation_euler = tuple(math.radians(a) for a in rotation_deg)
    return lobj


def _add_point_light(
    bpy: Any,
    name: str,
    *,
    location: tuple[float, float, float],
    energy: float,
    color: tuple[float, float, float],
    radius: float = 0.2,
) -> Any:
    ldata = bpy.data.lights.new(name=name, type="POINT")
    ldata.energy = energy
    ldata.color = color
    ldata.shadow_soft_size = radius
    lobj = bpy.data.objects.new(name=name, object_data=ldata)
    bpy.context.collection.objects.link(lobj)
    lobj.location = location
    return lobj


def _configure_world_sky(
    bpy: Any,
    color_rgba: tuple[float, float, float, float],
    strength: float,
) -> None:
    world = bpy.context.scene.world
    if world is None:
        world = bpy.data.worlds.new("StageWorld")
        bpy.context.scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg is not None:
        bg.inputs[0].default_value = color_rgba
        bg.inputs[1].default_value = strength


def build_stage_set(
    bpy: Any,
    *,
    set_id: str,
    lighting_preset: str = "warm_indoor",
) -> dict[str, Any]:
    """Build one of the 6 furnished 3D sets with named anchor Empties & studio lighting."""
    sid = set_id if set_id in SET_ANCHOR_TRANSFORMS else "set_studio_limbo"
    anchor_empties: dict[str, Any] = {}
    for aname, (ax, ay, az, ayaw) in SET_ANCHOR_TRANSFORMS[sid].items():
        emp = _create_empty(bpy, f"Anchor_{sid}_{aname}", (ax, ay, az), size=0.14)
        emp.rotation_euler = (0.0, 0.0, math.radians(ayaw))
        anchor_empties[aname] = emp

    def _box(
        name: str,
        loc: tuple[float, float, float],
        scale: tuple[float, float, float],
        mat: Any,
        *,
        rot_deg: tuple[float, float, float] = (0.0, 0.0, 0.0),
        bevel: float = 0.02,
    ) -> Any:
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=loc)
        obj = bpy.context.active_object
        obj.name = name
        obj.scale = scale
        obj.rotation_euler = tuple(math.radians(a) for a in rot_deg)
        bpy.ops.object.transform_apply(scale=True)
        return _shade_smooth_and_assign(bpy, obj, mat, bevel_width=bevel)

    def _cyl(
        name: str,
        loc: tuple[float, float, float],
        radius: float,
        depth: float,
        mat: Any,
        *,
        rot_deg: tuple[float, float, float] = (0.0, 0.0, 0.0),
    ) -> Any:
        bpy.ops.mesh.primitive_cylinder_add(vertices=28, radius=radius, depth=depth, location=loc)
        obj = bpy.context.active_object
        obj.name = name
        obj.rotation_euler = tuple(math.radians(a) for a in rot_deg)
        return _shade_smooth_and_assign(bpy, obj, mat)

    if sid == "set_living_room_warm":
        wall_m = _make_pbr_material(bpy, "LR_Wall", (0.24, 0.30, 0.38, 1.0), roughness=0.82)
        floor_m = _make_pbr_material(bpy, "LR_Floor", (0.34, 0.21, 0.12, 1.0), roughness=0.45)
        rug_m = _make_pbr_material(bpy, "LR_Rug", (0.76, 0.72, 0.65, 1.0), roughness=0.92)
        sofa_m = _make_pbr_material(bpy, "LR_Sofa", (0.22, 0.26, 0.34, 1.0), roughness=0.78)
        wood_m = _make_pbr_material(bpy, "LR_Wood", (0.26, 0.16, 0.09, 1.0), roughness=0.42)
        tree_m = _make_pbr_material(bpy, "LR_Tree", (0.07, 0.28, 0.12, 1.0), roughness=0.75)
        bulb_m = _make_pbr_material(
            bpy,
            "LR_WarmBulb",
            (1.0, 0.88, 0.62, 1.0),
            emission_rgba=(1.0, 0.82, 0.45, 1.0),
            emission_strength=6.5,
        )
        orn_red = _make_pbr_material(
            bpy,
            "LR_OrnRed",
            (0.88, 0.12, 0.14, 1.0),
            metallic=0.65,
            roughness=0.2,
            emission_rgba=(0.9, 0.2, 0.15, 1.0),
            emission_strength=1.5,
        )
        orn_gold = _make_pbr_material(
            bpy,
            "LR_OrnGold",
            (0.96, 0.76, 0.22, 1.0),
            metallic=0.8,
            roughness=0.18,
            emission_rgba=(1.0, 0.78, 0.30, 1.0),
            emission_strength=2.2,
        )

        # Room shell + warm rug
        _box("LR_Floor", (0.0, 0.2, -0.05), (9.0, 9.0, 0.1), floor_m, bevel=0.0)
        _box("LR_BackWall", (0.0, 2.8, 2.1), (9.0, 0.16, 4.4), wall_m, bevel=0.0)
        _box("LR_LeftWall", (-3.8, 0.2, 2.1), (0.16, 9.0, 4.4), wall_m, bevel=0.0)
        _box("LR_RightWall", (3.8, 0.2, 2.1), (0.16, 9.0, 4.4), wall_m, bevel=0.0)
        _box("LR_Rug", (0.0, -0.35, 0.01), (3.4, 2.6, 0.02), rug_m, bevel=0.005)

        # Plush 3-seat sofa positioned cleanly behind sofa_left/sofa_right actors (no clipping!)
        _box("LR_SofaBase", (0.0, 0.92, 0.24), (2.45, 0.88, 0.44), sofa_m, bevel=0.05)
        _box("LR_SofaBack", (0.0, 1.28, 0.70), (2.45, 0.24, 0.62), sofa_m, bevel=0.05)
        _box("LR_SofaArmL", (-1.14, 0.92, 0.48), (0.22, 0.88, 0.44), sofa_m, bevel=0.05)
        _box("LR_SofaArmR", (1.14, 0.92, 0.48), (0.22, 0.88, 0.44), sofa_m, bevel=0.05)

        # Coffee table
        _box("LR_CoffeeTop", (0.0, -0.78, 0.44), (1.15, 0.62, 0.06), wood_m, bevel=0.015)
        for lx in (-0.48, 0.48):
            for ly in (-0.24, 0.24):
                _cyl(f"LR_TableLeg_{lx}_{ly}", (lx, -0.78 + ly, 0.21), 0.03, 0.42, wood_m)

        # Decorated glowing evergreen tree in corner
        _cyl("LR_TreeTrunk", (-2.05, 1.85, 0.25), 0.10, 0.50, wood_m)
        for tier_idx, (tz, rad, ht) in enumerate(
            [(0.75, 0.78, 0.95), (1.38, 0.60, 0.85), (1.92, 0.40, 0.72)]
        ):
            bpy.ops.mesh.primitive_cone_add(
                vertices=24, radius1=rad, radius2=0.06, depth=ht, location=(-2.05, 1.85, tz)
            )
            cone = bpy.context.active_object
            cone.name = f"LR_TreeTier_{tier_idx}"
            _shade_smooth_and_assign(bpy, cone, tree_m)
        for oidx in range(10):
            ang = oidx * 0.95
            oz = 0.58 + oidx * 0.16
            orad = max(0.16, 0.70 - oidx * 0.055)
            bpy.ops.mesh.primitive_uv_sphere_add(
                segments=12,
                ring_count=8,
                radius=0.055,
                location=(-2.05 + math.cos(ang) * orad, 1.85 + math.sin(ang) * orad, oz),
            )
            orn = bpy.context.active_object
            orn.name = f"LR_Orn_{oidx}"
            _shade_smooth_and_assign(bpy, orn, orn_red if oidx % 2 == 0 else orn_gold)

        # Warm hanging pendant + back wall shelves
        _cyl("LR_LampShade", (1.65, 1.35, 2.28), 0.28, 0.22, bulb_m)
        _box("LR_Shelf1", (1.55, 2.65, 1.65), (1.25, 0.22, 0.05), wood_m, bevel=0.008)
        _box("LR_Shelf2", (1.55, 2.65, 2.08), (1.25, 0.22, 0.05), wood_m, bevel=0.008)
        _add_point_light(
            bpy,
            "LR_TreeGlow",
            location=(-1.8, 1.5, 1.45),
            energy=95.0,
            color=(1.0, 0.78, 0.42),
            radius=0.35,
        )

    elif sid == "set_airplane_cabin":
        hull_m = _make_pbr_material(bpy, "Air_Hull", (0.86, 0.90, 0.95, 1.0), roughness=0.34)
        trim_m = _make_pbr_material(bpy, "Air_Trim", (0.12, 0.34, 0.62, 1.0), roughness=0.38)
        carpet_m = _make_pbr_material(bpy, "Air_Carpet", (0.12, 0.20, 0.32, 1.0), roughness=0.88)
        seat_m = _make_pbr_material(bpy, "Air_Seat", (0.84, 0.79, 0.70, 1.0), roughness=0.62)
        win_m = _make_pbr_material(
            bpy,
            "Air_WindowSky",
            (0.68, 0.86, 1.0, 1.0),
            emission_rgba=(0.65, 0.84, 1.0, 1.0),
            emission_strength=3.4,
        )

        # Floor + curved cabin walls + bulkhead where wall_clock mounts
        _box("Air_Floor", (0.0, 0.0, -0.05), (4.2, 8.5, 0.10), carpet_m, bevel=0.0)
        _box("Air_Bulkhead", (0.0, 2.20, 1.50), (4.2, 0.16, 3.2), hull_m, bevel=0.0)
        _box("Air_Ceiling", (0.0, 0.0, 2.65), (3.4, 8.5, 0.14), hull_m, bevel=0.04)
        _box(
            "Air_WallL", (-1.85, 0.0, 1.35), (0.16, 8.5, 2.8), hull_m, rot_deg=(0, -8, 0), bevel=0.0
        )
        _box("Air_WallR", (1.85, 0.0, 1.35), (0.16, 8.5, 2.8), hull_m, rot_deg=(0, 8, 0), bevel=0.0)
        # Overhead bins
        _box("Air_BinL", (-1.28, 0.0, 2.18), (0.82, 7.6, 0.44), trim_m, bevel=0.06)
        _box("Air_BinR", (1.28, 0.0, 2.18), (0.82, 7.6, 0.44), trim_m, bevel=0.06)

        # Passenger seat rows & luminous oval cabin windows
        for row_idx, ry in enumerate((-1.2, 0.0, 1.15)):
            for side, sx in (("L", -1.16), ("R", 1.16)):
                _box(
                    f"Air_SeatBase_{row_idx}_{side}",
                    (sx, ry, 0.36),
                    (0.74, 0.56, 0.18),
                    seat_m,
                    bevel=0.04,
                )
                _box(
                    f"Air_SeatBack_{row_idx}_{side}",
                    (sx, ry + 0.24, 0.82),
                    (0.74, 0.16, 0.86),
                    seat_m,
                    bevel=0.04,
                )
                _cyl(
                    f"Air_Win_{row_idx}_{side}",
                    (-1.74 if side == "L" else 1.74, ry, 1.24),
                    0.22,
                    0.06,
                    win_m,
                    rot_deg=(0.0, 90.0, 0.0),
                )

    elif sid == "set_world_map_aerial":
        ocean_m = _make_pbr_material(bpy, "Map_Ocean", (0.10, 0.42, 0.72, 1.0), roughness=0.22)
        land_m = _make_pbr_material(bpy, "Map_Land", (0.24, 0.56, 0.28, 1.0), roughness=0.72)
        coast_m = _make_pbr_material(bpy, "Map_Coast", (0.76, 0.70, 0.48, 1.0), roughness=0.80)
        cloud_m = _make_pbr_material(bpy, "Map_Cloud", (0.96, 0.98, 1.0, 1.0), roughness=0.92)

        # Curved 3D Earth horizon + raised stylized continent landmasses
        bpy.ops.mesh.primitive_uv_sphere_add(
            segments=48, ring_count=28, radius=12.0, location=(0.0, 0.0, -11.95)
        )
        globe = bpy.context.active_object
        globe.name = "Map_OceanGlobe"
        _shade_smooth_and_assign(bpy, globe, ocean_m)

        # Stylized 3D landmasses (North America / Atlantic / Europe-style relief islands)
        continents = [
            ("Land_West", (-1.45, 0.55, 0.08), (2.4, 1.9, 0.22), land_m),
            ("Land_Central", (0.15, -0.15, 0.10), (1.85, 1.45, 0.24), land_m),
            ("Land_East", (2.10, -0.65, 0.06), (2.2, 1.7, 0.20), land_m),
            ("Coast_Shelf", (-0.45, 0.25, 0.02), (2.8, 2.2, 0.14), coast_m),
        ]
        for cname, cloc, cscale, cmat in continents:
            bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=3, radius=0.65, location=cloc)
            land = bpy.context.active_object
            land.name = cname
            land.scale = cscale
            bpy.ops.object.transform_apply(scale=True)
            _shade_smooth_and_assign(bpy, land, cmat)

        # Crisp white 3D cloud puffs floating over the map
        for idx, (cx, cy, cz, cr) in enumerate(
            [
                (-2.2, 1.6, 0.95, 0.36),
                (1.9, 1.2, 1.08, 0.42),
                (-1.2, -1.5, 0.88, 0.32),
                (2.4, -1.4, 0.92, 0.38),
            ]
        ):
            bpy.ops.mesh.primitive_uv_sphere_add(
                segments=16, ring_count=12, radius=cr, location=(cx, cy, cz)
            )
            cld = bpy.context.active_object
            cld.name = f"Map_Cloud_{idx}"
            cld.scale = (1.6, 1.0, 0.48)
            bpy.ops.object.transform_apply(scale=True)
            _shade_smooth_and_assign(bpy, cld, cloud_m)

    elif sid == "set_office_desk":
        wall_m = _make_pbr_material(bpy, "Off_Wall", (0.20, 0.25, 0.33, 1.0), roughness=0.78)
        floor_m = _make_pbr_material(bpy, "Off_Floor", (0.16, 0.18, 0.22, 1.0), roughness=0.55)
        desk_m = _make_pbr_material(bpy, "Off_Desk", (0.42, 0.28, 0.16, 1.0), roughness=0.38)
        screen_m = _make_pbr_material(
            bpy,
            "Off_Screen",
            (0.14, 0.62, 0.92, 1.0),
            emission_rgba=(0.20, 0.68, 0.96, 1.0),
            emission_strength=2.6,
        )
        board_m = _make_pbr_material(bpy, "Off_Board", (0.94, 0.96, 0.98, 1.0), roughness=0.22)

        _box("Off_Floor", (0.0, 0.0, -0.05), (8.0, 8.0, 0.10), floor_m, bevel=0.0)
        _box("Off_BackWall", (0.0, 2.4, 2.0), (8.0, 0.16, 4.2), wall_m, bevel=0.0)
        _box("Off_DeskTop", (0.0, -0.25, 0.74), (1.75, 0.85, 0.06), desk_m, bevel=0.015)
        _box("Off_DeskLegL", (-0.78, -0.25, 0.36), (0.08, 0.76, 0.72), wall_m, bevel=0.01)
        _box("Off_DeskLegR", (0.78, -0.25, 0.36), (0.08, 0.76, 0.72), wall_m, bevel=0.01)
        _box(
            "Off_Monitor",
            (0.42, -0.10, 1.04),
            (0.58, 0.04, 0.34),
            screen_m,
            rot_deg=(0, 0, -18),
            bevel=0.01,
        )
        _box("Off_Whiteboard", (-1.85, 2.28, 1.55), (1.65, 0.06, 1.05), board_m, bevel=0.02)

    elif sid == "set_street_sidewalk":
        asphalt_m = _make_pbr_material(bpy, "Str_Road", (0.14, 0.15, 0.18, 1.0), roughness=0.86)
        walk_m = _make_pbr_material(bpy, "Str_Walk", (0.62, 0.64, 0.68, 1.0), roughness=0.78)
        brick_m = _make_pbr_material(bpy, "Str_Facade", (0.48, 0.25, 0.20, 1.0), roughness=0.82)
        bench_m = _make_pbr_material(bpy, "Str_Bench", (0.34, 0.22, 0.12, 1.0), roughness=0.52)

        _box("Str_Sidewalk", (0.0, 0.6, -0.04), (10.0, 3.6, 0.12), walk_m, bevel=0.0)
        _box("Str_Road", (0.0, -2.2, -0.10), (10.0, 3.4, 0.10), asphalt_m, bevel=0.0)
        _box("Str_Facade", (0.0, 2.5, 2.5), (10.0, 0.4, 5.2), brick_m, bevel=0.02)
        _box("Str_Bench", (-1.45, 0.95, 0.44), (1.35, 0.48, 0.10), bench_m, bevel=0.02)

    else:  # set_studio_limbo
        cyc_m = _make_pbr_material(bpy, "Limbo_Floor", (0.78, 0.82, 0.88, 1.0), roughness=0.52)
        ped_m = _make_pbr_material(
            bpy, "Limbo_Pedestal", (0.16, 0.20, 0.28, 1.0), metallic=0.35, roughness=0.32
        )
        _box("Limbo_Floor", (0.0, 0.0, -0.05), (12.0, 12.0, 0.10), cyc_m, bevel=0.0)
        _box("Limbo_Back", (0.0, 3.6, 2.4), (12.0, 0.16, 5.0), cyc_m, bevel=0.0)
        _cyl("Limbo_Pedestal", (0.0, 0.0, 0.34), 0.56, 0.68, ped_m)

    # Studio 3-point + preset lighting rig calibrated for crisp AgX EEVEE Next contrast
    preset = lighting_preset.strip().lower()
    if preset == "daylight_aerial" or sid == "set_world_map_aerial":
        _configure_world_sky(bpy, (0.36, 0.64, 0.96, 1.0), 0.72)
        _add_area_light(
            bpy,
            "Key_Sun",
            location=(4.2, -3.6, 6.2),
            rotation_deg=(48, 0, 42),
            energy=1450.0,
            color=(1.0, 0.97, 0.90),
            size=3.2,
        )
        _add_area_light(
            bpy,
            "Fill_Sky",
            location=(-4.0, -2.5, 4.2),
            rotation_deg=(55, 0, -45),
            energy=340.0,
            color=(0.68, 0.85, 1.0),
            size=4.5,
        )
    elif preset == "night_suspense":
        _configure_world_sky(bpy, (0.02, 0.04, 0.09, 1.0), 0.14)
        _add_area_light(
            bpy,
            "Key_Moon",
            location=(2.6, -2.8, 3.2),
            rotation_deg=(55, 0, 38),
            energy=580.0,
            color=(0.64, 0.82, 1.0),
            size=1.8,
        )
        _add_area_light(
            bpy,
            "Rim_Amber",
            location=(-2.4, 2.2, 2.4),
            rotation_deg=(65, 0, -140),
            energy=420.0,
            color=(1.0, 0.64, 0.28),
            size=1.6,
        )
    elif preset == "dramatic_rim":
        _configure_world_sky(bpy, (0.05, 0.08, 0.14, 1.0), 0.20)
        _add_area_light(
            bpy,
            "Key_Dramatic",
            location=(2.8, -2.9, 3.1),
            rotation_deg=(54, 0, 40),
            energy=780.0,
            color=(1.0, 0.93, 0.84),
            size=1.8,
        )
        _add_area_light(
            bpy,
            "Rim_Cyan",
            location=(-2.6, 2.1, 2.5),
            rotation_deg=(62, 0, -135),
            energy=520.0,
            color=(0.28, 0.80, 1.0),
            size=1.8,
        )
    elif preset == "clean_studio" or sid == "set_airplane_cabin":
        _configure_world_sky(bpy, (0.42, 0.54, 0.70, 1.0), 0.26)
        _add_area_light(
            bpy,
            "Key_Studio",
            location=(2.0, -2.6, 2.45),
            rotation_deg=(58, 0, 34),
            energy=760.0,
            color=(1.0, 0.98, 0.94),
            size=2.0,
        )
        _add_area_light(
            bpy,
            "Fill_Studio",
            location=(-2.4, -2.0, 2.2),
            rotation_deg=(62, 0, -44),
            energy=240.0,
            color=(0.76, 0.86, 1.0),
            size=2.6,
        )
        _add_area_light(
            bpy,
            "Rim_Studio",
            location=(0.0, 1.85, 2.35),
            rotation_deg=(66, 0, 180),
            energy=340.0,
            color=(0.94, 0.96, 1.0),
            size=2.0,
        )
    else:  # warm_indoor
        _configure_world_sky(bpy, (0.08, 0.11, 0.16, 1.0), 0.18)
        _add_area_light(
            bpy,
            "Key_Warm",
            location=(2.3, -2.6, 2.8),
            rotation_deg=(54, 0, 38),
            energy=840.0,
            color=(1.0, 0.88, 0.72),
            size=2.2,
        )
        _add_area_light(
            bpy,
            "Fill_Cool",
            location=(-2.8, -2.2, 2.4),
            rotation_deg=(60, 0, -48),
            energy=210.0,
            color=(0.68, 0.82, 1.0),
            size=2.8,
        )
        _add_area_light(
            bpy,
            "Rim_Warm",
            location=(0.4, 2.1, 2.6),
            rotation_deg=(64, 0, 170),
            energy=380.0,
            color=(1.0, 0.78, 0.48),
            size=1.8,
        )

    return {
        "set_id": sid,
        "lighting_preset": lighting_preset,
        "anchors": anchor_empties,
    }
