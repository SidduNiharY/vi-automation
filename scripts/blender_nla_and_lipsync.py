#!/usr/bin/env python3
"""Deterministic NLA body action composer & Rhubarb Lip Sync driver (Phase 14).

Exports pure-Python Rhubarb cue parsing (`parse_rhubarb_cues`, `VISEME_MOUTH_PROFILES`,
`EMOTION_BROW_PROFILES`, `SUPPORTED_ACTION_CLIPS`) testable outside Blender, plus `bpy`
drivers pushing NLA tracks (`blend_type='MIX'`, `use_auto_blend=True`,
`extrapolation='HOLD_FORWARD'`) and 2-frame smooth mouth viseme + procedural eye-blink
+ emotion eyebrow animations onto any character created by `blender_cast_and_sets.py`.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

SUPPORTED_ACTION_CLIPS: tuple[str, ...] = (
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
)

# Preston Blair / Rhubarb extended viseme mouth scale `(scale_x, scale_y, scale_z)` profiles
VISEME_MOUTH_PROFILES: dict[str, tuple[float, float, float]] = {
    "A": (0.88, 0.70, 0.28),  # Closed lips (M, B, P)
    "B": (1.02, 0.90, 0.58),  # Slightly parted teeth (K, S, T)
    "C": (1.08, 1.00, 1.15),  # Open vowel (EH, AE)
    "D": (1.16, 1.05, 1.65),  # Wide open (AA)
    "E": (0.84, 1.05, 1.18),  # Rounded mid (AO, ER)
    "F": (0.94, 0.85, 0.42),  # Lower lip under teeth (F, V)
    "G": (0.98, 0.95, 0.72),  # Tongue / L
    "H": (0.70, 1.12, 0.92),  # Tight pursed O / W / OO
    "X": (0.92, 0.80, 0.30),  # Rest silence
}

# Eyebrow emotion offsets `(z_offset_m, tilt_deg)` applied to Brow_L / Brow_R
EMOTION_BROW_PROFILES: dict[str, tuple[float, float]] = {
    "neutral": (0.0, 0.0),
    "curious": (0.010, 10.0),
    "happy": (0.008, 6.0),
    "worried": (0.006, -12.0),
    "shocked": (0.018, 14.0),
    "determined": (-0.007, -14.0),
}


def parse_rhubarb_cues(
    source: Path | dict[str, Any] | list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Parse Rhubarb Lip Sync JSON (`mouthCues`) into normalized `[{start, end, viseme}]`."""
    raw: Any = source
    if isinstance(source, Path):
        if not source.is_file():
            return []
        raw = json.loads(source.read_text(encoding="utf-8"))

    cues_raw = raw.get("mouthCues", []) if isinstance(raw, dict) else raw
    if not isinstance(cues_raw, list):
        return []

    parsed: list[dict[str, Any]] = []
    for item in cues_raw:
        if not isinstance(item, dict):
            continue
        vis = str(item.get("value") or item.get("viseme") or "X").strip().upper()
        if vis not in VISEME_MOUTH_PROFILES:
            vis = "X"
        try:
            start_s = max(0.0, float(item.get("start", 0.0)))
            end_s = max(start_s + 0.02, float(item.get("end", start_s + 0.08)))
        except (TypeError, ValueError):
            continue
        parsed.append({"start": round(start_s, 4), "end": round(end_s, 4), "viseme": vis})
    return parsed


def build_synthetic_viseme_cues(
    duration_sec: float,
    *,
    word_timestamps: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Generate clean speech-cadence viseme cues when Rhubarb JSON is absent (unit/dev fallback)."""
    dur = max(0.3, float(duration_sec))
    cycle = ("B", "D", "C", "E", "A", "H", "C", "F")
    cues: list[dict[str, Any]] = []
    if word_timestamps:
        base_ms = int(word_timestamps[0].get("start_ms", 0))
        for idx, wt in enumerate(word_timestamps):
            s = max(0.0, (int(wt.get("start_ms", base_ms)) - base_ms) / 1000.0)
            e = max(s + 0.08, (int(wt.get("end_ms", base_ms + 120)) - base_ms) / 1000.0)
            mid = (s + e) / 2.0
            cues.append(
                {"start": round(s, 3), "end": round(mid, 3), "viseme": cycle[idx % len(cycle)]}
            )
            cues.append(
                {
                    "start": round(mid, 3),
                    "end": round(e, 3),
                    "viseme": cycle[(idx + 3) % len(cycle)],
                }
            )
        return cues

    step = 0.14
    t = 0.0
    idx = 0
    while t < dur:
        cues.append(
            {
                "start": round(t, 3),
                "end": round(min(dur, t + step), 3),
                "viseme": cycle[idx % len(cycle)],
            }
        )
        t += step
        idx += 1
    cues.append({"start": round(dur, 3), "end": round(dur + 0.08, 3), "viseme": "X"})
    return cues


def _set_pose_rot(
    armature: Any,
    bone_name: str,
    rot_deg: tuple[float, float, float],
    frame: int,
) -> None:
    pbone = armature.pose.bones.get(bone_name)
    if pbone is None:
        return
    pbone.rotation_mode = "XYZ"
    pbone.rotation_euler = tuple(math.radians(a) for a in rot_deg)
    pbone.keyframe_insert(data_path="rotation_euler", frame=frame)


def _set_pose_loc(
    armature: Any,
    bone_name: str,
    loc: tuple[float, float, float],
    frame: int,
) -> None:
    pbone = armature.pose.bones.get(bone_name)
    if pbone is None:
        return
    pbone.location = loc
    pbone.keyframe_insert(data_path="location", frame=frame)


def apply_nla_action_clip(
    bpy: Any,
    char_handle: dict[str, Any],
    *,
    action_clip: str,
    start_frame: int,
    end_frame: int,
    fps: int = 24,
) -> str:
    """Create a deterministic pose action for `action_clip` and push it onto an NLA track."""
    armature = char_handle.get("armature")
    if armature is None or armature.type != "ARMATURE":
        return "none"

    clip = action_clip.strip().lower()
    if clip not in SUPPORTED_ACTION_CLIPS:
        clip = "idle_breathe"

    if armature.animation_data is None:
        armature.animation_data_create()

    action_name = f"{char_handle['char_id']}_{clip}_{start_frame}"
    action = bpy.data.actions.new(name=action_name)
    armature.animation_data.action = action

    span = max(8, end_frame - start_frame)
    mid = start_frame + span // 2

    # Base breathing posture across all clips
    _set_pose_rot(armature, "Spine", (0.0, 0.0, 0.0), start_frame)
    _set_pose_rot(armature, "Spine", (2.5, 0.0, 0.0), mid)
    _set_pose_rot(armature, "Spine", (0.0, 0.0, 0.0), end_frame)

    if clip == "idle_breathe":
        for f, arm_a, head_y in ((start_frame, 6.0, -3.0), (mid, 9.0, 3.0), (end_frame, 6.0, -2.0)):
            _set_pose_rot(armature, "UpperArm_L", (arm_a, 0.0, 8.0), f)
            _set_pose_rot(armature, "UpperArm_R", (arm_a, 0.0, -8.0), f)
            _set_pose_rot(armature, "Head", (2.0, 0.0, head_y), f)

    elif clip in {"talk_gesture_calm", "talk_emphatic"}:
        amp = 26.0 if clip == "talk_emphatic" else 14.0
        steps = max(4, span // 8)
        for i in range(steps + 1):
            f = round(start_frame + (i / float(steps)) * span)
            phase = math.sin(i * 1.45)
            _set_pose_rot(armature, "UpperArm_R", (-28.0 - amp * phase, 0.0, -14.0), f)
            _set_pose_rot(armature, "Forearm_R", (-46.0 - 16.0 * phase, 0.0, 12.0), f)
            _set_pose_rot(armature, "UpperArm_L", (-18.0 + (amp * 0.6) * phase, 0.0, 12.0), f)
            _set_pose_rot(armature, "Forearm_L", (-35.0 + 12.0 * phase, 0.0, -10.0), f)
            _set_pose_rot(armature, "Head", (4.0 * phase, 0.0, 7.0 * math.cos(i * 1.1)), f)

    elif clip == "hand_over_object":
        for f, reach, forearm in (
            (start_frame, -22.0, -52.0),
            (mid, -62.0, -22.0),
            (end_frame, -34.0, -35.0),
        ):
            _set_pose_rot(armature, "UpperArm_R", (reach, 0.0, -10.0), f)
            _set_pose_rot(armature, "Forearm_R", (forearm, 0.0, 16.0), f)
            _set_pose_rot(armature, "UpperArm_L", (reach * 0.7, 0.0, 12.0), f)
            _set_pose_rot(armature, "Chest", (6.0 if f == mid else 0.0, 0.0, -8.0), f)

    elif clip == "receive_object":
        for f, reach, forearm in (
            (start_frame, -18.0, -36.0),
            (mid, -56.0, -26.0),
            (end_frame, -30.0, -68.0),
        ):
            _set_pose_rot(armature, "UpperArm_R", (reach, 0.0, -14.0), f)
            _set_pose_rot(armature, "Forearm_R", (forearm, 0.0, 18.0), f)
            _set_pose_rot(armature, "UpperArm_L", (reach, 0.0, 14.0), f)
            _set_pose_rot(armature, "Forearm_L", (forearm, 0.0, -18.0), f)
            _set_pose_rot(armature, "Head", (-6.0 if f == end_frame else 2.0, 0.0, 0.0), f)

    elif clip == "run_treadmill":
        # Energetic 2.5 Hz running stride cycle with hip bounce + opposite arm/leg swing
        cycles = max(2, round((span / float(max(1, fps))) * 2.4))
        steps = cycles * 4
        for i in range(steps + 1):
            f = round(start_frame + (i / float(steps)) * span)
            ang = i * (math.pi / 2.0)
            s = math.sin(ang)
            c = math.cos(ang)
            _set_pose_loc(armature, "Hips", (0.0, 0.0, 0.055 * abs(s)), f)
            _set_pose_rot(armature, "Spine", (10.0, 0.0, 6.0 * s), f)
            _set_pose_rot(armature, "Thigh_L", (42.0 * s, 0.0, 0.0), f)
            _set_pose_rot(armature, "Shin_L", (max(0.0, -58.0 * c) * -1.0, 0.0, 0.0), f)
            _set_pose_rot(armature, "Thigh_R", (-42.0 * s, 0.0, 0.0), f)
            _set_pose_rot(armature, "Shin_R", (max(0.0, 58.0 * c) * -1.0, 0.0, 0.0), f)
            _set_pose_rot(armature, "UpperArm_L", (-44.0 * s, 0.0, 8.0), f)
            _set_pose_rot(armature, "Forearm_L", (-78.0, 0.0, 0.0), f)
            _set_pose_rot(armature, "UpperArm_R", (44.0 * s, 0.0, -8.0), f)
            _set_pose_rot(armature, "Forearm_R", (-78.0, 0.0, 0.0), f)

    elif clip == "celebrate_arms_up":
        for f, arm_x, z_hop in (
            (start_frame, -28.0, 0.0),
            (mid, -155.0, 0.14),
            (end_frame, -142.0, 0.02),
        ):
            _set_pose_loc(armature, "Hips", (0.0, 0.0, z_hop), f)
            _set_pose_rot(armature, "UpperArm_L", (arm_x, 0.0, 26.0), f)
            _set_pose_rot(armature, "UpperArm_R", (arm_x, 0.0, -26.0), f)
            _set_pose_rot(armature, "Forearm_L", (-18.0, 0.0, 0.0), f)
            _set_pose_rot(armature, "Forearm_R", (-18.0, 0.0, 0.0), f)
            _set_pose_rot(armature, "Head", (-12.0 if f >= mid else 0.0, 0.0, 0.0), f)

    elif clip == "point_at_target":
        for f, lift in ((start_frame, -20.0), (mid, -86.0), (end_frame, -78.0)):
            _set_pose_rot(armature, "UpperArm_R", (lift, 0.0, -8.0), f)
            _set_pose_rot(armature, "Forearm_R", (-12.0, 0.0, 0.0), f)
            _set_pose_rot(armature, "Head", (-4.0, 0.0, -10.0), f)

    elif clip == "react_shock":
        for f, lean, hands in (
            (start_frame, 0.0, -16.0),
            (start_frame + max(3, span // 4), -12.0, -92.0),
            (end_frame, -8.0, -76.0),
        ):
            _set_pose_rot(armature, "Spine", (lean, 0.0, 0.0), f)
            _set_pose_rot(armature, "UpperArm_L", (hands, 0.0, 24.0), f)
            _set_pose_rot(armature, "UpperArm_R", (hands, 0.0, -24.0), f)
            _set_pose_rot(armature, "Forearm_L", (-72.0, 0.0, -22.0), f)
            _set_pose_rot(armature, "Forearm_R", (-72.0, 0.0, 22.0), f)

    elif clip == "nod_agree":
        for idx, pitch in enumerate((0.0, 14.0, -4.0, 12.0, 0.0)):
            f = round(start_frame + (idx / 4.0) * span)
            _set_pose_rot(armature, "Head", (pitch, 0.0, 0.0), f)

    elif clip == "walk_in":
        base_x, base_y, base_z = armature.location
        armature.location = (base_x - 0.55, base_y + 0.35, base_z)
        armature.keyframe_insert(data_path="location", frame=start_frame)
        armature.location = (base_x, base_y, base_z)
        armature.keyframe_insert(data_path="location", frame=end_frame)
        for idx in range(5):
            f = round(start_frame + (idx / 4.0) * span)
            s = math.sin(idx * math.pi * 0.75)
            _set_pose_rot(armature, "Thigh_L", (24.0 * s, 0.0, 0.0), f)
            _set_pose_rot(armature, "Thigh_R", (-24.0 * s, 0.0, 0.0), f)
            _set_pose_rot(armature, "UpperArm_L", (-18.0 * s, 0.0, 8.0), f)
            _set_pose_rot(armature, "UpperArm_R", (18.0 * s, 0.0, -8.0), f)

    # Push action onto a dedicated NLA track with Blender 4.5 Slotted Action binding!
    active_slot = getattr(armature.animation_data, "action_slot", None)
    track = armature.animation_data.nla_tracks.new()
    track.name = f"Track_{clip}"
    strip = track.strips.new(name=action_name, start=start_frame, action=action)
    if hasattr(strip, "action_slot"):
        if active_slot is not None:
            strip.action_slot = active_slot
        else:
            slots = getattr(action, "slots", None)
            if slots and len(slots) > 0:
                strip.action_slot = slots[0]
    strip.blend_type = "COMBINE"
    strip.use_auto_blend = True
    strip.extrapolation = "HOLD_FORWARD"
    armature.animation_data.action = None
    return clip


def apply_lipsync_and_expression(
    bpy: Any,
    char_handle: dict[str, Any],
    *,
    cues: list[dict[str, Any]],
    emotion: str = "neutral",
    start_frame: int = 1,
    end_frame: int = 60,
    fps: int = 24,
) -> int:
    """Drive jaw/mouth visemes, procedural eye blinks (every 3.0s) & emotion eyebrows."""
    jaw = char_handle.get("jaw_obj")
    lid_l = char_handle.get("lid_l")
    lid_r = char_handle.get("lid_r")
    brow_l = char_handle.get("brow_l")
    brow_r = char_handle.get("brow_r")

    # 1. Eyebrow emotion posture (upright armature space: +Z up, -Y forward)
    emo = emotion.strip().lower()
    dz, tilt_deg = EMOTION_BROW_PROFILES.get(emo, (0.0, 0.0))
    for brow, sign in ((brow_l, 1.0), (brow_r, -1.0)):
        if brow is None:
            continue
        bx, by, bz = brow.location
        brow.location = (bx, by, bz + dz)
        brow.rotation_euler = (0.0, math.radians(tilt_deg * sign), 0.0)
        brow.keyframe_insert(data_path="location", frame=start_frame)
        brow.keyframe_insert(data_path="rotation_euler", frame=start_frame)

    # 2. Procedural eye blinks every ~3.0s (72 frames @ 24fps)
    blink_period = max(24, round(3.0 * fps))
    for lid in (lid_l, lid_r):
        if lid is None:
            continue
        lid.scale = (1.0, 1.0, 1.0)
        lid.keyframe_insert(data_path="scale", frame=start_frame)
        bf = start_frame + max(12, blink_period // 2)
        while bf < end_frame - 4:
            lid.scale = (1.0, 1.0, 1.0)
            lid.keyframe_insert(data_path="scale", frame=bf - 2)
            lid.scale = (1.0, 1.0, 2.5)
            lid.keyframe_insert(data_path="scale", frame=bf)
            lid.scale = (1.0, 1.0, 1.0)
            lid.keyframe_insert(data_path="scale", frame=bf + 2)
            bf += blink_period

    # 3. Rhubarb viseme keyframes (2-frame smooth hold/transition)
    applied = 0
    if jaw is not None:
        jaw.scale = VISEME_MOUTH_PROFILES["X"]
        jaw.keyframe_insert(data_path="scale", frame=start_frame)
        for cue in cues:
            vis = str(cue.get("viseme") or "X").upper()
            sx, sy, sz = VISEME_MOUTH_PROFILES.get(vis, VISEME_MOUTH_PROFILES["X"])
            f_start = start_frame + round(float(cue.get("start", 0.0)) * fps)
            if f_start > end_frame:
                break
            jaw.scale = (sx, sy, sz)
            jaw.keyframe_insert(data_path="scale", frame=max(start_frame, f_start))
            applied += 1
        jaw.scale = VISEME_MOUTH_PROFILES["X"]
        jaw.keyframe_insert(data_path="scale", frame=end_frame)
    return applied
