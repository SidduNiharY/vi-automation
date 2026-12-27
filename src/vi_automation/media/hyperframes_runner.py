"""Pinned HyperFrames v0.10.43 command builder and runner (scripts/run_node.sh + plugin-cli.mjs)."""

from __future__ import annotations

import asyncio
import json
import platform
from enum import StrEnum
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from vi_automation.media.archify_runner import SubprocessExecutor

DEFAULT_RUN_NODE_SH = Path("scripts/run_node.sh")
DEFAULT_HYPERFRAMES_CLI = (
    Path.home() / ".gemini/config/plugins/hyperframes/skills/hyperframes/scripts/plugin-cli.mjs"
)


class UnsupportedRenderModeError(ValueError):
    """Raised on incompatible render flags (e.g. --docker --gpu on arm64 macOS)."""


class RenderHostMode(StrEnum):
    """Verified HyperFrames host execution profiles."""

    MAC_NATIVE_GPU = "mac_native_gpu"
    TUF_DOCKER_CPU = "tuf_docker_cpu"
    TUF_DOCKER_NVENC = "tuf_docker_nvenc"


class HyperFramesRenderOptions(BaseModel):
    """Execution options for HyperFrames v0.10.43 renders."""

    model_config = ConfigDict(extra="forbid")

    host_mode: RenderHostMode = RenderHostMode.MAC_NATIVE_GPU
    use_docker: bool = False
    use_gpu: bool = True
    workers: int = Field(default=4, ge=1, le=16)
    quality: str = Field(default="delivery")
    platform_system: str = Field(default_factory=platform.system)
    platform_machine: str = Field(default_factory=platform.machine)


class _AsyncExecExecutor:
    async def run(self, argv: list[str], *, cwd: Path | None = None) -> tuple[int, str, str]:
        proc = await asyncio.create_subprocess_exec(
            *argv,
            cwd=str(cwd) if cwd else None,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout_b, stderr_b = await proc.communicate()
        return (
            proc.returncode if proc.returncode is not None else 1,
            stdout_b.decode("utf-8", errors="replace"),
            stderr_b.decode("utf-8", errors="replace"),
        )


def _assert_not_flag_path(path: Path) -> None:
    if str(path).startswith("-"):
        raise ValueError(f"Path argument cannot start with '-': {path!s}")


class HyperFramesRunner:
    """Runs HyperFrames v0.10.43 strictly via scripts/run_node.sh + plugin-cli.mjs (never npx)."""

    def __init__(
        self,
        *,
        run_node_script: Path = DEFAULT_RUN_NODE_SH,
        plugin_cli_mjs: Path = DEFAULT_HYPERFRAMES_CLI,
        executor: SubprocessExecutor | None = None,
    ) -> None:
        self.run_node_script = run_node_script
        self.plugin_cli_mjs = plugin_cli_mjs
        self._executor: SubprocessExecutor = executor or _AsyncExecExecutor()

    def _base_argv(self) -> list[str]:
        return [str(self.run_node_script), str(self.plugin_cli_mjs)]

    def build_check_command(
        self,
        project_dir: Path,
        *,
        strict: bool = True,
        frame_check: bool = True,
        safe_zone: str | None = "shorts",
    ) -> list[str]:
        """Build `hyperframes check --json --strict --frame-check --safe-zone shorts` argv."""
        _assert_not_flag_path(project_dir)
        argv = [*self._base_argv(), "check", str(project_dir), "--json"]
        if strict:
            argv.append("--strict")
        if frame_check:
            argv.append("--frame-check")
        if safe_zone:
            if safe_zone not in {"shorts", "reels", "youtube"}:
                raise ValueError(f"Unsupported safe_zone {safe_zone!r}")
            argv.extend(["--safe-zone", safe_zone])
        return argv

    def build_snapshot_command(
        self,
        project_dir: Path,
        output_dir: Path,
        *,
        review: bool = True,
    ) -> list[str]:
        """Build `hyperframes snapshot --review` argv for visual frame-sheet inspection."""
        _assert_not_flag_path(project_dir)
        _assert_not_flag_path(output_dir)
        argv = [*self._base_argv(), "snapshot", str(project_dir)]
        if review:
            argv.append("--review")
        argv.extend(["--output", str(output_dir)])
        return argv

    def build_render_command(
        self,
        project_dir: Path,
        output_mp4: Path,
        *,
        width: int,
        height: int,
        fps: int = 30,
        options: HyperFramesRenderOptions | None = None,
    ) -> list[str]:
        """Build `hyperframes render` argv enforcing Mac arm64 --docker --gpu prohibition."""
        _assert_not_flag_path(project_dir)
        _assert_not_flag_path(output_mp4)
        opts = options or HyperFramesRenderOptions()

        is_arm64_mac = (
            opts.platform_system.lower() == "darwin"
            and opts.platform_machine.lower()
            in {
                "arm64",
                "aarch64",
            }
        )
        if is_arm64_mac and opts.use_docker and opts.use_gpu:
            raise UnsupportedRenderModeError(
                "HyperFrames --docker --gpu is explicitly forbidden on arm64 macOS; "
                "use native macOS --gpu (VideoToolbox + Metal) or TUF Linux Docker."
            )

        if opts.quality not in {"looks", "delivery", "draft"}:
            raise ValueError(f"Unsupported HyperFrames quality preset {opts.quality!r}")

        argv = [
            *self._base_argv(),
            "render",
            str(project_dir),
            "--output",
            str(output_mp4),
            "--width",
            str(width),
            "--height",
            str(height),
            "--fps",
            str(fps),
            "--workers",
            str(opts.workers),
            "--quality",
            opts.quality,
        ]

        if opts.host_mode == RenderHostMode.MAC_NATIVE_GPU:
            if opts.use_docker and is_arm64_mac:
                raise UnsupportedRenderModeError(
                    "MAC_NATIVE_GPU mode cannot combine --docker with arm64 macOS."
                )
            if opts.use_gpu:
                argv.append("--gpu")
        elif opts.host_mode == RenderHostMode.TUF_DOCKER_CPU:
            if opts.use_docker:
                argv.append("--docker")
        elif opts.host_mode == RenderHostMode.TUF_DOCKER_NVENC:
            if is_arm64_mac:
                raise UnsupportedRenderModeError(
                    "TUF_DOCKER_NVENC is unsupported on arm64 macOS hosts."
                )
            if opts.use_docker:
                argv.append("--docker")
            if opts.use_gpu:
                argv.append("--gpu")

        return argv

    async def run_check(
        self,
        project_dir: Path,
        *,
        strict: bool = True,
        frame_check: bool = True,
        safe_zone: str | None = "shorts",
    ) -> dict[str, Any]:
        argv = self.build_check_command(
            project_dir, strict=strict, frame_check=frame_check, safe_zone=safe_zone
        )
        code, stdout, stderr = await self._executor.run(argv)
        if not stdout.strip():
            raise RuntimeError(
                f"hyperframes check produced no JSON (exit {code}): {stderr.strip()}"
            )
        return dict(json.loads(stdout))

    async def run_snapshot(
        self,
        project_dir: Path,
        output_dir: Path,
        *,
        review: bool = True,
    ) -> Path:
        output_dir.mkdir(parents=True, exist_ok=True)
        argv = self.build_snapshot_command(project_dir, output_dir, review=review)
        code, _stdout, stderr = await self._executor.run(argv)
        if code != 0:
            raise RuntimeError(f"hyperframes snapshot failed (exit {code}): {stderr.strip()}")
        return output_dir

    async def render_composition(
        self,
        project_dir: Path,
        output_mp4: Path,
        width: int,
        height: int,
        fps: int = 30,
        *,
        options: HyperFramesRenderOptions | None = None,
    ) -> Path:
        """Render a HyperFrames HTML+GSAP composition to MP4 (CompositorEngine)."""
        output_mp4.parent.mkdir(parents=True, exist_ok=True)
        argv = self.build_render_command(
            project_dir,
            output_mp4,
            width=width,
            height=height,
            fps=fps,
            options=options,
        )
        code, _stdout, stderr = await self._executor.run(argv)
        if code != 0:
            raise RuntimeError(f"hyperframes render failed (exit {code}): {stderr.strip()}")
        return output_mp4
