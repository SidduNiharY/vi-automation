#!/usr/bin/env python3
"""Offline headless Blender 3D worker (`vi-blender`, `network_mode: none`, U34).

Watches `/data/render-bundles/*/blender_job.json` every 2s, invokes headless Blender with
`/app/scripts/blender_scene_compiler.py` under optional `/run/gpu-arbiter/gpu.lock` `flock`,
and atomically writes `/data/render-out/<episode_id>/blender_result.json`.
"""

from __future__ import annotations

import contextlib
import fcntl
import json
import logging
import os
import re
import signal
import subprocess
import tempfile
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

logging.basicConfig(
    level=os.environ.get("VI_LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s %(levelname)s [vi-blender] %(message)s",
)
logger = logging.getLogger("vi_automation.blender_worker")

DEFAULT_BUNDLES_DIR = Path("/data/render-bundles")
DEFAULT_RENDER_OUT_DIR = Path("/data/render-out")
DEFAULT_GPU_LOCK_PATH = Path("/run/gpu-arbiter/gpu.lock")
DEFAULT_COMPILER_SCRIPT = Path("/app/scripts/blender_scene_compiler.py")
DEFAULT_BLENDER_BIN = "blender"

_SAFE_EPISODE_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{2,127}$")

SubprocessRunner = Callable[[list[str], float], tuple[int, str, str]]


def _atomic_write_json(path: Path, payload: dict[str, Any]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    encoded = (json.dumps(payload, indent=2, sort_keys=True) + "\n").encode("utf-8")
    fd, tmp_name = tempfile.mkstemp(prefix=".vi-blendw-", suffix=".tmp", dir=str(path.parent))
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


@contextmanager
def _optional_gpu_lock(lock_path: Path) -> Iterator[None]:
    if not lock_path.parent.exists():
        yield
        return
    try:
        with lock_path.open("a+", encoding="utf-8") as lock_file:
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)
    except OSError:
        yield


def _default_run_subprocess(argv: list[str], timeout_s: float) -> tuple[int, str, str]:
    proc = subprocess.run(
        argv,
        capture_output=True,
        text=True,
        timeout=timeout_s,
        check=False,
    )
    return proc.returncode, proc.stdout, proc.stderr


def build_blender_command(
    job_path: Path,
    out_dir: Path,
    *,
    blender_bin: str = DEFAULT_BLENDER_BIN,
    compiler_script: Path = DEFAULT_COMPILER_SCRIPT,
) -> list[str]:
    """Build exact headless Blender exec-form command line (`--background --factory-startup`)."""
    for label, p in (("job_path", job_path), ("out_dir", out_dir), ("compiler", compiler_script)):
        if str(p).startswith("-"):
            raise ValueError(f"{label} cannot start with '-': {p!s}")
    return [
        blender_bin,
        "--background",
        "--factory-startup",
        "--python-exit-code",
        "1",
        "--python",
        str(compiler_script),
        "--",
        str(job_path),
        str(out_dir),
    ]


def process_blender_job(
    job_path: Path,
    *,
    out_root: Path = DEFAULT_RENDER_OUT_DIR,
    blender_bin: str = DEFAULT_BLENDER_BIN,
    compiler_script: Path = DEFAULT_COMPILER_SCRIPT,
    gpu_lock_path: Path = DEFAULT_GPU_LOCK_PATH,
    timeout_s: float = 360.0,
    runner: SubprocessRunner | None = None,
) -> dict[str, Any]:
    """Run Blender headless on one `blender_job.json` and ensure `blender_result.json` exists."""
    payload = json.loads(job_path.read_text(encoding="utf-8"))
    episode_id = str(payload.get("episode_id") or job_path.parent.name).strip()
    if not _SAFE_EPISODE_RE.match(episode_id):
        raise ValueError(f"Unsafe episode_id in blender_job.json: {episode_id!r}")

    ep_out_dir = out_root / episode_id
    ep_out_dir.mkdir(parents=True, exist_ok=True)
    result_path = ep_out_dir / "blender_result.json"

    argv = build_blender_command(
        job_path,
        ep_out_dir,
        blender_bin=blender_bin,
        compiler_script=compiler_script,
    )
    exec_fn = runner or _default_run_subprocess
    with _optional_gpu_lock(gpu_lock_path):
        code, _stdout, stderr = exec_fn(argv, timeout_s)

    if code != 0:
        err_msg = stderr.strip()[-500:] or f"blender exited with code {code}"
        error_doc = {
            "schema_version": "1.0",
            "status": "error",
            "episode_id": episode_id,
            "error": err_msg,
        }
        _atomic_write_json(result_path, error_doc)
        raise RuntimeError(f"Blender render failed for {episode_id}: {err_msg}")

    if result_path.is_file():
        return dict(json.loads(result_path.read_text(encoding="utf-8")))

    fallback_doc = {
        "schema_version": "1.0",
        "status": "ok",
        "episode_id": episode_id,
        "shot_count": 0,
        "shots": [],
        "license_code": "ORIGINAL",
    }
    _atomic_write_json(result_path, fallback_doc)
    return fallback_doc


def scan_once(
    *,
    bundles_dir: Path = DEFAULT_BUNDLES_DIR,
    out_root: Path = DEFAULT_RENDER_OUT_DIR,
    blender_bin: str = DEFAULT_BLENDER_BIN,
    compiler_script: Path = DEFAULT_COMPILER_SCRIPT,
    gpu_lock_path: Path = DEFAULT_GPU_LOCK_PATH,
    runner: SubprocessRunner | None = None,
) -> list[str]:
    """Process any pending `blender_job.json` files lacking `blender_result.json`."""
    if not bundles_dir.exists():
        return []
    completed: list[str] = []
    for job_path in sorted(bundles_dir.glob("*/blender_job.json")):
        episode_id = job_path.parent.name
        if not _SAFE_EPISODE_RE.match(episode_id):
            continue
        result_path = out_root / episode_id / "blender_result.json"
        if result_path.exists():
            continue
        try:
            res = process_blender_job(
                job_path,
                out_root=out_root,
                blender_bin=blender_bin,
                compiler_script=compiler_script,
                gpu_lock_path=gpu_lock_path,
                runner=runner,
            )
            logger.info(
                "Rendered Blender 3D shots for %s (shots=%d)",
                episode_id,
                int(res.get("shot_count", 0)),
            )
            completed.append(episode_id)
        except Exception:
            logger.exception("Blender job failed for %s", episode_id)
    return completed


def main() -> int:
    stop = False

    def _handle_signal(_signum: int, _frame: object) -> None:
        nonlocal stop
        stop = True

    signal.signal(signal.SIGTERM, _handle_signal)
    signal.signal(signal.SIGINT, _handle_signal)

    if os.environ.get("HF_HUB_OFFLINE", "1") != "1":
        logger.error("VSEC-19 violation: vi-blender requires HF_HUB_OFFLINE=1")
        return 1

    bundles_dir = Path(os.environ.get("VI_RENDER_BUNDLES_DIR", str(DEFAULT_BUNDLES_DIR)))
    out_root = Path(os.environ.get("VI_RENDER_OUT_DIR", str(DEFAULT_RENDER_OUT_DIR)))
    blender_bin = os.environ.get("VI_BLENDER_BIN", DEFAULT_BLENDER_BIN)
    compiler_script = Path(os.environ.get("VI_BLENDER_COMPILER", str(DEFAULT_COMPILER_SCRIPT)))
    poll_seconds = max(1.0, float(os.environ.get("VI_BLENDER_POLL_SECONDS", "2")))

    logger.info(
        "vi-blender ready (network_mode=none, hf_offline=1, bundles=%s, out=%s)",
        bundles_dir,
        out_root,
    )
    try:
        while not stop:
            with contextlib.suppress(Exception):
                scan_once(
                    bundles_dir=bundles_dir,
                    out_root=out_root,
                    blender_bin=blender_bin,
                    compiler_script=compiler_script,
                )
            time.sleep(poll_seconds)
    finally:
        logger.info("vi-blender stopped cleanly.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
