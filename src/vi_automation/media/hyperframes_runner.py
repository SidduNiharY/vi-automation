"""Pinned HyperFrames v0.10.43 command builder and runner (scripts/run_node.sh + plugin-cli.mjs)."""

from __future__ import annotations

import asyncio
import json
import platform
from enum import StrEnum
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from vi_automation.media.archify_runner import SubprocessExecutor

DEFAULT_RUN_NODE_SH = Path("scripts/run_node.sh")
DEFAULT_HYPERFRAMES_CLI = (
    Path.home() / ".gemini/config/plugins/hyperframes/skills/hyperframes/scripts/plugin-cli.mjs"
)

MeasureMode = Literal["face", "hands", "ink", "cuts", "events", "frames"]
MEASURE_MODES: tuple[MeasureMode, ...] = ("face", "hands", "ink", "cuts", "events", "frames")

TimelineOperation = Literal["move", "trim", "split", "apply", "undo"]
TIMELINE_OPERATIONS: tuple[TimelineOperation, ...] = ("move", "trim", "split", "apply", "undo")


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


class BeatDetectionResult(BaseModel):
    """Typed result parsed from `hyperframes beats <audio> --json`."""

    model_config = ConfigDict(extra="forbid")

    bpm: float = Field(gt=0.0)
    beat_timestamps_s: list[float] = Field(default_factory=list)
    downbeat_timestamps_s: list[float] = Field(default_factory=list)
    duration_s: float | None = Field(default=None, ge=0.0)


class MeasureResult(BaseModel):
    """Typed result parsed from `hyperframes measure <mode> <target> --json`."""

    model_config = ConfigDict(extra="forbid")

    mode: MeasureMode
    metrics: dict[str, Any] = Field(default_factory=dict)
    items: list[dict[str, Any]] = Field(default_factory=list)
    passed: bool = True
    warnings: list[str] = Field(default_factory=list)


class TimelineEditResult(BaseModel):
    """Typed result parsed from `hyperframes timeline <op> <project> --json`."""

    model_config = ConfigDict(extra="forbid")

    operation: TimelineOperation
    applied: bool = True
    affected_ids: list[str] = Field(default_factory=list)
    can_undo: bool = True
    summary: str = ""


class CatalogEntry(BaseModel):
    """Single local HyperFrames registry entry returned by `catalog --on-device`."""

    model_config = ConfigDict(extra="forbid")

    block_id: str = Field(min_length=1)
    title: str = Field(min_length=1)
    category: str = Field(default="general", min_length=1)
    score: float | None = None
    on_device: bool = True


class BatchRenderRow(BaseModel):
    """Single variant row in a HyperFrames `render --batch rows.json` manifest."""

    model_config = ConfigDict(extra="forbid")

    row_id: str = Field(min_length=1)
    output_filename: str = Field(min_length=1)
    props: dict[str, Any] = Field(default_factory=dict)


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


def _assert_not_flag_text(value: str, label: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise ValueError(f"{label} must not be empty")
    if cleaned.startswith("-"):
        raise ValueError(f"{label} cannot start with '-': {cleaned!r}")
    return cleaned


def parse_beats_json(raw_json: str) -> BeatDetectionResult:
    """Parse JSON emitted by `hyperframes beats <audio> --json`."""
    payload = json.loads(raw_json)
    if not isinstance(payload, dict):
        raise ValueError("hyperframes beats JSON payload must be an object")

    raw_bpm = payload.get("bpm") or payload.get("tempo_bpm")
    if raw_bpm is None:
        raise ValueError("hyperframes beats JSON missing required 'bpm' field")

    raw_beats = (
        payload.get("beat_timestamps_s") or payload.get("beats") or payload.get("timestamps") or []
    )
    raw_downbeats = payload.get("downbeat_timestamps_s") or payload.get("downbeats") or []
    raw_duration = payload.get("duration_s", payload.get("duration"))

    return BeatDetectionResult(
        bpm=float(raw_bpm),
        beat_timestamps_s=[float(t) for t in raw_beats],
        downbeat_timestamps_s=[float(t) for t in raw_downbeats],
        duration_s=float(raw_duration) if raw_duration is not None else None,
    )


def parse_measure_json(mode: MeasureMode, raw_json: str) -> MeasureResult:
    """Parse JSON emitted by `hyperframes measure <mode> <target> --json`."""
    if mode not in MEASURE_MODES:
        raise ValueError(f"Unsupported HyperFrames measure mode: {mode!r}")

    payload = json.loads(raw_json)
    if not isinstance(payload, dict):
        raise ValueError("hyperframes measure JSON payload must be an object")

    raw_items = (
        payload.get("items")
        or payload.get(mode)
        or payload.get("detections")
        or payload.get("events")
        or []
    )
    items = [dict(entry) for entry in raw_items if isinstance(entry, dict)]

    raw_metrics = payload.get("metrics")
    if isinstance(raw_metrics, dict):
        metrics = dict(raw_metrics)
    else:
        reserved = {"mode", "items", "detections", "events", "passed", "ok", "warnings", mode}
        metrics = {k: v for k, v in payload.items() if k not in reserved}

    warnings = [str(w) for w in payload.get("warnings", [])]
    passed = bool(payload.get("passed", payload.get("ok", True)))
    return MeasureResult(
        mode=mode,
        metrics=metrics,
        items=items,
        passed=passed,
        warnings=warnings,
    )


def parse_timeline_json(operation: TimelineOperation, raw_json: str) -> TimelineEditResult:
    """Parse JSON emitted by `hyperframes timeline <op> <project> --json`."""
    if operation not in TIMELINE_OPERATIONS:
        raise ValueError(f"Unsupported HyperFrames timeline operation: {operation!r}")

    payload = json.loads(raw_json)
    if not isinstance(payload, dict):
        raise ValueError("hyperframes timeline JSON payload must be an object")

    affected = payload.get("affected_ids") or payload.get("clips") or []
    return TimelineEditResult(
        operation=operation,
        applied=bool(payload.get("applied", payload.get("ok", True))),
        affected_ids=[str(cid) for cid in affected],
        can_undo=bool(payload.get("can_undo", operation != "undo")),
        summary=str(payload.get("summary", payload.get("message", ""))),
    )


def parse_catalog_json(raw_json: str) -> list[CatalogEntry]:
    """Parse JSON emitted by `hyperframes catalog --on-device --json`."""
    payload = json.loads(raw_json)
    raw_entries: list[Any]
    if isinstance(payload, list):
        raw_entries = payload
    elif isinstance(payload, dict):
        raw_entries = list(payload.get("results") or payload.get("entries") or [])
    else:
        raise ValueError("hyperframes catalog JSON payload must be a list or object")

    entries: list[CatalogEntry] = []
    for item in raw_entries:
        if not isinstance(item, dict):
            continue
        block_id = str(item.get("block_id") or item.get("id") or "").strip()
        if not block_id:
            continue
        title = str(item.get("title") or item.get("name") or block_id).strip()
        category = str(item.get("category") or "general").strip() or "general"
        score_val = item.get("score")
        entries.append(
            CatalogEntry(
                block_id=block_id,
                title=title,
                category=category,
                score=float(score_val) if score_val is not None else None,
                on_device=bool(item.get("on_device", True)),
            )
        )
    return entries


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

    def _append_host_mode_flags(self, argv: list[str], opts: HyperFramesRenderOptions) -> None:
        is_arm64_mac = (
            opts.platform_system.lower() == "darwin"
            and opts.platform_machine.lower() in {"arm64", "aarch64"}
        )
        if is_arm64_mac and opts.use_docker and opts.use_gpu:
            raise UnsupportedRenderModeError(
                "HyperFrames --docker --gpu is explicitly forbidden on arm64 macOS; "
                "use native macOS --gpu (VideoToolbox + Metal) or TUF Linux Docker."
            )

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

    def build_beats_command(
        self,
        audio_path: Path,
        *,
        min_bpm: int | None = None,
        max_bpm: int | None = None,
    ) -> list[str]:
        """Build offline `hyperframes beats <audio> --json` argv for BPM & beat-grid extraction."""
        _assert_not_flag_path(audio_path)
        if min_bpm is not None and (min_bpm < 40 or min_bpm > 240):
            raise ValueError(f"min_bpm ({min_bpm}) must be in [40, 240]")
        if max_bpm is not None and (max_bpm < 40 or max_bpm > 260):
            raise ValueError(f"max_bpm ({max_bpm}) must be in [40, 260]")
        if min_bpm is not None and max_bpm is not None and min_bpm >= max_bpm:
            raise ValueError(f"min_bpm ({min_bpm}) must be less than max_bpm ({max_bpm})")

        argv = [*self._base_argv(), "beats", str(audio_path), "--json"]
        if min_bpm is not None:
            argv.extend(["--min-bpm", str(min_bpm)])
        if max_bpm is not None:
            argv.extend(["--max-bpm", str(max_bpm)])
        return argv

    def build_measure_command(
        self,
        target_path: Path,
        mode: MeasureMode,
        *,
        threshold: float | None = None,
        output_json: bool = True,
    ) -> list[str]:
        """Build offline `hyperframes measure <face|hands|ink|cuts|events|frames>` argv."""
        if mode not in MEASURE_MODES:
            raise ValueError(f"Unsupported HyperFrames measure mode: {mode!r}")
        _assert_not_flag_path(target_path)

        argv = [*self._base_argv(), "measure", mode, str(target_path)]
        if threshold is not None:
            if threshold <= 0.0:
                raise ValueError("measure threshold must be positive")
            argv.extend(["--threshold", f"{threshold:.4f}"])
        if output_json:
            argv.append("--json")
        return argv

    def build_timeline_command(
        self,
        project_dir: Path,
        operation: TimelineOperation,
        *,
        clip_id: str | None = None,
        start_s: float | None = None,
        end_s: float | None = None,
        at_s: float | None = None,
        delta_s: float | None = None,
        patch_file: Path | None = None,
        output_json: bool = True,
    ) -> list[str]:
        """Build surgical `hyperframes timeline <move|trim|split|apply|undo>` argv."""
        if operation not in TIMELINE_OPERATIONS:
            raise ValueError(f"Unsupported HyperFrames timeline operation: {operation!r}")
        _assert_not_flag_path(project_dir)

        argv = [*self._base_argv(), "timeline", operation, str(project_dir)]
        if operation in {"move", "trim", "split"}:
            if not clip_id:
                raise ValueError(f"timeline {operation!r} requires clip_id")
            argv.extend(["--clip", _assert_not_flag_text(clip_id, "clip_id")])
        elif clip_id is not None:
            argv.extend(["--clip", _assert_not_flag_text(clip_id, "clip_id")])

        if operation == "move":
            if start_s is None and delta_s is None:
                raise ValueError("timeline 'move' requires start_s or delta_s")
            if start_s is not None:
                if start_s < 0.0:
                    raise ValueError("start_s must be >= 0")
                argv.extend(["--start", f"{start_s:.4f}"])
            if delta_s is not None:
                argv.extend(["--delta", f"{delta_s:.4f}"])
        elif operation == "trim":
            if start_s is None and end_s is None:
                raise ValueError("timeline 'trim' requires start_s and/or end_s")
            if start_s is not None:
                if start_s < 0.0:
                    raise ValueError("start_s must be >= 0")
                argv.extend(["--start", f"{start_s:.4f}"])
            if end_s is not None:
                if end_s <= 0.0:
                    raise ValueError("end_s must be > 0")
                argv.extend(["--end", f"{end_s:.4f}"])
            if start_s is not None and end_s is not None and end_s <= start_s:
                raise ValueError("timeline 'trim' requires end_s > start_s")
        elif operation == "split":
            if at_s is None or at_s <= 0.0:
                raise ValueError("timeline 'split' requires at_s > 0")
            argv.extend(["--at", f"{at_s:.4f}"])
        elif operation == "apply":
            if patch_file is None:
                raise ValueError("timeline 'apply' requires patch_file")
            _assert_not_flag_path(patch_file)
            argv.extend(["--patch", str(patch_file)])

        if output_json:
            argv.append("--json")
        return argv

    def build_media_treatment_command(
        self,
        input_media: Path,
        output_media: Path,
        *,
        preset: str,
        intensity: float = 1.0,
        output_json: bool = True,
    ) -> list[str]:
        """Build offline `hyperframes media-treatment` argv for deterministic clip grading."""
        _assert_not_flag_path(input_media)
        _assert_not_flag_path(output_media)
        safe_preset = _assert_not_flag_text(preset, "preset")
        if not (0.0 < intensity <= 2.0):
            raise ValueError(f"media-treatment intensity ({intensity}) must be in (0.0, 2.0]")

        argv = [
            *self._base_argv(),
            "media-treatment",
            str(input_media),
            "--output",
            str(output_media),
            "--preset",
            safe_preset,
            "--intensity",
            f"{intensity:.2f}",
        ]
        if output_json:
            argv.append("--json")
        return argv

    def build_grade_compare_command(
        self,
        baseline_media: Path,
        candidate_media: Path,
        output_sheet: Path,
        *,
        output_json: bool = True,
    ) -> list[str]:
        """Build offline `hyperframes grade-compare` argv for side-by-side color inspection."""
        _assert_not_flag_path(baseline_media)
        _assert_not_flag_path(candidate_media)
        _assert_not_flag_path(output_sheet)
        argv = [
            *self._base_argv(),
            "grade-compare",
            str(baseline_media),
            str(candidate_media),
            "--output",
            str(output_sheet),
        ]
        if output_json:
            argv.append("--json")
        return argv

    def build_catalog_command(
        self,
        query: str = "",
        *,
        category: str | None = None,
        limit: int = 20,
        on_device: bool = True,
        output_json: bool = True,
    ) -> list[str]:
        """Build strictly offline `hyperframes catalog --on-device` argv (zero network calls)."""
        if not on_device:
            raise ValueError(
                "Offline policy: hyperframes catalog must run with on_device=True (--on-device)."
            )
        if not (1 <= limit <= 200):
            raise ValueError(f"catalog limit ({limit}) must be in [1, 200]")

        argv = [*self._base_argv(), "catalog", "--on-device", "--limit", str(limit)]
        if query.strip():
            argv.extend(["--query", _assert_not_flag_text(query, "query")])
        if category is not None:
            argv.extend(["--category", _assert_not_flag_text(category, "category")])
        if output_json:
            argv.append("--json")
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
        self._append_host_mode_flags(argv, opts)
        return argv

    def build_batch_render_command(
        self,
        project_dir: Path,
        rows_json: Path,
        output_dir: Path,
        *,
        width: int,
        height: int,
        fps: int = 60,
        options: HyperFramesRenderOptions | None = None,
    ) -> list[str]:
        """Build `hyperframes render --batch rows.json` argv for A/B hook variant rendering."""
        _assert_not_flag_path(project_dir)
        _assert_not_flag_path(rows_json)
        _assert_not_flag_path(output_dir)
        opts = options or HyperFramesRenderOptions()

        if opts.quality not in {"looks", "delivery", "draft"}:
            raise ValueError(f"Unsupported HyperFrames quality preset {opts.quality!r}")

        argv = [
            *self._base_argv(),
            "render",
            str(project_dir),
            "--batch",
            str(rows_json),
            "--output",
            str(output_dir),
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
        self._append_host_mode_flags(argv, opts)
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

    async def run_beats(
        self,
        audio_path: Path,
        *,
        min_bpm: int | None = None,
        max_bpm: int | None = None,
    ) -> BeatDetectionResult:
        argv = self.build_beats_command(audio_path, min_bpm=min_bpm, max_bpm=max_bpm)
        code, stdout, stderr = await self._executor.run(argv)
        if code != 0 or not stdout.strip():
            raise RuntimeError(f"hyperframes beats failed (exit {code}): {stderr.strip()}")
        return parse_beats_json(stdout)

    async def run_measure(
        self,
        target_path: Path,
        mode: MeasureMode,
        *,
        threshold: float | None = None,
    ) -> MeasureResult:
        argv = self.build_measure_command(target_path, mode, threshold=threshold, output_json=True)
        code, stdout, stderr = await self._executor.run(argv)
        if code != 0 or not stdout.strip():
            raise RuntimeError(f"hyperframes measure {mode} failed (exit {code}): {stderr.strip()}")
        return parse_measure_json(mode, stdout)

    async def run_timeline(
        self,
        project_dir: Path,
        operation: TimelineOperation,
        *,
        clip_id: str | None = None,
        start_s: float | None = None,
        end_s: float | None = None,
        at_s: float | None = None,
        delta_s: float | None = None,
        patch_file: Path | None = None,
    ) -> TimelineEditResult:
        argv = self.build_timeline_command(
            project_dir,
            operation,
            clip_id=clip_id,
            start_s=start_s,
            end_s=end_s,
            at_s=at_s,
            delta_s=delta_s,
            patch_file=patch_file,
            output_json=True,
        )
        code, stdout, stderr = await self._executor.run(argv)
        if code != 0 or not stdout.strip():
            raise RuntimeError(
                f"hyperframes timeline {operation} failed (exit {code}): {stderr.strip()}"
            )
        return parse_timeline_json(operation, stdout)

    async def run_media_treatment(
        self,
        input_media: Path,
        output_media: Path,
        *,
        preset: str,
        intensity: float = 1.0,
    ) -> Path:
        output_media.parent.mkdir(parents=True, exist_ok=True)
        argv = self.build_media_treatment_command(
            input_media, output_media, preset=preset, intensity=intensity
        )
        code, _stdout, stderr = await self._executor.run(argv)
        if code != 0:
            raise RuntimeError(
                f"hyperframes media-treatment failed (exit {code}): {stderr.strip()}"
            )
        return output_media

    async def run_grade_compare(
        self,
        baseline_media: Path,
        candidate_media: Path,
        output_sheet: Path,
    ) -> Path:
        output_sheet.parent.mkdir(parents=True, exist_ok=True)
        argv = self.build_grade_compare_command(baseline_media, candidate_media, output_sheet)
        code, _stdout, stderr = await self._executor.run(argv)
        if code != 0:
            raise RuntimeError(f"hyperframes grade-compare failed (exit {code}): {stderr.strip()}")
        return output_sheet

    async def run_catalog(
        self,
        query: str = "",
        *,
        category: str | None = None,
        limit: int = 20,
    ) -> list[CatalogEntry]:
        argv = self.build_catalog_command(
            query, category=category, limit=limit, on_device=True, output_json=True
        )
        code, stdout, stderr = await self._executor.run(argv)
        if code != 0 or not stdout.strip():
            raise RuntimeError(f"hyperframes catalog failed (exit {code}): {stderr.strip()}")
        return parse_catalog_json(stdout)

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

    async def render_batch(
        self,
        project_dir: Path,
        rows_json: Path,
        output_dir: Path,
        *,
        width: int,
        height: int,
        fps: int = 60,
        options: HyperFramesRenderOptions | None = None,
    ) -> Path:
        """Render A/B hook/style variants in one HyperFrames `--batch` invocation."""
        output_dir.mkdir(parents=True, exist_ok=True)
        argv = self.build_batch_render_command(
            project_dir,
            rows_json,
            output_dir,
            width=width,
            height=height,
            fps=fps,
            options=options,
        )
        code, _stdout, stderr = await self._executor.run(argv)
        if code != 0:
            raise RuntimeError(f"hyperframes render --batch failed (exit {code}): {stderr.strip()}")
        return output_dir
