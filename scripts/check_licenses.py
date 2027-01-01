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
_CODE_SUFFIXES = {".py", ".mjs", ".js", ".ts", ".tsx", ".yaml", ".yml", ".json", ".toml", ".txt"}
_PHASE14_BANNED_PATTERNS: tuple[str, ...] = (
    "insightface",
    "nvdiffrast",
    "amass",
    "smpl",
    "hunyuanvideo",
    "hunyuan3d",
    "hy-motion",
    "framepack",
    "kandinsky-5",
    "readyplayerme",
    "sonic",
    "latentsync",
    "hallo2",
    "hallo3",
)
# Token-bounded match avoids false positives on harmless substrings like "supersonic" or "samples".
_PHASE14_BANNED_RE = re.compile(
    r"(?:^|[^a-z0-9])("
    + "|".join(re.escape(p) for p in _PHASE14_BANNED_PATTERNS)
    + r")(?:$|[^a-z0-9])"
)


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
        set(BANNED_MODEL_PATTERNS)
        | set(BANNED_SOURCE_PATTERNS)
        | set(BANNED_LICENSE_SUBSTRINGS)
        | set(_PHASE14_BANNED_PATTERNS)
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


def scan_phase14_banned_in_paths(paths: list[Path]) -> list[str]:
    """Scan code/infra/packages (excl. docs & blocklists) for Phase 14 VSEC-39 bans."""
    errors: list[str] = []
    ignored_dirs = {"__pycache__", "node_modules", ".next", ".venv", ".git", "tests"}
    ignored_files = {"licenses.py", "check_licenses.py", "runtime.mjs"}
    for target in paths:
        if not target.exists():
            continue
        candidates = [target] if target.is_file() else sorted(target.rglob("*"))
        for file_path in candidates:
            if not file_path.is_file():
                continue
            if any(part in ignored_dirs for part in file_path.parts):
                continue
            if file_path.name in ignored_files:
                continue
            if file_path.suffix.lower() not in _CODE_SUFFIXES and not file_path.name.startswith(
                "Dockerfile"
            ):
                continue
            text = file_path.read_text(encoding="utf-8", errors="ignore").lower()
            normalized = re.sub(r"[^a-z0-9]+", "-", text)
            for match in _PHASE14_BANNED_RE.finditer(normalized):
                errors.append(
                    f"{file_path}: references VSEC-39 Phase 14 banned term {match.group(1)!r}"
                )
                break
    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Enforce VSEC-39 commercial license policy")
    parser.add_argument("--profiles-dir", type=Path, default=DEFAULT_PROFILES_DIR)
    parser.add_argument("manifests", nargs="*", type=Path)
    args = parser.parse_args(argv)

    errors = check_profiles(args.profiles_dir)
    errors.extend(scan_banned_terms_in_configs([args.profiles_dir]))
    if args.profiles_dir == DEFAULT_PROFILES_DIR:
        errors.extend(
            scan_phase14_banned_in_paths(
                [
                    REPO_ROOT / "src",
                    REPO_ROOT / "scripts",
                    REPO_ROOT / "infra",
                    REPO_ROOT / "pyproject.toml",
                    REPO_ROOT / "packages",
                ]
            )
        )
    errors.extend(check_manifests(args.manifests))

    if errors:
        for err in errors:
            print(f"ERROR [VSEC-39]: {err}", file=sys.stderr)
        return 1

    print("OK [VSEC-39]: Channel profiles and license manifests are commercial-safe.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
