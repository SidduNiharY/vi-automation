#!/usr/bin/env python3
"""VSEC-30: Validate AGENTS.md MCP & skills allowlist markers and local skill layout."""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_AGENTS = REPO_ROOT / "AGENTS.md"
DEFAULT_SKILLS_DIR = REPO_ROOT / ".antigravity" / "skills"

MCP_START = "<!-- mcp-allowlist:start -->"
MCP_END = "<!-- mcp-allowlist:end -->"
SKILLS_START = "<!-- skills-allowlist:start -->"
SKILLS_END = "<!-- skills-allowlist:end -->"

# Local repo-authored skills allowed alongside AGENTS.md external allowlist.
LOCAL_ALLOWED_SKILLS = {"vi-director"}


def _extract_block(text: str, start: str, end: str, label: str) -> tuple[str | None, list[str]]:
    if start not in text or end not in text:
        return None, [f"Missing {label} markers ({start} ... {end})"]
    after_start = text.split(start, 1)[1]
    if end not in after_start:
        return None, [f"Malformed {label} marker ordering"]
    return after_start.split(end, 1)[0], []


def _parse_first_col_names(table_block: str) -> set[str]:
    names: set[str] = set()
    for line in table_block.splitlines():
        stripped = line.strip()
        if (
            not stripped.startswith("|")
            or stripped.startswith("|---")
            or stripped.startswith("| Name")
        ):
            continue
        first_cell = stripped.split("|")[1]
        for token in re.findall(r"`([^`]+)`", first_cell):
            names.add(token.strip())
    return names


def check_agents_allowlist(agents_path: Path, skills_dir: Path | None = None) -> list[str]:
    """Validate MCP/skills allowlist blocks in AGENTS.md and optional local skills dir."""
    errors: list[str] = []
    if not agents_path.exists():
        return [f"Missing AGENTS.md at {agents_path}"]

    text = agents_path.read_text(encoding="utf-8")
    mcp_block, mcp_errs = _extract_block(text, MCP_START, MCP_END, "MCP allowlist")
    skills_block, skills_errs = _extract_block(text, SKILLS_START, SKILLS_END, "skills allowlist")
    errors.extend(mcp_errs)
    errors.extend(skills_errs)

    if mcp_block is not None:
        mcp_names = _parse_first_col_names(mcp_block)
        if not mcp_names:
            errors.append("MCP allowlist table contains zero entries")

    allowed_skills: set[str] = set(LOCAL_ALLOWED_SKILLS)
    if skills_block is not None:
        parsed_skills = _parse_first_col_names(skills_block)
        if not parsed_skills:
            errors.append("Skills allowlist table contains zero entries")
        allowed_skills.update(parsed_skills)

    if skills_dir is not None and skills_dir.exists():
        for entry in sorted(skills_dir.iterdir()):
            if entry.is_dir() and not entry.name.startswith("."):
                if entry.name not in allowed_skills:
                    errors.append(
                        f"Unapproved local skill directory: {entry.name} "
                        f"(not in AGENTS.md allowlist)"
                    )
                elif not (entry / "SKILL.md").exists():
                    errors.append(f"Skill directory {entry.name} is missing SKILL.md")

    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verify AGENTS.md MCP & skills allowlists")
    parser.add_argument("--agents", type=Path, default=DEFAULT_AGENTS)
    parser.add_argument("--skills-dir", type=Path, default=DEFAULT_SKILLS_DIR)
    args = parser.parse_args(argv)

    errors = check_agents_allowlist(args.agents, args.skills_dir)
    if errors:
        for err in errors:
            print(f"ERROR [VSEC-30]: {err}", file=sys.stderr)
        return 1

    print("OK [VSEC-30]: AGENTS.md MCP & skills allowlists verified.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
