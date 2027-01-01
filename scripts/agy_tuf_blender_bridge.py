#!/usr/bin/env python3
"""Mode 1 Bridge: Local `agy` CLI -> TUF (`jarvis`) headless `vi-blender-1` (Phase 13, §6.5).

Connects Mac-side frontier creative authoring (under an existing Antigravity plan, $0 extra
LLM API spend) to TUF RTX 3060 headless Blender rendering (`--background --factory-startup
--disable-autoexec`) strictly over Tailscale SSH with zero new exposed ports (`VSEC-01`).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

_SSH_TARGET_RE = re.compile(r"^[a-zA-Z0-9_][a-zA-Z0-9._-]{0,63}@[a-zA-Z0-9][a-zA-Z0-9._-]{0,127}$")
_EPISODE_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{2,127}$")
_ASSET_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{1,63}$")
_GENRE_PACK_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{1,63}$")

DEFAULT_SSH_TARGET = "igniter_sid@jarvis"
DEFAULT_REMOTE_ROOT = "~/vi-automation"
DEFAULT_OLLAMA_URL = "http://127.0.0.1:11435"

RunCmd = Callable[..., subprocess.CompletedProcess[str]]


class BridgeValidationError(ValueError):
    """Raised when an SSH target, episode ID, asset ID, or path fails security validation."""


def validate_ssh_target(target: str) -> str:
    """Validate `user@host` strictly to reject shell metacharacters or flags."""
    cleaned = target.strip()
    if not _SSH_TARGET_RE.match(cleaned):
        raise BridgeValidationError(f"Invalid SSH target refused: {target!r}")
    return cleaned


def validate_episode_id(episode_id: str) -> str:
    cleaned = episode_id.strip()
    if not _EPISODE_ID_RE.match(cleaned):
        raise BridgeValidationError(f"Invalid episode_id refused: {episode_id!r}")
    return cleaned


def validate_asset_id(asset_id: str) -> str:
    cleaned = asset_id.strip()
    if not _ASSET_ID_RE.match(cleaned):
        raise BridgeValidationError(f"Invalid asset_id refused: {asset_id!r}")
    return cleaned


def validate_genre_pack(genre_pack: str) -> str:
    cleaned = genre_pack.strip()
    if not _GENRE_PACK_RE.match(cleaned):
        raise BridgeValidationError(f"Invalid genre_pack refused: {genre_pack!r}")
    return cleaned


def validate_loopback_port(port: int) -> int:
    if not (1024 <= port <= 65535):
        raise BridgeValidationError(f"Port must be in [1024, 65535], got {port}")
    return port


def compute_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def build_remote_unload_command(ssh_target: str, ollama_url: str = DEFAULT_OLLAMA_URL) -> list[str]:
    """Build SSH command unloading Ollama VRAM (`keep_alive: 0`) before Blender renders."""
    target = validate_ssh_target(ssh_target)
    if not ollama_url.startswith("http://127.0.0.1:") and not ollama_url.startswith(
        "http://localhost:"
    ):
        raise BridgeValidationError(
            f"Ollama unload URL must be loopback-only (VSEC-40): {ollama_url!r}"
        )
    remote_cmd = (
        f"curl -sf -m 10 -X POST {ollama_url}/api/generate "
        "-H 'Content-Type: application/json' "
        '-d \'{"model":"qwen3.5:9b","keep_alive":0}\' >/dev/null 2>&1 || true'
    )
    return ["ssh", "-o", "BatchMode=yes", target, remote_cmd]


def build_blender_exec_command(
    ssh_target: str,
    episode_id: str,
    *,
    mode: str = "manifest",
    script_name: str = "custom_bpy.py",
) -> list[str]:
    """Build hardened remote `docker exec vi-blender-1 blender --disable-autoexec` command."""
    target = validate_ssh_target(ssh_target)
    ep = validate_episode_id(episode_id)
    if mode == "manifest":
        remote_cmd = (
            "docker exec vi-blender-1 blender --background --factory-startup "
            "--disable-autoexec --python-exit-code 1 "
            "--python /app/scripts/blender_scene_compiler.py -- "
            f"/data/render-bundles/{ep}/beat_manifest.json /data/render-out/{ep}"
        )
    elif mode == "script":
        if not re.match(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}\.py$", script_name):
            raise BridgeValidationError(f"Invalid custom script filename: {script_name!r}")
        remote_cmd = (
            "docker exec vi-blender-1 blender --background --factory-startup "
            "--disable-autoexec --python-exit-code 1 "
            f"--python /data/render-bundles/{ep}/{script_name} -- /data/render-out/{ep}"
        )
    else:
        raise BridgeValidationError(f"Unsupported render mode: {mode!r}")
    return ["ssh", "-o", "BatchMode=yes", target, remote_cmd]


def check_environment(
    ssh_target: str,
    *,
    which_fn: Callable[[str], str | None] = shutil.which,
    run_fn: RunCmd = subprocess.run,
) -> dict[str, Any]:
    """Verify local `agy` CLI availability, SSH target safety, and remote `vi-blender-1`."""
    target = validate_ssh_target(ssh_target)
    agy_path = which_fn("agy")
    ssh_path = which_fn("ssh")
    blender_ok = False
    blender_detail = "ssh unavailable"
    if ssh_path:
        proc = run_fn(
            [
                "ssh",
                "-o",
                "BatchMode=yes",
                "-o",
                "ConnectTimeout=5",
                target,
                "docker exec vi-blender-1 blender --version | head -n 1",
            ],
            capture_output=True,
            text=True,
            check=False,
            timeout=15,
        )
        blender_ok = proc.returncode == 0
        blender_detail = (proc.stdout or proc.stderr or "").strip()

    return {
        "agy_installed": agy_path is not None,
        "agy_path": agy_path,
        "ssh_target": target,
        "vi_blender_ready": blender_ok,
        "vi_blender_detail": blender_detail,
    }


def promote_glb_asset(
    local_glb: Path,
    *,
    asset_id: str,
    genre_pack: str,
    catalog_dir: Path = Path("data/assets-3d"),
    outer_mesh: str = "OuterShell",
    inner_meshes: list[str] | None = None,
) -> dict[str, Any]:
    """Register a verified local `.glb` prop into `data/assets-3d/catalog.json`."""
    aid = validate_asset_id(asset_id)
    genre = validate_genre_pack(genre_pack)
    if not local_glb.exists() or not local_glb.is_file():
        raise FileNotFoundError(f"GLB asset not found: {local_glb}")
    if local_glb.is_symlink():
        raise BridgeValidationError(f"Refusing symlink GLB asset: {local_glb}")
    if local_glb.suffix.lower() != ".glb":
        raise BridgeValidationError(f"Only .glb assets may be promoted: {local_glb.name}")

    catalog_dir.mkdir(parents=True, exist_ok=True)
    dest_filename = f"{aid}.glb"
    dest_path = catalog_dir / dest_filename
    if local_glb.resolve() != dest_path.resolve():
        shutil.copy2(local_glb, dest_path)
    os.chmod(dest_path, 0o444)

    sha = compute_sha256(dest_path)
    catalog_path = catalog_dir / "catalog.json"
    if catalog_path.exists():
        catalog: dict[str, Any] = json.loads(catalog_path.read_text(encoding="utf-8"))
    else:
        catalog = {"schema_version": 1, "assets": []}

    assets: list[dict[str, Any]] = [
        a for a in catalog.get("assets", []) if isinstance(a, dict) and a.get("id") != aid
    ]
    entry: dict[str, Any] = {
        "id": aid,
        "glb_file": dest_filename,
        "genre_packs": [genre],
        "outer_mesh": outer_mesh,
        "inner_meshes": list(inner_meshes or []),
        "license": "ORIGINAL",
        "sha256": sha,
    }
    assets.append(entry)
    catalog["assets"] = sorted(assets, key=lambda item: str(item.get("id", "")))

    tmp_path = catalog_dir / ".catalog.json.tmp"
    tmp_path.write_text(json.dumps(catalog, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(tmp_path, catalog_path)
    return entry


def render_remote(
    *,
    ssh_target: str,
    episode_id: str,
    local_input: Path,
    mode: str,
    fetch_dir: Path | None = None,
    remote_root: str = DEFAULT_REMOTE_ROOT,
    ollama_url: str = DEFAULT_OLLAMA_URL,
    run_fn: RunCmd = subprocess.run,
) -> dict[str, Any]:
    """Upload manifest/script, unload Ollama VRAM, run headless Blender, and fetch PNGs."""
    target = validate_ssh_target(ssh_target)
    ep = validate_episode_id(episode_id)
    if not local_input.exists() or not local_input.is_file() or local_input.is_symlink():
        raise BridgeValidationError(f"Invalid local input file: {local_input}")

    remote_bundle = f"{remote_root}/data/render-bundles/{ep}"
    remote_out = f"{remote_root}/data/render-out/{ep}"
    remote_filename = "beat_manifest.json" if mode == "manifest" else local_input.name

    mkdir_cmd = [
        "ssh",
        "-o",
        "BatchMode=yes",
        target,
        f"mkdir -p {remote_bundle} {remote_out}",
    ]
    run_fn(mkdir_cmd, check=True, text=True, capture_output=True)
    run_fn(
        ["scp", "-q", str(local_input), f"{target}:{remote_bundle}/{remote_filename}"],
        check=True,
        text=True,
        capture_output=True,
    )
    run_fn(
        build_remote_unload_command(target, ollama_url=ollama_url),
        check=False,
        text=True,
        capture_output=True,
    )
    exec_cmd = build_blender_exec_command(target, ep, mode=mode, script_name=remote_filename)
    proc = run_fn(exec_cmd, check=True, text=True, capture_output=True)

    fetched: list[str] = []
    if fetch_dir is not None:
        fetch_dir.mkdir(parents=True, exist_ok=True)
        run_fn(
            ["scp", "-q", f"{target}:{remote_out}/*_mid.png", str(fetch_dir)],
            check=False,
            text=True,
            capture_output=True,
        )
        fetched = sorted(p.name for p in fetch_dir.glob("*_mid.png"))

    return {
        "ok": True,
        "episode_id": ep,
        "mode": mode,
        "ssh_target": target,
        "fetched_mid_pngs": fetched,
        "stdout_tail": (proc.stdout or "")[-400:],
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Mode 1 bridge: Mac agy CLI -> TUF jarvis headless vi-blender-1"
    )
    parser.add_argument("--ssh-target", default=DEFAULT_SSH_TARGET)
    parser.add_argument("--ollama-url", default=DEFAULT_OLLAMA_URL)
    parser.add_argument("--episode-id", default="ep-mode1-preview")
    parser.add_argument("--fetch-dir", type=Path, default=None)

    parser.add_argument("--check", action="store_true", help="Check agy, SSH & vi-blender-1")
    parser.add_argument("--render-manifest", type=Path, default=None)
    parser.add_argument("--render-script", type=Path, default=None)

    parser.add_argument("--promote-asset", type=Path, default=None)
    parser.add_argument("--asset-id", default=None)
    parser.add_argument("--genre", default="mechanical-engineering")
    parser.add_argument("--catalog-dir", type=Path, default=Path("data/assets-3d"))
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        if args.check:
            report = check_environment(args.ssh_target)
            print(json.dumps(report, indent=2))
            return 0 if report["vi_blender_ready"] else 1

        if args.promote_asset is not None:
            if not args.asset_id:
                raise BridgeValidationError("--asset-id is required with --promote-asset")
            entry = promote_glb_asset(
                args.promote_asset,
                asset_id=args.asset_id,
                genre_pack=args.genre,
                catalog_dir=args.catalog_dir,
            )
            print(json.dumps(entry, indent=2))
            return 0

        if args.render_manifest is not None:
            res = render_remote(
                ssh_target=args.ssh_target,
                episode_id=args.episode_id,
                local_input=args.render_manifest,
                mode="manifest",
                fetch_dir=args.fetch_dir,
                ollama_url=args.ollama_url,
            )
            print(json.dumps(res, indent=2))
            return 0

        if args.render_script is not None:
            res = render_remote(
                ssh_target=args.ssh_target,
                episode_id=args.episode_id,
                local_input=args.render_script,
                mode="script",
                fetch_dir=args.fetch_dir,
                ollama_url=args.ollama_url,
            )
            print(json.dumps(res, indent=2))
            return 0
    except (BridgeValidationError, FileNotFoundError, subprocess.CalledProcessError) as exc:
        print(f"ERROR [AGY-BLENDER-BRIDGE]: {exc}", file=sys.stderr)
        return 1

    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
