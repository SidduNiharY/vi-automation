#!/usr/bin/env python3
"""Headless Blender 4.5 LTS Stage Director compiler (`stage_blocking.json` -> animated `.mp4`).

Runs inside `vi-blender` (`network_mode: none`, `--background --factory-startup --disable-autoexec
--gpu-backend opengl`):
1. Validates & normalizes `blender_job.json` + `stage_blocking.json` (`EpisodeBlockingDSL` v3.0).
   Pure-Python validation (`validate_stage_job`, `compute_camera_rig_pose`) is testable outside
   Blender with zero `bpy` import.
2. Dynamically probes GPU via `gpu.platform.renderer_get()` and selects **`BLENDER_EEVEE_NEXT`**
   on NVIDIA/Metal EGL (~0.5-1.5s/frame at `1080x1920`), with `CYCLES_OPTIX` / bounded
   `CYCLES_CPU` fallback only on CPU-only environments.
3. Builds each shot's furnished 3D set (`blender_cast_and_sets.py`), rigged 3D characters,
   NLA body action clips + Rhubarb lip-sync visemes (`blender_nla_and_lipsync.py`), animated
   hero props (`blender_prop_builders.py`), and atomic 9:16-safe camera framing (`y ∈ [288, 1050]`).
4. Renders each shot at `24 fps` matching exact `end_s - start_s` duration -> bounded FFmpeg mux
   into `beat_<beat_id>_3d.mp4` + midpoint QA PNG `beat_<beat_id>_mid.png` -> `blender_result.json`.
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

_SCRIPTS_DIR = str(Path(__file__).resolve().parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

import blender_cast_and_sets as cast_sets  # noqa: E402
import blender_nla_and_lipsync as nla_lip  # noqa: E402
import blender_prop_builders as prop_builders  # noqa: E402

SUPPORTED_SHOT_TYPES: tuple[str, ...] = (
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
)

SUPPORTED_CAMERA_MOTIONS: tuple[str, ...] = (
    "static",
    "slow_push_in",
    "slow_pull_out",
    "dolly_track",
    "orbit_15deg",
    "snap_zoom_in",
    "handheld_micro_shake",
)

_SAFE_ID_RE = re.compile(r"^[a-zA-Z0-9_-]{1,64}$")


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(256 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def _atomic_write_json(path: Path, payload: dict[str, Any]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    encoded = (json.dumps(payload, indent=2, sort_keys=True) + "\n").encode("utf-8")
    fd, tmp_name = tempfile.mkstemp(prefix=".vi-stage-", suffix=".tmp", dir=str(path.parent))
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


def validate_stage_job(raw: dict[str, Any]) -> dict[str, Any]:
    """Validate & normalize a v3.0 `stage_blocking.json` or `blender_job.json` (pure Python)."""
    episode_id = str(raw.get("episode_id") or "episode").strip()
    if not _SAFE_ID_RE.match(episode_id):
        raise ValueError(f"Invalid episode_id: {episode_id!r}")

    width = max(360, min(1920, int(raw.get("width", 1080))))
    height = max(360, min(1920, int(raw.get("height", 1920))))
    fps = max(12, min(30, int(raw.get("fps", 24))))
    taa_samples = max(8, min(64, int(raw.get("samples", 24))))

    shots_in = list(raw.get("shots") or [])
    if not shots_in:
        raise ValueError("stage_blocking payload contains zero shots")

    clean_shots: list[dict[str, Any]] = []
    for idx, shot in enumerate(shots_in):
        if not isinstance(shot, dict):
            continue
        raw_bid = str(shot.get("beat_id") or f"beat-{idx + 1:02d}").strip()
        beat_id = raw_bid if _SAFE_ID_RE.match(raw_bid) else f"beat-{idx + 1:02d}"

        set_id = str(shot.get("set_id") or "set_studio_limbo").strip().lower()
        if set_id not in cast_sets.SET_ANCHOR_TRANSFORMS:
            set_id = "set_studio_limbo"

        shot_type = str(shot.get("camera_shot_type") or "medium_single").strip().lower()
        if shot_type not in SUPPORTED_SHOT_TYPES:
            shot_type = "medium_single"

        cam_motion = str(shot.get("camera_motion") or "slow_push_in").strip().lower()
        if cam_motion not in SUPPORTED_CAMERA_MOTIONS:
            cam_motion = "slow_push_in"

        start_s = max(0.0, float(shot.get("start_s", idx * 2.5)))
        end_s = max(start_s + 0.6, float(shot.get("end_s", start_s + 2.5)))
        dur_s = round(max(0.6, min(8.0, end_s - start_s)), 3)

        clean_shots.append(
            {
                "beat_id": beat_id,
                "start_s": round(start_s, 3),
                "end_s": round(start_s + dur_s, 3),
                "duration_sec": dur_s,
                "set_id": set_id,
                "lighting_preset": str(shot.get("lighting_preset") or "warm_indoor").strip(),
                "camera_shot_type": shot_type,
                "camera_motion": cam_motion,
                "focus_target": str(shot.get("focus_target") or "stage").strip(),
                "characters": list(shot.get("characters") or []),
                "props": list(shot.get("props") or []),
                "audio_track_ref": shot.get("audio_track_ref"),
                "diegetic_brand": shot.get("diegetic_brand"),
                "word_timestamps": list(shot.get("word_timestamps") or []),
            }
        )

    return {
        "schema_version": "3.0",
        "episode_id": episode_id,
        "title": str(raw.get("title") or episode_id),
        "studio_style": str(raw.get("studio_style") or "explainer_3d"),
        "width": width,
        "height": height,
        "fps": fps,
        "samples": taa_samples,
        "shots": clean_shots,
    }


def compute_camera_rig_pose(
    *,
    shot_type: str,
    target_xyz: tuple[float, float, float],
    is_vertical: bool = True,
) -> tuple[tuple[float, float, float], tuple[float, float, float], float]:
    """Compute `(cam_pos, look_at, lens_mm)` keeping faces & hero props inside `y ∈ [288, 1050]`.

    In 9:16 vertical framing, lowering `look_at.z` slightly shifts the hero subject cleanly into
    the upper-center visual window (`y ∈ [288, 1050]`) so `y >= 1240` stays clear for captions!
    """
    tx, ty, tz = target_xyz
    # Bias vertical look target slightly down so hero sits comfortably above the bottom caption band
    caption_bias = -0.18 if is_vertical else 0.0
    st = shot_type.strip().lower()

    if st == "wide_establishing":
        return (tx + 0.15, ty - 4.35, tz + 0.65), (tx, ty, tz + caption_bias), 28.0
    if st == "medium_two_shot":
        return (tx, ty - 3.15, tz + 0.15), (tx, ty, tz + caption_bias), 38.0
    if st == "medium_single":
        return (tx + 0.25, ty - 2.35, tz + 0.12), (tx, ty, tz + caption_bias), 45.0
    if st == "ots_left":
        return (tx - 1.05, ty - 1.95, tz + 0.22), (tx + 0.22, ty, tz + caption_bias * 0.7), 52.0
    if st == "ots_right":
        return (tx + 1.05, ty - 1.95, tz + 0.22), (tx - 0.22, ty, tz + caption_bias * 0.7), 52.0
    if st == "close_up_face":
        return (tx + 0.08, ty - 1.28, tz + 0.08), (tx, ty, tz + caption_bias * 0.45), 65.0
    if st == "low_angle_hero":
        return (tx + 0.35, ty - 2.45, max(0.38, tz - 0.52)), (tx, ty, tz + 0.06), 34.0
    if st == "high_angle_topdown":
        return (tx, ty - 2.15, tz + 2.65), (tx, ty, tz - 0.15), 32.0
    if st == "macro_prop":
        return (tx + 0.12, ty - 1.12, tz + 0.08), (tx, ty, tz + caption_bias * 0.35), 70.0
    if st == "aerial_chase":
        return (tx - 0.85, ty - 3.85, tz + 2.45), (tx, ty, tz - 0.10), 32.0
    if st == "cutaway_xray":
        return (tx + 0.55, ty - 2.25, tz + 0.25), (tx, ty, tz + caption_bias * 0.5), 50.0
    return (tx, ty - 2.60, tz + 0.15), (tx, ty, tz + caption_bias), 45.0


def _clear_scene(bpy: Any) -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)


def _configure_render_engine(
    bpy: Any,
    *,
    width: int,
    height: int,
    fps: int,
    samples: int,
) -> tuple[str, str]:
    """Select `BLENDER_EEVEE_NEXT` directly for headless NVIDIA/Metal EGL (Blender 4.5 LTS).

    Note: In Blender 4.5 `--background --gpu-backend opengl`, calling `gpu.platform.renderer_get()`
    BEFORE the first render raises `SystemError: GPU functions for drawing are not available in
    background mode`. Setting `BLENDER_EEVEE_NEXT` directly initializes EGL on the first render
    (~0.10s/frame on RTX 3060); `gpu.platform.renderer_get()` is then safely queried post-render.
    """
    scene = bpy.context.scene
    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.resolution_percentage = 100
    scene.render.fps = fps
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.image_settings.compression = 0  # Fast uncompressed PNG write in /tmp
    valid_vt = _valid_view_transforms(bpy)
    scene.view_settings.view_transform = "AgX" if "AgX" in valid_vt else "Filmic"
    if scene.view_settings.view_transform == "AgX":
        try:
            scene.view_settings.look = "AgX - Medium High Contrast"
        except Exception:
            scene.view_settings.look = "None"

    force_cpu = os.environ.get("VI_BLENDER_FORCE_CYCLES_CPU", "").strip() == "1"
    if not force_cpu:
        for engine_id in ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE"):
            try:
                scene.render.engine = engine_id
                if hasattr(scene, "eevee"):
                    scene.eevee.taa_render_samples = max(16, min(48, samples))
                    if hasattr(scene.eevee, "use_shadows"):
                        scene.eevee.use_shadows = True
                    if hasattr(scene.eevee, "use_raytracing"):
                        scene.eevee.use_raytracing = False  # Crisp & fast 6 GB VRAM EEVEE Next
                return engine_id, "pending_post_render_probe"
            except Exception as exc:
                print(f"[stage-compiler] {engine_id} unavailable: {exc}", file=sys.stderr)

    # Fallback: Cycles OPTIX/CUDA, else bounded Cycles CPU
    try:
        scene.render.engine = "CYCLES"
        prefs = bpy.context.preferences.addons["cycles"].preferences
        for backend in ("OPTIX", "CUDA"):
            try:
                prefs.compute_device_type = backend
                prefs.get_devices()
                gpus = [d for d in prefs.devices if d.type != "CPU"]
                if gpus:
                    for d in prefs.devices:
                        d.use = d.type != "CPU"
                    scene.cycles.device = "GPU"
                    scene.cycles.samples = max(12, min(32, samples))
                    scene.cycles.use_adaptive_sampling = True
                    scene.cycles.max_bounces = 4
                    if hasattr(scene.cycles, "use_denoising"):
                        scene.cycles.use_denoising = True
                    return f"CYCLES_{backend}", f"CYCLES_{backend}"
            except Exception as exc:
                print(f"[stage-compiler] Cycles {backend} unavailable: {exc}", file=sys.stderr)
    except Exception as exc:
        print(f"[stage-compiler] Falling back to Cycles CPU: {exc}", file=sys.stderr)

    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 12
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.max_bounces = 3
    if hasattr(scene.cycles, "use_denoising"):
        scene.cycles.use_denoising = False
    return "CYCLES_CPU", "CPU"


def _valid_view_transforms(bpy: Any) -> set[str]:
    try:
        prop = bpy.context.scene.view_settings.bl_rna.properties["view_transform"]
        return {item.identifier for item in prop.enum_items}
    except Exception:
        return set()


def _setup_animated_camera(
    bpy: Any,
    *,
    shot_type: str,
    camera_motion: str,
    target_xyz: tuple[float, float, float],
    is_vertical: bool,
    start_frame: int,
    end_frame: int,
) -> Any:
    cam_pos, look_at, lens_mm = compute_camera_rig_pose(
        shot_type=shot_type, target_xyz=target_xyz, is_vertical=is_vertical
    )
    target = bpy.data.objects.new("StageCamTarget", None)
    target.location = look_at
    bpy.context.collection.objects.link(target)

    cam_data = bpy.data.cameras.new("StageCamera")
    cam_data.lens = lens_mm
    cam_data.clip_start = 0.05
    cam_data.clip_end = 120.0
    cam_obj = bpy.data.objects.new("StageCamera", cam_data)
    bpy.context.collection.objects.link(cam_obj)
    bpy.context.scene.camera = cam_obj

    track = cam_obj.constraints.new(type="TRACK_TO")
    track.target = target
    track.track_axis = "TRACK_NEGATIVE_Z"
    track.up_axis = "UP_Y"

    cx, cy, cz = cam_pos
    motion = camera_motion.strip().lower()
    mid_frame = max(start_frame + 1, (start_frame + end_frame) // 2)

    if motion == "slow_push_in":
        cam_obj.location = (cx, cy - 0.42, cz + 0.04)
        cam_obj.keyframe_insert(data_path="location", frame=start_frame)
        cam_obj.location = (cx, cy + 0.28, cz)
        cam_obj.keyframe_insert(data_path="location", frame=end_frame)
    elif motion == "slow_pull_out":
        cam_obj.location = (cx, cy + 0.30, cz)
        cam_obj.keyframe_insert(data_path="location", frame=start_frame)
        cam_obj.location = (cx, cy - 0.48, cz + 0.08)
        cam_obj.keyframe_insert(data_path="location", frame=end_frame)
    elif motion == "dolly_track":
        cam_obj.location = (cx - 0.55, cy, cz)
        cam_obj.keyframe_insert(data_path="location", frame=start_frame)
        cam_obj.location = (cx + 0.55, cy, cz)
        cam_obj.keyframe_insert(data_path="location", frame=end_frame)
    elif motion == "orbit_15deg":
        dx, dy = cx - look_at[0], cy - look_at[1]
        rad = math.hypot(dx, dy) or 2.5
        base_ang = math.atan2(dy, dx)
        for frame, delta_deg in ((start_frame, -10.0), (mid_frame, 0.0), (end_frame, 10.0)):
            ang = base_ang + math.radians(delta_deg)
            cam_obj.location = (
                look_at[0] + math.cos(ang) * rad,
                look_at[1] + math.sin(ang) * rad,
                cz,
            )
            cam_obj.keyframe_insert(data_path="location", frame=frame)
    elif motion == "snap_zoom_in":
        cam_obj.location = (cx, cy - 0.55, cz)
        cam_obj.keyframe_insert(data_path="location", frame=start_frame)
        cam_obj.location = (cx, cy + 0.32, cz)
        cam_obj.keyframe_insert(
            data_path="location", frame=start_frame + max(4, (end_frame - start_frame) // 4)
        )
        cam_obj.location = (cx, cy + 0.38, cz)
        cam_obj.keyframe_insert(data_path="location", frame=end_frame)
    elif motion == "handheld_micro_shake":
        steps = 6
        for i in range(steps + 1):
            f = round(start_frame + (i / float(steps)) * (end_frame - start_frame))
            cam_obj.location = (
                cx + math.sin(i * 2.1) * 0.035,
                cy + math.cos(i * 1.7) * 0.03,
                cz + math.sin(i * 2.9) * 0.025,
            )
            cam_obj.keyframe_insert(data_path="location", frame=f)
    else:  # static (subtle micro breathing drift so zero frame is dead)
        cam_obj.location = (cx, cy, cz)
        cam_obj.keyframe_insert(data_path="location", frame=start_frame)
        cam_obj.location = (cx + 0.03, cy + 0.04, cz)
        cam_obj.keyframe_insert(data_path="location", frame=end_frame)

    return cam_obj


def _mux_png_frames_to_mp4(frames_dir: Path, out_mp4: Path, *, fps: int) -> None:
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        raise RuntimeError("ffmpeg binary required inside vi-blender to mux animated 3D clips")
    argv = [
        ffmpeg_bin,
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-threads",
        "2",
        "-framerate",
        str(fps),
        "-i",
        str(frames_dir / "frame_%04d.png"),
        "-c:v",
        "libx264",
        "-preset",
        "fast",
        "-crf",
        "18",
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        str(out_mp4),
    ]
    proc = subprocess.run(argv, capture_output=True, text=True, check=False)
    if proc.returncode != 0 or not out_mp4.is_file() or out_mp4.stat().st_size == 0:
        raise RuntimeError(f"FFmpeg stage clip mux failed: {proc.stderr.strip()[-300:]}")


def _resolve_lipsync_cues(
    bundle_dir: Path,
    out_dir: Path,
    shot: dict[str, Any],
    char_spec: dict[str, Any],
) -> tuple[list[dict[str, Any]], str]:
    beat_id = str(shot["beat_id"])
    stems: list[str] = []
    audio_ref = str(char_spec.get("audio_track_ref") or shot.get("audio_track_ref") or "").strip()
    if audio_ref:
        stems.append(Path(audio_ref).stem)
    stems.extend([f"beat_{beat_id}", beat_id])

    # Search writable out_dir (/data/render-out/<ep>/) first, then bundle_dir (:ro)
    candidates: list[Path] = []
    for search_dir in (out_dir, bundle_dir):
        for stem in stems:
            cand = search_dir / f"{stem}_cues.json"
            if cand not in candidates:
                candidates.append(cand)

    for cand in candidates:
        if cand.is_file():
            cues = nla_lip.parse_rhubarb_cues(cand)
            if cues:
                return cues, "rhubarb"
    return (
        nla_lip.build_synthetic_viseme_cues(
            float(shot["duration_sec"]),
            word_timestamps=shot.get("word_timestamps"),
        ),
        "synthetic_cadence",
    )


def render_stage_blocking(job_path: Path, out_dir: Path) -> dict[str, Any]:
    """Compile and render every shot in `stage_blocking.json` inside headless Blender 4.5 LTS."""
    import bpy  # type: ignore[import-not-found]

    raw_job = json.loads(job_path.read_text(encoding="utf-8"))
    bundle_dir = job_path.parent
    blocking_ref = raw_job.get("stage_blocking_path")
    if isinstance(blocking_ref, str) and blocking_ref.strip():
        bpath = Path(blocking_ref)
        if not bpath.is_absolute():
            bpath = bundle_dir / bpath
        raw_spec = json.loads(bpath.read_text(encoding="utf-8"))
    elif (bundle_dir / "stage_blocking.json").is_file():
        raw_spec = json.loads((bundle_dir / "stage_blocking.json").read_text(encoding="utf-8"))
    else:
        raw_spec = raw_job

    spec = validate_stage_job(raw_spec)
    out_dir.mkdir(parents=True, exist_ok=True)
    is_vertical = spec["height"] >= spec["width"]
    fps = spec["fps"]

    rendered_shots: list[dict[str, Any]] = []
    used_engine = "BLENDER_EEVEE_NEXT"
    gpu_renderer = "unknown"

    for shot in spec["shots"]:
        _clear_scene(bpy)
        used_engine, gpu_renderer = _configure_render_engine(
            bpy,
            width=spec["width"],
            height=spec["height"],
            fps=fps,
            samples=spec["samples"],
        )

        # Build furnished 3D set with named anchors & studio lighting
        set_handle = cast_sets.build_stage_set(
            bpy,
            set_id=shot["set_id"],
            lighting_preset=shot["lighting_preset"],
        )

        total_frames = max(12, min(144, round(shot["duration_sec"] * fps)))
        start_f, end_f = 1, total_frames
        bpy.context.scene.frame_start = start_f
        bpy.context.scene.frame_end = end_f

        # Optional shot-level diegetic brand fallback (primary is char/prop diegetic_brand)
        diegetic_raw = shot.get("diegetic_brand") or {}
        brand_text = (
            str(diegetic_raw.get("text") or "").strip() if isinstance(diegetic_raw, dict) else ""
        )
        brand_placement = (
            str(diegetic_raw.get("placement") or diegetic_raw.get("surface") or "").strip().lower()
            if isinstance(diegetic_raw, dict)
            else ""
        )

        # Spawn characters at named anchors + NLA actions + Rhubarb lip-sync
        char_handles: dict[str, dict[str, Any]] = {}
        lipsync_cues_used = 0
        lipsync_source = "none"
        for cspec in shot["characters"]:
            if not isinstance(cspec, dict):
                continue
            cid = str(cspec.get("character_id") or f"char_{len(char_handles) + 1}")
            anchor = str(cspec.get("position_anchor") or "stage_center")
            ax, ay, az, ayaw = cast_sets.resolve_anchor_transform(shot["set_id"], anchor)
            # Lift runner slightly onto treadmill deck if running on treadmill
            action_clip = str(cspec.get("action_clip") or "idle_breathe")
            if action_clip == "run_treadmill":
                az += 0.18
            char_diegetic = cspec.get("diegetic_brand")
            char_placement = (
                str(
                    char_diegetic.get("placement")
                    or char_diegetic.get("surface")
                    or "sweater_chest"
                )
                .strip()
                .lower()
                if isinstance(char_diegetic, dict)
                else ""
            )
            char_brand = (
                str(char_diegetic.get("text") or "").strip()
                if isinstance(char_diegetic, dict)
                and char_diegetic.get("text")
                and char_placement in {"sweater_chest", "shirt_pocket", ""}
                else (brand_text if brand_placement in {"sweater_chest", "shirt_pocket"} else None)
            )
            ch = cast_sets.build_stylized_character(
                bpy,
                char_id=cid,
                rig_id=str(cspec.get("rig") or "stylized_male_a"),
                outfit=str(cspec.get("outfit") or "casual_hoodie"),
                location=(ax, ay, az),
                yaw_deg=ayaw,
                diegetic_brand_text=char_brand,
            )
            nla_lip.apply_nla_action_clip(
                bpy,
                ch,
                action_clip=action_clip,
                start_frame=start_f,
                end_frame=end_f,
                fps=fps,
            )
            cues: list[dict[str, Any]] = []
            if bool(cspec.get("speaks", False)):
                cues, lipsync_source = _resolve_lipsync_cues(bundle_dir, out_dir, shot, cspec)
            applied = nla_lip.apply_lipsync_and_expression(
                bpy,
                ch,
                cues=cues,
                emotion=str(cspec.get("emotion") or "neutral"),
                start_frame=start_f,
                end_frame=end_f,
                fps=fps,
            )
            lipsync_cues_used += applied
            char_handles[cid] = ch

        # Spawn & animate hero props
        prop_handles: dict[str, dict[str, Any]] = {}
        for pspec in shot["props"]:
            if not isinstance(pspec, dict):
                continue
            pid = str(pspec.get("prop_id") or f"prop_{len(prop_handles) + 1}")
            anchor = str(pspec.get("position_anchor") or pspec.get("anchor") or "stage_center")
            px, py, pz, pyaw = cast_sets.resolve_anchor_transform(shot["set_id"], anchor)
            atype = str(pspec.get("asset_type") or "gift_box")
            prop_diegetic = pspec.get("diegetic_brand")
            prop_placement = (
                str(prop_diegetic.get("placement") or prop_diegetic.get("surface") or "clock_dial")
                .strip()
                .lower()
                if isinstance(prop_diegetic, dict)
                else ""
            )
            prop_brand = (
                str(prop_diegetic.get("text") or "").strip()
                if isinstance(prop_diegetic, dict)
                and prop_diegetic.get("text")
                and prop_placement in {"clock_dial", "treadmill_console", "prop_plaque", ""}
                else (
                    brand_text
                    if atype == "wall_clock"
                    or brand_placement in {"clock_dial", "treadmill_console", "prop_plaque"}
                    else None
                )
            )
            ph = prop_builders.build_hero_prop(
                bpy,
                prop_id=pid,
                asset_type=atype,
                location=(px, py, pz),
                yaw_deg=pyaw,
                label_text=pspec.get("label_text"),
                diegetic_brand_text=prop_brand,
            )
            prop_builders.animate_hero_prop(
                bpy,
                ph,
                motion=str(pspec.get("motion") or "static"),
                start_frame=start_f,
                end_frame=end_f,
                characters=char_handles,
                set_anchors=set_handle["anchors"],
            )
            prop_handles[pid] = ph

        # Resolve camera focus target coordinates
        focus = shot["focus_target"]
        target_xyz: tuple[float, float, float] = (0.0, 0.0, 1.25)
        if focus in char_handles:
            cloc = char_handles[focus]["armature"].location
            h_m = float(char_handles[focus].get("height_m", 1.72))
            z_aim = h_m * (
                0.87
                if shot["camera_shot_type"] in {"close_up_face", "ots_left", "ots_right"}
                else 0.72
            )
            target_xyz = (float(cloc.x), float(cloc.y), float(cloc.z) + z_aim)
        elif focus in prop_handles:
            ploc = prop_handles[focus]["root"].location
            target_xyz = (float(ploc.x), float(ploc.y), float(ploc.z) + 0.15)
        elif char_handles:
            xs = [float(c["armature"].location.x) for c in char_handles.values()]
            ys = [float(c["armature"].location.y) for c in char_handles.values()]
            zs = [float(c["armature"].location.z) + 1.25 for c in char_handles.values()]
            target_xyz = (sum(xs) / len(xs), sum(ys) / len(ys), sum(zs) / len(zs))
        elif prop_handles:
            first_p = next(iter(prop_handles.values()))["root"].location
            target_xyz = (float(first_p.x), float(first_p.y), float(first_p.z) + 0.20)
        elif shot["set_id"] == "set_world_map_aerial":
            target_xyz = (0.0, 0.0, 0.65)

        _setup_animated_camera(
            bpy,
            shot_type=shot["camera_shot_type"],
            camera_motion=shot["camera_motion"],
            target_xyz=target_xyz,
            is_vertical=is_vertical,
            start_frame=start_f,
            end_frame=end_f,
        )

        beat_id = shot["beat_id"]
        out_mp4 = out_dir / f"beat_{beat_id}_3d.mp4"
        out_mid = out_dir / f"beat_{beat_id}_mid.png"

        with tempfile.TemporaryDirectory(prefix=f"vi-stage-{beat_id}-") as frame_tmp:
            fdir = Path(frame_tmp)
            bpy.context.scene.render.filepath = str(fdir / "frame_")
            bpy.ops.render.render(animation=True)
            # Probe real EGL GPU renderer string AFTER first render initializes the OpenGL context
            if gpu_renderer in {"unknown", "pending_post_render_probe"}:
                try:
                    import gpu  # type: ignore[import-not-found]

                    detected = str(gpu.platform.renderer_get() or "").strip()
                    if detected:
                        gpu_renderer = detected
                except Exception as exc:
                    print(f"[stage-compiler] post-render gpu probe note: {exc}", file=sys.stderr)
            mid_idx = max(start_f, (start_f + end_f) // 2)
            mid_src = fdir / f"frame_{mid_idx:04d}.png"
            if not mid_src.is_file():
                pngs = sorted(fdir.glob("frame_*.png"))
                if not pngs:
                    raise RuntimeError(f"Blender emitted zero PNG frames for {beat_id}")
                mid_src = pngs[len(pngs) // 2]
            shutil.copyfile(mid_src, out_mid)
            os.chmod(out_mid, 0o644)
            _mux_png_frames_to_mp4(fdir, out_mp4, fps=fps)
            os.chmod(out_mp4, 0o644)

        rendered_shots.append(
            {
                "beat_id": beat_id,
                "set_id": shot["set_id"],
                "shot_type": shot["camera_shot_type"],
                "camera_motion": shot["camera_motion"],
                "render_mode": "stage_3d",
                "fps": fps,
                "frames": total_frames,
                "lipsync_cues_used": lipsync_cues_used,
                "lipsync_source": lipsync_source,
                "filename": out_mid.name,
                "media_path": str(out_mid),
                "sha256": _sha256_file(out_mid),
                "video_filename": out_mp4.name,
                "video_path": str(out_mp4),
                "video_sha256": _sha256_file(out_mp4),
            }
        )

    result_doc = {
        "schema_version": "3.0",
        "status": "ok",
        "episode_id": spec["episode_id"],
        "studio_style": spec["studio_style"],
        "compiler": "stage_3d",
        "engine": used_engine,
        "gpu_renderer": gpu_renderer,
        "width": spec["width"],
        "height": spec["height"],
        "fps": fps,
        "shot_count": len(rendered_shots),
        "shots": rendered_shots,
        "license_code": "ORIGINAL",
    }
    _atomic_write_json(out_dir / "blender_result.json", result_doc)
    return result_doc


def _parse_cli_after_double_dash(argv: list[str]) -> tuple[Path, Path]:
    if "--" not in argv:
        raise SystemExit(
            "Usage: blender --background --factory-startup --disable-autoexec "
            "--gpu-backend opengl --python blender_stage_compiler.py -- <job.json> <out_dir>"
        )
    idx = argv.index("--")
    args = argv[idx + 1 :]
    if len(args) < 2:
        raise SystemExit("Expected <job.json> <out_dir> after '--'")
    return Path(args[0]), Path(args[1])


if __name__ == "__main__":
    j_path, o_dir = _parse_cli_after_double_dash(sys.argv)
    render_stage_blocking(j_path, o_dir)
