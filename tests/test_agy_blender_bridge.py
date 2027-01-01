"""Unit tests for Mode 1 `agy` CLI -> TUF Blender bridge (zero live SSH needed)."""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
BRIDGE_PATH = REPO_ROOT / "scripts" / "agy_tuf_blender_bridge.py"


def _load_bridge():
    spec = importlib.util.spec_from_file_location("vi_agy_blender_bridge", BRIDGE_PATH)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_bridge_validates_ssh_target_and_ids() -> None:
    mod = _load_bridge()
    assert mod.validate_ssh_target("igniter_sid@jarvis") == "igniter_sid@jarvis"
    with pytest.raises(mod.BridgeValidationError):
        mod.validate_ssh_target("user@host; rm -rf /")
    with pytest.raises(mod.BridgeValidationError):
        mod.validate_ssh_target("-oProxyCommand=evil@host")
    with pytest.raises(mod.BridgeValidationError):
        mod.validate_episode_id("../escape")
    with pytest.raises(mod.BridgeValidationError):
        mod.validate_loopback_port(80)


def test_blender_exec_command_enforces_disable_autoexec_and_loopback_unload() -> None:
    mod = _load_bridge()
    cmd = mod.build_blender_exec_command("igniter_sid@jarvis", "ep-20270101-abcd1234")
    assert cmd[:3] == ["ssh", "-o", "BatchMode=yes"]
    assert "--factory-startup" in cmd[-1]
    assert "--disable-autoexec" in cmd[-1]
    assert "--python-exit-code 1" in cmd[-1]

    unload_cmd = mod.build_remote_unload_command("igniter_sid@jarvis", "http://127.0.0.1:11435")
    assert "keep_alive" in unload_cmd[-1]
    with pytest.raises(mod.BridgeValidationError):
        mod.build_remote_unload_command("igniter_sid@jarvis", "https://evil.example.com")


def test_check_environment_and_render_remote_with_fakes(tmp_path: Path) -> None:
    mod = _load_bridge()
    seen: list[list[str]] = []

    def fake_run(cmd: list[str], **_kwargs) -> subprocess.CompletedProcess[str]:
        seen.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, stdout="Blender 3.4.1\n", stderr="")

    report = mod.check_environment(
        "igniter_sid@jarvis",
        which_fn=lambda name: f"/usr/bin/{name}",
        run_fn=fake_run,
    )
    assert report["agy_installed"] is True
    assert report["vi_blender_ready"] is True
    assert "Blender 3.4.1" in report["vi_blender_detail"]

    manifest = tmp_path / "beat_manifest.json"
    manifest.write_text('{"beats": []}', encoding="utf-8")
    seen.clear()
    res = mod.render_remote(
        ssh_target="igniter_sid@jarvis",
        episode_id="ep-20270101-test01",
        local_input=manifest,
        mode="manifest",
        fetch_dir=tmp_path / "out",
        run_fn=fake_run,
    )
    assert res["ok"] is True
    # mkdir, scp upload, ollama unload, blender exec, scp fetch mid pngs
    assert len(seen) == 5
    assert any("--disable-autoexec" in " ".join(c) for c in seen)
    assert any("keep_alive" in " ".join(c) for c in seen)


def test_promote_glb_asset_registers_catalog_sha256_and_readonly(tmp_path: Path) -> None:
    mod = _load_bridge()
    src_glb = tmp_path / "hero_engine.glb"
    src_glb.write_bytes(b"glTF\x02\x00\x00\x00FAKE_MULTIPART_GLB")
    catalog_dir = tmp_path / "assets-3d"

    entry = mod.promote_glb_asset(
        src_glb,
        asset_id="jet_engine",
        genre_pack="mechanical-engineering",
        catalog_dir=catalog_dir,
        inner_meshes=["Inner_Rotor", "Inner_Blades"],
    )
    assert entry["id"] == "jet_engine"
    assert entry["glb_file"] == "jet_engine.glb"
    assert entry["inner_meshes"] == ["Inner_Rotor", "Inner_Blades"]
    assert ((catalog_dir / "jet_engine.glb").stat().st_mode & 0o777) == 0o444

    catalog = json.loads((catalog_dir / "catalog.json").read_text(encoding="utf-8"))
    assert catalog["assets"][0]["sha256"] == entry["sha256"]

    bad_file = tmp_path / "bad.obj"
    bad_file.write_text("v 0 0 0\n", encoding="utf-8")
    with pytest.raises(mod.BridgeValidationError):
        mod.promote_glb_asset(
            bad_file, asset_id="bad_obj", genre_pack="space-physics", catalog_dir=catalog_dir
        )
