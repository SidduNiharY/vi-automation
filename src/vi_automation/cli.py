"""Minimal CLI entry point for V&I Automation (`python -m vi_automation.cli`)."""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

from vi_automation.compliance.licenses import BannedLicenseError, validate_story_spec_compliance
from vi_automation.compliance.pacing import PacingViolationError, PlagiarismOverlapError
from vi_automation.compliance.validate import validate_story_spec_file
from vi_automation.schemas.profile import load_channel_profile
from vi_automation.schemas.story_spec import StorySpec
from vi_automation.settings import get_settings

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
NODE_WRAPPER = REPO_ROOT / "scripts" / "run_node.sh"


def _check_node_version() -> tuple[bool, str]:
    if NODE_WRAPPER.exists():
        try:
            proc = subprocess.run(  # noqa: S603
                [str(NODE_WRAPPER), "-v"],
                capture_output=True,
                text=True,
                check=False,
                timeout=10,
            )
        except OSError as exc:
            return False, f"failed to invoke {NODE_WRAPPER}: {exc}"
        if proc.returncode == 0:
            version = proc.stdout.strip()
            return True, version
        return False, proc.stderr.strip() or f"exit {proc.returncode}"

    node_bin = shutil.which("node")
    if not node_bin:
        return False, "missing (node not on PATH and scripts/run_node.sh not found)"
    proc = subprocess.run(  # noqa: S603
        [node_bin, "-v"], capture_output=True, text=True, check=False, timeout=10
    )
    version = proc.stdout.strip()
    parts = version.lstrip("v").split(".")[:2]
    try:
        major, minor = int(parts[0]), int(parts[1])
    except (IndexError, ValueError):
        return False, f"unparseable version {version!r}"
    return (major, minor) >= (22, 19), version


def _resolve_profiles_dir(override: Path | None) -> Path:
    if override is not None:
        return override
    settings = get_settings()
    if settings.profiles_dir.exists():
        return settings.profiles_dir
    return REPO_ROOT / "config" / "profiles"


def cmd_doctor(args: argparse.Namespace) -> int:
    settings = get_settings()
    profiles_dir = _resolve_profiles_dir(args.profiles_dir)

    node_ok, node_info = _check_node_version()
    ffmpeg_path = shutil.which("ffmpeg")
    ffprobe_path = shutil.which("ffprobe")

    profile_files = sorted(profiles_dir.glob("*.yaml")) if profiles_dir.exists() else []
    profiles_ok = len(profile_files) > 0
    loaded_count = 0
    profile_errors: list[str] = []
    for path in profile_files:
        try:
            load_channel_profile(path)
            loaded_count += 1
        except Exception as exc:
            profiles_ok = False
            profile_errors.append(f"{path.name}: {exc}")

    print(f"node (>=22.19): {'OK' if node_ok else 'MISSING/OLD'} ({node_info})")
    print(f"ffmpeg: {'OK' if ffmpeg_path else 'MISSING'} ({ffmpeg_path or 'not found'})")
    print(f"ffprobe: {'OK' if ffprobe_path else 'MISSING'} ({ffprobe_path or 'not found'})")
    print(
        f"profiles ({profiles_dir}): {'OK' if profiles_ok else 'ERROR'} "
        f"({loaded_count}/{len(profile_files)} valid)"
    )
    for err in profile_errors:
        print(f"  ERROR: {err}", file=sys.stderr)
    print(f"VI_ALLOW_CLOUD_AI: {settings.allow_cloud_ai}")
    print(f"min_free_disk_gb: {settings.min_free_disk_gb}")

    all_ok = node_ok and bool(ffmpeg_path) and bool(ffprobe_path) and profiles_ok
    return 0 if all_ok else 1


def cmd_list_profiles(args: argparse.Namespace) -> int:
    profiles_dir = _resolve_profiles_dir(args.profiles_dir)
    if not profiles_dir.exists():
        print(f"ERROR: Profiles directory not found: {profiles_dir}", file=sys.stderr)
        return 1

    profile_files = sorted(profiles_dir.glob("*.yaml"))
    if not profile_files:
        print(f"ERROR: No profile YAML files found in {profiles_dir}", file=sys.stderr)
        return 1

    for path in profile_files:
        profile = load_channel_profile(path)
        print(
            f"{profile.profile_id} | {profile.display_name} | lang={profile.language_code} | "
            f"sourcing={profile.sourcing_mode.value} | "
            f"autopublish={profile.autopublish_enabled}"
        )
    return 0


def cmd_validate_spec(args: argparse.Namespace) -> int:
    spec_path: Path = args.spec_path
    if not spec_path.exists():
        print(f"ERROR: StorySpec file not found: {spec_path}", file=sys.stderr)
        return 1
    try:
        lines = validate_story_spec_file(spec_path, max_8gram_overlap=args.max_overlap)
    except (BannedLicenseError, PacingViolationError, PlagiarismOverlapError, ValueError) as exc:
        print(f"ERROR [VALIDATE]: {exc}", file=sys.stderr)
        return 1
    for line in lines:
        print(line)
    return 0


def cmd_check_licenses(args: argparse.Namespace) -> int:
    spec_path: Path = args.spec_path
    if not spec_path.exists():
        print(f"ERROR: StorySpec file not found: {spec_path}", file=sys.stderr)
        return 1
    try:
        spec = StorySpec.model_validate_json(spec_path.read_text(encoding="utf-8"))
        attributions = validate_story_spec_compliance(spec)
    except (BannedLicenseError, ValueError) as exc:
        print(f"ERROR [VSEC-39]: {exc}", file=sys.stderr)
        return 1
    print(f"OK [VSEC-39]: {spec.episode_id} passed commercial license checks.")
    for line in attributions:
        print(f"ATTRIBUTION: {line}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="vi-automation",
        description="V&I Automation runtime diagnostics and StorySpec compliance CLI.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    p_doctor = subparsers.add_parser("doctor", help="Check Node, ffmpeg, ffprobe, and profiles")
    p_doctor.add_argument("--profiles-dir", type=Path, default=None)
    p_doctor.set_defaults(func=cmd_doctor)

    p_list = subparsers.add_parser("list-profiles", help="List configured channel profiles")
    p_list.add_argument("--profiles-dir", type=Path, default=None)
    p_list.set_defaults(func=cmd_list_profiles)

    p_validate = subparsers.add_parser(
        "validate-spec", help="Validate StorySpec schema, VSEC-39, U8 pacing, and G5 originality"
    )
    p_validate.add_argument("spec_path", type=Path)
    p_validate.add_argument("--max-overlap", type=float, default=0.15)
    p_validate.set_defaults(func=cmd_validate_spec)

    p_licenses = subparsers.add_parser(
        "check-licenses", help="Check StorySpec assets and audio against VSEC-39 license gate"
    )
    p_licenses.add_argument("spec_path", type=Path)
    p_licenses.set_defaults(func=cmd_check_licenses)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
