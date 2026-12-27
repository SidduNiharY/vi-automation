#!/usr/bin/env python3
"""VSEC-30: Verify all Python (and optional npm) dependencies against approved_deps.yaml."""

from __future__ import annotations

import argparse
import json
import re
import sys
import tomllib
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_PYPROJECT = REPO_ROOT / "pyproject.toml"
DEFAULT_APPROVED = REPO_ROOT / "infra" / "policy" / "approved_deps.yaml"

_REQ_NAME_RE = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)")


def normalize_pkg_name(name: str) -> str:
    """Normalize PEP 503 Python distribution names for comparison."""
    return re.sub(r"[-_.]+", "-", name).lower().strip()


def extract_req_name(requirement: str) -> str:
    """Extract package name from a PEP 508 requirement string."""
    match = _REQ_NAME_RE.match(requirement)
    if not match:
        raise ValueError(f"Unable to parse dependency requirement: {requirement!r}")
    return normalize_pkg_name(match.group(1))


def load_approved_python_deps(approved_path: Path) -> set[str]:
    """Load the normalized set of approved Python distribution names."""
    data = yaml.safe_load(approved_path.read_text(encoding="utf-8")) or {}
    python_section = data.get("python", {})
    approved: set[str] = set()
    for group in ("core", "extras", "dev"):
        entries = python_section.get(group, {}) or {}
        for pkg in entries:
            approved.add(normalize_pkg_name(pkg))
    return approved


def load_approved_npm_deps(approved_path: Path) -> set[str]:
    """Load the set of approved npm package names."""
    data = yaml.safe_load(approved_path.read_text(encoding="utf-8")) or {}
    npm_section = data.get("npm", {})
    approved: set[str] = set()
    for group_entries in npm_section.values():
        if isinstance(group_entries, dict):
            approved.update(group_entries.keys())
    return approved


def check_approved_deps(pyproject_path: Path, approved_path: Path) -> list[str]:
    """Return a list of unapproved Python dependency names declared in pyproject.toml."""
    pyproject = tomllib.loads(pyproject_path.read_text(encoding="utf-8"))
    approved = load_approved_python_deps(approved_path)

    declared: set[str] = set()
    project = pyproject.get("project", {})
    for req in project.get("dependencies", []):
        declared.add(extract_req_name(req))

    for reqs in project.get("optional-dependencies", {}).values():
        for req in reqs:
            declared.add(extract_req_name(req))

    for reqs in pyproject.get("dependency-groups", {}).values():
        for item in reqs:
            if isinstance(item, str):
                declared.add(extract_req_name(item))

    return sorted(declared - approved)


def check_approved_npm_deps(package_json_path: Path, approved_path: Path) -> list[str]:
    """Return a list of unapproved npm dependencies declared in package.json."""
    pkg = json.loads(package_json_path.read_text(encoding="utf-8"))
    approved = load_approved_npm_deps(approved_path)
    declared: set[str] = set()
    for section in ("dependencies", "devDependencies", "optionalDependencies"):
        entries = pkg.get(section, {}) or {}
        declared.update(entries.keys())
    return sorted(declared - approved)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate dependencies against approved_deps.yaml")
    parser.add_argument("--pyproject", type=Path, default=DEFAULT_PYPROJECT)
    parser.add_argument("--approved", type=Path, default=DEFAULT_APPROVED)
    parser.add_argument("--package-json", type=Path, default=None)
    args = parser.parse_args(argv)

    violations = check_approved_deps(args.pyproject, args.approved)
    if violations:
        print(
            f"ERROR [VSEC-30]: Unapproved Python dependencies in {args.pyproject}: "
            + ", ".join(violations),
            file=sys.stderr,
        )
        return 1

    if args.package_json is not None and args.package_json.exists():
        npm_violations = check_approved_npm_deps(args.package_json, args.approved)
        if npm_violations:
            print(
                f"ERROR [VSEC-30]: Unapproved npm dependencies in {args.package_json}: "
                + ", ".join(npm_violations),
                file=sys.stderr,
            )
            return 1

    print("OK [VSEC-30]: All declared dependencies are approved.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
