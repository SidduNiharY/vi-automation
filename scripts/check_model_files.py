#!/usr/bin/env python3
"""VSEC-19: Reject unsafe pickle/checkpoint model weight files (.ckpt, .pkl, .pt, .pth, .bin)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_SCAN_DIRS = [REPO_ROOT / "models", REPO_ROOT / "data" / "models"]

APPROVED_MODEL_EXTENSIONS = {".gguf", ".safetensors", ".onnx"}
APPROVED_SIDECAR_EXTENSIONS = {".json", ".yaml", ".yml", ".txt", ".md", ".sha256"}
FORBIDDEN_MODEL_EXTENSIONS = {".ckpt", ".pkl", ".pickle", ".pt", ".pth", ".joblib", ".bin"}


def check_model_directory(scan_dir: Path) -> list[str]:
    """Return violations for any unsafe or unapproved model weight files under scan_dir."""
    if not scan_dir.exists():
        return []
    violations: list[str] = []
    for path in sorted(scan_dir.rglob("*")):
        if not path.is_file():
            continue
        suffixes = [s.lower() for s in path.suffixes]
        forbidden_hits = [s for s in suffixes if s in FORBIDDEN_MODEL_EXTENSIONS]
        if forbidden_hits:
            violations.append(f"Forbidden unsafe weight format {forbidden_hits[0]}: {path}")
            continue
        final_suffix = path.suffix.lower()
        if (
            final_suffix
            and final_suffix not in APPROVED_MODEL_EXTENSIONS
            and final_suffix not in APPROVED_SIDECAR_EXTENSIONS
        ):
            violations.append(f"Unapproved model file extension {final_suffix}: {path}")
    return violations


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verify local model weights use safe formats")
    parser.add_argument("dirs", nargs="*", type=Path, default=DEFAULT_SCAN_DIRS)
    args = parser.parse_args(argv)

    violations: list[str] = []
    for d in args.dirs:
        violations.extend(check_model_directory(d))

    if violations:
        for item in violations:
            print(f"ERROR [VSEC-19]: {item}", file=sys.stderr)
        return 1

    print("OK [VSEC-19]: No forbidden model weight files detected.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
