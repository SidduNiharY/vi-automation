#!/usr/bin/env python3
"""Multi-Part `.glb` 3D Asset Catalog Builder (Phase 13, Solving the Hollow-Shell Cutaway Trap).

Usage inside `vi-blender-1` (`network_mode: none`):
    blender --background --factory-startup --disable-autoexec \
        --python /app/scripts/build_3d_asset_catalog.py -- /opt/assets-3d

Every generated `.glb` assembly contains:
- A distinct beveled, smooth-shaded **`OuterShell`** mesh (the ONLY mesh targeted by animated
  `BOOLEAN` `DIFFERENCE` cutaways), AND
- Detailed **`Inner_*`** internal mechanism sub-meshes so slicing the outer casing reveals
  real animated internals rather than an empty hollow shell.

Pure-Python `ASSET_DEFINITIONS` and `build_catalog_manifest()` are importable without `bpy`
for fast offline unit tests.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import sys
import tempfile
from pathlib import Path
from typing import Any

CATALOG_SCHEMA_VERSION = "1.0"

ASSET_DEFINITIONS: tuple[dict[str, Any], ...] = (
    {
        "id": "heart_assembly",
        "glb_file": "heart_assembly.glb",
        "genre_packs": ["medical-anatomy"],
        "outer_mesh": "OuterShell",
        "inner_meshes": [
            "Inner_LeftVentricle",
            "Inner_RightVentricle",
            "Inner_MitralValve",
            "Inner_AortaVessel",
        ],
        "bounds_m": [0.22, 0.20, 0.28],
        "license": "ORIGINAL",
        "description": "Anatomical heart outer myocardium with internal chambers, valve & aorta",
    },
    {
        "id": "jet_engine",
        "glb_file": "jet_engine.glb",
        "genre_packs": ["mechanical-engineering"],
        "outer_mesh": "OuterShell",
        "inner_meshes": [
            "Inner_CompressorBlades",
            "Inner_CombustionCore",
            "Inner_TurbineShaft",
            "Inner_ExhaustNozzle",
        ],
        "bounds_m": [0.45, 1.10, 0.45],
        "license": "ORIGINAL",
        "description": "Turbofan nacelle with multi-stage compressor, combustion core & shaft",
    },
    {
        "id": "gpu_cluster",
        "glb_file": "gpu_cluster.glb",
        "genre_packs": ["cs-systems-ai"],
        "outer_mesh": "OuterShell",
        "inner_meshes": [
            "Inner_SiliconDie",
            "Inner_HbmStack",
            "Inner_CopperHeatpipes",
            "Inner_OpticalBus",
        ],
        "bounds_m": [0.60, 0.42, 0.36],
        "license": "ORIGINAL",
        "description": "Compute server chassis housing silicon die, HBM stacks & heatpipes",
    },
    {
        "id": "vault_sandbox",
        "glb_file": "vault_sandbox.glb",
        "genre_packs": ["cs-systems-ai", "history-diorama"],
        "outer_mesh": "OuterShell",
        "inner_meshes": [
            "Inner_LockTumbler",
            "Inner_EncryptedCore",
            "Inner_FirewallRing",
            "Inner_KeyLedger",
        ],
        "bounds_m": [0.54, 0.54, 0.54],
        "license": "ORIGINAL",
        "description": "Zero-trust armored vault housing tumblers, firewall ring & secret core",
    },
    {
        "id": "radar_bunker",
        "glb_file": "radar_bunker.glb",
        "genre_packs": ["history-diorama"],
        "outer_mesh": "OuterShell",
        "inner_meshes": [
            "Inner_RadarDish",
            "Inner_ConsoleDeck",
            "Inner_SignalCore",
            "Inner_SupportTruss",
        ],
        "bounds_m": [0.80, 0.80, 0.52],
        "license": "ORIGINAL",
        "description": "Reinforced concrete command dome enclosing radar array & ops console",
    },
    {
        "id": "rocket_vehicle",
        "glb_file": "rocket_vehicle.glb",
        "genre_packs": ["space-physics", "mechanical-engineering"],
        "outer_mesh": "OuterShell",
        "inner_meshes": [
            "Inner_LoxTank",
            "Inner_FuelTank",
            "Inner_Turbopump",
            "Inner_BellNozzle",
        ],
        "bounds_m": [0.36, 0.36, 1.35],
        "license": "ORIGINAL",
        "description": "Orbital launch vehicle fuselage with cryogenic tanks, turbopump & bell",
    },
    {
        "id": "clock_mechanism",
        "glb_file": "clock_mechanism.glb",
        "genre_packs": ["mechanical-engineering", "history-diorama"],
        "outer_mesh": "OuterShell",
        "inner_meshes": [
            "Inner_MainGear",
            "Inner_EscapementWheel",
            "Inner_Mainspring",
            "Inner_BalanceWheel",
        ],
        "bounds_m": [0.42, 0.18, 0.42],
        "license": "ORIGINAL",
        "description": "Precision brass chronometer case housing gear train & escapement",
    },
    {
        "id": "brain_network",
        "glb_file": "brain_network.glb",
        "genre_packs": ["medical-anatomy", "cs-systems-ai"],
        "outer_mesh": "OuterShell",
        "inner_meshes": [
            "Inner_ThalamusCore",
            "Inner_SynapseCluster",
            "Inner_AxonBridge",
            "Inner_SignalNodes",
        ],
        "bounds_m": [0.32, 0.38, 0.30],
        "license": "ORIGINAL",
        "description": "Translucent cortical shell revealing thalamus core & glowing synapse nodes",
    },
)


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(256 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def _atomic_write_json(path: Path, payload: dict[str, Any]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    encoded = (json.dumps(payload, indent=2, sort_keys=True) + "\n").encode("utf-8")
    fd, tmp_name = tempfile.mkstemp(prefix=".vi-cat-", suffix=".tmp", dir=str(path.parent))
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


def build_catalog_manifest(
    out_dir: Path,
    *,
    definitions: tuple[dict[str, Any], ...] = ASSET_DEFINITIONS,
    require_files: bool = False,
) -> dict[str, Any]:
    """Build deterministic `catalog.json` manifest (pure Python, testable without `bpy`)."""
    assets_out: list[dict[str, Any]] = []
    for item in definitions:
        glb_path = out_dir / str(item["glb_file"])
        if glb_path.is_file():
            sha = _sha256_file(glb_path)
            size_bytes = glb_path.stat().st_size
        elif require_files:
            raise FileNotFoundError(f"Expected exported GLB missing: {glb_path}")
        else:
            sha = hashlib.sha256(str(item["id"]).encode("utf-8")).hexdigest()
            size_bytes = 0

        assets_out.append(
            {
                "id": str(item["id"]),
                "glb_file": str(item["glb_file"]),
                "genre_packs": list(item["genre_packs"]),
                "outer_mesh": str(item["outer_mesh"]),
                "inner_meshes": list(item["inner_meshes"]),
                "bounds_m": [float(v) for v in item["bounds_m"]],
                "license": str(item.get("license", "ORIGINAL")),
                "commercial_cleared": True,
                "sha256": sha,
                "size_bytes": size_bytes,
                "description": str(item.get("description", "")),
            }
        )

    manifest = {
        "schema_version": CATALOG_SCHEMA_VERSION,
        "generated_by": "scripts/build_3d_asset_catalog.py",
        "asset_count": len(assets_out),
        "assets": assets_out,
    }
    _atomic_write_json(out_dir / "catalog.json", manifest)
    return manifest


def _pbr_mat(
    bpy: Any,
    name: str,
    *,
    color: tuple[float, float, float, float],
    metallic: float = 0.0,
    roughness: float = 0.35,
    subsurface: float = 0.0,
    emission: tuple[float, float, float, float] | None = None,
    emission_strength: float = 0.0,
) -> Any:
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    if bsdf is not None:
        bsdf.inputs["Base Color"].default_value = color
        bsdf.inputs["Metallic"].default_value = metallic
        bsdf.inputs["Roughness"].default_value = roughness
        if subsurface > 0.0:
            if "Subsurface Weight" in bsdf.inputs:
                bsdf.inputs["Subsurface Weight"].default_value = subsurface
            elif "Subsurface" in bsdf.inputs:
                bsdf.inputs["Subsurface"].default_value = subsurface
        if emission is not None and emission_strength > 0.0:
            if "Emission Color" in bsdf.inputs:
                bsdf.inputs["Emission Color"].default_value = emission
            elif "Emission" in bsdf.inputs:
                bsdf.inputs["Emission"].default_value = emission
            if "Emission Strength" in bsdf.inputs:
                bsdf.inputs["Emission Strength"].default_value = emission_strength
    return mat


def _polish_mesh(bpy: Any, obj: Any, mat: Any, *, bevel_width: float = 0.025) -> Any:
    if obj.data is not None:
        if len(obj.data.materials) == 0:
            obj.data.materials.append(mat)
        else:
            obj.data.materials[0] = mat
        for poly in obj.data.polygons:
            poly.use_smooth = True
    if bevel_width > 0.0:
        mod = obj.modifiers.new(name="Bevel", type="BEVEL")
        mod.width = bevel_width
        mod.segments = 2
    return obj


def _build_asset_in_bpy(bpy: Any, asset_id: str) -> None:
    """Construct one beveled, smooth-shaded PBR multi-part assembly (`OuterShell` + `Inner_*`)."""
    bpy.ops.wm.read_factory_settings(use_empty=True)

    if asset_id == "heart_assembly":
        outer_m = _pbr_mat(
            bpy, "MyocardiumOuter", color=(0.58, 0.10, 0.13, 1.0), roughness=0.32, subsurface=0.45
        )
        chamber_m = _pbr_mat(
            bpy, "ChamberDeep", color=(0.24, 0.02, 0.04, 1.0), roughness=0.25, subsurface=0.3
        )
        valve_m = _pbr_mat(
            bpy,
            "MitralValveMat",
            color=(0.95, 0.68, 0.66, 1.0),
            roughness=0.22,
            emission=(0.95, 0.30, 0.35, 1.0),
            emission_strength=0.9,
        )
        aorta_m = _pbr_mat(
            bpy, "AortaVesselMat", color=(0.76, 0.14, 0.18, 1.0), roughness=0.28, subsurface=0.35
        )

        bpy.ops.mesh.primitive_uv_sphere_add(segments=48, ring_count=28, radius=1.0)
        outer = bpy.context.active_object
        outer.name = "OuterShell"
        outer.scale = (0.86, 0.78, 1.12)
        _polish_mesh(bpy, outer, outer_m, bevel_width=0.0)

        bpy.ops.mesh.primitive_uv_sphere_add(
            segments=32, ring_count=16, radius=0.46, location=(-0.22, 0.0, -0.10)
        )
        lv = bpy.context.active_object
        lv.name = "Inner_LeftVentricle"
        lv.scale = (0.85, 0.75, 1.18)
        _polish_mesh(bpy, lv, chamber_m, bevel_width=0.0)

        bpy.ops.mesh.primitive_uv_sphere_add(
            segments=32, ring_count=16, radius=0.40, location=(0.28, 0.04, -0.06)
        )
        rv = bpy.context.active_object
        rv.name = "Inner_RightVentricle"
        _polish_mesh(bpy, rv, chamber_m, bevel_width=0.0)

        bpy.ops.mesh.primitive_torus_add(
            major_radius=0.26, minor_radius=0.065, location=(-0.12, -0.05, 0.28)
        )
        mv = bpy.context.active_object
        mv.name = "Inner_MitralValve"
        _polish_mesh(bpy, mv, valve_m, bevel_width=0.0)

        bpy.ops.mesh.primitive_cylinder_add(
            vertices=32, radius=0.20, depth=0.90, location=(0.04, 0.0, 0.88)
        )
        aorta = bpy.context.active_object
        aorta.name = "Inner_AortaVessel"
        _polish_mesh(bpy, aorta, aorta_m, bevel_width=0.015)

    elif asset_id == "jet_engine":
        nacelle_m = _pbr_mat(
            bpy, "TitaniumShell", color=(0.55, 0.58, 0.64, 1.0), metallic=0.88, roughness=0.24
        )
        blade_m = _pbr_mat(
            bpy, "CompressorSteel", color=(0.76, 0.80, 0.86, 1.0), metallic=0.94, roughness=0.18
        )
        combust_m = _pbr_mat(
            bpy,
            "CombustionGlow",
            color=(0.98, 0.44, 0.08, 1.0),
            metallic=0.3,
            roughness=0.25,
            emission=(1.0, 0.36, 0.05, 1.0),
            emission_strength=3.8,
        )
        shaft_m = _pbr_mat(
            bpy, "ShaftAlloy", color=(0.25, 0.30, 0.38, 1.0), metallic=0.92, roughness=0.2
        )

        bpy.ops.mesh.primitive_cylinder_add(
            vertices=48, radius=0.86, depth=2.1, rotation=(math.pi / 2, 0, 0)
        )
        outer = bpy.context.active_object
        outer.name = "OuterShell"
        _polish_mesh(bpy, outer, nacelle_m, bevel_width=0.03)

        bpy.ops.mesh.primitive_torus_add(
            major_radius=0.58,
            minor_radius=0.14,
            location=(0, -0.62, 0),
            rotation=(math.pi / 2, 0, 0),
        )
        comp = bpy.context.active_object
        comp.name = "Inner_CompressorBlades"
        _polish_mesh(bpy, comp, blade_m, bevel_width=0.0)

        bpy.ops.mesh.primitive_cylinder_add(
            vertices=36,
            radius=0.46,
            depth=0.68,
            location=(0, 0.15, 0),
            rotation=(math.pi / 2, 0, 0),
        )
        comb = bpy.context.active_object
        comb.name = "Inner_CombustionCore"
        _polish_mesh(bpy, comb, combust_m, bevel_width=0.02)

        bpy.ops.mesh.primitive_cylinder_add(
            vertices=28, radius=0.15, depth=1.95, rotation=(math.pi / 2, 0, 0)
        )
        shaft = bpy.context.active_object
        shaft.name = "Inner_TurbineShaft"
        _polish_mesh(bpy, shaft, shaft_m, bevel_width=0.01)

        bpy.ops.mesh.primitive_cone_add(
            vertices=36,
            radius1=0.62,
            radius2=0.34,
            depth=0.58,
            location=(0, 0.85, 0),
            rotation=(-math.pi / 2, 0, 0),
        )
        noz = bpy.context.active_object
        noz.name = "Inner_ExhaustNozzle"
        _polish_mesh(bpy, noz, blade_m, bevel_width=0.015)

    elif asset_id == "gpu_cluster":
        chassis_m = _pbr_mat(
            bpy, "AnodizedChassis", color=(0.11, 0.14, 0.20, 1.0), metallic=0.82, roughness=0.26
        )
        die_m = _pbr_mat(
            bpy,
            "SiliconDieGlow",
            color=(0.10, 0.65, 0.96, 1.0),
            metallic=0.65,
            roughness=0.12,
            emission=(0.12, 0.72, 1.0, 1.0),
            emission_strength=2.6,
        )
        hbm_m = _pbr_mat(
            bpy, "HbmStackMat", color=(0.22, 0.26, 0.34, 1.0), metallic=0.85, roughness=0.22
        )
        copper_m = _pbr_mat(
            bpy, "CopperPipeMat", color=(0.82, 0.42, 0.20, 1.0), metallic=0.95, roughness=0.18
        )

        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, 0))
        outer = bpy.context.active_object
        outer.name = "OuterShell"
        outer.scale = (1.65, 1.15, 0.72)
        _polish_mesh(bpy, outer, chassis_m, bevel_width=0.04)

        bpy.ops.mesh.primitive_cube_add(size=0.62, location=(0, 0, 0.0))
        die = bpy.context.active_object
        die.name = "Inner_SiliconDie"
        die.scale = (1.0, 1.0, 0.22)
        _polish_mesh(bpy, die, die_m, bevel_width=0.02)

        bpy.ops.mesh.primitive_cube_add(size=0.45, location=(0.68, 0.0, 0.02))
        hbm = bpy.context.active_object
        hbm.name = "Inner_HbmStack"
        hbm.scale = (0.48, 1.35, 0.45)
        _polish_mesh(bpy, hbm, hbm_m, bevel_width=0.02)

        bpy.ops.mesh.primitive_cylinder_add(
            vertices=24,
            radius=0.07,
            depth=1.35,
            location=(-0.38, 0, 0.16),
            rotation=(0, math.pi / 2, 0),
        )
        pipes = bpy.context.active_object
        pipes.name = "Inner_CopperHeatpipes"
        _polish_mesh(bpy, pipes, copper_m, bevel_width=0.0)

        bpy.ops.mesh.primitive_torus_add(
            major_radius=0.52, minor_radius=0.03, location=(0, 0, -0.18)
        )
        bus = bpy.context.active_object
        bus.name = "Inner_OpticalBus"
        _polish_mesh(bpy, bus, die_m, bevel_width=0.0)

    elif asset_id == "vault_sandbox":
        armor_m = _pbr_mat(
            bpy, "VaultSteel", color=(0.18, 0.22, 0.28, 1.0), metallic=0.88, roughness=0.28
        )
        core_m = _pbr_mat(
            bpy,
            "EncryptedCoreMat",
            color=(0.12, 0.84, 0.56, 1.0),
            metallic=0.4,
            roughness=0.18,
            emission=(0.12, 0.90, 0.58, 1.0),
            emission_strength=3.2,
        )
        ring_m = _pbr_mat(
            bpy,
            "FirewallRingMat",
            color=(0.95, 0.58, 0.10, 1.0),
            metallic=0.7,
            roughness=0.2,
            emission=(0.95, 0.52, 0.08, 1.0),
            emission_strength=2.2,
        )

        bpy.ops.mesh.primitive_cube_add(size=1.55)
        outer = bpy.context.active_object
        outer.name = "OuterShell"
        _polish_mesh(bpy, outer, armor_m, bevel_width=0.06)

        bpy.ops.mesh.primitive_cylinder_add(
            vertices=36,
            radius=0.42,
            depth=0.35,
            location=(0, -0.52, 0),
            rotation=(math.pi / 2, 0, 0),
        )
        tumbler = bpy.context.active_object
        tumbler.name = "Inner_LockTumbler"
        _polish_mesh(bpy, tumbler, ring_m, bevel_width=0.02)

        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=3, radius=0.42)
        core = bpy.context.active_object
        core.name = "Inner_EncryptedCore"
        _polish_mesh(bpy, core, core_m, bevel_width=0.0)

        bpy.ops.mesh.primitive_torus_add(
            major_radius=0.62, minor_radius=0.055, rotation=(math.pi / 3, 0.3, 0)
        )
        fw = bpy.context.active_object
        fw.name = "Inner_FirewallRing"
        _polish_mesh(bpy, fw, ring_m, bevel_width=0.0)

        bpy.ops.mesh.primitive_cube_add(size=0.36, location=(0, 0.25, -0.35))
        ledger = bpy.context.active_object
        ledger.name = "Inner_KeyLedger"
        ledger.scale = (1.6, 0.9, 0.32)
        _polish_mesh(bpy, ledger, armor_m, bevel_width=0.015)

    elif asset_id == "radar_bunker":
        concrete_m = _pbr_mat(
            bpy, "ConcreteDome", color=(0.28, 0.30, 0.32, 1.0), metallic=0.08, roughness=0.72
        )
        dish_m = _pbr_mat(
            bpy, "RadarAlloy", color=(0.74, 0.78, 0.82, 1.0), metallic=0.88, roughness=0.22
        )
        sig_m = _pbr_mat(
            bpy,
            "RadarSignalGlow",
            color=(0.95, 0.72, 0.22, 1.0),
            emission=(0.95, 0.68, 0.16, 1.0),
            emission_strength=3.0,
        )

        bpy.ops.mesh.primitive_uv_sphere_add(segments=40, ring_count=20, radius=1.22)
        outer = bpy.context.active_object
        outer.name = "OuterShell"
        outer.scale = (1.0, 1.0, 0.72)
        _polish_mesh(bpy, outer, concrete_m, bevel_width=0.0)

        bpy.ops.mesh.primitive_cone_add(
            vertices=32, radius1=0.58, radius2=0.10, depth=0.34, location=(0, 0, 0.22)
        )
        dish = bpy.context.active_object
        dish.name = "Inner_RadarDish"
        dish.rotation_euler = (0.45, 0.0, 0.35)
        _polish_mesh(bpy, dish, dish_m, bevel_width=0.015)

        bpy.ops.mesh.primitive_cube_add(size=0.7, location=(0, -0.25, -0.32))
        console = bpy.context.active_object
        console.name = "Inner_ConsoleDeck"
        console.scale = (1.35, 0.65, 0.42)
        _polish_mesh(bpy, console, dish_m, bevel_width=0.02)

        bpy.ops.mesh.primitive_uv_sphere_add(radius=0.22, location=(0, 0, 0.02))
        sig = bpy.context.active_object
        sig.name = "Inner_SignalCore"
        _polish_mesh(bpy, sig, sig_m, bevel_width=0.0)

        bpy.ops.mesh.primitive_torus_add(
            major_radius=0.82, minor_radius=0.045, location=(0, 0, -0.18)
        )
        truss = bpy.context.active_object
        truss.name = "Inner_SupportTruss"
        _polish_mesh(bpy, truss, dish_m, bevel_width=0.0)

    elif asset_id == "rocket_vehicle":
        hull_m = _pbr_mat(
            bpy, "RocketHull", color=(0.86, 0.88, 0.92, 1.0), metallic=0.65, roughness=0.22
        )
        lox_m = _pbr_mat(
            bpy,
            "LoxTankMat",
            color=(0.20, 0.72, 0.98, 1.0),
            metallic=0.5,
            roughness=0.22,
            emission=(0.15, 0.65, 1.0, 1.0),
            emission_strength=1.4,
        )
        fuel_m = _pbr_mat(
            bpy,
            "FuelTankMat",
            color=(0.95, 0.50, 0.14, 1.0),
            metallic=0.45,
            roughness=0.25,
            emission=(0.95, 0.42, 0.08, 1.0),
            emission_strength=1.6,
        )
        bell_m = _pbr_mat(
            bpy, "NozzleBell", color=(0.22, 0.24, 0.28, 1.0), metallic=0.92, roughness=0.25
        )

        bpy.ops.mesh.primitive_cylinder_add(
            vertices=40, radius=0.54, depth=2.1, location=(0, 0, 0.15)
        )
        outer = bpy.context.active_object
        outer.name = "OuterShell"
        _polish_mesh(bpy, outer, hull_m, bevel_width=0.025)

        bpy.ops.mesh.primitive_uv_sphere_add(radius=0.38, location=(0, 0, 0.62))
        lox = bpy.context.active_object
        lox.name = "Inner_LoxTank"
        lox.scale = (1.0, 1.0, 1.25)
        _polish_mesh(bpy, lox, lox_m, bevel_width=0.0)

        bpy.ops.mesh.primitive_uv_sphere_add(radius=0.38, location=(0, 0, -0.18))
        fuel = bpy.context.active_object
        fuel.name = "Inner_FuelTank"
        fuel.scale = (1.0, 1.0, 1.15)
        _polish_mesh(bpy, fuel, fuel_m, bevel_width=0.0)

        bpy.ops.mesh.primitive_torus_add(
            major_radius=0.26, minor_radius=0.07, location=(0, 0, -0.72)
        )
        pump = bpy.context.active_object
        pump.name = "Inner_Turbopump"
        _polish_mesh(bpy, pump, bell_m, bevel_width=0.0)

        bpy.ops.mesh.primitive_cone_add(
            vertices=36, radius1=0.42, radius2=0.16, depth=0.52, location=(0, 0, -1.12)
        )
        bell = bpy.context.active_object
        bell.name = "Inner_BellNozzle"
        _polish_mesh(bpy, bell, bell_m, bevel_width=0.015)

    elif asset_id == "clock_mechanism":
        brass_m = _pbr_mat(
            bpy, "PolishedBrass", color=(0.86, 0.66, 0.24, 1.0), metallic=0.95, roughness=0.20
        )
        steel_m = _pbr_mat(
            bpy, "WatchSteel", color=(0.76, 0.80, 0.84, 1.0), metallic=0.94, roughness=0.16
        )
        ruby_m = _pbr_mat(
            bpy,
            "JewelRuby",
            color=(0.90, 0.12, 0.24, 1.0),
            roughness=0.1,
            emission=(0.95, 0.14, 0.28, 1.0),
            emission_strength=1.5,
        )

        bpy.ops.mesh.primitive_cylinder_add(
            vertices=48, radius=1.08, depth=0.42, rotation=(math.pi / 2, 0, 0)
        )
        outer = bpy.context.active_object
        outer.name = "OuterShell"
        _polish_mesh(bpy, outer, brass_m, bevel_width=0.03)

        bpy.ops.mesh.primitive_torus_add(
            major_radius=0.52,
            minor_radius=0.09,
            location=(-0.18, 0, 0.10),
            rotation=(math.pi / 2, 0, 0),
        )
        gear = bpy.context.active_object
        gear.name = "Inner_MainGear"
        _polish_mesh(bpy, gear, brass_m, bevel_width=0.0)

        bpy.ops.mesh.primitive_torus_add(
            major_radius=0.34,
            minor_radius=0.06,
            location=(0.42, 0, 0.22),
            rotation=(math.pi / 2, 0, 0),
        )
        esc = bpy.context.active_object
        esc.name = "Inner_EscapementWheel"
        _polish_mesh(bpy, esc, steel_m, bevel_width=0.0)

        bpy.ops.mesh.primitive_cylinder_add(
            vertices=32,
            radius=0.30,
            depth=0.18,
            location=(-0.22, 0, -0.35),
            rotation=(math.pi / 2, 0, 0),
        )
        spring = bpy.context.active_object
        spring.name = "Inner_Mainspring"
        _polish_mesh(bpy, spring, steel_m, bevel_width=0.01)

        bpy.ops.mesh.primitive_uv_sphere_add(radius=0.16, location=(0.18, 0, -0.22))
        bal = bpy.context.active_object
        bal.name = "Inner_BalanceWheel"
        _polish_mesh(bpy, bal, ruby_m, bevel_width=0.0)

    else:
        # brain_network
        cortex_m = _pbr_mat(
            bpy, "CortexOuter", color=(0.76, 0.68, 0.72, 1.0), roughness=0.35, subsurface=0.4
        )
        thalamus_m = _pbr_mat(
            bpy,
            "ThalamusGlow",
            color=(0.68, 0.36, 0.98, 1.0),
            roughness=0.2,
            emission=(0.65, 0.32, 1.0, 1.0),
            emission_strength=2.6,
        )
        syn_m = _pbr_mat(
            bpy,
            "SynapseCyan",
            color=(0.16, 0.86, 0.98, 1.0),
            roughness=0.15,
            emission=(0.16, 0.88, 1.0, 1.0),
            emission_strength=3.8,
        )

        bpy.ops.mesh.primitive_uv_sphere_add(segments=48, ring_count=24, radius=1.02)
        outer = bpy.context.active_object
        outer.name = "OuterShell"
        outer.scale = (0.94, 1.14, 0.88)
        _polish_mesh(bpy, outer, cortex_m, bevel_width=0.0)

        bpy.ops.mesh.primitive_uv_sphere_add(radius=0.38, location=(0, 0, -0.05))
        thal = bpy.context.active_object
        thal.name = "Inner_ThalamusCore"
        _polish_mesh(bpy, thal, thalamus_m, bevel_width=0.0)

        bpy.ops.mesh.primitive_ico_sphere_add(
            subdivisions=2, radius=0.22, location=(0.35, 0.28, 0.24)
        )
        syn = bpy.context.active_object
        syn.name = "Inner_SynapseCluster"
        _polish_mesh(bpy, syn, syn_m, bevel_width=0.0)

        bpy.ops.mesh.primitive_torus_add(
            major_radius=0.58, minor_radius=0.04, rotation=(0.65, 0.35, 0.0)
        )
        axon = bpy.context.active_object
        axon.name = "Inner_AxonBridge"
        _polish_mesh(bpy, axon, syn_m, bevel_width=0.0)

        bpy.ops.mesh.primitive_ico_sphere_add(
            subdivisions=2, radius=0.20, location=(-0.38, -0.22, 0.20)
        )
        nodes = bpy.context.active_object
        nodes.name = "Inner_SignalNodes"
        _polish_mesh(bpy, nodes, thalamus_m, bevel_width=0.0)


def export_all_catalog_assets(out_dir: Path) -> dict[str, Any]:
    """Build and export all 8 beveled multi-part `.glb` assemblies + `catalog.json` via `bpy`."""
    import bpy  # type: ignore[import-not-found]

    out_dir.mkdir(parents=True, exist_ok=True)
    for item in ASSET_DEFINITIONS:
        asset_id = str(item["id"])
        glb_path = out_dir / str(item["glb_file"])
        _build_asset_in_bpy(bpy, asset_id)
        bpy.ops.export_scene.gltf(
            filepath=str(glb_path),
            export_format="GLB",
            export_apply=True,
        )
        if not glb_path.is_file() or glb_path.stat().st_size == 0:
            raise RuntimeError(f"Failed to export multi-part GLB: {glb_path}")
        os.chmod(glb_path, 0o644)

    return build_catalog_manifest(out_dir, require_files=True)


def _parse_cli_out_dir(argv: list[str]) -> Path:
    tail = argv[argv.index("--") + 1 :] if "--" in argv else argv[1:]
    return Path(tail[0]) if tail else Path("/opt/assets-3d")


if __name__ == "__main__":
    target_dir = _parse_cli_out_dir(sys.argv)
    export_all_catalog_assets(target_dir)
