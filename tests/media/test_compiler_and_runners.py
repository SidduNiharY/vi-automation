"""Tests for MultiFormatCompiler, DiskGuard, ArchifyRunner, and HyperFramesRunner."""

from __future__ import annotations

import json
from collections import namedtuple
from pathlib import Path

import pytest

from tests.fakes import make_sample_story_spec
from vi_automation.media.archify_runner import (
    ARCHIFY_DIAGRAM_TYPES,
    ArchifyRunner,
    validate_choreography_json,
)
from vi_automation.media.compiler import DiskGuard, MultiFormatCompiler
from vi_automation.media.hyperframes_runner import (
    HyperFramesRenderOptions,
    HyperFramesRunner,
    RenderHostMode,
    UnsupportedRenderModeError,
)
from vi_automation.schemas.profile import load_channel_profile
from vi_automation.schemas.story_spec import (
    DerivedShortCandidate,
    TargetFormat,
    VisualGrammar,
)
from vi_automation.security.disk_guard import InsufficientDiskSpaceError

_DiskUsage = namedtuple("_DiskUsage", ["total", "used", "free"])
ROOT = Path(__file__).resolve().parents[2]
TECH_PROFILE = load_channel_profile(ROOT / "config" / "profiles" / "tech_ai_explainers.yaml")


class _RecordingExecutor:
    def __init__(self, *, returncode: int = 0, stdout: str = "", stderr: str = "") -> None:
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr
        self.calls: list[list[str]] = []

    async def run(self, argv: list[str], *, cwd: Path | None = None) -> tuple[int, str, str]:
        self.calls.append(argv)
        return self.returncode, self.stdout, self.stderr


def _gib(n: int) -> int:
    return n * (1024**3)


def test_multiformat_compiler_16x9_and_three_derived_9x16_shorts(tmp_path: Path) -> None:
    base = make_sample_story_spec(
        episode_id="ep-long-01",
        target_formats=[TargetFormat.YOUTUBE_LONG],
        grammars=[
            VisualGrammar.ARCHIFY_CHOREOGRAPHY,
            VisualGrammar.PARALLAX_25D,
            VisualGrammar.HYPERFRAMES_KINETIC,
            VisualGrammar.ANIMATED_MAP,
        ],
        duration_per_beat_s=10.0,
    )
    candidates = [
        DerivedShortCandidate(
            short_id=f"s{i}",
            title=f"Derived Short {i}",
            start_beat_id="b0",
            end_beat_id="b2",
            hook_narration=f"Stop scrolling: hidden insight {i} changes everything.",
            payoff_cta="Watch the full breakdown on the channel.",
            estimated_duration_s=35.0,
            seamless_loop=(i == 1),
        )
        for i in range(1, 4)
    ]
    long_spec = base.model_copy(update={"derived_short_candidates": candidates})

    guard = DiskGuard(
        min_free_gb=25,
        usage_fn=lambda _p: _DiskUsage(_gib(500), _gib(400), _gib(100)),
    )
    compiler = MultiFormatCompiler(disk_guard=guard)
    result = compiler.compile(long_spec, output_dir=tmp_path, profile=TECH_PROFILE)

    assert result.long_form is not None
    assert result.long_form.format_spec.width == 1920
    assert result.long_form.format_spec.height == 1080
    assert result.long_form.format_spec.center_cropped is False
    assert result.long_form.color_lut_preset == "cobalt-studio"

    assert len(result.derived_shorts) == 3
    for short in result.derived_shorts:
        assert short.is_derived_short is True
        assert short.format_spec.width == 1080
        assert short.format_spec.height == 1920
        assert short.format_spec.center_cropped is False
        assert short.format_spec.recomposed_natively is True
        assert len(short.story_spec.distinct_visual_grammars) >= 2
        assert short.story_spec.beats[0].has_opening_motion is True
        for beat in short.story_spec.beats:
            assert beat.caption_y <= 1248
            assert 120 <= beat.caption_x_min < beat.caption_x_max <= 888


def test_multiformat_compiler_enforces_disk_guard_hard_stop(tmp_path: Path) -> None:
    spec = make_sample_story_spec(episode_id="ep-low-disk")
    low_guard = DiskGuard(
        min_free_gb=25,
        usage_fn=lambda _p: _DiskUsage(_gib(500), _gib(480), _gib(20)),
    )
    compiler = MultiFormatCompiler(disk_guard=low_guard)
    with pytest.raises(InsufficientDiskSpaceError):
        compiler.compile(spec, output_dir=tmp_path)


async def test_archify_runner_validates_choreography_and_uses_run_node_sh(tmp_path: Path) -> None:
    assert len(ARCHIFY_DIAGRAM_TYPES) == 10
    choreo_path = tmp_path / "choreo.json"
    choreo_path.write_text(
        json.dumps(
            {
                "title": "CaMeL Architecture",
                "diagram_type": "architecture",
                "fps": 60,
                "views": [{"id": "v1", "title": "Trust Zones", "duration_ms": 4000}],
            }
        ),
        encoding="utf-8",
    )
    parsed = validate_choreography_json(choreo_path)
    assert parsed.diagram_type == "architecture"

    with pytest.raises(ValueError, match="Unsupported Archify diagram_type"):
        validate_choreography_json(
            {"title": "Bad", "diagram_type": "pie_chart", "views": [{"id": "v1", "title": "x"}]}
        )

    exec_rec = _RecordingExecutor()
    runner = ArchifyRunner(
        run_node_script=Path("scripts/run_node.sh"),
        archify_mjs=Path("/opt/archify/bin/archify.mjs"),
        executor=exec_rec,
    )
    out_mp4 = tmp_path / "out" / "diagram.mp4"
    result_path = await runner.render_diagram_clip(choreo_path, out_mp4, fps=60)
    assert result_path == out_mp4
    argv = exec_rec.calls[0]
    assert argv[0] == "scripts/run_node.sh"
    assert argv[1].endswith("archify.mjs")
    assert argv[2:4] == ["story", "video"]
    assert "--fps" in argv and "60" in argv
    assert "npx" not in argv


async def test_hyperframes_runner_commands_and_arm64_mac_docker_gpu_ban(tmp_path: Path) -> None:
    exec_rec = _RecordingExecutor(stdout=json.dumps({"passed": True, "errors": []}))
    runner = HyperFramesRunner(
        run_node_script=Path("scripts/run_node.sh"),
        plugin_cli_mjs=Path("/opt/hyperframes/scripts/plugin-cli.mjs"),
        executor=exec_rec,
    )

    proj = tmp_path / "project"
    proj.mkdir()
    check_res = await runner.run_check(proj, strict=True, frame_check=True, safe_zone="shorts")
    assert check_res["passed"] is True
    check_argv = exec_rec.calls[0]
    assert check_argv[0] == "scripts/run_node.sh"
    assert check_argv[1].endswith("plugin-cli.mjs")
    assert "--json" in check_argv and "--strict" in check_argv
    assert "--frame-check" in check_argv and "--safe-zone" in check_argv
    assert "npx" not in check_argv

    snap_argv = runner.build_snapshot_command(proj, tmp_path / "snaps", review=True)
    assert "snapshot" in snap_argv and "--review" in snap_argv

    # Explicitly forbid --docker --gpu on arm64 Mac!
    with pytest.raises(UnsupportedRenderModeError, match="--docker --gpu"):
        runner.build_render_command(
            proj,
            tmp_path / "out.mp4",
            width=1080,
            height=1920,
            fps=30,
            options=HyperFramesRenderOptions(
                host_mode=RenderHostMode.TUF_DOCKER_NVENC,
                use_docker=True,
                use_gpu=True,
                platform_system="Darwin",
                platform_machine="arm64",
            ),
        )

    # Native arm64 Mac --gpu (without --docker) succeeds!
    mac_argv = runner.build_render_command(
        proj,
        tmp_path / "mac.mp4",
        width=1080,
        height=1920,
        fps=30,
        options=HyperFramesRenderOptions(
            host_mode=RenderHostMode.MAC_NATIVE_GPU,
            use_docker=False,
            use_gpu=True,
            platform_system="Darwin",
            platform_machine="arm64",
        ),
    )
    assert "--gpu" in mac_argv and "--docker" not in mac_argv

    # TUF x86_64 Linux --docker CPU (0 GPU) and --docker --gpu NVENC both succeed!
    tuf_cpu = runner.build_render_command(
        proj,
        tmp_path / "tuf-cpu.mp4",
        width=1920,
        height=1080,
        fps=30,
        options=HyperFramesRenderOptions(
            host_mode=RenderHostMode.TUF_DOCKER_CPU,
            use_docker=True,
            use_gpu=False,
            platform_system="Linux",
            platform_machine="x86_64",
        ),
    )
    assert "--docker" in tuf_cpu and "--gpu" not in tuf_cpu
