"""Tests for pinned Node.js runtime wrapper (scripts/run_node.sh)."""

from __future__ import annotations

import os
import stat
import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
RUN_NODE = REPO_ROOT / "scripts" / "run_node.sh"


def test_run_node_reports_v22_19_or_higher() -> None:
    result = subprocess.run(
        [str(RUN_NODE), "-v"],
        capture_output=True,
        text=True,
        check=True,
    )
    version = result.stdout.strip()
    assert version.startswith("v22.")
    major_minor = version.lstrip("v").split(".")[:2]
    major, minor = int(major_minor[0]), int(major_minor[1])
    assert (major, minor) >= (22, 19)


def test_run_node_rejects_old_node_binary(tmp_path: Path) -> None:
    fake_node = tmp_path / "node"
    fake_node.write_text("#!/usr/bin/env bash\necho v20.19.6\n", encoding="utf-8")
    fake_node.chmod(fake_node.stat().st_mode | stat.S_IXUSR)

    env = os.environ.copy()
    env["VI_NODE_BIN"] = str(fake_node)
    result = subprocess.run(
        [str(RUN_NODE), "-v"],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode != 0
    assert "22.19" in result.stderr
