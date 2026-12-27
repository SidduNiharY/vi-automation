#!/usr/bin/env python3
"""VSEC-39: Scan repo profiles, manifests, and configs for banned non-commercial models/sources."""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

from vi_automation.compliance.licenses import (
    BANNED_LICENSE_SUBSTRINGS,
    BANNED_MODEL_PATTERNS,
    BANNED_SOURCE_PATTERNS,
    BannedLicenseError,
    validate_asset_provenance,
    validate_model_license,
)
from vi_automation.schemas.profile import load_channel_profile

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_PROFILES_DIR = REPO_ROOT / "config" / "profiles"

_CONFIG_SUFFIXES = {".yaml", ".yml", ".json", ".toml"}


def _norm(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", value.strip().lower()).strip("-")


def check_profiles(profiles_dir: Path) -> list[str]:
    """Validate all channel profile YAML files against VSEC-39."""
    errors: list[str] = []
    if not profiles_dir.exists():
        return []
    for profile_path in sorted(profiles_dir.glob("*.yaml")):
        profile = load_channel_profile(profile_path)
        try:
            validate_model_license(profile.voice_blend.engine, profile.voice_blend.license_code)
        except BannedLicenseError as exc:
            errors.append(f"{profile_path.name}: {exc}")
        for model_id in profile.voice_blend.models:
            try:
                validate_model_license(model_id, profile.voice_blend.license_code)
            except BannedLicenseError as exc:
                errors.append(f"{profile_path.name}: {exc}")
        if profile.voice_preset:
            try:
                validate_model_license(profile.voice_preset, profile.voice_blend.license_code)
            except BannedLicenseError as exc:
                errors.append(f"{profile_path.name}: {exc}")
    return errors


def check_manifests(paths: list[Path]) -> list[str]:
    """Scan optional StorySpec JSON files for compliance violations."""
    from vi_automation.schemas.story_spec import StorySpec

    errors: list[str] = []
    for path in paths:
        if not path.exists():
            continue
        spec = StorySpec.model_validate_json(path.read_text(encoding="utf-8"))
        for asset in spec.provenance.media_assets:
            try:
                validate_asset_provenance(asset)
            except BannedLicenseError as exc:
                errors.append(f"{path}: {exc}")
    return errors


def scan_banned_terms_in_configs(config_dirs: list[Path]) -> list[str]:
    """Ensure active config files never reference banned model/source/license identifiers."""
    errors: list[str] = []
    patterns = sorted(
        set(BANNED_MODEL_PATTERNS) | set(BANNED_SOURCE_PATTERNS) | set(BANNED_LICENSE_SUBSTRINGS)
    )
    for directory in config_dirs:
        if not directory.exists():
            continue
        for file_path in sorted(directory.rglob("*")):
            if not file_path.is_file() or file_path.suffix.lower() not in _CONFIG_SUFFIXES:
                continue
            normalized_text = _norm(file_path.read_text(encoding="utf-8", errors="ignore"))
            for pattern in patterns:
                if pattern in normalized_text:
                    errors.append(f"{file_path}: references banned token {pattern!r}")
    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Enforce VSEC-39 commercial license policy")
    parser.add_argument("--profiles-dir", type=Path, default=DEFAULT_PROFILES_DIR)
    parser.add_argument("manifests", nargs="*", type=Path)
    args = parser.parse_args(argv)

    errors = check_profiles(args.profiles_dir)
    errors.extend(scan_banned_terms_in_configs([args.profiles_dir]))
    errors.extend(check_manifests(args.manifests))

    if errors:
        for err in errors:
            print(f"ERROR [VSEC-39]: {err}", file=sys.stderr)
        return 1

    print("OK [VSEC-39]: Channel profiles and license manifests are commercial-safe.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
