"""Pinned Archify v3.3.0 choreography validator and 1080p60 MP4 runner (shell=False)."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any, Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field, field_validator

ARCHIFY_DIAGRAM_TYPES: frozenset[str] = frozenset(
    {
        "architecture",
        "workflow",
        "sequence",
        "dataflow",
        "lifecycle",
        "erd",
        "class",
        "tree",
        "timeline",
        "waterfall",
    }
)

DEFAULT_RUN_NODE_SH = Path("scripts/run_node.sh")
DEFAULT_ARCHIFY_MJS = Path.home() / ".gemini/config/plugins/archify/skills/archify/bin/archify.mjs"


@runtime_checkable
class SubprocessExecutor(Protocol):
    """Injectable exec-form subprocess runner (zero shell=True) for offline tests."""

    async def run(self, argv: list[str], *, cwd: Path | None = None) -> tuple[int, str, str]: ...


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


class ArchifyViewStep(BaseModel):
    """Single view/scene step inside an Archify story choreography spec."""

    model_config = ConfigDict(extra="allow")

    id: str = Field(min_length=1)
    title: str = Field(min_length=1)
    duration_ms: int = Field(default=3000, gt=0)


class ArchifyChoreographySpec(BaseModel):
    """Validated Archify v3.3.0 story choreography JSON specification."""

    model_config = ConfigDict(extra="allow")

    title: str = Field(min_length=1)
    diagram_type: str = Field(min_length=1)
    width: int = Field(default=1920, gt=0)
    height: int = Field(default=1080, gt=0)
    fps: int = Field(default=60, ge=24, le=60)
    views: list[ArchifyViewStep] = Field(min_length=1)

    @field_validator("diagram_type")
    @classmethod
    def _validate_diagram_type(cls, value: str) -> str:
        norm = value.strip().lower()
        if norm not in ARCHIFY_DIAGRAM_TYPES:
            raise ValueError(
                f"Unsupported Archify diagram_type {value!r}; "
                f"expected one of {sorted(ARCHIFY_DIAGRAM_TYPES)}"
            )
        return norm


def validate_choreography_json(source: Path | dict[str, Any]) -> ArchifyChoreographySpec:
    """Load and validate an Archify choreography JSON file or dictionary."""
    data = json.loads(source.read_text(encoding="utf-8")) if isinstance(source, Path) else source
    if not isinstance(data, dict):
        raise ValueError("Archify choreography JSON must be a JSON object")
    return ArchifyChoreographySpec.model_validate(data)


class ArchifyRunner:
    """Runs pinned Archify v3.3.0 via scripts/run_node.sh + bin/archify.mjs (shell=False)."""

    def __init__(
        self,
        *,
        run_node_script: Path = DEFAULT_RUN_NODE_SH,
        archify_mjs: Path = DEFAULT_ARCHIFY_MJS,
        executor: SubprocessExecutor | None = None,
    ) -> None:
        self.run_node_script = run_node_script
        self.archify_mjs = archify_mjs
        self._executor: SubprocessExecutor = executor or _AsyncExecExecutor()

    def build_story_video_command(
        self,
        choreography_json: Path,
        output_mp4: Path,
        *,
        fps: int = 60,
    ) -> list[str]:
        """Build exec-form argv invoking scripts/run_node.sh + archify.mjs story video."""
        if fps not in (24, 30, 60):
            raise ValueError(f"Archify fps must be 24, 30, or 60 (got {fps})")
        if str(choreography_json).startswith("-") or str(output_mp4).startswith("-"):
            raise ValueError("Paths passed to Archify cannot start with '-'")
        return [
            str(self.run_node_script),
            str(self.archify_mjs),
            "story",
            "video",
            str(choreography_json),
            str(output_mp4),
            "--format",
            "mp4",
            "--fps",
            str(fps),
        ]

    async def render_diagram_clip(
        self,
        choreography_json: Path,
        output_mp4: Path,
        fps: int = 60,
    ) -> Path:
        """Validate choreography JSON and render a 1080p60 MP4 clip (DiagramVideoEngine)."""
        validate_choreography_json(choreography_json)
        output_mp4.parent.mkdir(parents=True, exist_ok=True)
        argv = self.build_story_video_command(choreography_json, output_mp4, fps=fps)
        code, _stdout, stderr = await self._executor.run(argv)
        if code != 0:
            raise RuntimeError(f"Archify render failed (exit {code}): {stderr.strip()}")
        return output_mp4
