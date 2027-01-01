#!/usr/bin/env python3
"""Offline GPU Cinema Studio worker (`vi-blender`, `network_mode: none`, U34).

Watches `/data/render-bundles/*/` every 2s inside `network_mode: none`:
1. `art_job.json`: Generates bespoke per-beat cinema keyframes via `sd-cli` (CUDA 12) using
   local Apache-2.0 **Z-Image-Turbo (Q4_K GGUF)** + **Qwen3-4B** + **ae.safetensors** under
   `/run/gpu-arbiter/gpu.lock` `flock`, emitting `/data/render-out/<episode_id>/art_result.json`.
2. `blender_job.json`: Invokes headless Blender with `/app/scripts/blender_scene_compiler.py`
   under `/run/gpu-arbiter/gpu.lock` `flock`, emitting `blender_result.json`.
"""

from __future__ import annotations

import contextlib
import fcntl
import hashlib
import json
import logging
import os
import re
import shutil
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
DEFAULT_MODELS_DIR = Path("/opt/models")
DEFAULT_GPU_LOCK_PATH = Path("/run/gpu-arbiter/gpu.lock")
DEFAULT_COMPILER_SCRIPT = Path("/app/scripts/blender_scene_compiler.py")
DEFAULT_STAGE_COMPILER_SCRIPT = Path("/app/scripts/blender_stage_compiler.py")
DEFAULT_BLENDER_BIN = "blender"
DEFAULT_SD_CLI_BIN = "sd-cli"
DEFAULT_RHUBARB_BIN = "rhubarb"

DEFAULT_NEGATIVE_PROMPT = (
    "text, words, letters, captions, watermark, logo, signature, ui boxes, "
    "slideshow, border, blurry, distorted anatomy, extra limbs, lowres, jpeg artifacts"
)

_SAFE_EPISODE_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{2,127}$")
_SAFE_BEAT_RE = re.compile(r"^[a-zA-Z0-9_-]{1,64}$")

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


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(256 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


@contextmanager
def _optional_gpu_lock(lock_path: Path) -> Iterator[None]:
    if not lock_path.parent.exists():
        yield
        return
    lock_file = None
    try:
        lock_file = lock_path.open("a+", encoding="utf-8")
        fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX)
    except OSError:
        if lock_file is not None:
            lock_file.close()
            lock_file = None
    try:
        yield
    finally:
        if lock_file is not None:
            try:
                fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)
            finally:
                lock_file.close()


def _default_run_subprocess(argv: list[str], timeout_s: float) -> tuple[int, str, str]:
    proc = subprocess.run(
        argv,
        capture_output=True,
        text=True,
        timeout=timeout_s,
        check=False,
    )
    return proc.returncode, proc.stdout, proc.stderr


def resolve_zimage_weights(models_dir: Path = DEFAULT_MODELS_DIR) -> tuple[Path, Path, Path] | None:
    """Locate verified local Z-Image-Turbo DiT GGUF, Qwen3-4B LLM GGUF, and AE VAE safetensors."""
    zdir = models_dir / "z-image-turbo-q4-k-m"
    dit_candidates = (
        zdir / "z_image_turbo-Q4_K.gguf",
        zdir / "z-image-turbo-Q4_K_M.gguf",
        zdir / "z_image_turbo-Q3_K.gguf",
    )
    llm_candidates = (
        zdir / "Qwen3-4B-Instruct-2507-Q4_K_M.gguf",
        zdir / "qwen3-4b-Q4_K_M.gguf",
    )
    vae_candidates = (
        zdir / "ae.safetensors",
        models_dir / "ae.safetensors",
    )
    dit = next((p for p in dit_candidates if p.is_file()), None)
    llm = next((p for p in llm_candidates if p.is_file()), None)
    vae = next((p for p in vae_candidates if p.is_file()), None)
    if dit is None or llm is None or vae is None:
        return None
    return dit, llm, vae


def build_zimage_command(
    *,
    sd_cli_bin: str,
    dit_path: Path,
    llm_path: Path,
    vae_path: Path,
    prompt: str,
    output_png: Path,
    width: int,
    height: int,
    steps: int = 8,
    seed: int = 42,
    negative_prompt: str = DEFAULT_NEGATIVE_PROMPT,
) -> list[str]:
    """Build exact exec-form `sd-cli` CUDA command for low-VRAM (6 GB) Z-Image-Turbo inference."""
    # Round to nearest multiple of 64 within fast high-detail RTX 3060 canvas bounds
    safe_w = max(384, min(1024, (int(width) // 64) * 64))
    safe_h = max(384, min(1024, (int(height) // 64) * 64))
    safe_steps = max(4, min(12, int(steps)))
    clean_prompt = " ".join(str(prompt or "cinematic film still").split()).strip()[:500]
    if clean_prompt.startswith("-"):
        clean_prompt = f"cinematic scene {clean_prompt}"
    return [
        sd_cli_bin,
        "--diffusion-model",
        str(dit_path),
        "--llm",
        str(llm_path),
        "--vae",
        str(vae_path),
        "-p",
        clean_prompt,
        "-n",
        negative_prompt,
        "-W",
        str(safe_w),
        "-H",
        str(safe_h),
        "--cfg-scale",
        "1.0",
        "--steps",
        str(safe_steps),
        "--offload-to-cpu",
        "--diffusion-fa",
        "--vae-tiling",
        "--seed",
        str(max(1, int(seed))),
        "-o",
        str(output_png),
    ]


def process_art_job(
    job_path: Path,
    *,
    out_root: Path = DEFAULT_RENDER_OUT_DIR,
    models_dir: Path = DEFAULT_MODELS_DIR,
    sd_cli_bin: str = DEFAULT_SD_CLI_BIN,
    gpu_lock_path: Path = DEFAULT_GPU_LOCK_PATH,
    per_shot_timeout_s: float = 180.0,
    runner: SubprocessRunner | None = None,
) -> dict[str, Any]:
    """Render bespoke per-beat cinema keyframes via offline Z-Image-Turbo GGUF on RTX 3060."""
    payload = json.loads(job_path.read_text(encoding="utf-8"))
    episode_id = str(payload.get("episode_id") or job_path.parent.name).strip()
    if not _SAFE_EPISODE_RE.match(episode_id):
        raise ValueError(f"Unsafe episode_id in art_job.json: {episode_id!r}")

    ep_out_dir = out_root / episode_id
    ep_out_dir.mkdir(parents=True, exist_ok=True)
    result_path = ep_out_dir / "art_result.json"

    resolved_bin = (
        sd_cli_bin
        if runner is not None
        else (
            shutil.which(sd_cli_bin)
            or ("/opt/sdcpp/sd-cli" if Path("/opt/sdcpp/sd-cli").is_file() else None)
        )
    )
    weights = resolve_zimage_weights(models_dir)
    if not resolved_bin or weights is None:
        reason = (
            "sd-cli binary missing"
            if not resolved_bin
            else f"Z-Image-Turbo weights missing in {models_dir / 'z-image-turbo-q4-k-m'}"
        )
        unavail = {
            "schema_version": "1.0",
            "status": "unavailable",
            "episode_id": episode_id,
            "reason": reason,
            "shot_count": 0,
            "shots": [],
        }
        _atomic_write_json(result_path, unavail)
        return unavail

    dit_path, llm_path, vae_path = weights
    shots = list(payload.get("shots") or [])
    gen_w = int(payload.get("width") or 576)
    gen_h = int(payload.get("height") or 1024)
    steps = int(payload.get("steps") or 8)
    base_seed = int(
        payload.get("base_seed")
        or int(hashlib.sha256(episode_id.encode()).hexdigest()[:8], 16) % 100000 + 100
    )
    exec_fn = runner or _default_run_subprocess

    rendered_shots: list[dict[str, Any]] = []
    with _optional_gpu_lock(gpu_lock_path):
        for idx, shot in enumerate(shots):
            if not isinstance(shot, dict):
                continue
            raw_bid = str(shot.get("beat_id") or f"beat-{idx + 1:02d}").strip()
            beat_id = raw_bid if _SAFE_BEAT_RE.match(raw_bid) else f"beat-{idx + 1:02d}"
            prompt = str(shot.get("prompt") or "").strip()
            if not prompt:
                continue
            out_png = ep_out_dir / f"beat_{beat_id}_art.png"
            argv = build_zimage_command(
                sd_cli_bin=resolved_bin,
                dit_path=dit_path,
                llm_path=llm_path,
                vae_path=vae_path,
                prompt=prompt,
                output_png=out_png,
                width=gen_w,
                height=gen_h,
                steps=steps,
                seed=base_seed + idx * 17,
            )
            t0 = time.monotonic()
            code, _stdout, stderr = exec_fn(argv, per_shot_timeout_s)
            elapsed = round(time.monotonic() - t0, 2)
            if code != 0 or not out_png.is_file() or out_png.stat().st_size == 0:
                err_tail = stderr.strip()[-300:] or f"sd-cli exited {code}"
                logger.warning(
                    "Z-Image-Turbo failed on %s/%s (%.1fs): %s",
                    episode_id,
                    beat_id,
                    elapsed,
                    err_tail,
                )
                continue
            logger.info(
                "Rendered Z-Image-Turbo frame %s/%s (%dx%d, %d steps) in %.1fs",
                episode_id,
                beat_id,
                gen_w,
                gen_h,
                steps,
                elapsed,
            )
            rendered_shots.append(
                {
                    "beat_id": beat_id,
                    "engine": "z-image-turbo-gguf",
                    "filename": out_png.name,
                    "media_path": str(out_png),
                    "sha256": _sha256_file(out_png),
                    "elapsed_sec": elapsed,
                }
            )

    doc = {
        "schema_version": "1.0",
        "status": "ok" if rendered_shots else "error",
        "episode_id": episode_id,
        "engine": "z-image-turbo-gguf",
        "license_code": "Apache-2.0",
        "width": gen_w,
        "height": gen_h,
        "shot_count": len(rendered_shots),
        "shots": rendered_shots,
    }
    _atomic_write_json(result_path, doc)
    return doc


def build_gpu_probe_command(blender_bin: str = DEFAULT_BLENDER_BIN) -> list[str]:
    """Build fast headless OpenGL/EGL GPU renderer probe command (Phase 14)."""
    probe_expr = (
        "import bpy, gpu; "
        "bpy.context.scene.render.engine='BLENDER_EEVEE_NEXT'; "
        "bpy.context.scene.render.resolution_x=64; "
        "bpy.context.scene.render.resolution_y=64; "
        "bpy.context.scene.eevee.taa_render_samples=1; "
        "bpy.context.scene.render.filepath='/tmp/_vi_gpu_probe.png'; "
        "bpy.ops.render.render(write_still=False); "
        "print(gpu.platform.renderer_get())"
    )
    return [
        blender_bin,
        "--background",
        "--factory-startup",
        "--disable-autoexec",
        "--gpu-backend",
        "opengl",
        "--python-expr",
        probe_expr,
    ]


def probe_blender_gpu(
    *,
    blender_bin: str = DEFAULT_BLENDER_BIN,
    runner: SubprocessRunner | None = None,
    timeout_s: float = 20.0,
) -> str:
    """Run non-fatal GPU EGL probe on startup and return detected renderer string."""
    exec_fn = runner or _default_run_subprocess
    try:
        code, stdout, stderr = exec_fn(build_gpu_probe_command(blender_bin), timeout_s)
        lines = [ln.strip() for ln in (stdout or "").splitlines() if ln.strip()]
        if code == 0 and lines:
            return lines[-1]
        return f"probe_unavailable(code={code}): {(stderr or '').strip()[-120:]}"
    except Exception as exc:
        return f"probe_error: {exc}"


def build_rhubarb_command(
    wav_path: Path,
    cues_out_path: Path,
    *,
    rhubarb_bin: str = DEFAULT_RHUBARB_BIN,
) -> list[str]:
    """Build offline Rhubarb Lip Sync v1.14.0 JSON viseme command."""
    for label, p in (("wav_path", wav_path), ("cues_out_path", cues_out_path)):
        if str(p).startswith("-"):
            raise ValueError(f"{label} cannot start with '-': {p!s}")
    return [
        rhubarb_bin,
        "-f",
        "json",
        "--extendedShapes",
        "GHX",
        "-o",
        str(cues_out_path),
        str(wav_path),
    ]


def generate_rhubarb_cues_for_bundle(
    bundle_dir: Path,
    *,
    cues_out_dir: Path | None = None,
    rhubarb_bin: str = DEFAULT_RHUBARB_BIN,
    runner: SubprocessRunner | None = None,
    per_beat_timeout_s: float = 45.0,
) -> list[str]:
    """Run offline Rhubarb on every `beat_*.wav` slice into writable `cues_out_dir`."""
    resolved_bin = (
        rhubarb_bin
        if runner is not None
        else (
            shutil.which(rhubarb_bin)
            or ("/opt/rhubarb/rhubarb" if Path("/opt/rhubarb/rhubarb").is_file() else None)
        )
    )
    if not resolved_bin:
        logger.debug("Rhubarb binary not found; stage compiler will use synthetic cadence fallback")
        return []

    target_dir = cues_out_dir or bundle_dir
    target_dir.mkdir(parents=True, exist_ok=True)
    exec_fn = runner or _default_run_subprocess
    generated: list[str] = []
    for wav_path in sorted(bundle_dir.glob("beat_*.wav")):
        cues_path = target_dir / f"{wav_path.stem}_cues.json"
        if cues_path.is_file() and cues_path.stat().st_size > 2:
            continue
        argv = build_rhubarb_command(wav_path, cues_path, rhubarb_bin=resolved_bin)
        try:
            code, _stdout, stderr = exec_fn(argv, per_beat_timeout_s)
            if code == 0 and cues_path.is_file():
                generated.append(cues_path.name)
            else:
                logger.warning(
                    "Rhubarb skipped %s (code=%s): %s",
                    wav_path.name,
                    code,
                    (stderr or "").strip()[-160:],
                )
        except Exception as exc:
            logger.warning("Rhubarb failed for %s: %s", wav_path.name, exc)
    return generated


def build_blender_command(
    job_path: Path,
    out_dir: Path,
    *,
    blender_bin: str = DEFAULT_BLENDER_BIN,
    compiler_script: Path = DEFAULT_COMPILER_SCRIPT,
    gpu_backend: str | None = None,
) -> list[str]:
    """Build headless Blender args (`--background --factory-startup --disable-autoexec`)."""
    for label, p in (("job_path", job_path), ("out_dir", out_dir), ("compiler", compiler_script)):
        if str(p).startswith("-"):
            raise ValueError(f"{label} cannot start with '-': {p!s}")
    cmd = [
        blender_bin,
        "--background",
        "--factory-startup",
        "--disable-autoexec",
    ]
    if gpu_backend:
        cmd.extend(["--gpu-backend", gpu_backend])
    cmd.extend(
        [
            "--python-exit-code",
            "1",
            "--python",
            str(compiler_script),
            "--",
            str(job_path),
            str(out_dir),
        ]
    )
    return cmd


def process_blender_job(
    job_path: Path,
    *,
    out_root: Path = DEFAULT_RENDER_OUT_DIR,
    blender_bin: str = DEFAULT_BLENDER_BIN,
    compiler_script: Path = DEFAULT_COMPILER_SCRIPT,
    stage_compiler_script: Path = DEFAULT_STAGE_COMPILER_SCRIPT,
    rhubarb_bin: str = DEFAULT_RHUBARB_BIN,
    gpu_lock_path: Path = DEFAULT_GPU_LOCK_PATH,
    timeout_s: float = 600.0,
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

    is_stage_3d = (
        str(payload.get("compiler") or "").strip().lower() == "stage_3d"
        or str(payload.get("schema_version") or "").strip() == "3.0"
        or str(payload.get("render_mode") or "").strip().lower() == "stage_3d"
    )
    if is_stage_3d:
        generate_rhubarb_cues_for_bundle(
            job_path.parent,
            cues_out_dir=ep_out_dir,
            rhubarb_bin=rhubarb_bin,
            runner=runner,
        )
        effective_script = stage_compiler_script
        effective_timeout = max(timeout_s, 1200.0)
        gpu_backend: str | None = "opengl"
    else:
        effective_script = compiler_script
        effective_timeout = timeout_s
        gpu_backend = None

    argv = build_blender_command(
        job_path,
        ep_out_dir,
        blender_bin=blender_bin,
        compiler_script=effective_script,
        gpu_backend=gpu_backend,
    )
    exec_fn = runner or _default_run_subprocess
    try:
        with _optional_gpu_lock(gpu_lock_path):
            code, _stdout, stderr = exec_fn(argv, effective_timeout)
    except subprocess.TimeoutExpired:
        err_msg = f"blender timed out after {effective_timeout:.0f}s"
        error_doc = {
            "schema_version": "3.0" if is_stage_3d else "2.0",
            "status": "error",
            "episode_id": episode_id,
            "error": err_msg,
        }
        _atomic_write_json(result_path, error_doc)
        raise RuntimeError(f"Blender render timed out for {episode_id}: {err_msg}") from None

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
        doc = dict(json.loads(result_path.read_text(encoding="utf-8")))
        # Ensure animated clip & midpoint PNG fields are normalized for downstream pipeline_runner
        shots_norm: list[dict[str, Any]] = []
        for shot in doc.get("shots", []):
            if not isinstance(shot, dict):
                continue
            item = dict(shot)
            bid = str(item.get("beat_id") or "")
            if bid and not item.get("video_filename"):
                cand_mp4 = ep_out_dir / f"beat_{bid}_3d.mp4"
                if cand_mp4.is_file():
                    item["video_filename"] = cand_mp4.name
                    item["video_path"] = str(cand_mp4)
            if bid and not item.get("filename"):
                cand_mid = ep_out_dir / f"beat_{bid}_mid.png"
                cand_png = ep_out_dir / f"beat_{bid}_3d.png"
                if cand_mid.is_file():
                    item["filename"] = cand_mid.name
                    item["media_path"] = str(cand_mid)
                elif cand_png.is_file():
                    item["filename"] = cand_png.name
                    item["media_path"] = str(cand_png)
            shots_norm.append(item)
        if shots_norm:
            doc["shots"] = shots_norm
        return doc

    # Fallback discovery when external Blender script emitted files directly without result JSON
    discovered: list[dict[str, Any]] = []
    for shot in payload.get("shots", []):
        if not isinstance(shot, dict):
            continue
        bid = str(shot.get("beat_id") or "")
        if not bid:
            continue
        mp4 = ep_out_dir / f"beat_{bid}_3d.mp4"
        mid = ep_out_dir / f"beat_{bid}_mid.png"
        png = ep_out_dir / f"beat_{bid}_3d.png"
        if mp4.is_file() or mid.is_file() or png.is_file():
            entry: dict[str, Any] = {"beat_id": bid}
            if mp4.is_file():
                entry["video_filename"] = mp4.name
                entry["video_path"] = str(mp4)
                entry["video_sha256"] = _sha256_file(mp4)
                entry["render_mode"] = "animation"
            img = mid if mid.is_file() else (png if png.is_file() else None)
            if img is not None:
                entry["filename"] = img.name
                entry["media_path"] = str(img)
                entry["sha256"] = _sha256_file(img)
            discovered.append(entry)

    fallback_doc = {
        "schema_version": "2.0",
        "status": "ok",
        "episode_id": episode_id,
        "shot_count": len(discovered),
        "shots": discovered,
        "license_code": "ORIGINAL",
    }
    _atomic_write_json(result_path, fallback_doc)
    return fallback_doc


def scan_once(
    *,
    bundles_dir: Path = DEFAULT_BUNDLES_DIR,
    out_root: Path = DEFAULT_RENDER_OUT_DIR,
    models_dir: Path = DEFAULT_MODELS_DIR,
    blender_bin: str = DEFAULT_BLENDER_BIN,
    sd_cli_bin: str = DEFAULT_SD_CLI_BIN,
    rhubarb_bin: str = DEFAULT_RHUBARB_BIN,
    compiler_script: Path = DEFAULT_COMPILER_SCRIPT,
    stage_compiler_script: Path = DEFAULT_STAGE_COMPILER_SCRIPT,
    gpu_lock_path: Path = DEFAULT_GPU_LOCK_PATH,
    runner: SubprocessRunner | None = None,
) -> list[str]:
    """Process any pending `art_job.json` or `blender_job.json` lacking its result JSON."""
    if not bundles_dir.exists():
        return []
    completed: list[str] = []

    for art_path in sorted(bundles_dir.glob("*/art_job.json")):
        episode_id = art_path.parent.name
        if not _SAFE_EPISODE_RE.match(episode_id):
            continue
        result_path = out_root / episode_id / "art_result.json"
        if result_path.exists():
            continue
        try:
            res = process_art_job(
                art_path,
                out_root=out_root,
                models_dir=models_dir,
                sd_cli_bin=sd_cli_bin,
                gpu_lock_path=gpu_lock_path,
                runner=runner,
            )
            logger.info(
                "Processed Z-Image-Turbo art job for %s (status=%s, shots=%d)",
                episode_id,
                res.get("status"),
                int(res.get("shot_count", 0)),
            )
            completed.append(episode_id)
        except Exception:
            logger.exception("Art job failed for %s", episode_id)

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
                stage_compiler_script=stage_compiler_script,
                rhubarb_bin=rhubarb_bin,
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
    models_dir = Path(os.environ.get("VI_MODELS_DIR", str(DEFAULT_MODELS_DIR)))
    blender_bin = os.environ.get("VI_BLENDER_BIN", DEFAULT_BLENDER_BIN)
    sd_cli_bin = os.environ.get("VI_SD_CLI_BIN", DEFAULT_SD_CLI_BIN)
    rhubarb_bin = os.environ.get("VI_RHUBARB_BIN", DEFAULT_RHUBARB_BIN)
    compiler_script = Path(os.environ.get("VI_BLENDER_COMPILER", str(DEFAULT_COMPILER_SCRIPT)))
    stage_compiler_script = Path(
        os.environ.get("VI_BLENDER_STAGE_COMPILER", str(DEFAULT_STAGE_COMPILER_SCRIPT))
    )
    poll_seconds = max(1.0, float(os.environ.get("VI_BLENDER_POLL_SECONDS", "2")))

    has_sd = bool(shutil.which(sd_cli_bin) or Path("/opt/sdcpp/sd-cli").is_file())
    has_zimage = resolve_zimage_weights(models_dir) is not None
    has_rhubarb = bool(shutil.which(rhubarb_bin) or Path("/opt/rhubarb/rhubarb").is_file())
    gpu_renderer = probe_blender_gpu(blender_bin=blender_bin)
    logger.info(
        "vi-blender ready (network_mode=none, hf_offline=1, gpu_renderer=%s, rhubarb=%s, "
        "sd_cli=%s, zimage_ready=%s, bundles=%s, out=%s)",
        gpu_renderer,
        has_rhubarb,
        has_sd,
        has_zimage,
        bundles_dir,
        out_root,
    )
    try:
        while not stop:
            with contextlib.suppress(Exception):
                scan_once(
                    bundles_dir=bundles_dir,
                    out_root=out_root,
                    models_dir=models_dir,
                    blender_bin=blender_bin,
                    sd_cli_bin=sd_cli_bin,
                    rhubarb_bin=rhubarb_bin,
                    compiler_script=compiler_script,
                    stage_compiler_script=stage_compiler_script,
                )
            time.sleep(poll_seconds)
    finally:
        logger.info("vi-blender stopped cleanly.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
